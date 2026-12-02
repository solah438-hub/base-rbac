# Odoo 19 test results

## Test environment

- **Application** · Odoo 19.0 Community, upstream revision [`3b260e4`](https://github.com/odoo/odoo/commit/3b260e42859bc31e09516f449e694b9459863f99).
- **Database** · PostgreSQL 16 in a dedicated container. Each job creates a clean database with synthetic fixtures.
- **Tested source** · [`78488e4`](https://github.com/solah438-hub/base-rbac/commit/78488e4622593bbedd8d212f6831c7eaab9161ec).
- **Execution** · GitHub Actions with pinned Odoo and PostgreSQL images. The workflow file records both image digests.

## Checks and outcomes

| Check | Result |
| --- | --- |
| Static source checks | Passed. Parsed 16 Python files and six XML files, verified two ACL CSV files, resolved manifest data paths, and checked README anchors. |
| Odoo core install and enrollment test | Passed. One test, zero failures and zero errors. [Core job](https://github.com/solah438-hub/base-rbac/actions/runs/46964614807/job/143761914698) |
| Odoo POS install and cash workflow tests | Passed. Three tests, zero failures and zero errors. [POS job](https://github.com/solah438-hub/base-rbac/actions/runs/46964614807/job/143761915396) |

The Odoo suites exercise standard ORM and QWeb report methods under named test users. They use the native Odoo POS session, order, payment and receipt behavior through the managed web workspace models.

| Automated test | Checks |
| --- | --- |
| `TestEnrollment.test_suspension_advances_generation` | Enrollment suspension advances the policy generation. Unprivileged users cannot suspend an enrollment or change the generation. |
| `TestCashWorkflow.test_inherited_sale_and_approved_full_refund` | Inherited sale access creates a native paid order for the named cashier. The owner's receipt renders in QWeb and another operator's print action is denied. The refund remains pending until an eligible manager approves it. Self-approval and an unassigned approver are denied. Repeated confirmation retains one native refund linked to the original sale. |
| `TestCashWorkflow.test_threshold_expiry_and_denied_read` | A refund at the threshold can be prepared without approval. Expired confirmation is rejected. The operator cannot read the native order or configured accounting journal directly. |
| `TestCashWorkflow.test_cap_and_stale_sale_quote` | Refunds above the cap are rejected. A prepared quote cannot settle after register policy changes. |

## Earlier runs

- [Initial integration run](https://github.com/solah438-hub/base-rbac/actions/runs/46963145289) loaded both addons, then failed on an enrollment write override and a missing fixture helper. The subsequent source revision corrected both.
- [Second integration run](https://github.com/solah438-hub/base-rbac/actions/runs/46963945934) passed the core suite and two of three POS cases. The remaining case used a raw SQL fixture for expiry. Its replacement writes the fixture through the ORM.

## Coverage still to verify

The available evidence covers the named-user cash pilot and the specific assertions above. Browser interaction, independent-worker concurrency, full cross-company and register isolation, all stock and accounting reports and exports, upgrade behavior, and Enterprise deployments require further verification. See the [README](README.md#compatibility-and-testing) for reproduction commands.
