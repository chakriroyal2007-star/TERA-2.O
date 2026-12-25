#!/usr/bin/env sh
set -eu

postgres_command() {
  if [ "${TERA_RECOVERY_NATIVE:-0}" = 1 ]; then
    : "${PGHOST:?Set PGHOST for native recovery}"
    : "${PGUSER:?Set PGUSER for native recovery}"
    : "${PGDATABASE:?Set PGDATABASE for native recovery}"
    POSTGRES_USER=$PGUSER POSTGRES_DB=$PGDATABASE "$@"
  else
    docker compose exec -T postgres "$@"
  fi
}
umask 077

status_dir=${TERA_BACKUP_STATUS_DIR:-}
temporary=""
complete=0

record_status() {
  [ -n "$status_dir" ] || return 0
  (umask 022 && mkdir -p "$status_dir") || return 1
  status_file=$(mktemp "$status_dir/.tera-status.XXXXXXXX") || return 1
  if printf '%s %s\n' "$1" "$(date -u +%s)" > "$status_file" &&
    chmod 0644 "$status_file" && mv "$status_file" "$status_dir/$2"; then
    return 0
  fi
  rm -f "$status_file"
  return 1
}

record_attempt() {
  record_status "$@" || printf 'Unable to write backup monitoring status.\n' >&2
}

clean_up() {
  if [ -n "$temporary" ]; then rm -f "$temporary"; fi
  if [ "$complete" -eq 0 ]; then record_attempt failed latest-attempt; fi
}
trap clean_up EXIT
trap 'exit 1' HUP INT TERM

backup_dir=${1:-./backups}
mkdir -p "$backup_dir"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
temporary=$(mktemp "$backup_dir/.tera-$stamp.XXXXXXXX")
archive="$backup_dir/tera-$stamp-${temporary##*.}.dump"

postgres_command sh -c '
  exec pg_dump --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" --format=custom
' > "$temporary"
test -s "$temporary"
postgres_command pg_restore --list < "$temporary" > /dev/null
mv "$temporary" "$archive"
complete=1
record_attempt succeeded latest-success
record_attempt succeeded latest-attempt
printf 'Database backup written to %s\n' "$archive"
