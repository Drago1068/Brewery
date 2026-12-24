#!/bin/sh
# One-time setup for a home NAS install. Writes .env with random secrets and the
# NAS address filled in, then builds and starts the app.
# Usage (from the brewery folder, as root): sh infrastructure/docker/nas-setup.sh
set -eu
cd "$(dirname "$0")/../.."

if [ -f .env ]; then
  echo ".env already exists, so setup has already run. To start again, delete .env first."
  exit 1
fi

rand() { head -c 48 /dev/urandom | od -An -tx1 | tr -d ' \n' | cut -c1-"$1"; }

ip=$(ip route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}' | head -n 1)
[ -n "$ip" ] || ip=$(hostname -I 2>/dev/null | awk '{print $1}')
printf 'NAS address [%s]: ' "$ip"
read -r answer
[ -z "$answer" ] || ip="$answer"
[ -n "$ip" ] || { echo "Enter the NAS address, for example 192.168.1.50." >&2; exit 1; }

while :; do
  printf 'Choose the password you will log in with (at least 12 characters): '
  stty -echo 2>/dev/null || true
  read -r login
  stty echo 2>/dev/null || true
  echo
  case "$login" in *"'"*) echo "Please leave out the ' character."; continue ;; esac
  [ "${#login}" -ge 12 ] && break
  echo "Too short, try again."
done

printf 'Gemini API key for the AI features (nothing shows; press Enter to skip): '
stty -echo 2>/dev/null || true
read -r key
stty echo 2>/dev/null || true
echo

db_password=$(rand 32)
origin="http://$ip:18101"
backups="$(cd .. && pwd)/brewery-backups"

cat > .env <<EOF
POSTGRES_DB=brewing
POSTGRES_USER=brewing_app
POSTGRES_PASSWORD=$db_password
DATABASE_URL=postgresql+psycopg://brewing_app:$db_password@db:5432/brewing
BOOTSTRAP_ADMIN_USERNAME=brewer
BOOTSTRAP_ADMIN_PASSWORD='$login'
SESSION_SECRET=$(rand 64)
SESSION_COOKIE_SECURE=false
BIND_ADDRESS=0.0.0.0
PUBLIC_ORIGIN=$origin
CORS_ORIGINS=$origin
API_PORT=18100
WEB_PORT=18101
NEXT_PUBLIC_APP_NAME=Brewing Platform
API_INTERNAL_URL=http://api:8000
BACKUP_DIR=$backups
BEERSMITH_DIR=./import
GEMINI_API_KEY=$key
EOF
chmod 600 .env
mkdir -p import "$backups"

echo "Building and starting. The first time takes 5 to 15 minutes."
docker compose up -d --build

echo
echo "Done. Open $origin on your computer or phone and log in as: brewer"
