from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEnrollment(TransactionCase):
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
