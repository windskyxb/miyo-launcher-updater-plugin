"""独立版测试。"""

from __future__ import annotations

import sys
import tempfile
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import miyo_launcher_updater.standalone as standalone  # noqa: E402
from miyo_launcher_updater.core.consts import (  # noqa: E402
    LauncherUpdateOutcome,
    UpdateOutcome,
)
from miyo_launcher_updater.standalone import cli  # noqa: E402
from miyo_launcher_updater.standalone.config import StandaloneConfig  # noqa: E402
from miyo_launcher_updater.standalone.profiles import (  # noqa: E402
    HYPERGRYPH_ARKNIGHTS,
    HYPERGRYPH_ENDFIELD,
    PROFILE_AZUR_PROMILIA,
    PROFILE_HYPERGRYPH,
    PROFILE_MIHOYO,
    PROFILE_SILVER_PALACE,
    ProfileConfig,
    detect_azur_launcher_path,
    detect_hypergryph_launcher_path,
    detect_silver_palace_launcher_path,
)
from miyo_launcher_updater.standalone.runner import run_update  # noqa: E402
from miyo_launcher_updater.standalone.run_log import (  # noqa: E402
    DEFAULT_LOG_LEVEL,
    DEFAULT_LOG_RETENTION_DAYS,
    LOG_FILE_RE,
    RunLog,
    infer_log_level,
    purge_old_logs,
)

PASS = '[通过]'
FAIL = '[失败]'
_failures: list[str] = []


def check(ok: bool, message: str) -> bool:
    print(f'{PASS if ok else FAIL} {message}')
    if not ok:
        _failures.append(message)
    return ok


def section(title: str) -> None:
    print(f'\n{"=" * 62}\n{title}\n{"=" * 62}')


def test_no_onedragon_dependency() -> None:
    section('1. 独立版不导入外部自动化框架')
    check(
        'one_dragon' not in sys.modules and 'one_dragon_qt' not in sys.modules,
        '导入独立版后未加载外部自动化框架模块',
    )


def test_config_roundtrip(tmp_dir: Path) -> None:
    section('2. 独立配置读写')
    path = tmp_dir / 'config.yml'
    cfg = StandaloneConfig(path)
    check(path.exists(), '首次创建配置文件')
    check(cfg.action == 'update_all', '默认 action=update_all')
    check(
        cfg.enabled_games == ['nap_cn', 'hk4e_cn', 'hkrpg_cn', 'bh3_cn'],
        '默认启用四款游戏',
    )
    check(cfg.pushplus_enabled is False and cfg.wechat_enabled is False, '推送默认关闭')
    check(cfg.auto_exit_after_run is True, '运行结束后自动退出默认开启')
    check(
        cfg.log_level == DEFAULT_LOG_LEVEL == 'INFO'
        and cfg.log_retention_days == DEFAULT_LOG_RETENTION_DAYS == 14,
        '日志默认等级 INFO（普通），默认保留 14 天',
    )
    check(
        cfg.mihoyo_enabled is True
        and hasattr(cfg, 'azur_promilia_enabled')
        and hasattr(cfg, 'silver_palace_enabled'),
        '米哈游默认启用，新配置同时提供其它启动器开关',
    )
    check(
        hasattr(cfg, 'hypergryph_enabled')
        and cfg.hypergryph_games == [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD],
        '新配置包含鹰角启动器开关，并默认选中明日方舟和终末地',
    )
    check(cfg.button('start_game') == '开始游戏', '默认按钮文案存在')

    cfg.update('action', 'update_game')
    cfg.update('enabled_games', ['bh3_cn'])
    cfg.update('launcher_path', str(Path(__file__).resolve()))
    cfg.update('pushplus_enabled', True)
    cfg.update('pushplus_token', 'test-token')
    cfg.update('pushplus_topic', 'test-topic')
    cfg.update('notify_on_start', False)
    cfg.update('auto_exit_after_run', False)
    cfg.update('log_level', 'WARNING')
    cfg.update('log_retention_days', 30)
    cfg.update('mihoyo_enabled', True)
    cfg.update('azur_promilia_enabled', True)
    cfg.update('azur_promilia_launcher_path', str(Path(__file__).resolve()))
    cfg.update('silver_palace_enabled', True)
    cfg.update('silver_palace_launcher_path', str(Path(__file__).resolve()))
    cfg.update('hypergryph_enabled', True)
    cfg.update('hypergryph_launcher_path', str(Path(__file__).resolve()))

    reloaded = StandaloneConfig(path)
    check(reloaded.action == 'update_game', 'action 可持久化')
    check(reloaded.enabled_games == ['bh3_cn'], 'enabled_games 可持久化')
    check(reloaded.pushplus_enabled and reloaded.pushplus_token == 'test-token', 'PushPlus 配置可持久化')
    check(reloaded.pushplus_topic == 'test-topic', 'PushPlus 群组编码可持久化')
    check(reloaded.notify_on_start is False, '通知时机开关可持久化')
    check(reloaded.auto_exit_after_run is False, '自动退出开关可持久化')
    check(
        reloaded.log_level == 'WARNING' and reloaded.log_retention_days == 30,
        '日志等级和保留天数可持久化',
    )
    check(
        reloaded.mihoyo_enabled
        and reloaded.azur_promilia_enabled
        and reloaded.silver_palace_enabled
        and reloaded.hypergryph_enabled,
        '四个启动器的启用开关可以同时保存',
    )
    check(
        reloaded.enabled_launchers
        == [
            PROFILE_MIHOYO,
            PROFILE_AZUR_PROMILIA,
            PROFILE_SILVER_PALACE,
            PROFILE_HYPERGRYPH,
        ],
        '四个启动器在同一份配置中同时启用',
    )
    check(
        reloaded.test_target_label == '米哈游启动器 + 蓝色星原 + 白银之城 + 鹰角启动器',
        f'四组启用时测试推送标签完整，实得 {reloaded.test_target_label}',
    )
    check(reloaded.button('start_game') == '开始游戏', '重载后按钮默认值仍可用')


