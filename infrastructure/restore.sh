#!/usr/bin/env sh
set -eu

postgres_command() {
  if [ "${TERA_RECOVERY_NATIVE:-0}" = 1 ]; then
    : "${PGHOST:?Set PGHOST for native recovery}"
    : "${PGUSER:?Set PGUSER for native recovery}"
    : "${PGDATABASE:?Set PGDATABASE for native recovery}"
    POSTGRES_USER=$PGUSER POSTGRES_DB=$PGDATABASE "$@"
  elif [ -n "${TERA_RESTORE_DATABASE:-}" ]; then
    docker compose exec -T -e "POSTGRES_DB=$TERA_RESTORE_DATABASE" postgres "$@"
  else
    docker compose exec -T postgres "$@"
  fi
}

if [ "$#" -ne 1 ] || [ ! -s "$1" ]; then
  printf 'Usage: restore.sh backup.dump (into an empty database)\n' >&2
  exit 1
fi
postgres_command pg_restore --list < "$1" > /dev/null

# Keep the preflight and restore in one transaction. Reject schema objects before
# reading the archive SQL, including existing TERA data or migration records.
postgres_command sh -c '
  set -eu
  umask 077
  archive=$(mktemp)
  sql=$(mktemp)
  script=$(mktemp)
  trap '\''rm -f "$archive" "$sql" "$script"'\'' EXIT
  cat > "$archive"
  pg_restore --no-owner --no-privileges --file="$sql" "$archive"
  {
    printf "%s\n" "DO \$guard\$ BEGIN" \
      "IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname NOT IN ('\''pg_catalog'\'', '\''information_schema'\'', '\''public'\'') AND nspname NOT LIKE '\''pg_%'\'')" \
      "OR EXISTS (SELECT 1 FROM pg_class WHERE relnamespace = '\''public'\''::regnamespace)" \
      "OR EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = '\''public'\''::regnamespace)" \
      "OR EXISTS (SELECT 1 FROM pg_type WHERE typnamespace = '\''public'\''::regnamespace)" \
      "THEN RAISE EXCEPTION '\''Restore target must be empty'\''; END IF; END \$guard\$;"
    cat "$sql"
  } > "$script"
  psql -X --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" --set=ON_ERROR_STOP=1 --single-transaction --file="$script"
' < "$1"
printf 'Database restore completed\n'
