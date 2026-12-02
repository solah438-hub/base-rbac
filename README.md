# Employee RBAC for Odoo 19

Employee RBAC is a planned Odoo 19 addon for managing where employees can work, which records they can access, and which business operations they can perform. It brings role-based access control (RBAC), transaction approvals, and access reviews into a single administration workspace.

> **Project status · Architecture ready for review**  
> The design targets Odoo 19.0 Community with a core access-management addon and an optional Point of Sale integration. Implementation and runtime validation are planned for the next phase.

## Contents

- [Capabilities](#capabilities)
- [Example workflows](#example-workflows)
- [Administration and employee experience](#administration-and-employee-experience)
- [How authorization is intended to work](#how-authorization-is-intended-to-work)
- [Compatibility and testing](#compatibility-and-testing)
- [Delivery roadmap](#delivery-roadmap)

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

- **Administrators** assign profiles in the employee record, review effective permissions, and preview the effect of publishing policy changes.
- **Approvers** see the action, relevant transaction values, and their decision authority from a dedicated inbox.
- **Access reviewers and auditors** inspect active and expiring grants, segregation-of-duties conflicts, and attributed decisions within their authorized scope.
- **Employees** see available work areas in a restricted launcher. Supported shared-terminal workflows will show the active employee and register and require authentication when changing operators.

## How authorization is intended to work

For a managed operation, the server verifies the employee, active company, and session. It checks the applicable Odoo permissions and the addon’s role, scope, and operation policy. If policy requires approval, the server verifies that approval against the transaction before allowing the action. Effective-access views explain which grants, restrictions, and approval conditions apply.

Menus and buttons reflect the user’s available actions. Enforcement takes place at verified server entry points. Each application integration will document the supported operations and channels, along with conditions such as company scope or offline POS availability.

### First planned workflow

The pilot uses named Odoo sessions for online cash sales and refunds at an assigned register. A refund above the configured threshold requires a separate manager’s approval bound to that transaction. The acceptance criteria include single-use approval, retry handling, register and company isolation, and restrictions on unrelated accounting and inventory data. Shared-terminal PIN switching, offline checkout, and payment-terminal integrations require separate validation.

## Compatibility and testing

- **Target:** Odoo 19.0 on a deployment that supports custom Python addons.
- **Editions and dependencies:** Community and Enterprise coverage will be listed for each supported integration after validation.
- **Hosting:** Intended test environments include a private Odoo.sh development build and an isolated self-hosted Odoo 19 instance. The shared Odoo demo can be used to inspect standard workflows.
- **Validation:** Release checks will cover clean installation, upgrades, intended access and denials under named employee accounts, multi-company isolation, and supported browser and server workflows. Approval tests will cover stale requests, concurrent execution, and retries.

Installation instructions and the version-specific support matrix will be published with the first validated addon release.

## Delivery roadmap

| Phase | Deliverable |
| --- | --- |
| **1 · Project README** | Publish module goals, planned capabilities, and compatibility status. |
| **2 · Architecture and feasibility** | Define the identity model, permission rules, application boundaries, and acceptance criteria for a first supported workflow. |
| **3 · Implementation and validation** | Build the addon and required integrations, exercise the agreed workflows, and document verified coverage. |
| **4 · Security review** | Review access boundaries, address findings, and repeat the affected validation before release. |
