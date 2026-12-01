#!/usr/bin/env bash
# ===== StudyMate v7: update to the newest code from GitHub =====
#     bash deploy/update.sh
# Videos and the database live in the studymate-data volume, so they survive.
# People in the middle of making a lesson lose it, so update when the Stats page shows "Making now 0".
set -euo pipefail
cd "$(dirname "$0")/.."
git pull
sudo docker compose --profile tunnel up -d --build
sudo docker image prune -f >/dev/null
echo "Updated. Logs: sudo docker compose logs -f studymate"
