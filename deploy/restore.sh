#!/usr/bin/env bash
# Put the database and the files of this stack back from a backup:
#   deploy/restore.sh [--yes] /opt/energy/backups/<stack>/<name>.dump
# Files are taken from files/ next to the dump; only missing or damaged ones are written. The
# current database is not erased, it stays under another name.
set -euo pipefail

restore_files() {
    local list
    list="$(mktemp)"
    # By size too: a file cut short by a failure is replaced.
    LC_ALL=C comm -13 \
        <(in_uploads 'find . -type f -printf "%s %P\n"' < /dev/null | LC_ALL=C sort) \
        <(cd "$BACKUPS/files" && find . -type f -printf '%s %P\n' | LC_ALL=C sort) \
        | cut -d ' ' -f 2- > "$list"
    if [ -s "$list" ]; then
        tar -c -C "$BACKUPS/files" -T "$list" | in_uploads 'tar -x --no-same-owner'
    fi
    echo "Files put back: $(wc -l < "$list")"
    rm -f "$list"
}

main() {
    local confirmed="" dump answer old
    if [ "${1:-}" = --yes ]; then confirmed=1; shift; fi
    if [ ! -f "${1:-}" ]; then
        echo "Usage: deploy/restore.sh [--yes] <file.dump>" >&2
        exit 2
    fi
    dump="$(realpath "$1")"
    source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
    source "$ROOT/deploy/backups.sh"
    # The dump may come from another place, such as the old server.
    BACKUPS="$(dirname "$dump")"
    if [ ! -d "$BACKUPS/files" ]; then
        echo "There is no files/ folder next to the dump" >&2
        exit 1
    fi
    IMAGE_TAG="$(saved_version current)"
    if [ -z "$IMAGE_TAG" ]; then
        echo "Deploy a version first: deploy/deploy.sh <commit>" >&2
        exit 1
    fi
    export IMAGE_TAG

    if [ -z "$confirmed" ]; then
        read -r -p "Replace the data of $ROOT with $(basename "$dump")? Type yes: " answer
        [ "$answer" = yes ] || exit 1
    fi

    # Load into a new database first: if the dump is bad, the running one is not affected.
    compose up -d --no-build --wait db
    # shellcheck disable=SC2016 # the variables belong to the database container
    in_db 'dropdb --if-exists -U "$POSTGRES_USER" "${POSTGRES_DB}_restore" \
        && createdb -U "$POSTGRES_USER" "${POSTGRES_DB}_restore"' < /dev/null
    # shellcheck disable=SC2016
    in_db 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "${POSTGRES_DB}_restore"' < "$dump"
    restore_files

    old="before_$(date -u +%Y%m%d%H%M%S)"
    # Whatever happens from here on, the backend must not stay down.
    trap 'compose up -d --no-build backend' ERR
    compose stop backend
    # shellcheck disable=SC2016
    in_db 'psql -q -1 -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
        -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO \"${POSTGRES_DB}_$1\"" \
        -c "ALTER DATABASE \"${POSTGRES_DB}_restore\" RENAME TO \"$POSTGRES_DB\""' sh "$old" < /dev/null
    # An older dump may lack the latest migrations.
    migrate
    trap - ERR
    start_version
    echo "Restored $(basename "$dump"); the replaced database is kept as <database>_$old"
}

main "$@"
exit
