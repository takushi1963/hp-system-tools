#!/bin/bash
#
# backup_rsync_fast.sh - 高速差分 rsync バックアップ（SMB3 + Synology 最適化）
# Version : 6.3.3
# Updated : 2025-12-13
# Author  : taku（全書き換え・修正漏れ防止版）
#
# Features:
#   - マウント確認（/mnt/backup がマウントされていること）
#   - バックアップ先は /mnt/backup/HP
#   - rsync exit code を success / warning / error で判定
#   - ログは /var/log/backup/ に保存
#
# Notes:
#   - dd等のフルバックアップは別運用想定
#   - /proc /sys /run 等は除外（復元不能/不要領域）
#
set -euo pipefail

# ===== Config =====
SCRIPT_NAME="backup_rsync_fast.sh"
SCRIPT_VERSION="6.3.3"
UPDATED="2025-12-13"

MOUNT_POINT="/mnt/backup"
DEST="${MOUNT_POINT}/HP"

SRC="/"

LOG_DIR="/var/log/backup"
TS="$(date '+%F_%H%M%S')"
LOG_FILE="${LOG_DIR}/${SCRIPT_NAME%.sh}_${TS}.log"
LAST_LINK="${LOG_DIR}/${SCRIPT_NAME%.sh}_latest.log"

# rsync options
RSYNC_OPTS=(
  -aAXH
  --numeric-ids
  --delete
  --delete-excluded
  --one-file-system
  --partial
  --inplace
  --no-inc-recursive
  --info=progress2
)

EXCLUDES=(
  --exclude=/dev/*
  --exclude=/proc/*
  --exclude=/sys/*
  --exclude=/tmp/*
  --exclude=/run/*
  --exclude=/mnt/*
  --exclude=/media/*
  --exclude=/lost+found
)

# ===== Utils =====
log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG_FILE" ; }

ensure_dirs() {
  sudo mkdir -p "$LOG_DIR"
  sudo touch "$LOG_FILE"
  sudo ln -sf "$LOG_FILE" "$LAST_LINK"
}

check_mount() {
  # マウントポイントが実際にマウントされているか
  if ! findmnt -rn "$MOUNT_POINT" >/dev/null 2>&1; then
    log "ERROR: Destination not mounted ($MOUNT_POINT)"
    exit 1
  fi
}

prepare_dest() {
  sudo mkdir -p "$DEST"
}

find_latest_snapshot() {
  # link-dest 用に直近のスナップショット先を探す（無ければ空）
  # 例: /mnt/backup/HP/2025-12-12_223000 のようなディレクトリ運用をしていない場合は未使用
  echo ""
}

run_rsync() {
  # 直下ミラー運用（/ -> /mnt/backup/HP/）
  local cmd=(rsync "${RSYNC_OPTS[@]}" "${EXCLUDES[@]}" "$SRC" "${DEST}/")
  log "===== Backup start (v${SCRIPT_VERSION}) ====="
  log "Mount OK: ${MOUNT_POINT}"
  log "Backup destination: ${DEST}"
  log "rsync command:"
  printf "%s\n" "${cmd[@]}" | tee -a "$LOG_FILE"

  set +e
  "${cmd[@]}" >>"$LOG_FILE" 2>&1
  local rc=$?
  set -e

  # exit code handling
  # 0: success
  # 23/24: some files vanished / partial transfer -> warning扱い（SMB symlink等で出る）
  if [[ $rc -eq 0 ]]; then
    log "RESULT: SUCCESS (rsync rc=$rc)"
    return 0
  elif [[ $rc -eq 23 || $rc -eq 24 ]]; then
    log "RESULT: WARNING (rsync rc=$rc) - some files could not be transferred (often OK for symlink/socket)"
    return 0
  else
    log "RESULT: ERROR (rsync rc=$rc)"
    return $rc
  fi
}

main() {
  ensure_dirs
  check_mount
  prepare_dest
  run_rsync
  log "===== Backup end ====="
}

main "$@"
