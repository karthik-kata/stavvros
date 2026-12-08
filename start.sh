#!/usr/bin/env bash
# Start Stavvros: the backend and the UI together. Ctrl+C stops both.
#
#   ./start.sh                  start, installing anything missing the first time
#   ./start.sh --offline        use the built-in stand-in, even with a Gemini key set
#   ./start.sh --new-snapshot   also make "Reset demo" return to acme-shop as it is now
#
# API_PORT and UI_PORT change the ports. NO_OPEN=1 leaves the browser alone.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
API_PORT="${API_PORT:-8100}"
UI_PORT="${UI_PORT:-5175}"
DATA="${STAVVROS_DATA:-$ROOT/drift-service/.stavvros-data}"
NEW_SNAPSHOT=0
OFFLINE=0

for arg in "$@"; do
  case "$arg" in
    --new-snapshot) NEW_SNAPSHOT=1 ;;
    --offline) OFFLINE=1 ;;
    -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 1 ;;
  esac
done

need() { command -v "$1" >/dev/null 2>&1 || { echo "$1 is not installed. $2" >&2; exit 1; }; }
need python3 "Install Python 3.10 or newer."
need npm "Install Node 18 or newer."

for port in "$API_PORT" "$UI_PORT"; do
  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$port" -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "Port $port is already in use. Stavvros may be running in another terminal: press Ctrl+C there first." >&2
    exit 1
  fi
done

# -- first-time setup ---------------------------------------------------------
cd "$ROOT/drift-service"
[ -x .venv/bin/python ] || { echo "Creating the Python environment..."; python3 -m venv .venv; }
.venv/bin/python -c "import fastapi, uvicorn, pydantic, certifi" >/dev/null 2>&1 \
  || { echo "Installing Python packages..."; .venv/bin/python -m pip install -q -r requirements.txt; }
[ -x "$ROOT/drift-ui/node_modules/.bin/vite" ] || { echo "Installing UI packages..."; (cd "$ROOT/drift-ui" && npm install); }
[ -f .env ] || cp .env.example .env

# Says only whether a key is there; the key itself is never printed.
if [ "$OFFLINE" = 1 ]; then
  export STAVVROS_LLM="stavvros_drift.llm.mock:MockLLM"
  echo "AI model: offline stand-in (--offline). Nothing is sent anywhere."
elif [ -n "${GEMINI_API_KEY:-}" ] || grep -qE '^(export )?GEMINI_API_KEY=.*[^[:space:]"'\'']' .env; then
  echo "AI model: Gemini (key found)."
else
  echo "AI model: offline stand-in. To use Gemini, add your key to drift-service/.env and start again."
fi

if [ "$NEW_SNAPSHOT" = 1 ]; then
  rm -rf "$DATA/repos/acme-shop/pristine"
  echo "\"Reset demo\" will now return to acme-shop as it is at this moment."
fi

# -- run both -----------------------------------------------------------------
API_PID="" UI_PID=""
stop() {
  trap - EXIT INT TERM
  set +e      # one server may already be gone; still stop the other
  [ -n "$UI_PID" ] && kill "$UI_PID" 2>/dev/null
  [ -n "$API_PID" ] && kill "$API_PID" 2>/dev/null
  wait 2>/dev/null
  echo "Stopped."
}
trap stop EXIT
trap 'exit 0' INT TERM

STAVVROS_ORIGINS="${STAVVROS_ORIGINS:-http://localhost:$UI_PORT,http://127.0.0.1:$UI_PORT}" \
  .venv/bin/python -m uvicorn stavvros_drift.api:create_app --factory --port "$API_PORT" --reload --reload-dir stavvros_drift &
API_PID=$!

cd "$ROOT/drift-ui"
STAVVROS_API="http://localhost:$API_PORT" node_modules/.bin/vite --port "$UI_PORT" --strictPort &
UI_PID=$!

URL="http://localhost:$UI_PORT"
for _ in $(seq 1 60); do
  if curl -sf "$URL/api/health" >/dev/null 2>&1; then
    echo
    echo "Stavvros is running at $URL   (Ctrl+C to stop)"
    [ -z "${NO_OPEN:-}" ] && command -v open >/dev/null 2>&1 && open "$URL"
    break
  fi
  sleep 0.5
done

# If either one stops, stop the other.
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$UI_PID" 2>/dev/null; do sleep 1; done
echo "A server stopped unexpectedly. See the messages above." >&2
exit 1
