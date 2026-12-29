#!/usr/bin/env sh
# Exercise the Compose deployment with private, disposable data and credentials.
set -eu
if [ "${1:-}" != "--isolated" ]; then
  exec env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" sh "$0" --isolated
fi
cd "$(dirname "$0")/.."
umask 077
scratch=$(mktemp -d "${TMPDIR:-/tmp}/tera-compose.XXXXXXXX")
COMPOSE_PROJECT_NAME="tera-acceptance-$(date +%s)-$$"
COMPOSE_ENV_FILES="$scratch/compose.env"
TERA_BACKUP_STATUS_DIR="$scratch/status"
export COMPOSE_PROJECT_NAME COMPOSE_ENV_FILES TERA_BACKUP_STATUS_DIR

cleanup() {
  result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then
    docker compose ps >&2 || true
    docker compose logs --tail=80 >&2 || true
  fi
  docker compose --profile object-storage --profile notifications down --volumes --remove-orphans || result=1
  rm -rf "$scratch"
  exit "$result"
}

db_password=$(openssl rand -hex 24)
cat > "$COMPOSE_ENV_FILES" <<EOF
ENVIRONMENT=production
PUBLIC_URL=https://tera-acceptance.invalid
COOKIE_SECURE=true
SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$db_password
DATABASE_URL=postgresql+psycopg://tera:$db_password@postgres:5432/tera
S3_ENDPOINT=http://minio:9000
S3_ACCESS_KEY=tera-acceptance
S3_SECRET_KEY=$(openssl rand -hex 32)
TERA_OBJECT_STORAGE_IMAGE=pgsty/silo@sha256:4689ceceda2aa0fd266c3c25036442a5c3af47abff78598a29c6df567c0942b8
TERA_OBJECT_STORAGE_CLIENT_IMAGE=pgsty/mc@sha256:20164e69395ae07edfb81e9a5160cda33e36e86cdfabba6f11b7c3b8e5b5c8af
RESPONDER_PUSH_NOTIFICATIONS=true
RESPONDER_EMAIL_NOTIFICATIONS=false
ROUTING_PROVIDER=straight_line
PILOT_DISPATCH_ENFORCED=true
PUBLIC_EMERGENCY_INTAKE_ENABLED=true
APP_PORT=0
MAILPIT_PORT=0
EOF
unset db_password
mkdir "$TERA_BACKUP_STATUS_DIR"
chmod 0755 "$TERA_BACKUP_STATUS_DIR"
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

docker compose --profile object-storage up -d minio
docker compose --profile object-storage run --rm --no-deps storage-init
docker compose --profile object-storage --profile notifications up -d --build --wait --wait-timeout 180 frontend reservation-worker notification-worker
endpoint="http://$(docker compose port frontend 8080)"
curl -fsS --max-time 10 "$endpoint/" > /dev/null
curl -fsS --max-time 15 "$endpoint/api/v1/ready" > /dev/null
curl -fsS --max-time 15 "$endpoint/api/v1/public/intake-status" | python3 -c 'import json, sys; assert json.load(sys.stdin)["state"] != "open"'
docker compose exec -T backend python - <<'PY'
from datetime import timedelta
from secrets import token_hex

from app.db import SessionLocal
from app.models import OperatorDeskDuty, Organization, PilotOperatingApproval, PilotServiceArea, Session, User, now

timestamp = now()
with SessionLocal() as db:
    organization = Organization(name="Synthetic Compose Dispatch")
    db.add(organization)
    db.flush()
    operator = User(name="Synthetic Operator", email="operator@acceptance.invalid", verified=True,
                    organization_id=organization.id, role="operator")
    area = PilotServiceArea(organization_id=organization.id, latitude=13.63, longitude=79.42, radius_km=5,
                            staffed_from=timestamp - timedelta(minutes=1), staffed_until=timestamp + timedelta(minutes=10),
                            active=True, approval_reference="synthetic-drill", supported_categories=["other"])
    db.add_all([operator, area])
    db.flush()
    session = Session(user_id=operator.id, refresh_hash=token_hex(32), csrf_hash=token_hex(32),
                      expires_at=timestamp + timedelta(minutes=10))
    db.add(session)
    db.flush()
    db.add_all([
        OperatorDeskDuty(session_family_id=session.family_id, user_id=operator.id, organization_id=organization.id,
                         expires_at=timestamp + timedelta(minutes=10)),
        PilotOperatingApproval(organization_id=organization.id, approved_revision=area.approval_revision, active=True,
                               policy_reference="synthetic-drill", readiness_note="Disposable end-to-end check",
                               escalation_contact="Synthetic dispatch", fallback_procedure="Synthetic exercise only",
                               reviewed_at=timestamp),
    ])
    db.commit()
