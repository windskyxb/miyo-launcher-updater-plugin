"""独立版支持的启动器类型及其按钮/检测配置。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core import consts
from ..core.launcher_ctrl import detect_launcher_path

PROFILE_MIHOYO = 'mihoyo'
PROFILE_AZUR_PROMILIA = 'azur_promilia'
AZUR_TARGET = 'azur_promilia'
AZUR_GAME_NAME = '蓝色星原'


@dataclass(frozen=True)
class LauncherProfile:
    key: str
    label: str
    default_title: str
    default_process: str
    default_buttons: dict[str, str]
    ready_texts: tuple[str, ...]
    update_texts: tuple[str, ...] = ()
    retry_texts: tuple[str, ...] = ()
    needs_game_arg: bool = True
    match_exe_path: bool = False
    path_detector: Callable[[], str | None] | None = None


MIHOYO_BUTTONS = dict(consts.DEFAULT_BUTTONS)

AZUR_BUTTONS: dict[str, str] = {
    'launcher_later': '稍后更新',
    'launcher_update_now': '立即更新',
    'update_game': '更新',
    'start_game': '启动游戏',
    'retry': '重试',
    'pre_download': '预下载',
    'confirm_download': '开始下载',
}

AZUR_READY_TEXTS: tuple[str, ...] = (
    '启动游戏',
    '更新',
    '预下载',
    '立即更新',
    '稍后更新',
    '检查版本',
    '获取游戏',
    '下载中',
    '恢复更新',
    '恢复下载',
    '下载出错',
    '运行中',
    '启动中',
)


def _version_key(path: str | Path) -> tuple:
    """按版本目录名与修改时间给候选启动器排序。"""
    file = Path(path)
    numbers = tuple(int(part) for part in re.findall(r'\d+', file.parent.name))
    try:
        mtime = file.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (numbers, mtime, str(file).casefold())


def _iter_azur_install_roots():
    """从卸载注册表和环境变量得到蓝色星原的安装根目录。"""
    roots: list[Path] = []
    try:
        import winreg
    except ImportError:
        winreg = None

    if winreg is not None:
        hives = [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]
        views = [0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY]
        for hive in hives:
            for view in views:
                try:
                    parent = winreg.OpenKey(
                        hive,
                        r'Software\Microsoft\Windows\CurrentVersion\Uninstall',
                        0,
                        winreg.KEY_READ | view,
                    )
                except OSError:
                    continue
                try:
                    index = 0
                    while True:
                        try:
                            name = winreg.EnumKey(parent, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            with winreg.OpenKey(parent, name) as child:
                                display, _ = winreg.QueryValueEx(child, 'DisplayName')
                                location, _ = winreg.QueryValueEx(child, 'InstallLocation')
                        except OSError:
                            continue
                        if not isinstance(display, str) or not isinstance(location, str):
                            continue
                        if '蓝色星原' in display or 'azurpromilia' in display.lower():
                            if location.strip():
                                roots.append(Path(location.strip().strip('"')))
                finally:
                    try:
                        winreg.CloseKey(parent)
                    except Exception:
                        pass

    for env_name in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
        base = os.environ.get(env_name)
        if base:
            roots.append(Path(base) / 'AzurPromilia')

    seen: set[str] = set()
    for root in roots:
        key = str(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        yield root


def detect_azur_launcher_path() -> str | None:
    """探测蓝色星原启动器。

    启动器位于 ``<安装目录>/<版本号>/launcher.exe``；自动更新后版本目录
    可能变化，因此扫描全部版本目录并优先选择版本号最高的一个。
    """
    candidates: list[Path] = []
    for root in _iter_azur_install_roots():
        try:
            if not root.is_dir():
                continue
            direct = root / 'launcher.exe'
            if direct.is_file():
                candidates.append(direct)
            for child in root.iterdir():
                if not child.is_dir():
                    continue
                candidate = child / 'launcher.exe'
                if candidate.is_file():
                    candidates.append(candidate)
        except OSError:
            continue
    if not candidates:
        return None
    return os.path.normpath(str(max(candidates, key=_version_key)))


def _detect_mihoyo() -> str | None:
    return detect_launcher_path()


PROFILES: dict[str, LauncherProfile] = {
    PROFILE_MIHOYO: LauncherProfile(
        key=PROFILE_MIHOYO,
        label='米哈游启动器',
        default_title='米哈游启动器',
        default_process='HYP',
        default_buttons=MIHOYO_BUTTONS,
        ready_texts=tuple(consts.UI_READY_TEXTS),
        path_detector=_detect_mihoyo,
    ),
    PROFILE_AZUR_PROMILIA: LauncherProfile(
        key=PROFILE_AZUR_PROMILIA,
        label='蓝色星原：旅谣',
        default_title='蓝色星原：旅谣',
        default_process='launcher',
        default_buttons=AZUR_BUTTONS,
        ready_texts=AZUR_READY_TEXTS,
        update_texts=('恢复更新', '已暂停'),
        retry_texts=('下载出错', '恢复更新', '已暂停'),
        needs_game_arg=False,
        match_exe_path=True,
        path_detector=detect_azur_launcher_path,
    ),
}


def get_profile(key: str | None) -> LauncherProfile:
    return PROFILES.get(str(key or ''), PROFILES[PROFILE_MIHOYO])


def detect_launcher_path_for_profile(profile_key: str) -> str | None:
    profile = get_profile(profile_key)
    detector = profile.path_detector
    if detector is None:
        return None
    try:
        return detector()
    except Exception:
        return None


class ProfileConfig:
    """把某个启动器的专属字段包装成核心流程认识的 cfg。

    一次独立运行可以对同一个底层配置分别创建米哈游/蓝色星原两个视图，
    共用超时、推送等设置，但各自拥有独立的路径、窗口、进程与按钮文案。
    """

    def __init__(self, base, profile_key: str) -> None:
        object.__setattr__(self, '_base', base)
        object.__setattr__(self, '_profile_key', get_profile(profile_key).key)

    def __getattr__(self, name: str):
        return getattr(self._base, name)

    @property
    def base(self):
        return self._base

    @property
    def profile(self) -> LauncherProfile:
        return get_profile(self._profile_key)

    @property
    def launcher_type(self) -> str:
        return self._profile_key

    @property
    def launcher_path(self) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return self._base.azur_promilia_launcher_path
        return self._base.launcher_path

    @property
    def launcher_title(self) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return self._base.azur_promilia_launcher_title
        return self._base.launcher_title

    @property
    def launcher_process(self) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return self._base.azur_promilia_launcher_process
        return self._base.launcher_process

    @property
    def needs_game_arg(self) -> bool:
        return self.profile.needs_game_arg

    @property
    def match_launcher_exe_path(self) -> bool:
        return self.profile.match_exe_path

    @property
    def ready_texts(self) -> tuple[str, ...]:
        return self.profile.ready_texts

    @property
    def update_texts(self) -> tuple[str, ...]:
        return self.profile.update_texts

    @property
    def retry_texts(self) -> tuple[str, ...]:
        return self.profile.retry_texts

    @property
    def launcher_display_name(self) -> str:
        return AZUR_GAME_NAME if self._profile_key == PROFILE_AZUR_PROMILIA else '米哈游启动器'

    @property
    def background_screenshot(self) -> bool:
        # 蓝色星原 Electron 的 PrintWindow 不可用，固定走前台截图。
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return False
        return self._base.background_screenshot

    def button(self, key: str) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            custom = self._base.get(f'azur_promilia_button_{key}', None)
            if isinstance(custom, str) and custom.strip():
                return custom.strip()
            return self.profile.default_buttons.get(key, '')
        return self._base.button(key)
