# 米游启动器更新助手（崩坏3适配 Fork）

> 让一条龙顺手把「启动器 + 游戏本体」也更新掉——不用再手动点「更新游戏」干等几十分钟。

本仓库是 [Herrscher-x/miyo-launcher-updater-plugin](https://github.com/Herrscher-x/miyo-launcher-updater-plugin)
的第三方 Fork，在上游基础上补充了 **崩坏3国服（`bh3_cn`）** 的自动更新适配，
新增了 **PushPlus** 推送通道，并提供**不依赖一条龙的独立可执行程序**；
独立版同时支持 **蓝色星原：旅谣** 启动器。

这是 [绝区零一条龙（ZZZOD）](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) 的第三方插件。
它通过 **OCR 识别 + 模拟点击** 操作米哈游启动器界面，把「更新启动器 / 预下载 / 更新游戏」这些
原本必须人工盯着点的操作自动化，并在运行结束时把本轮状态**合并成一条纯文字汇总**，
优先推送到 PushPlus，没有可用 PushPlus 配置时使用企业微信。

- 原作者：**Herrscher**（[@Herrscher-x](https://github.com/Herrscher-x)）
- 本 Fork 维护者：**windskyxb**（[@windskyxb](https://github.com/windskyxb)）
- 本 Fork 仓库：[windskyxb/miyo-launcher-updater-plugin](https://github.com/windskyxb/miyo-launcher-updater-plugin)
- 类型：一条龙插件 + 独立可执行程序
- 插件依赖：**不需要额外安装任何东西**，只用主程序自带的库
- 独立版依赖：单个 `miyo-updater.exe` 内置 Python、Tk 界面和 RapidOCR 模型，不需要一条龙或额外安装

---

## 崩坏3适配说明

本 Fork 在绝区零、原神、星穹铁道之外新增了崩坏3国服：

| 项目 | 值 |
|------|----|
| 游戏 | 崩坏3（国服） |
| 游戏标识 | `bh3_cn` |
| 启动参数 | `--game=bh3_cn` |
| 游戏进程名 | `BH3` |
| 更新完成标志 | 界面重新出现「开始游戏」 |

只想自动更新崩坏3时，在插件设置页把「运行模式」设为 **只更新游戏**（或 **全部更新**），
并在「参与的游戏」中只勾选 **崩坏3（国服）** 即可。
处理崩坏3时会执行：

```text
launcher.exe --game=bh3_cn
```

默认的「全部更新」顺序为：绝区零 → 原神 → 星穹铁道 → 崩坏3。
如果你从旧版本升级，已保存的 `enabled_games` 不会自动追加 `bh3_cn`，需要手动勾选一次。

---

## 蓝色星原：旅谣适配（独立版）

独立版新增 `azur_promilia` 启动器类型，可自动更新 **蓝色星原：旅谣** 的启动器和游戏本体。
一条龙插件本身仍只负责米哈游启动器；蓝色星原请使用独立版。

| 项目 | 值 |
|------|----|
| 启动器类型 | `azur_promilia` |
| 启动器示例路径 | `D:\Program Files\AzurPromilia\1.1.1.1\launcher.exe` |
| 窗口标题 | `蓝色星原：旅谣` |
| 启动器进程 | `launcher.exe`（仅按该启动器 exe 的绝对路径匹配，不会误关其它 launcher） |
| 启动参数 | 无，直接启动 `launcher.exe` |
| 启动器更新提示 | 「立即更新」／「稍后更新」 |
| 检测游戏更新 | 「更新」；恢复场景兼容「恢复更新」「已暂停」 |
| 更新完成标志 | 主按钮变为「启动游戏」 |
| 下载失败重试 | 兼容「下载出错」「重试」「恢复更新」「已暂停」 |
| 预下载 | 点击「预下载」，弹窗确认「开始下载」 |

启动器路径有两种取值方式：

1. 自动探测：从卸载注册表定位 `AzurPromilia` 安装根目录，并选择版本号最高的
   `<版本号>\launcher.exe`；启动器升级后目录版本变化也能重新选中。
2. 手动填写：在独立版界面点「自动探测启动器」，或直接填写
   `D:\Program Files\AzurPromilia\当前版本\launcher.exe`。

> **需要管理员权限**：蓝色星原的 `launcher.exe` 带 `requireAdministrator` 清单，普通权限启动会报
> `WinError 740`，也无法向高权限窗口发送点击。独立版已嵌入管理员权限清单（`--uac-admin`），
> 启动时会弹出 UAC 提示，请选择「是」。如果右键以管理员身份直接运行，同样可以。
>
> 蓝色星原使用 Electron，后台 `PrintWindow` 无法抓取内容，独立版会自动回退为前台截图；
> 自动化运行期间请保持启动器窗口可见、不要被其它窗口遮挡。配置示例中已设
> `background_screenshot: false`，不需要再尝试后台截图。

### 图形界面使用

1. 打开独立版，在「启动器类型」选择 **蓝色星原：旅谣**；窗口标题、进程名和启动器路径会自动切换。
2. 「参与的游戏」变为禁用（蓝色星原是单游戏，不需要勾选）。
3. 选择运行模式：`update_all` 全部更新，`update_game` 只更新游戏，`pre_download` 只预下载，`update_launcher` 只更新启动器。
4. 保存设置后点「开始更新」。建议首次把 `ready_delay` 设为 `5` 左右，让 Electron 界面加载完成。

### 命令行使用

```powershell
# 临时按蓝色星原启动器运行，不写入配置文件
.\miyo-updater.exe --run --launcher-type azur_promilia --action update_game

# 或使用专用配置模板
.\miyo-updater.exe --config .\miyo_updater_config.azur-promilia.example.yml --run --action update_all

# 只发送一条测试消息
.\miyo-updater.exe --config .\miyo_updater_config.azur-promilia.example.yml --test-push
```

仓库中的示例配置为 [`examples/azur_promilia.yml`](examples/azur_promilia.yml)，
构建独立版时会复制为 `dist/miyo_updater_config.azur-promilia.example.yml`。

---

## 它解决什么问题

游戏每次版本更新，正常流程是：打开米哈游启动器 → 点「更新游戏」→ 等几十分钟下载 →
再手动关掉启动器 → 回一条龙跑日常。这个过程：

- **没法自动**：一条龙的日常只覆盖游戏内操作，管不到启动器
- **耗时且不确定**：更新可能几十分钟，也可能因为网络异常卡住
- **容易错过**：预下载窗口只有版本上线前那几天，过了就没了
- **多开更麻烦**：同时玩绝区零 / 原神 / 星穹铁道 / 崩坏3，要挨个点

本插件把这段流程接进一条龙，跑一次就全部处理完，结束时只推一条合并后的纯文字汇总。

---

## 功能

| 功能 | 说明 |
|------|------|
| **全部更新** | 先更新米哈游启动器本身；再对每个选定游戏（绝区零 → 原神 → 星穹铁道 → 崩坏3）各用**一次会话**完成「预下载检测 + 更新游戏检测」。全部四款选中时总共只启动 5 次启动器 |
| **只更新启动器** | 只处理启动器自身的更新提示 |
| **只更新游戏** | 对选定游戏点「更新游戏」并等待完成 |
| **只预下载** | 对选定游戏点「预下载 → 确认下载」，不等待下载结束 |
| **合并汇总推送** | 本轮启动器、预下载、各游戏的更新状态先暂存，运行结束时合并成**一条纯文字汇总**；不附带截图 |
| **PushPlus／企业微信** | 每次汇总只选一个渠道：优先 PushPlus，没有可用 PushPlus 配置时使用企业微信；两者都配置也不会重复发送 |
| 图形化设置页 | 运行模式、参与游戏、启动器路径、各类超时、推送配置，齿轮按钮里直接改 |
| **独立可执行程序** | 同一套核心另有 `miyo-updater.exe`：不依赖一条龙、不需要先打开绝区零，带 Tk 设置界面和 RapidOCR |
| **蓝色星原：旅谣** | 独立版新增 `azur_promilia` 启动器类型，支持启动器更新、游戏更新、预下载和独立推送 |

**无更新不打扰**：只有确实检测到可更新 / 可预下载的内容才会推送。
这一轮什么都没得更新时，只写日志，一条推送都不发。

**「没得更新」不算失败**：如果这一轮没有任何可更新 / 可预下载的内容，应用以**成功**结束，
状态文案是「未发现需要更新或下载的内容」，不会在一条龙的运行记录里被标成失败。
只有真正出错或超时（比如启动器更新超时、更新下载超时、找不到启动器）才算失败。

---

## 工作原理

### 一、按钮靠 OCR 文字识别，不是图像模板

插件对启动器窗口截图，让主程序的 OCR 引擎把画面上的文字全部识别出来，
再逐行比对目标按钮的名字：

```
截取米哈游启动器窗口（PrintWindow 后台截图，窗口被遮挡也能截）
        ↓
主程序 OCR 引擎识别整张图 → [[文本框坐标, (文字, 置信度)], ...]
        ↓
逐行比对：OCR 文字 == 目标文字 ？      ← 全等匹配，不是「包含」
        ↓
命中 → 取文本框中心 → 换算成屏幕坐标 → 模拟鼠标点击
```

几个关键设计：

- **不依赖任何图片素材**。启动器换皮肤、换分辨率、改布局都不影响。
- **匹配是全等而非包含**。目标是「更新游戏」时，OCR 出的「立即更新游戏」不会误命中——
  避免点错按钮。
- **完成判定同样是文字**：点完「更新游戏」后，界面重新出现**「开始游戏」**即认为下载结束
  （期间若出现「重试」会点掉它继续等）。轮询间隔 60 秒，超时上限默认 12 小时。
- **一次截图判定多个目标**：等待循环里一次截图 + 一次 OCR 同时检查「重试」和「开始游戏」，
  比逐个目标各截一次图省一半 OCR 开销。

### 二、更新哪个游戏靠启动器命令行参数

```
launcher.exe --game=bh3_cn       # 崩坏3国服；由启动器自己决定展示哪个游戏
```

插件**不识别**当前是哪个游戏，只是把 `--game=` 传给启动器，之后所有按钮都在启动器窗口上点。

| 参数 | 游戏 |
|------|------|
| `nap_cn` | 绝区零 |
| `hk4e_cn` | 原神 |
| `hkrpg_cn` | 崩坏：星穹铁道 |
| `bh3_cn` | 崩坏3（国服，传递 `--game=bh3_cn`） |

### 三、一次会话做两件事

「全部更新」只启动 `1 + N` 次启动器（N = 选定游戏数），而不是每个动作各启动一次：

```
【阶段 1】启动器自身更新                     ← 启动 1 次
【游戏 1】绝区零：预下载检测 → 更新游戏检测    ← 启动 1 次
【游戏 2】原神：同上                        ← 启动 1 次
【游戏 3】星穹铁道：同上                     ← 启动 1 次
【游戏 4】崩坏3：同上                       ← 启动 1 次
```

游戏会话之间**不关闭启动器**，否则会中断已经开始的预下载；全部跑完后，
只有在没有任何预下载在进行时才关闭启动器。

### 四、界面加载缓冲

每次启动启动器后先等 1 秒（`ready_delay`）让界面加载完再做 OCR；
如果是复用已经开着的启动器切换游戏页，额外再等 3 秒（`switch_delay`）——
切页比冷启动慢，等不够久会读到上一个游戏页面的按钮而误判。两个值都能在设置页里调。

> 本插件运行在一条龙里，**不要求绝区零游戏处于运行状态**。
> 所有状态机节点都已关闭框架默认的「每轮自动截图游戏窗口」，不会去碰游戏窗口。

---

## 项目来源

本插件的自动化思路与部分实现**移植自 [March7thAssistant（三月七小助手）](https://github.com/moesnow/March7thAssistant)**
的 `tasks/game/__init__.py`：

| 本插件 | 三月七助手原实现 |
|--------|------------------|
| `core/flows.py` 的启动器自身更新流 | `_handle_launcher_self_update` |
| `core/flows.py` 的更新游戏等待流 | `_click_update_game_and_wait` |
| `core/flows.py` 的预下载流 | `_click_pre_download` |
| `app.py` 的全部更新编排 | `update_via_launcher` / `pre_download_via_launcher` |
| `core/automation.py` 的文字查找与点击 | `module/automation/launcher_automation.py` |
| `core/capture.py` 的截图与坐标换算 | `module/automation/screenshot.py` |
| `core/win.py` 的窗口/进程/鼠标操作 | `utils/dpi.py`、`module/game/base.py`、`module/automation/local_input.py` |
| `core/wechat.py` 的企业微信推送 | `module/notification/wechatworkbot.py` |
| `core/launcher_ctrl.py` 的路径探测与进程控制 | `module/game/launcher.py`、`utils/registry/star_rail_setting.py` |

在此基础上的主要改动：

- **OCR 引擎换成主程序自带的**（`ctx.ocr`）。三月七助手用 RapidOCR，但一条龙插件不允许引入
  第三方依赖，所以截图仍由插件自己做（启动器窗口不是游戏窗口，主程序的控制器只支持游戏窗口），
  OCR 交给一条龙。
- **多游戏支持**。三月七助手的 `update_via_launcher(game)` 虽支持三个游戏，但所有调用点都写死
  `hkrpg_cn`，也没有任何入口能改；本插件做成了可多选。
- **新增崩坏3国服**。加入 `bh3_cn` 选项，处理该游戏时向米哈游启动器传递
  `--game=bh3_cn`，并复用同一套预下载、更新与通知流程。
- **新增「全部更新」**，把「启动器 → 预下载 → 更新游戏」串成一个入口。
- **推送策略重做**。三月七助手在流程一开始就发「开始执行」通知，无论有没有更新；本插件改为
  **只在确实找到更新按钮后才记录状态**，无更新时完全静默。
- **新增 PushPlus 通道与合并汇总**。运行期间只暂存状态，结束时合并成一条纯文字消息；
  只选一个渠道（PushPlus 优先，其次企业微信），不再按目标或渠道重复发送。
- **启动器自身更新的按钮偏好**按场景区分：游戏流程中沿用上游「优先稍后」（不阻塞游戏更新），
  而「只更新启动器 / 全部更新」时优先「立即更新」。

---

## 安装

本 Fork 目前未发布 GitHub Release，也不通过上游插件商店分发。如果你需要崩坏3适配或 PushPlus 推送，
请使用本仓库源码构建的安装包；上游插件商店里的同名插件不一定包含本 Fork 的改动。

### 构建 ZIP 后手动导入（当前可用）

需要 Windows 与 Python 3.11+，在仓库根目录执行：

```shell
git clone https://github.com/windskyxb/miyo-launcher-updater-plugin.git
cd miyo-launcher-updater-plugin
python tools/build_zip.py --repo .
```

脚本会生成 `dist/miyo_launcher_updater.zip`。然后在一条龙中打开
**插件 → 插件管理 → 导入 ZIP**，选择该文件即可。

### 开发版

把本仓库克隆到 `<一条龙目录>/plugins/.dev/miyo_launcher_updater/`，重启程序。
修改源码后需要重启一条龙，让插件重新加载。

安装后，「**应用运行**」页和「**一条龙**」的应用列表里都会出现「米游启动器更新助手」。

插件设置了 `PRIORITY = -1`，在一条龙的**默认顺序里排在最前面**（一条龙的排序规则见
`const.py` 注释）。这不只是排版问题——游戏一开始运行，启动器就不再显示
「预下载」/「更新游戏」按钮，所以更新必须在其它日常流程把游戏拉起来之前做完。

不过仍有两点要注意：

- **游戏更新耗时可能很长**（几十分钟到几小时），放在一条龙里会显著拉长整轮时间。
  如果只想偶尔更新，建议先别在应用组里启用它，需要时单独点运行。
- **应用组里已保存过顺序的用户**，新应用会按默认顺序出现在列表头部、初始为**禁用**，
  需要自己勾选启用；已有应用的顺序不会被打乱。

---

## 独立可执行程序（不依赖一条龙）

如果不想把插件放进一条龙、或者不希望 `-o` 先启动并登录绝区零，可以直接使用独立版：
它不导入 `one_dragon` / `one_dragon_qt`，不需要安装一条龙，更新时间也不需要绝区零处于运行状态。

### 构建

需要 Windows 与 Python 3.11+，在仓库根目录执行：

```shell
python -m pip install -r requirements-standalone.txt
python tools/build_standalone.py
```

产物：

- `dist/miyo-updater.exe`：单文件可执行程序，内置 Python 运行时、Tk 界面、onnxruntime 和 RapidOCR 中文模型。
- `dist/miyo_updater_config.example.yml`：配置模板。
- `dist/miyo_updater_config.azur-promilia.example.yml`：蓝色星原：旅谣专用配置模板。

### 图形界面

直接双击 `miyo-updater.exe`，或不带参数运行。首次启动会在 exe 同级创建
`miyo_updater_config.yml`，随后打开设置界面：

- 选择启动器类型（米哈游启动器／蓝色星原：旅谣）、运行模式和参与的游戏，确认启动器路径（可点「自动探测启动器」）。
- 填写 PushPlus Token／可选群组编码，或企业微信 Key／Webhook；两条渠道仍只选一个，PushPlus 优先。
- **保存设置**、**测试推送（1 条）**、**开始更新**、**停止**。
- 左侧设置区带独立竖向滚动条并支持鼠标滚轮；可视宽度会适配控件，输入框不会被滚动条遮挡，能滚动到全部配置项。
- 勾选 **运行结束后自动退出**（默认开启，对应 `auto_exit_after_run`）：无论更新成功、失败还是手动停止，结束后显示 5 秒倒计时并自动关闭程序；取消勾选则运行结束后保留窗口。测试推送后不会自动退出。
- 右侧日志实时显示运行过程；运行结束时仍按本插件规则合并为一条纯文字汇总。

### 命令行

```shell
miyo-updater.exe --version
miyo-updater.exe --self-test          # 检查内置 RapidOCR 模型是否正常
miyo-updater.exe --init-config        # 创建默认配置并打印位置
miyo-updater.exe --test-push          # 只发送一条测试消息
miyo-updater.exe --run --action update_game --game bh3_cn
miyo-updater.exe --run --action update_all
miyo-updater.exe --run --launcher-type azur_promilia --action update_game
miyo-updater.exe --gui                # 强制打开图形界面
```

`--action`、`--game` 和 `--launcher-type` 是本次运行的临时覆盖，不会写回配置文件；`--game` 可重复传入多个。
`--launcher-type` 可选 `mihoyo`（默认）或 `azur_promilia`；选择蓝色星原时会自动探测其启动器。
`--config PATH` 可指定其它配置文件。没有 `--run`、`--test-push`、`--action`、`--launcher-type` 或 `--game` 时默认打开图形界面。
独立版与插件共用核心流程和配置键名；独立版默认使用同目录的 `miyo_updater_config.yml`，
不会读取或修改一条龙的配置。

---

## 首次使用

1. 点插件卡片右上角的**齿轮**，确认「启动器路径」。留空时会自动从注册表
   （`miHoYo\HYP` / `Cognosphere\HYP`）或运行中的启动器进程反查，一般不用手填。
2. 在「运行模式」里选 **只更新启动器**，跑一次看看流程是否正常
   （它只处理启动器自身更新提示，不会下载游戏）。
3. 正常后再选 **全部更新**。

---

## 配置

### 图形化设置页（推荐）

一条龙 → 应用运行 → 「米游启动器更新助手」卡片 → 右上角**齿轮**。
左右两栏、整页可滚动，改动即时保存，下次运行生效。

| 左栏 | 右栏 |
|------|------|
| 运行模式（下拉） | 企业微信推送开关 / 全局 Key / Webhook |
| 参与的游戏（多选） | 五个目标各自的企业微信独立配置（全局未配置时备用） |
| 启动器路径 / 窗口标题 / 进程名 | PushPlus 开关 / 全局 Token / 群组编码 |
| 更新游戏超时、启动器更新超时、轮询间隔 | 五个目标各自的 PushPlus 独立配置（全局未配置时备用） |
| 启动缓冲、切页缓冲、后台截图 | 开始下载 / 完成 / 出错时计入汇总、**测试推送按钮** |

> 文本类设置项是**失焦或按回车**时才写入的（框架用 `editingFinished` 信号）。

### 直接编辑 YAML

文件路径会在运行日志开头打印：

```
配置文件：<一条龙目录>/config/01/one_dragon/miyo_launcher_updater.yml
```

首次运行会自动生成并填入全部默认值，键名与说明见 [`config.example.yml`](config.example.yml)。

> **设置页与 YAML 用的是同一套扁平键**。这是因为一条龙读配置走 `getattr`、
> 写配置走 `config.update(字段名, 值)`，两边必须同名，否则会出现
> 「界面改了但程序仍读旧值」的问题。

### 主要设置项

| 设置 | 默认 | 说明 |
|------|------|------|
| `action` | `update_all` | `update_all` / `update_launcher` / `update_game` / `pre_download` |
| `enabled_games` | 四款全选 | 参与运行的游戏，顺序即执行顺序 |
| `launcher_path` | 自动探测 | 留空时从注册表 / 运行中进程反查 |
| `launcher_title` | `米哈游启动器` | 精确匹配 |
| `launcher_process` | `HYP` | 子串匹配，会同时结束 `HYPHelper` 等 |
| `update_game_timeout_h` | 12 小时 | 等「开始游戏」出现的最长时间 |
| `launcher_update_timeout_min` | 60 分钟 | 启动器自身更新的最长等待 |
| `poll_interval_s` | 60 秒 | 轮询间隔 |
| `ready_delay` | 1 秒 | 启动启动器后等界面加载 |
| `switch_delay` | 3 秒 | 复用已开着的启动器切换游戏页时额外等待 |
| `background_screenshot` | 开 | PrintWindow 截图；驱动不兼容时关掉 |
| `wechat_*` | 关闭 | 企业微信渠道（没有可用 PushPlus 时使用），见下 |
| `pushplus_enabled` | 关闭 | PushPlus 渠道开关；配置可用时优先使用 |
| `pushplus_token` | 空 | 全局默认 PushPlus Token |
| `pushplus_topic` | 空 | 全局默认群组编码；留空只发给自己 |
| `pushplus_target_*` | 关闭 | 五个目标的独立 PushPlus 配置；全局未配置时作为备用目标 |
| `attach_screenshot` | 开 | 旧配置兼容项，现已停用；汇总固定为纯文字 |

**按钮文字（`button_*`）不在设置页暴露**——它属于插件内部实现，只有启动器改版换了文案时才需要改。
真有需要时直接在 YAML 里修改对应的 `button_*` 键即可（例如
`button_update_game: 更新游戏`）。

> **从旧版本升级**：已保存的 `enabled_games` 不会被自动改写，请在设置页的「参与的游戏」里
> 勾选「崩坏3（国服）」。新增的备用推送键会在首次运行初始化配置时自动补齐。

### 通知推送（合并汇总）

**每次运行最多发送一条纯文字汇总**，在运行结束（以及能够捕获的失败、停止路径）时发送：

- 汇总按发生顺序列出本轮启动器、预下载、游戏更新的全部状态，并标明状态条数。
- 只选择一个渠道：**优先 PushPlus**；没有可用的 PushPlus 配置时再使用**企业微信**。
  两个渠道都配置时也只发 PushPlus，不会双发。
- 固定纯文字，不附带截图。旧的 `attach_screenshot` 配置仅为兼容保留，已经不再生效。
- 本轮没有任何已记录状态时（例如无更新）不发送。
- 同一渠道内优先使用全局配置；若全局未配置，才按「启动器 → 绝区零 → 原神 → 星穹铁道 → 崩坏3」
  顺序选择第一个启用且凭据完整的独立目标配置。独立目标配置此时只是备用**发送目标**，
  不会按游戏拆分消息。

#### 企业微信

全局配置为 `wechat_key` / `wechat_webhook_url`。五个目标
（`launcher` / `nap_cn` / `hk4e_cn` / `hkrpg_cn` / `bh3_cn`）另有
`wechat_target_{enabled,key,url}_<target>`，仅在没有全局配置时作为备用发送目标。

拿 Key：企业微信群 → 右上角 `…` → 群机器人 → 添加机器人 → 复制 Webhook 地址里的 `key=` 后面那串。

#### PushPlus

1. 打开 [PushPlus 官网](https://www.pushplus.plus/)，微信扫码登录并复制页面上的 **Token**。
2. 在设置页打开 **启用 PushPlus 推送**，把 Token 填入 **全局默认 PushPlus Token**。
3. 可选：填写 **全局默认 PushPlus 群组编码**，消息会发给该群组的成员；留空则只发给自己。
4. 可选：若不想填写全局 Token，可打开对应目标的 **独立 PushPlus（备用）**，填写该目标的
   Token 与可选群组编码。没有全局配置时，汇总会按目标顺序选择第一个可用项。
   对应的 YAML 键为 `pushplus_target_{enabled,token,topic}_<target>`。

PushPlus 标准接口只支持文字；本插件的运行汇总也固定为纯文字，不会发送截图。
PushPlus 返回 `code=200` 只代表它已受理请求，最终送达由 PushPlus 异步处理。
PushPlus 对相同内容限制 1 小时最多 3 条，也有请求频率限制。测试消息和运行汇总都带
毫秒级时间，避免被判定为重复内容；`code` 非 200 的业务拒绝不会自动重试。
若仍被拒绝，请查看日志同一行的 `data`（`msg` 通常只是「服务端验证错误」），
常见原因是「请勿频繁推送相同内容」或「推送频率过快」，按提示等待后再试。
Token 获取、群组编码等细节以 [PushPlus 消息接口文档](https://www.pushplus.plus/doc/guide/api.html) 为准。

#### 测试推送

配好后点设置页的**「测试推送」**，每次只发送**一条**测试消息：优先使用已配置的 PushPlus，
没有可用的 PushPlus 配置时再使用企业微信；不会按目标或渠道重复发送。
卡片和提示会显示实际测试的渠道及 ✅/❌ 结果。

推送时机开关决定哪些状态计入汇总：**开始下载时**、**完成时**、**出错时**。
关闭某一项后，对应状态不会写入汇总；汇总本身始终只发一条纯文字。

---

## 运行报错怎么排查

插件被识别到、但运行时报错时，按这个顺序看：

1. **日志位置**：`<一条龙目录>/.log/log.txt`（界面日志面板是同一份内容）。
2. **本插件每个阶段都有中文前缀**，能看出卡在哪一步 ——
   `运行模式：` → `启动器路径：` → `【崩坏3】打开启动器会话` → `【崩坏3】检测预下载`
   → `【崩坏3】检测更新游戏` → `等待崩坏3更新完成` → `执行汇总`。
3. **节点内异常会打完整堆栈**：每个状态机节点都包了异常捕获，
   出错时会打印 `节点「xxx」执行异常：<原因>` 并附 `Traceback`。

常见原因：

| 现象 | 原因与处理 |
|------|------------|
| `未找到米哈游启动器路径` | 配置里 `launcher_path` 为空且注册表探测失败。手工填 `launcher.exe` 绝对路径 |
| `无法启动米哈游启动器` | 启动器起来了但 90 秒内没找到窗口。确认窗口标题是 `米哈游启动器` |
| `一条龙的 OCR 尚未初始化` | 主程序 OCR 模型没加载完就运行了插件。等主程序初始化完成后再试 |
| 识别不到任何按钮，日志里 OCR 行数为 0 | 截图全黑 → 关掉「后台截图」改用前台抓屏；或启动器改版换了文案 → 改 YAML 的 `button_*` |
| 日志里始终读不到某游戏 | 该游戏页面还没渲染完。适当调大 `ready_delay` / `switch_delay` |
| `PushPlus 推送被拒绝：code=999 msg=服务端验证错误` | 看同一行末尾的 `data`：常见是「请勿频繁推送相同内容」或「推送频率过快」；等待限制解除，不要连续点击测试。Token 无效通常是 `code=903` |

---

## 风险声明

本插件在 `plugin.json` 中如实声明了以下风险标签：

| 标签 | 对应行为 |
|------|----------|
| `process` | 探测、启动、结束米哈游启动器进程 |
| `automation` | 模拟鼠标点击启动器界面按钮 |
| `ocr` | 用 OCR 解析启动器窗口截图中的文字 |
| `network` | 向企业微信 Webhook 或 PushPlus 发送接口发 HTTP 请求（仅在你配置并启用对应渠道时） |
| `filesystem` | 通过主程序的配置机制读写插件设置 |

本插件**不**涉及游戏账号凭据、不改动任何游戏文件、不读写游戏内存或网络协议。
企业微信 Webhook Key、PushPlus Token 与群组编码保存在一条龙的插件配置 YAML 中。

程序运行期间请勿手动操作鼠标键盘，否则可能干扰点击。

---

## 开发

```shell
# 本地校验（与插件市场 CI 同一份脚本）
python tools/validate_plugin.py --repo . --strict

# 本地测试（不需要安装一条龙）
python tests/test_core.py      # 核心层：匹配语义/坐标换算/企业微信与 PushPlus 推送/图片压缩/OCR 适配
python tests/test_wiring.py    # 用 one_dragon 桩导入插件，校验状态机连线与全部配置绑定
python tests/test_standalone.py  # 独立版：配置、调度、CLI、RapidOCR（不加载 one_dragon）

# 本地打包插件 ZIP
python tools/build_zip.py --repo .

# 构建独立单文件 EXE（需先安装 requirements-standalone.txt）
python tools/build_standalone.py
```

在干净环境中运行测试前，需要先安装测试依赖（一条龙的运行环境通常已经自带）：

```shell
python -m pip install pillow psutil pywin32 requests numpy
```

发版：改 `plugin.json` 的 `version`，`versionCode` 加 1，提交后打 tag 推送：

```shell
git tag v1.8.0
git push origin v1.8.0
```

---

## 许可

MIT。本 Fork 的崩坏3适配改动同样以 MIT 许可发布；原有插件及自动化思路与部分实现来自
[Herrscher-x/miyo-launcher-updater-plugin](https://github.com/Herrscher-x/miyo-launcher-updater-plugin) 与
[March7thAssistant](https://github.com/moesnow/March7thAssistant)（版权归其原作者）。

本项目与米哈游（miHoYo / HoYoverse）、与一条龙官方均无隶属关系。
