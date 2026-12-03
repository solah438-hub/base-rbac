from urllib.parse import parse_qs, urlsplit

from odoo import http
from odoo.http import request
from odoo.addons.point_of_sale.controllers.main import PosController
from odoo.addons.point_of_sale.controllers.customer_display import PosCustomerDisplay


class EmployeePosController(PosController):
    @http.route()
    def pos_web(self, config_id=False, from_backend=False, subpath=None, **kw):
        if request.env.user.has_group("employee_rbac.group_operator"):
            return request.not_found()
        if config_id:
            try:
                config = request.env["pos.config"].browse(int(config_id))
            except (TypeError, ValueError):
                return request.not_found()
            if not config.has_access("read"):
                return request.not_found()
        return super().pos_web(config_id=config_id, from_backend=from_backend, subpath=subpath, **kw)

    def _managed_ticket(self, field, value):
        return value and request.env["employee.rbac.cash.transaction"].sudo().search_count(
            [("native_order_id." + field, "=", value)], limit=1,
        )

    @http.route()
    def invoice_request_screen(self, **kwargs):
        if self._managed_ticket("uuid", kwargs.get("order_uuid")):
            return request.not_found()
        response = super().invoice_request_screen(**kwargs)
        location = urlsplit(response.headers.get("Location", ""))
        if location.path == "/pos/ticket/validate":
            token = parse_qs(location.query).get("access_token", [""])[0]
            if self._managed_ticket("access_token", token):
                return request.not_found()
        return response

    @http.route()
    def show_ticket_validation_screen(self, access_token="", **kwargs):
        if self._managed_ticket("access_token", access_token):
            return request.not_found()
        return super().show_ticket_validation_screen(access_token=access_token, **kwargs)


class EmployeeCustomerDisplay(PosCustomerDisplay):
    @http.route()
    def pos_customer_display(self, id_, device_uuid, **kw):
        try:
            config_id = int(id_)
        except (TypeError, ValueError):
            return request.not_found()
        if request.env["employee.rbac.register"].sudo().search_count([
            ("enabled", "=", True), ("config_id", "=", config_id),
        ], limit=1):
            return request.not_found()
        return super().pos_customer_display(id_, device_uuid, **kw)