def test_run_log(tmp_dir: Path) -> None:
    section('2a. 运行日志：按时间命名、等级过滤、保留天数')
    log_dir = tmp_dir / 'logs'
    now = datetime(2027, 1, 2, 14, 5, 6).timestamp()
    stamp = datetime.fromtimestamp(now).strftime('%Y%m%d_%H%M%S')
    log = RunLog.create(log_dir, level='INFO', retention_days=7, now=now)
    check(
        log.path == log_dir / f'miyo-updater_{stamp}.log'
        and LOG_FILE_RE.match(log.path.name) is not None,
        f'日志文件由启动时间命名：{log.path.name}',
    )
    check(log.path.parent == log_dir and log.available, '日志写入指定目录且文件已打开')
    check(log.debug('DEBUG_DETAIL_SHOULD_HIDE') is False, 'INFO 级别过滤 DEBUG')
    check(log.info('INFO_MESSAGE_VISIBLE'), 'INFO 消息写入')
    check(log('普通消息通过 callable 写入'), '日志对象可直接作为核心流程的 log 回调')
    check(log('下载失败') and log.error('错误：无法启动'), '失败/异常消息映射到 WARNING/ERROR')
    log.close()
    text = log.path.read_text(encoding='utf-8')
    check('[INFO] 日志开始 | level=INFO retention_days=7' in text, '日志头部记录等级与保留天数')
    check('[INFO] INFO_MESSAGE_VISIBLE' in text, '文件中带时间戳与等级')
    check('DEBUG_DETAIL_SHOULD_HIDE' not in text, '被过滤的 DEBUG 不落盘')
    check('[WARNING] 下载失败' in text and '[ERROR] 错误：无法启动' in text, '警告与错误按等级标记')

    same_second = RunLog.create(log_dir, level='DEBUG', retention_days=7, now=now)
    check(
        same_second.path.name == f'miyo-updater_{stamp}_2.log',
        '同一秒再次启动时文件名加序号，不覆盖旧日志',
    )
    check(same_second.debug('DEBUG_VISIBLE_AT_DEBUG'), 'DEBUG 级别可输出调试消息')
    same_second.close()
    check('DEBUG_VISIBLE_AT_DEBUG' in same_second.path.read_text(encoding='utf-8'), '调试消息写入 DEBUG 级日志')

    error_log = RunLog.create(tmp_dir / 'level-logs', level='ERROR', now=now)
    check(
        not error_log.info('INFO_SHOULD_HIDE')
        and not error_log.warning('WARNING_SHOULD_HIDE')
        and error_log.error('ERROR_ONLY_VISIBLE'),
        'ERROR 级别仅保留错误',
    )
    error_log.set_level('DEBUG')
    check(error_log.info('INFO_AFTER_LEVEL_CHANGE'), '运行中切换等级立即生效')
    error_log.close()
    error_text = error_log.path.read_text(encoding='utf-8')
    check(
        'ERROR_ONLY_VISIBLE' in error_text
        and 'INFO_SHOULD_HIDE' not in error_text
        and 'WARNING_SHOULD_HIDE' not in error_text
        and 'INFO_AFTER_LEVEL_CHANGE' in error_text,
        'ERROR 级文件只包含允许的消息，提高等级后恢复输出',
    )
    check(
        infer_log_level('普通消息') == 'INFO'
        and infer_log_level('下载失败') == 'WARNING'
        and infer_log_level('运行异常：boom') == 'ERROR',
        '纯文本消息可映射为 INFO/WARNING/ERROR',
    )

    retention_dir = tmp_dir / 'retention'
    retention_dir.mkdir()
    old_log = retention_dir / 'miyo-updater_20200101_000000.log'
    old_log.write_text('old', encoding='utf-8')
    os.utime(old_log, (now - 8 * 86400, now - 8 * 86400))
    recent_log = retention_dir / 'miyo-updater_20270101_000000.log'
    recent_log.write_text('recent', encoding='utf-8')
    os.utime(recent_log, (now - 2 * 86400, now - 2 * 86400))
    unrelated_old = retention_dir / 'other-20200101.log'
    unrelated_old.write_text('unrelated', encoding='utf-8')
    os.utime(unrelated_old, (now - 30 * 86400, now - 30 * 86400))
    removed = purge_old_logs(retention_dir, 7, now=now)
    check(removed == [old_log], '按保留天数只删除过期的本程序日志')
    check(
        not old_log.exists() and recent_log.exists() and unrelated_old.exists(),
        '保留期内日志和非本程序日志不会被删除',
    )

    limited = StandaloneConfig(tmp_dir / 'log-config.yml')
    limited.log_level = 'debug'
    check(limited.log_level == 'DEBUG', '日志等级可设置为 DEBUG')
    limited.log_retention_days = 90
    check(limited.log_retention_days == 90, '日志保留天数可设置')
    try:
        limited.log_retention_days = 0
        rejected = False
    except ValueError:
        rejected = True
    check(rejected, '非法日志保留天数被拒绝')

    cli_cfg_path = tmp_dir / 'cli-log.yml'
    cli_cfg = StandaloneConfig(cli_cfg_path)
    cli_cfg.update('log_level', 'WARNING')
    cli_cfg.update('log_retention_days', 21)
    cli_log_dir = tmp_dir / 'cli-logs'
    with patch(
        'miyo_launcher_updater.standalone.run_log.default_log_dir',
        return_value=cli_log_dir,
    ):
        code = cli.main(['--config', str(cli_cfg_path), '--test-push'])
    cli_logs = list(cli_log_dir.glob('miyo-updater_*.log'))
    check(code == 1 and len(cli_logs) == 1, 'CLI --test-push 在程序目录生成一个日志文件')
    if cli_logs:
        cli_text = cli_logs[0].read_text(encoding='utf-8')
        check(
            'level=WARNING retention_days=21' in cli_text
            and '还没有配置可用的推送渠道' in cli_text,
            'CLI 日志使用配置的等级和保留天数，并记录推送结果',
        )


