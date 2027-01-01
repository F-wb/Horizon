#!/usr/bin/env bash
set -euo pipefail
rm -rf /tmp/profiles-746636a
tar xzf /tmp/profiles-746636a.tar.gz -C /tmp
for d in ai-creator finance-news flightsim-news science-news tech-blog tech-news; do
  rm -rf "/opt/horizon/profiles/$d"
  cp -a "/tmp/profiles/$d" "/opt/horizon/profiles/$d"
done
cp /tmp/ai-news-profile.json /opt/horizon/profiles/ai-news/profile.json
ls /opt/horizon/profiles
grep -c web_search /opt/horizon/profiles/*/profile.json
