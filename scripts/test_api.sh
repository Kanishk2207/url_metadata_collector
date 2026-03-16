#!/usr/bin/env bash
set -euo pipefail

# Configurable variables (override via env when running the script).
BASE_URL="${BASE_URL:-http://localhost:8000}"
HEALTH_URL="${HEALTH_URL:-${BASE_URL}/health}"
POST_URL="${POST_URL:-${BASE_URL}/api/v1/metadata}"
GET_URL="${GET_URL:-${BASE_URL}/api/v1/metadata}"

URL_POST_PRIMARY="${URL_POST_PRIMARY:-https://pypi.org/project/fastapi/}"
URL_POST_SECONDARY="${URL_POST_SECONDARY:-https://docs.python.org/3/}"
URL_GET_CACHE_MISS="${URL_GET_CACHE_MISS:-https://www.github.com}"

POLL_RETRIES="${POLL_RETRIES:-10}"
POLL_SLEEP_SECONDS="${POLL_SLEEP_SECONDS:-1}"

has_jq() {
  command -v jq >/dev/null 2>&1
}

print_body() {
  local body="$1"
  if has_jq; then
    echo "$body" | jq .
  else
    echo "$body"
  fi
}

request() {
  local method="$1"
  local url="$2"
  local data="${3:-}"

  local response
  if [[ -n "$data" ]]; then
    response=$(curl -sS -X "$method" "$url" \
      -H "Content-Type: application/json" \
      -d "$data" \
      -w "\nHTTP_STATUS:%{http_code}")
  else
    response=$(curl -sS -X "$method" "$url" \
      -w "\nHTTP_STATUS:%{http_code}")
  fi

  local body status
  body=$(echo "$response" | sed '$d')
  status=$(echo "$response" | awk -F: '/HTTP_STATUS/ {print $2}')

  echo "Status: $status"
  print_body "$body"
  echo

  REQUEST_STATUS="$status"
  REQUEST_BODY="$body"
}

poll_get_until_200() {
  local url_value="$1"

  echo "Polling GET for URL: $url_value"
  for ((i=1; i<=POLL_RETRIES; i++)); do
    echo "Attempt $i/$POLL_RETRIES"
    request "GET" "${GET_URL}?url=${url_value}"

    if [[ "$REQUEST_STATUS" == "200" ]]; then
      echo "Metadata is available (200)."
      return 0
    fi

    sleep "$POLL_SLEEP_SECONDS"
  done

  echo "Timed out waiting for 200 after $POLL_RETRIES attempts."
  return 1
}

echo "=== 1) Health check ==="
request "GET" "$HEALTH_URL"

echo "=== 2) POST primary URL ==="
request "POST" "$POST_URL" "{\"url\":\"${URL_POST_PRIMARY}\"}"

echo "=== 3) POST secondary URL ==="
request "POST" "$POST_URL" "{\"url\":\"${URL_POST_SECONDARY}\"}"

echo "=== 4) GET existing URL (expect 200) ==="
request "GET" "${GET_URL}?url=${URL_POST_PRIMARY}"

echo "=== 5) GET cache-miss URL (expect 202 first) ==="
request "GET" "${GET_URL}?url=${URL_GET_CACHE_MISS}"

echo "=== 6) Poll cache-miss URL until 200 ==="
poll_get_until_200 "$URL_GET_CACHE_MISS"

echo "Done."
