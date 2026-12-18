# chatterfly-macos-native-style

一个非官方补丁：让 Chatterfly 输入法在浅色模式下的候选栏看起来像 macOS 原生拼音输入法。

> 本项目与腾讯及 Chatterfly 无任何关联。仓库中不包含 Chatterfly 的任何程序、代码或素材；脚本只修改你自己电脑上已安装的那一份。使用风险自负。

| | |
|---|---|
| 原版 | ![原版](docs/before.png) |
| 打补丁后 | ![打补丁后](docs/after.png) |
| macOS 原生 | ![原生](docs/native.png) |

## 改了什么

Chatterfly 的候选栏颜色和尺寸写死在程序里，换皮肤改不了。补丁直接修改程序中的几个常量：

| 项目 | 原版 | 补丁后 |
|---|---|---|
| 背景 | 纯白 | 浅灰（≈231，原生约 234） |
| 外形 | 圆角矩形 | 胶囊形 |
| 选字高亮 | 小圆角，距边框 3.5pt | 胶囊形，距边框 2pt |
| 边框线 | 较淡 | 与原生一致 |
| 序号 1 2 3 | 13pt、浅灰 | 约 8.5pt、与原生同灰度 |
| 栏高、候选间距 | 32pt、23 | 29pt、14 |

所有字号档位都会按比例调整。深色模式不受影响。

## 要求

- Apple 芯片（arm64）的 Mac
- Chatterfly **1.0.17（build 13685）**。其他版本脚本会检测到并直接停止，不会修改任何东西。
- 运行脚本的终端需要 **App 管理** 权限：系统设置 → 隐私与安全性 → App 管理，打开你的终端（例如“终端”），然后完全退出并重新打开终端。
- 系统自带的 `python3`（首次运行可能会提示安装命令行工具）

## 使用

```sh
git clone https://github.com/YWangScience/chatterfly-macos-native-style.git
cd chatterfly-macos-native-style

zsh install.sh --dry-run   # 可选：只生成补丁版，不修改已安装的程序
zsh install.sh             # 备份原版、打补丁、重新签名、重启输入法
zsh restore.sh             # 恢复原版
```

第一次运行时，原版会被完整备份到 `~/Library/Application Support/ChatterflyNativeLook/`（约 400MB）。之后每次运行都从这份备份重新打补丁，所以可以反复调整参数。

### 调整参数

```sh
zsh install.sh bg=0.9375 space=16
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `bg` | 0.90625 | 背景灰度。只能取 ARM `fmov` 立即数能表示的值，接近原生的有 0.90625（231）、0.9375（239） |
| `border` | 0.28125 | 边框黑色的不透明度 |
| `numalpha` | 0.59375 | 序号颜色的不透明度 |
| `numscale` | 0.53 | 序号字号与正文字号的比例 |
| `barpad` | 5 | 栏高减去选字框高度的差值 |
| `inset` | 2.5 | 选字框到边框的距离 |
| `space` | 14 | 候选之间的间距 |
| `numw` | 0 | 序号列宽度的增减量 |

## 副作用与风险，请务必阅读

- **签名会被替换。** 修改程序后，原来的腾讯签名会失效，所以脚本会用本机签名（ad-hoc）重新签名。输入法能看到你输入的所有内容；本机签名意味着以后即使这个程序被其他软件篡改，系统也无法察觉。
- **需要重新授权。** 见下一节。登录状态也可能需要重新登录。
- **升级会还原。** Chatterfly 自动升级后补丁会消失。新版本的偏移量通常会变化，脚本会提示版本不符并停止。如果需要恢复原版，先运行 `restore.sh`，或直接重新安装 Chatterfly。
- **可能违反用户协议。** Chatterfly 的软件许可协议可能禁止修改或反向工程。是否使用由你自己判断。

## 权限与重新授权

macOS 的隐私授权（麦克风、通讯录、辅助功能、自动化）是和程序签名绑定的。打补丁后签名变了，系统会把它当作另一个程序：设置里的开关可能仍显示“已打开”但实际不生效，点开关也没用，系统也不会再弹窗询问。

所以脚本会在签名发生变化时自动清除 Chatterfly 的旧授权：

```sh
tccutil reset All com.tencent.inputmethod.chatterfly
```

之后重新授权即可：

- **麦克风**：使用一次语音输入，在弹窗中点“允许”。
- **通讯录、辅助功能、自动化**：系统设置 → 隐私与安全性 中打开。如果列表里还留着旧的 Chatterfly 条目，先用 “−” 删除，再用 “+” 从 `/Library/Input Methods/Chatterfly.app` 重新添加。

什么时候需要重新授权：

| 操作 | 签名是否变化 | 是否需要重新授权 |
|---|---|---|
| 第一次运行 `install.sh` | 是 | 是 |
| 用**相同参数**再次运行 `install.sh` | 否（本机签名是确定性的） | 否 |
| 用**不同参数**运行 `install.sh` | 是 | 是 |
| 运行 `restore.sh` 恢复原版 | 是（变回腾讯签名） | 是 |

建议先把参数调好，之后就不必再动了。

## 原理

候选栏外观来自 `YuanbaoProductProfile`：

- `+yuanbaoLightCandidateTheme`：`colorWithSRGBRed:1 green:1 blue:1` 作为背景色，另有边框颜色
- `+yuanbaoCandidateSizePresets`：7 个字号档位的栏高、选字框高度、序号字号、圆角半径等常量表
- `-[SGCandidatesDataSource numColor]`：默认皮肤下的序号颜色（正文色 × 0.4 不透明度）

`patch.py` 会逐一核对这些位置的原始字节，全部符合后才写入。

## 更好的办法

希望 Chatterfly 能加一个“跟随系统样式”的候选栏选项。如果你也想要，欢迎向官方反馈。

## License

MIT，仅适用于本仓库中的脚本和文档。
