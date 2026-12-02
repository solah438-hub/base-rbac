from odoo import http
from odoo.http import request
from odoo.addons.point_of_sale.controllers.main import PosController


class EmployeePosController(PosController):
    @http.route()
    def pos_web(self, config_id=False, from_backend=False, subpath=None, **kw):
        if request.env.user.has_group("employee_rbac.group_operator"):
            return request.not_found()
        return super().pos_web(config_id=config_id, from_backend=from_backend, subpath=subpath, **kw)
