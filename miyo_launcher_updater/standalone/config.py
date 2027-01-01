"""独立运行版的配置。

与插件使用相同的扁平 YAML 键名，但不依赖一条龙的 ``ApplicationConfig``。
默认配置文件位于可执行程序（或项目根目录）同级的 ``miyo_updater_config.yml``。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml

from ..core import consts
from .profiles import (
    AZUR_TARGET,
    PROFILE_MIHOYO,
    PROFILE_AZUR_PROMILIA,
    PROFILES,
    _version_key,
    detect_launcher_path_for_profile,
    get_profile,
)

CONFIG_FILENAME = 'miyo_updater_config.yml'

ACTION_UPDATE_ALL = 'update_all'
ACTION_UPDATE_LAUNCHER = 'update_launcher'
ACTION_UPDATE_GAME = 'update_game'
ACTION_PRE_DOWNLOAD = 'pre_download'
ACTION_OPTIONS = (
    ACTION_UPDATE_ALL,
    ACTION_UPDATE_LAUNCHER,
    ACTION_UPDATE_GAME,
    ACTION_PRE_DOWNLOAD,
)
ACTION_LABELS = {
    ACTION_UPDATE_ALL: '全部更新',
    ACTION_UPDATE_LAUNCHER: '只更新启动器',
    ACTION_UPDATE_GAME: '只更新游戏',
    ACTION_PRE_DOWNLOAD: '只预下载游戏',
}


def _as_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes', 'on', '是')
    return bool(value)


def _as_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _app_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    """返回默认配置文件路径，可用环境变量 ``MIYO_UPDATER_CONFIG`` 覆盖。"""
    override = os.environ.get('MIYO_UPDATER_CONFIG', '').strip()
    if override:
        return Path(override).expanduser().resolve()
    return _app_dir() / CONFIG_FILENAME


class StandaloneConfig:
    """独立版配置存储，接口兼容核心流程和 :class:`TargetNotifier`。"""

    def __init__(self, file_path: str | Path | None = None) -> None:
        self.file_path = Path(file_path).expanduser().resolve() if file_path else default_config_path()
        self.data: dict = {}
        self.load()
        self.ensure_defaults()

    # ---------------------------------------------------------------- 读写
    def load(self) -> None:
        if not self.file_path.exists():
            self.data = {}
            return
        loaded = yaml.safe_load(self.file_path.read_text(encoding='utf-8')) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f'配置文件格式不是 YAML 字典：{self.file_path}')
        self.data = loaded

    def save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(
            self.data,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
        temp = self.file_path.with_name(self.file_path.name + '.tmp')
        temp.write_text(text, encoding='utf-8')
        os.replace(temp, self.file_path)

    def ensure_defaults(self) -> bool:
        defaults = {
            'action': ACTION_UPDATE_ALL,
            'launcher_type': PROFILE_MIHOYO,
            'enabled_games': list(consts.GAMES),
            'launcher_path': '',
            'launcher_title': '米哈游启动器',
            'launcher_process': 'HYP',
            'update_game_timeout_h': 12.0,
            'launcher_update_timeout_min': 60.0,
            'poll_interval_s': 60.0,
            'ready_delay': 1.0,
            'switch_delay': 3.0,
            'background_screenshot': True,
            'auto_exit_after_run': True,
            'wechat_enabled': False,
            'wechat_key': '',
            'wechat_webhook_url': '',
            'pushplus_enabled': False,
            'pushplus_token': '',
            'pushplus_topic': '',
            'notify_on_start': True,
            'notify_on_finish': True,
            'notify_on_error': True,
            'attach_screenshot': True,
        }
        for key, value in consts.DEFAULT_BUTTONS.items():
            defaults[f'button_{key}'] = value
        for target in consts.ALL_TARGETS:
            defaults[f'wechat_target_enabled_{target}'] = False
            defaults[f'wechat_target_key_{target}'] = ''
            defaults[f'wechat_target_url_{target}'] = ''
            defaults[f'pushplus_target_enabled_{target}'] = False
            defaults[f'pushplus_target_token_{target}'] = ''
            defaults[f'pushplus_target_topic_{target}'] = ''

        changed = False
        for key, value in defaults.items():
            if key not in self.data:
                self.data[key] = value
                changed = True
        if changed or not self.file_path.exists():
            self.save()
            return True
        return False

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def update(self, key: str, value, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    # ---------------------------------------------------------------- 运行模式
    @property
    def profile(self):
        return get_profile(self.launcher_type)

    @property
    def launcher_type(self) -> str:
        return get_profile(self.get('launcher_type', PROFILE_MIHOYO)).key

    @launcher_type.setter
    def launcher_type(self, value: str) -> None:
        new_key = get_profile(value).key
        old_key = self.launcher_type
        self.update('launcher_type', new_key, save=False)
        if new_key != old_key:
            profile = get_profile(new_key)
            self.data['launcher_title'] = profile.default_title
            self.data['launcher_process'] = profile.default_process
            detected = detect_launcher_path_for_profile(new_key)
            self.data['launcher_path'] = detected or ''
        self.save()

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
    def primary_target(self) -> str:
        """独立版最上层的通知目标：蓝色星原 profile 使用独立标签。"""
        if self.profile.key == PROFILE_AZUR_PROMILIA:
            return AZUR_TARGET
        return consts.TARGET_LAUNCHER

    @property
    def launcher_display_name(self) -> str:
        return '蓝色星原' if self.profile.key == PROFILE_AZUR_PROMILIA else '米哈游启动器'

    @property
    def action(self) -> str:
        value = self.get('action', ACTION_UPDATE_ALL)
        return value if value in ACTION_OPTIONS else ACTION_UPDATE_ALL

    @action.setter
    def action(self, value: str) -> None:
        self.update('action', value if value in ACTION_OPTIONS else ACTION_UPDATE_ALL)

    @property
    def enabled_games(self) -> list[str]:
        raw = self.get('enabled_games', None)
        if not isinstance(raw, list):
            return list(consts.GAMES)
        chosen = {str(item) for item in raw}
        return [game for game in consts.GAMES if game in chosen]

    @enabled_games.setter
    def enabled_games(self, value: list[str]) -> None:
        self.update('enabled_games', [g for g in consts.GAMES if g in set(value or [])])

    # ---------------------------------------------------------------- 启动器
    @property
    def launcher_path(self) -> str:
        value = str(self.get('launcher_path', '') or '')
        profile = self.profile
        detected = (
            detect_launcher_path_for_profile(profile.key)
            if profile.key != PROFILE_MIHOYO or not value
            else None
        )
        if profile.key != PROFILE_MIHOYO and detected:
            if not value or not os.path.exists(value):
                self.update('launcher_path', detected)
                return detected
            try:
                same_root = Path(value).resolve().parent.parent == Path(detected).resolve().parent.parent
                if same_root and _version_key(detected) > _version_key(value):
                    self.update('launcher_path', detected)
                    return detected
            except OSError:
                pass
        if value and os.path.exists(value):
            return value
        if detected:
            self.update('launcher_path', detected)
            return detected
        return value

    @launcher_path.setter
    def launcher_path(self, value: str) -> None:
        self.update('launcher_path', str(value or ''))

    @property
    def launcher_title(self) -> str:
        stored = str(self.get('launcher_title', '') or '')
        current = self.profile
        other_defaults = {
            p.default_title for key, p in PROFILES.items() if key != current.key
        }
        if not stored or stored in other_defaults:
            return current.default_title
        return stored

    @launcher_title.setter
    def launcher_title(self, value: str) -> None:
        self.update('launcher_title', str(value or '米哈游启动器'))

    @property
    def launcher_process(self) -> str:
        stored = str(self.get('launcher_process', '') or '')
        current = self.profile
        other_defaults = {
            p.default_process for key, p in PROFILES.items() if key != current.key
        }
        if not stored or stored in other_defaults:
            return current.default_process
        return stored

    @launcher_process.setter
    def launcher_process(self, value: str) -> None:
        self.update('launcher_process', str(value or 'HYP'))

    # ---------------------------------------------------------------- 数值
    @property
    def update_game_timeout_h(self) -> float:
        return max(0.1, _as_float(self.get('update_game_timeout_h', 12.0), 12.0))

    @update_game_timeout_h.setter
    def update_game_timeout_h(self, value: float) -> None:
        self.update('update_game_timeout_h', max(0.1, _as_float(value, 12.0)))

    @property
    def launcher_update_timeout_min(self) -> float:
        return max(1.0, _as_float(self.get('launcher_update_timeout_min', 60.0), 60.0))

    @launcher_update_timeout_min.setter
    def launcher_update_timeout_min(self, value: float) -> None:
        self.update('launcher_update_timeout_min', max(1.0, _as_float(value, 60.0)))

    @property
    def poll_interval_s(self) -> float:
        return max(5.0, _as_float(self.get('poll_interval_s', 60.0), 60.0))

    @poll_interval_s.setter
    def poll_interval_s(self, value: float) -> None:
        self.update('poll_interval_s', max(5.0, _as_float(value, 60.0)))

    @property
    def ready_delay(self) -> float:
        return max(0.0, _as_float(self.get('ready_delay', 1.0), 1.0))

    @ready_delay.setter
    def ready_delay(self, value: float) -> None:
        self.update('ready_delay', max(0.0, _as_float(value, 1.0)))

    @property
    def switch_delay(self) -> float:
        return max(0.0, _as_float(self.get('switch_delay', 3.0), 3.0))

    @switch_delay.setter
    def switch_delay(self, value: float) -> None:
        self.update('switch_delay', max(0.0, _as_float(value, 3.0)))

    @property
    def background_screenshot(self) -> bool:
        return _as_bool(self.get('background_screenshot', True), True)

    @background_screenshot.setter
    def background_screenshot(self, value: bool) -> None:
        self.update('background_screenshot', bool(value))

    @property
    def auto_exit_after_run(self) -> bool:
        """独立版 GUI：更新任务结束后是否自动退出程序。"""
        return _as_bool(self.get('auto_exit_after_run', True), True)

    @auto_exit_after_run.setter
    def auto_exit_after_run(self, value: bool) -> None:
        self.update('auto_exit_after_run', bool(value))

    # ---------------------------------------------------------------- 推送
    @property
    def wechat_enabled(self) -> bool:
        return _as_bool(self.get('wechat_enabled', False), False)

    @wechat_enabled.setter
    def wechat_enabled(self, value: bool) -> None:
        self.update('wechat_enabled', bool(value))

    @property
    def wechat_key(self) -> str:
        return str(self.get('wechat_key', '') or '')

    @wechat_key.setter
    def wechat_key(self, value: str) -> None:
        self.update('wechat_key', str(value or ''))

    @property
    def wechat_webhook_url(self) -> str:
        return str(self.get('wechat_webhook_url', '') or '')

    @wechat_webhook_url.setter
    def wechat_webhook_url(self, value: str) -> None:
        self.update('wechat_webhook_url', str(value or ''))

    def wechat_target(self, target: str) -> tuple[bool, str, str]:
        return (
            _as_bool(self.get(f'wechat_target_enabled_{target}', False), False),
            str(self.get(f'wechat_target_key_{target}', '') or ''),
            str(self.get(f'wechat_target_url_{target}', '') or ''),
        )

    @property
    def pushplus_enabled(self) -> bool:
        return _as_bool(self.get('pushplus_enabled', False), False)

    @pushplus_enabled.setter
    def pushplus_enabled(self, value: bool) -> None:
        self.update('pushplus_enabled', bool(value))

    @property
    def pushplus_token(self) -> str:
        return str(self.get('pushplus_token', '') or '')

    @pushplus_token.setter
    def pushplus_token(self, value: str) -> None:
        self.update('pushplus_token', str(value or ''))

    @property
    def pushplus_topic(self) -> str:
        return str(self.get('pushplus_topic', '') or '')

    @pushplus_topic.setter
    def pushplus_topic(self, value: str) -> None:
        self.update('pushplus_topic', str(value or ''))

    def pushplus_target(self, target: str) -> tuple[bool, str, str]:
        return (
            _as_bool(self.get(f'pushplus_target_enabled_{target}', False), False),
            str(self.get(f'pushplus_target_token_{target}', '') or ''),
            str(self.get(f'pushplus_target_topic_{target}', '') or ''),
        )

    @property
    def notify_on_start(self) -> bool:
        return _as_bool(self.get('notify_on_start', True), True)

    @notify_on_start.setter
    def notify_on_start(self, value: bool) -> None:
        self.update('notify_on_start', bool(value))

    @property
    def notify_on_finish(self) -> bool:
        return _as_bool(self.get('notify_on_finish', True), True)

    @notify_on_finish.setter
    def notify_on_finish(self, value: bool) -> None:
        self.update('notify_on_finish', bool(value))

    @property
    def notify_on_error(self) -> bool:
        return _as_bool(self.get('notify_on_error', True), True)

    @notify_on_error.setter
    def notify_on_error(self, value: bool) -> None:
        self.update('notify_on_error', bool(value))

    @property
    def attach_screenshot(self) -> bool:
        """兼容旧配置保留；独立版与插件一样只发送纯文字汇总。"""
        return _as_bool(self.get('attach_screenshot', True), True)

    # ---------------------------------------------------------------- 按钮
    def button(self, key: str) -> str:
        current = self.profile.default_buttons
        default = current.get(key, consts.DEFAULT_BUTTONS.get(key, ''))
        value = self.get(f'button_{key}', None)
        if not isinstance(value, str) or not value.strip():
            return default
        value = value.strip()
        other_defaults = {
            p.default_buttons.get(key)
            for profile_key, p in PROFILES.items()
            if profile_key != self.profile.key
        }
        if value == default or value in other_defaults:
            return default
        return value
