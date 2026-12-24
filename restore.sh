#!/bin/zsh
# 恢复 Chatterfly 原版。
set -e
APP="/Library/Input Methods/Chatterfly.app"
DATA="$HOME/Library/Application Support/ChatterflyNativeLook"
BACKUP="$DATA/Chatterfly.app.orig"
[[ -d "$BACKUP" ]] || { echo "没有找到新版原版备份: $BACKUP"; exit 1; }
pkill -9 -x Chatterfly || true
ditto "$BACKUP" "$APP"
codesign --verify "$APP" && echo "已恢复原版（腾讯签名有效）"
tccutil reset All com.tencent.inputmethod.chatterfly >/dev/null
pkill -9 -x Chatterfly || true
echo "旧隐私授权已清除，需要时请重新授权"
