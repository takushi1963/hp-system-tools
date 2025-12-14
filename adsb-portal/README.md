# ADS-B Portal

Version : 2.3.1  
HP Ubuntu 24.04 用 ADS-B モニタリング API

## 構成
- src/app.py            : Flask API
- systemd/*.service    : systemd unit
- lighttpd/*.conf      : reverse proxy

## URL
- http://<host>/adsb/
- http://<host>/adsb/api/status
