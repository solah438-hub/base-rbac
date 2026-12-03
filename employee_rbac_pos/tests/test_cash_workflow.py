from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.addons.point_of_sale.tests.common import CommonPosTest


class CashRegisterFixture(CommonPosTest):
    def setUp(self):
        super().setUp()
        self.config = self.pos_config_usd
        pricelist = self.env["product.pricelist"].create({
            "name": "Pilot prices", "currency_id": self.company.currency_id.id,
        })
        values = {
            "pricelist_id": pricelist.id,
            "available_pricelist_ids": [Command.set(pricelist.ids)],
            "payment_method_ids": [Command.set(self.cash_payment_method.ids)],
        }
        if "module_pos_hr" in self.config._fields:
            values["module_pos_hr"] = False
        self.config.write(values)
        self.config.open_ui()
        self.config.current_session_id.set_opening_control(0, None)
        self.cashier = self._user("pilot.cashier", "employee_rbac.group_operator")
        self.manager = self._user("pilot.approver", "employee_rbac.group_operator")
        self.unassigned = self._user("pilot.unassigned", "employee_rbac.group_operator")
        runner = self._user("pilot.runner", "point_of_sale.group_pos_user", employee=False)
        author = self._user("pilot.author", "employee_rbac.group_author", employee=False)
        publisher = self._user("pilot.publisher", "employee_rbac.group_publisher", employee=False)
        self.assigner = self._user("pilot.assigner", "employee_rbac.group_assigner", employee=False)
        scope = self.env["employee.rbac.scope"].sudo().create({"name": "Register A1", "company_id": self.company.id})
        self.register = self.env["employee.rbac.register"].sudo().create({
            "name": "Register A1", "scope_id": scope.id, "config_id": self.config.id,
            "runner_id": runner.id, "allowed_user_ids": [Command.set((self.cashier | self.manager | self.unassigned).ids)],
            "approval_threshold": 50, "refund_cap": 100, "enabled": True,
        })
        self.item = self.env["employee.rbac.register.item"].sudo().create({
            "name": "Ten-unit product", "register_id": self.register.id,
            "product_id": self.ten_dollars_no_tax.product_variant_id.id,
        })
        roles = self.env["employee.rbac.role"].with_user(author)
        parent = roles.create({"name": "Cash sales", "permission_ids": [
            Command.create({"operation": "pos_sale", "effect": "allow"}),
        ]})
        parent.with_user(publisher).action_publish()
        cashier_role = roles.create({
            "name": "Cashier", "inherited_ids": [Command.link(parent.id)], "permission_ids": [
                Command.create({"operation": "pos_refund", "effect": "allow"}),
                Command.create({"operation": "pos_approve", "effect": "allow"}),
            ],
        })
        manager_role = roles.create({"name": "Approver", "permission_ids": [
            Command.create({"operation": "pos_approve", "effect": "allow"}),
        ]})
        for user, role in ((self.cashier, cashier_role), (self.manager, manager_role)):
            role.with_user(publisher).action_publish()
            profile = self.env["employee.rbac.profile"].with_user(author).create({
                "name": role.name, "role_ids": [Command.link(role.id)],
            })
            profile.with_user(publisher).action_publish()
            enrollment = self.env["employee.rbac.enrollment"].with_user(self.assigner).create({"user_id": user.id})
            self.env["employee.rbac.assignment"].with_user(self.assigner).create({
                "enrollment_id": enrollment.id, "profile_id": profile.id, "scope_id": scope.id,
            })

    def _user(self, login, group, *, employee=True):
        user = self.env["res.users"].sudo().with_context(no_reset_password=True).create({
            "name": login, "login": login, "company_id": self.company.id,
            "company_ids": [Command.set(self.company.ids)],
            "group_ids": [Command.set((self.env.ref("base.group_user") | self.env.ref(group)).ids)],
        })
        if employee:
            self.env["hr.employee"].sudo().create({
                "name": login, "user_id": user.id, "company_id": self.company.id,
            })
        return user

    def _transaction(self, **vals):
        return self.env["employee.rbac.cash.transaction"].with_user(self.cashier).create({
            "register_id": self.register.id, **vals,
        })

    def _sale(self, quantity):
        sale = self._transaction(item_id=self.item.id, quantity=quantity)
        sale.action_prepare()
        sale.action_complete()
        self.assertEqual(sale.state, "done")
        self.assertEqual(sale.sudo().native_order_id.state, "paid")
        self.assertEqual(sale.sudo().native_order_id.user_id, self.cashier)
        return sale

    def _approver(self, refund, user=None):
        return self.env["employee.rbac.refund.approval"].with_user(user or self.manager).create({
            "reference": refund.name,
        })