def test_azur_promilia_profile(tmp_dir: Path) -> None:
    section('2b. 蓝色星原：探测、文案与两个启动器同时配置')
    install_root = tmp_dir / 'AzurPromilia'
    for version in ('1.1.1.1', '1.2.0.0'):
        exe = install_root / version / 'launcher.exe'
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b'fake-launcher')
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[],
    ):
        detected = detect_azur_launcher_path()
        check(
            detected == str(install_root / '1.2.0.0' / 'launcher.exe'),
            f'自动探测选择最新版本目录，实得 {detected}',
        )
        cfg = StandaloneConfig(tmp_dir / 'combined.yml')
        check(
            cfg.enabled_launchers == [PROFILE_MIHOYO, PROFILE_AZUR_PROMILIA],
            f'新配置同时启用米哈游和蓝色星原，实得 {cfg.enabled_launchers}',
        )
        check(
            cfg.launcher_title == '米哈游启动器'
            and cfg.launcher_process == 'HYP'
            and cfg.button('start_game') == '开始游戏'
            and cfg.button('confirm_download') == '确认下载',
            '米哈游启动器的窗口/进程/按钮保持原值',
        )
        check(
            cfg.azur_promilia_launcher_path == detected,
            f'蓝色星原自动填入最新启动器路径，实得 {cfg.azur_promilia_launcher_path}',
        )
        check(
            cfg.azur_promilia_launcher_title == '蓝色星原：旅谣'
            and cfg.azur_promilia_launcher_process == 'launcher',
            '蓝色星原窗口标题和进程名独立配置',
        )
        azur = ProfileConfig(cfg, PROFILE_AZUR_PROMILIA)
        mihoyo = ProfileConfig(cfg, PROFILE_MIHOYO)
        check(
            azur.button('update_game') == '更新'
            and azur.button('start_game') == '启动游戏'
            and azur.button('pre_download') == '预下载'
            and azur.button('confirm_download') == '开始下载'
            and azur.button('launcher_later') == '稍后更新',
            '蓝色星原按钮文案映射正确',
        )
        check(
            azur.needs_game_arg is False
            and azur.match_launcher_exe_path is True
            and azur.background_screenshot is False,
            '蓝色星原不传 --game、按绝对路径匹配进程、强制前台截图',
        )
        check(
            '恢复更新' in azur.update_texts
            and '下载出错' in azur.retry_texts
            and '启动游戏' in azur.ready_texts,
            '蓝色星原的更新/重试/就绪文案独立于米哈游',
        )
        check(
            mihoyo.launcher_path != azur.launcher_path
            and mihoyo.button('update_game') == '更新游戏'
            and mihoyo.button('start_game') == '开始游戏',
            '同一配置中的米哈游视图仍使用自己的路径和文案',
        )
        check(
            cfg.test_target_label == '米哈游启动器 + 蓝色星原',
            f'同时启用时测试推送标签综合显示，实得 {cfg.test_target_label}',
        )

    # 旧版单选蓝色星原的配置迁移为两组同时启用，原蓝色星原路径不丢。
    legacy_path = tmp_dir / 'legacy-azur.yml'
    legacy_azur_path = str(install_root / '1.1.1.1' / 'launcher.exe')
    fake_hyp = tmp_dir / 'miHoYo Launcher' / 'launcher.exe'
    fake_hyp.parent.mkdir(parents=True, exist_ok=True)
    fake_hyp.write_bytes(b'fake-hyp')
    legacy_path.write_text(
        yaml.safe_dump(
            {
                'launcher_type': 'azur_promilia',
                'launcher_path': legacy_azur_path,
                'launcher_title': '蓝色星原：旅谣',
                'launcher_process': 'launcher',
            },
            allow_unicode=True,
        ),
        encoding='utf-8',
    )
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles.detect_launcher_path',
        return_value=str(fake_hyp),
    ):
        migrated = StandaloneConfig(legacy_path)
    raw_migrated_path = migrated.get('azur_promilia_launcher_path')
    check(
        migrated.mihoyo_enabled is True
        and migrated.azur_promilia_enabled is True
        and raw_migrated_path == legacy_azur_path,
        '旧版蓝色星原单选配置迁移为两组同时启用并保留蓝色星原路径',
    )
    check(
        migrated.launcher_title == '米哈游启动器'
        and migrated.launcher_process == 'HYP'
        and migrated.get('launcher_path') == str(fake_hyp)
        and migrated.azur_promilia_launcher_title == '蓝色星原：旅谣'
        and migrated.azur_promilia_launcher_process == 'launcher',
        '迁移后米哈游恢复默认字段，蓝色星原保留单选时的窗口/进程设置',
    )