PY
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  if curl -fsS --max-time 10 "$endpoint/api/v1/public/intake-status" | python3 -c 'import json, sys; assert json.load(sys.stdin)["state"] == "open"' 2>/dev/null; then
    break
  fi
  sleep 2
done
curl -fsS --max-time 10 "$endpoint/api/v1/public/intake-status" | python3 -c 'import json, sys; assert json.load(sys.stdin)["state"] == "open"'
python3 - "$endpoint" "$scratch/acknowledged-cases" <<'PY'
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from time import perf_counter
from urllib.request import Request, urlopen
from uuid import uuid4

def submit(index):
    body = {
        "category": "other",
        "address": f"Isolated acceptance drill {index}",
        "description": "Synthetic end-to-end intake check",
        "idempotency_key": uuid4().hex,
    }
    request = Request(
        f"{sys.argv[1]}/api/v1/public/incidents",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    started = perf_counter()
    with urlopen(request, timeout=15) as response:
        assert response.status == 201
        result = json.load(response)
    return result["case_id"], perf_counter() - started

with ThreadPoolExecutor(max_workers=20) as pool:
    results = list(pool.map(submit, range(20)))
case_ids = {case_id for case_id, _ in results}
assert len(case_ids) == 20
Path(sys.argv[2]).write_text("\n".join(sorted(case_ids)) + "\n")
latencies = sorted(elapsed for _, elapsed in results)
print(f"20 intake acknowledgements through the deployed frontend, p95 {latencies[18]:.3f}s")
PY
docker compose exec -T backend python - <<'PY'
from uuid import uuid4
from urllib.error import HTTPError
from urllib.request import urlopen

from app.config import settings
from app.speech.storage import get_s3, load_audio, save_audio

payload = b"synthetic recovery drill" * 10
reference, _, _, _ = save_audio(payload, "audio/wav", str(uuid4()))
assert reference.startswith("s3://")
assert load_audio(reference)[0] == payload
bucket, key = reference.removeprefix("s3://").split("/", 1)
try:
    try:
        with urlopen(f"{settings().s3_endpoint}/{bucket}/{key}", timeout=5):
            raise AssertionError("MinIO permits anonymous recording access")
    except HTTPError as exc:
        assert exc.code == 403
finally:
    get_s3().delete_object(Bucket=bucket, Key=key)
PY

for worker in reservation responder_email; do
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    heartbeat=$(docker compose exec -T redis redis-cli GET "tera:worker:$worker")
    case "$heartbeat" in
      *'"running"'*) break ;;
    esac
    sleep 2
  done
  case "$heartbeat" in
    *'"running"'*) ;;
    *) printf 'Missing running heartbeat for %s\n' "$worker" >&2; exit 1 ;;
  esac
done

docker compose stop redis
status=$(curl -sS --max-time 15 -o /dev/null -w '%{http_code}' "$endpoint/api/v1/ready")
test "$status" = 503
docker compose up -d --wait --wait-timeout 60 redis
curl -fsS --retry 5 --retry-delay 2 --max-time 15 "$endpoint/api/v1/ready" > /dev/null

source_revision=$(docker compose exec -T postgres psql -XAt -U tera -d tera -c 'SELECT version_num FROM alembic_version')
test -n "$source_revision"
source_cases=$(docker compose exec -T postgres psql -XAt -U tera -d tera -c 'SELECT case_id FROM incidents ORDER BY case_id')
test "$source_cases" = "$(cat "$scratch/acknowledged-cases")"
sh infrastructure/backup.sh "$scratch/archives"
docker compose exec -T postgres createdb -U tera tera_recovery_test
TERA_RESTORE_DATABASE=tera_recovery_test sh infrastructure/restore.sh "$scratch"/archives/*.dump
restored_revision=$(docker compose exec -T postgres psql -XAt -U tera -d tera_recovery_test -c 'SELECT version_num FROM alembic_version')
test "$source_revision" = "$restored_revision"
restored_cases=$(docker compose exec -T postgres psql -XAt -U tera -d tera_recovery_test -c 'SELECT case_id FROM incidents ORDER BY case_id')
test "$source_cases" = "$restored_cases"
test -s "$TERA_BACKUP_STATUS_DIR/latest-success"
printf 'Compose startup, storage, workers, dependency recovery, and database restore passed.\n'
