from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class EmployeeAccess(models.TransientModel):
    _name = "employee.rbac.employee.access"
    _description = "Employee access workspace"
    _rec_name = "employee_id"

    employee_id = fields.Many2one("hr.employee.public", string="Employee", required=True)
    company_id = fields.Many2one(related="employee_id.company_id")
    user_id = fields.Many2one(related="employee_id.user_id", string="Odoo Account")
    scope_id = fields.Many2one("employee.rbac.scope", string="Operating Area")
    profile_id = fields.Many2one("employee.rbac.profile", string="Access Profile")
    starts_at = fields.Datetime(string="Valid From", default=fields.Datetime.now)
    ends_at = fields.Datetime(string="Valid Until")
    assignment_ids = fields.Many2many("employee.rbac.assignment", compute="_compute_access", string="Assigned Profiles")
    permissions_html = fields.Html(string="Permissions in This Area", compute="_compute_access")

    def _subject(self):
        self.ensure_one()
        employee = self.employee_id
        employee.check_access("read")
        user = employee.user_id
        if (not employee.active or employee.company_id not in self.env.companies or not user
                or not user.active or user.share or user.sudo().company_ids - self.env.companies
                or employee.company_id not in user.sudo().company_ids):
            raise AccessError(_("Select an active internal employee within your company authority."))
        return user

    def _check_scope(self):
        self.scope_id.check_access("read")
        if not self.scope_id or self.scope_id.company_id != self.company_id:
            raise ValidationError(_("Select an operating area in the employee's company."))

    @api.depends("employee_id", "scope_id")
    @api.depends_context("uid", "company")
    def _compute_access(self):
        for workspace in self:
            workspace.assignment_ids = False
            workspace.permissions_html = False
            if not workspace.employee_id:
                continue
            user = workspace._subject()
            enrollment = self.env["employee.rbac.enrollment"].search([("user_id", "=", user.id)], limit=1)
            if enrollment:
                workspace.assignment_ids = self.env["employee.rbac.assignment"].search([
                    ("enrollment_id", "=", enrollment.id), ("company_id", "=", workspace.company_id.id),
                ])
            if workspace.scope_id and workspace.scope_id.company_id == workspace.company_id:
                workspace._check_scope()
                workspace.permissions_html = workspace._permission_table(enrollment)

    def _permission_table(self, enrollment):
        rules = enrollment._current_permissions(self.scope_id) if enrollment else self.env["employee.rbac.permission"]
        rows = []
        for key, label in self.env["employee.rbac.permission"]._fields["operation"]._description_selection(self.env):
            matching = rules.filtered(lambda rule: rule.operation == key)
            effects = set(matching.mapped("effect"))
            if enrollment.suspended:
                decision = _("Suspended")
            elif "deny" in effects:
                decision = _("Denied")
            elif "allow" in effects:
                decision = _("Allowed")
            else:
                decision = _("No grant")
            roles = ", ".join(sorted(set(matching.role_id.mapped("name"))))
            rows.append(Markup("<tr><td>%s</td><td><strong>%s</strong></td><td>%s</td></tr>") % (label, decision, roles or "—"))
        if not rows:
            return _("Install a business integration to list its controlled operations.")
        return Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
            _("Operation"), _("RBAC policy"), _("Contributing roles"), Markup("").join(rows),
        )

    @api.onchange("employee_id")
    def _onchange_employee(self):
        if self.scope_id.company_id != self.company_id:
            self.scope_id = False

    def action_assign(self):
        self.ensure_one()
        self.check_access("write")
        user = self._subject()
        self._check_scope()
        if user == self.env.user:
            raise AccessError(_("A different administrator must assign your access."))
        self.profile_id.check_access("read")
        if not self.profile_id.published or not self.starts_at:
            raise ValidationError(_("Choose a published access profile and a start time."))
        # Serialize initial enrollment and duplicate grant checks for this identity.
        user.sudo().lock_for_update()
        enrollments = self.env["employee.rbac.enrollment"]
        enrollment = enrollments.search([("user_id", "=", user.id)], limit=1)
        if not enrollment:
            enrollment = enrollments.create({"user_id": user.id})
        if enrollment.suspended:
            raise AccessError(_("This employee's enrollment is suspended."))
        assignments = self.env["employee.rbac.assignment"]
        domain = [("enrollment_id", "=", enrollment.id), ("scope_id", "=", self.scope_id.id),
                  ("profile_id", "=", self.profile_id.id), ("revoked", "=", False),
                  "|", ("ends_at", "=", False), ("ends_at", ">", self.starts_at)]
        if self.ends_at:
            domain.append(("starts_at", "<", self.ends_at))
        if assignments.search_count(domain, limit=1):
            raise ValidationError(_("This profile is already assigned here for an overlapping period."))
        assignments.create({
            "enrollment_id": enrollment.id, "scope_id": self.scope_id.id, "profile_id": self.profile_id.id,
            "starts_at": self.starts_at, "ends_at": self.ends_at,
        })
        self.profile_id = False
        self.invalidate_recordset(["assignment_ids", "permissions_html"])
        return {"type": "ir.actions.act_window", "name": _("Employee Access"), "res_model": self._name,
                "res_id": self.id, "view_mode": "form", "target": "current"}
