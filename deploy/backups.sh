# Backups of a stack, used by backup.sh, restore.sh and deploy.sh after common.sh; not run on its own.
#
# /opt/energy/backups/<stack>/
#   <kind>-<UTC time>-<commit>.dump   the database; the newest few of each kind are kept
#   files/                            uploaded photos and documents
#
# There is one copy of the files, and it only grows: the app never changes a file, and a deleted
# one moves to archive/. So it fits every dump, and the same photos are not stored many times.

BACKUPS="$(dirname "$ROOT")/backups/$(basename "$ROOT")"
KEEP_DAILY=14
KEEP_OTHER=5

# A command in the database container, where POSTGRES_USER and POSTGRES_DB are set.
in_db() { compose exec -T db sh -c "$@"; }

# A command in the uploads folder. A container of its own, so it works while the backend is down.
in_uploads() { compose run --rm --no-deps -T backend sh -c 'cd /app/data/uploads && '"$1" sh "${@:2}"; }

saved_files() { (cd "$BACKUPS/files" && find . -type f -printf '%P\n' | sort); }

# Copy the files that the backup does not have yet. Runs after the dump, so every file the dump
# mentions is already there; files still being uploaded are newer and wait for the next backup.
save_new_files() {
    local cutoff list="$BACKUPS/new-files.list" incoming="$BACKUPS/incoming"
    cutoff="$(date +%s)"
    sleep 2
    # shellcheck disable=SC2016 # $1 belongs to the shell in the container
    in_uploads 'find . -type f ! -newermt "@$1" -printf "%P\n"' "$cutoff" < /dev/null > "$list.all" || return 1
    LC_ALL=C sort "$list.all" | LC_ALL=C comm -23 - <(LC_ALL=C saved_files) > "$list" || return 1
    if [ -s "$list" ]; then
        # Through a folder of their own: an interrupted copy must not pass for a saved file.
        rm -rf "$incoming"
        mkdir "$incoming" || return 1
        in_uploads 'tar -c -T -' < "$list" | tar -x -C "$incoming" || return 1
        cp -rl "$incoming/." "$BACKUPS/files/" || return 1
        rm -rf "$incoming"
    fi
    echo "New files saved: $(wc -l < "$list")"
    rm -f "$list" "$list.all"
}

drop_old_dumps() {
    find "$BACKUPS" -maxdepth 1 -name "$1-*.dump" | LC_ALL=C sort | head -n "-$2" | xargs -r rm -f --
}

# make_backup <kind> <running commit>. Every step is checked by hand: the callers use the result
# in a condition, and there `set -e` does not work.
make_backup() {
    local kind="$1" keep="$KEEP_OTHER" name
    if [ "$kind" = daily ]; then keep="$KEEP_DAILY"; fi
    name="$BACKUPS/$kind-$(date -u +%Y%m%dT%H%M%SZ)-$2.dump"

    # shellcheck disable=SC2016 # the variables belong to the database container
    if (umask 077 && mkdir -p "$BACKUPS/files" \
        && in_db 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' < /dev/null > "$name.partial" \
        && in_db 'pg_restore --list' < "$name.partial" > /dev/null \
        && save_new_files \
        && mv "$name.partial" "$name"); then
        drop_old_dumps "$kind" "$keep"
        echo "Backup saved: $name"
    else
        rm -f "$name.partial"
        echo "Backup failed" >&2
        return 1
    fi
}

# Only the live stack has data worth keeping, and a first deploy has nothing to save yet.
backup_before_deploy() {
    if [ -n "$1" ] && grep -q '^APP_ENV=production' .env.deploy; then
        make_backup deploy "$1"
    fi
}
