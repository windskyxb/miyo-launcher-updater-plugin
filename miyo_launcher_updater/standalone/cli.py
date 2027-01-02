"""独立可执行程序的命令行入口。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..core import consts
from ..core.notify import TargetNotifier
from .config import (
    ACTION_LABELS,
    ACTION_OPTIONS,
    StandaloneConfig,
    default_config_path,
)
from .runner import _console_log, run_update
from .run_log import RunLog

STANDALONE_VERSION = '2.1.0'


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='miyo-updater',
        description='米游启动器更新助手 · 独立版',
    )
    parser.add_argument('--config', metavar='PATH', help='配置文件路径')
    parser.add_argument('--version', action='store_true', help='显示版本后退出')
    parser.add_argument('--init-config', action='store_true', help='创建默认配置并显示路径')
    parser.add_argument('--gui', action='store_true', help='打开图形界面')
    parser.add_argument('--run', action='store_true', help='按当前配置执行更新（不打开界面）')
    parser.add_argument('--test-push', action='store_true', help='只发送一条测试推送')
    parser.add_argument('--self-test', action='store_true', help='检查本地 OCR 是否可用后退出')
    parser.add_argument(
        '--action',
        choices=ACTION_OPTIONS,
        help='临时覆盖运行模式（不写入配置文件）',
    )
    parser.add_argument(
        '--game',
        action='append',
        choices=list(consts.GAMES),
        help='临时只处理指定游戏，可重复传入；如 --game bh3_cn',
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f'米游启动器更新助手 独立版 {STANDALONE_VERSION}')
        return 0

    if args.self_test:
        return _self_test()

    config_path = Path(args.config).expanduser().resolve() if args.config else default_config_path()
    if args.init_config:
        try:
            cfg = StandaloneConfig(config_path)
        except Exception as exc:
            print(f'创建配置失败：{exc}', file=sys.stderr)
            return 1
        print(f'配置文件：{cfg.file_path}')
        return 0

    wants_cli = bool(
        args.run
        or args.test_push
        or args.action
        or args.game
    )
    if args.gui or not wants_cli:
        try:
            from .gui import launch_gui
        except Exception as exc:
            print(f'图形界面不可用：{exc}', file=sys.stderr)
            return 1
        try:
            launch_gui(config_path)
            return 0
        except Exception as exc:
            print(f'图形界面启动失败：{exc}', file=sys.stderr)
            return 1

    try:
        cfg = StandaloneConfig(config_path)
    except Exception as exc:
        print(f'读取配置失败：{exc}', file=sys.stderr)
        return 1

    if args.action:
        cfg.update('action', args.action, save=False)
    if args.game:
        cfg.update('enabled_games', list(dict.fromkeys(args.game)), save=False)

    app_log = RunLog.create(
        level=cfg.log_level,
        retention_days=cfg.log_retention_days,
        console_sink=_console_log,
    )
    try:
        if app_log.open_error is not None:
            app_log.error(
                f'无法写入日志文件：{app_log.path}（{app_log.open_error}）'
            )
        if args.test_push:
            try:
                result = TargetNotifier(cfg, app_log).test_once()
            except Exception as exc:
                app_log.error(f'测试推送异常：{exc}')
                return 1
            if result is None:
                app_log.warning('还没有配置可用的推送渠道（PushPlus 或企业微信）')
                return 1
            label, passed = result
            app_log.info(f'测试推送：{label}{"✅" if passed else "❌"}')
            return 0 if passed else 1

        result = run_update(cfg, log=app_log)
        return 0 if result.success else 1
    finally:
        app_log.close()


def _self_test() -> int:
    """打包后自检：确认本地 OCR 模型可加载并识别中文按钮。"""
    try:
        from PIL import Image, ImageDraw, ImageFont

        from .ocr import RapidOcrFunc

        font_path = None
        for candidate in (
            r'C:\Windows\Fonts\msyh.ttc',
            r'C:\Windows\Fonts\simhei.ttf',
        ):
            if Path(candidate).exists():
                font_path = candidate
                break
        if font_path is None:
            print('自检失败：未找到可用的中文测试字体', file=sys.stderr)
            return 1
        image = Image.new('RGB', (800, 360), 'white')
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(font_path, 52)
        draw.text((60, 30), '开始游戏', font=font, fill='black')
        draw.text((60, 140), '更新游戏', font=font, fill='black')
        draw.text((60, 250), '预下载', font=font, fill='black')
        lines = RapidOcrFunc(_console_log)(image)
        texts = [line.text for line in lines]
        passed = (
            any('开始游戏' in text for text in texts)
            and any('更新游戏' in text for text in texts)
            and any('预下载' in text for text in texts)
        )
        if not passed:
            print(f'自检失败：OCR 结果不符合预期 {texts}', file=sys.stderr)
            return 1
        print(f'独立版自检通过：本地 OCR 识别正常 {texts}')
        return 0
    except Exception as exc:
        print(f'自检失败：{type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