def test_silver_palace_profile(tmp_dir: Path) -> None:
    section('2c. 白银之城：探测、按钮文案与三启动器共存')
    install_root = tmp_dir / 'SilverPalaceLauncherCN'
    install_root.mkdir(parents=True, exist_ok=True)
    launcher_exe = install_root / 'Launcher.exe'
    launcher_exe.write_bytes(b'fake-silver')
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[],
    ):
        detected = detect_silver_palace_launcher_path()
        cfg = StandaloneConfig(tmp_dir / 'silver.yml')
        check(
            detected == str(launcher_exe),
            f'白银之城自动探测根目录 Launcher.exe，实得 {detected}',
        )
        check(cfg.silver_palace_enabled is True, '检测到安装时新配置默认启用白银之城')
        check(
            cfg.silver_palace_launcher_path == str(launcher_exe)
            and cfg.silver_palace_launcher_title == '白银之城'
            and cfg.silver_palace_launcher_process == 'SilverPalaceLauncherCN',
            '白银之城路径/窗口标题/主进程名正确',
        )
        silver = ProfileConfig(cfg, PROFILE_SILVER_PALACE)
        check(
            silver.button('update_game') == '更新游戏'
            and silver.button('start_game') == '开始游戏'
            and silver.button('pre_download') == '预下载'
            and silver.button('confirm_download') == '确认'
            and silver.button('launcher_later') == '稍后'
            and silver.button('launcher_update_now') == '立即更新',
            '白银之城按钮/弹窗文案映射正确',
        )
        check(
            silver.needs_game_arg is False
            and silver.match_launcher_exe_path is False
            and 'SilverPalaceMonitorCN' in silver.extra_process_names,
            '白银之城不传 --game，并会同时结束独立的 Monitor 进程',
        )
        check(
            '继续下载' in silver.update_texts
            and '下载错误' in silver.retry_texts
            and '确定' in silver.confirm_download_texts
            and '开始游戏' in silver.ready_texts,
            '白银之城更新/重试/预下载确认/就绪文案完整',
        )
        check(
            cfg.enabled_launchers == [PROFILE_MIHOYO, PROFILE_SILVER_PALACE],
            f'白银之城可与米哈游同时启用（不依赖蓝色星原），实得 {cfg.enabled_launchers}',
        )
        check(silver.launcher_path == str(launcher_exe), '白银之城视图使用独立路径字段')

    # v1.9 旧配置没有白银之城开关：检测到安装后自动加入同组。
    old_path = tmp_dir / 'v19.yml'
    old_path.write_text(
        yaml.safe_dump(
            {
                'mihoyo_enabled': True,
                'azur_promilia_enabled': True,
                'launcher_path': str(Path(__file__).resolve()),
                'azur_promilia_launcher_path': str(Path(__file__).resolve()),
            },
            allow_unicode=True,
        ),
        encoding='utf-8',
    )
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[],
    ):
        migrated = StandaloneConfig(old_path)
    check(
        migrated.silver_palace_enabled is True
        and migrated.silver_palace_launcher_path == str(launcher_exe),
        '旧版配置升级后自动启用并填入白银之城启动器路径',
    )


