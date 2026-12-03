#!/bin/bash
# Start two throwaway Postgres servers without Docker (one per service).
# Needs Postgres binaries installed. Usage: scripts/local_pg.sh start|stop
BIN=${PG_BIN:-$(dirname "$(command -v initdb || ls /usr/lib/postgresql/*/bin/initdb | tail -1)")}
MODE=${1:-start}
RUN="" ; [ "$(id -u)" = 0 ] && RUN="runuser -u postgres --"
for spec in "api 5433 payments" "provider 5434 provider"; do
  set -- $spec; dir=/tmp/pg-$1


  if [ "$MODE" = stop ]; then $RUN $BIN/pg_ctl -D $dir stop -m fast >/dev/null 2>&1; continue; fi
  if [ ! -d $dir ]; then
    mkdir -p $dir && { [ -n "$RUN" ] && chown postgres $dir; }
    $RUN $BIN/initdb -D $dir -U postgres -A trust -E UTF8 --locale=C.UTF-8 >/dev/null
  fi
  $RUN $BIN/pg_isready -p $2 -h localhost >/dev/null 2>&1 || $RUN $BIN/pg_ctl -D $dir -o "-p $2 -c max_connections=200 -c unix_socket_directories=/tmp" -l $dir/log -w start >/dev/null
  $RUN $BIN/psql -h localhost -p $2 -U postgres -tc "SELECT 1 FROM pg_roles WHERE rolname='demo'" | grep -q 1 || $RUN $BIN/psql -h localhost -p $2 -U postgres -qc "CREATE ROLE demo LOGIN PASSWORD 'demo'"
  $RUN $BIN/psql -h localhost -p $2 -U postgres -tc "SELECT 1 FROM pg_database WHERE datname='$3'" | grep -q 1 || $RUN $BIN/psql -h localhost -p $2 -U postgres -qc "CREATE DATABASE $3 OWNER demo"
  echo "postgres for $1 on :$2 (db $3)"
done
