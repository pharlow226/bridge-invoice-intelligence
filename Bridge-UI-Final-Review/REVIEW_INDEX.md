# Bridge UI final visual review

Commit: f801b52  
Branch: codex/stage-8b-enterprise-ui

Captured in Chromium at desktop 1440 × 900 and mobile 390 × 844, except the tablet overview at 768 × 1024. Full-page and report-only captures naturally extend or crop the viewport.

The package contains screenshots and this index only. All invoice records are synthetic. Some captures use saved local observations. Queue, failure, uncertainty, scheduled examples and live monitor activity use isolated fixtures. No provider operation was sent.

## 01-Administrator

- [overview.png](01-Administrator/overview.png) — Administrator authorized overview and recorded spending.
- [all-invoices.png](01-Administrator/all-invoices.png) — Saved canonical invoice rows.
- [manual-upload.png](01-Administrator/manual-upload.png) — Administrator upload form and local queue view.
- [google-drive.png](01-Administrator/google-drive.png) — Drive intake and existing scan controls.
- [google-drive-scan-history.png](01-Administrator/google-drive-scan-history.png) — Latest persisted scan snapshot where available; recent manual requests are scoped.
- [gmail.png](01-Administrator/gmail.png) — Gmail intake with its existing scan controls.
- [gmail-scan-history.png](01-Administrator/gmail-scan-history.png) — Latest persisted scan snapshot where available; recent manual requests are scoped.
- [gmail-skipped-attachments.png](01-Administrator/gmail-skipped-attachments.png) — Latest supported skipped-attachment counts.
- [processing-queue.png](01-Administrator/processing-queue.png) — Existing administrator invoice filters. Empty states are retained where applicable.
- [human-review.png](01-Administrator/human-review.png) — Existing administrator invoice filters. Empty states are retained where applicable.
- [failed-invoices.png](01-Administrator/failed-invoices.png) — Existing administrator invoice filters. Empty states are retained where applicable.
- [batch-processing.png](01-Administrator/batch-processing.png) — Existing worker status and operational controls. Worker is offline in this isolated capture.
- [integration-health.png](01-Administrator/integration-health.png) — Existing worker status and operational controls. Worker is offline in this isolated capture.
- [scheduler.png](01-Administrator/scheduler.png) — Existing worker status and operational controls. Worker is offline in this isolated capture.
- [bridge-expenditure.png](01-Administrator/bridge-expenditure.png) — Persisted Bridge ledger. Reported charges and unavailable amounts remain distinct.
- [execution-logs.png](01-Administrator/execution-logs.png) — Authorized recent execution index.
- [duplicate-sightings-overview.png](01-Administrator/duplicate-sightings-overview.png) — Aggregate duplicate record sightings. This commit has no dedicated administrator duplicate-history view.

## 02-Reviewer

