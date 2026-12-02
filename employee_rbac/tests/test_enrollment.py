from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEnrollment(TransactionCase):
    def _user(self, login, groups, companies):
        return self.env["res.users"].sudo().with_context(no_reset_password=True).create({
            "name": login, "login": login, "group_ids": [Command.set(groups.ids)],
            "company_id": companies[0].id, "company_ids": [Command.set(companies.ids)],
        })

    def test_draft_ownership_and_publication(self):
        authors = self.env.ref("employee_rbac.group_author")
        owner = self._user("rbac.owner", authors, self.env.company)
        reviewer = self._user("rbac.reviewer", authors | self.env.ref("employee_rbac.group_publisher"), self.env.company)
        role = self.env["employee.rbac.role"].with_user(owner).create({"name": "Initial draft"})
        profile = self.env["employee.rbac.profile"].with_user(owner).create({"name": "Profile draft"})
        for revision in (role, profile):
            revision.write({"name": "Edited by author"})
            with self.assertRaises(AccessError):
                revision.with_user(reviewer).write({"name": "Proposed change"})
            with self.assertRaises(AccessError):
                revision.with_user(reviewer).unlink()

    def test_enrollment_company_boundary(self):
        company = self.env.company
        other = self.env["res.company"].sudo().create({"name": "Separate enrollment company"})
        assigner = self._user("rbac.local.admin", self.env.ref("employee_rbac.group_assigner"), company)
        operator = self.env.ref("employee_rbac.group_operator")
        members = [self._user("rbac.local", operator, company), self._user("rbac.remote", operator, other),
                   self._user("rbac.shared", operator, company | other)]
        enrollments = self.env["employee.rbac.enrollment"].sudo().create([{"user_id": u.id} for u in members])
        scoped = enrollments.with_user(assigner).with_context(allowed_company_ids=company.ids)
        self.assertEqual(scoped.search([("id", "in", scoped.ids)]), scoped[:1])
        with self.assertRaises(AccessError):
            scoped[1:].write({"suspended": True})
        self.assertFalse(any(enrollments.mapped("suspended")))

    def test_suspension_advances_generation(self):
        users = self.env["res.users"].sudo().with_context(no_reset_password=True)
        assigner_group = self.env.ref("employee_rbac.group_assigner")
        admin = users.create({
            "name": "RBAC Assignment Admin", "login": "rbac.assigner",
            "group_ids": [Command.set(assigner_group.ids)],
        })
        member = users.create({
            "name": "Managed Employee", "login": "rbac.employee",
            "group_ids": [Command.set(self.env.ref("employee_rbac.group_operator").ids)],
        })
        enrollment = self.env["employee.rbac.enrollment"].with_user(admin).create({"user_id": member.id})
        original_generation = enrollment.generation
        with self.assertRaises(AccessError):
            enrollment.with_user(member).write({"suspended": True})
        enrollment.write({"suspended": True})
        self.assertTrue(enrollment.suspended)
        self.assertEqual(enrollment.generation, original_generation + 1)
        with self.assertRaises(AccessError):
            enrollment.write({"generation": 0})
