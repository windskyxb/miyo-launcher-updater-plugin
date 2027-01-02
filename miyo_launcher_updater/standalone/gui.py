"""独立版的简单 Tk 图形界面：设置、测试推送、运行与停止。"""

from __future__ import annotations

import threading
from pathlib import Path

from .. import const
from ..core import consts
from ..core.launcher_ctrl import detect_launcher_path
from ..core.notify import TargetNotifier
from .cli import STANDALONE_VERSION
from .config import ACTION_LABELS, ACTION_OPTIONS, StandaloneConfig
from .profiles import (
    HYPERGRYPH_ARKNIGHTS,
    HYPERGRYPH_ENDFIELD,
    PROFILE_AZUR_PROMILIA,
    PROFILE_HYPERGRYPH,
    PROFILE_SILVER_PALACE,
    detect_launcher_path_for_profile,
)
from .runner import run_update
from .run_log import LOG_LEVELS, LOG_LEVEL_LABELS, RunLog

AUTO_EXIT_DELAY_SECONDS = 5


def launch_gui(config_path: str | Path | None = None) -> None:
    import tkinter as tk
    from tkinter import messagebox, ttk

    try:
        cfg = StandaloneConfig(config_path)
    except Exception as exc:
        messagebox.showerror(const.APP_NAME, f'读取配置失败：{exc}')
        return

    app_log = RunLog.create(
        level=cfg.log_level,
        retention_days=cfg.log_retention_days,
    )

    root = tk.Tk()
    root.title(f'{const.APP_NAME} · 独立版 {STANDALONE_VERSION}')
    root.geometry('1120x720')
    root.minsize(1040, 620)
    try:
        root.option_add('*Font', ('Microsoft YaHei UI', 10))
        style = ttk.Style(root)
        style.configure('.', font=('Microsoft YaHei UI', 10))
    except Exception:
        pass

    # ------------------------------------------------------------ 变量
    label_to_action = {label: value for value, label in ACTION_LABELS.items()}
    label_to_log_level = {
        LOG_LEVEL_LABELS[level]: level for level in LOG_LEVELS
    }
    action_var = tk.StringVar(value=ACTION_LABELS.get(cfg.action, ACTION_LABELS['update_all']))
    mihoyo_enabled_var = tk.BooleanVar(value=cfg.mihoyo_enabled)
    azur_enabled_var = tk.BooleanVar(value=cfg.azur_promilia_enabled)
    silver_enabled_var = tk.BooleanVar(value=cfg.silver_palace_enabled)
    hypergryph_enabled_var = tk.BooleanVar(value=cfg.hypergryph_enabled)
    game_vars = {game: tk.BooleanVar(value=game in cfg.enabled_games) for game in consts.GAMES}
    launcher_var = tk.StringVar(value=cfg.launcher_path)
    launcher_title_var = tk.StringVar(value=cfg.launcher_title)
    launcher_process_var = tk.StringVar(value=cfg.launcher_process)
    azur_launcher_var = tk.StringVar(value=cfg.azur_promilia_launcher_path)
    silver_launcher_var = tk.StringVar(value=cfg.silver_palace_launcher_path)
    hypergryph_launcher_var = tk.StringVar(value=cfg.hypergryph_launcher_path)
    hg_game_vars = {
        HYPERGRYPH_ARKNIGHTS: tk.BooleanVar(
            value=HYPERGRYPH_ARKNIGHTS in cfg.hypergryph_games
        ),
        HYPERGRYPH_ENDFIELD: tk.BooleanVar(
            value=HYPERGRYPH_ENDFIELD in cfg.hypergryph_games
        ),
    }
    timeout_var = tk.StringVar(value=str(cfg.update_game_timeout_h))
    poll_var = tk.StringVar(value=str(cfg.poll_interval_s))
    ready_var = tk.StringVar(value=str(cfg.ready_delay))
    log_level_var = tk.StringVar(value=LOG_LEVEL_LABELS[cfg.log_level])
    log_retention_var = tk.StringVar(value=str(cfg.log_retention_days))
    bg_var = tk.BooleanVar(value=cfg.background_screenshot)
    auto_exit_var = tk.BooleanVar(value=cfg.auto_exit_after_run)
    pushplus_enabled_var = tk.BooleanVar(value=cfg.pushplus_enabled)
    pushplus_token_var = tk.StringVar(value=cfg.pushplus_token)
    pushplus_topic_var = tk.StringVar(value=cfg.pushplus_topic)
    wechat_enabled_var = tk.BooleanVar(value=cfg.wechat_enabled)
    wechat_key_var = tk.StringVar(value=cfg.wechat_key)
    wechat_url_var = tk.StringVar(value=cfg.wechat_webhook_url)
    notify_start_var = tk.BooleanVar(value=cfg.notify_on_start)
    notify_finish_var = tk.BooleanVar(value=cfg.notify_on_finish)
    notify_error_var = tk.BooleanVar(value=cfg.notify_on_error)
    status_var = tk.StringVar(value='就绪')

    main = ttk.Frame(root, padding=10)
    main.pack(fill='both', expand=True)
    main.columnconfigure(0, weight=0)
    main.columnconfigure(1, weight=1)
    main.rowconfigure(0, weight=1)

    # 左侧配置比窗口高：放进带独立滚动条的 Canvas，避免底部配置被截断。
    left_container = ttk.Frame(main)
    left_container.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
    left_container.rowconfigure(0, weight=1)
    left_container.columnconfigure(0, weight=1)
    left_canvas = tk.Canvas(
        left_container,
        width=540,
        highlightthickness=0,
        borderwidth=0,
        background=root.cget('background'),
        yscrollincrement=24,
    )
    left_scroll = ttk.Scrollbar(
        left_container,
        orient='vertical',
        command=left_canvas.yview,
    )
    left_canvas.configure(yscrollcommand=left_scroll.set)
    left_canvas.grid(row=0, column=0, sticky='nsew')
    left_scroll.grid(row=0, column=1, sticky='ns')

    left = ttk.Frame(left_canvas, padding=(0, 0, 10, 0))
    left_window = left_canvas.create_window((0, 0), window=left, anchor='nw')

    def _sync_left_scrollregion(_event=None) -> None:
        left_canvas.configure(scrollregion=left_canvas.bbox('all'))
        # 让可视宽度至少等于左侧控件的请求宽度，避免长输入框被滚动条裁掉。
        required_width = max(540, left.winfo_reqwidth())
        if int(float(left_canvas.cget('width'))) != required_width:
            left_canvas.configure(width=required_width)

    def _sync_left_width(event) -> None:
        left_canvas.itemconfigure(
            left_window,
            width=max(event.width, left.winfo_reqwidth()),
        )

    left.bind('<Configure>', _sync_left_scrollregion)
    left_canvas.bind('<Configure>', _sync_left_width)

    right = ttk.Frame(main)
    right.grid(row=0, column=1, sticky='nsew')
    right.rowconfigure(0, weight=1)
    right.columnconfigure(0, weight=1)

    # ------------------------------------------------------------ 左侧设置
    row = 0

    def section(text: str):
        nonlocal row
        label = ttk.Label(left, text=text, font=('Microsoft YaHei UI', 10, 'bold'))
        label.grid(row=row, column=0, columnspan=2, sticky='w', pady=(10, 4))
        row += 1

    def add_row(label: str, widget, pad=2):
        nonlocal row
        ttk.Label(left, text=label).grid(row=row, column=0, sticky='w', padx=(0, 8), pady=pad)
        widget.grid(row=row, column=1, sticky='we', pady=pad)
        row += 1

    section('运行')
    action_box = ttk.Combobox(
        left,
        textvariable=action_var,
        values=[ACTION_LABELS[key] for key in ACTION_OPTIONS],
        state='readonly',
        width=34,
    )
    add_row('运行模式', action_box)
    ttk.Checkbutton(
        left,
        text=f'运行结束后自动退出（{AUTO_EXIT_DELAY_SECONDS} 秒倒计时）',
        variable=auto_exit_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(2, 0))
    row += 1
    ttk.Label(
        left,
        text='同时勾选两个启动器时，一次运行依次检查，共用一条汇总通知。',
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(2, 0))
    row += 1

    section('米哈游启动器')
    ttk.Checkbutton(
        left,
        text='同时检查米哈游启动器及下方所选游戏',
        variable=mihoyo_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w')
    row += 1
    launcher_entry = ttk.Entry(left, textvariable=launcher_var, width=36)
    add_row('启动器路径', launcher_entry)

    def auto_detect_mihoyo():
        try:
            path = detect_launcher_path(launcher_process_var.get().strip() or 'HYP')
        except Exception as exc:
            path = None
            append_log(f'自动探测米哈游启动器失败：{exc}')
        if path:
            launcher_var.set(path)
            append_log(f'已自动探测米哈游启动器：{path}')
        else:
            append_log('未自动探测到米哈游启动器，请手动填写 launcher.exe 路径')

    ttk.Button(left, text='自动探测米哈游启动器', command=auto_detect_mihoyo).grid(
        row=row, column=1, sticky='e', pady=(0, 4)
    )
    row += 1
    add_row('窗口标题', ttk.Entry(left, textvariable=launcher_title_var, width=36))
    add_row('进程名', ttk.Entry(left, textvariable=launcher_process_var, width=36))
    games_label = ttk.Label(left, text='参与的游戏')
    games_label.grid(row=row, column=0, sticky='nw', padx=(0, 8))
    games_frame = ttk.Frame(left)
    games_frame.grid(row=row, column=1, sticky='w')
    for index, (game, meta) in enumerate(consts.GAMES.items()):
        ttk.Checkbutton(
            games_frame,
            text=meta['full_name'],
            variable=game_vars[game],
        ).grid(row=index // 2, column=index % 2, sticky='w', padx=(0, 12))
    row += 1

    section('蓝色星原启动器')
    ttk.Checkbutton(
        left,
        text='同时检查蓝色星原：旅谣更新',
        variable=azur_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w')
    row += 1
    add_row('启动器路径', ttk.Entry(left, textvariable=azur_launcher_var, width=36))

    def auto_detect_azur():
        try:
            path = detect_launcher_path_for_profile(PROFILE_AZUR_PROMILIA)
        except Exception as exc:
            path = None
            append_log(f'自动探测蓝色星原启动器失败：{exc}')
        if path:
            azur_launcher_var.set(path)
            append_log(f'已自动探测蓝色星原启动器：{path}')
        else:
            append_log('未自动探测到蓝色星原启动器，请手动填写 launcher.exe 路径')

    ttk.Button(left, text='自动探测蓝色星原启动器', command=auto_detect_azur).grid(
        row=row, column=1, sticky='e', pady=(0, 4)
    )
    row += 1
    ttk.Label(
        left,
        text='窗口：蓝色星原：旅谣　进程：launcher.exe　不使用 --game',
        foreground='#666666',
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, 2))
    row += 1

    section('白银之城启动器')
    ttk.Checkbutton(
        left,
        text='同时检查白银之城更新',
        variable=silver_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w')
    row += 1
    add_row('启动器路径', ttk.Entry(left, textvariable=silver_launcher_var, width=36))

    def auto_detect_silver():
        try:
            path = detect_launcher_path_for_profile(PROFILE_SILVER_PALACE)
        except Exception as exc:
            path = None
            append_log(f'自动探测白银之城启动器失败：{exc}')
        if path:
            silver_launcher_var.set(path)
            append_log(f'已自动探测白银之城启动器：{path}')
        else:
            append_log('未自动探测到白银之城启动器，请手动填写 Launcher.exe 路径')

    ttk.Button(left, text='自动探测白银之城启动器', command=auto_detect_silver).grid(
        row=row, column=1, sticky='e', pady=(0, 4)
    )
    row += 1
    ttk.Label(
        left,
        text='窗口：白银之城　进程：SilverPalaceLauncherCN.exe',
        foreground='#666666',
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, 2))
    row += 1

    section('鹰角启动器')
    ttk.Checkbutton(
        left,
        text='同时检查鹰角启动器更新',
        variable=hypergryph_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w')
    row += 1
    add_row(
        '启动器路径',
        ttk.Entry(left, textvariable=hypergryph_launcher_var, width=36),
    )

    def auto_detect_hypergryph():
        try:
            path = detect_launcher_path_for_profile(PROFILE_HYPERGRYPH)
        except Exception as exc:
            path = None
            append_log(f'自动探测鹰角启动器失败：{exc}')
        if path:
            hypergryph_launcher_var.set(path)
            append_log(f'已自动探测鹰角启动器：{path}')
        else:
            append_log('未自动探测到鹰角启动器，请手动填写 Launcher.exe 路径')

    ttk.Button(
        left, text='自动探测鹰角启动器', command=auto_detect_hypergryph
    ).grid(row=row, column=1, sticky='e', pady=(0, 4))
    row += 1
    ttk.Label(
        left,
        text='窗口：鹰角启动器　进程：Games.exe',
        foreground='#666666',
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, 2))
    row += 1
    ttk.Label(left, text='游戏（同一进程依次切换）').grid(
        row=row, column=0, sticky='nw', padx=(0, 8)
    )
    hg_games_frame = ttk.Frame(left)
    hg_games_frame.grid(row=row, column=1, sticky='w')
    ttk.Checkbutton(
        hg_games_frame,
        text='明日方舟',
        variable=hg_game_vars[HYPERGRYPH_ARKNIGHTS],
    ).pack(side='left', padx=(0, 14))
    ttk.Checkbutton(
        hg_games_frame,
        text='终末地',
        variable=hg_game_vars[HYPERGRYPH_ENDFIELD],
    ).pack(side='left')
    row += 1

    section('等待与界面')
    add_row('更新超时（小时）', ttk.Entry(left, textvariable=timeout_var, width=16))
    add_row('轮询间隔（秒）', ttk.Entry(left, textvariable=poll_var, width=16))
    add_row('启动缓冲（秒）', ttk.Entry(left, textvariable=ready_var, width=16))
    ttk.Checkbutton(
        left,
        text='PrintWindow 后台截图（蓝色星原固定前台截图）',
        variable=bg_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=2)
    row += 1

    section('日志')
    add_row(
        '日志等级',
        ttk.Combobox(
            left,
            textvariable=log_level_var,
            values=[LOG_LEVEL_LABELS[level] for level in LOG_LEVELS],
            state='readonly',
            width=32,
        ),
    )
    add_row(
        '保留天数',
        ttk.Spinbox(
            left,
            from_=1,
            to=3650,
            textvariable=log_retention_var,
            width=8,
        ),
    )
    ttk.Label(
        left,
        text='日志写入 EXE 同目录，文件名按启动时间生成',
        foreground='#666666',
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, 2))
    row += 1

    section('通知（每轮合并为一条纯文字汇总）')
    ttk.Checkbutton(
        left,
        text='启用 PushPlus（优先渠道）',
        variable=pushplus_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w')
    row += 1
    add_row('PushPlus Token', ttk.Entry(left, textvariable=pushplus_token_var, show='*', width=36))
    add_row('群组编码（可选）', ttk.Entry(left, textvariable=pushplus_topic_var, width=36))
    ttk.Checkbutton(
        left,
        text='启用企业微信（备用渠道）',
        variable=wechat_enabled_var,
    ).grid(row=row, column=0, columnspan=2, sticky='w', pady=(4, 0))
    row += 1
    add_row('企业微信 Key', ttk.Entry(left, textvariable=wechat_key_var, show='*', width=36))
    add_row('企业微信 Webhook', ttk.Entry(left, textvariable=wechat_url_var, width=36))
    ttk.Label(left, text='推送时机（决定哪些状态计入汇总）').grid(
        row=row, column=0, columnspan=2, sticky='w', pady=(4, 0)
    )
    row += 1
    timing = ttk.Frame(left)
    timing.grid(row=row, column=0, columnspan=2, sticky='w')
    ttk.Checkbutton(timing, text='开始下载', variable=notify_start_var).pack(side='left')
    ttk.Checkbutton(timing, text='完成', variable=notify_finish_var).pack(side='left', padx=10)
    ttk.Checkbutton(timing, text='出错', variable=notify_error_var).pack(side='left')
    row += 1

    def _on_left_mousewheel(event):
        if event.delta:
            steps = -int(event.delta / 120)
            left_canvas.yview_scroll(steps if steps else (-1 if event.delta > 0 else 1), 'units')
        return 'break'

    def _bind_left_mousewheel(widget) -> None:
        widget.bind('<MouseWheel>', _on_left_mousewheel, add='+')
        for child in widget.winfo_children():
            _bind_left_mousewheel(child)

    _bind_left_mousewheel(left)
    left_canvas.yview_moveto(0.0)

    # ------------------------------------------------------------ 右侧日志与按钮
    log_box = tk.Text(right, wrap='word', state='disabled', font=('Microsoft YaHei UI', 9))
    log_box.grid(row=0, column=0, sticky='nsew')
    scroll = ttk.Scrollbar(right, orient='vertical', command=log_box.yview)
    scroll.grid(row=0, column=1, sticky='ns')
    log_box.configure(yscrollcommand=scroll.set)

    buttons = ttk.Frame(right, padding=(0, 8, 0, 0))
    buttons.grid(row=1, column=0, columnspan=2, sticky='ew')
    save_btn = ttk.Button(buttons, text='保存设置')
    test_btn = ttk.Button(buttons, text='测试推送（1 条）')
    run_btn = ttk.Button(buttons, text='开始更新')
    stop_btn = ttk.Button(buttons, text='停止', state='disabled')
    save_btn.pack(side='left')
    test_btn.pack(side='left', padx=8)
    run_btn.pack(side='left')
    stop_btn.pack(side='left', padx=8)
    ttk.Label(buttons, textvariable=status_var).pack(side='right')

    ttk.Label(
        main,
        text=f'配置文件：{cfg.file_path}',
        foreground='#666666',
    ).grid(row=1, column=0, columnspan=2, sticky='w', pady=(8, 0))

    stop_event = threading.Event()
    busy = False

    def append_log(message: str) -> None:
        # 日志等级同时过滤文件与界面实时日志。
        if not app_log(message):
            return

        def _do():
            try:
                log_box.configure(state='normal')
                log_box.insert('end', str(message).rstrip() + '\n')
                log_box.see('end')
                log_box.configure(state='disabled')
            except tk.TclError:
                pass

        try:
            root.after(0, _do)
        except tk.TclError:
            pass

    def set_busy(value: bool) -> None:
        nonlocal busy
        busy = value
        state = 'disabled' if value else 'normal'
        save_btn.configure(state=state)
        test_btn.configure(state=state)
        run_btn.configure(state=state)
        stop_btn.configure(state='normal' if value else 'disabled')
        status_var.set('运行中…' if value else '就绪')

    def save_config(show_error: bool = True) -> bool:
        try:
            timeout = max(0.1, float(timeout_var.get()))
            poll = max(5.0, float(poll_var.get()))
            ready = max(0.0, float(ready_var.get()))
            retention_days = int(str(log_retention_var.get()).strip())
            if not 1 <= retention_days <= 3650:
                raise ValueError
        except ValueError:
            if show_error:
                messagebox.showerror(
                    const.APP_NAME,
                    '超时/间隔/缓冲时间必须是数字，日志保留天数必须是 1~3650 的整数',
                )
            return False
        values = {
            'mihoyo_enabled': bool(mihoyo_enabled_var.get()),
            'azur_promilia_enabled': bool(azur_enabled_var.get()),
            'silver_palace_enabled': bool(silver_enabled_var.get()),
            'hypergryph_enabled': bool(hypergryph_enabled_var.get()),
            'action': label_to_action.get(action_var.get(), 'update_all'),
            'enabled_games': [g for g in consts.GAMES if game_vars[g].get()],
            'launcher_path': launcher_var.get().strip(),
            'launcher_title': launcher_title_var.get().strip() or '米哈游启动器',
            'launcher_process': launcher_process_var.get().strip() or 'HYP',
            'azur_promilia_launcher_path': azur_launcher_var.get().strip(),
            'silver_palace_launcher_path': silver_launcher_var.get().strip(),
            'hypergryph_launcher_path': hypergryph_launcher_var.get().strip(),
            'hypergryph_games': [
                game
                for game, variable in hg_game_vars.items()
                if variable.get()
            ],
            # 多个启动器共用超时、推送等设置；各启动器按钮文案由 profile 映射。
            'update_game_timeout_h': timeout,
            'poll_interval_s': poll,
            'ready_delay': ready,
            'background_screenshot': bool(bg_var.get()),
            'auto_exit_after_run': bool(auto_exit_var.get()),
            'log_level': label_to_log_level.get(log_level_var.get(), 'INFO'),
            'log_retention_days': retention_days,
            'pushplus_enabled': bool(pushplus_enabled_var.get()),
            'pushplus_token': pushplus_token_var.get().strip(),
            'pushplus_topic': pushplus_topic_var.get().strip(),
            'wechat_enabled': bool(wechat_enabled_var.get()),
            'wechat_key': wechat_key_var.get().strip(),
            'wechat_webhook_url': wechat_url_var.get().strip(),
            'notify_on_start': bool(notify_start_var.get()),
            'notify_on_finish': bool(notify_finish_var.get()),
            'notify_on_error': bool(notify_error_var.get()),
        }
        for key, value in values.items():
            cfg.update(key, value, save=False)
        try:
            cfg.save()
        except Exception as exc:
            if show_error:
                messagebox.showerror(const.APP_NAME, f'保存配置失败：{exc}')
            append_log(f'保存配置失败：{exc}')
            return False
        append_log(f'设置已保存：{cfg.file_path}')
        # 保存后立即应用新等级，并按新保留天数清理旧日志。
        app_log.set_level(cfg.log_level)
        app_log.retention_days = cfg.log_retention_days
        removed_logs = app_log.purge()
        if removed_logs:
            app_log.info(f'已清理 {len(removed_logs)} 个超过保留天数的日志文件')
        return True

    def test_worker() -> None:
        try:
            result = TargetNotifier(cfg, append_log).test_once()
            if result is None:
                append_log('测试推送：还没有配置可用的 PushPlus 或企业微信')
            else:
                label, passed = result
                append_log(f'测试推送：{label}{"✅" if passed else "❌"}')
        except Exception as exc:
            append_log(f'测试推送异常：{exc}')
        finally:
            root.after(0, lambda: set_busy(False))

    def test_push() -> None:
        if busy or not save_config():
            return
        set_busy(True)
        threading.Thread(target=test_worker, daemon=True).start()

    def finish_run_ui() -> None:
        """更新任务结束后的界面收尾；可选倒计时自动退出。"""
        if not auto_exit_var.get():
            set_busy(False)
            return

        stop_btn.configure(state='disabled')
        append_log(
            f'运行结束，将在 {AUTO_EXIT_DELAY_SECONDS} 秒后自动退出'
            '（关闭窗口可立即退出）'
        )

        def tick(remaining: int) -> None:
            try:
                if not root.winfo_exists():
                    return
            except tk.TclError:
                return
            if remaining <= 0:
                append_log('自动退出程序')
                on_close()
                return
            status_var.set(f'运行结束，{remaining} 秒后自动退出')
            try:
                root.after(1000, lambda: tick(remaining - 1))
            except tk.TclError:
                pass

        status_var.set(f'运行结束，{AUTO_EXIT_DELAY_SECONDS} 秒后自动退出')
        try:
            root.after(1000, lambda: tick(AUTO_EXIT_DELAY_SECONDS - 1))
        except tk.TclError:
            pass

    def run_worker() -> None:
        try:
            result = run_update(cfg, log=append_log, should_stop=stop_event.is_set)
            append_log('本次运行成功' if result.success else '本次运行未成功')
        except Exception as exc:
            append_log(f'运行异常：{exc}')
        finally:
            try:
                root.after(0, finish_run_ui)
            except tk.TclError:
                pass

    def start_run() -> None:
        if busy or not save_config():
            return
        stop_event.clear()
        set_busy(True)
        threading.Thread(target=run_worker, daemon=True).start()

    def stop_run() -> None:
        stop_event.set()
        status_var.set('正在停止…')
        append_log('收到停止请求，正在停止…')

    def on_close() -> None:
        stop_event.set()
        app_log.close()
        root.destroy()

    save_btn.configure(command=save_config)
    test_btn.configure(command=test_push)
    run_btn.configure(command=start_run)
    stop_btn.configure(command=stop_run)
    root.protocol('WM_DELETE_WINDOW', on_close)

    append_log(f'{const.APP_NAME} 独立版 {STANDALONE_VERSION}')
    append_log(f'日志文件：{app_log.path}')
    if app_log.open_error is not None:
        messagebox.showwarning(
            const.APP_NAME,
            f'日志文件创建或写入失败：\n{app_log.path}\n{app_log.open_error}',
        )
    append_log('独立运行；更新时无需先打开游戏。')
    append_log('点击「测试推送」只发送一条；正式通知在运行结束时合并为一条纯文字汇总。')
    if not cfg.launcher_path:
        append_log('尚未找到启动器，请确认路径或点击「自动探测启动器」。')
    root.mainloop()
    app_log.close()
