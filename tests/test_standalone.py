"""独立运行版测试：不需要安装一条龙。"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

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
    PROFILE_AZUR_PROMILIA,
    PROFILE_MIHOYO,
    detect_azur_launcher_path,
)
from miyo_launcher_updater.standalone.runner import run_update  # noqa: E402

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
    section('1. 独立版不导入一条龙')
    check(
        'one_dragon' not in sys.modules and 'one_dragon_qt' not in sys.modules,
        '导入 standalone 后未加载 one_dragon / one_dragon_qt',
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
    check(cfg.button('start_game') == '开始游戏', '默认按钮文案存在')

    cfg.update('action', 'update_game')
    cfg.update('enabled_games', ['bh3_cn'])
    cfg.update('launcher_path', str(Path(__file__).resolve()))
    cfg.update('pushplus_enabled', True)
    cfg.update('pushplus_token', 'test-token')
    cfg.update('pushplus_topic', 'test-topic')
    cfg.update('notify_on_start', False)
    cfg.update('auto_exit_after_run', False)

    reloaded = StandaloneConfig(path)
    check(reloaded.action == 'update_game', 'action 可持久化')
    check(reloaded.enabled_games == ['bh3_cn'], 'enabled_games 可持久化')
    check(reloaded.pushplus_enabled and reloaded.pushplus_token == 'test-token', 'PushPlus 配置可持久化')
    check(reloaded.pushplus_topic == 'test-topic', 'PushPlus 群组编码可持久化')
    check(reloaded.notify_on_start is False, '通知时机开关可持久化')
    check(reloaded.auto_exit_after_run is False, '自动退出开关可持久化')
    check(reloaded.button('start_game') == '开始游戏', '重载后按钮默认值仍可用')


def test_azur_promilia_profile(tmp_dir: Path) -> None:
    section('2b. 蓝色星原：启动器探测、文案与配置')
    install_root = tmp_dir / 'AzurPromilia'
    for version in ('1.1.1.1', '1.2.0.0'):
        exe = install_root / version / 'launcher.exe'
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b'fake-launcher')
    cfg = StandaloneConfig(tmp_dir / 'azur.yml')
    check(cfg.launcher_type == PROFILE_MIHOYO, '旧配置默认仍是米哈游启动器')

    with patch(
        'miyo_launcher_updater.standalone.profiles._iter_azur_install_roots',
        return_value=[install_root],
    ):
        cfg.launcher_type = PROFILE_AZUR_PROMILIA
        detected = detect_azur_launcher_path()

    check(
        detected == str(install_root / '1.2.0.0' / 'launcher.exe'),
        f'自动探测选择最新版本目录，实得 {detected}',
    )
    check(cfg.launcher_type == PROFILE_AZUR_PROMILIA, '可切换为蓝色星原配置')
    check(cfg.launcher_title == '蓝色星原：旅谣', '蓝色星原窗口标题正确')
    check(cfg.launcher_process == 'launcher', '蓝色星原进程名为 launcher')
    check(
        cfg.launcher_path == detected,
        f'切换配置时自动填入蓝色星原启动器路径，实得 {cfg.launcher_path}',
    )
    check(cfg.needs_game_arg is False, '蓝色星原启动器不需要 --game 参数')
    check(cfg.match_launcher_exe_path is True, '只能结束该安装路径下的 launcher.exe')
    check(cfg.primary_target == PROFILE_AZUR_PROMILIA, '通知目标使用蓝色星原标签')
    check(
        cfg.button('update_game') == '更新'
        and cfg.button('start_game') == '启动游戏'
        and cfg.button('pre_download') == '预下载'
        and cfg.button('confirm_download') == '开始下载'
        and cfg.button('launcher_later') == '稍后更新',
        '蓝色星原按钮文案映射正确',
    )
    check(
        '恢复更新' in cfg.update_texts and '已暂停' in cfg.update_texts,
        '更新入口包含恢复/暂停后的继续按钮',
    )
    check(
        '下载出错' in cfg.retry_texts and '恢复更新' in cfg.retry_texts,
        '等待更新时可识别蓝色星原的出错/恢复按钮',
    )
    check('启动游戏' in cfg.ready_texts and '更新' in cfg.ready_texts, '就绪文案包含蓝色星原按钮')

    reloaded = StandaloneConfig(tmp_dir / 'azur.yml')
    check(reloaded.launcher_type == PROFILE_AZUR_PROMILIA, 'launcher_type 可持久化')
    check(reloaded.button('start_game') == '启动游戏', '重载后仍是蓝色星原按钮文案')

    with patch(
        'miyo_launcher_updater.standalone.profiles.detect_launcher_path',
        return_value=None,
    ):
        cfg.launcher_type = PROFILE_MIHOYO
    check(
        cfg.launcher_type == PROFILE_MIHOYO
        and cfg.launcher_title == '米哈游启动器'
        and cfg.launcher_process == 'HYP'
        and cfg.button('update_game') == '更新游戏'
        and cfg.button('start_game') == '开始游戏'
        and cfg.button('confirm_download') == '确认下载',
        '切回米哈游后恢复其窗口/进程/按钮文案',
    )


def test_runner_no_update(tmp_dir: Path) -> None:
    section('3. 独立运行动线（不依赖一条龙）')

    class FakeSession:
        instances: list['FakeSession'] = []

        def __init__(self, cfg, log, ocr_func, should_stop) -> None:
            self.opened: list[str | None] = []
            self.closed = False
            self.auto = object()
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
    cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
    cfg.update('pushplus_enabled', False, save=False)
    cfg.update('wechat_enabled', False, save=False)
    logs: list[str] = []

    with (
        patch('miyo_launcher_updater.standalone.runner.LauncherSession', FakeSession),
        patch('miyo_launcher_updater.standalone.runner.LauncherSelfUpdateFlow', FakeLauncherFlow),
        patch('miyo_launcher_updater.standalone.runner.PreDownloadFlow', FakePreDownloadFlow),
        patch('miyo_launcher_updater.standalone.runner.GameUpdateFlow', FakeUpdateFlow),
    ):
        result = run_update(cfg, ocr_func=lambda _image: [], log=logs.append)

    session = FakeSession.instances[-1]
    check(result.success is True and not result.aborted, '无更新时独立运行成功')
    check(len(result.results) == 3, f'记录启动器 + 崩坏3预下载/更新 3 项，实得 {len(result.results)}')
    check(session.opened == [None, 'bh3_cn'], f'按「启动器→崩坏3」打开会话，实得 {session.opened}')
    check(session.closed is True, '没有预下载时结束时关闭启动器')
    check(any('执行汇总' in line for line in logs), '输出执行汇总日志')

    # 蓝色星原：单启动器、不带 --game，自定义文案与日志目标
    azur_cfg = StandaloneConfig(tmp_dir / 'runner-azur.yml')
    azur_cfg.update('launcher_type', 'azur_promilia', save=False)
    azur_cfg.update('action', 'update_all', save=False)
    azur_cfg.update('enabled_games', [], save=False)
    azur_cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
    azur_cfg.update('pushplus_enabled', False, save=False)
    azur_cfg.update('wechat_enabled', False, save=False)
    FakeSession.instances.clear()
    azur_logs: list[str] = []
    with (
        patch('miyo_launcher_updater.standalone.runner.LauncherSession', FakeSession),
        patch('miyo_launcher_updater.standalone.runner.LauncherSelfUpdateFlow', FakeLauncherFlow),
        patch('miyo_launcher_updater.standalone.runner.PreDownloadFlow', FakePreDownloadFlow),
        patch('miyo_launcher_updater.standalone.runner.GameUpdateFlow', FakeUpdateFlow),
    ):
        azur_result = run_update(azur_cfg, ocr_func=lambda _image: [], log=azur_logs.append)
    azur_session = FakeSession.instances[-1]
    check(azur_result.success is True, '蓝色星原无更新时运行成功')
    check(
        azur_session.opened == [None, None],
        f'蓝色星原启动与游戏流程都不传 --game，实得 {azur_session.opened}',
    )
    check(
        [item['title'] for item in azur_result.results]
        == ['更新启动器', '蓝色星原 预下载', '蓝色星原 更新游戏'],
        f'蓝色星原结果标题正确，实得 {[i["title"] for i in azur_result.results]}',
    )
    check(
        any('步骤 1：更新蓝色星原启动器自身' in line for line in azur_logs),
        '蓝色星原日志名称正确',
    )


def test_runner_success_queues_and_flushes(tmp_dir: Path) -> None:
    section('3b. 独立运行成功路径：通知暂存并在结束 flush 一次')

    class FakeSession:
        def __init__(self, cfg, log, ocr_func, should_stop) -> None:
            self.auto = object()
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
    cfg.update('launcher_path', str(Path(__file__).resolve()), save=False)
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
        ],
        f'开始与完成事件合并入同一轮汇总，实得 {events}',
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
    print('米游启动器更新助手 —— 独立运行版测试（不依赖一条龙）')
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        temp_dir = Path(temp)
        test_no_onedragon_dependency()
        test_config_roundtrip(temp_dir)
        test_azur_promilia_profile(temp_dir)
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
