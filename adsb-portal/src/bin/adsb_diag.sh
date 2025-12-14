#!/bin/bash
#
# adsb_diag.sh - HP ADS-B quick diag (human readable)
# Version : 1.0.0
# Updated : 2025-12-13
#
set -euo pipefail

echo "=============================="
echo " HP ADS-B DIAG - $(date '+%F %T')"
echo "=============================="

echo
echo "== Services =="
for s in readsb fr24feed adsbexchange-feed adsbexchange-mlat airplaneslive-feed adsb-portal lighttpd; do
  printf "  %-18s : %s\n" "$s" "$(systemctl is-active "$s" 2>/dev/null || echo unknown)"
done

echo
echo "== Ports (LISTEN) =="
ss -tuln | awk 'NR==1{next}{print $5}' | sed 's/.*://g' | sort -n | uniq | egrep '^(30005|30104|30154|31003|5000|80|443)$' || true

echo
echo "== readsb JSON =="
ls -l /run/readsb/aircraft.json 2>/dev/null || echo "missing"
stat /run/readsb/aircraft.json 2>/dev/null | sed -n '1,3p' || true

echo
echo "== MLAT last logs =="
journalctl -u adsbexchange-mlat -n 10 --no-pager || true

echo
echo "== Portal routes =="
echo "- http://127.0.0.1/adsb/"
echo "- http://127.0.0.1/adsb/api/status"
curl -s http://127.0.0.1/adsb/api/status | head || true
