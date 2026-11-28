#!/bin/sh
# Daily PostgreSQL backup (compose service `backup`, postgres image = the db's
# major version, so pg_dump matches the server).
#
#   pg-backup.sh          loop: a dump at BACKUP_AT (local time, TZ) every day;
#                         on start, one dump at once when the newest dump is
#                         older than 24 h (or there is none)
#   pg-backup.sh now      one dump, then exit (manual: docker compose exec backup pg-backup.sh now)
#
# Files: /backups/frameyab-YYYYmmdd-HHMMSS.dump (pg_dump -Fc, custom format);
# written to a .partial file first, renamed when complete. The newest
# BACKUP_KEEP (14) dumps are kept, older ones deleted. Connection: PGHOST,
# PGUSER, PGPASSWORD, PGDATABASE (libpq environment).
set -u

DIR=/backups
KEEP="${BACKUP_KEEP:-14}"
AT="${BACKUP_AT:-03:30}"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S %z') backup: $*"; }

dump() {
    stamp=$(date '+%Y%m%d-%H%M%S')
    file="$DIR/${PGDATABASE}-$stamp.dump"
    start=$(date +%s)
    pg_dump -Fc --no-owner -f "$file.partial"
    rc=$?
    if [ "$rc" -eq 0 ]; then
        mv "$file.partial" "$file"
        size=$(wc -c < "$file" | tr -d ' ')
        log "OK $file ($size bytes, $(( $(date +%s) - start )) s)"
    else
        rm -f "$file.partial"
        log "FAILED: pg_dump exit $rc - previous dumps kept"
        return 1
    fi
    # keep the newest $KEEP dumps
    ls -1t "$DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
        rm -f "$old" && log "deleted old dump $old"
    done
    return 0
}

newest_age_s() {
    newest=$(ls -1t "$DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | head -n 1)
    [ -n "$newest" ] || { echo 999999999; return; }
    echo $(( $(date +%s) - $(stat -c %Y "$newest") ))
}

seconds_until() {
    now=$(date +%s)
    target=$(date -d "$(date '+%Y-%m-%d') $AT" +%s 2>/dev/null) || target=""
    if [ -z "$target" ]; then
        log "invalid BACKUP_AT '$AT', using 03:30"
        AT=03:30
        target=$(date -d "$(date '+%Y-%m-%d') $AT" +%s)
    fi
    [ "$target" -gt "$now" ] || target=$((target + 86400))
    echo $((target - now))
}

mkdir -p "$DIR"

if [ "${1:-}" = "now" ]; then
    dump
    exit $?
fi

trap 'log "stopping"; exit 0' TERM INT

log "daily at $AT ($(date +%Z)), keep $KEEP, dir $DIR"
age=$(newest_age_s)
if [ "$age" -gt 86400 ]; then
    log "newest dump is older than 24 h (or missing): dumping now"
    dump
else
    log "newest dump is $((age / 3600)) h old: no dump at start"
fi

while true; do
    wait_s=$(seconds_until)
    log "waiting: next dump in $((wait_s / 60)) min"
    # sleep in the background + wait, so SIGTERM is handled at once
    sleep "$wait_s" &
    wait $!
    dump
done
