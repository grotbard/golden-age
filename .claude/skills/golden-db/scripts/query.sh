#!/usr/bin/env bash
# Read the local golden-age database. Every session is read-only.
#
#   query.sh "SELECT ..."          a table
#   query.sh --csv "SELECT ..."    CSV
#   query.sh --file query.sql      from a file (- for stdin)
#   query.sh --schema [table]      the tables, or the columns of one
#   query.sh --db NAME ...         another local database (default golden_age)
#
# It guards against accidents. It is not a wall against someone who wants to get around it.
set -euo pipefail

PSQL="${PGBIN:-/opt/homebrew/opt/postgresql@16/bin}/psql"
[ -x "$PSQL" ] || PSQL="$(command -v psql)" || { echo "psql not found" >&2; exit 1; }

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }

db=golden_age sql="" table="" schema=0 format=()
while [ $# -gt 0 ]; do
  case "$1" in
    --db)     db="${2:?--db needs a name}"; shift 2 ;;
    --csv)    format=(--csv); shift ;;
    --file)   sql="$(cat -- "${2:?--file needs a path}")"; shift 2 ;;
    --schema) schema=1; shift ;;
    -h|--help) usage 0 ;;
    -*)       echo "unknown option: $1" >&2; usage ;;
    *)        if [ $schema = 1 ]; then table="$1"; else sql="$1"; fi; shift ;;
  esac
done
# A name only: a connection string here could point somewhere else.
[[ "$db" =~ ^[A-Za-z0-9_]+$ ]] || { echo "--db takes the name of a local database" >&2; exit 1; }

if [ $schema = 1 ]; then
  [[ "$table" =~ ^[a-z0-9_]*$ ]] || { echo "not a table name: $table" >&2; exit 1; }
  if [ -n "$table" ]; then
    sql="SELECT column_name, data_type, is_nullable FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = '$table' ORDER BY ordinal_position"
  else
    sql="SELECT table_name, string_agg(column_name, ', ' ORDER BY ordinal_position) AS columns
         FROM information_schema.columns WHERE table_schema = 'public' GROUP BY 1 ORDER BY 1"
  fi
elif [ -z "$sql" ]; then
  usage
elif grep -qiwE 'users|citizens?(_[a-z_]+)?|political_profiles' <<<"$sql"; then
  echo "refused: account tables hold personal data and political opinions" >&2
  exit 1
fi

# psql runs these itself: \! opens a shell and \c connects to another server.
if [[ "$sql" =~ ^[[:space:]]*\\ ]]; then
  echo "refused: psql commands, which start with a backslash. Use --schema, or SQL" >&2
  exit 1
fi

unset PGSERVICE PGHOSTADDR
export PGOPTIONS='-c default_transaction_read_only=on -c role=pg_read_all_data -c statement_timeout=30s -c timezone=Asia/Jerusalem'
exec "$PSQL" -X -w -v ON_ERROR_STOP=1 -P pager=off -P null=∅ ${format[@]+"${format[@]}"} \
  -h localhost -p "${PGPORT:-5434}" -U golden -d "$db" -c "$sql"
