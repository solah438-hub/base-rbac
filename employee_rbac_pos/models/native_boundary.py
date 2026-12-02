from odoo import _, api, models
from odoo.exceptions import AccessError


CASH_EXECUTION = object()


def require_managed_path(env, configs):
    if (not configs or env.context.get("_employee_cash_execution") is CASH_EXECUTION
            or env.user.has_group("base.group_system")):
        return
    if env["employee.rbac.register"].sudo().search_count([
        ("config_id", "in", configs.ids), ("enabled", "=", True),
    ], limit=1):
        raise AccessError(_("Use the Employee RBAC cash workspace for this register."))


class NativeSession(models.Model):
    _inherit = "pos.session"

    @api.model_create_multi
    def create(self, vals_list):
        fallback = self.env.context.get("default_config_id")
        configs = self.env["pos.config"].sudo().browse([
            value.get("config_id") or fallback for value in vals_list if value.get("config_id") or fallback
        ])
        require_managed_path(self.env, configs)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.config"].sudo().browse(vals.get("config_id"))
        require_managed_path(self.env, self.sudo().config_id | target)
        return super().write(vals)


class NativeOrder(models.Model):
    _inherit = "pos.order"

    @api.model_create_multi
    def create(self, vals_list):
        sessions = self.env["pos.session"].sudo().browse([v.get("session_id") for v in vals_list if v.get("session_id")])
        configs = self.env["pos.config"].sudo().browse([v.get("config_id") for v in vals_list if v.get("config_id")])
        require_managed_path(self.env, sessions.config_id | configs)
        return super().create(vals_list)

    def write(self, vals):
        configs = self.sudo().config_id
        if vals.get("session_id"):
            configs |= self.env["pos.session"].sudo().browse(vals["session_id"]).config_id
        if vals.get("config_id"):
            configs |= self.env["pos.config"].sudo().browse(vals["config_id"])
        require_managed_path(self.env, configs)
        return super().write(vals)

    def unlink(self):
        require_managed_path(self.env, self.sudo().config_id)
        return super().unlink()


class NativeOrderLine(models.Model):
    _inherit = "pos.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        default_order = self.env.context.get("default_order_id")
        orders = self.env["pos.order"].sudo().browse([
            v.get("order_id", default_order) for v in vals_list if v.get("order_id", default_order)
        ])
        require_managed_path(self.env, orders.config_id)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.order"].sudo().browse(vals.get("order_id"))
        require_managed_path(self.env, (self.sudo().order_id | target).config_id)
        return super().write(vals)

    def unlink(self):
        require_managed_path(self.env, self.sudo().order_id.config_id)
        return super().unlink()


class NativePayment(models.Model):
    _inherit = "pos.payment"

    @api.model_create_multi
    def create(self, vals_list):
        default_order = self.env.context.get("default_pos_order_id")
        orders = self.env["pos.order"].sudo().browse([
            v.get("pos_order_id", default_order) for v in vals_list if v.get("pos_order_id", default_order)
        ])
        require_managed_path(self.env, orders.config_id)
        return super().create(vals_list)

    def write(self, vals):
        target = self.env["pos.order"].sudo().browse(vals.get("pos_order_id"))
        require_managed_path(self.env, (self.sudo().pos_order_id | target).config_id)
        return super().write(vals)

    def unlink(self):
        require_managed_path(self.env, self.sudo().pos_order_id.config_id)
        return super().unlink()
