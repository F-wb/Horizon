#!/usr/bin/env bash
set -euo pipefail
BASE=/root/horizon-backups
STAMP=$(date +%Y%m%d)
mkdir -p "$BASE"
chmod 700 "$BASE"
tar czf "$BASE/horizon-$STAMP.tar.gz" -C /opt/horizon conf/config.json conf/.env profiles custom compose.yaml Dockerfile daily.py data/summaries
chmod 600 "$BASE/horizon-$STAMP.tar.gz"
find "$BASE" -name 'horizon-*.tar.gz' -mtime +30 -delete
