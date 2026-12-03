# Employee RBAC for Odoo 19

Employee RBAC adds an employee access workspace, editable job groups and a controlled online cash register to Odoo 19. Administrators publish employee roles and assign them by company and operating scope. Cashiers and approvers use named accounts to sell and refund against a native POS session.

> **Employee access workspace · Odoo 19.0**  
> The core and POS addons provide managed permissions. The optional business addon provides editable native application job groups. See the test report for edition-specific coverage.

[![Open Odoo 19 test results](https://img.shields.io/badge/Odoo_19-Test_results-5C3E66?style=for-the-badge)](TESTING.md)

The test report lists the pinned Odoo and PostgreSQL environment, each automated case, its result, links to the GitHub Actions runs, and the acceptance checks that still need evidence.

## Contents

- [Module screenshots](#module-screenshots)
- [Capabilities](#capabilities)
- [Odoo implementation](#odoo-implementation)
- [Pilot configuration and operation](#pilot-configuration-and-operation)
- [Example workflows](#example-workflows)
- [Administration and employee experience](#administration-and-employee-experience)
- [How authorization is intended to work](#how-authorization-is-intended-to-work)
- [Compatibility and testing](#compatibility-and-testing)

## Module screenshots

These Odoo 19.0 Community screens follow a named employee from enrollment and profile assignment through a $60 cash sale and its approved refund. The demo uses synthetic data. Select any screenshot to view it at full size.

[Employee access workspace](#employee-access-workspace) · [Editable starter groups](#editable-starter-groups) · [Employee identity and workspace access](#employee-identity-and-workspace-access) · [Access profiles and business operation controls](#access-profiles-and-business-operation-controls) · [Transaction approvals](#transaction-approvals) · [Audit events](#audit-events)

### Employee access workspace

Open **Employee RBAC → Employee Access** as an Assignment Administrator. Select a named employee and an operating area. **Managed permissions** shows each registered operation, its policy decision and the roles contributing to it. The assignment list shows the employee’s profiles throughout the selected employee’s company. Assign a published profile with validity dates or revoke an existing assignment. Odoo account, register membership, session and transaction checks still apply when the employee performs an operation.

| Employee permissions and areas | Sales staff application access |
| --- | --- |
| [![Employee Access showing Taylor Quinn’s area, operation decisions and profile assignments](assets/screenshots/employee-access-workspace.png)](assets/screenshots/employee-access-workspace.png) | [![Sales Representative job group on Jordan Bell’s employee access screen](assets/screenshots/sales-staff-access.png)](assets/screenshots/sales-staff-access.png) |

### Editable starter groups

| Starter group | Permissions supplied | Where it applies |
| --- | --- | --- |
| **Counter Sales Associate** | Sell for cash. | Assigned POS area and validity period |
| **Cashier** | Sell for cash and request a full refund of an eligible own sale. Above-threshold refunds require another employee’s approval. | Assigned POS area and validity period |
| **Refund Supervisor** | Review and approve eligible refunds requested by another employee. | Assigned POS area and validity period |
| **Sales Representative** | Standard Sales user for own documents. Native rules also govern unassigned records. | Odoo Sales |
| **Sales Lead** | Standard Sales user for all sales documents visible under native company rules. | Odoo Sales |
| **Purchasing Agent** | Standard Purchase user for requests for quotation and purchase orders. | Odoo Purchase |
| **Warehouse Operator** | Standard Inventory user for receipts, deliveries and transfers. | Odoo Inventory |
| **Billing Clerk** | Standard Billing group for invoicing. | Odoo Accounting |

**Customize managed POS profiles.** The POS integration installs three published starter profiles. A Policy Author opens **Roles → New Revision**, edits operation allows, denies and area overrides, and has another Policy Publisher publish the revision. Repeat **New Revision** on the profile to select the revised roles. Assign the new profile to the employee and revoke the superseded assignment. An existing published assignment continues to reference its original revision.

**Customize native application groups.** Install the optional `employee_rbac_business` addon to load the Sales, Purchase, Inventory and Accounting integrations together. A Settings administrator edits included Odoo groups under **Employee RBAC → Application Job Groups** or creates a new job group. A Settings administrator with Assignment Administrator access can grant or remove it from the employee’s **Application job groups** tab. These memberships use Odoo’s native ACLs and record rules across the account’s allowed companies. The selected managed area, assignment expiry and RBAC suspension apply to the managed workflow. Removing a native job group preserves access supplied by other memberships. Dedicated managed POS operators use a separate account from native business jobs.

[![Settings administrator editing the native Odoo groups included in Sales Representative](assets/screenshots/job-group-editor.png)](assets/screenshots/job-group-editor.png)

**Basis for the defaults.** Dynamics 365 Commerce assigns editable POS permission sets to jobs and supports separate refund permissions. NetSuite publishes job-specific permissions for sales, procurement, warehouse and accounting roles. The starter groups above adapt those duties to the access levels available in Odoo 19. [Dynamics 365 Commerce job permissions](https://learn.microsoft.com/en-us/dynamics365/commerce/tasks/create-pos-permission-groups) · [Dynamics 365 return policies](https://learn.microsoft.com/en-us/dynamics365/commerce/refund_policy_returns) · [NetSuite standard-role permissions](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_N295396.html)

### Employee identity and workspace access

| Employee enrollments | Operating areas |
| --- | --- |
| [![Named employee accounts and their suspension status](assets/screenshots/employee-enrollments.png)](assets/screenshots/employee-enrollments.png) | [![Register A1 and Warehouse Counter operating areas in Market Street Co.](assets/screenshots/operating-areas.png)](assets/screenshots/operating-areas.png) |
| The assignment administrator sees Avery Lane and Morgan Reed enrolled and the relief cashier suspended. | Operating areas belong to a company. An assignment can grant a profile for one area. |

| Scoped assignment | Cashier workspace |
| --- | --- |
| [![Cashier profile assigned to Register A1 with validity and revocation fields](assets/screenshots/scoped-assignment.png)](assets/screenshots/scoped-assignment.png) | [![Cashier transaction list with a completed sale and a pending refund](assets/screenshots/cashier-workspace.png)](assets/screenshots/cashier-workspace.png) |
| The assignment binds an enrollment to the Cashier profile at Register A1. It carries a start time, optional end time and revocation flag. | Avery’s workspace shows the original sale and the pending refund at the assigned register. |

### Access profiles and business operation controls

| Published access profile | Role inheritance |
| --- | --- |
| [![Published Cashier profile and its role membership](assets/screenshots/access-profile.png)](assets/screenshots/access-profile.png) | [![Published Cashier role with inherited cash sales and explicit refund permissions](assets/screenshots/role-permissions.png)](assets/screenshots/role-permissions.png) |
| This demo profile pins the customized Cashier role. The installable starter profiles are listed above. | This custom demo role inherits cash sales and adds refund and approval rights. A requester still needs a different approver. |

| Operation-level permissions | Register limits |
| --- | --- |
| [![A published role showing a sale allow and two refund-related denies at Register A1](assets/screenshots/operation-controls.png)](assets/screenshots/operation-controls.png) | [![Named register operators, approval threshold, refund cap and catalogue](assets/screenshots/managed-register.png)](assets/screenshots/managed-register.png) |
| A separate example role allows cash sales at Register A1 and denies issuing or approving refunds there. | Market Street Register uses a $50 approval threshold and a $100 refund cap. Its catalogue includes House Coffee. |

### Transaction approvals

| Original sale | Cash receipt |
| --- | --- |
| [![Completed six-unit cash sale at Market Street Register](assets/screenshots/completed-sale.png)](assets/screenshots/completed-sale.png) | [![Managed cash receipt for the original sale](assets/screenshots/cash-receipt.png)](assets/screenshots/cash-receipt.png) |
| Avery sells six units of House Coffee for $60. | The receipt identifies the sale by its native POS and managed transaction references. |

| Pending approval | Independent review |
| --- | --- |
| [![Full refund in Pending Approval with its original sale and expiry](assets/screenshots/pending-approval.png)](assets/screenshots/pending-approval.png) | [![Manager review dialog with the amount, register, requester and approval button](assets/screenshots/refund-review.png)](assets/screenshots/refund-review.png) |
| The $60 return exceeds the register threshold. The request references the original sale and displays its expiry. | Morgan reviews the amount, register and requester before clicking **Approve Refund**. |

| Approved for recording | Completed refund |
| --- | --- |
| [![Approved request with the approver and Record Cash Transaction button](assets/screenshots/approved-to-record.png)](assets/screenshots/approved-to-record.png) | [![Completed full refund with the approver and refund receipt reference](assets/screenshots/approved-refund.png)](assets/screenshots/approved-refund.png) |
| Avery sees Morgan’s approval and can now record the refund. | The completed refund links back to the sale and has its own receipt reference. |

### Audit events

[![Audit event list showing policy publication, cash preparation, refund approval and completion](assets/screenshots/audit-events.png)](assets/screenshots/audit-events.png)

The audit reviewer can trace policy publication and cash workflow events by actor, company, record reference and time.

The operation and approval examples cover the implemented POS cash workflow. Cross-application approval routing, a dedicated restricted launcher and employee PIN switching are planned capabilities.

## Capabilities

| Capability | Planned controls |
| --- | --- |
| **Employee identity and workspace access** | Map employees to named Odoo identities. Limit entry to assigned areas and companies. Provide a restricted launcher, session expiry, and scoped session revocation. Evaluate shared-terminal PIN access on supported deployments. |
| **Access profiles and role inheritance** | Compose reusable profiles from roles, duties, and area access. Show inherited permissions and their sources. Version profiles, preview assignment changes, and support effective dates and time-limited exceptions. |
| **Data and resource permissions** | Scope model access, record visibility, and selected fields by company, branch, department, team, warehouse, or POS configuration where the target app supports that scope. Include reports, imports, exports, and integrations in coverage reviews. |
| **Business operation controls** | Set permissions for actions such as approving purchase orders, overriding prices, issuing refunds, posting journals, releasing payments, and adjusting stock. Support value and quantity limits, date or state conditions, and required reasons. |
| **Transaction approvals** | Route decisions by scope, value, and operation. Support independent approvers, controlled delegation, expiry, escalation, and revalidation of the transaction before execution. |
| **Access governance and audit** | Preview effective access, detect incompatible duties, review expiring grants, revoke scoped access, and record policy changes and sensitive decisions with actor attribution. |
| **Application coverage** | Track which operations and entry points were verified for each Odoo build and edition. Give administrators a way to identify changed or incomplete coverage before enabling a control. |

## Odoo implementation

| Feature | How it works in this revision |
| --- | --- |
| Addon layout | `employee_rbac` depends on `hr` and `web`. It supplies native list/form views, ACLs, company record rules and policy models. `employee_rbac_pos` depends on the core and `point_of_sale`. It registers `pos_sale`, `pos_refund`, and `pos_approve` in the permission selection. |
| Principal and operating scope | An enrolled `res.users` must resolve to one active linked `hr.employee` in the selected company. `employee.rbac.scope` identifies a register area. The workspace checks native read/write access, register membership, active company and the current enrollment before evaluating business permissions. |
| Roles, profiles and inheritance | Published `employee.rbac.role` records reference previously published roles. Published `employee.rbac.profile` records pin role revisions. The resolver collects roles reachable from currently valid assignments for the exact scope, includes inherited permissions, then requires an allow with no matching deny. Empty permission scope inherits the assignment scope. |
| Policy change and revocation | Only the draft author may edit a role, its permissions or a profile. A different publisher approves it. An assignment administrator can manage an internal identity when all of its companies are active for that administrator. Assignment changes and suspensions advance the enrollment generation checked at cash execution. |
| Managed cash workspace | `employee.rbac.cash.transaction` accepts a register and catalog item for sales, or the requester's completed sale for a full refund. Preparation stores a server-calculated quote using the configured POS pricelist, company currency, fiscal position and tender. Confirmation reevaluates the quote before creating linked native `pos.order`, `pos.order.line` and `pos.payment` records. |
| Native POS execution | A dedicated single-company POS user runs the narrowly scoped native operations in an ORM environment restricted to the register company. The order identifies the named cashier. The adapter invokes the native POS finalization method and records the native receipt reference. This keeps the operator workspace's ACLs separate from the technical user's POS ACLs. |
| Refund approval | The magnitude is rounded in the register currency. Amounts strictly above the threshold enter Pending Approval. Amounts above the cap are refused. The manager reviews a reference with current register approval permission, and the requester confirms the operation. The request is bound to server-calculated amounts, source lines, tender and current generations. |
| Concurrency and retries | The adapter locks the transaction, register, relevant enrollments, active session, and original sale as applicable. The cash request UUID is also the native order UUID. A repeated confirmation returns the existing completed result. The native order, payment, original-sale refund flag, and success audit record commit together. |
| Native access boundary | Managed operators use named Odoo web sessions and the Employee RBAC workspace. Conditional global rules restrict native POS, accounting, and stock records for that group. The POS controller and model mutation guards cover the adapter's identified routes and models. Installation-specific controllers, third-party integrations, reports and privilege combinations require separate acceptance testing. |
| Audit | `employee.rbac.event` records successful publication, preparation, approval and completion with actor, company, and related record reference. Explicit approver and cashier fields preserve responsibility when the technical account executes the native transaction. |
| Cash receipt and register visibility | Register, catalogue and requester-owned receipt reads require a named operator, an active employee mapping, an enabled register and a current assignment for its scope. Cash operations also resolve operation-specific allows and denials. The QWeb report checks live access to every requested receipt before rendering. |
| Native POS and reporting | A read rule on POS configuration scopes native sessions, orders, lines, payments and the POS analysis view. The configured runner and Settings administrators retain native access to enabled managed registers. Operators are restricted from the native sales detail report and selected accounting and stock models. The controlled cash workflow uses its own receipt. The public ticket and customer-display controllers restrict managed sales and registers. |

## Pilot configuration and operation

1. Put both addon directories on the Odoo addons path. Install **Employee RBAC** for the policy workspace and **Employee RBAC POS** for the cash workflow. Use an isolated database with a chart of accounts, a POS invoice journal, a company-currency pricelist, and one cash payment method without split transactions.
2. Create separate named cashier and approver users with **Managed Register Operator** and its inherited internal-user groups. Each needs an active employee in the pilot company. Configure a dedicated native POS user for technical execution in that company. Open the register through a trusted administrator before the pilot. Use a plain POS configuration with employee switching, presets and cash rounding disabled.
3. Create a company operating area and a managed register. Set the native POS configuration, execution user, allowed named users, refund threshold and hard cap. Add eligible products to the managed register's catalogue. Start with an ordinary untracked product.
4. As Policy Author, define and publish through a separate Policy Publisher the scoped sales, refund and approval roles and profiles. As Assignment Administrator, enroll and assign the cashier and approver to the register's scope. Enable the register for the isolated pilot.
5. Open **Employee RBAC → Cash Sales and Refunds**. Prepare the sale to see the server quote. Record the sale and retain its receipt reference. Prepare a full refund for that sale. If approval is required, the approver opens **Review Cash Refund**, enters the reference and reviews the quote before approving. The cashier records the refund and uses its new completed receipt reference before paying cash.

The pilot workflow covers one catalogue product per sale and a full return of a sale created by the same named cashier at the same register. Standard POS browser checkout, shared-device switching, offline cash handling, partial and mixed-tender refunds, external payment terminals, and generalized application coverage remain outside this pilot.

## Example workflows

These examples illustrate the planned behavior. Each workflow will depend on the available application integration and the deployed policy.

| Area | Example |
| --- | --- |
| **Point of Sale** | A cashier sells at an assigned register. A refund above the cashier’s limit requires an independent approval for the specific refund. Register access and session closing are separate permissions. |
| **Sales and CRM** | A salesperson works with assigned customers or teams. A discount above the approved threshold requires review before order confirmation. |
| **Purchase** | A buyer prepares purchase orders within an assigned company. Higher-value orders require approval by an eligible manager. |
| **Accounting and Invoicing** | An accounts payable employee prepares a payment. A separately authorized employee approves its release under the applicable company and journal policy. |
| **Inventory** | A warehouse employee processes transfers for assigned locations. Quantity or value rules govern stock adjustments where supported. |
| **Human Resources** | HR users work with employees in their assigned organizational scope. Sensitive fields, exports, and payroll workflows have separate coverage requirements. |

## Administration and employee experience

- **Policy authors and publishers** use role and profile forms to draft and independently publish revisions. Assignment administrators use the enrollment, scope and assignment views to grant or revoke access.
- **Approvers** enter a refund reference in the review wizard. It displays the amount, register and requester after checking the approver's current authority.
- **Audit reviewers** can read attributed policy-publication and cash-workflow events within their active companies.
- **Cashiers** select an assigned register and catalogue item in the cash workspace, prepare the quote, complete the transaction and print its managed receipt.

## How authorization is intended to work

For a managed operation, the server verifies the employee, active company, and session. It checks the applicable Odoo permissions and the addon’s role, scope, and operation policy. If policy requires approval, the server verifies that approval against the transaction before allowing the action.

Menus and buttons reflect the user’s available actions. Enforcement takes place at verified server entry points. Each application integration will document the supported operations and channels, along with conditions such as company scope or offline POS availability.

### Managed cash workflow

The pilot uses named Odoo sessions for online cash sales and refunds at an assigned register. A refund above the configured threshold requires a separate manager’s approval bound to that transaction. The acceptance criteria include single-use approval, retry handling, register and company isolation, and restrictions on unrelated accounting and inventory data. Shared-terminal PIN switching, offline checkout, and payment-terminal integrations require separate validation.

## Compatibility and testing

- **Target:** Odoo 19.0 on a deployment that supports custom Python addons.
- **Editions and dependencies** · Install the core and the optional POS or business integrations on either edition. They use shared Odoo models. Enterprise verification additionally requires a licensed Enterprise checkout matching the pinned Community code.
- **Hosting:** Intended test environments include a private Odoo.sh development build and an isolated self-hosted Odoo 19 instance. The shared Odoo demo can be used to inspect standard workflows.
- **Validation:** Release checks will cover clean installation, upgrades, intended access and denials under named employee accounts, multi-company isolation, and supported browser and server workflows. Approval tests will cover stale requests, concurrent execution, and retries.

Odoo runtime tests are in each addon's `tests/` directory. The POS fixtures exercise inherited sales access, full refunds under and over the approval threshold, independent approval, repeated confirmation, expiry and selected direct record denials. Run both addon suites on disposable databases with the pinned Community source revision `3b260e42859bc31e09516f449e694b9459863f99` and PostgreSQL 16.

```sh
./odoo-bin --addons-path=addons,/path/to/base-rbac -d rbac_core -i employee_rbac --without-demo --test-tags /employee_rbac --stop-after-init
./odoo-bin --addons-path=addons,/path/to/base-rbac -d rbac_pos -i employee_rbac_pos --without-demo --test-tags /employee_rbac_pos --stop-after-init
```

For Enterprise CI, set the repository variable `ODOO_ENTERPRISE_SHA` to a compatible 40-character revision and the Actions secret `ODOO_ENTERPRISE_READ_TOKEN` to a credential with read access to `odoo/enterprise`. The workflow then runs the same suites with the Enterprise addons path first and `web_enterprise` installed. The test report identifies the executed suites and the remaining coverage. [Edition results and test cases](TESTING.md)

