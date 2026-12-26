#!/usr/bin/env bash
# Control the local development Postgres.
#
#   ./db.sh start | stop | status | psql | backup | logs
#
# The cluster lives in ~/pgdata/golden-age (outside /tmp, so it survives
# a reboot) and listens on 5434 to avoid clashing with any default install.
set -euo pipefail

PGBIN="${PGBIN:-/opt/homebrew/opt/postgresql@16/bin}"
PGDATA="${PGDATA:-$HOME/pgdata/golden-age}"
PGPORT="${PGPORT:-5434}"
PGUSER="${PGUSER:-golden}"
PGDATABASE="${PGDATABASE:-golden_age}"
LOGFILE="$HOME/pgdata/golden-age.log"
BACKUPS="$HOME/pgdata/backups"

[ -x "$PGBIN/pg_ctl" ] || { echo "Postgres not found at $PGBIN" >&2; exit 1; }

case "${1:-status}" in
  start)
    if "$PGBIN/pg_isready" -h localhost -p "$PGPORT" -U "$PGUSER" >/dev/null 2>&1; then
      echo "already running on port $PGPORT"
    else
      if [ ! -d "$PGDATA" ]; then
        mkdir -p "$(dirname "$PGDATA")"
        "$PGBIN/initdb" -D "$PGDATA" -U "$PGUSER" --auth=trust --encoding=UTF8 --locale=C >/dev/null
        FRESH=1
      fi
      "$PGBIN/pg_ctl" -D "$PGDATA" -o "-p $PGPORT -k /tmp" -l "$LOGFILE" start >/dev/null
      for _ in $(seq 1 20); do
        "$PGBIN/pg_isready" -h localhost -p "$PGPORT" -U "$PGUSER" >/dev/null 2>&1 && break
        sleep 1
      done
      if [ -n "${FRESH:-}" ]; then
        "$PGBIN/createdb" -h localhost -p "$PGPORT" -U "$PGUSER" "$PGDATABASE"
      fi
      echo "started on port $PGPORT"
    fi
    ;;
  stop)
    "$PGBIN/pg_ctl" -D "$PGDATA" -m fast stop >/dev/null && echo "stopped"
    ;;
  status)
    "$PGBIN/pg_ctl" -D "$PGDATA" status || true
    ;;
  psql)
    shift
    exec "$PGBIN/psql" -h localhost -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" "$@"
    ;;
  backup)
    mkdir -p "$BACKUPS"
    out="$BACKUPS/${PGDATABASE}-$(date +%Y%m%d-%H%M%S).dump"
    "$PGBIN/pg_dump" -h localhost -p "$PGPORT" -U "$PGUSER" -Fc -d "$PGDATABASE" -f "$out"
    echo "$out"
    ;;
  logs)
    tail -n "${2:-40}" "$LOGFILE"
    ;;
  *)
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
