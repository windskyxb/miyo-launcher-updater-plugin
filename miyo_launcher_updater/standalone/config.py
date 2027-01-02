"""独立运行版的配置。

使用扁平 YAML 配置，不依赖第三方启动器或游戏自动化框架。
默认配置文件位于可执行程序（或项目根目录）同级的 ``miyo_updater_config.yml``。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml

from ..core import consts
from .profiles import (
    AZUR_GAME_NAME,
    AZUR_TARGET,
    PROFILE_MIHOYO,
    PROFILE_AZUR_PROMILIA,
    PROFILE_SILVER_PALACE,
    SILVER_GAME_NAME,
    SILVER_TARGET,
    PROFILE_HYPERGRYPH,
    HYPERGRYPH_TARGET,
    HYPERGRYPH_SWITCH_GAMES,
    _version_key,
    detect_launcher_path_for_profile,
    get_profile,
)
from .run_log import (
    DEFAULT_LOG_LEVEL,
    DEFAULT_LOG_RETENTION_DAYS,
    MAX_LOG_RETENTION_DAYS,
    MIN_LOG_RETENTION_DAYS,
    normalize_log_level,
    normalize_retention_days,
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
        # 1.8.0 是「启动器类型」单选；1.9 起改为两份配置可同时启用。
        # 首次缺少启用开关时从旧配置迁移，并保留米哈游原有路径。
        if 'mihoyo_enabled' not in self.data:
            legacy_key = get_profile(
                self.data.get('launcher_type', PROFILE_MIHOYO)
            ).key
            legacy_path = str(self.data.get('launcher_path', '') or '')
            if legacy_key == PROFILE_AZUR_PROMILIA:
                # v1.9 起目标是同轮同时检查；旧版选过蓝色星原也恢复米哈游
                # （检测到安装时），并把旧的单选字段迁移到蓝色星原专属字段。
                hyp_path = detect_launcher_path_for_profile(PROFILE_MIHOYO) or ''
                self.data['mihoyo_enabled'] = bool(hyp_path)
                self.data['azur_promilia_enabled'] = True
                if legacy_path and 'azurpromilia' in legacy_path.lower():
                    self.data.setdefault('azur_promilia_launcher_path', legacy_path)
                legacy_title = self.data.get('launcher_title')
                if legacy_title and legacy_title != '米哈游启动器':
                    self.data.setdefault('azur_promilia_launcher_title', legacy_title)
                legacy_process = self.data.get('launcher_process')
                if legacy_process and legacy_process.lower() != 'hyp':
                    self.data.setdefault(
                        'azur_promilia_launcher_process', legacy_process
                    )
                self.data['launcher_path'] = hyp_path
                self.data['launcher_title'] = '米哈游启动器'
                self.data['launcher_process'] = 'HYP'
            else:
                self.data['mihoyo_enabled'] = True
                self.data['azur_promilia_enabled'] = bool(
                    detect_launcher_path_for_profile(PROFILE_AZUR_PROMILIA)
                )

        detected_azur = detect_launcher_path_for_profile(PROFILE_AZUR_PROMILIA) or ''
        azur_profile = get_profile(PROFILE_AZUR_PROMILIA)
        detected_silver = (
            detect_launcher_path_for_profile(PROFILE_SILVER_PALACE) or ''
        )
        silver_profile = get_profile(PROFILE_SILVER_PALACE)
        # v1.9 旧配置没有白银之城开关：检测到安装时自动加入同轮运行。
        if 'silver_palace_enabled' not in self.data:
            self.data['silver_palace_enabled'] = bool(detected_silver)
        detected_hypergryph = (
            detect_launcher_path_for_profile(PROFILE_HYPERGRYPH) or ''
        )
        hypergryph_profile = get_profile(PROFILE_HYPERGRYPH)
        # v1.10 旧配置没有鹰角开关：检测到安装时自动加入同轮运行。
        if 'hypergryph_enabled' not in self.data:
            self.data['hypergryph_enabled'] = bool(detected_hypergryph)
        defaults = {
            'action': ACTION_UPDATE_ALL,
            'enabled_games': list(consts.GAMES),
            'launcher_path': '',
            'launcher_title': '米哈游启动器',
            'launcher_process': 'HYP',
            'mihoyo_enabled': True,
            'azur_promilia_enabled': False,
            'azur_promilia_launcher_path': detected_azur,
            'azur_promilia_launcher_title': azur_profile.default_title,
            'azur_promilia_launcher_process': azur_profile.default_process,
            'silver_palace_enabled': False,
            'silver_palace_launcher_path': detected_silver,
            'silver_palace_launcher_title': silver_profile.default_title,
            'silver_palace_launcher_process': silver_profile.default_process,
            'hypergryph_enabled': False,
            'hypergryph_launcher_path': detected_hypergryph,
            'hypergryph_launcher_title': hypergryph_profile.default_title,
            'hypergryph_launcher_process': hypergryph_profile.default_process,
            'hypergryph_games': [game.key for game in HYPERGRYPH_SWITCH_GAMES],
            'update_game_timeout_h': 12.0,
            'launcher_update_timeout_min': 60.0,
            'poll_interval_s': 60.0,
            'ready_delay': 1.0,
            'switch_delay': 3.0,
            'background_screenshot': True,
            'auto_exit_after_run': True,
            'log_level': DEFAULT_LOG_LEVEL,
            'log_retention_days': DEFAULT_LOG_RETENTION_DAYS,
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

    # ---------------------------------------------------------------- 启用开关
    @property
    def mihoyo_enabled(self) -> bool:
        return _as_bool(self.get('mihoyo_enabled', True), True)

    @mihoyo_enabled.setter
    def mihoyo_enabled(self, value: bool) -> None:
        self.update('mihoyo_enabled', bool(value))

    @property
    def azur_promilia_enabled(self) -> bool:
        return _as_bool(self.get('azur_promilia_enabled', False), False)

    @azur_promilia_enabled.setter
    def azur_promilia_enabled(self, value: bool) -> None:
        self.update('azur_promilia_enabled', bool(value))

    @property
    def silver_palace_enabled(self) -> bool:
        return _as_bool(self.get('silver_palace_enabled', False), False)

    @silver_palace_enabled.setter
    def silver_palace_enabled(self, value: bool) -> None:
        self.update('silver_palace_enabled', bool(value))

    @property
    def hypergryph_enabled(self) -> bool:
        return _as_bool(self.get('hypergryph_enabled', False), False)

    @hypergryph_enabled.setter
    def hypergryph_enabled(self, value: bool) -> None:
        self.update('hypergryph_enabled', bool(value))

    @property
    def enabled_launchers(self) -> list[str]:
        """按固定顺序返回本轮要同时检查的启动器。"""
        chosen: list[str] = []
        if self.mihoyo_enabled:
            chosen.append(PROFILE_MIHOYO)
        if self.azur_promilia_enabled:
            chosen.append(PROFILE_AZUR_PROMILIA)
        if self.silver_palace_enabled:
            chosen.append(PROFILE_SILVER_PALACE)
        if self.hypergryph_enabled:
            chosen.append(PROFILE_HYPERGRYPH)
        return chosen

    @property
    def primary_target(self) -> str:
        """全局配置对应的推送目标；多个启动器同时启用时用综合标签。"""
        enabled = self.enabled_launchers
        if enabled == [PROFILE_AZUR_PROMILIA]:
            return AZUR_TARGET
        if enabled == [PROFILE_SILVER_PALACE]:
            return SILVER_TARGET
        if enabled == [PROFILE_HYPERGRYPH]:
            return HYPERGRYPH_TARGET
        return consts.TARGET_LAUNCHER

    @property
    def test_target_label(self) -> str:
        labels = []
        if self.mihoyo_enabled:
            labels.append('米哈游启动器')
        if self.azur_promilia_enabled:
            labels.append(AZUR_GAME_NAME)
        if self.silver_palace_enabled:
            labels.append(SILVER_GAME_NAME)
        if self.hypergryph_enabled:
            labels.append('鹰角启动器')
        return ' + '.join(labels) if labels else '未启用启动器'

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
        if value and os.path.exists(value):
            return value
        detected = detect_launcher_path_for_profile(PROFILE_MIHOYO)
        if detected:
            self.update('launcher_path', detected)
            return detected
        return value

    @launcher_path.setter
    def launcher_path(self, value: str) -> None:
        self.update('launcher_path', str(value or ''))

    @property
    def launcher_title(self) -> str:
        return str(self.get('launcher_title', '米哈游启动器') or '米哈游启动器')

    @launcher_title.setter
    def launcher_title(self, value: str) -> None:
        self.update('launcher_title', str(value or '米哈游启动器'))

    @property
    def launcher_process(self) -> str:
        return str(self.get('launcher_process', 'HYP') or 'HYP')

    @launcher_process.setter
    def launcher_process(self, value: str) -> None:
        self.update('launcher_process', str(value or 'HYP'))

    # 蓝色星原的独立字段，与米哈游设置共存。
    @property
    def azur_promilia_launcher_path(self) -> str:
        value = str(self.get('azur_promilia_launcher_path', '') or '')
        detected = detect_launcher_path_for_profile(PROFILE_AZUR_PROMILIA)
        if detected and (not value or not os.path.exists(value)):
            self.update('azur_promilia_launcher_path', detected)
            return detected
        if value and os.path.exists(value):
            if detected:
                try:
                    same_root = (
                        Path(value).resolve().parent.parent
                        == Path(detected).resolve().parent.parent
                    )
                    if same_root and _version_key(detected) > _version_key(value):
                        self.update('azur_promilia_launcher_path', detected)
                        return detected
                except OSError:
                    pass
            return value
        return detected or value

    @azur_promilia_launcher_path.setter
    def azur_promilia_launcher_path(self, value: str) -> None:
        self.update('azur_promilia_launcher_path', str(value or ''))

    @property
    def azur_promilia_launcher_title(self) -> str:
        default = get_profile(PROFILE_AZUR_PROMILIA).default_title
        return str(self.get('azur_promilia_launcher_title', default) or default)

    @azur_promilia_launcher_title.setter
    def azur_promilia_launcher_title(self, value: str) -> None:
        self.update('azur_promilia_launcher_title', str(value or '蓝色星原：旅谣'))

    @property
    def azur_promilia_launcher_process(self) -> str:
        default = get_profile(PROFILE_AZUR_PROMILIA).default_process
        return str(self.get('azur_promilia_launcher_process', default) or default)

    @azur_promilia_launcher_process.setter
    def azur_promilia_launcher_process(self, value: str) -> None:
        self.update('azur_promilia_launcher_process', str(value or 'launcher'))

    # 白银之城的独立字段，可与米哈游、蓝色星原同时启用。
    @property
    def silver_palace_launcher_path(self) -> str:
        value = str(self.get('silver_palace_launcher_path', '') or '')
        if value and os.path.exists(value):
            return value
        detected = detect_launcher_path_for_profile(PROFILE_SILVER_PALACE)
        if detected:
            self.update('silver_palace_launcher_path', detected)
            return detected
        return value

    @silver_palace_launcher_path.setter
    def silver_palace_launcher_path(self, value: str) -> None:
        self.update('silver_palace_launcher_path', str(value or ''))

    @property
    def silver_palace_launcher_title(self) -> str:
        default = get_profile(PROFILE_SILVER_PALACE).default_title
        return str(self.get('silver_palace_launcher_title', default) or default)

    @silver_palace_launcher_title.setter
    def silver_palace_launcher_title(self, value: str) -> None:
        self.update('silver_palace_launcher_title', str(value or '白银之城'))

    @property
    def silver_palace_launcher_process(self) -> str:
        default = get_profile(PROFILE_SILVER_PALACE).default_process
        return str(self.get('silver_palace_launcher_process', default) or default)

    @silver_palace_launcher_process.setter
    def silver_palace_launcher_process(self, value: str) -> None:
        self.update('silver_palace_launcher_process', str(value or 'SilverPalaceLauncherCN'))

    # 鹰角启动器的独立字段；同一进程内通过侧边栏依次切换明日方舟/终末地。
    @property
    def hypergryph_launcher_path(self) -> str:
        value = str(self.get('hypergryph_launcher_path', '') or '')
        if value and os.path.exists(value):
            return value
        detected = detect_launcher_path_for_profile(PROFILE_HYPERGRYPH)
        if detected:
            self.update('hypergryph_launcher_path', detected)
            return detected
        return value

    @hypergryph_launcher_path.setter
    def hypergryph_launcher_path(self, value: str) -> None:
        self.update('hypergryph_launcher_path', str(value or ''))

    @property
    def hypergryph_launcher_title(self) -> str:
        default = get_profile(PROFILE_HYPERGRYPH).default_title
        return str(self.get('hypergryph_launcher_title', default) or default)

    @hypergryph_launcher_title.setter
    def hypergryph_launcher_title(self, value: str) -> None:
        self.update('hypergryph_launcher_title', str(value or '鹰角启动器'))

    @property
    def hypergryph_launcher_process(self) -> str:
        default = get_profile(PROFILE_HYPERGRYPH).default_process
        return str(self.get('hypergryph_launcher_process', default) or default)

    @hypergryph_launcher_process.setter
    def hypergryph_launcher_process(self, value: str) -> None:
        self.update('hypergryph_launcher_process', str(value or 'Games.exe'))

    @property
    def hypergryph_games(self) -> list[str]:
        supported = [game.key for game in HYPERGRYPH_SWITCH_GAMES]
        raw = self.get('hypergryph_games', None)
        if not isinstance(raw, list):
            return supported
        chosen = {str(item) for item in raw}
        return [game for game in supported if game in chosen]

    @hypergryph_games.setter
    def hypergryph_games(self, value: list[str]) -> None:
        supported = [game.key for game in HYPERGRYPH_SWITCH_GAMES]
        chosen = {str(item) for item in (value or [])}
        self.update('hypergryph_games', [game for game in supported if game in chosen])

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

    @property
    def log_level(self) -> str:
        return normalize_log_level(self.get('log_level', DEFAULT_LOG_LEVEL))

    @log_level.setter
    def log_level(self, value: str) -> None:
        self.update('log_level', normalize_log_level(value))

    @property
    def log_retention_days(self) -> int:
        return normalize_retention_days(
            self.get('log_retention_days', DEFAULT_LOG_RETENTION_DAYS)
        )

    @log_retention_days.setter
    def log_retention_days(self, value: int) -> None:
        days = int(value)
        if not MIN_LOG_RETENTION_DAYS <= days <= MAX_LOG_RETENTION_DAYS:
            raise ValueError(
                f'日志保留天数必须在 {MIN_LOG_RETENTION_DAYS}~{MAX_LOG_RETENTION_DAYS} 之间'
            )
        self.update('log_retention_days', days)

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
        """兼容旧配置保留；独立版只发送纯文字汇总。"""
        return _as_bool(self.get('attach_screenshot', True), True)

    # ---------------------------------------------------------------- 按钮
    def button(self, key: str) -> str:
        default = consts.DEFAULT_BUTTONS.get(key, '')
        value = self.get(f'button_{key}', None)
        if isinstance(value, str) and value.strip():
            return value.strip()
        return default
