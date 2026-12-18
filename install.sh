#!/bin/zsh
# 给 Chatterfly 候选栏打补丁，模仿 macOS 原生样式。
# 用法: zsh install.sh [--dry-run] [key=value ...]   参数见 patch.py 中的 DEFAULTS
set -e

APP="/Library/Input Methods/Chatterfly.app"
BIN="$APP/Contents/MacOS/Chatterfly"
DATA="$HOME/Library/Application Support/ChatterflyNativeLook"
BACKUP="$DATA/Chatterfly.app.orig"
HERE="${0:A:h}"
SUPPORTED_BUILD="13685"
TENCENT_TEAM="88L2Q4487U"
BUNDLE_ID="com.tencent.inputmethod.chatterfly"
REAUTH=0

DRY_RUN=0
if [[ "$1" == "--dry-run" ]]; then DRY_RUN=1; shift; fi

[[ "$(uname -m)" == "arm64" ]] || { echo "只支持 Apple 芯片 (arm64) 的 Mac"; exit 1; }
[[ -d "$APP" ]] || { echo "没有找到 $APP"; exit 1; }
mkdir -p "$DATA"

# 1. 备份原版（仅在当前安装是腾讯原版签名时备份）
if [[ ! -d "$BACKUP" ]]; then
  build=$(defaults read "$APP/Contents/Info.plist" CFBundleVersion)
  [[ "$build" == "$SUPPORTED_BUILD" ]] || { echo "当前 Chatterfly 版本 build $build，本补丁只支持 build $SUPPORTED_BUILD"; exit 1; }
  codesign --verify "$APP" 2>/dev/null && codesign -dv "$APP" 2>&1 | grep -q "TeamIdentifier=$TENCENT_TEAM" \
    || { echo "当前安装不是腾讯签名的原版，无法建立干净备份。请先重新安装 Chatterfly。"; exit 1; }
  echo "备份原版到 $BACKUP ..."
  ditto "$APP" "$BACKUP"
fi

# 2. 从原版二进制生成补丁版
build=$(defaults read "$BACKUP/Contents/Info.plist" CFBundleVersion)
[[ "$build" == "$SUPPORTED_BUILD" ]] || { echo "备份的版本是 build $build，不受支持"; exit 1; }
cp "$BACKUP/Contents/MacOS/Chatterfly" "$DATA/Chatterfly.patched"
python3 "$HERE/patch.py" "$DATA/Chatterfly.patched" "$@"

if (( DRY_RUN )); then
  echo "dry-run: 补丁版已生成在 $DATA/Chatterfly.patched，未修改已安装的程序"
  exit 0
fi

# 3. 检查是否有权限修改输入法（需要终端具有“App 管理”权限）
if ! touch "$BIN" 2>/dev/null; then
  echo "没有权限修改 $APP。"
  echo "请到 系统设置 → 隐私与安全性 → App 管理 中允许当前终端，然后完全退出并重新打开终端。"
  exit 1
fi

# 4. 写入补丁版并用本机签名重新签名（保留原有权限声明，不启用 hardened runtime）
old_cdhash=$(codesign -dvvv "$APP" 2>&1 | grep '^CDHash=')
codesign -d --entitlements "$DATA/entitlements.plist" --xml "$BACKUP" 2>/dev/null
pkill -9 -x Chatterfly || true
cat "$DATA/Chatterfly.patched" > "$BIN"
codesign --force --sign - --entitlements "$DATA/entitlements.plist" "$APP"
codesign --verify "$APP"
new_cdhash=$(codesign -dvvv "$APP" 2>&1 | grep '^CDHash=')

# 5. 签名变了：旧的隐私授权（麦克风、通讯录等）对新签名无效，清掉让系统重新询问
if [[ "$old_cdhash" != "$new_cdhash" ]]; then
  tccutil reset All "$BUNDLE_ID" >/dev/null
  REAUTH=1
fi
pkill -9 -x Chatterfly || true
echo "完成。输入法已重启，打几个拼音看看效果。"
if (( REAUTH )); then
  echo "签名已改变，旧授权已清除。需要时请重新授权："
  echo "  麦克风：使用一次语音输入，在弹窗中点“允许”"
  echo "  其他（通讯录、辅助功能、自动化）：系统设置 → 隐私与安全性"
fi
echo "恢复原版: zsh \"$HERE/restore.sh\""
