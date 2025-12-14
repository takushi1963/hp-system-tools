#!/usr/bin/env python3
"""
HP ADS-B Portal (API)
Version : 2.4.0
Updated : 2025-12-13

Functions (served behind lighttpd under /adsb):
 - /adsb/api/status  : service / port / system status
 - /adsb/api/metrics : readsb basic metrics / RSSI (best-effort)
 - /adsb/api/signal  : gain / RSSI evaluation (best-effort)
 - /adsb/api/raw     : systemctl status dump
 - /adsb/api/mlat    : MLAT recent logs (journalctl)

Notes:
 - Web UI is static: /opt/adsb-portal/static/index.html
 - lighttpd serves /adsb/ (static) and proxies /adsb/api/* to this app (127.0.0.1:5000)
 - Read-only dashboard
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, Blueprint

APP_VERSION = "2.4.0"
UPDATED = "2025-12-13"

READSB_AIRCRAFT_JSON = Path("/run/readsb/aircraft.json")
READSB_STATS_JSON = Path("/run/readsb/stats.json")  # best-effort
DEFAULT_PORTS = [30005, 30104, 30154, 31003, 5000]

SERVICES = [
    ("readsb", "readsb"),
    ("fr24feed", "fr24feed"),
    ("adsbx-feed", "adsbexchange-feed"),
    ("adsbexchange-mlat", "adsbexchange-mlat"),
    ("airplaneslive-feed", "airplaneslive-feed"),
]

def _run(cmd: list[str], timeout: int = 8) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip()
    except Exception as e:
        return 1, f"ERROR: {e}"

def _systemctl_is_active(unit: str) -> str:
    rc, out = _run(["systemctl", "is-active", unit], timeout=5)
    if rc == 0:
        return out.strip()
    return "unknown"

def _ss_listening_ports() -> set[int]:
    rc, out = _run(["ss", "-tuln"], timeout=5)
    ports: set[int] = set()
    if rc != 0:
        return ports
    for line in out.splitlines():
        # ... :30005
        m = re.search(r":(\d+)\s", line)
        if m:
            try:
                ports.add(int(m.group(1)))
            except:
                pass
    return ports

def _cpu_temp_c() -> float | None:
    # Best-effort: /sys/class/thermal/thermal_zone0/temp
    candidates = [
        Path("/sys/class/thermal/thermal_zone0/temp"),
        Path("/sys/class/hwmon/hwmon0/temp1_input"),
    ]
    for p in candidates:
        try:
            v = p.read_text().strip()
            n = float(v)
            if n > 1000:
                n = n / 1000.0
            return n
        except:
            continue
    return None

def _mem_used_pct() -> float | None:
    try:
        meminfo = Path("/proc/meminfo").read_text().splitlines()
        kv = {}
        for ln in meminfo:
            if ":" in ln:
                k, v = ln.split(":", 1)
                kv[k.strip()] = v.strip()
        total = float(kv["MemTotal"].split()[0])
        avail = float(kv["MemAvailable"].split()[0])
        used = total - avail
        return (used / total) * 100.0
    except:
        return None

def _readsb_aircraft_count() -> int | None:
    try:
        data = json.loads(READSB_AIRCRAFT_JSON.read_text())
        ac = data.get("aircraft", [])
        return len(ac)
    except:
        return None

def _readsb_json_info() -> dict | None:
    if not READSB_AIRCRAFT_JSON.exists():
        return None
    st = READSB_AIRCRAFT_JSON.stat()
    # JST表示はUI側でやってもいいが、ここではISOで返す
    mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
    return {"path": str(READSB_AIRCRAFT_JSON), "mtime_iso": mtime}

def _readsb_stats_best_effort() -> dict:
    if not READSB_STATS_JSON.exists():
        return {}
    try:
        return json.loads(READSB_STATS_JSON.read_text())
    except:
        return {}

def _tail_journal(unit: str, lines: int = 30) -> list[str]:
    rc, out = _run(["journalctl", "-u", unit, "-n", str(lines), "--no-pager"], timeout=8)
    if rc != 0:
        return [out] if out else []
    return out.splitlines()[-lines:]

def _gain_best_effort() -> str | None:
    # /etc/default/readsb を読む（存在すれば）
    p = Path("/etc/default/readsb")
    if not p.exists():
        return None
    txt = p.read_text(errors="ignore")
    m = re.search(r'GAIN\s*=\s*"?([^"\n]+)"?', txt)
    if m:
        return m.group(1).strip()
    # readsb configがRECEIVER_OPTIONSに含まれるパターンもあるので、そこから --gain を拾う
    m = re.search(r'--gain\s+([-\w.]+)', txt)
    if m:
        return m.group(1).strip()
    return None

def _rssi_eval(rssi_avg: float | None) -> dict:
    # dBFS が大きいほど(0に近いほど)強い。一般に -30付近は強め、-50は普通、-70は弱い等（目安）
    if rssi_avg is None:
        return {"emoji": "⚪", "comment": "RSSI 取得不可"}
    if rssi_avg > -35:
        return {"emoji": "🟢", "comment": "強め（飽和注意）"}
    if rssi_avg > -55:
        return {"emoji": "🟢", "comment": "良好"}
    if rssi_avg > -70:
        return {"emoji": "🟡", "comment": "やや弱い"}
    return {"emoji": "🔴", "comment": "弱い（アンテナ/設置/ゲイン見直し）"}

# ===== Flask =====
app = Flask(__name__)
bp = Blueprint("adsb_api", __name__, url_prefix="/adsb/api")

@bp.get("/status")
def api_status():
    listening = _ss_listening_ports()
    ports = []
    for p in DEFAULT_PORTS:
        open_ = (p in listening)
        ports.append({"port": p, "open": open_, "emoji": "🟢" if open_ else "🔴"})

    services = []
    for key, unit in SERVICES:
        services.append({"name": key, "status": _systemctl_is_active(unit)})

    cpu = _cpu_temp_c()
    mem_pct = _mem_used_pct()

    payload = {
        "app": {"version": APP_VERSION, "updated": UPDATED},
        "cpu_temp": cpu,
        "mem": {"used_pct": mem_pct} if mem_pct is not None else None,
        "ports": ports,
        "services": services,
        "readsb_json": _readsb_json_info(),
        "gain": _gain_best_effort(),
        "rtl_sdr": _rtl_sdr_info(),
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    return jsonify(payload)

def _rtl_sdr_info() -> dict:
    rc, out = _run(["lsusb"], timeout=5)
    raw = out
    devices = []
    if rc == 0:
        for ln in out.splitlines():
            if "0bda:2838" in ln or "RTL2838" in ln or "RTL2832" in ln:
                devices.append(ln.strip())
    return {"found": len(devices) > 0, "devices": devices, "raw": raw}

@bp.get("/metrics")
def api_metrics():
    stats = _readsb_stats_best_effort()
    aircraft = _readsb_aircraft_count()

    # best-effort: stats.json に rate があれば拾う
    messages_rate = None
    max_range = None
    rssi_avg = None
    rssi_metric_name = None
    mlat_sync = None

    try:
        # よくあるキー候補（環境差があるので安全に）
        if isinstance(stats, dict):
            messages_rate = stats.get("last1min", {}).get("messages", None)  # 環境により無い
            max_range = stats.get("max_range", None)
            # RSSIがある環境なら拾う（無いなら None）
            for k in ("rssi", "signal", "snr", "dBFS", "rssi_avg"):
                if k in stats:
                    rssi_avg = stats.get(k)
                    rssi_metric_name = k
                    break
    except:
        pass

    payload = {
        "aircraft": aircraft,
        "messages_rate": messages_rate,
        "max_range": max_range,
        "mlat_sync": mlat_sync,
        "rssi_avg": rssi_avg,
        "rssi_metric_name": rssi_metric_name,
        "rssi_evaluation": _rssi_eval(rssi_avg if isinstance(rssi_avg, (int, float)) else None),
        "raw": stats,
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    return jsonify(payload)

@bp.get("/signal")
def api_signal():
    gain = _gain_best_effort()
    # metrics と同じ best-effort RSSI
    stats = _readsb_stats_best_effort()
    rssi_avg = None
    rssi_metric_name = None
    if isinstance(stats, dict):
        for k in ("rssi", "signal", "snr", "dBFS", "rssi_avg"):
            if k in stats:
                rssi_avg = stats.get(k)
                rssi_metric_name = k
                break
    payload = {
        "gain": gain,
        "rssi_avg": rssi_avg,
        "rssi_metric_name": rssi_metric_name,
        "rssi_evaluation": _rssi_eval(rssi_avg if isinstance(rssi_avg, (int, float)) else None),
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    return jsonify(payload)

@bp.get("/raw")
def api_raw():
    def sc(unit: str) -> str:
        rc, out = _run(["systemctl", "status", unit, "--no-pager", "-n", "50"], timeout=8)
        return out

    payload = {
        "readsb_status": sc("readsb"),
        "fr24_status": sc("fr24feed"),
        "adsbx_status": sc("adsbexchange-feed"),
        "adsbx_mlat_status": sc("adsbexchange-mlat"),
        "airplaneslive_status": sc("airplaneslive-feed"),
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    return jsonify(payload)

@bp.get("/mlat")
def api_mlat():
    logs = _tail_journal("adsbexchange-mlat", lines=40)
    return jsonify({"logs": logs, "ts": datetime.now().isoformat(timespec="seconds")})

app.register_blueprint(bp)

if __name__ == "__main__":
    # 外部公開禁止: 127.0.0.1 only
    app.run(host="127.0.0.1", port=5000)
