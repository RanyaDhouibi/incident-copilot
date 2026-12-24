#!/usr/bin/env bash
# Smoke test of the demo: start the stack, ask two questions through the API, check the answers.
set -euo pipefail

PROJECT=copilot-smoke
COMPOSE="docker compose -p $PROJECT -f docker-compose.yml -f docker-compose.smoke.yml"
BASE=http://localhost:8000/api/v1
WORK=$(mktemp -d)

cleanup() {
  $COMPOSE down -v > /dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

$COMPOSE up -d --build

status=""
for _ in $(seq 1 90); do
  status=$(docker inspect -f '{{.State.Health.Status}}' "$PROJECT-api-1" 2>/dev/null || true)
  [ "$status" = healthy ] && break
  init=$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$PROJECT-init-1" 2>/dev/null || true)
  case "$init" in
    "exited 0" | "") ;;
    exited*)
      echo "FAIL: the init service failed"
      $COMPOSE logs --tail 40 init
      exit 1
      ;;
  esac
  sleep 5
done
if [ "$status" != healthy ]; then
  echo "FAIL: the API did not become healthy"
  $COMPOSE logs --tail 40 init api
  exit 1
fi

health=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/health")
purge=$(docker inspect -f '{{.State.Running}}' "$PROJECT-purge-1" 2>/dev/null || echo missing)
nokey=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/answer" \
  -H 'Content-Type: application/json' -d '{"query": "payments service returns 502 errors"}')

KEY=$($COMPOSE exec -T api python -m copilot.cli create-key --name smoke --role reader \
  | grep -o 'icp_[A-Za-z0-9_-]*' | tail -1)
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  echo "::add-mask::$KEY"
fi

ask() { # $1 = question, $2 = file that receives the answer
  curl -s -o "$2" -w '%{http_code}' -X POST "$BASE/answer" \
    -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
    -d "{\"query\": \"$1\", \"limit\": 3}"
}
covered=$(ask "payments service returns 502 errors" "$WORK/covered.json")
offtopic=$(ask "what is the best pasta recipe for dinner" "$WORK/offtopic.json")

python3 - "$health" "$nokey" "$covered" "$offtopic" "$WORK" "$purge" << 'PY'
import json
import sys

health, nokey, covered, offtopic, work, purge = sys.argv[1:7]
problems = []


def check(ok, message):
    print(("ok   " if ok else "FAIL ") + message)
    if not ok:
        problems.append(message)


def load(name):
    with open(f"{work}/{name}.json") as handle:
        return json.load(handle)


check(health == "200", f"health answers 200 (got {health})")
check(purge == "true", f"the log purge service is running (got {purge})")
check(nokey == "401", f"a question without key is refused with 401 (got {nokey})")
check(covered == "200", f"the covered question answers 200 (got {covered})")
check(offtopic == "200", f"the off-topic question answers 200 (got {offtopic})")
if covered == "200":
    answer = load("covered")
    check(answer.get("abstained") is False, "the covered question is answered")
    check(answer.get("verified") is True, "its citations are verified")
    check(answer.get("model") == "openai_compatible", "the answer comes through the model client")
    check(len(answer.get("sources", [])) > 0, "it comes with sources")
if offtopic == "200":
    check(load("offtopic").get("abstained") is True, "the off-topic question is abstained")
if problems:
    sys.exit(1)
print("smoke test passed")
PY
