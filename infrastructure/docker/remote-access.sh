#!/bin/sh
# Turn the app's web address for people outside the home network on or off.
# Usage (from the brewery folder, as root):
#   sh infrastructure/docker/remote-access.sh on
#   sh infrastructure/docker/remote-access.sh off
#   sh infrastructure/docker/remote-access.sh status
set -eu
cd "$(dirname "$0")/../.."
[ -f .env ] || { echo "The app is not set up here yet (.env is missing)." >&2; exit 1; }
if docker compose version >/dev/null 2>&1; then dc="docker compose"; else dc="docker-compose"; fi

ts() { $dc --profile remote exec -T tailscale tailscale "$@"; }

# Replaces one line of .env, keeping the file private.
set_env() {
  umask 077
  grep -v "^$1=" .env > .env.new || true
  printf '%s=%s\n' "$1" "$2" >> .env.new
  mv .env.new .env
}

# The app's home addresses, without any web address added before.
home_origins() {
  sed -n 's/^CORS_ORIGINS=//p' .env | tail -n 1 | tr ',' '\n' | grep -v '\.ts\.net$' | grep . | paste -sd, -
}

case "${1:-}" in
on)
  $dc --profile remote up -d tailscale
  echo "Waiting for Tailscale to start..."
  n=0
  until ts version >/dev/null 2>&1; do
    n=$((n + 1)); [ "$n" -lt 30 ] || { echo "Tailscale did not start. See: $dc logs tailscale" >&2; exit 1; }
    sleep 1
  done
  echo
  echo "If a link shows below, open it on your computer and sign in to Tailscale."
  ts up --hostname=brewery
  echo
  echo "If a link shows below, open it and click the button to allow Funnel."
  ts funnel --bg --yes http://web:3000
  name=$(ts status --json | sed -n 's/^ *"DNSName": "\(.*\)\.",*$/\1/p' | head -n 1)
  case "$name" in *.ts.net) ;; *) echo "Tailscale gave no web address. Run this again." >&2; exit 1 ;; esac
  set_env COMPOSE_PROFILES remote
  set_env CORS_ORIGINS "$(home_origins),https://$name"
  $dc up -d --wait api web
  echo
  echo "Done. The web address for reviewers is:"
  echo "    https://$name"
  echo "The first time, it can take up to 10 minutes before the address opens."
  ;;
off)
  ts funnel reset || true
  $dc --profile remote stop tailscale
  set_env COMPOSE_PROFILES ""
  set_env CORS_ORIGINS "$(home_origins)"
  $dc up -d --wait api web
  echo "Done. The app answers only on your home network again."
  ;;
status)
  ts funnel status
  ;;
*)
  echo "Usage: sh infrastructure/docker/remote-access.sh on|off|status" >&2
  exit 2
  ;;
esac
