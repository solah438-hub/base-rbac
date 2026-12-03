# Odoo 19 test results

## Edition coverage

| Runtime | Verification |
| --- | --- |
| Odoo 19.0 Community | Both clean installs passed. **13 tests passed** with zero failures and zero errors across both jobs. [Verification run](https://github.com/solah438-hub/base-rbac/actions/runs/47041643409) |
| Odoo 19.0 Enterprise | Runtime unverified. The same addon pair and test suites are configured for a licensed build with `web_enterprise`. A licensed Enterprise source revision was unavailable for this run. |

## Test environment

- **Application** · Odoo 19.0 Community, upstream revision [`3b260e4`](https://github.com/odoo/odoo/commit/3b260e42859bc31e09516f449e694b9459863f99).
- **Database** · PostgreSQL 16 in a dedicated container. Each job creates a clean database with synthetic fixtures.
- **Tested source** · Both addons are version `19.0.1.1.0`. [Phase 4 revision](https://github.com/solah438-hub/base-rbac/commit/9be469c269902580fe94d9b93dc997f22bfaa1c1)
- **Execution** · GitHub Actions with pinned Odoo and PostgreSQL images. The workflow file records both image digests.

## Static checks

| Check | Result |
| --- | --- |
| Static source checks | Passed. Parsed 16 Python files and six XML files, verified two ACL CSV files, resolved manifest data paths, and checked README anchors. |

## Core authorization suite

**3 passed** on Community. The core addon installed independently. [Core job](https://github.com/solah438-hub/base-rbac/actions/runs/47041643409/job/144031180534)

| Automated test | Checks |
| --- | --- |
| `TestEnrollment.test_suspension_advances_generation` | Enrollment suspension advances the policy generation. Unprivileged users cannot suspend an enrollment or change the generation. |
| `TestEnrollment.test_draft_ownership_and_publication` | The author can edit role and profile drafts. Another user with both author and publisher rights cannot edit or delete those drafts. |
| `TestEnrollment.test_enrollment_company_boundary` | A single-company assigner sees the local enrollment. Remote and multi-company enrollments remain outside the administrator's suspension authority. |

## POS cash, reporting and HTTP suite

**10 passed** on Community with the POS adapter and its dependencies installed. [POS job](https://github.com/solah438-hub/base-rbac/actions/runs/47041643409/job/144031180086)

The suite uses named users, Odoo's native POS records, the QWeb renderer and HTTP requests on a disposable database. Test names below are methods of `TestCashWorkflow` unless a different class is shown.

| Automated test | Checks |
| --- | --- |
| `TestCashWorkflow.test_inherited_sale_and_approved_full_refund` | Inherited sale access creates a native paid order for the named cashier. The owner's receipt renders in QWeb and another operator's print action is denied. The refund remains pending until an eligible manager approves it. Self-approval and an unassigned approver are denied. Repeated confirmation retains one native refund linked to the original sale. |
| `TestCashWorkflow.test_threshold_expiry_and_denied_read` | A refund at the threshold can be prepared without approval. Expired confirmation is rejected. The operator cannot read the native order or configured accounting journal directly. |
| `TestCashWorkflow.test_cap_and_stale_sale_quote` | Refunds above the cap are rejected. A prepared quote cannot settle after register policy changes. |
| `test_register_and_receipt_visibility_after_revocation` | The cashier can initially find the register, catalogue item and sale. Revocation hides all three. Receipt printing and direct QWeb rendering then deny access. |
| `test_independent_permission_author_and_native_cash_boundary` | Another author cannot edit or add a draft role's permissions. Direct session deletion and native line edits are denied to the register runner outside the managed execution path. |
| `test_manager_review_loses_access_after_suspension` | After suspension, the review wizard hides the refund amount on the next read, denies approval and leaves the refund pending. |
| `test_native_reporting_and_standard_register_visibility` | A standard POS user retains access to an ordinary register while the managed configuration and its sales analysis rows stay hidden. The managed operator cannot request the native sales detail report or retrieve the tested account through a count query. |
| `test_deny_overrides_inherited_sale` | A matching scoped deny blocks sale preparation despite an inherited allow. Revoking the deny assignment restores the original permission. |
| `test_register_scope_isolation` | A cashier named on two registers sees only the assigned register, cannot read the other item or create a transaction there, and can complete a sale at the assigned register. |
| `TestManagedHttp.test_managed_register_http_visibility` | Public ticket lookup, ticket validation and customer display return HTTP 404 for managed records. An authenticated managed cashier also receives 404 at the native POS screen. |

## Earlier runs

- The first resumed run passed the core suite and reported one POS error evaluating an operator record rule. [Phase 4 verification run](https://github.com/solah438-hub/base-rbac/actions/runs/47041121965)
- Both clean installs and four cases passed at the Phase 3 checkpoint. [Phase 3 runtime evidence](https://github.com/solah438-hub/base-rbac/actions/runs/46964614807)

- [Initial integration run](https://github.com/solah438-hub/base-rbac/actions/runs/46963145289) loaded both addons, then failed on an enrollment write override and a missing fixture helper. The subsequent source revision corrected both.
- [Second integration run](https://github.com/solah438-hub/base-rbac/actions/runs/46963945934) passed the core suite and two of three POS cases. The remaining case used a raw SQL fixture for expiry. Its replacement writes the fixture through the ORM.

## Coverage still to verify

The HTTP tests exercise server responses. Full browser interaction, simultaneous worker transactions, upgrades with existing customer data, exhaustive accounting and stock reports and exports, localization extensions and Enterprise runtime behavior remain unverified. Run commands and Enterprise CI prerequisites appear in the [README](README.md#compatibility-and-testing).
