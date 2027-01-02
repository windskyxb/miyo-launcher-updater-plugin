"""独立运行版的更新编排。

直接复用与一条龙插件相同的窗口自动化、启动器会话、通知器，但不需要
``one_dragon`` 上下文或 Qt。一次运行可以同时处理米哈游启动器和
蓝色星原启动器，所有结果进入同一份汇总，通知仍然只在结束时发送一条。
"""

from __future__ import annotations

import traceback
import time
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
from .profiles import (
    PROFILE_MIHOYO,
    ProfileConfig,
    get_profile,
    profile_display_name,
    profile_target,
)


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


class _ProfileRunner:
    """一次运行中的一个启动器组。"""

    def __init__(
        self,
        base_cfg,
        profile_key: str,
        action: Action,
        ocr_func,
        log: Callable[[str], None],
        should_stop: Callable[[], bool],
        notifier,
        record,
    ) -> None:
        self.base_cfg = base_cfg
        self.profile_key = profile_key
        self.profile = get_profile(profile_key)
        self.cfg = ProfileConfig(base_cfg, profile_key)
        self.action = action
        self.log = log
        self.should_stop = should_stop
        self.notifier = notifier
        self.record = record

        self.is_mihoyo = self.profile_key == PROFILE_MIHOYO
        self.launcher_name = profile_display_name(self.profile_key)
        self.launcher_target = profile_target(self.profile_key)
        self.launcher_record_title = (
            '更新启动器' if self.is_mihoyo else f'{self.launcher_name}启动器'
        )
        if action is Action.UPDATE_LAUNCHER:
            self.games: list[str] = []
        elif self.profile.switch_games:
            self.games = [game.key for game in self.cfg.selected_switch_games]
        elif not self.profile.needs_game_arg:
            self.games = [self.launcher_target]
        else:
            self.games = base_cfg.enabled_games

        self.want_launcher = action in (Action.UPDATE_ALL, Action.UPDATE_LAUNCHER)
        self.want_predownload = (
            action in (Action.UPDATE_ALL, Action.PRE_DOWNLOAD)
            and self.profile.supports_predownload
        )
        self.want_update = action in (Action.UPDATE_ALL, Action.UPDATE_GAME)
        self.session = LauncherSession(self.cfg, log, ocr_func, should_stop)
        self.keep_launcher_open = False
        self.aborted = False
        self.unexpected_error = False
        self.stop_after_launcher = False

    def game_label(self, game: str) -> str:
        if self.profile.switch_games:
            return self.cfg.game_name(game)
        if self.profile.needs_game_arg:
            return consts.GAMES[game]['name']
        return self.launcher_name

    def _switch_to_game(self, game: str) -> bool:
        """在同一鹰角启动器进程里点击侧边栏图标，并确认页面已切换。"""
        option = next(
            (item for item in self.profile.switch_games if item.key == game), None
        )
        if option is None:
            self.log(f'未知的鹰角启动器游戏：{game}')
            return False
        if not self.session.auto.click_relative(option.x_ratio, option.y_ratio):
            self.log(f'点击「{option.name}」侧边栏图标失败')
            return False
        # 等页面过渡与封面加载；后续再轮询目标游戏的标识文字。
        if not sleep_with_stop(max(0.8, self.cfg.switch_delay), self.should_stop):
            return False
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if self.should_stop():
                return False
            hits = self.session.auto.poll_texts((option.marker,))
            if option.marker in hits:
                self.log(f'已切换到「{option.name}」')
                return True
            if not sleep_with_stop(1.0, self.should_stop):
                return False
        self.log(f'切换到「{option.name}」超时（未识别到页面标识）')
        return False

    def launcher_detail(self, outcome: LauncherUpdateOutcome) -> str:
        if self.is_mihoyo:
            return outcome.detail
        return {
            LauncherUpdateOutcome.ALREADY_LATEST: f'{self.launcher_name}启动器已是最新版本',
            LauncherUpdateOutcome.POSTPONED: (
                f'{self.launcher_name}启动器有更新，已按'
                f'「{self.cfg.button("launcher_later")}」跳过'
            ),
            LauncherUpdateOutcome.UPDATED: f'{self.launcher_name}启动器已更新完成',
            LauncherUpdateOutcome.FAILED: '启动器更新失败或超时',
        }[outcome]

    def run(self) -> None:
        try:
            self._run()
        except KeyboardInterrupt:
            self.aborted = True
            self.log('收到停止请求（Ctrl+C），结束本次运行')
        except Exception as exc:
            self.unexpected_error = True
            self.log(f'{self.launcher_name}运行异常：{exc}')
            self.log(traceback.format_exc())
            self.record(f'{self.launcher_name}运行异常', 'failed', str(exc))
            try:
                self.notifier.notify(
                    self.launcher_target,
                    f'{const.APP_NAME} 运行异常',
                    str(exc),
                    kind='error',
                )
            except Exception:
                pass
        finally:
            if not self.keep_launcher_open:
                try:
                    self.session.close()
                except Exception:
                    pass

    def _run(self) -> None:
        cfg = self.cfg
        log = self.log
        notifier = self.notifier
        record = self.record
        action = self.action

        log('-' * 18 + f' 启动器组：{self.launcher_name} ' + '-' * 18)
        log(f'{self.launcher_name}路径：{cfg.launcher_path or "(未找到)"}')
        log(f'启用游戏：{"、".join(self.game_label(g) for g in self.games) or "(无)"}')

        if not cfg.launcher_path:
            message = f'未找到{self.launcher_name}启动器路径，请在配置文件或界面里指定 launcher.exe'
            log(f'错误：{message}')
            record(self.launcher_record_title, 'failed', message)
            return
        if not self.want_launcher and not self.games:
            message = '没有启用任何游戏'
            log(f'错误：{message}')
            record(self.launcher_name, 'failed', message)
            return
        if not self.profile.supports_predownload and action in (
            Action.UPDATE_ALL,
            Action.PRE_DOWNLOAD,
        ):
            message = f'{self.launcher_name}启动器的预下载入口是纯图标圆钮，当前暂未适配自动预下载'
            log(f'{message}；继续更新检查' if action is Action.UPDATE_ALL else message)
            if action is Action.PRE_DOWNLOAD:
                record(f'{self.launcher_name} 预下载', 'skipped', message)
                return

        # ------------------------------------------------ 启动器自身更新
        if self.want_launcher:
            log(f'步骤 1：更新{self.launcher_name}启动器自身')
            if not self.session.open(None):
                message = f'无法启动{self.launcher_name}启动器'
                record(self.launcher_record_title, 'failed', message)
                self.stop_after_launcher = True
                notifier.notify(
                    self.launcher_target,
                    f'{self.launcher_name}启动器更新失败',
                    message,
                    kind='error',
                )
            else:
                flow = LauncherSelfUpdateFlow(
                    cfg=cfg,
                    auto=self.session.auto,
                    log=log,
                    prefer_update=True,
                    should_stop=self.should_stop,
                )
                outcome = flow.start()
                if outcome is None:
                    notifier.notify(
                        self.launcher_target,
                        f'检测到{self.launcher_name}启动器可更新，已开始下载',
                        kind='start',
                    )
                    while outcome is None:
                        if not sleep_with_stop(cfg.poll_interval_s, self.should_stop):
                            log('收到停止请求，结束等待启动器更新')
                            outcome = LauncherUpdateOutcome.FAILED
                            break
                        outcome = flow.poll()
                detail = self.launcher_detail(outcome) if outcome else '未执行'
                log(f'启动器自身更新结果：{detail}')
                self.session.close()
                if outcome is LauncherUpdateOutcome.UPDATED:
                    record(self.launcher_record_title, 'success', detail)
                    notifier.notify(
                        self.launcher_target,
                        f'{self.launcher_name}启动器：{detail}',
                        kind='finish',
                    )
                elif outcome is LauncherUpdateOutcome.POSTPONED:
                    record(self.launcher_record_title, 'failed', detail)
                    notifier.notify(
                        self.launcher_target,
                        f'{self.launcher_name}启动器：{detail}',
                        kind='finish',
                    )
                elif outcome is LauncherUpdateOutcome.ALREADY_LATEST:
                    record(self.launcher_record_title, 'no_update', detail)
                else:
                    record(self.launcher_record_title, 'failed', detail)
                    notifier.notify(
                        self.launcher_target,
                        f'{self.launcher_name}启动器更新失败',
                        '启动器自身更新超时或被中断',
                        kind='error',
                    )
                    # 与插件状态机一致：启动器更新失败后跳过本组的游戏步骤，
                    # 但不影响另一个启动器组继续执行。
                    log('启动器更新失败，跳过本启动器组的游戏步骤')
                    self.stop_after_launcher = True

        if self.stop_after_launcher:
            return

        # ---------------------------------------------------- 逐个游戏
        opened_for_switch_group = False
        for game in self.games:
            if self.should_stop():
                self.aborted = True
                log('收到停止请求，结束游戏处理')
                break
            game_name = self.game_label(game)
            if self.profile.switch_games:
                # 鹰角启动器：只启动一次，在同一个进程里点侧边栏依次切换游戏。
                if not opened_for_switch_group:
                    log(f'【{self.launcher_name}】打开启动器会话（同一进程依次检查）')
                    if not self.session.open(None):
                        if self.should_stop():
                            self.aborted = True
                            break
                        message = f'无法启动{self.launcher_name}'
                        record(f'{self.launcher_name} 启动器', 'failed', message)
                        notifier.notify(
                            self.launcher_target,
                            f'{self.launcher_name} 启动失败',
                            message,
                            kind='error',
                        )
                        return
                    self.session.wait_ui_ready()
                    LauncherSelfUpdateFlow(
                        cfg=cfg,
                        auto=self.session.auto,
                        log=log,
                        prefer_update=False,
                        should_stop=self.should_stop,
                    ).start()
                    opened_for_switch_group = True
                if not self._switch_to_game(game):
                    if self.should_stop():
                        self.aborted = True
                        break
                    message = f'无法切换到「{game_name}」'
                    record(f'{game_name} 切换', 'failed', message)
                    notifier.notify(game, f'{game_name} 切换失败', message, kind='error')
                    continue
                self.session.wait_ui_ready()
            else:
                log(f'【{game_name}】打开启动器会话')
                launch_arg = game if self.profile.needs_game_arg else None
                if not self.session.open(launch_arg):
                    if self.should_stop():
                        self.aborted = True
                        break
                    message = f'无法启动{self.launcher_name}启动器'
                    record(f'{game_name} 启动器', 'failed', message)
                    notifier.notify(game, f'{game_name} 失败', message, kind='error')
                    continue
                self.session.wait_ui_ready()
                # 游戏流程中若出现启动器自身更新提示，沿用「稍后」策略
                LauncherSelfUpdateFlow(
                    cfg=cfg,
                    auto=self.session.auto,
                    log=log,
                    prefer_update=False,
                    should_stop=self.should_stop,
                ).start()

            pre_outcome: Optional[UpdateOutcome] = None
            upd_outcome: Optional[UpdateOutcome] = None

            if self.want_predownload:
                log(f'【{game_name}】检测预下载')
                pre_outcome = PreDownloadFlow(
                    cfg=cfg,
                    auto=self.session.auto,
                    log=log,
                    should_stop=self.should_stop,
                ).run()
                log(
                    f'【{game_name}】预下载：'
                    f'{pre_outcome.message(Action.PRE_DOWNLOAD)}'
                )
                if pre_outcome is UpdateOutcome.COMPLETED:
                    self.keep_launcher_open = True
                    notifier.notify(
                        game,
                        f'检测到{game_name}可预下载，已开始下载',
                        kind='start',
                    )
                elif pre_outcome is UpdateOutcome.CANCELLED:
                    self.aborted = True
                    record(
                        f'{game_name} 预下载',
                        'skipped',
                        pre_outcome.message(Action.PRE_DOWNLOAD),
                    )
                    break

            if self.want_update:
                log(f'【{game_name}】检测更新游戏')
                update_flow = GameUpdateFlow(
                    cfg=cfg,
                    auto=self.session.auto,
                    log=log,
                    should_stop=self.should_stop,
                )
                upd_outcome = update_flow.start()
                if upd_outcome is None:
                    notifier.notify(
                        game,
                        f'检测到{game_name}可更新，已开始下载',
                        kind='start',
                    )
                    while upd_outcome is None:
                        if not sleep_with_stop(cfg.poll_interval_s, self.should_stop):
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
                        f'未找到「{cfg.button("confirm_download")}」按钮',
                        kind='error',
                    )
            if upd_outcome is not None:
                record(
                    f'{game_name} 更新游戏',
                    _outcome_status(upd_outcome),
                    upd_outcome.message(Action.UPDATE_GAME, cfg.update_game_timeout_h),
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
                    self.aborted = True
                    break
        # action 仅更新启动器时 games 为空，无需再开游戏会话。


def run_update(
    cfg,
    ocr_func=None,
    log: Optional[Callable[[str], None]] = None,
    should_stop: Optional[Callable[[], bool]] = None,
) -> UpdateRunResult:
    """按 ``cfg.action`` 同时处理配置中启用的每个启动器。

    米哈游和蓝色星原共享同一轮运行、同一个结果列表以及同一个通知器；
    每个启动器组有各自的路径、窗口、进程和按钮文案。通知在全部启动器
    处理完毕后只 flush 一次。
    """
    log = log or _console_log
    should_stop = should_stop or (lambda: False)
    if ocr_func is None:
        from .ocr import RapidOcrFunc

        ocr_func = RapidOcrFunc(log)

    results: list[dict] = []
    notifier = TargetNotifier(cfg, log)
    notifier.reset()
    action = Action(cfg.action)
    aborted = False
    unexpected_error = False

    def record(title: str, status: str, message: str) -> None:
        results.append({'title': title, 'status': status, 'message': message})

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
        launcher_keys = list(
            getattr(cfg, 'enabled_launchers', [PROFILE_MIHOYO])
        )
        launcher_names = [
            profile_display_name(key) for key in launcher_keys
        ]
        log(f'启用启动器：{"、".join(launcher_names) or "(无)"}')

        if not launcher_keys:
            message = '没有启用任何启动器，请至少勾选米哈游启动器或蓝色星原'
            log(f'错误：{message}')
            record('开始', 'failed', message)
        else:
            for index, profile_key in enumerate(launcher_keys):
                if should_stop():
                    aborted = True
                    log('收到停止请求，结束本次运行')
                    break
                if index:
                    log('')
                group = _ProfileRunner(
                    base_cfg=cfg,
                    profile_key=profile_key,
                    action=action,
                    ocr_func=ocr_func,
                    log=log,
                    should_stop=should_stop,
                    notifier=notifier,
                    record=record,
                )
                group.run()
                if group.unexpected_error:
                    unexpected_error = True
                if group.aborted:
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
                getattr(cfg, 'primary_target', consts.TARGET_LAUNCHER),
                f'{const.APP_NAME} 运行异常',
                str(exc),
                kind='error',
            )
        except Exception:
            pass
    finally:
        try:
            notifier.flush()
        except Exception as exc:
            log(f'发送运行汇总失败：{exc}')
        log_summary()

    failed = any(item['status'] == 'failed' for item in results)
    success = not failed and not aborted and not unexpected_error
    return UpdateRunResult(success=success, aborted=aborted, results=results)
