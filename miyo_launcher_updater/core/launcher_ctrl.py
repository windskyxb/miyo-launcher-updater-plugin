"""米哈游启动器进程控制与路径探测。

* 启动：``launcher.exe --game=<game_id>``（启动器是单实例程序，已在运行时
  再次带参数调用会切到对应游戏页）
* 关闭：按进程名结束当前用户的全部相关进程
* 探测：注册表 → 运行中的进程反查

移植自 March7thAssistant ``module/game/launcher.py`` 与
``utils/registry/star_rail_setting.py``。
"""

from __future__ import annotations

import os
import subprocess
from typing import Optional

from . import win

#: 注册表中记录米哈游启动器安装位置的键（国服 / 国际服）
REGISTRY_CANDIDATES: tuple[tuple[str, str], ...] = (
    (r'Software\miHoYo\HYP\1_1', 'HKCU'),
    (r'Software\Cognosphere\HYP\1_0', 'HKCU'),
    (r'SOFTWARE\miHoYo\HYP\1_1', 'HKLM'),
    (r'SOFTWARE\Cognosphere\HYP\1_0', 'HKLM'),
)
REGISTRY_VALUE_NAME = 'InstallPath'


def detect_launcher_path_from_registry() -> Optional[str]:
    """从注册表读取米哈游启动器路径，并校验 launcher.exe 存在。"""
    try:
        import winreg
    except ImportError:
        return None

    hives = {'HKCU': winreg.HKEY_CURRENT_USER, 'HKLM': winreg.HKEY_LOCAL_MACHINE}
    views = [0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY]

    for sub_key, hive_name in REGISTRY_CANDIDATES:
        hive = hives.get(hive_name)
        if hive is None:
            continue
        for view in views:
            try:
                with winreg.OpenKey(hive, sub_key, 0, winreg.KEY_READ | view) as handle:
                    install_path, _ = winreg.QueryValueEx(handle, REGISTRY_VALUE_NAME)
            except OSError:
                continue
            except Exception:
                continue

            if not install_path or not isinstance(install_path, str):
                continue
            candidate = os.path.join(install_path, 'launcher.exe')
            if os.path.exists(candidate):
                return os.path.normpath(candidate)

    return None


def detect_launcher_path(process_name: str = 'HYP') -> Optional[str]:
    """综合探测启动器路径：注册表 → 运行中的进程。"""
    return detect_launcher_path_from_registry() or win.find_process_exe(process_name)


class LauncherController:
    """控制米哈游启动器进程。"""

    def __init__(
        self,
        path: str,
        process_name: str = 'HYP',
        window_name: str = '米哈游启动器',
        logger=None,
        match_executable_path: bool = False,
        extra_process_names: tuple[str, ...] | list[str] = (),
    ) -> None:
        self.path = os.path.normpath(path) if path else ''
        self.process_name = process_name
        self.window_name = window_name
        self.logger = logger
        # launcher.exe 这类通用进程名需要按 exe 绝对路径过滤，避免结束其它启动器。
        self.match_executable_path = match_executable_path
        # 例如白银之城的 SilverPalaceLauncherCN 与 SilverPalaceMonitorCN。
        self.extra_process_names = tuple(extra_process_names or ())

    # ---------------------------------------------------------------- 工具
    def _log(self, message: str) -> None:
        if self.logger:
            self.logger(message)

    @property
    def exists(self) -> bool:
        return bool(self.path) and os.path.exists(self.path)

    # ---------------------------------------------------------------- 启动
    def start(self, game: Optional[str] = None) -> bool:
        """启动启动器；``game`` 非空时附加 ``--game=<game>``。"""
        if not self.exists:
            self._log(f'启动器路径不存在：{self.path}')
            return False

        folder = os.path.dirname(self.path) or '.'
        command = [self.path]
        if game:
            command.append(f'--game={game}')
        suffix = f' --game={game}' if game else ''

        flags = 0
        flags |= getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        flags |= getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        # 从 Electron 宿主（如 DSH/VS Code）启动时，环境可能带
        # ELECTRON_RUN_AS_NODE=1；传给蓝色星原会让它按 Node 运行并立即退出。
        launch_env = os.environ.copy()
        launch_env.pop('ELECTRON_RUN_AS_NODE', None)

        try:
            subprocess.Popen(
                command,
                cwd=folder,
                close_fds=True,
                creationflags=flags,
                env=launch_env,
            )
            self._log(f'启动器已启动{suffix}')
            return True
        except OSError as exc:
            if getattr(exc, 'winerror', None) == 740:
                self._log('启动器要求管理员权限，请以管理员身份运行本程序（UAC）')
                return False
            self._log(f'启动启动器失败：{exc}')
        except Exception as exc:
            self._log(f'启动启动器失败：{exc}')

        # 兜底：交给系统 shell 打开
        saved_electron_mode = os.environ.pop('ELECTRON_RUN_AS_NODE', None)
        try:
            # 回退时也必须带上原参数，否则会打开启动器的默认游戏页而不是目标游戏
            if game:
                os.startfile(self.path, arguments=f'--game={game}')  # type: ignore[attr-defined]
            else:
                os.startfile(self.path)  # type: ignore[attr-defined]
            self._log(f'启动器已启动（shell 回退）{suffix}')
            return True
        except Exception as exc:
            self._log(f'启动启动器失败：{exc}')
            return False
        finally:
            if saved_electron_mode is not None:
                os.environ['ELECTRON_RUN_AS_NODE'] = saved_electron_mode

    # ---------------------------------------------------------------- 关闭
    def stop(self) -> bool:
        """结束启动器进程（主进程与 HYPHelper 等辅助进程一并结束）。"""
        try:
            stopped_any = False
            for process_name in (self.process_name, *self.extra_process_names):
                stopped = win.terminate_process_by_name(
                    process_name,
                    termination_timeout=10,
                    executable_path=self.path if self.match_executable_path else None,
                )
                if stopped:
                    stopped_any = True
                    self._log(f'启动器已终止：{process_name}')
            if not stopped_any:
                self._log(f'未能终止启动器进程：{self.process_name}（可能权限不足）')
            return stopped_any
        except Exception as exc:
            self._log(f'终止启动器时发生错误：{exc}')
            return False

    def is_running(self) -> bool:
        return win.is_process_running(
            self.process_name,
            executable_path=self.path if self.match_executable_path else None,
        )

    # ---------------------------------------------------------------- 窗口
    def wait_for_window(self, timeout: float = 90.0) -> Optional[int]:
        return win.wait_for_window(self.window_name, timeout=timeout)

    def activate(self) -> bool:
        """把启动器窗口切到前台。"""
        hwnd = win.find_window_by_title(self.window_name)
        if not hwnd:
            return False
        return win.set_foreground_window(hwnd)
