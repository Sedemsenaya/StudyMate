#!/usr/bin/env bash
# ===== StudyMate v7: first-time setup on a fresh Oracle Cloud Ubuntu server =====
# Run it from the v7 folder after cloning your repo:
#     bash deploy/setup_oracle.sh
# It installs Docker, adds swap, turns on automatic security updates, and starts StudyMate.
# Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

say "1/6 System updates"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y unattended-upgrades git htop
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

say "2/6 Swap (4 GB, so a memory spike slows things down instead of crashing)"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

say "3/6 Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER" || true
DOCKER="sudo docker"

say "4/6 Settings (.env)"
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s|^FLET_SECRET_KEY=.*|FLET_SECRET_KEY=$(openssl rand -hex 32)|" .env
  chmod 600 .env
  echo
  echo "Created .env. Fill in PUBLIC_URL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, ADMIN_EMAILS and"
  echo "CLOUDFLARE_TUNNEL_TOKEN (DEPLOY.md steps 4-5), then run this script again:"
  echo "    nano .env"
  echo "    bash deploy/setup_oracle.sh"
  exit 0
fi
missing=""
for key in PUBLIC_URL GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET ADMIN_EMAILS CLOUDFLARE_TUNNEL_TOKEN; do
  grep -Eq "^${key}=.+" .env || missing="$missing $key"
done
if [ -n "$missing" ]; then
  echo "Still empty in .env:$missing"
  echo "Fill them in (nano .env) and run this script again."
  exit 1
fi

say "5/6 Build and start StudyMate (the first build takes 10-20 minutes)"
$DOCKER compose --profile tunnel up -d --build

say "6/6 Check"
for i in $(seq 1 30); do
  if curl -fs http://127.0.0.1:8550/healthz >/dev/null; then
    echo "StudyMate is running."
    grep '^PUBLIC_URL=' .env | sed 's/PUBLIC_URL=/Open: /'
    echo "Logs:    sudo docker compose logs -f studymate"
    echo "Update:  bash deploy/update.sh      Backup: bash deploy/backup.sh"
    exit 0
  fi
  sleep 5
done
echo "StudyMate didn't answer yet. Look at the logs:  sudo docker compose logs --tail 100 studymate"
exit 1
