#!/bin/bash
#
# adsb_status_full.sh - HP ADS-B STATUS collector (JSON)
# Version : 1.2.0
# Updated : 2025-12-13
#
# Output:
#   /tmp/hp_adsb_status.json
#
set -euo pipefail

OUT="/tmp/hp_adsb_status.json"
TS="$(date '+%F %T')"

services=(readsb fr24feed adsbexchange-feed adsbexchange-mlat airplaneslive-feed)
ports=(30005 30104 30154 31003 5000)

is_active() { systemctl is-active "$1" 2>/dev/null || echo "unknown"; }
port_open() { ss -tuln | awk '{print $5}' | grep -qE "[:.]$1$"; }

cpu_temp() {
  for f in /sys/class/thermal/thermal_zone0/temp /sys/class/hwmon/hwmon0/temp1_input; do
    [[ -r "$f" ]] || continue
    v=$(cat "$f" || true)
    [[ -n "$v" ]] || continue
    if [[ "$v" =~ ^[0-9]+$ ]]; then
      if (( v > 1000 )); then echo "$(awk "BEGIN{print $v/1000}")"; else echo "$v"; fi
      return
    fi
  done
  echo ""
}

mem_used_pct() {
  awk '
    $1=="MemTotal:"{t=$2}
    $1=="MemAvailable:"{a=$2}
    END{ if(t>0){ printf("%.2f", (t-a)/t*100) } }
  ' /proc/meminfo 2>/dev/null || echo ""
}

rtl_list="$(lsusb 2>/dev/null || true)"
rtl_found=false
if echo "$rtl_list" | grep -qiE '0bda:2838|RTL2832|RTL2838'; then rtl_found=true; fi

readsb_json="/run/readsb/aircraft.json"
readsb_json_mtime=""
if [[ -f "$readsb_json" ]]; then
  readsb_json_mtime="$(stat -c '%y' "$readsb_json" 2>/dev/null || true)"
fi

json_services="[]"
tmp=""
for s in "${services[@]}"; do
  st="$(is_active "$s")"
  tmp="${tmp}{\"name\":\"$s\",\"status\":\"$st\"},"
done
json_services="[${tmp%,}]"

json_ports="[]"
tmp=""
for p in "${ports[@]}"; do
  if port_open "$p"; then o=true; e="🟢"; else o=false; e="🔴"; fi
  tmp="${tmp}{\"port\":$p,\"open\":$o,\"emoji\":\"$e\"},"
done
json_ports="[${tmp%,}]"

cat > "$OUT" <<EOF
{
  "ts":"$TS",
  "services":$json_services,
  "ports":$json_ports,
  "cpu_temp":"$(cpu_temp)",
  "mem_used_pct":"$(mem_used_pct)",
  "rtl_sdr":{"found":$rtl_found,"lsusb":$(python3 - <<'PY'
import json,sys
print(json.dumps(sys.stdin.read()))
PY
<<<"$rtl_list")},
  "readsb_json":{"path":"$readsb_json","mtime":"$readsb_json_mtime"}
}
EOF

echo "JSON 出力: $OUT"
