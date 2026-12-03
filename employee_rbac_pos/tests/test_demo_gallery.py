import base64
import time
from pathlib import Path

import requests

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from .test_cash_workflow import CashRegisterFixture


@tagged("-at_install", "post_install", "demo_capture")
class TestDemoGallery(CashRegisterFixture, HttpCase):
    def test_capture_cash_workflow(self):
        self.company.sudo().name = "Market Street Co."
        self.ten_dollars_no_tax.sudo().name = "House Coffee"
        self.register.sudo().runner_id.name = "Register Service"
        self.unassigned.sudo().name = "Relief Cashier"
        self.cashier.sudo().name = "Avery Lane"
        self.manager.sudo().name = "Morgan Reed"
        self.register.sudo().name = "Market Street Register"
        self.item.sudo().name = "House Coffee"
        settings = self._user("demo.settings", "base.group_system", employee=False)
        settings.sudo().write({"name": "Store Administrator", "group_ids": [Command.link(self.env.ref("employee_rbac.group_assigner").id)]})
        author = self.env["res.users"].sudo().search([("login", "=", "pilot.author")], limit=1)
        author.name = "Casey Brooks"
        role = self.env["employee.rbac.role"].sudo().search([("name", "=", "Cashier"), ("author_id", "=", author.id)], limit=1)
        self.assertTrue(role)
        publisher = self.env["res.users"].sudo().search([("login", "=", "pilot.publisher")], limit=1)
        audit_user = self._user("demo.auditor", "employee_rbac.group_auditor", employee=False)
        scope = self.register.sudo().scope_id
        self.env["employee.rbac.scope"].with_user(self.assigner).create({"name": "Warehouse Counter", "company_id": self.company.id})
        enrollments = self.env["employee.rbac.enrollment"].with_user(self.assigner)
        enrollments.create({"user_id": self.unassigned.id}).write({"suspended": True})
        assignment = self.env["employee.rbac.assignment"].with_user(self.assigner).search([
            ("scope_id", "=", scope.id), ("enrollment_id.user_id", "=", self.cashier.id),
        ], limit=1)
        self.assertTrue(assignment)
        profile = assignment.profile_id
        restricted = self.env["employee.rbac.role"].with_user(author).create({
            "name": "Sales Only at Register A1",
            "permission_ids": [Command.create({"operation": op, "effect": effect, "scope_id": scope.id})
                               for op, effect in [("pos_sale", "allow"), ("pos_refund", "deny"), ("pos_approve", "deny")]],
        })
        restricted.with_user(publisher).action_publish()
        sale = self._sale(6)
        refund = self._transaction(kind="refund", original_id=sale.id)
        refund.action_prepare()
        self.assertEqual((sale.amount, refund.state), (60, "pending"))

        driver = requests.Session()
        url = "http://127.0.0.1:9515/session"
        response = driver.post(url, json={"capabilities": {"alwaysMatch": {
            "browserName": "chrome", "goog:chromeOptions": {"args": [
                "--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-background-networking",
                "--window-size=1440,960", "--force-device-scale-factor=1", "--lang=en-US",
            ]}
        }}}, timeout=60)
        response.raise_for_status()
        endpoint = url + "/" + response.json()["value"]["sessionId"]
        self.addCleanup(driver.delete, endpoint, timeout=10)
        images = Path("/gallery")

        def post(path, payload):
            res = driver.post(endpoint + path, json=payload, timeout=120)
            if not res.ok:
                self.fail("Chrome command failed: " + res.json()["value"]["message"][:400])
            return res.json()["value"]

        def capture(name, user, path, selector, expected, review_reference=None, tab=None):
            session = self.authenticate(user.login, user.login)
            self.cr.flush()
            self.cr.clear()
            with self.allow_requests():
                cookies = {"session_id": session.sid, **dict(self.opener.cookies)}
                for key, value in cookies.items():
                    post("/goog/cdp/execute", {"cmd": "Network.setCookie", "params": {
                        "name": key, "value": value, "url": self.base_url() + "/", "path": "/",
                    }})
                post("/url", {"url": self.base_url() + path})
                def element(xpath):
                    until = time.monotonic() + 85
                    while time.monotonic() < until:
                        matches = post("/elements", {"using": "xpath", "value": xpath})
                        for match in matches:
                            elem = next(iter(match.values()))
                            shown = driver.get(endpoint + f"/element/{elem}/displayed", timeout=15)
                            if shown.ok and shown.json()["value"]:
                                return "/element/" + elem
                        time.sleep(0.4)
                    self.fail("Missing browser control: " + xpath)

                if tab:
                    link = element("//a[normalize-space(.)='" + tab + "'] | //button[normalize-space(.)='" + tab + "']")
                    post(link + "/click", {})
                if review_reference:
                    menu = element("//a[normalize-space(.)='Review Cash Refund'] | //button[normalize-space(.)='Review Cash Refund']")
                    post(menu + "/click", {})
                    field = element("//*[contains(@class,'modal')]//*[@name='reference']//input")
                    post(field + "/value", {"text": review_reference, "value": list(review_reference)})
                    review = element("//button[@name='action_review']")
                    post(review + "/click", {})
                until = time.monotonic() + 85
                ready = """const panel = document.querySelector(arguments[0]);
                    const visible = element => !!element.getClientRects().length;
                    const text = (panel?.innerText || '') + ' ' + [...(panel?.querySelectorAll('input') || [])]
                        .filter(visible).map(el => el.value).join(' ');
                    return !!panel && visible(panel) && arguments[1].every(word => text.includes(word))
                        && !document.querySelector('.o_error_dialog') && document.fonts.status === 'loaded';"""
                while time.monotonic() < until:
                    if post("/execute/sync", {"script": ready, "args": [selector, expected]}):
                        break
                    time.sleep(0.4)
                else:
                    summary = post("/execute/sync", {"script": "return document.body.innerText.slice(0,1200)", "args": []})
                    self.fail(f"{name} did not display its expected record: {summary}")
                time.sleep(0.6)
                picture = driver.get(endpoint + "/screenshot", timeout=20)
                picture.raise_for_status()
                data = base64.b64decode(picture.json()["value"], validate=True)
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                (images / (name + ".png")).write_bytes(data)
                if review_reference:
                    approve = element("//button[@name='action_approve']")
                    post(approve + "/click", {})
                    until = time.monotonic() + 30
                    while time.monotonic() < until:
                        if not post("/execute/sync", {"script": "return !!document.querySelector('.modal.show')", "args": []}):
                            break
                        time.sleep(0.3)

        def form(xmlid, record):
            return f"/odoo/action-{self.env.ref(xmlid).id}/{record.id}"

        def listing(xmlid):
            return f"/odoo/action-{self.env.ref(xmlid).id}"

        capture("employee-enrollments", self.assigner, listing("employee_rbac.action_enrollment"),
                ".o_list_view", ["Avery Lane", "Morgan Reed", "Relief Cashier", "Suspended"])
        capture("operating-areas", self.assigner, listing("employee_rbac.action_scope"),
                ".o_list_view", ["Register A1", "Warehouse Counter", "Market Street Co."])
        capture("access-profile", author, form("employee_rbac.action_profile", profile),
                ".o_form_view", ["Cashier", "Casey Brooks", "Published"])
        capture("scoped-assignment", self.assigner, form("employee_rbac.action_assignment", assignment),
                ".o_form_view", ["Cashier", "Register A1", "Market Street Co."])
        capture("operation-controls", author, form("employee_rbac.action_role", restricted),
                ".o_form_view", ["Sell for cash", "Refund a cash sale", "Approve a cash refund", "Deny", "Register A1"])
        capture("cashier-workspace", self.cashier, listing("employee_rbac_pos.action_transaction"),
                ".o_list_view", ["Market Street Register", "Completed", "Pending Approval"])
        capture("pending-approval", self.cashier, form("employee_rbac_pos.action_transaction", refund),
                ".o_form_view", ["Pending Approval", "Full Refund"])
        capture("role-permissions", author, form("employee_rbac.action_role", role),
                ".o_form_view", ["Cashier", "Refund a cash sale"])
        capture("managed-register", settings, form("employee_rbac_pos.action_register", self.register),
                ".o_form_view", ["Market Street Register", "House Coffee"])
        capture("completed-sale", self.cashier, form("employee_rbac_pos.action_transaction", sale),
                ".o_form_view", ["Market Street Register", "House Coffee"])
        capture("refund-review", self.manager, f"/odoo/action-{self.env.ref('employee_rbac_pos.action_transaction').id}",
                ".modal", ["Market Street Register", "Avery Lane", "Approve Refund"], review_reference=refund.name)
        refund.invalidate_recordset()
        self.assertEqual(refund.state, "approved")
        capture("approved-to-record", self.cashier, form("employee_rbac_pos.action_transaction", refund),
                ".o_form_view", ["Approved", "Morgan Reed", "Record Cash Transaction"])
        refund.action_complete()
        self.assertEqual(refund.state, "done")
        self.assertEqual(refund.sudo().native_order_id.payment_ids.amount, -60)
        capture("approved-refund", self.cashier, form("employee_rbac_pos.action_transaction", refund),
                ".o_form_view", ["Morgan Reed", "Market Street Register"])
        capture("cash-receipt", self.cashier, f"/report/html/employee_rbac_pos.cash_receipt/{sale.id}",
                ".page", ["Managed Cash Receipt", "Market Street Register", sale.receipt])
        capture("audit-events", audit_user, listing("employee_rbac.action_event"),
                ".o_list_view", ["cash_approved", "cash_completed", "Morgan Reed", "Avery Lane"])

        counter = self._user("demo.counter", "employee_rbac.group_operator")
        counter.sudo().name = "Taylor Quinn"
        counter_employee = self.env["hr.employee"].sudo().search([("user_id","=",counter.id)], limit=1)
        counter_employee.name = "Taylor Quinn"
        self.register.sudo().write({"allowed_user_ids":[Command.link(counter.id)]})
        desk = self.env["employee.rbac.employee.access"].with_user(self.assigner).create({
            "employee_id": counter_employee.id, "scope_id": scope.id,
            "profile_id": self.env.ref("employee_rbac_pos.profile_pos_counter").id,
        })
        desk.action_assign()
        self.register.with_user(counter)._authorize("pos_sale")
        desk.profile_id = self.env.ref("employee_rbac_pos.profile_pos_cashier")
        capture("employee-access-workspace", self.assigner, form("employee_rbac.action_employee_access", desk),
                ".o_form_view", ["Taylor Quinn", "Counter Sales Associate", "No grant", "Allowed", "Register A1"])
        sales = self._user("demo.sales", "base.group_user")
        sales.sudo().name = "Jordan Bell"
        sales_employee = self.env["hr.employee"].sudo().search([("user_id","=",sales.id)], limit=1)
        sales_employee.name = "Jordan Bell"
        job = self.env.ref("employee_rbac_business.job_sales_rep")
        sales_desk = self.env["employee.rbac.employee.access"].with_user(settings).create({
            "employee_id": sales_employee.id, "selected_job_id": job.id,
        })
        sales_desk.action_add_job()
        self.assertTrue(sales.has_group("sales_team.group_sale_salesman"))
        capture("sales-staff-access", settings, form("employee_rbac.action_employee_access", sales_desk),
                ".o_form_view", ["Jordan Bell", "Sales Representative", "Remove Job Group"], tab="Application job groups")
        capture("job-group-editor", settings, form("employee_rbac_business.action_job_groups", job),
                ".o_form_view", ["Sales Representative", "Included Odoo Groups"])
