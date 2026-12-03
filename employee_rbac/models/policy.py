from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain


class Enrollment(models.Model):
    _name = "employee.rbac.enrollment"
    _description = "Managed employee identity"
    _rec_name = "user_id"

    user_id = fields.Many2one("res.users", required=True, ondelete="restrict", index=True)
    suspended = fields.Boolean()
    within_admin_companies = fields.Boolean(compute="_compute_within_admin_companies", search="_search_within_admin_companies")
    _unique_user = models.Constraint("UNIQUE(user_id)", "User is already enrolled.")

    def _compute_within_admin_companies(self):
        companies = self.env.companies
        for enrollment in self:
            user = enrollment.sudo().user_id
            enrollment.within_admin_companies = not user.share and not (user.company_ids - companies)

    @api.model
    def _search_within_admin_companies(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        # A target's other companies may themselves be hidden from the administrator.
        outside = Domain("id", "not in", self.env.companies.ids)
        users = Domain("share", "=", False) & Domain("company_ids", "not any!", outside)
        eligible = Domain("user_id", "any!", users)
        return eligible if (True in value) == (operator == "in") else ~eligible

    @api.ondelete(at_uninstall=False)
    def _keep_enrollment(self):
        raise AccessError(_("Suspend the enrollment to revoke its access."))


class Scope(models.Model):
    _name = "employee.rbac.scope"
    _description = "Managed operating area"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)

    def write(self, vals):
        if "company_id" in vals:
            raise AccessError(_("Create a new scope for another company."))
        return super().write(vals)


class Role(models.Model):
    _name = "employee.rbac.role"
    _description = "Employee role revision"

    name = fields.Char(required=True)
    author_id = fields.Many2one("res.users", required=True, readonly=True)
    published = fields.Boolean(readonly=True, copy=False)
    inherited_ids = fields.Many2many(
        "employee.rbac.role", "employee_rbac_inheritance", "role_id", "inherited_id",
        string="Inherited Roles", domain=[("published", "=", True)],
    )
    permission_ids = fields.One2many("employee.rbac.permission", "role_id")
    permission_revision = fields.Integer(default=0, readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([
            dict(vals, author_id=self.env.uid, published=False, permission_revision=0) for vals in vals_list
        ])

    def _check_draft(self, *, editing=True):
        self.lock_for_update()
        if any(self.mapped("published")):
            raise AccessError(_("Published role revisions are immutable."))
        if editing and any(role.author_id != self.env.user for role in self):
            raise AccessError(_("Only the author can change a draft role or its permissions."))

    def write(self, vals):
        if {"author_id", "published", "permission_revision"} & vals.keys():
            raise AccessError(_("Use the publication action."))
        self._check_draft()
        return super().write(vals)

    def _permission_changed(self):
        self._check_draft()
        for role in self:
            super(Role, role).write({"permission_revision": role.permission_revision + 1})

    def action_new_revision(self):
        self.ensure_one()
        self.check_access("read")
        revision = self.copy({"permission_ids": [fields.Command.create({
            "operation": p.operation, "effect": p.effect, "scope_id": p.scope_id.id,
        }) for p in self.permission_ids]})
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": revision.id,
                "view_mode": "form", "target": "current"}

    @api.ondelete(at_uninstall=False)
    def _keep_published(self):
        self._check_draft()

    def action_publish(self):
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group("employee_rbac.group_publisher") or self.author_id == self.env.user:
            raise AccessError(_("A separate publisher must publish the role."))
        self.sudo()._check_draft(editing=False)
        if any(not role.published for role in self.inherited_ids):
            raise ValidationError(_("Publish inherited roles first."))
        if not self.permission_ids and not self.inherited_ids:
            raise ValidationError(_("Add a permission or inherit a published role."))
        super(Role, self.sudo()).write({"published": True})
        self.env["employee.rbac.event"]._record("role_published", self)


class Permission(models.Model):
    _name = "employee.rbac.permission"
    _description = "Scoped operation permission"

    role_id = fields.Many2one("employee.rbac.role", required=True, ondelete="cascade")
    operation = fields.Selection(selection="_operations", required=True)
    effect = fields.Selection([("allow", "Allow"), ("deny", "Deny")], required=True)
    scope_id = fields.Many2one("employee.rbac.scope", ondelete="restrict",
                               help="Leave empty to inherit the assignment scope.")

    @api.model
    def _operations(self):
        return []

    @api.model_create_multi
    def create(self, vals_list):
        self.env["employee.rbac.role"].browse([vals["role_id"] for vals in vals_list])._permission_changed()
        return super().create(vals_list)

    def write(self, vals):
        if "role_id" in vals:
            raise AccessError(_("Add a new permission to change its role."))
        self.role_id._permission_changed()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _keep_published(self):
        self.role_id._permission_changed()


