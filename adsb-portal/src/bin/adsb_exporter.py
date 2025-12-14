#!/usr/bin/env python3
"""
HP ADS-B Exporter
Version : 1.0.0
Updated : 2025-12-13

Metrics:
 - adsb_readsb_up (1/0)
 - adsb_port_open{port}
 - adsb_aircraft_count
 - adsb_aircraft_json_age_seconds
"""
import time, json, subprocess, re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

READSB_JSON = Path("/run/readsb/aircraft.json")
PORTS = [30005,30104,30154,31003,5000]

def ss_ports():
    out = subprocess.run(["ss","-tuln"], stdout=subprocess.PIPE, text=True).stdout
    s=set()
    for m in re.finditer(r":(\d+)\s", out):
        s.add(int(m.group(1)))
    return s

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_response(404); self.end_headers(); return
        lines=[]
        # readsb up
        up = 1 if subprocess.run(["systemctl","is-active","readsb"], stdout=subprocess.PIPE).stdout.strip()==b"active" else 0
        lines.append(f"adsb_readsb_up {up}")
        # ports
        listening = ss_ports()
        for p in PORTS:
            lines.append(f'adsb_port_open{{port="{p}"}} {1 if p in listening else 0}')
        # aircraft
        if READSB_JSON.exists():
            age = int(time.time() - READSB_JSON.stat().st_mtime)
            try:
                ac = len(json.loads(READSB_JSON.read_text()).get("aircraft",[]))
            except:
                ac = 0
            lines.append(f"adsb_aircraft_count {ac}")
            lines.append(f"adsb_aircraft_json_age_seconds {age}")
        else:
            lines.append("adsb_aircraft_count 0")
            lines.append("adsb_aircraft_json_age_seconds 999999")
        body="\n".join(lines).encode()
        self.send_response(200)
        self.send_header("Content-Type","text/plain; version=0.0.4")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__=="__main__":
    HTTPServer(("127.0.0.1", 9130), H).serve_forever()
