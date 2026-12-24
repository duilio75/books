#!/bin/sh
# Run a Postgres client command against the database described in a .env.
#
# Maps the app's DB_* settings to the PG* variables that pg_dump, pg_restore
# and psql read, then runs the given command. The password never appears on a
# command line.
#
#   pg-env.sh path/to/.env command [args...]
#
# Used by `make pull-db` (piped to the server over ssh) and `make restore-db`.

ENV_FILE="$1"
if [ -z "$ENV_FILE" ] || [ ! -r "$ENV_FILE" ]; then
    echo "pg-env.sh: cannot read .env at '$ENV_FILE'" >&2
    exit 1
fi
shift

# Last value of KEY in the .env, without surrounding quotes. The file is not
# sourced: its values are not guaranteed to be valid shell.
env_value() {
    sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 \
        | sed -e 's/\r$//' -e 's/^["'\'']//' -e 's/["'\'']$//'
}

PGDATABASE=$(env_value DB_NAME)
PGUSER=$(env_value DB_USER)
PGPASSWORD=$(env_value DB_PWD)
PGHOST=$(env_value DB_HOST)
PGPORT=$(env_value DB_PORT)

if [ -z "$PGDATABASE" ]; then
    echo "pg-env.sh: DB_NAME not set in $ENV_FILE" >&2
    exit 1
fi

export PGDATABASE PGUSER PGPASSWORD
[ -n "$PGHOST" ] && export PGHOST
[ -n "$PGPORT" ] && export PGPORT

exec "$@"