def test_hypergryph_profile(tmp_dir: Path) -> None:
    section('2d. 鹰角启动器：明日方舟/终末地文案与同进程切换配置')
    install_root = tmp_dir / 'Hypergryph Launcher'
    install_root.mkdir(parents=True, exist_ok=True)
    launcher_exe = install_root / 'Launcher.exe'
    launcher_exe.write_bytes(b'fake-hypergryph')
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[],
    ):
        detected = detect_hypergryph_launcher_path()
        cfg = StandaloneConfig(tmp_dir / 'hypergryph.yml')
        check(
            detected == str(launcher_exe),
            f'鹰角启动器自动探测根目录 Launcher.exe，实得 {detected}',
        )
        check(cfg.hypergryph_enabled is True, '检测到鹰角启动器时新配置默认启用')
        check(
            cfg.hypergryph_launcher_path == str(launcher_exe)
            and cfg.hypergryph_launcher_title == '鹰角启动器'
            and cfg.hypergryph_launcher_process == 'Games.exe',
            '鹰角启动器路径/窗口标题/主进程名正确',
        )
        check(
            cfg.hypergryph_games == [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD],
            f'默认按顺序选中明日方舟、终末地，实得 {cfg.hypergryph_games}',
        )
        hg = ProfileConfig(cfg, PROFILE_HYPERGRYPH)
        check(
            hg.button('update_game') == '更新游戏'
            and hg.button('start_game') == '开始游戏'
            and hg.button('confirm_download') == '确认'
            and hg.button('launcher_later') == '稍后'
            and hg.button('launcher_update_now') == '立即更新',
            '鹰角启动器的更新/完成/确认/稍后人机文案映射正确',
        )
        check(
            hg.update_confirm_texts == ('确认',)
            and '下载失败' in hg.retry_texts
            and '校验失败' in hg.retry_texts
            and all(t in hg.ready_texts for t in ('开始游戏', '更新游戏', '下载中', '校验中', '解压中', '安装中')),
            '鹰角启动器支持点击「确认」、错误重试与各更新阶段状态文案',
        )
        check(
            hg.needs_game_arg is False
            and hg.profile.supports_predownload is False
            and [g.key for g in hg.switch_games]
            == [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD]
            and [g.name for g in hg.switch_games] == ['明日方舟', '终末地'],
            '鹰角启动器以侧边栏切换两个游戏且不传 --game',
        )
        check(
            [g.marker for g in hg.selected_switch_games] == ['明日方舟', '终末地']
            and hg.selected_switch_games[0].y_ratio
            < hg.selected_switch_games[1].y_ratio,
            '切换目标带页面标识，且明日方舟图标在终末地上方',
        )
        check(
            cfg.enabled_launchers == [PROFILE_MIHOYO, PROFILE_HYPERGRYPH],
            f'鹰角启动器可与米哈游同时启用，实得 {cfg.enabled_launchers}',
        )

    old_path = tmp_dir / 'v110.yml'
    old_path.write_text(
        yaml.safe_dump(
            {
                'mihoyo_enabled': True,
                'azur_promilia_enabled': True,
                'silver_palace_enabled': False,
                'launcher_path': str(Path(__file__).resolve()),
            },
            allow_unicode=True,
        ),
        encoding='utf-8',
    )
    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_hypergryph_install_roots',
        return_value=[install_root],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[],
    ), patch(
        'miyo_launcher_updater.standalone.profiles._iter_silver_palace_install_roots',
        return_value=[],
    ):
        migrated = StandaloneConfig(old_path)
    check(
        migrated.hypergryph_enabled is True
        and migrated.hypergryph_launcher_path == str(launcher_exe)
        and migrated.hypergryph_games == [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD],
        '旧版配置升级后自动启用鹰角启动器并选中两个游戏',
    )


