#!/usr/bin/env bash
# ===== StudyMate v7: back up the database and the server secret (not the videos) =====
#     bash deploy/backup.sh            -> backups/studymate-YYYY-MM-DD.tgz
# Copy it to your PC:   scp ubuntu@<server-ip>:~/<repo>/v7/backups/*.tgz .
# Add  --videos  to include the videos too (can be big).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
what="private"
[ "${1:-}" = "--videos" ] && what="private users"
name="studymate-$(date +%F).tgz"
sudo docker compose exec -T studymate tar czf - -C /data $what > "backups/$name"
ls -t backups/studymate-*.tgz | tail -n +15 | xargs -r rm --     # keep the newest 14
echo "Saved backups/$name ($(du -h "backups/$name" | cut -f1))"
