# hp-system-tools

HP ADS-B / Backup / System Tools

## Purpose
- ADS-B 受信環境（readsb / adsbexchange / MLAT）
- バックアップ（rsync / SMB）
- 監視・診断（systemd / logs）
を **再現可能** に管理する。

## Environment
- Host: HP PC
- OS: Ubuntu 24.04
- User: taku
- Network: LAN (192.168.0.0/24)

## Structure
- adsb-portal/
- backup/
- systemd/
- lighttpd/
- restore/

## Policy
- すべてのスクリプトに Version / Updated / ChangeLog を入れる
- 修正は全文書き換え
- GitHub を正とする（本番は deploy）

## Restore (Goal)
Fresh OS → このリポジトリ → restore.sh → 完全復旧
