from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command


class JobGroup(models.Model):
    _inherit = "res.groups"

    rbac_job_group = fields.Boolean(string="Employee Job Group", groups="base.group_system")


class EmployeeAccess(models.TransientModel):
    _inherit = "employee.rbac.employee.access"

    selected_job_id = fields.Many2one("res.groups", string="Job Group", groups="base.group_system")
    job_group_ids = fields.Many2many("res.groups", compute="_compute_jobs", string="Direct Job Groups",
                                     groups="base.group_system")
    job_access_ids = fields.Many2many("res.groups", related="selected_job_id.implied_ids",
                                      string="Included Odoo Groups", groups="base.group_system")

    @api.depends("employee_id", "employee_id.user_id.group_ids")
    @api.depends_context("uid", "company")
    def _compute_jobs(self):
        for workspace in self:
            workspace.job_group_ids = (workspace._subject().group_ids.filtered("rbac_job_group")
                                       if workspace.employee_id else False)

    def _change_job(self, add):
        self.ensure_one()
        self.check_access("write")
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Settings access is required to change native Odoo job groups."))
        user = self._subject()
        if user == self.env.user:
            raise AccessError(_("A different administrator must change your job groups."))
        job = self.selected_job_id
        if not job or not job.rbac_job_group:
            raise ValidationError(_("Select an employee job group."))
        user.check_access("write")
        user.lock_for_update()
        if add and self.env.ref("employee_rbac.group_operator") in user.all_group_ids:
            raise ValidationError(_("Use a separate named account for the dedicated managed POS operator."))
        user.write({"group_ids": [(Command.link if add else Command.unlink)(job.id)]})
        self.env["employee.rbac.event"]._record("native_job_added" if add else "native_job_removed", self.employee_id)
        self.invalidate_recordset(["job_group_ids"])
        return {"type": "ir.actions.act_window", "name": _("Employee Access"), "res_model": self._name,
                "res_id": self.id, "view_mode": "form", "target": "current"}

    def action_add_job(self):
        return self._change_job(True)

    def action_remove_job(self):
        return self._change_job(False)
