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
PROFILE_SILVER_PALACE = 'silver_palace'
SILVER_TARGET = 'silver_palace'
SILVER_GAME_NAME = '白银之城'
PROFILE_HYPERGRYPH = 'hypergryph'
HYPERGRYPH_TARGET = 'hypergryph'
HYPERGRYPH_ARKNIGHTS = 'hg_arknights'
HYPERGRYPH_ENDFIELD = 'hg_endfield'
HYPERGRYPH_ARKNIGHTS_NAME = '明日方舟'
HYPERGRYPH_ENDFIELD_NAME = '终末地'


@dataclass(frozen=True)
class LauncherGame:
    """同一启动器内通过侧边栏切换的游戏。"""

    key: str
    name: str
    marker: str
    x_ratio: float
    y_ratio: float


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
    extra_process_names: tuple[str, ...] = ()
    confirm_download_texts: tuple[str, ...] = ()
    update_confirm_texts: tuple[str, ...] = ()
    switch_games: tuple[LauncherGame, ...] = ()
    supports_predownload: bool = True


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

SILVER_BUTTONS: dict[str, str] = {
    'launcher_later': '稍后',
    'launcher_update_now': '立即更新',
    'update_game': '更新游戏',
    'start_game': '开始游戏',
    'retry': '重试',
    'pre_download': '预下载',
    'confirm_download': '确认',
}

SILVER_READY_TEXTS: tuple[str, ...] = (
    '开始游戏',
    '更新游戏',
    '预下载',
    '获取游戏',
    '继续下载',
    '已暂停',
    '下载中',
    '下载错误',
    '立即更新',
    '稍后',
    '安装中',
    '校验中',
    '设备校验中',
    '启动中',
    '游戏运行中',
    '更新确认',
)

HYPERGRYPH_BUTTONS: dict[str, str] = {
    'launcher_later': '稍后',
    'launcher_update_now': '立即更新',
    'update_game': '更新游戏',
    'start_game': '开始游戏',
    'retry': '重试',
    'pre_download': '预下载',
    'confirm_download': '确认',
}

HYPERGRYPH_READY_TEXTS: tuple[str, ...] = (
    '开始游戏',
    '更新游戏',
    '暂停下载',
    '暂停更新',
    '继续下载',
    '下载中',
    '校验中',
    '解压中',
    '安装中',
    '下载失败',
    '更新失败',
    '重试',
)

