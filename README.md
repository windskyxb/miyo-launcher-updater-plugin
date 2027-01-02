# 米游启动器更新助手 · 独立版

一个 **Windows 单文件可执行程序**：通过 OCR 识别启动器界面并模拟点击，在同一轮运行中依次检查多个启动器的自身更新和游戏更新，最后只发送一条合并后的纯文字推送。

> 本仓库现在**只维护 `miyo-updater.exe` 独立可执行程序**。
> 不再提供一条龙插件，也不再生成或发布插件 ZIP、插件清单或插件校验产物。

支持在一个程序、一次运行里同时勾选并依次处理：

- **米哈游启动器**：绝区零、原神、崩坏：星穹铁道、崩坏3（国服）
- **蓝色星原：旅谣**
- **白银之城**
- **鹰角启动器**：明日方舟、终末地（同一进程内依次切换）

## 主要功能

- **一个 EXE，无需 Python**：内置 Python 运行时、Tk 图形界面、RapidOCR 和本地 OCR 模型。
- **多启动器同一轮处理**：米哈游 → 蓝色星原 → 白银之城 → 鹰角；无需切换配置文件或分次运行。
- **鹰角双游戏**：游戏检查阶段只启动一次鹰角启动器，在同一 `Games.exe` 进程内通过侧边栏依次切换明日方舟、终末地。
- **更新流程自动化**：识别「更新游戏」→ 点击 → 自动确认弹窗 → 等待下载、校验、解压、安装完成。
- **运行结束一条推送**：所有启动器和游戏的状态合并为一条纯文字汇总；PushPlus 优先，没有可用 PushPlus 时使用企业微信。
- **无更新不打扰**：整轮都没有可更新内容时不发推送。
- **结束后自动退出**：默认开启 5 秒倒计时；取消勾选则保留窗口查看日志。
- **图形界面**：左侧配置区带独立滚动条并支持鼠标滚轮；右侧实时日志。
- **按时间命名的运行日志**：在 EXE 同级目录生成 `miyo-updater_YYYYMMDD_HHMMSS.log`，支持日志等级和保留天数设置。
- **命令行模式**：支持 `--run`、`--action`、`--config`、`--test-push` 等参数。

## 运行要求

- Windows 10/11 x64。
- 需要管理员权限：EXE 内嵌 `requireAdministrator` 清单，启动时会出现 UAC 提示，请选择「是」。这是控制需要提权的启动器所必需的。
- 蓝色星原使用 Electron，后台 `PrintWindow` 不可用，独立版会自动回退为前台截图；运行期间请保持蓝色星原窗口可见、不要被其他窗口遮挡。米哈游、白银之城、鹰角使用后台截图。
- 启动子进程时会移除 `ELECTRON_RUN_AS_NODE`，避免蓝色星原等 Electron 启动器被错误地按 Node 运行。

## 获取程序

本仓库**只推送源码**：不使用 GitHub Actions 构建，也不创建 GitHub Release 或自动发布产物。

获取源码后请在本机按下方「从源码构建 EXE」自行生成。构建产物只有：

- `dist/miyo-updater.exe`：独立版单文件程序
- `dist/miyo_updater_config.example.yml`：配置模板

本地发版时可用 `Get-FileHash dist\miyo-updater.exe -Algorithm SHA256` 记录校验值，再手动分发给使用者。`dist/` 与 `.venv/` 已被 `.gitignore` 忽略，不会推送到 GitHub。

## 图形界面使用

直接双击 `miyo-updater.exe`，或不带参数运行。首次启动会在 EXE 同级创建 `miyo_updater_config.yml` 并打开设置界面：

1. **运行模式**
   - `全部更新`：检查启动器自身更新、预下载（支持的启动器）和游戏更新。
   - `只更新启动器`：只检查各已启用启动器的自身更新。
   - `只更新游戏`：只检查游戏更新，不更新启动器自身。
   - `只预下载游戏`：已适配预下载的启动器会尝试预下载；鹰角启动器除外（见下方说明）。
2. **米哈游启动器**
   - 勾选「同时检查米哈游启动器及下方所选游戏」。
   - 确认启动器路径，可点「自动探测米哈游启动器」。
   - 勾选参与的游戏：绝区零、原神、星穹铁道、崩坏3。
