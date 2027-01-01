"""独立运行版的更新编排。

直接复用与一条龙插件相同的窗口自动化、启动器会话、通知器，但不需要
``one_dragon`` 上下文或 Qt。通知仍沿用「本轮暂存，结束合并为一条纯文字汇总」。
"""

from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from .. import const
from ..core import consts
from ..core.consts import Action, LauncherUpdateOutcome, UpdateOutcome
from ..core.flows import (
    GameUpdateFlow,
    LauncherSelfUpdateFlow,
    LauncherSession,
    PreDownloadFlow,
    sleep_with_stop,
)
from ..core.notify import TargetNotifier
from .profiles import AZUR_GAME_NAME, AZUR_TARGET, PROFILE_AZUR_PROMILIA, get_profile


def _console_log(message: str) -> None:
    stamp = datetime.now().strftime('%H:%M:%S')
    print(f'[{stamp}] {message}', flush=True)


@dataclass
class UpdateRunResult:
    """一次独立运行的汇总，供 CLI 返回码和图形界面状态使用。"""

    success: bool
    aborted: bool
    results: list[dict] = field(default_factory=list)


def _outcome_status(outcome: UpdateOutcome) -> str:
    if outcome is UpdateOutcome.COMPLETED:
        return 'success'
    if outcome is UpdateOutcome.NO_UPDATE:
        return 'no_update'
    if outcome is UpdateOutcome.CANCELLED:
        return 'skipped'
    return 'failed'