# 侧边栏图标无文字，位置取 1640×943 启动器截图中的中心点比例。
# 顺序来自 allGamesList：明日方舟 → 泡姆泡姆 → 终末地；本次只操作第 1/3 个。
HYPERGRYPH_SWITCH_GAMES: tuple[LauncherGame, ...] = (
    LauncherGame(HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ARKNIGHTS_NAME, '明日方舟', 90 / 1640, 390 / 943),
    LauncherGame(HYPERGRYPH_ENDFIELD, HYPERGRYPH_ENDFIELD_NAME, '终末地', 90 / 1640, 568 / 943),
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


def _iter_silver_palace_install_roots():
    """从卸载注册表、常见安装位置与运行中进程定位白银之城安装根目录。"""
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
                        lower = display.lower()
                        if (
                            '白银之城' in display
                            or 'silverpalace' in lower
                            or 'silver palace' in lower
                        ) and location.strip():
                            roots.append(Path(location.strip().strip('"')))
                finally:
                    try:
                        winreg.CloseKey(parent)
                    except Exception:
                        pass

    for env_name in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
        base = os.environ.get(env_name)
        if base:
            roots.append(Path(base) / 'SilverPalaceLauncherCN')

    try:
        from ..core import win

        running_exe = win.find_process_exe('SilverPalaceLauncherCN')
        if running_exe:
            roots.append(Path(running_exe).parent.parent)
    except Exception:
        pass

    seen: set[str] = set()
    for root in roots:
        key = str(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        yield root


def detect_silver_palace_launcher_path() -> str | None:
    """定位白银之城根目录下的 Launcher.exe（版本在子目录中自更新）。"""
    for root in _iter_silver_palace_install_roots():
        try:
            launcher = root / 'Launcher.exe'
            if launcher.is_file():
                return os.path.normpath(str(launcher))
        except OSError:
            continue
    return None


def _iter_hypergryph_install_roots():
    """从卸载注册表、常见安装位置与运行中的 Games.exe 定位鹰角启动器。"""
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
                        lower = display.lower()
                        if (
                            '鹰角启动器' in display
                            or 'hypergryph launcher' in lower
                            or 'gryphlink' in lower
                        ) and location.strip():
                            roots.append(Path(location.strip().strip('"')))
                finally:
                    try:
                        winreg.CloseKey(parent)
                    except Exception:
                        pass

    for env_name in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
        base = os.environ.get(env_name)
        if base:
            roots.append(Path(base) / 'Hypergryph Launcher')

    try:
        from ..core import win

        running_exe = win.find_process_exe('Games.exe')
        if running_exe:
            roots.append(Path(running_exe).parent.parent)
    except Exception:
        pass

    seen: set[str] = set()
    for root in roots:
        key = str(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        yield root


def detect_hypergryph_launcher_path() -> str | None:
    """定位鹰角启动器根目录 Launcher.exe。"""
    for root in _iter_hypergryph_install_roots():
        try:
            launcher = root / 'Launcher.exe'
            if launcher.is_file():
                return os.path.normpath(str(launcher))
        except OSError:
            continue
    return None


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
    PROFILE_SILVER_PALACE: LauncherProfile(
        key=PROFILE_SILVER_PALACE,
        label='白银之城',
        default_title='白银之城',
        default_process='SilverPalaceLauncherCN',
        default_buttons=SILVER_BUTTONS,
        ready_texts=SILVER_READY_TEXTS,
        update_texts=('更新', '继续下载', '已暂停'),
        retry_texts=(
            '下载错误',
            '点击重试',
            '重试',
            '已暂停',
            '继续下载',
            '立即更新',
            '确认',
        ),
        needs_game_arg=False,
        path_detector=detect_silver_palace_launcher_path,
        extra_process_names=('SilverPalaceMonitorCN',),
        confirm_download_texts=('确定', '开始下载', '立即下载'),
    ),
    PROFILE_HYPERGRYPH: LauncherProfile(
        key=PROFILE_HYPERGRYPH,
        label='鹰角启动器',
        default_title='鹰角启动器',
        default_process='Games.exe',
        default_buttons=HYPERGRYPH_BUTTONS,
        ready_texts=HYPERGRYPH_READY_TEXTS,
        retry_texts=(
            '重试',
            '下载失败',
            '更新失败',
            '下载错误',
            '校验失败',
            '解压失败',
            '安装失败',
            '确认',
        ),
        needs_game_arg=False,
        path_detector=detect_hypergryph_launcher_path,
        extra_process_names=('GamesPerf.exe',),
        confirm_download_texts=('确定',),
        update_confirm_texts=('确认',),
        switch_games=HYPERGRYPH_SWITCH_GAMES,
        supports_predownload=False,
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


def profile_display_name(profile_key: str) -> str:
    if profile_key == PROFILE_AZUR_PROMILIA:
        return AZUR_GAME_NAME
    if profile_key == PROFILE_SILVER_PALACE:
        return SILVER_GAME_NAME
    if profile_key == PROFILE_HYPERGRYPH:
        return '鹰角'
    return '米哈游启动器'


def profile_target(profile_key: str) -> str:
    if profile_key == PROFILE_AZUR_PROMILIA:
        return AZUR_TARGET
    if profile_key == PROFILE_SILVER_PALACE:
        return SILVER_TARGET
    if profile_key == PROFILE_HYPERGRYPH:
        return HYPERGRYPH_TARGET
    return consts.TARGET_LAUNCHER


class ProfileConfig:
    """把某个启动器的专属字段包装成核心流程认识的 cfg。

    一次独立运行可以对同一个底层配置分别创建米哈游/蓝色星原/白银之城/鹰角视图，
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
        if self._profile_key == PROFILE_SILVER_PALACE:
            return self._base.silver_palace_launcher_path
        if self._profile_key == PROFILE_HYPERGRYPH:
            return self._base.hypergryph_launcher_path
        return self._base.launcher_path

    @property
    def launcher_title(self) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return self._base.azur_promilia_launcher_title
        if self._profile_key == PROFILE_SILVER_PALACE:
            return self._base.silver_palace_launcher_title
        if self._profile_key == PROFILE_HYPERGRYPH:
            return self._base.hypergryph_launcher_title
        return self._base.launcher_title

    @property
    def launcher_process(self) -> str:
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return self._base.azur_promilia_launcher_process
        if self._profile_key == PROFILE_SILVER_PALACE:
            return self._base.silver_palace_launcher_process
        if self._profile_key == PROFILE_HYPERGRYPH:
            return self._base.hypergryph_launcher_process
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
        return profile_display_name(self._profile_key)

    @property
    def extra_process_names(self) -> tuple[str, ...]:
        return self.profile.extra_process_names

    @property
    def confirm_download_texts(self) -> tuple[str, ...]:
        return self.profile.confirm_download_texts

    @property
    def update_confirm_texts(self) -> tuple[str, ...]:
        return self.profile.update_confirm_texts

    @property
    def switch_games(self) -> tuple[LauncherGame, ...]:
        return self.profile.switch_games

    @property
    def selected_switch_games(self) -> list[LauncherGame]:
        """返回独立版配置中为鹰角启动器勾选的游戏（按前端侧边栏顺序）。"""
        chosen = set(self._base.hypergryph_games)
        return [game for game in self.profile.switch_games if game.key in chosen]

    def game_name(self, game: str) -> str:
        for option in self.profile.switch_games:
            if option.key == game:
                return option.name
        return game

    @property
    def background_screenshot(self) -> bool:
        # 蓝色星原 Electron 的 PrintWindow 不可用，固定走前台截图。
        if self._profile_key == PROFILE_AZUR_PROMILIA:
            return False
        return self._base.background_screenshot

    def button(self, key: str) -> str:
        if self._profile_key != PROFILE_MIHOYO:
            custom = self._base.get(f'{self._profile_key}_button_{key}', None)
            if isinstance(custom, str) and custom.strip():
                return custom.strip()
            return self.profile.default_buttons.get(key, '')
        return self._base.button(key)
