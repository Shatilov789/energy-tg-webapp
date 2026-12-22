# Shared by the scripts of this folder; not run on its own.
# A stack is a clone of the repository (/opt/energy/test, /opt/energy/production) with its .env.deploy.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="$ROOT/.deploy"
cd "$ROOT" || exit 1
mkdir -p "$STATE"

# One deploy, rollback, backup or restore of a stack at a time. A script may wait for its turn:
# LOCK_WAIT is in seconds and is set before this file is sourced.
exec 9>"$STATE/lock"
flock -w "${LOCK_WAIT:-0}" 9 || { echo "Another operation on this stack is running" >&2; exit 1; }

saved_version() { cat "$STATE/$1" 2>/dev/null || true; }

compose() {
    docker compose -p "energy-$(basename "$ROOT")" --env-file .env.deploy \
        -f docker-compose.deploy.yml "$@"
}

# Switch the compose file and the image tag to one commit.
select_version() {
    git cat-file -e "$1^{commit}" 2>/dev/null || git fetch --quiet origin "$1"
    git checkout --quiet --force --detach "$1"
    export IMAGE_TAG="$1"
}

migrate() { compose run --rm -T backend alembic -c backend/alembic.ini upgrade head; }

start_version() { compose up -d --no-build --wait --wait-timeout 180; }

remember_version() {
    local current
    current="$(saved_version current)"
    if [ -n "$current" ] && [ "$current" != "$1" ]; then
        echo "$current" > "$STATE/previous"
    fi
    echo "$1" > "$STATE/current"
}
