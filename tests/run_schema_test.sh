#!/bin/sh
# Runs the schema against a throwaway local Postgres. Needs Postgres 14+ binaries.
set -e
BIN=${PG_BIN:-/usr/lib/postgresql/16/bin}
DIR=$(mktemp -d); chown postgres "$DIR"
su postgres -c "$BIN/initdb -D $DIR/data -A trust >/dev/null"
su postgres -c "$BIN/pg_ctl -D $DIR/data -o '-p 54329 -k $DIR' -l $DIR/log start >/dev/null"
trap "su postgres -c '$BIN/pg_ctl -D $DIR/data stop >/dev/null'; rm -rf $DIR" EXIT
sleep 2
P="psql -h $DIR -p 54329 -U postgres -v ON_ERROR_STOP=1 -q postgres"
HERE=$(dirname "$0")
$P -f "$HERE/harness.sql"
for f in "$HERE"/../supabase/migrations/*.sql; do $P -f "$f"; done
$P -f "$HERE/schema_test.sql"
