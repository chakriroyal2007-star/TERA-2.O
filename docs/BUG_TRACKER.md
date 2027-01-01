# TERA bug tracker

| ID | Feature and severity | Reproduction and root cause | Expected behavior and fix | Regression |
| --- | --- | --- | --- | --- |
| TERA-001 | Quick SOS, High | Disconnect the client after submitting, then reload. The retry key previously lived only in component state, so the report could be committed without the caller being able to recover its receipt. | Keep the pending request key in the same tab and recover the committed receipt through a read-only API, including while intake is closed. A caller can explicitly start a different SOS. | Chrome connection-loss and reload regression in `public.spec.ts`. PostgreSQL-backed receipt, missing receipt, rotation and single-row assertions in `test_public_intake.py`. |
| TERA-002 | Staffed pilot intake, High | Configure staffed coverage and a current worker heartbeat while a required readiness check is degraded. The staffed branch previously bypassed the shared readiness check. | Require successful dependency and migration readiness for staffed intake. Reuse the request's PostgreSQL connection during the readiness check. | Staffed-pilot degraded-readiness regression in `test_public_intake.py`. |
| TERA-003 | Demonstration URL, High | Request `/api/v1/ready` on the obsolete demonstration hostname. The deployment returns the web app as HTML with HTTP 200. | Point the plan to the verified public preview and direct drills to the isolated evaluation environment. | Read-only HTTPS checks returned JSON HTTP 200 from the documented preview's health, readiness and intake-status endpoints. |
| TERA-004 | Backend CI lint, Medium | Run the CI Ruff check. A duplicate test import caused F401 and F811. | Keep the test's local import and remove the redundant module-level import. | Run `ruff check backend/app backend/tests --select F`. |

See [test results](TEST_REPORT.md) and [production readiness](PRODUCTION_READINESS.md) for the operational gates.
