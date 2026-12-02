from odoo import _, api, models
from odoo.exceptions import AccessError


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
