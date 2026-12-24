#!/bin/zsh
# 给 Chatterfly 候选栏打补丁，模仿 macOS 原生样式。
# 用法: zsh install.sh [--dry-run] [key=value ...]
set -e

APP="/Library/Input Methods/Chatterfly.app"
BIN="$APP/Contents/MacOS/Chatterfly"
DATA="$HOME/Library/Application Support/ChatterflyNativeLook"
BACKUP="$DATA/Chatterfly.app.orig"
ENTITLEMENTS="$DATA/entitlements.plist"
HERE="${0:A:h}"
BUNDLE_ID="com.tencent.inputmethod.chatterfly"
TEAM_ID="88L2Q4487U"
REAUTH=0

DRY_RUN=0
if [[ "$1" == "--dry-run" ]]; then
  DRY_RUN=1
  shift
fi

[[ "$(uname -m)" == "arm64" ]] || { echo "只支持 Apple 芯片 (arm64) 的 Mac"; exit 1; }
[[ -d "$APP" ]] || { echo "没有找到 $APP"; exit 1; }
mkdir -p "$DATA"

# 只从腾讯签名的原版建立一次干净备份，避免把已经打补丁的文件当成原版。
if [[ ! -d "$BACKUP" ]]; then
  build=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$APP/Contents/Info.plist")
  [[ "$build" == "13685" || "$build" == "13699" ]] || {
    echo "当前 Chatterfly build $build，本补丁支持 build 13685 和 13699"
    exit 1
  }
  codesign --verify "$APP" 2>/dev/null && codesign -dv "$APP" 2>&1 | grep -q "TeamIdentifier=$TEAM_ID" \
    || { echo "当前安装不是腾讯签名的原版，请先重新安装 Chatterfly"; exit 1; }
  echo "备份原版到 $BACKUP ..."
  ditto "$APP" "$BACKUP"
fi

build=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$BACKUP/Contents/Info.plist")
[[ "$build" == "13685" || "$build" == "13699" ]] || {
  echo "备份的 build $build 不受支持"
  exit 1
}

if [[ ! -f "$ENTITLEMENTS" ]]; then
  codesign -d --entitlements :- "$BACKUP" 2>/dev/null > "$ENTITLEMENTS"
fi
plutil -lint "$ENTITLEMENTS" >/dev/null

cp "$BACKUP/Contents/MacOS/Chatterfly" "$DATA/Chatterfly.patched"
python3 "$HERE/patch.py" "$DATA/Chatterfly.patched" "$@"

if (( DRY_RUN )); then
  echo "dry-run: 补丁版已生成在 $DATA/Chatterfly.patched，未修改已安装的程序"
  exit 0
fi

if ! touch "$BIN" 2>/dev/null; then
  echo "没有权限修改 $APP"
  echo "请在 系统设置 → 隐私与安全性 → App 管理 中允许当前终端，然后完全退出并重新打开终端"
  exit 1
fi

old_cdhash=$(codesign -dvvv "$APP" 2>&1 | grep '^CDHash=')
pkill -9 -x Chatterfly || true
cat "$DATA/Chatterfly.patched" > "$BIN"
codesign --force --sign - --entitlements "$ENTITLEMENTS" "$APP"
codesign --verify "$APP"
new_cdhash=$(codesign -dvvv "$APP" 2>&1 | grep '^CDHash=')

if [[ "$old_cdhash" != "$new_cdhash" ]]; then
  tccutil reset All "$BUNDLE_ID" >/dev/null
  REAUTH=1
fi
pkill -9 -x Chatterfly || true
echo "完成。输入法已重启，打几个拼音看看效果。"
if (( REAUTH )); then
  echo "签名已改变，旧隐私授权已清除，需要时请重新授权"
fi
echo "恢复原版: zsh \"$HERE/restore.sh\""
