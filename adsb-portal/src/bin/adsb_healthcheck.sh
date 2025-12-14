#!/bin/bash
#
# adsb_healthcheck.sh - HP ADS-B healthcheck (exit code)
# Version : 1.0.0
# Updated : 2025-12-13
#
# Exit:
#   0 OK / 1 WARNING / 2 CRITICAL
#
set -euo pipefail

need_services=(readsb adsbexchange-mlat)
need_ports=(30005)

crit=0
warn=0

for s in "${need_services[@]}"; do
  st="$(systemctl is-active "$s" 2>/dev/null || echo unknown)"
  if [[ "$st" != "active" ]]; then
    echo "CRITICAL: service $s is $st"
    crit=1
  fi
done

for p in "${need_ports[@]}"; do
  if ! ss -tuln | awk '{print $5}' | grep -qE "[:.]$p$"; then
    echo "CRITICAL: port $p closed"
    crit=1
  fi
done

# readsb JSON freshness (90秒以内)
if [[ -f /run/readsb/aircraft.json ]]; then
  now=$(date +%s)
  m=$(stat -c %Y /run/readsb/aircraft.json 2>/dev/null || echo 0)
  age=$((now-m))
  if (( age > 90 )); then
    echo "WARNING: readsb aircraft.json is old (${age}s)"
    warn=1
  fi
else
  echo "CRITICAL: /run/readsb/aircraft.json missing"
  crit=1
fi

if (( crit==1 )); then exit 2; fi
if (( warn==1 )); then exit 1; fi
echo "OK"
exit 0
