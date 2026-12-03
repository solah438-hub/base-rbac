from math import isfinite

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain

from .native_boundary import CASH_EXECUTION
from odoo.addons.employee_rbac.models.policy import Profile, Role


class POSPermission(models.Model):
    _inherit = "employee.rbac.permission"

    @api.model
    def _publish_shipped_profiles(self):
        if not self.env.su:
            raise AccessError(_("Only the module installer can initialize shipped policy."))
        for key in ("pos_cashier", "pos_counter", "pos_supervisor"):
            role = self.env.ref("employee_rbac_pos.role_" + key)
            profile = self.env.ref("employee_rbac_pos.profile_" + key)
            if not role.published:
                super(Role, role).write({"published": True})
            if not profile.published:
                super(Profile, profile).write({"published": True})

    @api.model
    def _operations(self):
        return super()._operations() + [
            ("pos_sale", "Sell for cash"),
            ("pos_refund", "Refund a cash sale"),
            ("pos_approve", "Approve a cash refund"),
        ]


class Register(models.Model):
    _name = "employee.rbac.register"
    _description = "Controlled cash register"
    _check_company_auto = True

    name = fields.Char(required=True)
    scope_id = fields.Many2one("employee.rbac.scope", required=True, ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="scope_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    config_id = fields.Many2one("pos.config", required=True, ondelete="restrict", check_company=True,
                               groups="base.group_system")
    runner_id = fields.Many2one("res.users", required=True, ondelete="restrict", groups="base.group_system",
                                help="Dedicated single-company technical POS user.")
    allowed_user_ids = fields.Many2many("res.users", groups="base.group_system", string="Named Users")
    approval_threshold = fields.Monetary(required=True)
    refund_cap = fields.Monetary(required=True)
    enabled = fields.Boolean(default=False)
    operator_visible = fields.Boolean(compute="_compute_operator_visible", search="_search_operator_visible")
    revision = fields.Integer(default=0, readonly=True, copy=False)
    item_ids = fields.One2many("employee.rbac.register.item", "register_id")
    _unique_scope = models.Constraint("UNIQUE(scope_id)", "One register per operating area.")
    _unique_config = models.Constraint("UNIQUE(config_id)", "One managed register per POS configuration.")
    _valid_thresholds = models.Constraint(
        "CHECK(approval_threshold >= 0 AND refund_cap >= approval_threshold)",
        "Refund cap must be at least the nonnegative approval threshold.",
    )

    @api.constrains("approval_threshold", "refund_cap")
    def _check_finite_limits(self):
        if any(not isfinite(register.approval_threshold) or not isfinite(register.refund_cap) for register in self):
            raise ValidationError(_("Enter finite refund limits."))

    @api.model
    def _operator_domain(self):
        user = self.env.user
        operator = self.env.ref("employee_rbac.group_operator")
        if (not user.active or user.share or not user.has_group("employee_rbac.group_operator")
                or user.sudo().all_group_ids - operator.all_implied_ids):
            return Domain.FALSE
        # Resolve grants at query time, including expiry, across this user's selected companies.
        employees = self.env["hr.employee"].sudo().search([
            ("user_id", "=", user.id), ("company_id", "in", self.env.companies.ids), ("active", "=", True),
        ])
        companies = [company.id for company, members in employees.grouped("company_id").items() if len(members) == 1]
        now = fields.Datetime.now()
        assignments = self.env["employee.rbac.assignment"].sudo().search([
            ("enrollment_id.user_id", "=", user.id), ("enrollment_id.suspended", "=", False),
            ("company_id", "in", companies), ("revoked", "=", False), ("starts_at", "<=", now),
            "|", ("ends_at", "=", False), ("ends_at", ">", now),
        ])
        return (Domain("scope_id", "in", assignments.scope_id.ids)
                & Domain("enabled", "=", True) & Domain("allowed_user_ids", "in", [user.id]))

    def _compute_operator_visible(self):
        visible = self.sudo().filtered_domain(self._operator_domain())
        for register in self:
            register.operator_visible = register in visible

    @api.model
    def _search_operator_visible(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        domain = self._operator_domain()
        return domain if (True in value) == (operator == "in") else ~domain

    def write(self, vals):
        if {"scope_id", "config_id", "revision"} & vals.keys():
            raise AccessError(_("Create a new managed register to change its operating area or POS."))
        self.lock_for_update()
        for register in self:
            super(Register, register).write(dict(vals, revision=register.revision + 1))
        return True

    def _authorize(self, operation):
        self.ensure_one()
        user = self.env.user
        operator = self.env.ref("employee_rbac.group_operator")
        if not user.has_group("employee_rbac.group_operator") or user.sudo().all_group_ids - operator.all_implied_ids:
            raise AccessError(_("Use a dedicated named register operator with the pilot group only."))
        self.check_access("read")
        register = self.sudo()
        register.lock_for_update()
        if not register.enabled or register.company_id != self.env.company or user not in register.allowed_user_ids:
            raise AccessError(_("The register is unavailable for this user and company."))
        return self.env["employee.rbac.enrollment"]._authorize(user, register.scope_id, operation)

    def _execution_session(self):
        self.ensure_one()
        register = self.sudo()
        runner = register.runner_id
        native_group = self.env.ref("point_of_sale.group_pos_user")
        allowed_groups = native_group.all_implied_ids | self.env.ref("base.group_user").all_implied_ids
        if (runner.id == SUPERUSER_ID or not runner.active or runner.share or runner.company_ids != register.company_id
                or not runner.has_group("point_of_sale.group_pos_user")
                or runner.all_group_ids - allowed_groups
                or self.env["employee.rbac.enrollment"].sudo().search_count([("user_id", "=", runner.id)])):
            raise ValidationError(_("Configure a dedicated, single-company native POS user."))
        config = register.config_id.with_user(runner).with_context(
            {}, allowed_company_ids=register.company_id.ids, _employee_cash_execution=CASH_EXECUTION,
        )
        config.check_access("read")
        config.lock_for_update()
        if ("module_pos_hr" in config._fields and config.sudo().module_pos_hr
                or config.cash_rounding or config.use_presets or not config.pricelist_id
                or config.currency_id != register.currency_id or not config.invoice_journal_id):
            raise ValidationError(_("This pilot requires a plain same-currency POS with a pricelist and invoice journal."))
        session = config.current_session_id
        if not session or session.state != "opened" or session.rescue:
            raise ValidationError(_("Open the configured POS session before processing cash."))
        session.check_access("read")
        session.lock_for_update()
        cash = config.payment_method_ids.filtered(lambda method: method.is_cash_count and not method.split_transactions)
        if len(cash) != 1:
            raise ValidationError(_("Configure exactly one cash payment method without split transactions."))
        return session, cash


class RegisterItem(models.Model):
    _name = "employee.rbac.register.item"
    _description = "Managed register catalogue item"
    _check_company_auto = True

    name = fields.Char(required=True)
    register_id = fields.Many2one("employee.rbac.register", required=True, ondelete="cascade", check_company=True)
    company_id = fields.Many2one(related="register_id.company_id", store=True, index=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", check_company=True,
                                groups="base.group_system")

    def write(self, vals):
        if {"register_id", "product_id"} & vals.keys():
            raise AccessError(_("Add a new catalogue item to change the register or product."))
        return super().write(vals)
