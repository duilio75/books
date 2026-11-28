#!/bin/sh
# Daily ping of the book search service (BOOK_SEARCH_URL) so it stays awake.
#
# The URL is read from the app's .env, so the ping always targets the same
# service the app uses. Runs one tiny search and logs a single line; exits
# non-zero when the service does not answer with a 2xx.
#
#   ping-book-search.sh [path/to/.env]     (default: .env next to this script)
#
# Installed on the server by `make install-ping` (see Makefile).

ENV_FILE="${1:-$(dirname "$0")/.env}"

# Last value of KEY in the .env, without surrounding quotes. The file is not
# sourced: its values are not guaranteed to be valid shell.
env_value() {
    sed -n "s/^$1=//p" "$ENV_FILE" 2>/dev/null | tail -n 1 | sed -e 's/^["'\'']//' -e 's/["'\'']$//'
}

now() { date '+%Y-%m-%d %H:%M:%S'; }

URL=$(env_value BOOK_SEARCH_URL)
MODE=$(env_value BOOK_SEARCH_MODE)

if [ -z "$URL" ]; then
    echo "$(now) FAIL BOOK_SEARCH_URL not set in $ENV_FILE"
    exit 1
fi

# A sleeping service can take a while to wake up: allow a long first answer and
# retry a few times before giving up.
OUT=$(curl -sS -f -o /dev/null \
    -w '%{http_code} %{time_total}s' \
    --max-time 120 --retry 3 --retry-delay 30 --retry-all-errors \
    -G --data-urlencode "q=ping" --data-urlencode "k=1" \
    --data-urlencode "mode=${MODE:-vector}" \
    "$URL" 2>&1)
STATUS=$?

if [ "$STATUS" -eq 0 ]; then
    echo "$(now) OK   $URL $OUT"
else
    echo "$(now) FAIL $URL $(echo "$OUT" | tr '\n' ' ')"
fi
exit "$STATUS"
