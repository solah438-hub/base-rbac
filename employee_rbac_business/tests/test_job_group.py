from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("-at_install", "post_install")
class TestBusinessJobs(TransactionCase):
    def test_employee_job_access(self):
        admin = new_test_user(self.env, login="jobs.admin", groups="base.group_system,employee_rbac.group_assigner")
        assigner = new_test_user(self.env, login="jobs.assigner", groups="employee_rbac.group_assigner")
        staff = new_test_user(self.env, login="jobs.staff", groups="base.group_user")
        employee = self.env["hr.employee"].create({"name": "Sales employee", "user_id": staff.id})
        job = self.env.ref("employee_rbac_business.job_sales_rep")
        desk = self.env["employee.rbac.employee.access"].with_user(admin).create({
            "employee_id": employee.id, "selected_job_id": job.id,
        })
        self.assertNotIn(job, staff.group_ids)
        desk.action_add_job()
        self.assertIn(job, desk.job_group_ids)
        self.assertTrue(staff.has_group("sales_team.group_sale_salesman"))
        self.assertFalse(staff.has_group("sales_team.group_sale_manager"))
        order = self.env["sale.order"].with_user(staff).create({"partner_id": staff.partner_id.id, "user_id": staff.id})
        self.assertEqual(order.state, "draft")
        desk.action_remove_job()
        self.assertNotIn(job, staff.group_ids)
        self.assertFalse(staff.has_group("sales_team.group_sale_salesman"))
        limited = self.env["employee.rbac.employee.access"].with_user(assigner).create({"employee_id": employee.id})
        with self.assertRaises(AccessError):
            limited.action_add_job()

    def test_editable_presets_and_independent_grants(self):
        from odoo.fields import Command

        groups = self.env["res.groups"].sudo()
        for key, native in [
            ("sales_rep", "sales_team.group_sale_salesman"),
            ("sales_lead", "sales_team.group_sale_salesman_all_leads"),
            ("buyer", "purchase.group_purchase_user"),
            ("warehouse", "stock.group_stock_user"),
            ("billing", "account.group_account_invoice"),
        ]:
            job = self.env.ref("employee_rbac_business.job_" + key).sudo()
            self.assertIn(self.env.ref(native), job.implied_ids)
            self.assertTrue(job.rbac_job_group)
        staff = new_test_user(self.env, login="jobs.independent", groups="stock.group_stock_user")
        salesman = self.env.ref("sales_team.group_sale_salesman")
        custom = groups.create({"name": "Combined field role", "rbac_job_group": True,
                                "implied_ids": [Command.link(salesman.id)]})
        staff.sudo().write({"group_ids": [Command.link(custom.id)]})
        self.assertTrue(staff.has_group("sales_team.group_sale_salesman"))
        custom.write({"implied_ids": [Command.unlink(salesman.id)]})
        self.assertFalse(staff.has_group("sales_team.group_sale_salesman"))
        staff.sudo().write({"group_ids": [Command.unlink(custom.id)]})
        self.assertTrue(staff.has_group("stock.group_stock_user"))