3. **蓝色星原启动器**
   - 勾选「同时检查蓝色星原：旅谣更新」。
   - 路径自动探测，一般自动填入 `D:\Program Files\AzurPromilia\<版本>\launcher.exe`。
4. **白银之城启动器**
   - 勾选「同时检查白银之城更新」。
   - 默认路径：`D:\Program Files\SilverPalaceLauncherCN\Launcher.exe`。
5. **鹰角启动器**
   - 勾选「同时检查鹰角启动器更新」。
   - 默认路径：`D:\Program Files\Hypergryph Launcher\Launcher.exe`。
   - 勾选「明日方舟」「终末地」，两者默认都启用。
6. **等待与界面**
   - `更新超时（小时）`、`轮询间隔（秒）`、`启动缓冲（秒）`。
   - `PrintWindow 后台截图`：米哈游、白银之城、鹰角使用；蓝色星原固定前台截图。
   - `运行结束后自动退出`：默认开启，结束（成功、失败或手动停止）后显示 5 秒倒计时并退出；测试推送不触发退出。
7. **日志**
   - `日志等级`：`DEBUG（调试详情）`、`INFO（普通）`、`WARNING（警告及以上）`、`ERROR（仅错误）`，默认 `INFO`。
   - `保留天数`：默认 14 天，可填 1~3650；启动时和保存设置时会清理过期的本程序日志。
   - 日志位置：EXE 同目录，文件名按启动时间命名。
8. **通知**
   - 填写 PushPlus Token／可选群组编码，或企业微信 Key／Webhook；只选一个渠道，PushPlus 优先。
   - 「开始下载」「完成」「出错」决定哪些状态计入汇总。
   - **保存设置**、**测试推送（1 条）**、**开始更新**、**停止**。

升级配置时，检测到新安装的启动器会自动加入对应启用开关并填入路径；已有路径、Token、群组和游戏选择会保留。

## 命令行使用

在 PowerShell 或 CMD 中进入 EXE 所在目录：

```powershell
# 查看版本与内置 OCR 自检
.\miyo-updater.exe --version
.\miyo-updater.exe --self-test

# 创建默认配置
.\miyo-updater.exe --init-config

# 打开图形界面
.\miyo-updater.exe --gui

# 按配置文件同时检查所有已启用启动器
.\miyo-updater.exe --run
.\miyo-updater.exe --run --action update_all

# 只更新游戏；只限米哈游组到崩坏3
.\miyo-updater.exe --run --action update_game --game bh3_cn

# 临时只预下载游戏
.\miyo-updater.exe --run --action pre_download

# 只发送一条测试推送
.\miyo-updater.exe --test-push

# 使用另一份配置文件
.\miyo-updater.exe --config "D:\Tools\update\azur-test.yml" --run
```

参数：

| 参数 | 作用 |
|---|---|
| `--gui` | 强制打开图形界面 |
| `--run` | 不开界面，直接按配置运行 |
| `--action` | 临时覆盖模式：`update_all`、`update_launcher`、`update_game`、`pre_download` |
| `--game` | 临时只处理指定米哈游游戏，可重复：`nap_cn`、`hk4e_cn`、`hkrpg_cn`、`bh3_cn` |
| `--config PATH` | 指定配置文件；默认是 EXE 同级的 `miyo_updater_config.yml` |
| `--test-push` | 发送一条测试消息 |
| `--init-config` | 创建默认配置并显示路径 |
| `--self-test` | 检查内置 RapidOCR |
| `--version` | 显示独立版版本 |

`--action` 和 `--game` 只对本次运行生效，不写回配置文件。命令行进程结束即退出；成功退出码为 `0`，失败为 `1`。

## 多启动器执行顺序

一次运行按固定顺序处理所有已启用的启动器组：

1. **米哈游**：先检查启动器自身更新，再处理所选游戏（绝区零 → 原神 → 星穹铁道 → 崩坏3）。
2. **蓝色星原**：检查启动器自身更新、游戏更新（及已适配的预下载）。
3. **白银之城**：检查启动器自身更新、游戏更新（及已适配的预下载）。
4. **鹰角**：检查启动器自身更新，然后在同一次启动的启动器进程内依次切换 **明日方舟 → 终末地** 检查更新。

每一组都有自己的路径、窗口标题、进程名和按钮文案；共享运行模式、超时设置和通知器。
组内失败不会阻断后续组，除非用户点击了停止。