def test_runner_no_update(tmp_dir: Path) -> None:
    section('3. 独立版运行动线')

    class FakeAuto:
        def __init__(self) -> None:
            self.relative_clicks: list[tuple[float, float]] = []

        def click_relative(self, x_ratio, y_ratio) -> bool:
            self.relative_clicks.append((x_ratio, y_ratio))
            return True

        def poll_texts(self, targets):
            return {target: ((0, 0), (10, 10)) for target in targets}

    class FakeSession:
        instances: list['FakeSession'] = []

        def __init__(self, cfg, log, ocr_func, should_stop) -> None:
            self.opened: list[str | None] = []
            self.closed = False
            self.auto = FakeAuto()
            self.cfg = cfg
            FakeSession.instances.append(self)

        def open(self, game=None) -> bool:
            self.opened.append(game)
            return True

        def wait_ui_ready(self) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    class FakeLauncherFlow:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self):
            return LauncherUpdateOutcome.ALREADY_LATEST

    class FakePreDownloadFlow:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def run(self):
            return UpdateOutcome.NO_UPDATE

    class FakeUpdateFlow:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self):
            return UpdateOutcome.NO_UPDATE

    path = tmp_dir / 'runner.yml'
    cfg = StandaloneConfig(path)
    cfg.update('action', 'update_all', save=False)
    cfg.update('enabled_games', ['bh3_cn'], save=False)
    cfg.update('azur_promilia_enabled', False, save=False)
    cfg.update('silver_palace_enabled', False, save=False)
    cfg.update('hypergryph_enabled', False, save=False)
    cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
    cfg.update('pushplus_enabled', False, save=False)
    cfg.update('wechat_enabled', False, save=False)
    logs: list[str] = []

    with (
        patch('miyo_launcher_updater.standalone.runner.LauncherSession', FakeSession),
        patch('miyo_launcher_updater.standalone.runner.LauncherSelfUpdateFlow', FakeLauncherFlow),
        patch('miyo_launcher_updater.standalone.runner.PreDownloadFlow', FakePreDownloadFlow),
        patch('miyo_launcher_updater.standalone.runner.GameUpdateFlow', FakeUpdateFlow),
        patch('miyo_launcher_updater.standalone.runner.sleep_with_stop', return_value=True),
    ):
        result = run_update(cfg, ocr_func=lambda _image: [], log=logs.append)

    session = FakeSession.instances[-1]
    check(result.success is True and not result.aborted, '无更新时独立运行成功')
    check(len(result.results) == 3, f'记录启动器 + 崩坏3预下载/更新 3 项，实得 {len(result.results)}')
    check(session.opened == [None, 'bh3_cn'], f'按「启动器→崩坏3」打开会话，实得 {session.opened}')
    check(session.closed is True, '没有预下载时结束时关闭启动器')
    check(any('执行汇总' in line for line in logs), '输出执行汇总日志')

    # 四个启动器同一次运行：米哈游 → 蓝色星原 → 白银之城 → 鹰角，共用一次汇总。
    both_cfg = StandaloneConfig(tmp_dir / 'runner-both.yml')
    fake_azur = tmp_dir / 'AzurPromilia' / '1.1.1.1' / 'launcher.exe'
    fake_azur.parent.mkdir(parents=True, exist_ok=True)
    fake_azur.write_bytes(b'fake-azur')
    fake_silver = tmp_dir / 'SilverPalaceLauncherCN' / 'Launcher.exe'
    fake_silver.parent.mkdir(parents=True, exist_ok=True)
    fake_silver.write_bytes(b'fake-silver')
    fake_hyper = tmp_dir / 'Hypergryph Launcher' / 'Launcher.exe'
    fake_hyper.parent.mkdir(parents=True, exist_ok=True)
    fake_hyper.write_bytes(b'fake-hyper')
    both_cfg.update('mihoyo_enabled', True, save=False)
    both_cfg.update('azur_promilia_enabled', True, save=False)
    both_cfg.update('silver_palace_enabled', True, save=False)
    both_cfg.update('hypergryph_enabled', True, save=False)
    both_cfg.update(
        'hypergryph_games', [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD], save=False
    )
    both_cfg.update('action', 'update_all', save=False)
    both_cfg.update('enabled_games', ['bh3_cn'], save=False)
    both_cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
    both_cfg.update('azur_promilia_launcher_path', str(fake_azur), save=False)
    both_cfg.update('silver_palace_launcher_path', str(fake_silver), save=False)
    both_cfg.update('hypergryph_launcher_path', str(fake_hyper), save=False)
    both_cfg.update('pushplus_enabled', False, save=False)
    both_cfg.update('wechat_enabled', False, save=False)
    FakeSession.instances.clear()
    both_logs: list[str] = []
    with (
        patch('miyo_launcher_updater.standalone.runner.LauncherSession', FakeSession),
        patch('miyo_launcher_updater.standalone.runner.LauncherSelfUpdateFlow', FakeLauncherFlow),
        patch('miyo_launcher_updater.standalone.runner.PreDownloadFlow', FakePreDownloadFlow),
        patch('miyo_launcher_updater.standalone.runner.GameUpdateFlow', FakeUpdateFlow),
        patch('miyo_launcher_updater.standalone.runner.sleep_with_stop', return_value=True),
    ):
        both_result = run_update(both_cfg, ocr_func=lambda _image: [], log=both_logs.append)
    check(both_result.success is True, '四个启动器同时无更新时运行成功')
    check(len(FakeSession.instances) == 4, '同一次运行按顺序创建四个启动器会话')
    hyper_session = None
    if len(FakeSession.instances) == 4:
        mihoyo_session, azur_session, silver_session, hyper_session = FakeSession.instances
        check(
            mihoyo_session.opened == [None, 'bh3_cn'],
            f'米哈游会话仍传 --game=bh3_cn，实得 {mihoyo_session.opened}',
        )
        check(
            azur_session.opened == [None, None],
            f'蓝色星原会话不传 --game，实得 {azur_session.opened}',
        )
        check(
            silver_session.opened == [None, None],
            f'白银之城会话不传 --game，实得 {silver_session.opened}',
        )
        check(mihoyo_session.cfg.profile.key == PROFILE_MIHOYO, '米哈游会话使用米哈游配置视图')
        check(azur_session.cfg.profile.key == PROFILE_AZUR_PROMILIA, '蓝色星原会话使用蓝色星原配置视图')
        check(
            silver_session.cfg.profile.key == PROFILE_SILVER_PALACE,
            '白银之城会话使用白银之城配置视图',
        )
        check(
            hyper_session.opened == [None, None],
            f'鹰角启动器更新阶段与游戏阶段各启动一次，实得 {hyper_session.opened}',
        )
        check(hyper_session.cfg.profile.key == PROFILE_HYPERGRYPH, '鹰角会话使用鹰角配置视图')
        check(
            len(hyper_session.auto.relative_clicks) == 2,
            '两个鹰角游戏只点击两次侧边栏，不重新启动启动器',
        )
    check(
        [item['title'] for item in both_result.results]
        == [
            '更新启动器',
            '崩坏3 预下载',
            '崩坏3 更新游戏',
            '蓝色星原启动器',
            '蓝色星原 预下载',
            '蓝色星原 更新游戏',
            '白银之城启动器',
            '白银之城 预下载',
            '白银之城 更新游戏',
            '鹰角启动器',
            '明日方舟 更新游戏',
            '终末地 更新游戏',
        ],
        f'一次运行同时记录四套结果，实得 {[i["title"] for i in both_result.results]}',
    )
    check(
        sum('执行汇总' in line for line in both_logs) == 1,
        '四个启动器只产生一份执行汇总日志',
    )
    check(
        any('步骤 1：更新蓝色星原启动器自身' in line for line in both_logs),
        '同一日志中包含蓝色星原启动器更新步骤',
    )
    check(
        any('步骤 1：更新白银之城启动器自身' in line for line in both_logs),
        '同一日志中包含白银之城启动器更新步骤',
    )
    check(
        any('已切换到「明日方舟」' in line for line in both_logs)
        and any('已切换到「终末地」' in line for line in both_logs),
        '日志确认鹰角启动器依次切换到明日方舟和终末地',
    )


