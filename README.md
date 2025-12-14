# hp-system-tools

HP (Ubuntu 24.04) 用 システム管理ツール一式  
ADS-B / バックアップ / 復旧 を GitHub 管理する。

## 方針
- すべて全文書き換え
- すべてバージョン番号管理
- systemd / conf / script を含む
- setup.sh で一発再現可能にする

## 構成
- adsb-portal/ : ADS-B Web/API
- backup/      : rsync / system backup
- system/      : 初期セットアップ
- restore/     : 復旧スクリプト