## 各启动器适配

### 米哈游启动器

| 项目 | 值 |
|---|---|
| 路径 | 自动探测 `launcher.exe`，通常是 `D:\Program Files\miHoYo Launcher\launcher.exe` |
| 窗口标题 | `米哈游启动器` |
| 进程 | `HYP`（同时匹配 `HYPHelper`） |
| 启动参数 | `--game=<游戏标识>` |
| 游戏 | 绝区零 `nap_cn`、原神 `hk4e_cn`、星穹铁道 `hkrpg_cn`、崩坏3 `bh3_cn` |
| 更新完成 | 出现「开始游戏」 |

### 蓝色星原：旅谣

| 项目 | 值 |
|---|---|
| 路径 | `D:\Program Files\AzurPromilia\<版本>\launcher.exe`，自动选最高版本目录 |
| 窗口标题 | `蓝色星原：旅谣` |
| 进程 | `launcher.exe`（只按该安装路径匹配，不误关其它 launcher） |
| 启动器更新提示 | 「立即更新」／「稍后更新」 |
| 游戏更新 | 「更新」，完成标志为「启动游戏」 |
| 预下载 | 「预下载」→ 弹窗「开始下载」 |
| 截图 | Electron 固定使用前台截图，请保持窗口可见 |

### 白银之城

| 项目 | 值 |
|---|---|
| 路径 | `D:\Program Files\SilverPalaceLauncherCN\Launcher.exe` |
| 窗口标题 | `白银之城` |
| 主进程 | `SilverPalaceLauncherCN.exe`；同时结束 `SilverPalaceMonitorCN.exe` |
| 启动器更新提示 | 「立即更新」／「稍后」 |
| 游戏更新 | 「更新游戏」，完成标志为「开始游戏」 |
| 预下载 | 「预下载」→ 弹窗「确认」/「确定」/「开始下载」 |

### 鹰角启动器（明日方舟、终末地）

| 项目 | 值 |
|---|---|
| 路径 | `D:\Program Files\Hypergryph Launcher\Launcher.exe` |
| 窗口标题 | `鹰角启动器` |
| 进程 | `Games.exe`（版本子目录），同时清理 `GamesPerf.exe` |
| 启动参数 | 无 |
| 游戏配置 | `hypergryph_games: [hg_arknights, hg_endfield]` |
| 切换方式 | 点击左侧头像图标：第 1 个明日方舟、第 3 个终末地；中间是泡姆泡姆，不操作 |
| 更新入口 | 主按钮「更新游戏」 |
| 确认弹窗 | 点击「更新游戏」后自动点击「确认」 |
| 更新中 | 「下载中」「校验中」「解压中」「安装中」等，结束后恢复「开始游戏」 |
| 失败重试 | 兼容「下载失败」「更新失败」「下载错误」「校验失败」「解压失败」「安装失败」「重试」 |

鹰角启动器的左侧头像没有文字，独立版按默认窗口布局点击相对坐标，切换后用 OCR 识别页面上的「明日方舟」或「终末地」标识确认成功，再等按钮就绪。
`switch_delay`（默认 3 秒）同时用于切换页面后的过渡等待。

**鹰角预下载暂不支持：**官方预下载入口是主按钮旁的纯图标圆钮，不是可 OCR 识别的文字按钮。独立版在 `update_all` 中会记录「暂未适配自动预下载」并继续正常检查更新；`pre_download` 模式对鹰角组会标记为跳过，不会误点下载或暂停按钮。米哈游、蓝色星原、白银之城的预下载仍然保留。

## 配置说明

配置是带中文注释的 YAML，完整字段见 [`config.example.yml`](config.example.yml)。常用的顶层字段：

```yaml
action: update_all

# 四组启动器开关：可任意组合
mihoyo_enabled: true
azur_promilia_enabled: true
silver_palace_enabled: true
hypergryph_enabled: true

# 米哈游
enabled_games: [nap_cn, hk4e_cn, hkrpg_cn, bh3_cn]
launcher_path: ''

# 其它启动器各自的路径，留空时自动探测
azur_promilia_launcher_path: ''
silver_palace_launcher_path: ''
hypergryph_launcher_path: ''
hypergryph_games: [hg_arknights, hg_endfield]

# 通用等待
update_game_timeout_h: 12
launcher_update_timeout_min: 60
poll_interval_s: 60
ready_delay: 1
switch_delay: 3
background_screenshot: true

# 推送：每次运行最多一条纯文字汇总
pushplus_enabled: false
pushplus_token: ''
pushplus_topic: ''
wechat_enabled: false
wechat_key: ''
wechat_webhook_url: ''
notify_on_start: true
notify_on_finish: true
notify_on_error: true

# 运行结束后自动退出（GUI）
auto_exit_after_run: true

# 运行日志
log_level: INFO
log_retention_days: 14
```