def run_update(
    cfg,
    ocr_func=None,
    log: Optional[Callable[[str], None]] = None,
    should_stop: Optional[Callable[[], bool]] = None,
) -> UpdateRunResult:
    """按 ``cfg.action`` 执行一次独立更新，返回汇总结果。"""
    log = log or _console_log
    should_stop = should_stop or (lambda: False)
    if ocr_func is None:
        from .ocr import RapidOcrFunc

        ocr_func = RapidOcrFunc(log)

    results: list[dict] = []
    notifier = TargetNotifier(cfg, log)
    notifier.reset()
    session = LauncherSession(cfg, log, ocr_func, should_stop)
    action = Action(cfg.action)
    profile = get_profile(getattr(cfg, 'launcher_type', 'mihoyo'))
    is_azur = profile.key == PROFILE_AZUR_PROMILIA
    launcher_name = AZUR_GAME_NAME if is_azur else '米哈游启动器'
    launcher_target = AZUR_TARGET if is_azur else consts.TARGET_LAUNCHER
    if action is Action.UPDATE_LAUNCHER:
        games = []
    elif is_azur:
        games = [AZUR_TARGET]
    else:
        games = cfg.enabled_games
    want_launcher = action in (Action.UPDATE_ALL, Action.UPDATE_LAUNCHER)
    want_predownload = action in (Action.UPDATE_ALL, Action.PRE_DOWNLOAD)
    want_update = action in (Action.UPDATE_ALL, Action.UPDATE_GAME)
    keep_launcher_open = False
    stop_after_launcher = False
    aborted = False
    unexpected_error = False

    def record(title: str, status: str, message: str) -> None:
        results.append({'title': title, 'status': status, 'message': message})

    def launcher_detail(outcome: LauncherUpdateOutcome) -> str:
        if not is_azur:
            return outcome.detail
        return {
            LauncherUpdateOutcome.ALREADY_LATEST: f'{launcher_name}启动器已是最新版本',
            LauncherUpdateOutcome.POSTPONED: f'{launcher_name}启动器有更新，已按「稍后更新」跳过',
            LauncherUpdateOutcome.UPDATED: f'{launcher_name}启动器已更新完成',
            LauncherUpdateOutcome.FAILED: '启动器更新失败或超时',
        }[outcome]

    def game_label(game: str) -> str:
        return AZUR_GAME_NAME if is_azur else consts.GAMES[game]['name']

    def log_summary() -> None:
        log('-' * 20 + ' 执行汇总 ' + '-' * 20)
        if not results:
            log('  本轮没有任何动作')
            return
        for item in results:
            log(f'  {item["title"]}：{item["message"]}')
        log(
            f'  成功 {sum(i["status"] == "success" for i in results)} 项，'
            f'未发现更新 {sum(i["status"] == "no_update" for i in results)} 项，'
            f'失败/跳过 {sum(i["status"] in ("failed", "skipped") for i in results)} 项'
        )

    try:
        log('=' * 18 + f' {const.APP_NAME} · 独立版 ' + '=' * 18)
        log(f'运行模式：{action.label}')
        log(f'配置文件：{getattr(cfg, "file_path", "(内存配置)")}')
        log(f'启动器路径：{cfg.launcher_path or "(未找到)"}')
        log(f'启用游戏：{"、".join(game_label(g) for g in games) or "(无)"}')

        if not cfg.launcher_path:
            message = f'未找到{launcher_name}启动器路径，请在配置文件或界面里指定 launcher.exe'
            log(f'错误：{message}')
            record('开始', 'failed', message)
        elif not want_launcher and not games:
            message = '没有启用任何游戏'
            log(f'错误：{message}')
            record('开始', 'failed', message)
        else:
            # ------------------------------------------------ 启动器自身更新
            if want_launcher:
                log(f'步骤 1：更新{launcher_name}启动器自身')
                if not session.open(None):
                    message = f'无法启动{launcher_name}启动器'
                    record('更新启动器', 'failed', message)
                    stop_after_launcher = True
                    notifier.notify(
                        launcher_target,
                        f'{launcher_name}启动器更新失败',
                        message,
                        kind='error',
                    )
                else:
                    flow = LauncherSelfUpdateFlow(
                        cfg=cfg,
                        auto=session.auto,
                        log=log,
                        prefer_update=True,
                        should_stop=should_stop,
                    )
                    outcome = flow.start()
                    if outcome is None:
                        notifier.notify(
                            launcher_target,
                            f'检测到{launcher_name}启动器可更新，已开始下载',
                            kind='start',
                        )
                        while outcome is None:
                            if not sleep_with_stop(cfg.poll_interval_s, should_stop):
                                log('收到停止请求，结束等待启动器更新')
                                outcome = LauncherUpdateOutcome.FAILED
                                break
                            outcome = flow.poll()
                    detail = launcher_detail(outcome) if outcome else '未执行'
                    log(f'启动器自身更新结果：{detail}')
                    session.close()
                    if outcome is LauncherUpdateOutcome.UPDATED:
                        record('更新启动器', 'success', detail)
                        notifier.notify(
                            launcher_target,
                            f'{launcher_name}启动器：{detail}',
                            kind='finish',
                        )
                    elif outcome is LauncherUpdateOutcome.POSTPONED:
                        record('更新启动器', 'failed', detail)
                        notifier.notify(
                            launcher_target,
                            f'{launcher_name}启动器：{detail}',
                            kind='finish',
                        )
                    elif outcome is LauncherUpdateOutcome.ALREADY_LATEST:
                        record('更新启动器', 'no_update', detail)
                    else:
                        record('更新启动器', 'failed', detail)
                        notifier.notify(
                            launcher_target,
                            f'{launcher_name}启动器更新失败',
                            '启动器自身更新超时或被中断',
                            kind='error',
                        )
                        # 与插件状态机一致：启动器更新失败后不再继续游戏步骤
                        log('启动器更新失败，结束本次运行')
                        stop_after_launcher = True

            # ---------------------------------------------------- 逐个游戏
            if not stop_after_launcher:
                for game in games:
                    if should_stop():
                        aborted = True
                        log('收到停止请求，结束游戏处理')
                        break
                    game_name = game_label(game)
                    log(f'【{game_name}】打开启动器会话')
                    launch_arg = None if is_azur else game
                    if not session.open(launch_arg):
                        if should_stop():
                            aborted = True
                            break
                        message = f'无法启动{launcher_name}启动器'
                        record(f'{game_name} 启动器', 'failed', message)
                        notifier.notify(
                            game, f'{game_name} 失败', message, kind='error'
                        )
                        continue
                    session.wait_ui_ready()
                    # 游戏流程中若出现启动器自身更新提示，沿用「稍后」策略
                    LauncherSelfUpdateFlow(
                        cfg=cfg,
                        auto=session.auto,
                        log=log,
                        prefer_update=False,
                        should_stop=should_stop,
                    ).start()

                    pre_outcome: Optional[UpdateOutcome] = None
                    upd_outcome: Optional[UpdateOutcome] = None

                    if want_predownload:
                        log(f'【{game_name}】检测预下载')
                        pre_outcome = PreDownloadFlow(
                            cfg=cfg,
                            auto=session.auto,
                            log=log,
                            should_stop=should_stop,
                        ).run()
                        log(
                            f'【{game_name}】预下载：'
                            f'{pre_outcome.message(Action.PRE_DOWNLOAD)}'
                        )
                        if pre_outcome is UpdateOutcome.COMPLETED:
                            keep_launcher_open = True
                            notifier.notify(
                                game,
                                f'检测到{game_name}可预下载，已开始下载',
                                kind='start',
                            )
                        elif pre_outcome is UpdateOutcome.CANCELLED:
                            aborted = True
                            record(
                                f'{game_name} 预下载',
                                'skipped',
                                pre_outcome.message(Action.PRE_DOWNLOAD),
                            )
                            break

                    if want_update:
                        log(f'【{game_name}】检测更新游戏')
                        update_flow = GameUpdateFlow(
                            cfg=cfg,
                            auto=session.auto,
                            log=log,
                            should_stop=should_stop,
                        )
                        upd_outcome = update_flow.start()
                        if upd_outcome is None:
                            notifier.notify(
                                game,
                                f'检测到{game_name}可更新，已开始下载',
                                kind='start',
                            )
                            while upd_outcome is None:
                                if not sleep_with_stop(cfg.poll_interval_s, should_stop):
                                    upd_outcome = UpdateOutcome.CANCELLED
                                    break
                                upd_outcome = update_flow.poll()
                        log(
                            f'【{game_name}】更新：'
                            f'{upd_outcome.message(Action.UPDATE_GAME, cfg.update_game_timeout_h)}'
                        )

                    # ------------------------------------------ 本游戏收尾
                    if pre_outcome is not None:
                        record(
                            f'{game_name} 预下载',
                            _outcome_status(pre_outcome),
                            pre_outcome.message(Action.PRE_DOWNLOAD),
                        )
                        if pre_outcome is UpdateOutcome.FAILED:
                            notifier.notify(
                                game,
                                f'{game_name} 预下载未开始',
                                '未找到「确认下载」按钮',
                                kind='error',
                            )
                    if upd_outcome is not None:
                        record(
                            f'{game_name} 更新游戏',
                            _outcome_status(upd_outcome),
                            upd_outcome.message(
                                Action.UPDATE_GAME, cfg.update_game_timeout_h
                            ),
                        )
                        if upd_outcome is UpdateOutcome.COMPLETED:
                            notifier.notify(
                                game,
                                f'{game_name} 更新游戏 完成',
                                kind='finish',
                            )
                        elif upd_outcome is UpdateOutcome.TIMEOUT:
                            notifier.notify(
                                game,
                                f'{game_name} 更新游戏 超时',
                                f'已等待 {cfg.update_game_timeout_h:.1f} 小时仍未完成',
                                kind='error',
                            )
                        elif upd_outcome is UpdateOutcome.CANCELLED:
                            aborted = True
                            break
    except KeyboardInterrupt:
        aborted = True
        log('收到停止请求（Ctrl+C），结束本次运行')
    except Exception as exc:
        unexpected_error = True
        log(f'运行异常：{exc}')
        log(traceback.format_exc())
        record('运行异常', 'failed', str(exc))
        try:
            notifier.notify(
                launcher_target,
                f'{const.APP_NAME} 运行异常',
                str(exc),
                kind='error',
            )
        except Exception:
            pass
    finally:
        if not keep_launcher_open:
            try:
                session.close()
            except Exception:
                pass
        try:
            notifier.flush()
        except Exception as exc:
            log(f'发送运行汇总失败：{exc}')
        log_summary()

    failed = any(item['status'] == 'failed' for item in results)
    success = not failed and not aborted and not unexpected_error
    return UpdateRunResult(success=success, aborted=aborted, results=results)
