#!/bin/bash
# Runs the slideshow server and a fullscreen browser, restarting either if it stops.
# Started at login by the autostart entry that install.sh creates.
port=8000
root=$(cd "$(dirname "$0")/.." && pwd)
profile="${XDG_CACHE_HOME:-$HOME/.cache}/presenter-kiosk"
browser=$(command -v chromium || command -v chromium-browser) || {
  echo "Chromium is not installed" >&2
  exit 1
}

# Stop the server and the browser together with this script.
trap 'exit 0' INT TERM HUP
trap 'kill $(jobs -p) 2>/dev/null' EXIT

run_server() {
  trap 'kill $! 2>/dev/null; exit 0' INT TERM HUP
  while true; do
    python3 "$root/server.py" "$port" &
    wait $!
    echo "Server stopped, restarting"
    sleep 2
  done
}
run_server &

# Give the network a moment, so web pages load in the first round.
# Without network the show starts anyway.
command -v nm-online >/dev/null && nm-online -q -t 30

until (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; do sleep 0.5; done

while true; do
  # A fresh profile avoids "restore pages" and "profile in use" after a power cut.
  rm -rf "$profile"
  "$browser" --kiosk --user-data-dir="$profile" --password-store=basic \
    --no-first-run --noerrdialogs --disable-session-crashed-bubble \
    --disable-features=Translate --disk-cache-size=100000000 \
    "http://localhost:$port/" &
  wait $!
  echo "Browser stopped, restarting"
  sleep 2
done
