#!/usr/bin/env bash
# Back up the database and the uploaded files of this stack:  deploy/backup.sh [daily]
# Cron runs it with "daily"; without it the backup is "manual". See backups.sh for what is kept.
set -euo pipefail

main() {
    local kind="${1:-manual}"
    if [[ ! "$kind" =~ ^(daily|manual)$ ]]; then
        echo "Usage: deploy/backup.sh [daily]" >&2
        exit 2
    fi
    # A deploy may be running when cron starts this.
    # shellcheck disable=SC2034 # common.sh reads it
    LOCK_WAIT=900
    source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
    source "$ROOT/deploy/backups.sh"
    IMAGE_TAG="$(saved_version current)"
    if [ -z "$IMAGE_TAG" ]; then
        echo "Nothing is deployed here yet" >&2
        exit 1
    fi
    export IMAGE_TAG
    make_backup "$kind" "$IMAGE_TAG"
}

main "$@"
exit