@tagged("-at_install", "post_install")
class TestCashWorkflow(CashRegisterFixture):
    def test_employee_permission_workspace(self):
        employee = self.env["hr.employee"].sudo().search([("user_id", "=", self.unassigned.id)], limit=1)
        profile = self.env.ref("employee_rbac_pos.profile_pos_counter").with_user(self.assigner)
        self.assertTrue(profile.published)
        desk = self.env["employee.rbac.employee.access"].with_user(self.assigner).create({
            "employee_id": employee.id, "scope_id": self.register.scope_id.id, "profile_id": profile.id,
        })
        self.assertIn("No grant", desk.permissions_html)
        desk.action_assign()
        self.assertIn("Allowed", desk.permissions_html)
        self.assertIn("Counter Sales Associate", desk.permissions_html)
        desk.profile_id = profile
        with self.assertRaises(ValidationError):
            desk.action_assign()
        self.register.with_user(self.unassigned)._authorize("pos_sale")
        with self.assertRaises(AccessError):
            self.register.with_user(self.unassigned)._authorize("pos_approve")
        grant = desk.assignment_ids
        self.assertEqual(grant.profile_id, profile)
        grant.action_revoke()
        with self.assertRaises(AccessError):
            self.register.with_user(self.unassigned)._authorize("pos_sale")
        author = self.env["res.users"].sudo().search([("login", "=", "pilot.author")])
        role = profile.with_user(author).role_ids
        new = role.action_new_revision()
        revision = role.browse(new["res_id"])
        self.assertFalse(revision.published)
        self.assertEqual(revision.permission_ids.mapped("operation"), ["pos_sale"])
        self.assertTrue(role.published)

    def test_inherited_sale_and_approved_full_refund(self):
        sale = self._sale(6)
        self.assertEqual(sale.action_print_receipt()["report_type"], "qweb-html")
        receipt, _format = self.env["ir.actions.report"].with_user(self.cashier)._render_qweb_html(
            "employee_rbac_pos.action_cash_receipt", [sale.id],
        )
        self.assertIn(sale.receipt.encode(), receipt)
        with self.assertRaises(AccessError):
            sale.with_user(self.unassigned).action_print_receipt()
        refund = self._transaction(kind="refund", original_id=sale.id)
        refund.action_prepare()
        self.assertEqual(refund.state, "pending")
        with self.assertRaises(UserError):
            refund.action_complete()
        with self.assertRaises(AccessError):
            self._approver(refund, self.cashier).action_review()
        with self.assertRaises(AccessError):
            self._approver(refund, self.unassigned).action_review()
        manager = self._approver(refund)
        manager.action_review()
        manager.action_approve()
        refund.action_complete()
        refund.action_complete()
        native = refund.sudo().native_order_id
        self.assertEqual(native.state, "paid")
        self.assertEqual(native.payment_ids.amount, -60)
        self.assertEqual(native.lines.refunded_orderline_id, sale.sudo().native_order_id.lines)
        self.assertTrue(sale.refunded)
        with self.assertRaises(UserError):
            self._transaction(kind="refund", original_id=sale.id).action_prepare()

    def test_threshold_expiry_and_denied_read(self):
        sale = self._sale(5)
        refund = self._transaction(kind="refund", original_id=sale.id)
        refund.action_prepare()
        self.assertEqual(refund.state, "ready")
        refund.sudo()._record_result({"expires_at": fields.Datetime.to_datetime("2000-01-01")})
        with self.assertRaises(UserError):
            refund.action_complete()
        with self.assertRaises(AccessError):
            sale.sudo().native_order_id.with_user(self.cashier).check_access("read")
        with self.assertRaises(AccessError):
            self.config.invoice_journal_id.with_user(self.cashier).check_access("read")

    def test_cap_and_stale_sale_quote(self):
        sale = self._sale(11)
        with self.assertRaises(AccessError):
            self._transaction(kind="refund", original_id=sale.id).action_prepare()
        self.assertFalse(sale.refunded)
        draft = self._transaction(item_id=self.item.id, quantity=1)
        draft.action_prepare()
        self.register.sudo().write({"approval_threshold": 40})
        with self.assertRaises(UserError):
            draft.action_complete()
        self.assertFalse(draft.sudo().native_order_id)

    def test_register_and_receipt_visibility_after_revocation(self):
        sale = self._sale(1)
        register = self.register.with_user(self.cashier)
        item = self.item.with_user(self.cashier)
        assignment = self.env["employee.rbac.assignment"].with_user(self.assigner).search([
            ("enrollment_id.user_id", "=", self.cashier.id),
        ])
        self.assertEqual(len(assignment), 1)
        for record in (register, item, sale):
            self.assertEqual(record.search_count([("id", "=", record.id)]), 1)
        assignment.write({"revoked": True})
        for record in (register, item, sale):
            self.assertFalse(record.search_count([("id", "=", record.id)]))
            with self.assertRaises(AccessError):
                record.check_access("read")
        with self.assertRaises(AccessError):
            sale.action_print_receipt()
        with self.assertRaises(AccessError):
            self.env["ir.actions.report"].with_user(self.cashier)._render_qweb_html(
                "employee_rbac_pos.action_cash_receipt", [sale.id],
            )

    def test_independent_permission_author_and_native_cash_boundary(self):
        author = self._user("pilot.second.author", "employee_rbac.group_author", employee=False)
        role = self.env["employee.rbac.role"].with_user(author).create({
            "name": "Draft sale permission", "permission_ids": [
                Command.create({"operation": "pos_sale", "effect": "allow"}),
            ],
        })
        colleague = self._user("pilot.other.author", "employee_rbac.group_author", employee=False)
        with self.assertRaises(AccessError):
            role.permission_ids.with_user(colleague).write({"effect": "deny"})
        with self.assertRaises(AccessError):
            self.env["employee.rbac.permission"].with_user(colleague).create({
                "role_id": role.id, "effect": "allow", "operation": "pos_refund",
            })
        native_user = self.register.sudo().runner_id
        session = self.config.current_session_id.with_user(native_user)
        with self.assertRaises(AccessError):
            session.unlink()
        sale = self._sale(1)
        line = sale.sudo().native_order_id.lines.with_user(native_user)
        with self.assertRaises(AccessError):
            line.write({"qty": line.qty})

    def test_manager_review_loses_access_after_suspension(self):
        sale = self._sale(6)
        refund = self._transaction(kind="refund", original_id=sale.id)
        refund.action_prepare()
        wizard = self._approver(refund)
        wizard.action_review()
        self.assertTrue(wizard.amount_display)
        self.env["employee.rbac.enrollment"].with_user(self.assigner).search([
            ("user_id", "=", self.manager.id),
        ]).write({"suspended": True})
        wizard.invalidate_recordset(["amount_display"])
        self.assertFalse(wizard.amount_display)
        with self.assertRaises(AccessError):
            wizard.action_approve()
        self.assertEqual(refund.state, "pending")

    def test_native_reporting_and_standard_register_visibility(self):
        staff = self._user("pilot.native.staff", "point_of_sale.group_pos_user", employee=False)
        standard = self.config.sudo().copy({"name": "Standard POS"})
        native_configs = self.env["pos.config"].with_user(staff)
        self.assertEqual(native_configs.search([("id", "in", (standard | self.config).ids)]).ids, standard.ids)
        self._sale(1)
        report = self.env["report.pos.order"].with_user(staff)
        self.assertFalse(report.search_count([("config_id", "=", self.config.id)]))
        self.assertTrue(report.sudo().search_count([("config_id", "=", self.config.id)]))
        details = self.env["report.point_of_sale.report_saledetails"].with_user(self.cashier)
        with self.assertRaises(AccessError):
            details.get_sale_details()
        account = self.env["account.account"].sudo().search([], limit=1)
        self.assertTrue(account)
        self.assertFalse(account.with_user(self.cashier).search_count([("id", "=", account.id)]))

    def test_deny_overrides_inherited_sale(self):
        author = self.env["res.users"].sudo().search([("login", "=", "pilot.author")])
        publisher = self.env["res.users"].sudo().search([("login", "=", "pilot.publisher")])
        role = self.env["employee.rbac.role"].with_user(author).create({
            "name": "Suspend sales here", "permission_ids": [
                Command.create({"operation": "pos_sale", "effect": "deny", "scope_id": self.register.scope_id.id}),
            ],
        })
        role.with_user(publisher).action_publish()
        profile = self.env["employee.rbac.profile"].with_user(author).create({
            "name": "Sale restriction", "role_ids": [Command.link(role.id)],
        })
        profile.with_user(publisher).action_publish()
        assignment = self.env["employee.rbac.assignment"].with_user(self.assigner).search([
            ("enrollment_id.user_id", "=", self.cashier.id),
        ])
        restriction = assignment.create({
            "enrollment_id": assignment.enrollment_id.id, "profile_id": profile.id,
            "scope_id": self.register.scope_id.id,
        })
        draft = self._transaction(item_id=self.item.id)
        with self.assertRaises(AccessError):
            draft.action_prepare()
        restriction.write({"revoked": True})
        draft.action_prepare()
        self.assertEqual(draft.state, "ready")

    def test_register_scope_isolation(self):
        # Membership of two registers with an assignment at only one.
        scope = self.env["employee.rbac.scope"].sudo().create({
            "name": "Register A2", "company_id": self.company.id,
        })
        config = self.config.sudo().copy({"name": "Second managed POS"})
        second = self.register.sudo().copy({
            "name": "Register A2", "scope_id": scope.id, "config_id": config.id,
            "allowed_user_ids": [Command.set(self.cashier.ids)],
        })
        other_item = self.item.sudo().copy({"register_id": second.id})
        registers = self.env["employee.rbac.register"].with_user(self.cashier)
        self.assertEqual(registers.search([("id", "in", [self.register.id, second.id])]).ids, self.register.ids)
        with self.assertRaises(AccessError):
            other_item.with_user(self.cashier).check_access("read")
        with self.assertRaises(AccessError):
            self._transaction(register_id=second.id, item_id=other_item.id)
        self.assertEqual(self._sale(1).state, "done")


@tagged("-at_install", "post_install")
class TestManagedHttp(CashRegisterFixture, HttpCase):
    def test_managed_register_http_visibility(self):
        sale = self._sale(1)
        order = sale.sudo().native_order_id
        self.assertTrue(order.access_token)
        for path, params in [
            ("/pos/ticket", {"order_uuid": order.uuid}),
            ("/pos/ticket/validate", {"access_token": order.access_token}),
            (f"/pos_customer_display/{self.config.id}/display", {"access_token": self.config.access_token}),
        ]:
            self.assertEqual(self.url_open(path, params=params, allow_redirects=False).status_code, 404)
        self.cashier.sudo().write({"password": "test-cashier-only"})
        self.authenticate(self.cashier.login, "test-cashier-only")
        self.assertEqual(self.url_open(f"/pos/ui/{self.config.id}", allow_redirects=False).status_code, 404)