- **推送渠道**：PushPlus 与企业微信只选一个；PushPlus 有可用配置时优先。汇总在整轮结束后发送一次，不附截图。
- **推送时机**：只有开启的「开始下载／完成／出错」状态才进入汇总；没有任何状态时静默。
- **配置升级**：新增启动器检测到已安装时自动启用并填入路径，原配置保留。旧版 `launcher_type` 单选字段会被自动迁移为多组同时启用。
- **测试推送**：只发送一条，带毫秒时间戳避免 PushPlus 相同内容一小时最多 3 条的限制。

## 运行日志

以图形界面、`--run` 或 `--test-push` 启动时，会在 **`miyo-updater.exe` 同级目录**新建日志：

```text
miyo-updater_20270102_140506.log
```

- 文件名按启动时间 `YYYYMMDD_HHMMSS` 生成；同一秒内再次启动会自动加 `_2`、`_3` 后缀，不覆盖已有日志。
- 文件中每条记录带日期时间和等级，例如 `2027-01-02 14:05:06.123 [WARNING] ...`；同时带有本次日志等级、保留天数等头部信息。
- 图形界面的「日志等级」支持 `DEBUG` / `INFO` / `WARNING` / `ERROR`，默认 `INFO`；控制台、GUI 与文件使用同一过滤等级。
- 图形界面的「保留天数」对应 `log_retention_days`，默认 14 天，允许 1~3650。
- 程序启动时会按保留天数清理旧日志；在图形界面点击「保存设置」后也会立即按新设置清理。
- 只清理 EXE 同级目录中符合 `miyo-updater_YYYYMMDD_HHMMSS[_序号].log` 命名规则且修改时间过期的文件，不会删除其它 `.log`。
- `--version`、`--self-test`、`--init-config` 不创建运行日志；`--run` 与 `--test-push` 会创建。
- 源码直接运行时，日志写在仓库根目录；打包后的 EXE 写在自身所在目录。

## 从源码构建 EXE

需要 Windows 与 Python 3.11+。在仓库根目录：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-standalone.txt
.\.venv\Scripts\python.exe -X utf8 tools\build_standalone.py
```

产物：

- `dist/miyo-updater.exe`：单文件程序（内嵌管理员权限清单）
- `dist/miyo_updater_config.example.yml`：配置模板

本仓库不再包含一条龙插件入口、插件清单、插件 ZIP 构建脚本或插件校验脚本。请勿把 `dist` 中的 ZIP 当作本项目产物。

### 测试

安装 `requirements-standalone.txt` 后：

```powershell
$env:PYTHONIOENCODING='utf-8'
.\.venv\Scripts\python.exe tests\test_core.py
.\.venv\Scripts\python.exe tests\test_standalone.py
```

测试覆盖配置迁移、四组启动器编排顺序、鹰角同进程双游戏切换配置、更新确认按钮、推送合并、日志文件名/等级过滤/保留天数清理以及内置 RapidOCR。

## 已知边界

- 自动化依赖启动器当前版本的界面文案和布局；官方更新界面后可能需要重新适配。
- 真实下载更新的按钮、确认弹窗和进度状态按启动器状态机/文案适配并有单元测试，但当前各游戏和启动器均为最新版本时，实际联网下载完成路径尚未逐项实测。
- 蓝色星原运行时必须保持窗口可见；鹰角启动器头像按默认窗口布局的相对坐标点击。
- 本工具仅自动化正常界面点击，不修改游戏文件、不绕过登录、不注入游戏进程。

## 致谢

界面自动化与推送流程最初基于 [Herrscher-x/miyo-launcher-updater-plugin](https://github.com/Herrscher-x/miyo-launcher-updater-plugin) 的第三方 Fork 发展而来；当前仓库仅保留并维护独立版可执行程序。
