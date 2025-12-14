#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adsb_portal_full.py - HP ADS-B ポータル (Flask)
Version : 2.3.0
Updated : 2025-12-12
Author  : taku & ChatGPT

機能:
  - タブ UI (STATUS / METRICS / SIGNAL / RAW / SETTINGS)
  - /api/status   : サービス / ポート / システム / RTL-SDR / readsb JSON
  - /api/metrics  : readsb の stats.json / receiver.json からメトリクス取得
  - /api/signal   : ゲイン / RSSI 評価
  - /api/raw      : 各サービスの systemctl status をまとめて返す
  - /api/mlat     : adsbexchange-mlat の MLAT 関連ログ
  - /api/ping     : 生存確認用

必要:
  - Flask: pip install flask
  - readsb, fr24feed, adsbexchange-feed, adsbexchange-mlat, airplaneslive-feed が systemd 管理されている前提
"""

import os
import json
import subprocess
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template_string

SCRIPT_NAME = "HP ADS-B Portal"
SCRIPT_VERSION = "2.3.0"
START_TIMESTAMP = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

READSB_AIRCRAFT_JSON = Path("/run/readsb/aircraft.json")
READSB_STATS_JSON = Path("/run/readsb/stats.json")
READSB_RECEIVER_JSON = Path("/run/readsb/receiver.json")

app = Flask(__name__)


# ======================================================
# ユーティリティ
# ======================================================

def run_cmd(cmd, timeout=5):
    """簡易コマンド実行（エラー時は空文字列）"""
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=timeout, text=True)
        return out
    except Exception:
        return ""


def get_service_status(name: str) -> str:
    out = run_cmd(["systemctl", "is-active", name])
    return out.strip() if out else "unknown"


def get_port_open(port: int) -> bool:
    out = run_cmd(["ss", "-tulnp"])
    return f":{port} " in out


def get_cpu_temp() -> float | None:
    candidates = [
        "/sys/class/thermal/thermal_zone0/temp",
        "/sys/class/hwmon/hwmon0/temp1_input",
    ]
    for p in candidates:
        try:
            with open(p) as f:
                v = f.read().strip()
            temp_c = float(v) / 1000.0
            return round(temp_c, 1)
        except Exception:
            continue
    return None


def get_mem_used_pct() -> float | None:
    try:
        meminfo = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v, *_ = line.split()
                meminfo[k.rstrip(":")] = float(v)
        total = meminfo.get("MemTotal")
        avail = meminfo.get("MemAvailable")
        if not total or not avail:
            return None
        used = total - avail
        pct = used / total * 100.0
        return round(pct, 1)
    except Exception:
        return None


def get_readsb_json_info():
    if READSB_AIRCRAFT_JSON.exists():
        stat = READSB_AIRCRAFT_JSON.stat()
        return {
            "path": str(READSB_AIRCRAFT_JSON),
            "size": stat.st_size,
            "mtime_iso": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        }
    return None


def get_gain_string() -> str | None:
    try:
        conf = Path("/etc/default/readsb")
        if not conf.exists():
            return None
        txt = conf.read_text()
        # 適当に "--gain" の行を拾う
        for line in txt.splitlines():
            if "--gain" in line.upper() or "GAIN" in line.upper():
                return line.strip()
    except Exception:
        pass
    return None


def get_rtl_info():
    lsusb_out = run_cmd(["lsusb"])
    devices = [line for line in lsusb_out.splitlines() if line.strip()]
    found = any("RTL283" in line or "Realtek" in line for line in devices)
    return {
        "found": bool(found),
        "devices": devices,
        "raw": lsusb_out,
    }


def load_json(path: Path) -> dict | None:
    try:
        if path.exists():
            with path.open() as f:
                return json.load(f)
    except Exception:
        pass
    return None


def eval_rssi(rssi: float | None) -> dict:
    """RSSI の簡易評価 (BEAST dBFS前提でざっくり)"""
    if rssi is None:
        return {"emoji": "❓", "comment": "RSSI 情報なし"}
    if rssi > -3.0:
        return {"emoji": "⚠️", "comment": "強すぎ（オーバーロード気味）"}
    if -3.0 >= rssi > -7.0:
        return {"emoji": "🙂", "comment": "やや強め（概ね良好）"}
    if -7.0 >= rssi > -12.0:
        return {"emoji": "🟢", "comment": "ちょうど良いレベル"}
    if -12.0 >= rssi > -18.0:
        return {"emoji": "🟡", "comment": "少し弱め（アンテナ改善余地あり）"}
    return {"emoji": "🔴", "comment": "かなり弱い（ケーブル損失大？）"}


# ======================================================
# API エンドポイント
# ======================================================

@app.route("/api/ping")
def api_ping():
    return jsonify({"status": "ok", "time": datetime.now().isoformat()})


@app.route("/api/status")
def api_status():
    """サービス状態 / ポート / システム / RTL-SDR / readsb JSON"""
    services = [
        {"name": "readsb", "status": get_service_status("readsb")},
        {"name": "fr24feed", "status": get_service_status("fr24feed")},
        {"name": "adsbexchange-feed", "status": get_service_status("adsbexchange-feed")},
        {"name": "adsbexchange-mlat", "status": get_service_status("adsbexchange-mlat")},
        {"name": "airplaneslive-feed", "status": get_service_status("airplaneslive-feed")},
    ]

    ports = []
    for p in (30005, 30104, 30154, 31003):
        open_ = get_port_open(p)
        ports.append({
            "port": p,
            "open": open_,
            "emoji": "🟢" if open_ else "🔴",
        })

    cpu_temp = get_cpu_temp()
    mem_pct = get_mem_used_pct()

    data = {
        "services": services,
        "ports": ports,
        "cpu_temp": cpu_temp,
        "mem": {"used_pct": mem_pct} if mem_pct is not None else None,
        "readsb_json": get_readsb_json_info(),
        "gain": get_gain_string(),
        "rtl_sdr": get_rtl_info(),
    }
    return jsonify(data)


@app.route("/api/metrics")
def api_metrics():
    """readsb stats / receiver から簡易メトリクス"""
    stats = load_json(READSB_STATS_JSON) or {}
    recv = load_json(READSB_RECEIVER_JSON) or {}

    aircraft = stats.get("aircraft_with_pos") or stats.get("aircraft", 0)
    messages_rate = stats.get("messages_per_second") or stats.get("local", {}).get("messages_per_second")
    max_range = stats.get("max_range")
    mlat_sync = stats.get("mlat_sync_recent") or stats.get("mlat_sync_all")

    rssi = recv.get("local_rssi")
    eval_info = eval_rssi(rssi if isinstance(rssi, (int, float)) else None)

    # raw の一部だけ抜粋
    raw = {}
    for k in ("local", "remote", "mlat", "messages", "aircraft_with_pos"):
        if k in stats:
            raw[k] = stats[k]

    data = {
        "aircraft": aircraft,
        "messages_rate": messages_rate,
        "max_range": max_range,
        "mlat_sync": mlat_sync,
        "rssi_metric_name": "local_rssi",
        "rssi_avg": rssi,
        "rssi_evaluation": eval_info,
        "raw": raw,
    }
    return jsonify(data)


@app.route("/api/signal")
def api_signal():
    """ゲイン / RSSI 評価（metrics の薄い版）"""
    recv = load_json(READSB_RECEIVER_JSON) or {}
    rssi = recv.get("local_rssi")
    data = {
        "gain": get_gain_string(),
        "rssi_metric_name": "local_rssi",
        "rssi_avg": rssi,
        "rssi_evaluation": eval_rssi(rssi if isinstance(rssi, (int, float)) else None),
    }
    return jsonify(data)


@app.route("/api/raw")
def api_raw():
    """systemctl status をまとめて返す（テキスト）"""
    def st(name: str) -> str:
        return run_cmd(["systemctl", "status", name, "--no-pager", "--lines", "20"])

    data = {
        "readsb_status": st("readsb"),
        "fr24_status": st("fr24feed"),
        "adsbx_status": st("adsbexchange-feed"),
        "adsbx_mlat_status": st("adsbexchange-mlat"),
        "airplaneslive_status": st("airplaneslive-feed"),
    }
    return jsonify(data)


@app.route("/api/mlat")
def api_mlat():
    """MLAT 関連ログ"""
    out = run_cmd(["/usr/local/bin/mlat_sync_export.sh"]) or ""
    logs = [line for line in out.splitlines() if line.strip()]
    return jsonify({"logs": logs})


# ======================================================
# HTML テンプレート（タブ UI + JS）
# ======================================================

HTML_TEMPLATE = r"""
<!doctype html>
<html lang="ja" class="theme-dark">
  <head>
    <meta charset="utf-8">
    <title>{{ script_name }} - v{{ script_version }}</title>
    <style>
      body.theme-dark {
        background-color: #1e1e1e;
        color: #f5f5f5;
      }
      body.theme-light {
        background-color: #f8f9fa;
        color: #212529;
      }
      body {
        margin: 0;
        font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }
      header {
        background: #333;
        color: #fff;
        padding: 8px 12px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 0.9rem;
      }
      .tabs {
        display: flex;
        background: #444;
        font-size: 0.9rem;
      }
      .tab {
        padding: 8px 12px;
        cursor: pointer;
        border-right: 1px solid #555;
      }
      .tab.active {
        background: #222;
        font-weight: bold;
      }
      .container {
        padding: 10px 12px;
        font-size: 0.9rem;
      }
      .card {
        border-radius: 4px;
        border: 1px solid #555;
        padding: 8px 10px;
        margin-bottom: 10px;
      }
      .card-title {
        font-weight: bold;
        margin-bottom: 4px;
        font-size: 0.95rem;
      }
      .row {
        display: flex;
        gap: 10px;
      }
      .col {
        flex: 1;
        min-width: 0;
      }
      ul {
        padding-left: 1.2rem;
      }
      pre {
        white-space: pre-wrap;
        word-wrap: break-word;
        font-size: 0.8rem;
        margin: 0;
      }
      .status-badge {
        font-size: 1.1rem;
        margin-right: 4px;
      }
      .small-mono {
        font-family: monospace;
        font-size: 0.8rem;
      }
      .theme-button {
        border-radius: 4px;
        padding: 2px 8px;
        border: 1px solid #ccc;
        background: none;
        color: inherit;
        cursor: pointer;
        font-size: 0.8rem;
      }
      .badge-pill {
        border-radius: 999px;
        padding: 2px 8px;
        font-size: 0.75rem;
        border: 1px solid #777;
        margin-left: 6px;
      }
      canvas {
        background-color: rgba(0,0,0,0.1);
      }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  </head>
  <body class="theme-dark">
    <header>
      <div>
        <div><b>{{ script_name }}</b> v{{ script_version }}</div>
        <div style="font-size:0.8rem;">Start: {{ start_timestamp }}</div>
      </div>
      <div>
        <button id="themeToggle" class="theme-button">Dark</button>
      </div>
    </header>

    <div class="tabs" id="tabs">
      <div class="tab active" data-target="status">STATUS / 状態</div>
      <div class="tab" data-target="metrics">METRICS / 統計</div>
      <div class="tab" data-target="signal">SIGNAL / 信号・ゲイン</div>
      <div class="tab" data-target="raw">RAW / 生データ</div>
      <div class="tab" data-target="settings">SETTINGS / 設定</div>
    </div>

    <div class="container">
      <!-- STATUS -->
      <div class="tab-pane" id="tab-status">
        <div class="row">
          <div class="col">
            <div class="card">
              <div class="card-title">サービス状態 / Services</div>
              <div id="status-services">Loading...</div>
            </div>
            <div class="card">
              <div class="card-title">ポート / Ports</div>
              <div id="status-ports">Loading...</div>
            </div>
          </div>
          <div class="col">
            <div class="card">
              <div class="card-title">システム / System</div>
              <div id="status-system">Loading...</div>
            </div>
            <div class="card">
              <div class="card-title">RTL-SDR</div>
              <div id="status-rtl">Loading...</div>
            </div>
          </div>
        </div>
      </div>

      <!-- METRICS -->
      <div class="tab-pane" id="tab-metrics" style="display:none;">
        <div class="row">
          <div class="col">
            <div class="card">
              <div class="card-title">基本メトリクス / Basic</div>
              <div id="metrics-basic">Loading...</div>
            </div>
            <div class="card">
              <div class="card-title">RSSI / 評価</div>
              <div id="metrics-rssi">Loading...</div>
            </div>
            <div class="card">
              <div class="card-title">MLAT / Sync Logs</div>
              <pre id="metrics-mlat" class="small-mono">Loading...</pre>
            </div>
          </div>
          <div class="col">
            <div class="card">
              <div class="card-title">RSSI グラフ (最近)</div>
              <canvas id="rssiChart" height="180"></canvas>
            </div>
            <div class="card">
              <div class="card-title">Raw Metrics (一部)</div>
              <pre id="metrics-raw" class="small-mono">Loading...</pre>
            </div>
          </div>
        </div>
      </div>

      <!-- SIGNAL -->
      <div class="tab-pane" id="tab-signal" style="display:none;">
        <div class="row">
          <div class="col">
            <div class="card">
              <div class="card-title">Gain / 設定</div>
              <div id="signal-gain">Loading...</div>
            </div>
          </div>
          <div class="col">
            <div class="card">
              <div class="card-title">RSSI / 評価</div>
              <div id="signal-rssi">Loading...</div>
            </div>
          </div>
        </div>
      </div>

      <!-- RAW -->
      <div class="tab-pane" id="tab-raw" style="display:none;">
        <div class="card">
          <div class="card-title">systemctl status まとめ</div>
          <pre id="raw-content" class="small-mono">Loading...</pre>
        </div>
      </div>

      <!-- SETTINGS -->
      <div class="tab-pane" id="tab-settings" style="display:none;">
        <div class="card">
          <div class="card-title">設定 / Notes</div>
          <p>将来的に readsb / fr24 / adsbexchange の設定編集 UI を追加予定。</p>
          <ul>
            <li>現状: 読み取り専用ダッシュボード</li>
            <li>設定変更は /etc/default/* を手動編集</li>
          </ul>
        </div>
      </div>
    </div>

    <script>
      // ===== テーマ切り替え =====
      (function() {
        const btn = document.getElementById("themeToggle");
        const body = document.body;
        btn.addEventListener("click", () => {
          if (body.classList.contains("theme-dark")) {
            body.classList.remove("theme-dark");
            body.classList.add("theme-light");
            btn.textContent = "Light";
          } else {
            body.classList.remove("theme-light");
            body.classList.add("theme-dark");
            btn.textContent = "Dark";
          }
        });
      })();

      // ===== タブ切り替え =====
      (function() {
        const tabs = document.querySelectorAll(".tab");
        const panes = {
          "status": document.getElementById("tab-status"),
          "metrics": document.getElementById("tab-metrics"),
          "signal": document.getElementById("tab-signal"),
          "raw": document.getElementById("tab-raw"),
          "settings": document.getElementById("tab-settings")
        };
        tabs.forEach(tab => {
          tab.addEventListener("click", () => {
            tabs.forEach(t => t.classList.remove("active"));
            tab.classList.add("active");
            const target = tab.getAttribute("data-target");
            Object.keys(panes).forEach(key => {
              panes[key].style.display = (key === target) ? "" : "none";
            });
          });
        });
      })();

      async function fetchJson(url) {
        const res = await fetch(url, { cache: "no-store" });
        return await res.json();
      }

      // ===== STATUS 更新 =====
      async function updateStatus() {
        const data = await fetchJson("/api/status");
        const sv = document.getElementById("status-services");
        const pt = document.getElementById("status-ports");
        const sys = document.getElementById("status-system");
        const rtl = document.getElementById("status-rtl");

        // services
        let htmlSv = "<ul>";
        (data.services || []).forEach(s => {
          let emoji = (s.status === "active") ? "🟢" : (s.status === "inactive" ? "🔴" : "⚪");
          htmlSv += `<li><span class="status-badge">${emoji}</span>${s.name} : ${s.status}</li>`;
        });
        htmlSv += "</ul>";
        sv.innerHTML = htmlSv;

        // ports
        let htmlPt = "<ul>";
        (data.ports || []).forEach(p => {
          htmlPt += `<li>Port ${p.port} <span class="status-badge">${p.emoji}</span> (${p.open ? "open" : "closed"})</li>`;
        });
        htmlPt += "</ul>";
        pt.innerHTML = htmlPt;

        // system
        let htmlSys = "<ul>";
        if (data.cpu_temp !== null && data.cpu_temp !== undefined) {
          htmlSys += `<li>CPU 温度: ${data.cpu_temp.toFixed(1)} °C</li>`;
        }
        if (data.mem) {
          htmlSys += `<li>メモリ使用率: ${data.mem.used_pct.toFixed(1)} %</li>`;
        }
        if (data.readsb_json) {
          htmlSys += `<li>readsb JSON: ${data.readsb_json.path}<br>
            最終更新: ${data.readsb_json.mtime_iso}</li>`;
        } else {
          htmlSys += "<li>readsb JSON: 見つかりません</li>";
        }
        if (data.gain) {
          htmlSys += `<li>Gain 設定値: ${data.gain}</li>`;
        }
        htmlSys += "</ul>";
        sys.innerHTML = htmlSys;

        // RTL-SDR
        if (data.rtl_sdr) {
          let r = data.rtl_sdr;
          let emoji = r.found ? "🟢" : "🔴";
          let devices = (r.devices || []).map(d => `<li>${d}</li>`).join("");
          rtl.innerHTML = `
            <p>状態: <span class="status-badge">${emoji}</span></p>
            <ul>${devices}</ul>
            <details><summary>lsusb raw</summary><pre>${r.raw}</pre></details>
          `;
        } else {
          rtl.textContent = "情報なし";
        }
      }

      // ===== METRICS 更新 =====
      let rssiChart = null;
      (function initChart() {
        const ctx = document.getElementById("rssiChart").getContext("2d");
        rssiChart = new Chart(ctx, {
          type: "line",
          data: {
            labels: [],
            datasets: [{
              label: "RSSI (dBFS)",
              data: [],
              borderWidth: 2,
            }]
          },
          options: {
            animation: false,
            responsive: true,
            scales: {
              x: { ticks: { maxTicksLimit: 6 } }
            }
          }
        });
      })();

      async function updateMetrics() {
        const data = await fetchJson("/api/metrics");
        const basic = document.getElementById("metrics-basic");
        const rssi = document.getElementById("metrics-rssi");
        const raw = document.getElementById("metrics-raw");
        const mlat = document.getElementById("metrics-mlat");

        if (data.error) {
          basic.textContent = "Error: " + data.error;
          rssi.textContent = "Error";
          raw.textContent = "Error";
          mlat.textContent = "Error";
          return;
        }

        let htmlB = "<ul>";
        if (data.aircraft !== null && data.aircraft !== undefined) {
          htmlB += `<li>Aircraft 数: ${data.aircraft}</li>`;
        }
        if (data.messages_rate !== null && data.messages_rate !== undefined) {
          htmlB += `<li>メッセージ/秒: ${data.messages_rate.toFixed(1)}</li>`;
        }
        if (data.max_range !== null && data.max_range !== undefined) {
          htmlB += `<li>最大距離: ${data.max_range} (readsb metrics 依存)</li>`;
        }
        if (data.mlat_sync !== null && data.mlat_sync !== undefined) {
          htmlB += `<li>MLAT 同期: ${data.mlat_sync}</li>`;
        }
        htmlB += "</ul>";
        basic.innerHTML = htmlB;

        const re = data.rssi_evaluation || {};
        let htmlR = "<ul>";
        if (data.rssi_metric_name) {
          htmlR += `<li>RSSI metric: <code>${data.rssi_metric_name}</code></li>`;
        }
        if (data.rssi_avg !== null && data.rssi_avg !== undefined) {
          htmlR += `<li>RSSI 平均: ${data.rssi_avg.toFixed(2)} dBFS</li>`;
        }
        htmlR += `<li>判定: ${re.emoji || ""} ${re.comment || ""}</li>`;
        htmlR += "</ul>";
        rssi.innerHTML = htmlR;

        // raw metrics
        let lines = [];
        for (const [k, v] of Object.entries(data.raw || {})) {
          lines.push(`${k}: ${JSON.stringify(v)}`);
        }
        lines.sort();
        raw.textContent = lines.slice(0, 50).join("\n");

        // chart 更新
        if (rssiChart && data.rssi_avg !== null && data.rssi_avg !== undefined) {
          const label = new Date().toLocaleTimeString();
          rssiChart.data.labels.push(label);
          rssiChart.data.datasets[0].data.push(data.rssi_avg);
          if (rssiChart.data.labels.length > 60) {
            rssiChart.data.labels.shift();
            rssiChart.data.datasets[0].data.shift();
          }
          rssiChart.update();
        }

        // MLAT logs
        try {
          const mlatData = await fetchJson("/api/mlat");
          mlat.textContent = (mlatData.logs || []).join("\n");
        } catch (e) {
          mlat.textContent = "MLAT ログ取得エラー: " + e;
        }
      }

      // ===== SIGNAL 更新 =====
      async function updateSignal() {
        const data = await fetchJson("/api/signal");
        const sg = document.getElementById("signal-gain");
        const sr = document.getElementById("signal-rssi");

        if (data.error) {
          sg.textContent = "Error: " + data.error;
          sr.textContent = "Error";
          return;
        }

        let htmlG = "<ul>";
        htmlG += `<li>readsb gain 設定値: <b>${data.gain || "不明"}</b></li>`;
        htmlG += "</ul>";
        sg.innerHTML = htmlG;

        const re = data.rssi_evaluation || {};
        let htmlR = "<ul>";
        if (data.rssi_metric_name) {
          htmlR += `<li>RSSI metric: <code>${data.rssi_metric_name}</code></li>`;
        }
        if (data.rssi_avg !== null && data.rssi_avg !== undefined) {
          htmlR += `<li>RSSI 平均: ${data.rssi_avg.toFixed(2)} dBFS</li>`;
        }
        htmlR += `<li>判定: ${re.emoji || ""} ${re.comment || ""}</li>`;
        htmlR += "</ul>";
        sr.innerHTML = htmlR;
      }

      // ===== RAW 更新 =====
      async function updateRaw() {
        const data = await fetchJson("/api/raw");
        const rc = document.getElementById("raw-content");
        if (data.error) {
          rc.textContent = "Error: " + data.error;
          return;
        }
        let text = "";
        text += "=== readsb.service ===\n" + (data.readsb_status || "") + "\n\n";
        text += "=== fr24feed.service ===\n" + (data.fr24_status || "") + "\n\n";
        text += "=== adsbx-feed.service ===\n" + (data.adsbx_status || "") + "\n\n";
        text += "=== adsbx-mlat.service ===\n" + (data.adsbx_mlat_status || "") + "\n\n";
        text += "=== airplaneslive-feed.service ===\n" + (data.airplaneslive_status || "");
        rc.textContent = text;
      }

      function refreshAll() {
        updateStatus();
        updateMetrics();
        updateSignal();
        updateRaw();
      }

      // 初回 & 周期更新
      refreshAll();
      setInterval(refreshAll, 5000);
    </script>
  </body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(
        HTML_TEMPLATE,
        script_name=SCRIPT_NAME,
        script_version=SCRIPT_VERSION,
        start_timestamp=START_TIMESTAMP,
    )


if __name__ == "__main__":
    # ポートは 5000 固定（必要なら nginx / lighttpd でリバースプロキシ）
    app.run(host="0.0.0.0", port=5000)
