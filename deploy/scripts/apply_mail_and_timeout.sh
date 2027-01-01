#!/usr/bin/env bash
set -euo pipefail
python3 /tmp/set_mail.py
rm -f /tmp/set_mail.py
sed -i 's/HORIZON_WEB_SEARCH_TIMEOUT: "10"/HORIZON_WEB_SEARCH_TIMEOUT: "30"/' /opt/horizon/compose.yaml
grep -n 'HORIZON_WEB_SEARCH_TIMEOUT' /opt/horizon/compose.yaml
cd /opt/horizon
docker compose up -d --force-recreate
sleep 6
docker ps --filter name=horizon --format '{{.Names}} | {{.Image}} | {{.Status}}'
docker logs horizon --tail 8
