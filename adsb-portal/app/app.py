#!/usr/bin/env python3
"""
HP ADS-B Portal
Version : 2.3.1
Updated : 2025-12-14

Functions:
 - /               : simple landing page
 - /adsb           : ADS-B Portal UI (reserved)
 - /api/status     : service / port / system status
 - /api/metrics    : readsb metrics / RSSI
 - /api/signal     : gain / RSSI evaluation
 - /api/raw        : systemctl status dump
 - /api/mlat       : MLAT recent logs

Notes:
 - Read-only dashboard
 - Designed for lighttpd reverse-proxy (/adsb)
 - Direct access to /api/* is supported
"""

from flask import Flask, jsonify, Response
import subprocess
import os
import json
import time

app = Flask(__name__)

# ==========================
# Utilities
# ==========================

def run(cmd):
    try:
        return subprocess.check_output(
            cmd, shell=True, stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        return ""

def service_status(name):
    r = run(f"systemctl is-active {name}")
    return r if r else "unknown"

def port_open(port):
    r = run(f"ss -lnt '( sport = :{port} )'")
    return bool(r)

# ==========================
# Routes
# ==========================

@app.route("/")
def index():
    return Response(
        "<h1>HP ADS-B Portal</h1><p>API is running.</p>",
        mimetype="text/html"
    )

@app.route("/adsb")
def adsb_root():
    return Response(
        "<h1>ADS-B Portal</h1><p>UI endpoint reserved.</p>",
        mimetype="text/html"
    )

@app.route("/api/status")
def api_status():
    data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "services": {
            "readsb": service_status("readsb"),
            "fr24feed": service_status("fr24feed"),
            "adsbexchange-mlat": service_status("adsbexchange-mlat"),
            "airplaneslive-feed": service_status("airplaneslive-feed"),
        },
        "ports": {
            "30005": port_open(30005),
            "30154": port_open(30154),
            "31003": port_open(31003),
            "5000": port_open(5000),
        }
    }
    return jsonify(data)

@app.route("/api/raw")
def api_raw():
    txt = run("systemctl --no-pager status readsb fr24feed adsbexchange-mlat")
    return Response(txt, mimetype="text/plain")

@app.route("/api/mlat")
def api_mlat():
    path = "/var/log/adsbexchange-mlat.log"
    if not os.path.exists(path):
        return Response("MLAT log not found\n", mimetype="text/plain")
    with open(path, "r") as f:
        return Response("".join(f.readlines()[-50:]), mimetype="text/plain")

@app.route("/api/metrics")
def api_metrics():
    path = "/run/readsb/aircraft.json"
    if not os.path.exists(path):
        return jsonify({"error": "aircraft.json not found"})
    st = os.stat(path)
    return jsonify({
        "path": path,
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
    })

@app.route("/api/signal")
def api_signal():
    return jsonify({
        "note": "signal evaluation placeholder",
        "status": "ok"
    })

# ==========================
# Main
# ==========================

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
