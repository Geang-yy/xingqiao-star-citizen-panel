# 星桥 · 星际公民遥测组件多平台中文支持版

**星桥（XingQiao）多屏中文控制中心**：把《星际公民》（Star Citizen）的遥测数据与动作白名单接到妙联宝（MiraBox）Stream Dock 系列实体按键面板上，提供中文键面、多设备控制中心和按键安全闸。

> 非官方社区项目，免费非商业使用；与 RSI / Cloud Imperium Games 无隶属关系，未获其背书或支持。详见 [`许可与来源/说明.txt`](许可与来源/说明.txt) 与 [`使用说明.txt`](使用说明.txt)。

**Windows x64 便携版**　请在 [Releases](https://github.com/Geang-yy/xingqiao-star-citizen-panel/releases) 选择对应版本的成品 ZIP。复制或完整解压整个程序目录后，双击「启动中文控制中心.cmd」或「启动舰载仪表.cmd」。成品包含 Python 3.12 运行时。旧版发布包可能尚无仪表功能。

---

## 功能

- **语音副驾驶**　电脑控制中心可独立开启中文指令和 12 项本舰提醒。支持唤醒词、按住右 Ctrl、连续识别，提供语音演练、口令搜索、普通操作别名和最近十条记录。使用 Windows PowerShell 与 System.Speech，需本机简体中文语音识别及中文桌面语音。默认关闭，不接收平板麦克风，也不做声纹验证。
- **实飞前**　建议先选「语音演练」并保存，说“星桥打开外灯”。确认识别稳定后切换到「实飞指令」。应急操作需在九秒内说出对应的确认口令。详见使用说明。

- **通用中文虚拟驾驶舱**　无需实体按键板。打开舰载仪表 MFD，点「操控台」。电脑触摸屏、平板和手机各自翻页，共用游戏遥测。常用、飞行、能源、战术、通讯、人物、作业、社交、应急共 9 组，119 个候选键含 34 个表情。内置轮廓为示意图，不附带原始游戏模型。
- **后台运行**　关闭控制中心窗口后留在托盘。开机自启默认关闭，可在控制中心手动选择。移动程序前请取消自启并从托盘彻底退出。

- **中文多屏控制中心**（Tkinter 窗口）：顶部共享遥测状态（连接/未连接/连接中/口令错误/数据过期、帧龄、白名单数量），每台设备独立卡片、中文名称、布局、指定场景与跟随开关。
- **多设备同时运行**：支持不同型号、也支持同型号多台；所有设备共享一条本机遥测订阅（`TelemetryStream`）和一个动作通道，逐台独立布局、按键路由、状态、画面缓存、图标目录与配置。
- **293V2 专用布局**（实物校准行序）：7 个官方页 + 4 页社交/表情（`Social` / `Emote2` / `Emote3` / `Emote4`），34 个中文表情图标与真实回执（约 1.5 秒；`已发送 / 不支持 / 冷却中 / 未授权 / 未连接 / 超时` 等，未授权绝不显示成功）。
- **其它官方布局中文汉化**：`mk2`、`xl`、`plus`、`plus-xl`、`galleon`、`mini`、`neo`、`mobile`；每页完整一屏，XL / Plus XL 的 4 个 `[[folder]]`（Signal/Happy/Hostile/Mood → 信号/开心/敌对/心情）与 `also` 页签高亮已处理。
- **布局模式**：每台可选 **多场景**（官方分场景页 / 293V2 的 7+4 页）或 **单页常用**（固定一屏、保留状态、不自动填充危险动作）；293V2 也支持可选单页常用，默认仍是原多场景。
- **可选场景跟随**（逐台开关）：无载具 → 人物（On Foot）；角色 `operator_mode` 6/7/11 → 扫描 / 采矿 / 回收；飞行/其它载具 → 飞行（Flight），战斗/炮塔/导弹 → 舰船（Ship）；常用单页不跟随。
- **按键安全**：危险动作需要同一面板再次确认（先 `已锁/确认?`，4 秒内再按才发送）；扫描等按住键在松开时按物理时长发送一次 `hold_ms`；未连接、数据过期（5 秒）、动作不在游戏白名单、当前页已变、缺少飞船数据时不发送；断线/重连或跨页丢弃旧事件。
- **热插拔与记忆**：拔掉一台只关闭那一台，其他设备不受影响；重新插上按设备身份恢复布局记忆。设备 ID 优先用唯一序列号，否则用 USB 端口路径，并做短哈希（不写原始序列号/路径）；序列号重复时退到端口哈希。重启后保留每台的中文名、模式、指定场景、跟随开关。
- **连接代码安全**：游戏遥测代码通过「连接代码」对话框输入，使用 **Windows 当前用户的 DPAPI 保护** 后保存到 `%LOCALAPPDATA%\XingQiaoPanel\share\connection.dat`；配置文件 `hub_config.json` 绝不保存口令/密钥；不在代码目录保存凭据；游戏连接代码仅用于本机 `127.0.0.1:2942`。
- **只读预览**：键面预览只读，不发送动作；方向检查只点灯（按 1..N 编号点亮主键、回显 SDK 键→屏幕编号），不连游戏、不读代码、不发动作。
- **中文双击入口**：`启动中文控制中心.cmd`（便携包）与 `检查按键方向.cmd`（建议新设备首次使用前先核对方向）。要直接打开副屏或连接手机、平板，请双击「启动舰载仪表.cmd」。首次设置游戏连接代码时请先打开控制中心。
- **单实例/互斥**：与控制中心外的旧单设备桥共用本机互斥锁；检测到其他面板在运行时拒绝重复启动；从托盘彻底退出会正常关闭设备、遥测与共享动作通道。

## 支持与不支持

### 支持

| 项目 | 说明 |
|---|---|
| 操作系统 | Windows 10 / 11 x64（便携包仅含 Windows x64；无 macOS / Linux） |
| 游戏 | 支持 Game Telemetry 的《星际公民》构建（对接 SDK 5.0.4；当前验证版本 PTU `sc-alpha-5.0.0`，不保证未来游戏版本） |
| 游戏设置 | 需在 `Options → Comms, FOIP, VR & Head Tracking` 打开 **Game Telemetry Passphrase** 并复制连接代码，且游戏开启遥测动作 |
| 设备（主屏按键） | **15 键**：293V2、293V3、293s、293s V3、M18、M3、N1；**6 键**：Mini、N3、K1 Pro；**32 键**：XL；**12 键**：H1 Pro（仅单页常用布局，无官方 4×3 多场景） |
| 293V2 | 实物校准行序；7 官方页 + 4 页社交/表情（Social / Emote2 / Emote3 / Emote4）、34 表情、回执、危险确认 |
| 布局/预览 | 8 个官方 profile 中文汉化（mk2/xl/plus/plus-xl/galleon/mini/neo/mobile）；`plus`、`plus-xl`、`galleon`、`neo` 仅汉化/预览，不绑定本包支持的妙联宝硬件 |
| 设备数据 | 序列号优先，否则 USB 端口路径；两者都做短哈希；热插拔；拔插不影响其他设备；重启恢复配置 |
| 安全 | 危险二步确认；按住 hold_ms；表情真实回执；过期/白名单/当前页/飞船数据复核；断线重连丢旧事件；本机互斥锁 |
| 依赖 | 便携包自带 Python 3.12、Pillow 13.0.0、grpcio 1.86.1、protobuf 7.37.0、typing_extensions 4.16.0 与 Tcl/Tk；系统需有微软雅黑、Arial、Segoe UI Emoji 字体 |

### 不支持 / 已知限制（请先看）

- **不支持无遥测的游戏版本**：例如 LIVE 4.10（游戏设置里没有 Game Telemetry）不可用；只能使用带遥测的 PTU/未来支持该接口的版本。游戏更新可能改变协议，导致不可用。
- **只做遥测面板，不做游戏自动化**：不语音/自动控制飞行、瞄准、开火、菜单；只发送游戏 `ListTriggerableActions` 白名单内的 `TriggerGameAction`，不替代键鼠、不做战斗自动化、不启动游戏或修改游戏文件。
- **不是所有动作都有**：白名单由游戏决定；不在列表中的动作显示 `不支持`、不发送；部分状态开关/动作在无数据或当前页面不支持时保持只读。
- **不支持的妙联宝型号**：**N4、N4 Pro 暂不支持**（不会打开、不会发动作）；未登记型号同样拒绝。Elgato Stream Deck 硬件不受本工具控制；本项目的“多平台”指多种妙联宝型号与布局，不代表支持其他操作系统或 Elgato 硬件。
- **旋钮、副屏、触条、拨杆不发送动作**：293s / 293s V3 的副屏 16–18、N1 的副屏/侧键、N3 的底部键、K1 Pro 的 3 个旋钮、Mini 的 DIP 开关均不参与控制；`plus`/`plus-xl`/`galleon`/`neo` 的旋钮/触条亦不支持。仅控制各型号主屏按键。
- **实物校准范围**：只有 **293V2** 做过实物行序校准；其他型号（293V3/293s/293sV3/M18/M3/N1/Mini/N3/K1Pro/XL/H1Pro）按本地 SDK 键码与离线模拟验证，首次使用请先运行 `检查按键方向.cmd` 核对屏幕编号与按键回显；方向不一致时请先停止使用游戏控制，不要拿未核对的面板操作危险动作。
- **快捷键/工作流限制**：不提供跨设备自动场景“脚本编排”；场景跟随只按无载具/角色操作模式自动切页，且可逐台关闭；手动选页时如果开着跟随，场景变化仍会被跟随覆盖。
- **H1 Pro**：12 键 4×3，没有匹配的官方多场景布局，只提供单页常用模式；`plus`、`plus-xl`、`galleon`、`neo` 只有汉化/预览，不能在真实设备上绑定控制。
- **表情/图标**：表情图标依赖 Windows 的 Segoe UI Emoji 字体；不同 Windows 版本的彩色 emoji 外观可能不同；不含游戏官方图标/素材，也不含用户提供的第三方图片包。
- **凭据/隐私**：不提供云端账号、同步或公网控制；连接代码只保存在当前 Windows 用户的数据保护存储（`%LOCALAPPDATA%\XingQiaoPanel\share\connection.dat`），**不在本仓库或 ZIP 中**；请只转发原始 ZIP，不要转发个人数据目录；用完建议清空剪贴板；代码泄露请在游戏内 Regenerate。
- **系统/架构**：Windows x64 only；不支持 ARM Windows、Linux、macOS；需管理员权限的环境/受限权限用户目录可能影响设备或 DPAPI 保存。
- **许可/内容**：仅限免费非商业分享；不得移除 `许可与来源/` 中的 LICENSE / NOTICE / 第三方声明；无官方游戏素材/图标/可执行插件；与 RSI / CIG 无隶属关系，未获背书。

## 快速开始（便携 ZIP）

1. 从 [Releases](https://github.com/Geang-yy/xingqiao-star-citizen-panel/releases/latest) 下载 ZIP，**完整解压到本地普通文件夹**（不要在压缩包预览里直接运行）。无需管理员权限。
2. 首次使用新设备：只接一台，运行 `检查按键方向.cmd`。左上应是 1；确认屏幕编号和按键回显一致，不一致先别用游戏控制。
3. 双击 `启动中文控制中心.cmd`。在窗口右上角点「连接代码」，粘贴游戏 `Options → Comms, FOIP, VR & Head Tracking` 里复制的 Game Telemetry Passphrase（不是账号密码），点「保存并连接」。状态显示「已连接」才表示游戏接受了代码；游戏未开时会等待。游戏里 Regenerate 后用同一入口更换；「连接代码 → 清除代码」只清除本机保存的代码并断开遥测，不会改游戏里的代码。
4. 在每台设备卡片设置中文名、多场景/单页常用、指定场景、是否跟随场景；键面预览只读。
5. 右键托盘图标，选择「彻底退出星桥」可停止所有面板。用户数据目录为 `%LOCALAPPDATA%\XingQiaoPanel\share`（`connection.dat`、`hub_config.json`、最近键面缓存可能含角色信息）；删除该目录可清除本机数据，先关闭自启并彻底退出，再删除解压目录。

更细的中文说明见 [`使用说明.txt`](使用说明.txt)。

## 使用触摸屏

在游戏中开启 Game Telemetry 和 Game Telemetry Actions，在电脑星桥填写遥测连接代码。游戏的 Local Services Access 可保持 Local Only。点「启动舰载仪表.cmd」进入「操控台」。模拟演示不会触发游戏动作。游戏当前允许的操作由 ListTriggerableActions 和遥测状态共同决定。

- 在电脑仪表「手机 / 平板」里开启共享，配对后按设备 IP 点「允许操作」。仅限信任的设备，重连需要重新授权。不要开放公网端口。
- 自毁、弹射、紧急撤离、抛弃易爆货物均保留。在同一屏幕上，第一次点按后等待约半秒，4 秒内再次按同一键确认。切页、失去授权或遥测失效会取消确认。
- 「编辑常用」可增删、前后移动或加宽按键，最多 45 个。电脑默认布局保存在当前 Windows 用户的 share/touch-layout.json，移动端保存在当前浏览器和访问地址下。临时浏览或更换地址可能丢失移动端布局。
- 横屏每页按 5 列排列，竖屏 3 列。只读、未连接、游戏未开放动作或缺少相关设备时无法触发。操控台超过 1.6 秒没收到推进的遥测即停止发送。游戏未回执时不自动重试。

## 从源码运行 / 仓库结构

本仓库保存源码与文档，**不含 `runtime/` 便携 Python 运行时**（运行时与完整可执行包在 GitHub Releases 的 ZIP 中；`runtime/` 约 60 MB 二进制）。源码供审阅、二次开发和自行安装 Python 环境使用：

```text
app/
  scripts/        # hub_core / hub_gui / hub_config / deck_* / connection_* / hub_preview / launcher ...
  gen/            # Star Citizen SDK 5.0.4 派生 Python gRPC 绑定
  reference/      # 官方 StarDeck profiles 与 mk2 布局参考
  StreamDock-Device-SDK-main/Python-SDK/src/  # 妙联宝本地 Python SDK + 运输库
  portable.flag
start.py          # 便携包入口（需 runtime/）
使用说明.txt
启动中文控制中心.cmd
启动舰载仪表.cmd
检查按键方向.cmd
许可与来源/       # Star Citizen SDK / StarDeck / StreamDock / Python / 第三方声明
requirements.txt
```

Windows 10/11 x64、Python 3.12 下从源码运行（不是官方支持路径，便携 ZIP 才是推荐使用方式）：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app\scripts\hub_gui.py
```

源码运行同样使用 `%LOCALAPPDATA%\XingQiaoPanel\share`（`portable.flag` 模式）保存 `connection.dat` / `hub_config.json`；不要把这些个人数据提交到 Git。

## 隐私与安全

- 仓库/配置不包含游戏连接代码；`connection.dat` 使用 Windows DPAPI 保护，仅当前 Windows 用户可读。`hub_config.json` 只保存设备哈希短码、昵称、布局等。
- 遥测连接本机 127.0.0.1:2942。只有在电脑仪表中手动开启「手机 / 平板」后，选定内网地址才会监听 TCP 29640。移动端配对后默认只读。电脑端可逐台「允许操作」或「撤销操作」。开启操作包含需要二次确认的应急键。HTTP 未加密，仅限可信网络。关闭共享或彻底退出星桥即可断开。细节见[使用说明](使用说明.txt)。
- 游戏状态用于渲染键面；动作由玩家点击实体面板、电脑触控键或已授权的移动设备触发，且必须通过游戏白名单与本地安全检查。
- 先关闭自启并彻底退出，再删除解压目录；删除 `%LOCALAPPDATA%\XingQiaoPanel\share` 可清除本机保存的连接代码、设备布局和键面缓存。

## 许可与来源 / Credits

- **Star Citizen SDK 5.0.4**：遥测协议与动作定义来自 Cloud Imperium Games；来源 <https://github.com/cig-oss/starcitizen-sdk>。
- **StarDeck**：官方 profile 布局、字段与动作定义参考自 <https://github.com/cig-oss/sc-stardeck-plugin>；本项目的汉化键面、独立绘制、妙联宝映射、多设备控制与连接代码管理属于变更部分。
- **Mirabox StreamDock Device SDK**：设备 Python SDK 与许可见 `许可与来源/StreamDock-MIT.txt`（来源 <https://github.com/MiraboxSpace/StreamDock-Device-SDK>）。
- Python 3.12、Tcl/Tk、Pillow、grpcio、protobuf、typing_extensions 的许可分别随便携 `runtime/` 中的 LICENSE / dist-info 提供；本仓库保留 `许可与来源/` 中的完整声明。

完整第三方声明请阅读 [`许可与来源/`](许可与来源) 下各文件。本项目与 RSI / Cloud Imperium Games 无隶属关系，未获其背书或支持；仅限免费非商业分享，请保留完整声明及许可文件。
