# TERA integration setup

| Integration | Setup | Verification and fallback |
| --- | --- | --- |
| PostgreSQL and Redis | Use private application connections and apply Alembic migrations. Set `DATABASE_URL` and `REDIS_URL` on the server. | Check the migration head and readiness. Durable events replay from PostgreSQL, and staff dashboards recover through polling. Production public intake requires readiness. |
| Evidence storage | Configure the private bucket and restricted server identity with `S3_*`. Use persistent local storage for the Compose setup when object storage is disabled. | Verify bucket readiness and authorized access with synthetic data. Restore evidence bytes and database references together in a staging drill. |
| Email and authenticated accounts | Use Mailpit for local tests. Configure secured `SMTP_*` and `MAIL_FROM` for approved external mail. Configure Google callback credentials only on the backend. | Verify delivery with authorized inboxes. Keep the email sign-in route available when Google is unavailable. |
| Speech | Set a configured `SPEECH_PROVIDER` and its server credentials. Local Whisper also needs FFmpeg and a multilingual model file. | Verify all pilot languages with controlled recordings and transcript correction. Public reporting supports typed input when speech is unavailable. |
| Maps and routes | Set the provider variables in [.env.example](../.env.example). Restrict any browser Maps key to the approved origin. Place routing service credentials on the server. | Verify route accuracy and ETA type against approved pilot routes. Coordinates and landmarks remain usable when tiles or route estimates are unavailable. |
| Agency communication | Enable SMS, IVR or an agency gateway only with an authorized provider and operating agreement. | Drill safe retries, acknowledgement and the independent partner fallback with synthetic recipients. Public preview report receipts establish no agency delivery. |

Provider setup and local commands are in the [README](../README.md). The [112 and 108 integration proposal](INTEGRATION_112_108.md) describes a prospective agency handoff. Production acceptance and dependencies are tracked in [production readiness](PRODUCTION_READINESS.md).
