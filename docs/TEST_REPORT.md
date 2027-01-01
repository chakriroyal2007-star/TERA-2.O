# TERA verification report

## 2027-01-01 local readiness changes

The starting revision was `68dbe12513b1355cd03c689e299a6f166c347d1a`, recorded in the local `tera-readiness-baseline` branch. The starting frontend suite passed 17 tests.

| Check | Evidence |
| --- | --- |
| Frontend components | 17 passed. |
| Full backend suite | 253 passed using disposable PostgreSQL and Redis. Existing warnings include dependency deprecations and a SQLAlchemy foreign-key cycle in test table ordering. |
| Final intake and configuration rerun | 27 passed, including the intake cache-control and receipt recovery assertions. |
| Web production build | Passed. Vite reported an entry chunk over 500 kB before gzip. |
| Backend CI lint | Passed the CI `ruff check backend/app backend/tests --select F` command. |
| Cross-browser intake | The closed-intake draft and lost-response receipt scenarios passed in Chrome, Playwright Firefox and Playwright WebKit. |
| Critical workflows in Chrome | Single- and two-crew handover passed using PostgreSQL data. The single-crew drill exercised report, verification, dispatch, ambulance acknowledgement, transport, hospital arrival, handover, closure and reload. |
| Chrome suite | 64 distinct scenarios passed across two runs. The broad run passed 60. Two optional microphone tests initially failed because the local model and recordings were absent, and two configured-provider tests were skipped. A focused rerun passed both real local Whisper recordings, voice auto-submit and the simulated Google Maps script failure. |
| Mobile build checks | TypeScript and Android and iOS JavaScript bundle exports passed. |
| Database recovery | A native PostgreSQL backup and restore reproduced migration `0067` and all 100 synthetic load-test reports. A second restore into the same target failed at the empty-target guard. The drill covered the PostgreSQL archive. Evidence storage must be backed up and restored separately. |
| Deployed preview, read-only | The public alias returned HTTP 200 for the landing page, health, readiness and intake status. Readiness reported PostgreSQL, Redis and evidence storage up. Intake reported `report_only`. No incident or provider notification was sent during deployment checks. [TERA public preview](https://tera-2-0.vercel.app) |

## Intake performance

The ASGI regression scheduled 100 synthetic public requests across ten test client addresses in one local app process, using PostgreSQL 16.16 and Redis 8.12.2 on an Apple Silicon Mac. All 100 HTTP 201 receipts matched distinct committed incident rows. Batch elapsed time was **1.010 s** and request p95 was **1.004 s**. The test uses the development intake path, in-process ASGI transport and local evidence storage. Staging throughput, WebSocket capacity, production dependency latency and background worker throughput still require measurement.

## Remaining verification

- Staffed staging on the intended deployment, physical Android and iOS devices and the full workflow on supported Safari and Firefox versions.
- Production voice, routing and message provider acceptance with authorized test endpoints and approved language and clinical material.
- Recovery of private evidence alongside database recovery and a timed operational recovery drill.
