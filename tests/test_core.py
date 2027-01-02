"""插件核心层单元测试（不需要安装一条龙）。

只测不依赖 ``one_dragon`` 的纯逻辑：按钮匹配语义、坐标换算、推送分组、
微信图片压缩、OCR 结果适配。

运行::

    python tests/test_core.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from miyo_launcher_updater.core import consts  # noqa: E402
from miyo_launcher_updater.core.automation import LauncherAutomation, OcrLine  # noqa: E402
from miyo_launcher_updater.core.capture import Shot  # noqa: E402
from miyo_launcher_updater.core.consts import (  # noqa: E402
    Action,
    LauncherUpdateOutcome,
    UpdateOutcome,
)
from miyo_launcher_updater.core.notify import (  # noqa: E402
    SUMMARY_TITLE,
    TargetNotifier,
)
from miyo_launcher_updater.core.ocr_adapter import build_ocr_func  # noqa: E402
from miyo_launcher_updater.core.wechat import (  # noqa: E402
    MAX_IMAGE_BYTES,
    WeChatWorkBot,
    compress_image,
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


def _quiet(_message: str) -> None:
    pass


# ---------------------------------------------------------------- 结果语义


def test_outcome_semantics() -> None:
    section('1. 操作结果语义（无更新不打扰）')

    check(UpdateOutcome.COMPLETED.success, 'COMPLETED 视为成功')
    check(not UpdateOutcome.NO_UPDATE.success, 'NO_UPDATE 不视为成功')
    check(UpdateOutcome.NO_UPDATE.silent, 'NO_UPDATE 静默（不推送）')
    check(UpdateOutcome.CANCELLED.silent, 'CANCELLED 静默（不推送）')
    check(not UpdateOutcome.TIMEOUT.silent, 'TIMEOUT 需要推送')
    check(not UpdateOutcome.FAILED.silent, 'FAILED 需要推送')
    check(not UpdateOutcome.COMPLETED.silent, 'COMPLETED 需要推送')

    check(
        UpdateOutcome.NO_UPDATE.message(Action.UPDATE_GAME) == '已是最新版本，无需更新',
        'NO_UPDATE 文案正确',
    )
    check(
        UpdateOutcome.NO_UPDATE.message(Action.PRE_DOWNLOAD) == '当前没有可预下载的版本',
        'NO_UPDATE 预下载文案正确',
    )
    check(
        '12.0' in UpdateOutcome.TIMEOUT.message(Action.UPDATE_GAME, 12.0),
        'TIMEOUT 文案包含超时小时数',
    )

    check(
        LauncherUpdateOutcome.ALREADY_LATEST.detail.startswith('米哈游启动器已是最新'),
        '启动器「已是最新」文案正确',
    )


# ---------------------------------------------------------------- 匹配语义


def test_text_match() -> None:
    section('2. 按钮文字匹配语义（全等 vs 包含）')

    automation = LauncherAutomation('demo', ocr_func=lambda _img: [], logger=_quiet)

    ok, matched = automation.is_text_match('更新游戏', ['更新游戏'], include=False)
    check(ok and matched == '更新游戏', '全等匹配：完整相同即命中')

    ok, _ = automation.is_text_match('立即更新游戏', ['更新游戏'], include=False)
    check(not ok, '全等匹配：多字不命中（避免误点「立即更新游戏」）')

    ok, _ = automation.is_text_match('更新游戏 ', ['更新游戏'], include=False)
    check(not ok, '全等匹配：带空格不命中（不做自动去空格）')

    ok, matched = automation.is_text_match('立即更新游戏', ['更新游戏'], include=True)
    check(ok and matched == '更新游戏', '包含匹配：include=True 时子串命中')

    ok, _ = automation.is_text_match('开始游戏', ('更新游戏', '开始游戏'), include=False)
    check(ok, '元组目标：任意一个相等即命中')


def test_coordinate_mapping() -> None:
    section('3. 坐标换算（截图内坐标 → 屏幕坐标）')

    # 模拟：客户区在屏幕 (300, 200)，截图被缩放到 0.5
    shot = Shot(
        image=None,
        pos=(300, 200, 960, 540),
        scale=0.5,
        background=True,
    )
    automation = LauncherAutomation('demo', ocr_func=lambda _img: [], logger=_quiet)
    automation.screenshot = shot

    box = ((100, 50), (300, 50), (300, 90), (100, 90))
    top_left, bottom_right = automation.calculate_text_position(box)
    check(top_left == (300 + 200, 200 + 100), f'左上角换算正确，实得 {top_left}')
    check(bottom_right == (300 + 600, 200 + 180), f'右下角换算正确，实得 {bottom_right}')

    center = automation.calculate_click_position((top_left, bottom_right))
    check(center == (300 + 400, 200 + 140), f'点击点取元素中心，实得 {center}')

    # 缩放为 1 且偏移为 0 时应原样返回
    shot2 = Shot(image=None, pos=(0, 0, 1600, 900), scale=1.0, background=False)
    automation.screenshot = shot2
    tl2, br2 = automation.calculate_text_position(box)
    check(tl2 == (100, 50) and br2 == (300, 90), '缩放 1.0 时坐标不变')

    check(shot.to_screen(200, 100) == (700, 400), 'Shot.to_screen 换算正确')


def test_poll_texts_offline() -> None:
    section('4. 单次截图多目标判定（不重复 OCR）')

    lines = [
        OcrLine('更新游戏', 0.99, ((10, 10), (110, 10), (110, 40), (10, 40))),
        OcrLine('开始游戏', 0.98, ((10, 60), (110, 60), (110, 90), (10, 90))),
    ]
    calls = {'n': 0}

    def fake_ocr(_img) -> list[OcrLine]:
        calls['n'] += 1
        return lines

    automation = LauncherAutomation('demo', ocr_func=fake_ocr, logger=_quiet)
    automation.screenshot = Shot(image=None, pos=(0, 0, 800, 600), scale=1.0)

    # 直接复用一次 OCR 结果做多目标查找
    automation.perform_ocr()
    hits = {}
    for target in ('更新游戏', '开始游戏', '预下载'):
        tl, br = automation.find_text_in_last_result(target)
        if tl and br:
            hits[target] = (tl, br)

    check(calls['n'] == 1, f'一次截图只跑一次 OCR，实得 {calls["n"]} 次')
    check(set(hits) == {'更新游戏', '开始游戏'}, f'多目标命中正确，实得 {set(hits)}')
    check(
        automation.calculate_click_position(hits['更新游戏']) == (60, 25),
        '命中目标的点击点正确',
    )


# ---------------------------------------------------------------- 推送分组


class FakeConfig:
    def __init__(
        self,
        enabled: bool = True,
        key: str = 'global-key',
        targets: dict | None = None,
        pushplus_enabled: bool = False,
        pushplus_token: str = '',
        pushplus_topic: str = '',
        pushplus_targets: dict | None = None,
    ) -> None:
        self.wechat_enabled = enabled
        self.wechat_key = key
        self.wechat_webhook_url = ''
        self.pushplus_enabled = pushplus_enabled
        self.pushplus_token = pushplus_token
        self.pushplus_topic = pushplus_topic
        self.notify_on_start = True
        self.notify_on_finish = True
        self.notify_on_error = True
        self.attach_screenshot = False
        self._targets = targets or {}
        self._pushplus_targets = pushplus_targets or {}

    def wechat_target(self, target: str):
        return self._targets.get(target, (False, '', ''))

    def pushplus_target(self, target: str):
        return self._pushplus_targets.get(target, (False, '', ''))


class FakeBot:
    def __init__(self, success: bool = True) -> None:
        self.sent: list[tuple] = []
        self.success = success

    @property
    def configured(self) -> bool:
        return True

    def send(self, title: str, content: str = '', image=None) -> bool:
        self.sent.append((title, content, image))
        return self.success


def test_notify_routing() -> None:
    section('5. 按目标分发机器人（目标独立 > 全局默认）')

    cfg = FakeConfig(
        targets={
            'nap_cn': (True, 'nap-key', ''),
            'hkrpg_cn': (True, 'star-key', ''),
            'bh3_cn': (True, 'hi3-key', ''),
        }
    )
    notifier = TargetNotifier(cfg, _quiet)

    check(notifier.bot_for('nap_cn').key == 'nap-key', '绝区零使用独立 key')
    check(notifier.bot_for('hkrpg_cn').key == 'star-key', '星穹铁道使用独立 key')
    check(notifier.bot_for('bh3_cn').key == 'hi3-key', '崩坏3使用独立 key')
    check(notifier.bot_for('hk4e_cn').key == 'global-key', '原神回退到全局默认 key')
    check(
        notifier.bot_for('launcher').key == 'global-key',
        '启动器回退到全局默认 key',
    )

    # 关闭总开关后不应有任何机器人
    off = TargetNotifier(FakeConfig(enabled=False), _quiet)
    check(off.bot_for('nap_cn') is None, '总开关关闭时不推送')

    # 只填了 key 但目标未启用 → 回退全局
    fallback_cfg = FakeConfig(targets={'nap_cn': (False, 'nap-key', '')})
    fallback = TargetNotifier(fallback_cfg, _quiet)
    check(
        fallback.bot_for('nap_cn').key == 'global-key',
        '目标 enabled=False 时不使用它，回退全局',
    )


def test_pushplus_routing() -> None:
    section('5b. PushPlus 按目标分发（目标独立 > 全局默认）')

    cfg = FakeConfig(
        enabled=False,
        pushplus_enabled=True,
        pushplus_token='global-token',
        pushplus_topic='global-topic',
        pushplus_targets={
            'bh3_cn': (True, 'bh3-token', 'bh3-topic'),
        },
    )
    notifier = TargetNotifier(cfg, _quiet)

    check(notifier.bot_for('bh3_cn') is None, '企业微信关闭时不会创建企业微信机器人')
    bh3_bot = notifier.pushplus_bot_for('bh3_cn')
    check(
        bh3_bot is not None
        and bh3_bot.token == 'bh3-token'
        and bh3_bot.topic == 'bh3-topic',
        '崩坏3使用独立的 PushPlus token 与群组编码',
    )
    global_bot = notifier.pushplus_bot_for('nap_cn')
    check(
        global_bot is not None
        and global_bot.token == 'global-token'
        and global_bot.topic == 'global-topic',
        '未单独配置的目标回退全局 PushPlus token 与群组编码',
    )

    # 目标启用但没填 token → 回退全局
    fallback = TargetNotifier(
        FakeConfig(
            enabled=False,
            pushplus_enabled=True,
            pushplus_token='global-token',
            pushplus_targets={'hk4e_cn': (True, '', '')},
        ),
        _quiet,
    )
    check(
        fallback.pushplus_bot_for('hk4e_cn').token == 'global-token',
        '目标 PushPlus 启用但无 token 时回退全局',
    )

    # 只需要目标独立 token 时，可以不填全局 token
    target_only = TargetNotifier(
        FakeConfig(
            enabled=False,
            pushplus_enabled=True,
            pushplus_targets={'bh3_cn': (True, 'bh3-token', '')},
        ),
        _quiet,
    )
    check(
        target_only.pushplus_bot_for('bh3_cn').token == 'bh3-token',
        '仅配置目标独立 token 也能使用 PushPlus',
    )
    check(
        target_only.pushplus_bot_for('nap_cn') is None,
        '全局 token 为空时未单独配置的目标不推送',
    )

    off = TargetNotifier(
        FakeConfig(enabled=False, pushplus_enabled=False, pushplus_token='token'),
        _quiet,
    )
    check(off.pushplus_bot_for('bh3_cn') is None, 'PushPlus 总开关关闭时不推送')


def test_notify_queue_and_flush() -> None:
    section('6. 推送开关、暂存与纯文字汇总')

    cfg = FakeConfig(enabled=True, key='', targets={'nap_cn': (True, 'k', '')})
    notifier = TargetNotifier(cfg, _quiet)
    bot = FakeBot()
    notifier._bots['nap_cn'] = bot

    check(notifier.notify('nap_cn', '开始下载', kind='start') is True, 'start 状态已记入汇总')
    check(len(bot.sent) == 0, '触发时先暂存，不立即发送')

    cfg.notify_on_start = False
    check(notifier.notify('nap_cn', '开始下载', kind='start') is False, 'start 关闭时不入队')

    cfg.notify_on_finish = False
    check(notifier.notify('nap_cn', '完成', kind='finish') is False, 'finish 关闭时不入队')

    # info 不受开关限制
    cfg.notify_on_start = False
    cfg.notify_on_finish = False
    cfg.notify_on_error = False
    check(notifier.notify('nap_cn', '信息', kind='info') is True, 'info 不受开关限制')

    # 即使开启截图，汇总也只发一条纯文字：标题、正文合并，不携带图片
    cfg.attach_screenshot = True
    cfg.notify_on_finish = True
    check(
        notifier.notify(
            'nap_cn', '完成', '全部完成', image=b'PNGDATA', kind='finish'
        )
        is True,
        'finish 状态已记入汇总',
    )
    check(len(bot.sent) == 0, 'flush 前仍然没有发送')

    check(notifier.flush() is True, 'flush 返回发送成功')
    check(len(bot.sent) == 1, f'多条状态合并为一条消息，实得 {len(bot.sent)} 条')
    title, content, image = bot.sent[0]
    check(title == SUMMARY_TITLE, f'汇总标题正确，实得 {title!r}')
    check(image is None, '企业微信汇总不携带图片')
    check('本次运行共记录 3 条状态' in content, '汇总正文包含状态条数')
    check(
        '1. 开始下载' in content
        and '2. 信息' in content
        and '3. 完成：全部完成' in content,
        f'汇总按顺序包含全部状态，实得 {content!r}',
    )

    check(notifier.flush() is False, '重复 flush 返回 False')
    check(len(bot.sent) == 1, '重复 flush 不会重复发送')

    check(notifier.notify('nap_cn', '尚未发送的状态', kind='info') is True, '可再次入队')
    notifier.reset()
    check(notifier.flush() is False, 'reset 会清空上一轮未发送状态')

    none_notifier = TargetNotifier(
        FakeConfig(enabled=False, key='', pushplus_enabled=False),
        _quiet,
    )
    check(
        none_notifier.notify('bh3_cn', '不会发送', kind='info') is False,
        '没有任何渠道时不入队',
    )
    check(none_notifier.flush() is False, '没有任何渠道时 flush 返回 False')


def test_merged_summary_delivery() -> None:
    section('6b. 运行汇总：一次运行一条、只选一个渠道、纯文字')

    all_targets = consts.ALL_TARGETS
    cfg = FakeConfig(
        enabled=True,
        key='',
        targets={target: (True, 'wechat-key', '') for target in all_targets},
        pushplus_enabled=True,
        pushplus_targets={target: (True, 'push-token', '') for target in all_targets},
    )
    notifier = TargetNotifier(cfg, _quiet)
    wechat_bots = {}
    pushplus_bots = {}
    for target in all_targets:
        wechat_bots[target] = FakeBot()
        pushplus_bots[target] = FakeBot()
        notifier._bots[target] = wechat_bots[target]
        notifier._pushplus_bots[target] = pushplus_bots[target]

    notifier.notify(
        'launcher',
        '检测到米哈游启动器可更新，已开始下载',
        kind='start',
    )
    notifier.notify(
        'bh3_cn',
        '检测到崩坏3可更新，已开始下载',
        image=b'PNGDATA',
        kind='start',
    )
    notifier.notify(
        'bh3_cn',
        '崩坏3 更新游戏 完成',
        image=b'PNGDATA',
        kind='finish',
    )
    check(
        sum(len(bot.sent) for bot in pushplus_bots.values()) == 0
        and sum(len(bot.sent) for bot in wechat_bots.values()) == 0,
        '所有事件先暂存，触发时不发送',
    )

    check(notifier.flush() is True, '运行结束时汇总发送成功')
    pushplus_total = sum(len(bot.sent) for bot in pushplus_bots.values())
    wechat_total = sum(len(bot.sent) for bot in wechat_bots.values())
    check(pushplus_total == 1, f'多个目标、多条事件只通过 PushPlus 发一条，实得 {pushplus_total}')
    check(wechat_total == 0, f'同时配置企业微信时不再重复发送，实得 {wechat_total}')

    title, content, image = pushplus_bots['launcher'].sent[0]
    check(title == SUMMARY_TITLE, '汇总使用统一标题')
    check(image is None, 'PushPlus 汇总不携带图片')
    check(
        '本次运行共记录 3 条状态' in content
        and '生成时间：' in content
        and '检测到米哈游启动器可更新，已开始下载' in content
        and '检测到崩坏3可更新，已开始下载' in content
        and '崩坏3 更新游戏 完成' in content,
        '一条正文包含全部事件',
    )

    # 全局配置优先于目标独立配置
    global_cfg = FakeConfig(
        enabled=False,
        key='',
        pushplus_enabled=True,
        pushplus_token='global-token',
        pushplus_targets={'launcher': (True, 'target-token', '')},
    )
    global_notifier = TargetNotifier(global_cfg, _quiet)
    global_fake = FakeBot()
    global_notifier._build_global_pushplus_bot = lambda: global_fake
    global_notifier.notify('bh3_cn', '全局汇总目标测试', kind='info')
    check(global_notifier.flush() is True, '使用全局 PushPlus 配置发送汇总')
    check(
        len(global_fake.sent) == 1 and global_fake.sent[0][0] == SUMMARY_TITLE,
        '全局 PushPlus 配置优先于目标独立配置',
    )

    # 没有可用 PushPlus 配置时，回退到企业微信，同样只发一条
    fallback_cfg = FakeConfig(
        enabled=True,
        key='',
        targets={target: (True, 'wechat-key', '') for target in all_targets},
        pushplus_enabled=True,
        pushplus_token='',
        pushplus_targets={},
    )
    fallback = TargetNotifier(fallback_cfg, _quiet)
    fallback_wechat = {}
    for target in all_targets:
        fallback_wechat[target] = FakeBot()
        fallback._bots[target] = fallback_wechat[target]
        fallback._pushplus_bots[target] = None
    fallback.notify('bh3_cn', '崩坏3 更新游戏 完成', kind='finish')
    fallback.notify('launcher', '米哈游启动器：已更新完成', kind='finish')
    check(fallback.flush() is True, '企业微信回退发送成功')
    fallback_total = sum(len(bot.sent) for bot in fallback_wechat.values())
    check(fallback_total == 1, f'回退企业微信时也只发一条，实得 {fallback_total}')
    title, content, image = fallback_wechat['launcher'].sent[0]
    check(title == SUMMARY_TITLE and image is None, '企业微信回退同样为纯文字汇总')
    check('本次运行共记录 2 条状态' in content, '回退企业微信的正文同样合并两条状态')

    # 优先渠道发送失败时也不改发企业微信，避免一次运行发出两处
    failing_cfg = FakeConfig(
        enabled=True,
        key='',
        targets={target: (True, 'wechat-key', '') for target in all_targets},
        pushplus_enabled=True,
        pushplus_targets={target: (True, 'push-token', '') for target in all_targets},
    )
    failing = TargetNotifier(failing_cfg, _quiet)
    failing_wechat = {}
    for target in all_targets:
        failing._bots[target] = FakeBot()
        failing_wechat[target] = failing._bots[target]
        failing._pushplus_bots[target] = FakeBot(success=False)
    failing.notify('bh3_cn', '崩坏3 更新游戏 完成', kind='finish')
    check(failing.flush() is False, '汇总发送失败时 flush 返回 False')
    check(
        sum(len(bot.sent) for bot in failing_wechat.values()) == 0,
        'PushPlus 失败后不会改发企业微信导致重复',
    )


def test_single_test_push() -> None:
    section('6c. 测试推送只发送一条')

    all_targets = consts.ALL_TARGETS
    all_cfg = FakeConfig(
        enabled=True,
        targets={target: (True, 'wechat-key', '') for target in all_targets},
        pushplus_enabled=True,
        pushplus_targets={target: (True, 'push-token', '') for target in all_targets},
    )
    all_notifier = TargetNotifier(all_cfg, _quiet)
    wechat_bots = {}
    pushplus_bots = {}
    for target in all_targets:
        wechat_bots[target] = FakeBot()
        pushplus_bots[target] = FakeBot()
        all_notifier._bots[target] = wechat_bots[target]
        all_notifier._pushplus_bots[target] = pushplus_bots[target]
    result = all_notifier.test_once()
    check(
        result == ('米哈游启动器 · PushPlus', True),
        f'测试推送优先选择 PushPlus 并返回渠道说明，实得 {result}',
    )
    pushplus_total = sum(len(bot.sent) for bot in pushplus_bots.values())
    wechat_total = sum(len(bot.sent) for bot in wechat_bots.values())
    check(pushplus_total == 1, f'只通过 PushPlus 发送一条，实得 {pushplus_total} 条')
    check(wechat_total == 0, f'同时启用企业微信时也不重复发送，实得 {wechat_total} 条')
    test_title, test_content, _image = pushplus_bots['launcher'].sent[0]
    check(
        test_title.startswith('【测试】米哈游启动器 · PushPlus · '),
        f'PushPlus 测试标题包含渠道与唯一时间，实得 {test_title!r}',
    )
    check(
        '发送时间：' in test_content,
        'PushPlus 测试正文包含发送时间，避免被判为相同内容',
    )

    # 兼容旧列表接口，但现在返回的列表也最多只有一条结果
    for target in all_targets:
        all_notifier._pushplus_bots[target] = FakeBot()
    outcomes = all_notifier.test_all()
    check(len(outcomes) == 1, f'test_all 兼容接口最多返回一条，实得 {len(outcomes)}')
    check(
        outcomes[0][0].endswith('· PushPlus') and outcomes[0][1] is True,
        '单条测试结果包含选中的 PushPlus 渠道',
    )

    # 没有 PushPlus 时回退到企业微信，同样只发一条
    wechat_cfg = FakeConfig(enabled=True, key='', pushplus_enabled=False)
    wechat_notifier = TargetNotifier(wechat_cfg, _quiet)
    single_wechat_bots = {}
    for target in all_targets:
        single_wechat_bots[target] = FakeBot()
        wechat_notifier._bots[target] = single_wechat_bots[target]
        wechat_notifier._pushplus_bots[target] = None
    result = wechat_notifier.test_once()
    check(result == ('米哈游启动器', True), f'只配置企业微信时测试渠道正确，实得 {result}')
    wechat_total = sum(len(bot.sent) for bot in single_wechat_bots.values())
    check(wechat_total == 1, f'仅企业微信时也只发送一条，实得 {wechat_total} 条')

    # 没有任何可用渠道 → 不发送并返回 None
    none_notifier = TargetNotifier(
        FakeConfig(enabled=False, key='', pushplus_enabled=False),
        _quiet,
    )
    check(none_notifier.test_once() is None, '没有可用渠道时 test_once 返回 None')


# ---------------------------------------------------------------- 微信推送


def test_wechat_payload() -> None:
    section('7. 企业微信机器人报文')

    bot = WeChatWorkBot(key='abc123')
    check(bot.configured, 'key 模式下 configured=True')
    check(
        bot._url() == 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc123',
        'webhook URL 拼接正确',
    )
    check(not WeChatWorkBot().configured, '空配置时 configured=False')
    check(
        WeChatWorkBot(webhook_url='https://x/y?key=1')._url() == 'https://x/y?key=1',
        '完整 webhook_url 优先于 key',
    )


def test_pushplus_payload() -> None:
    section('7b. PushPlus 请求报文与返回处理')

    from unittest.mock import MagicMock, patch

    from miyo_launcher_updater.core.pushplus import PUSHPLUS_SEND_URL, PushPlusBot

    response = MagicMock()
    response.json.return_value = {'code': 200, 'msg': '请求成功', 'data': 'flow-id'}
    logs: list[str] = []
    with patch(
        'miyo_launcher_updater.core.pushplus.requests.post',
        return_value=response,
    ) as post:
        ok = PushPlusBot(
            token=' token-123 ',
            topic=' group-1 ',
            logger=logs.append,
        ).send('更新完成', '游戏已更新到最新版本', image_bytes=b'PNGDATA')

    check(ok is True, 'code=200 时视为 PushPlus 已受理')
    post.assert_called_once()
    check(post.call_args.args[0] == PUSHPLUS_SEND_URL, '使用 PushPlus 官方 HTTPS 接口')
    payload = post.call_args.kwargs.get('json', {})
    check(
        payload
        == {
            'token': 'token-123',
            'title': '更新完成',
            'content': '游戏已更新到最新版本',
            'template': 'txt',
            'topic': 'group-1',
        },
        f'POST JSON 包含 token/title/content/template/topic，实得 {payload}',
    )
    check('base64' not in payload and 'image' not in payload, 'PushPlus 报文不携带本地图片')
    check(post.call_args.kwargs.get('timeout') == 20.0, 'HTTP 请求设置了超时')

    # 不填 topic、正文为空时，只发送标题并以标题作为 content 兜底
    response = MagicMock()
    response.json.return_value = {'code': 200}
    with patch(
        'miyo_launcher_updater.core.pushplus.requests.post',
        return_value=response,
    ) as post:
        ok = PushPlusBot(token='token-123').send('只有标题')
    payload = post.call_args.kwargs.get('json', {})
    check(ok is True, 'title-only 消息也能发送')
    check(
        payload
        == {
            'token': 'token-123',
            'title': '只有标题',
            'content': '只有标题',
            'template': 'txt',
        },
        f'无 topic 时不附带 topic，空正文用标题兜底，实得 {payload}',
    )

    # 独立测试方法同样带唯一时间，并保留真正的换行
    response = MagicMock()
    response.json.return_value = {'code': 200}
    with patch(
        'miyo_launcher_updater.core.pushplus.requests.post',
        return_value=response,
    ) as post:
        ok = PushPlusBot(token='token-123').test()
    payload = post.call_args.kwargs.get('json', {})
    check(
        ok is True
        and '发送时间：' in payload.get('content', '')
        and '\n发送时间：' in payload.get('content', ''),
        'PushPlusBot.test 的测试消息包含时间并正确换行',
    )

    # 空 token 不发网络请求
    with patch(
        'miyo_launcher_updater.core.pushplus.requests.post'
    ) as post:
        ok = PushPlusBot(token='   ').send('标题')
    check(ok is False and not post.called, '空 token 时不发请求并返回 False')

    # 业务码非 200：确定性拒绝不重试；日志同时包含 msg 和 data，不包含 token
    response = MagicMock()
    response.json.return_value = {
        'code': 999,
        'msg': '服务端验证错误',
        'data': '请勿频繁推送相同内容',
    }
    logs = []
    with patch(
        'miyo_launcher_updater.core.pushplus.requests.post',
        return_value=response,
    ) as post:
        ok = PushPlusBot(token='secret-token', logger=logs.append).send(
            '标题', '正文', retries=2
        )
    check(ok is False, 'code 非 200 时返回 False')
    check(post.call_count == 1, 'PushPlus 业务拒绝不重试，避免放大频率限制')
    check(
        any(
            '999' in line
            and '服务端验证错误' in line
            and '请勿频繁推送相同内容' in line
            for line in logs
        ),
        '拒绝日志同时包含 code、msg 和 data 具体原因',
    )
    check(all('secret-token' not in line for line in logs), '失败日志不泄露 PushPlus token')

    # 网络异常仍按 retries 重试，最终返回 False 而不是抛出到更新流程
    logs = []
    with (
        patch(
            'miyo_launcher_updater.core.pushplus.requests.post',
            side_effect=RuntimeError('network down'),
        ) as post,
        patch('miyo_launcher_updater.core.pushplus.time.sleep') as sleep,
    ):
        ok = PushPlusBot(token='token-123', logger=logs.append).send(
            '标题', '正文', retries=2
        )
    check(ok is False, '网络异常时 PushPlus 返回 False')
    check(post.call_count == 2, f'网络异常时按 retries 重试，实得 {post.call_count} 次')
    sleep.assert_called_once_with(1.5)
    check(any('network down' in line for line in logs), '网络异常会写日志')


def test_wechat_image_compress() -> None:
    section('8. 企业微信图片体积压缩')

    from PIL import Image

    image = Image.new('RGB', (1600, 900), (240, 240, 240))
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    png = buffer.getvalue()

    check(len(png) <= MAX_IMAGE_BYTES, f'测试图本身未超限（{len(png)} 字节）')
    check(compress_image(png) == png, '未超限时原样返回，不做无谓重编码')
    check(compress_image(b'') is None, '空数据返回 None')

    # 构造一张必然超限的随机噪声图
    import random

    noise = Image.new('RGB', (2400, 1400))
    noise.putdata(
        [
            (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
            for _ in range(2400 * 1400)
        ]
    )
    buffer = io.BytesIO()
    noise.save(buffer, format='PNG')
    big = buffer.getvalue()
    compressed = compress_image(big)

    check(len(big) > MAX_IMAGE_BYTES, f'构造的超限图体积 {len(big)} 字节')
    check(compressed is not None, '超限图仍返回可用数据')
    check(
        compressed is not None and len(compressed) <= MAX_IMAGE_BYTES,
        f'压缩后满足企业微信 2MB 限制（{len(compressed) if compressed else 0} 字节）',
    )


# ---------------------------------------------------------------- OCR 适配


class _FakeMatchResult:
    def __init__(self, text: str, x: int, y: int, w: int, h: int, score: float) -> None:
        self.data = text
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.confidence = score


class _FakeMatchResultList(list):
    pass


class _FakeOcr:
    def __init__(self) -> None:
        self.calls = 0

    def run_ocr(self, image, threshold=None):
        self.calls += 1
        return {
            '更新游戏': _FakeMatchResultList(
                [_FakeMatchResult('更新游戏', 100, 200, 120, 40, 0.987)]
            ),
            '开始游戏': _FakeMatchResultList(
                [_FakeMatchResult('开始游戏', 300, 400, 120, 40, 0.95)]
            ),
        }


class _FakeCtx:
    def __init__(self) -> None:
        self.ocr = _FakeOcr()


def test_ocr_adapter() -> None:
    section('9. OCR 适配（一条龙 run_ocr → OcrLine）')

    from PIL import Image

    ctx = _FakeCtx()
    ocr_func = build_ocr_func(ctx, _quiet)
    lines = ocr_func(Image.new('RGB', (800, 600)))

    check(len(lines) == 2, f'解析出 2 行文字，实得 {len(lines)}')
    check(all(isinstance(line, OcrLine) for line in lines), '每项都是 OcrLine')

    by_text = {line.text: line for line in lines}
    check('更新游戏' in by_text, '保留 OCR 原始文本')
    check(abs(by_text['更新游戏'].score - 0.987) < 1e-6, '保留置信度')

    box = by_text['更新游戏'].box
    check(box[0] == (100, 200), f'左上角由 x/y 得到，实得 {box[0]}')
    check(box[2] == (220, 240), f'右下角由 x+w / y+h 得到，实得 {box[2]}')

    # 适配后的坐标可直接交给 automation 换算
    automation = LauncherAutomation('demo', ocr_func=ocr_func, logger=_quiet)
    automation.screenshot = Shot(
        image=Image.new('RGB', (800, 600)), pos=(50, 60, 800, 600), scale=1.0
    )
    automation.perform_ocr()
    hit = automation.find_text_in_last_result('更新游戏')
    check(hit[0] is not None, '适配后的结果能在 automation 中命中')
    if hit[0] is not None:
        check(
            automation.calculate_click_position(hit) == (50 + 160, 60 + 220),
            f'命中点换算正确，实得 {automation.calculate_click_position(hit)}',
        )

    # 传进去的不是合法图片时，适配层应优雅返回空列表而不是抛异常
    check(build_ocr_func(ctx, _quiet)(None) == [], '非法图片返回空列表而不抛异常')


def test_consts_sanity() -> None:
    section('10. 常量自洽性')

    check(
        list(consts.GAMES) == ['nap_cn', 'hk4e_cn', 'hkrpg_cn', 'bh3_cn'],
        '游戏顺序为 绝区零/原神/星穹铁道/崩坏3',
    )
    check(consts.ALL_TARGETS[0] == 'launcher', '推送目标首个是启动器')
    check(len(consts.ALL_TARGETS) == 5, '共 5 个推送目标')
    check(
        consts.GAMES['bh3_cn']
        == {'name': '崩坏3', 'full_name': '崩坏3（国服）', 'process_name': 'BH3'},
        '崩坏3使用 bh3_cn、BH3.exe 进程名',
    )
    check(set(consts.DEFAULT_BUTTONS) >= {'update_game', 'start_game', 'pre_download'}, '关键按钮齐全')
    check(
        set(consts.BUTTON_LABELS) == set(consts.DEFAULT_BUTTONS),
        '每个按钮都有中文说明',
    )
    check('开始游戏' in consts.UI_READY_TEXTS, '就绪判定包含「开始游戏」')
    check(
        all(meta['name'] and meta['full_name'] for meta in consts.GAMES.values()),
        '每个游戏都有名称',
    )


def test_azur_update_aliases() -> None:
    section('10b. 蓝色星原更新按钮别名（更新/恢复更新/下载出错）')

    from miyo_launcher_updater.core.flows import GameUpdateFlow

    class AliasConfig:
        update_game_timeout_h = 1.0
        update_texts = ('恢复更新', '已暂停')
        retry_texts = ('下载出错', '恢复更新', '已暂停')

        def button(self, key):
            return {
                'update_game': '更新',
                'start_game': '启动游戏',
                'retry': '重试',
            }[key]

    class FakeAuto:
        def __init__(self, hits):
            self.hits = hits
            self.clicked = []
            self.polled = []

        def poll_texts(self, targets):
            self.polled.append(tuple(targets))
            return {
                text: ((index * 20, 0), (index * 20 + 10, 10))
                for index, text in enumerate(targets)
                if text in self.hits
            }

        def click_element_with_pos(self, coords):
            self.clicked.append(coords)
            return True

    auto = FakeAuto({'恢复更新'})
    flow = GameUpdateFlow(cfg=AliasConfig(), auto=auto, log=_quiet, should_stop=lambda: False)
    check(flow.start() is None, '「恢复更新」会作为更新入口被点击')
    check(auto.clicked == [((20, 0), (30, 10))], '点击的是恢复更新按钮位置')

    auto.hits = {'下载出错'}
    check(flow.poll() is None, '等待期间识别「下载出错」并重试而不是当成功')
    check(len(auto.clicked) == 2, '下载出错按钮被点击')

    auto.hits = {'启动游戏'}
    check(flow.poll() is UpdateOutcome.COMPLETED, '出现「启动游戏」视为更新完成')


def test_silver_pre_download_aliases() -> None:
    section('10c. 白银之城预下载确认文案（确认/确定/开始下载）')

    from unittest.mock import patch

    from miyo_launcher_updater.core.flows import PreDownloadFlow

    class SilverConfig:
        confirm_download_texts = ('确定', '开始下载', '立即下载')

        def button(self, key):
            return {
                'pre_download': '预下载',
                'confirm_download': '确认',
            }[key]

    class FakeAuto:
        def __init__(self):
            self.hits = {'预下载', '确认'}
            self.clicked_targets = []
            self.clicked_positions = []

        def click_element(self, target, find_type='text'):
            self.clicked_targets.append(target)
            return target in self.hits

        def poll_texts(self, targets):
            return {
                text: ((index * 20, 0), (index * 20 + 10, 10))
                for index, text in enumerate(targets)
                if text in self.hits
            }

        def click_element_with_pos(self, coords):
            self.clicked_positions.append(coords)
            return True

    auto = FakeAuto()
    flow = PreDownloadFlow(
        cfg=SilverConfig(),
        auto=auto,
        log=_quiet,
        should_stop=lambda: False,
    )
    with patch(
        'miyo_launcher_updater.core.flows.sleep_with_stop', return_value=True
    ):
        outcome = flow.run()
    check(outcome is UpdateOutcome.COMPLETED, '识别到白银之城预下载弹窗的「确认」并开始')
    check(auto.clicked_targets == ['预下载'], '先点击白银之城主界面的「预下载」')
    check(auto.clicked_positions == [((0, 0), (10, 10))], '点击弹窗中的确认按钮')


def test_hypergryph_update_confirmation() -> None:
    section('10d. 鹰角启动器：更新游戏 → 点击确认 → 等待开始游戏')

    from unittest.mock import patch

    from miyo_launcher_updater.core.flows import GameUpdateFlow

    class HyperConfig:
        update_game_timeout_h = 1.0
        update_confirm_texts = ('确认',)
        update_texts = ()
        retry_texts = ('重试', '下载失败', '更新失败', '确认')

        def button(self, key):
            return {
                'update_game': '更新游戏',
                'start_game': '开始游戏',
                'retry': '重试',
            }[key]

    class ConfirmAuto:
        def __init__(self):
            self.hits = {'更新游戏'}
            self.clicks = []

        def poll_texts(self, targets):
            return {
                text: ((index * 20, 0), (index * 20 + 10, 10))
                for index, text in enumerate(targets)
                if text in self.hits
            }

        def click_element_with_pos(self, coords):
            self.clicks.append(coords)
            if len(self.clicks) == 1:
                self.hits = {'确认'}
            elif len(self.clicks) == 2:
                self.hits = {'开始游戏'}
            return True

    auto = ConfirmAuto()
    flow = GameUpdateFlow(
        cfg=HyperConfig(), auto=auto, log=_quiet, should_stop=lambda: False
    )
    with patch(
        'miyo_launcher_updater.core.flows.sleep_with_stop', return_value=True
    ):
        started = flow.start()
        confirmed = flow.poll()
    check(started is None, '识别到主按钮「更新游戏」并点击')
    check(len(auto.clicks) == 2, '更新后立即点击弹窗的「确认」，不是等到下一轮长间隔')
    check(confirmed is UpdateOutcome.COMPLETED, '确认后出现「开始游戏」判定更新完成')


def test_launcher_start_argument() -> None:
    section('11. 启动参数（崩坏3 → --game=bh3_cn）')

    from unittest.mock import patch

    from miyo_launcher_updater.core.launcher_ctrl import LauncherController

    path = str(Path(__file__).resolve())
    logs: list[str] = []
    launcher = LauncherController(path=path, logger=logs.append)

    import os

    with (
        patch.dict(os.environ, {'ELECTRON_RUN_AS_NODE': '1'}),
        patch('miyo_launcher_updater.core.launcher_ctrl.subprocess.Popen') as popen,
    ):
        started = launcher.start('bh3_cn')

    command = popen.call_args.args[0] if popen.call_args else []
    check(started, '启动器启动调用返回成功')
    check(
        command == [path, '--game=bh3_cn'],
        f'崩坏3启动命令为 launcher.exe --game=bh3_cn，实得 {command}',
    )
    check(
        any('--game=bh3_cn' in line for line in logs),
        '启动日志记录了 --game=bh3_cn',
    )
    launch_env = popen.call_args.kwargs.get('env', {}) if popen.call_args else {}
    check(
        'ELECTRON_RUN_AS_NODE' not in launch_env,
        '启动 Electron 启动器前移除 ELECTRON_RUN_AS_NODE，避免被当作 Node 立即退出',
    )

    # Popen 失败时会回退到 os.startfile；回退路径也不能丢掉 --game 参数。
    fallback_logs: list[str] = []
    fallback = LauncherController(path=path, logger=fallback_logs.append)
    with (
        patch(
            'miyo_launcher_updater.core.launcher_ctrl.subprocess.Popen',
            side_effect=OSError('test fallback'),
        ),
        patch(
            'miyo_launcher_updater.core.launcher_ctrl.os.startfile',
            create=True,
        ) as startfile,
    ):
        fallback_started = fallback.start('bh3_cn')

    check(fallback_started, 'Popen 失败时 shell 回退仍返回成功')
    check(
        startfile.call_args is not None
        and startfile.call_args.kwargs.get('arguments') == '--game=bh3_cn',
        'shell 回退同样传递 --game=bh3_cn',
    )


def main() -> int:
    print('米游启动器更新助手 —— 核心层测试（无需安装一条龙）')

    test_outcome_semantics()
    test_text_match()
    test_coordinate_mapping()
    test_poll_texts_offline()
    test_notify_routing()
    test_pushplus_routing()
    test_notify_queue_and_flush()
    test_merged_summary_delivery()
    test_single_test_push()
    test_wechat_payload()
    test_pushplus_payload()
    test_wechat_image_compress()
    test_ocr_adapter()
    test_consts_sanity()
    test_azur_update_aliases()
    test_silver_pre_download_aliases()
    test_hypergryph_update_confirmation()
    test_launcher_start_argument()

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
