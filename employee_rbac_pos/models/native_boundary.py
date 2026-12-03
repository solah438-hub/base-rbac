from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain


CASH_EXECUTION = object()


def relation_ids(model, values, field):
    fallback = model.default_get([field]).get(field) if any(field not in row for row in values) else False
    return [row.get(field, fallback) for row in values if row.get(field, fallback)]


def require_managed_path(env, configs):
    if (not configs or env.context.get("_employee_cash_execution") is CASH_EXECUTION
            or env.user.has_group("base.group_system")):
        return
    if env["employee.rbac.register"].sudo().search_count([
        ("config_id", "in", configs.ids), ("enabled", "=", True),
    ], limit=1):
        raise AccessError(_("Use the Employee RBAC cash workspace for this register."))


class NativeConfig(models.Model):
    _inherit = "pos.config"

    rbac_native_visible = fields.Boolean(compute="_compute_rbac_native_visible", search="_search_rbac_native_visible")

    @api.model
    def _native_visibility_domain(self):
        if self.env.user.has_group("employee_rbac.group_operator"):
            return Domain.FALSE
        if self.env.user.has_group("base.group_system"):
            return Domain.TRUE
        registers = self.env["employee.rbac.register"].sudo().search([
            ("enabled", "=", True), ("runner_id", "!=", self.env.uid),
        ])
        return Domain("id", "not in", registers.config_id.ids)

    def _compute_rbac_native_visible(self):
        visible = self.sudo().filtered_domain(self._native_visibility_domain())
        for config in self:
            config.rbac_native_visible = config in visible

    @api.model
    def _search_rbac_native_visible(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        domain = self._native_visibility_domain()
        return domain if (True in value) == (operator == "in") else ~domain


class NativeSaleDetails(models.AbstractModel):
    _inherit = "report.point_of_sale.report_saledetails"

    @api.model
    def get_sale_details(self, date_start=False, date_stop=False, config_ids=False, session_ids=False, **kwargs):
        if self.env.user.has_group("employee_rbac.group_operator"):
            raise AccessError(_("Use the managed cash receipt for this operator."))
        self.env["pos.config"].browse(config_ids or []).check_access("read")
        self.env["pos.session"].browse(session_ids or []).check_access("read")
        return super().get_sale_details(date_start, date_stop, config_ids, session_ids, **kwargs)


class NativeSession(models.Model):
    _inherit = "pos.session"

    @api.model_create_multi
    def create(self, vals_list):
        configs = self.env["pos.config"].sudo().browse(relation_ids(self, vals_list, "config_id"))
        require_managed_path(self.env, configs)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.config"].sudo().browse(vals.get("config_id"))
        require_managed_path(self.env, self.sudo().config_id | target)
        return super().write(vals)

    def unlink(self):
        require_managed_path(self.env, self.sudo().config_id)
        return super().unlink()


class NativeOrder(models.Model):
    _inherit = "pos.order"

    @api.model_create_multi
    def create(self, vals_list):
        sessions = self.env["pos.session"].sudo().browse(relation_ids(self, vals_list, "session_id"))
        configs = self.env["pos.config"].sudo().browse([v.get("config_id") for v in vals_list if v.get("config_id")])
        require_managed_path(self.env, sessions.config_id | configs)
        return super().create(vals_list)

    def write(self, vals):
        orders = self.sudo()
        configs = orders.config_id | orders.lines.refunded_orderline_id.order_id.config_id
        if vals.get("session_id"):
            configs |= self.env["pos.session"].sudo().browse(vals["session_id"]).config_id
        if vals.get("config_id"):
            configs |= self.env["pos.config"].sudo().browse(vals["config_id"])
        require_managed_path(self.env, configs)
        return super().write(vals)

    def unlink(self):
        orders = self.sudo()
        require_managed_path(self.env, orders.config_id | orders.lines.refunded_orderline_id.order_id.config_id)
        return super().unlink()


class NativeOrderLine(models.Model):
    _inherit = "pos.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env["pos.order"].sudo().browse(relation_ids(self, vals_list, "order_id"))
        originals = self.sudo().browse(relation_ids(self, vals_list, "refunded_orderline_id"))
        require_managed_path(self.env, orders.config_id | originals.order_id.config_id)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.order"].sudo().browse(vals.get("order_id"))
        lines = self.sudo()
        originals = lines.refunded_orderline_id | lines.browse(vals.get("refunded_orderline_id"))
        require_managed_path(self.env, (lines.order_id | target | originals.order_id).config_id)
        return super().write(vals)

    def unlink(self):
        lines = self.sudo()
        require_managed_path(self.env, (lines.order_id | lines.refunded_orderline_id.order_id).config_id)
        return super().unlink()


class NativePayment(models.Model):
    _inherit = "pos.payment"

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env["pos.order"].sudo().browse(relation_ids(self, vals_list, "pos_order_id"))
        require_managed_path(self.env, orders.config_id)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.order"].sudo().browse(vals.get("pos_order_id"))
        require_managed_path(self.env, (self.sudo().pos_order_id | target).config_id)
        return super().write(vals)

    def unlink(self):
        require_managed_path(self.env, self.sudo().pos_order_id.config_id)
        return super().unlink()
