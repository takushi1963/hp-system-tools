#!/usr/bin/env python3
"""
HP ADS-B Portal
Version : 2.3.1
Updated : 2025-12-14

Functions:
 - /adsb/             : Web UI
 - /adsb/api/status   : service / port / system status
 - /adsb/api/metrics  : readsb metrics
 - /adsb/api/signal   : RSSI / gain
 - /adsb/api/raw      : systemctl dump
 - /adsb/api/mlat     : MLAT logs

Notes:
 - Read-only dashboard
 - Designed for lighttpd reverse-proxy (/adsb)
"""

from flask import Flask, jsonify
import subprocess
import os
import time

app = Flask(__name__)

BASE = "/adsb"

def cmd(c):
    return subprocess.getoutput(c)

@app.route(f"{BASE}/api/status")
def status():
    return jsonify({
        "services": {
            "readsb": cmd("systemctl is-active readsb"),
            "fr24feed": cmd("systemctl is-active fr24feed"),
            "adsbx": cmd("systemctl is-active adsbx-feed"),
        },
        "ports": cmd("ss -tulnp | grep -E '30005|30105|31003'"),
        "uptime": cmd("uptime -p")
    })

@app.route(f"{BASE}/api/metrics")
def metrics():
    path = "/run/readsb/aircraft.json"
    return jsonify({
        "exists": os.path.exists(path),
        "mtime": time.ctime(os.path.getmtime(path)) if os.path.exists(path) else None
    })

@app.route(f"{BASE}/api/raw")
def raw():
    return jsonify({
        "readsb": cmd("systemctl status readsb --no-pager"),
        "mlat": cmd("journalctl -u adsbexchange-mlat -n 20 --no-pager")
    })

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
