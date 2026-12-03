import json
from datetime import timedelta
from math import isfinite
from uuid import uuid4

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command


class CashTransaction(models.Model):
    _name = "employee.rbac.cash.transaction"
    _description = "Managed cash sale or refund"
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(string="Reference", required=True, readonly=True, copy=False, index=True)
    requester_id = fields.Many2one("res.users", required=True, readonly=True, index=True)
    register_id = fields.Many2one("employee.rbac.register", required=True, ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="register_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="register_id.currency_id")
    kind = fields.Selection([("sale", "Sale"), ("refund", "Full Refund")], required=True, default="sale")
    item_id = fields.Many2one("employee.rbac.register.item", ondelete="restrict", check_company=True)
    quantity = fields.Integer(default=1)
    original_id = fields.Many2one("employee.rbac.cash.transaction", ondelete="restrict", check_company=True)
    state = fields.Selection([
        ("draft", "Draft"), ("ready", "Ready"), ("pending", "Pending Approval"),
        ("approved", "Approved"), ("done", "Completed"),
    ], readonly=True, required=True, copy=False, default="draft")
    amount = fields.Monetary(readonly=True, copy=False)
    quote = fields.Text(readonly=True, copy=False, groups="base.group_system")
    approved_by = fields.Many2one("res.users", readonly=True, copy=False)
    expires_at = fields.Datetime(readonly=True, copy=False)
    requester_generation = fields.Integer(readonly=True, copy=False, groups="base.group_system")
    approver_generation = fields.Integer(readonly=True, copy=False, groups="base.group_system")
    native_order_id = fields.Many2one("pos.order", readonly=True, copy=False, ondelete="restrict", groups="base.group_system")
    receipt = fields.Char(readonly=True, copy=False)
    refunded = fields.Boolean(readonly=True, copy=False)
    _unique_reference = models.Constraint("UNIQUE(name)", "Transaction reference must be unique.")
    _unique_order = models.Constraint("UNIQUE(native_order_id)", "This order is already linked.")

    @api.model
    def _input_fields(self):
        return {"register_id", "kind", "item_id", "quantity", "original_id"}

    @api.model_create_multi
    def create(self, vals_list):
        transactions = []
        for vals in vals_list:
            if vals.keys() - self._input_fields():
                raise AccessError(_("Only transaction inputs can be set."))
            transactions.append(dict(
                vals, requester_id=self.env.uid, name=str(uuid4()), state="draft",
                approved_by=False, expires_at=False, receipt=False, refunded=False, amount=0,
            ))
        # Drop RPC context defaults for service-owned fields and relations.
        safe_self = self.with_context({}, allowed_company_ids=[self.env.company.id])
        return super(CashTransaction, safe_self).create(transactions)

    def write(self, vals):
        self.check_access("write")
        self.lock_for_update()
        if vals.keys() - self._input_fields() or any(record.state != "draft" for record in self):
            raise AccessError(_("Prepared transactions are read-only."))
        return super().write(vals)

    @api.constrains("register_id", "item_id", "original_id")
    def _check_input_scope(self):
        for transaction in self:
            register = transaction.register_id
            register.check_access("read")
            if register.company_id != self.env.company:
                raise AccessError(_("Switch to the register's company before entering a transaction."))
            transaction.item_id.check_access("read")
            transaction.original_id.check_access("read")
            if (transaction.item_id and transaction.item_id.register_id != register
                    or transaction.original_id and transaction.original_id.register_id != register):
                raise AccessError(_("Every transaction input must belong to the selected register."))

    def _record_result(self, vals):
        return super(CashTransaction, self.sudo()).write(vals)

    def _authorize_owner(self):
        self.ensure_one()
        self.check_access("write")
        self.lock_for_update()
        if self.requester_id != self.env.user:
            raise AccessError(_("Only the requester can operate this transaction."))
        return self.register_id._authorize(f"pos_{self.kind}")

    def _refund_original(self, session, tender):
        original = self.original_id
        original.check_access("read")
        if (not original or original.kind != "sale" or original.state != "done"
                or original.register_id != self.register_id or original.requester_id != self.requester_id):
            raise ValidationError(_("Choose one of your completed sales at this register."))
        original.lock_for_update()
        native = original.sudo().native_order_id.with_env(session.env)
        native.check_access("read")
        if (original.refunded or not native or native.state not in ("paid", "done")
                or native.account_move or native.is_refund or native.config_id != session.config_id
                or native.currency_id != session.currency_id
                or len(native.lines) != 1 or native.lines.refunded_qty
                or len(native.payment_ids) != 1 or native.payment_ids.payment_method_id != tender
                or native.currency_id.compare_amounts(native.amount_total, original.amount)):
            raise ValidationError(_("The original cash sale is no longer eligible for a full refund."))
        return native

    def _order_values(self, session, tender):
        register = self.register_id
        config = session.config_id
        currency = config.currency_id
        if self.kind == "sale":
            item = self.item_id
            item.check_access("read")
            if not item or item.register_id != register or self.original_id or not 1 <= self.quantity <= 1000:
                raise ValidationError(_("Choose an item from this register and a quantity from 1 to 1000."))
            product = item.sudo().product_id.with_env(session.env)
            product.check_access("read")
            if (not product.active or not product.sale_ok or not product.available_in_pos
                    or product.type == "combo" or product.tracking != "none"
                    or product.company_id and product.company_id != session.company_id):
                raise ValidationError(_("The product cannot be sold through this register."))
            price = config.pricelist_id._get_product_price(product, self.quantity)
            if not isfinite(price) or price < 0:
                raise ValidationError(_("Configure a finite nonnegative sale price."))
            taxes = product.taxes_id.filtered_domain(
                session.env["account.tax"]._check_company_domain(session.company_id)
            )
            mapped_taxes = config.default_fiscal_position_id.map_tax(taxes)
            totals = mapped_taxes.compute_all(price, currency, self.quantity, product=product)
            line = {
                "product_id": product.id, "qty": self.quantity, "price_unit": price,
                "price_subtotal": totals["total_excluded"], "price_subtotal_incl": totals["total_included"],
                "tax_ids": [Command.set(taxes.ids)],
            }
        else:
            original = self._refund_original(session, tender)
            if self.item_id or original.fiscal_position_id != config.default_fiscal_position_id:
                raise ValidationError(_("The original order fiscal position must still match the register."))
            original_line = original.lines
            line = {
                "product_id": original_line.product_id.id, "qty": -original_line.qty,
                "price_unit": original_line.price_unit, "discount": original_line.discount,
                "price_subtotal": -original_line.price_subtotal,
                "price_subtotal_incl": -original_line.price_subtotal_incl,
                "tax_ids": [Command.set(original_line.tax_ids.ids)],
                "refunded_orderline_id": original_line.id,
            }
        if not all(isfinite(line[field]) for field in ("price_subtotal", "price_subtotal_incl")):
            raise ValidationError(_("The cash totals could not be calculated."))
        total = currency.round(line["price_subtotal_incl"])
        magnitude = total if self.kind == "sale" else -total
        if currency.compare_amounts(magnitude, 0) <= 0:
            raise ValidationError(_("The cash amount must be positive."))
        if self.kind == "refund" and currency.compare_amounts(magnitude, register.refund_cap) > 0:
            raise AccessError(_("The refund exceeds the register limit."))
        return {
            "session_id": session.id, "company_id": session.company_id.id,
            "pricelist_id": config.pricelist_id.id, "fiscal_position_id": config.default_fiscal_position_id.id,
            "uuid": self.name, "user_id": self.requester_id.id, "is_refund": self.kind == "refund",
            "lines": [Command.create(line)], "amount_total": total,
            "amount_tax": currency.round(total - line["price_subtotal"]),
            "amount_paid": 0, "amount_return": 0,
        }

    def _quote(self, session, tender):
        order = self._order_values(session, tender)
        snapshot = json.dumps({
            "order": order, "cash": tender.id, "currency": session.currency_id.id,
            "threshold": self.register_id.approval_threshold, "cap": self.register_id.refund_cap,
            "register_revision": self.register_id.revision,
        }, sort_keys=True)
        return order, snapshot

    def action_prepare(self):
        enrollment = self._authorize_owner()
        if self.state != "draft":
            raise UserError(_("Only draft transactions can be prepared."))
        session, tender = self.register_id._execution_session()
        values, quote = self._quote(session, tender)
        amount = abs(values["amount_total"])
        needs_approval = self.kind == "refund" and self.currency_id.compare_amounts(
            amount, self.register_id.approval_threshold,
        ) > 0
        self._record_result({
            "state": "pending" if needs_approval else "ready", "amount": amount, "quote": quote,
            "requester_generation": enrollment.generation,
            "expires_at": fields.Datetime.now() + timedelta(minutes=15),
        })
        self.env["employee.rbac.event"]._record("cash_prepared", self)

    def _authorize_approver(self, user):
        if self.requester_id == user:
            raise AccessError(_("A separate employee must approve the refund."))
        return self.register_id.with_user(user)._authorize("pos_approve")

    def _ensure_current(self):
        if not self.expires_at or fields.Datetime.now() >= self.expires_at:
            raise UserError(_("This request expired. Prepare a new transaction."))

    def _approve(self, user):
        self.ensure_one()
        self.lock_for_update()
        if self.kind != "refund" or self.state != "pending":
            raise UserError(_("This refund is no longer pending."))
        self._ensure_current()
        approver = self._authorize_approver(user)
        self._record_result({
            "approved_by": user.id, "approver_generation": approver.generation, "state": "approved",
        })
        self.env["employee.rbac.event"].with_user(user)._record("cash_approved", self)

    def action_complete(self):
        enrollment = self._authorize_owner()
        if self.state == "done":
            return True
        if self.state not in ("ready", "approved"):
            raise UserError(_("Prepare the transaction and obtain any required approval."))
        self._ensure_current()
        protected = self.sudo()
        if protected.requester_generation != enrollment.generation:
            raise UserError(_("Your assignments changed. Prepare a new transaction."))
        if self.state == "approved":
            approver = self._authorize_approver(self.approved_by)
            if approver.generation != protected.approver_generation:
                raise UserError(_("The approver's assignments changed. Prepare a new transaction."))
        session, tender = self.register_id._execution_session()
        values, quote = self._quote(session, tender)
        if quote != protected.quote:
            raise UserError(_("The transaction changed. Prepare a new request."))
        order = session.env["pos.order"].create(values)
        order.add_payment({
            "pos_order_id": order.id, "payment_method_id": tender.id, "amount": values["amount_total"],
        })
        order._process_saved_order(False)
        if order.state != "paid" or self.currency_id.compare_amounts(order.amount_total, values["amount_total"]):
            raise ValidationError(_("The native order did not settle at the approved amount."))
        if self.original_id:
            self.original_id._record_result({"refunded": True})
        self._record_result({"state": "done", "native_order_id": order.id, "receipt": order.pos_reference})
        self.env["employee.rbac.event"]._record("cash_completed", self)
        return True

    def action_print_receipt(self):
        self.ensure_one()
        self._check_receipt_access()
        return self.env.ref("employee_rbac_pos.action_cash_receipt").report_action(self)

    def _check_receipt_access(self):
        self.check_access("read")
        if any(record.state != "done" for record in self):
            raise UserError(_("A receipt is available after completion."))


class CashReceiptReport(models.AbstractModel):
    _name = "report.employee_rbac_pos.cash_receipt"
    _description = "Managed cash receipt"

    @api.model
    def _get_report_values(self, docids, data=None):
        transactions = self.env["employee.rbac.cash.transaction"].browse(docids)
        transactions._check_receipt_access()
        return {"doc_ids": transactions.ids, "doc_model": transactions._name, "docs": transactions}


class RefundApproval(models.TransientModel):
    _name = "employee.rbac.refund.approval"
    _description = "Review a cash refund by reference"

    reference = fields.Char(required=True)
    amount_display = fields.Char(compute="_compute_amount_display")
    reviewed_reference = fields.Char(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.keys() - {"reference"} for vals in vals_list):
            raise AccessError(_("The review details are generated by the server."))
        safe_self = self.with_context({}, allowed_company_ids=[self.env.company.id])
        return super(RefundApproval, safe_self).create([dict(vals, reviewed_reference=False) for vals in vals_list])

    def write(self, vals):
        if vals.keys() - {"reference"}:
            raise AccessError(_("The review details are generated by the server."))
        return super().write(dict(vals, reviewed_reference=False))

    @api.depends("reference", "reviewed_reference")
    @api.depends_context("uid", "company")
    def _compute_amount_display(self):
        for wizard in self:
            wizard.amount_display = False
            if wizard.id and wizard.reviewed_reference and wizard.reference == wizard.reviewed_reference:
                try:
                    refund = wizard._pending()
                except (AccessError, UserError):
                    continue
                wizard.amount_display = "%s · %s · %s" % (
                    refund.currency_id.format(refund.amount), refund.register_id.name, refund.requester_id.name,
                )

    def _pending(self):
        self.ensure_one()
        self.check_access("write")
        refund = self.env["employee.rbac.cash.transaction"].sudo().search([
            ("name", "=", self.reference), ("company_id", "=", self.env.company.id),
            ("kind", "=", "refund"), ("state", "=", "pending"),
        ], limit=1)
        if not refund:
            raise AccessError(_("No pending refund is available for this reference."))
        refund._authorize_approver(self.env.user)
        refund._ensure_current()
        return refund

    def _reopen(self):
        return {
            "type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
            "view_mode": "form", "target": "new", "name": _("Review Cash Refund"),
        }

    def action_review(self):
        refund = self._pending()
        super().write({"reviewed_reference": refund.name})
        return self._reopen()

    def action_approve(self):
        refund = self._pending()
        if self.reviewed_reference != refund.name:
            raise UserError(_("Review this reference before approving."))
        refund._approve(self.env.user)
        return {"type": "ir.actions.act_window_close"}
