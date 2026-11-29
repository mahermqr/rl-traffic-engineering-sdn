#!/usr/bin/env bash
# Serve the EC499 defense deck (index.html) locally and open it in a browser.
# Keys in the deck: ←/→ or Space to move, N for speaker notes, F for full screen.
set -e
SLIDES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8099}"
PYTHON_BIN="$(command -v python3)"

echo "EC499 defense slides"
echo "  Web deck  : ${SLIDES_DIR}/index.html"
echo "  PowerPoint: ${SLIDES_DIR}/EC499_Final_Defense_Presentation.pptx"
echo "  PDF       : ${SLIDES_DIR}/EC499_Defense_Slides.pdf"

"$PYTHON_BIN" -m http.server "$PORT" --directory "$SLIDES_DIR" >/dev/null 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' INT TERM EXIT
sleep 0.8

URL="http://127.0.0.1:${PORT}/index.html"
for browser in google-chrome chromium chromium-browser xdg-open; do
    if command -v "$browser" >/dev/null 2>&1; then
        "$browser" "$URL" >/dev/null 2>&1 &
        break
    fi
done
echo "Serving at $URL — press Ctrl+C to stop."
wait $SERVER_PID
