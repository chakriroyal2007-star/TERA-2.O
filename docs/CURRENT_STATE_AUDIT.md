# TERA current state audit

React and Vite provide the six portals. FastAPI owns incident and role checks, PostgreSQL stores operational records, and Alembic manages schema revisions. The frontend and backend currently have separate container builds. The Vercel Python entry point can reach an externally provisioned database but does not provide persistent worker or storage infrastructure.

Citizen reporting, private tracking, role authentication, crew missions, hospital referrals, and handover are implemented in the main workflow. Routing, optimization, telemetry, speech, and companion each have dedicated backend modules. The prior workspace changes already isolated simulation mutations, added acknowledgement alerts, enabled local speech, and implemented satellite and pin controls. The operational dispatch and patient workflows still require extended acceptance tests. The research allocator is separate from operational dispatch.

The older verification report describes earlier revisions. It is historical evidence. The 112/108 document describes a proposed integration. The pilot plan does not establish partner approval or staffed coverage. Scripts and infrastructure contain local configuration and backup/restore helpers. CI contains backend, frontend, and seeded browser jobs.