class Profile(models.Model):
    _name = "employee.rbac.profile"
    _description = "Employee access profile revision"

    name = fields.Char(required=True)
    role_ids = fields.Many2many("employee.rbac.role", required=True, domain=[("published", "=", True)])
    author_id = fields.Many2one("res.users", required=True, readonly=True)
    published = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([
            dict(vals, author_id=self.env.uid, published=False) for vals in vals_list
        ])

    def _check_draft_owner(self):
        self.lock_for_update()
        if any(profile.published or profile.author_id != self.env.user for profile in self):
            raise AccessError(_("Only the author can change a draft profile."))

    def action_new_revision(self):
        self.ensure_one()
        self.check_access("read")
        revision = self.copy({"role_ids": [fields.Command.set(self.role_ids.ids)]})
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": revision.id,
                "view_mode": "form", "target": "current"}

    def write(self, vals):
        self._check_draft_owner()
        if {"author_id", "published"} & vals.keys():
            raise AccessError(_("Use the publication action."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _keep_published(self):
        self._check_draft_owner()

    def action_publish(self):
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group("employee_rbac.group_publisher") or self.author_id == self.env.user:
            raise AccessError(_("A separate publisher must publish the profile."))
        self.lock_for_update()
        if self.published or not self.role_ids or any(not role.published for role in self.role_ids):
            raise ValidationError(_("Select published roles on a draft profile."))
        super(Profile, self.sudo()).write({"published": True})
        self.env["employee.rbac.event"]._record("profile_published", self)


class Assignment(models.Model):
    _name = "employee.rbac.assignment"
    _description = "Employee profile assignment"
    _check_company_auto = True

    enrollment_id = fields.Many2one("employee.rbac.enrollment", required=True, ondelete="restrict", index=True)
    profile_id = fields.Many2one("employee.rbac.profile", required=True, ondelete="restrict")
    scope_id = fields.Many2one("employee.rbac.scope", required=True, ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="scope_id.company_id", store=True, index=True)
    starts_at = fields.Datetime(required=True, default=fields.Datetime.now)
    ends_at = fields.Datetime()
    revoked = fields.Boolean()

    def action_revoke(self):
        self.write({"revoked": True})
        return True

    @api.constrains("profile_id", "starts_at", "ends_at", "enrollment_id", "scope_id")
    def _check_assignment(self):
        for assignment in self:
            if (not assignment.profile_id.published
                    or assignment.ends_at and assignment.ends_at <= assignment.starts_at
                    or assignment.company_id not in assignment.enrollment_id.user_id.company_ids):
                raise ValidationError(_("A published profile, valid dates and company membership are required."))
            if assignment.enrollment_id.user_id.id == self.env.uid:
                raise AccessError(_("You cannot assign your own access."))

    @api.model_create_multi
    def create(self, vals_list):
        enrollments = self.env["employee.rbac.enrollment"].browse([vals["enrollment_id"] for vals in vals_list])
        enrollments._policy_changed()
        return super().create(vals_list)

    def write(self, vals):
        self.check_access("write")
        if set(vals) != {"revoked"} or vals["revoked"] is not True:
            raise AccessError(_("Revoke this assignment and create a replacement."))
        if self.env.user in self.enrollment_id.user_id:
            raise AccessError(_("A separate administrator must change your access."))
        self.enrollment_id._policy_changed()
        return super().write(vals)


class EnrollmentPolicy(models.Model):
    _inherit = "employee.rbac.enrollment"

    generation = fields.Integer(default=0, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([dict(vals, generation=0) for vals in vals_list])

    def write(self, vals):
        self.check_access("write")
        if set(vals) != {"suspended"} or self.env.user in self.user_id:
            raise AccessError(_("Only a separate administrator can suspend an enrollment."))
        self._policy_changed()
        return super().write(vals)

    def _policy_changed(self):
        self.check_access("write")
        records = self.sudo().sorted("id")
        records.lock_for_update()
        for record in records:
            super(EnrollmentPolicy, record).write({"generation": record.generation + 1})

    @api.model
    def _authorize(self, user, scope, operation):
        scope.ensure_one()
        company = scope.company_id
        enrollment = self.sudo().search([("user_id", "=", user.id)], limit=1)
        if not enrollment or user.share or not user.active or company not in user.company_ids:
            raise AccessError(_("Employee is ineligible for this operating area."))
        enrollment.lock_for_update()
        if enrollment.suspended:
            raise AccessError(_("Employee access is suspended."))
        employee = self.env["hr.employee"].sudo().search([
            ("user_id", "=", user.id), ("company_id", "=", company.id), ("active", "=", True),
        ], limit=2)
        if len(employee) != 1:
            raise AccessError(_("An active employee mapping is required."))
        permissions = enrollment._current_permissions(scope)
        effects = set(permissions.filtered(lambda rule: rule.operation == operation).mapped("effect"))
        if effects != {"allow"}:
            raise AccessError(_("This operation is outside your assigned permissions."))
        return enrollment

    def _current_permissions(self, scope):
        self.ensure_one()
        now = fields.Datetime.now()
        assignments = self.env["employee.rbac.assignment"].sudo().search([
            ("enrollment_id", "=", self.id), ("scope_id", "=", scope.id),
            ("revoked", "=", False), ("starts_at", "<=", now),
            "|", ("ends_at", "=", False), ("ends_at", ">", now),
        ])
        visited = self.env["employee.rbac.role"].sudo()
        roles = assignments.profile_id.role_ids
        while roles:
            visited |= roles
            roles = roles.inherited_ids - visited
        return visited.permission_ids.filtered(lambda rule: not rule.scope_id or rule.scope_id == scope)


class AuditEvent(models.Model):
    _name = "employee.rbac.event"
    _description = "Employee access event"
    _order = "id desc"

    name = fields.Char(required=True)
    user_id = fields.Many2one("res.users", required=True)
    company_id = fields.Many2one("res.company", required=True)
    reference = fields.Char(required=True)

    @api.model
    def _record(self, name, record):
        return self.sudo().create({
            "name": name, "user_id": self.env.uid,
            "company_id": (record.company_id if "company_id" in record._fields else self.env.company).id,
            "reference": f"{record._name},{record.id}",
        })
