#!/usr/bin/env bash
# Return to the previously deployed version, without building:  deploy/rollback.sh
# Only the code goes back. Migrations are not undone, so they must stay compatible with the
# previous version (add, do not drop or rename).
set -euo pipefail

# Everything is inside main: the checkout replaces this file while it runs.
main() {
    local version
    source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
    version="$(saved_version previous)"
    if [ -z "$version" ]; then
        echo "There is no previous version to return to" >&2
        exit 1
    fi
    select_version "$version"
    start_version
    remember_version "$version"
    echo "Rolled back to $version"
}

main "$@"
exit