- [overview.png](02-Reviewer/overview.png) — Reviewer workspace and account-scoped allowances.
- [daily-allowance.png](02-Reviewer/daily-allowance.png) — Actual reviewer allowance and configured upload limits.
- [my-invoices.png](02-Reviewer/my-invoices.png) — Reviewer-scoped invoice rows.
- [processing-queue.png](02-Reviewer/processing-queue.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [scheduled-processing.png](02-Reviewer/scheduled-processing.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [needs-attention.png](02-Reviewer/needs-attention.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [failed-invoices.png](02-Reviewer/failed-invoices.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [duplicate-activity.png](02-Reviewer/duplicate-activity.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [my-processing-analytics.png](02-Reviewer/my-processing-analytics.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [my-expenditure.png](02-Reviewer/my-expenditure.png) — Reviewer information from saved results and isolated scheduled or failed fixtures.
- [manual-upload.png](02-Reviewer/manual-upload.png) — Reviewer upload form with runtime limits.
- [upload-history.png](02-Reviewer/upload-history.png) — Authorized reviewer upload history on the current page.

## 03-Invoice-Reports

- [rivermark-processed.png](03-Invoice-Reports/rivermark-processed.png) — Persisted synthetic Rivermark success.
- [arovia-not-payable.png](03-Invoice-Reports/arovia-not-payable.png) — Persisted synthetic Arovia Human Review.
- [native-batch-review.png](03-Invoice-Reports/native-batch-review.png) — Persisted synthetic Revalo batch review.
- [queued-invoice.png](03-Invoice-Reports/queued-invoice.png) — Persisted queued synthetic administrator document.
- [uncertain-submission.png](03-Invoice-Reports/uncertain-submission.png) — Isolated uncertain-state fixture in a cloned queue.
- [zaveli-tax-discrepancy.png](03-Invoice-Reports/zaveli-tax-discrepancy.png) — Persisted synthetic Zaveli result with tax-only discrepancy.
- [advanced-technical-details.png](03-Invoice-Reports/advanced-technical-details.png) — Authorized technical section. Provider identifiers are masked.
- [protected-pdf-preview.png](03-Invoice-Reports/protected-pdf-preview.png) — Synthetic PDF rendered from the authenticated inline endpoint. Browser-native viewer chrome was unavailable.

## 04-Under-the-Hood

- [administrator-active.png](04-Under-the-Hood/administrator-active.png) — Administrator connected to a queued synthetic job.
- [completed-execution-replay.png](04-Under-the-Hood/completed-execution-replay.png) — Persisted reviewer execution replay.
- [technical-details.png](04-Under-the-Hood/technical-details.png) — Recorded timing, model and token metadata with identifiers masked.
- [reviewer-active-execution.png](04-Under-the-Hood/reviewer-active-execution.png) — Reviewer connected to an isolated queued upload.
- [live-event-update.png](04-Under-the-Hood/live-event-update.png) — Controlled fixture event delivered by the real local stream; no inference was sent.
- [active-execution-selector.png](04-Under-the-Hood/active-execution-selector.png) — Authorized activity with the selected job and existing active list.
- [native-batch-monitor.png](04-Under-the-Hood/native-batch-monitor.png) — Isolated scheduled batch waiting to be submitted.
- [reconnecting.png](04-Under-the-Hood/reconnecting.png) — Controlled loopback transport interruption exercising the actual reconnect state.
- [no-active-executions.png](04-Under-the-Hood/no-active-executions.png) — Isolated empty reviewer workspace.

## 05-Responsive-Layouts

- [administrator-tablet.png](05-Responsive-Layouts/administrator-tablet.png) — Administrator overview at 768 × 1024.
- [administrator-overview-mobile.png](05-Responsive-Layouts/administrator-overview-mobile.png) — Administrator overview at 390 × 844.
- [gmail-ingestion-mobile.png](05-Responsive-Layouts/gmail-ingestion-mobile.png) — Gmail channel view at 390 × 844.
- [invoice-report-mobile.png](05-Responsive-Layouts/invoice-report-mobile.png) — Zaveli invoice report at 390 × 844.
- [reviewer-overview-mobile.png](05-Responsive-Layouts/reviewer-overview-mobile.png) — Reviewer overview at 390 × 844.
- [mobile-navigation.png](05-Responsive-Layouts/mobile-navigation.png) — Expanded reviewer mobile navigation.
- [reviewer-expenditure-mobile.png](05-Responsive-Layouts/reviewer-expenditure-mobile.png) — Scoped expenditure at 390 × 844.
- [reviewer-tablet.png](05-Responsive-Layouts/reviewer-tablet.png) — Reviewer overview at 768 × 1024.
- [collapsed-desktop-sidebar.png](05-Responsive-Layouts/collapsed-desktop-sidebar.png) — Reviewer collapsed sidebar with persistent live monitor.
- [live-execution-monitor-mobile.png](05-Responsive-Layouts/live-execution-monitor-mobile.png) — Live reviewer monitor at 390 × 844.

## 06-Public-Website

- [homepage.png](06-Public-Website/homepage.png) — Public homepage
- [privacy-policy.png](06-Public-Website/privacy-policy.png) — Public privacy policy
- [terms-of-service.png](06-Public-Website/terms-of-service.png) — Public terms
- [homepage-mobile.png](06-Public-Website/homepage-mobile.png) — Public homepage at 390 × 844
- [login.png](06-Public-Website/login.png) — Blank sign-in page. No account data entered.

## Not captured

- Dedicated administrator Duplicate Activity — The overview exposes aggregate sightings. No separate administrator history exists at this commit.

## Data and hosted verification limits

- Channel outcomes are page-scoped. Full invoice totals by currency, independent all-time outcome counts, and exhaustive active/scan indexes are unavailable.
- Reported and estimated Bridge expenditure remain separate. An unavailable batch charge stays unavailable.
- Coolify HTTPS, hosted worker and scheduler behavior, hosted browser connectivity, and assistive-technology acceptance remain open.
- Protected PDF capture uses the authenticated endpoint with a synthetic file. Provider request and batch identifiers are masked in the screenshot DOM.
