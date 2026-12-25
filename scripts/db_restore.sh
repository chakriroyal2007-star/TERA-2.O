#!/usr/bin/env sh
set -eu

case ${1:-} in
  *.sql|*.sql.gz)
    printf 'Legacy SQL archives require a separate recovery review. This command accepts custom-format .dump files only.\n' >&2
    exit 1
    ;;
esac
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec "$script_dir/../infrastructure/restore.sh" "$@"
