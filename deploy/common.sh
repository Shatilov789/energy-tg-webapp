# Shared by deploy.sh and rollback.sh; not run on its own.
# A stack is a clone of the repository (/opt/energy/test, /opt/energy/production) with its .env.deploy.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="$ROOT/.deploy"
cd "$ROOT" || exit 1
mkdir -p "$STATE"

# One deploy or rollback of a stack at a time.
exec 9>"$STATE/lock"
flock -n 9 || { echo "Another deploy or rollback of this stack is running" >&2; exit 1; }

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

start_version() { compose up -d --no-build --wait --wait-timeout 180; }

remember_version() {
    local current
    current="$(saved_version current)"
    if [ -n "$current" ] && [ "$current" != "$1" ]; then
        echo "$current" > "$STATE/previous"
    fi
    echo "$1" > "$STATE/current"
}
