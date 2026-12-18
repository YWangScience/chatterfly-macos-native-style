#!/bin/zsh
# 用 install.sh 建立的备份恢复 Chatterfly 原版
set -e

APP="/Library/Input Methods/Chatterfly.app"
BACKUP="$HOME/Library/Application Support/ChatterflyNativeLook/Chatterfly.app.orig"

[[ -d "$BACKUP" ]] || { echo "没有找到备份 $BACKUP"; exit 1; }
if ! touch "$APP/Contents/MacOS/Chatterfly" 2>/dev/null; then
  echo "没有权限修改 $APP，请在 系统设置 → 隐私与安全性 → App 管理 中允许当前终端。"
  exit 1
fi

pkill -9 -x Chatterfly || true
ditto "$BACKUP" "$APP"
codesign --verify "$APP" && echo "已恢复原版（腾讯签名有效）"
pkill -9 -x Chatterfly || true