def test_runner_success_queues_and_flushes(tmp_dir: Path) -> None:
    section('3b. 独立运行成功路径：通知暂存并在结束 flush 一次')

    class FakeAuto:
        def click_relative(self, x_ratio, y_ratio) -> bool:
            return True

        def poll_texts(self, targets):
            return {target: ((0, 0), (10, 10)) for target in targets}

    class FakeSession:
        def __init__(self, cfg, log, ocr_func, should_stop) -> None:
            self.auto = FakeAuto()
            self.closed = False

        def open(self, game=None) -> bool:
            return True

        def wait_ui_ready(self) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    class FakeLauncherFlow:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self):
            return LauncherUpdateOutcome.ALREADY_LATEST

    class FakeUpdateFlow:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self):
            return None

        def poll(self):
            return UpdateOutcome.COMPLETED

    class RecordingNotifier:
        instances: list['RecordingNotifier'] = []

        def __init__(self, cfg, log) -> None:
            self.pending: list[tuple] = []
            self.flushed: list[list[tuple]] = []
            self.reset_calls = 0
            RecordingNotifier.instances.append(self)

        def reset(self) -> None:
            self.reset_calls += 1

        def notify(self, target, title, content='', image=None, kind='info') -> bool:
            self.pending.append((target, title, content, kind))
            return True

        def flush(self) -> bool:
            self.flushed.append(list(self.pending))
            self.pending.clear()
            return True

    path = tmp_dir / 'runner-success.yml'
    cfg = StandaloneConfig(path)
    cfg.update('action', 'update_game', save=False)
    cfg.update('enabled_games', ['bh3_cn'], save=False)
    cfg.update('mihoyo_enabled', True, save=False)
    cfg.update('azur_promilia_enabled', True, save=False)
    cfg.update('silver_palace_enabled', True, save=False)
    cfg.update('hypergryph_enabled', True, save=False)
    cfg.update(
        'hypergryph_games', [HYPERGRYPH_ARKNIGHTS, HYPERGRYPH_ENDFIELD], save=False
    )
    cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
    cfg.update('azur_promilia_launcher_path', str(Path(__file__).resolve()), save=False)
    cfg.update('silver_palace_launcher_path', str(Path(__file__).resolve()), save=False)
    cfg.update('hypergryph_launcher_path', str(Path(__file__).resolve()), save=False)
    logs: list[str] = []

    with (
        patch('miyo_launcher_updater.standalone.runner.LauncherSession', FakeSession),
        patch('miyo_launcher_updater.standalone.runner.LauncherSelfUpdateFlow', FakeLauncherFlow),
        patch('miyo_launcher_updater.standalone.runner.GameUpdateFlow', FakeUpdateFlow),
        patch('miyo_launcher_updater.standalone.runner.TargetNotifier', RecordingNotifier),
        patch('miyo_launcher_updater.standalone.runner.sleep_with_stop', return_value=True),
    ):
        result = run_update(cfg, ocr_func=lambda _image: [], log=logs.append)

    notifier = RecordingNotifier.instances[-1]
    check(result.success is True and result.aborted is False, '游戏更新成功后独立运行返回成功')
    check(notifier.reset_calls == 1, '开始运行重置通知器一次')
    check(len(notifier.flushed) == 1, '结束时只 flush 一次')
    events = notifier.flushed[0]
    check(
        events
        == [
            ('bh3_cn', '检测到崩坏3可更新，已开始下载', '', 'start'),
            ('bh3_cn', '崩坏3 更新游戏 完成', '', 'finish'),
            (PROFILE_AZUR_PROMILIA, '检测到蓝色星原可更新，已开始下载', '', 'start'),
            (PROFILE_AZUR_PROMILIA, '蓝色星原 更新游戏 完成', '', 'finish'),
            (PROFILE_SILVER_PALACE, '检测到白银之城可更新，已开始下载', '', 'start'),
            (PROFILE_SILVER_PALACE, '白银之城 更新游戏 完成', '', 'finish'),
            (HYPERGRYPH_ARKNIGHTS, '检测到明日方舟可更新，已开始下载', '', 'start'),
            (HYPERGRYPH_ARKNIGHTS, '明日方舟 更新游戏 完成', '', 'finish'),
            (HYPERGRYPH_ENDFIELD, '检测到终末地可更新，已开始下载', '', 'start'),
            (HYPERGRYPH_ENDFIELD, '终末地 更新游戏 完成', '', 'finish'),
        ],
        f'四个启动器的开始与完成事件合并入同一轮汇总，实得 {events}',
    )
    check(
        len(RecordingNotifier.instances) == 1,
        '四个启动器共用一个通知器实例',
    )
    check(not any('截图' in str(event) for event in events), '独立版本轮汇总不携带截图')


