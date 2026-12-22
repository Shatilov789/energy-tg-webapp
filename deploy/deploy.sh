#!/usr/bin/env bash
# Deploy a commit whose images CI has already pushed:  deploy/deploy.sh <full commit sha>
# The live stack is backed up before the migrations; without a backup the deploy stops.
# If the new version does not come up, the running one is put back and the script fails.
set -euo pipefail

# Everything is inside main: the checkout replaces this file while it runs.
main() {
    local version="${1:-}" current
    if [[ ! "$version" =~ ^[0-9a-f]{40}$ ]]; then
        echo "Usage: deploy/deploy.sh <full commit sha>" >&2
        exit 2
    fi
    source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
    source "$ROOT/deploy/backups.sh"
    current="$(saved_version current)"

    select_version "$version"
    # The old version keeps serving while images download and migrations run.
    if compose pull --quiet \
        && backup_before_deploy "$current" \
        && migrate \
        && start_version; then
        remember_version "$version"
        echo "Deployed $version"
        return
    fi

    echo "Deploy of $version failed" >&2
    compose logs --no-color --tail 50 backend >&2 || true
    if [ -n "$current" ]; then
        echo "Putting back $current" >&2
        select_version "$current"
        start_version
        echo "$current is running again" >&2
    fi
    exit 1
}

main "$@"
exit