def test_cli_test_push_without_channel(tmp_dir: Path) -> None:
    section('4. CLI 测试推送（未配置渠道时不联网）')
    path = tmp_dir / 'cli.yml'
    StandaloneConfig(path)
    code = cli.main(['--config', str(path), '--test-push'])
    check(code == 1, '未配置推送渠道时 CLI 返回失败而不崩溃')


def test_rapidocr() -> None:
    section('5. 独立 RapidOCR 可识别中文按钮')
    try:
        from PIL import Image, ImageDraw, ImageFont

        font_path = Path(r'C:\Windows\Fonts\msyh.ttc')
        if not font_path.exists():
            print('[跳过] 本机没有微软雅黑字体，无法生成中文测试图')
            return
        from miyo_launcher_updater.standalone.ocr import RapidOcrFunc

        image = Image.new('RGB', (800, 260), 'white')
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(str(font_path), 52)
        draw.text((60, 40), '开始游戏', font=font, fill='black')
        draw.text((60, 150), '更新游戏', font=font, fill='black')
        lines = RapidOcrFunc()(image)
        texts = [line.text for line in lines]
        check(any('开始游戏' in text for text in texts), f'识别出「开始游戏」，实得 {texts}')
        check(any('更新游戏' in text for text in texts), f'识别出「更新游戏」，实得 {texts}')
    except Exception as exc:
        check(False, f'独立 OCR 测试异常：{type(exc).__name__}: {exc}')
        import traceback

        traceback.print_exc()


def main() -> int:
    print('米游启动器更新助手 —— 独立版测试')
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        temp_dir = Path(temp)
        test_no_onedragon_dependency()
        test_config_roundtrip(temp_dir)
        test_run_log(temp_dir)
        test_azur_promilia_profile(temp_dir)
        test_silver_palace_profile(temp_dir)
        test_hypergryph_profile(temp_dir)
        test_runner_no_update(temp_dir)
        test_runner_success_queues_and_flushes(temp_dir)
        test_cli_test_push_without_channel(temp_dir)
        test_rapidocr()

    print(f'\n{"=" * 62}\n测试结果\n{"=" * 62}')
    if _failures:
        print(f'{FAIL} 共 {len(_failures)} 项未通过：')
        for item in _failures:
            print(f'  · {item}')
        return 1
    print(f'{PASS} 全部用例通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
