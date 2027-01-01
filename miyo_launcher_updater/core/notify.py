"""按推送目标分发通知。

每次运行中产生的更新状态先暂存在内存里，运行结束时合并成**一条纯文字汇总**，
并且只通过一个渠道发送：优先 PushPlus，没有可用 PushPlus 配置时再使用企业微信。
汇总优先发到全局默认配置；未配置全局时，使用第一个可用的目标独立配置。

配置通过 duck-typing 注入（见 :class:`TargetNotifier` 的 ``cfg`` 说明），
这样本模块不依赖一条龙的 ``ApplicationConfig`` 实现。
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Optional

from .consts import ALL_TARGETS, TARGET_LABELS
from .pushplus import PushPlusBot
from .wechat import WeChatWorkBot

CHANNEL_PUSHPLUS = 'pushplus'
CHANNEL_WECHAT = 'wechat'
CHANNEL_LABELS = {
    CHANNEL_PUSHPLUS: 'PushPlus',
    CHANNEL_WECHAT: '企业微信',
}
SUMMARY_TITLE = '米游启动器更新助手 · 本次运行汇总'


def format_run_summary(events: list[dict], generated_at: Optional[str] = None) -> str:
    """把本轮暂存的状态格式化成一条纯文字汇总。"""
    timestamp = generated_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
    lines = [
        f'本次运行共记录 {len(events)} 条状态：',
        f'生成时间：{timestamp}',
    ]
    for index, event in enumerate(events, start=1):
        title = str(event.get('title', '') or '').strip()
        content = str(event.get('content', '') or '').strip()
        line = title
        if content:
            line = f'{title}：{content}' if title else content
        lines.append(f'{index}. {line}')
    return '\n'.join(lines)


class TargetNotifier:
    """暂存通知并在运行结束时合并发送一条汇总。

    ``cfg`` 需要提供以下属性/方法：

    * ``wechat_enabled: bool`` —— 企业微信备用渠道开关
    * ``wechat_key: str`` / ``wechat_webhook_url: str`` —— 全局默认机器人
    * ``wechat_target(target) -> tuple[bool, str, str]``
      —— 返回该目标的 ``(是否启用, key, webhook_url)``
    * ``notify_on_start: bool`` / ``notify_on_finish: bool`` / ``notify_on_error: bool``
    * ``pushplus_enabled: bool`` / ``pushplus_token: str`` / ``pushplus_topic: str``
      —— PushPlus 优先渠道的开关、全局 token 与可选群组编码
    * ``pushplus_target(target) -> tuple[bool, str, str]``
      —— 返回该目标的 ``(是否启用, token, topic)``
    """

    def __init__(self, cfg, log: Callable[[str], None]) -> None:
        self.cfg = cfg
        self.log = log
        self._bots: dict[str, Optional[WeChatWorkBot]] = {}
        self._pushplus_bots: dict[str, Optional[PushPlusBot]] = {}
        self._pending: list[dict] = []

    def reset(self) -> None:
        """开始新一轮运行：清空上一轮状态和渠道缓存。"""
        self._pending = []
        self._bots.clear()
        self._pushplus_bots.clear()

    # ---------------------------------------------------------------- 解析
    def bot_for(self, target: str) -> Optional[WeChatWorkBot]:
        """返回某个目标对应的机器人（结果带缓存）；未配置时返回 None。"""
        if target in self._bots:
            return self._bots[target]

        bot: Optional[WeChatWorkBot] = None
        if getattr(self.cfg, 'wechat_enabled', False):
            bot = self._build_target_bot(target) or self._build_global_bot()

        self._bots[target] = bot
        return bot

    def _build_target_bot(self, target: str) -> Optional[WeChatWorkBot]:
        try:
            enabled, key, url = self.cfg.wechat_target(target)
        except Exception:
            return None
        if not enabled or not (key or url):
            return None
        self.log(f'推送目标「{TARGET_LABELS.get(target, target)}」使用独立机器人')
        return WeChatWorkBot(key=key, webhook_url=url, logger=self.log)

    def _build_global_bot(self) -> Optional[WeChatWorkBot]:
        key = getattr(self.cfg, 'wechat_key', '') or ''
        url = getattr(self.cfg, 'wechat_webhook_url', '') or ''
        if not (key or url):
            return None
        return WeChatWorkBot(key=key, webhook_url=url, logger=self.log)

    def pushplus_bot_for(self, target: str) -> Optional[PushPlusBot]:
        """返回某个目标对应的 PushPlus 发送器（结果带缓存）；未配置时返回 None。"""
        if target in self._pushplus_bots:
            return self._pushplus_bots[target]

        bot: Optional[PushPlusBot] = None
        if getattr(self.cfg, 'pushplus_enabled', False):
            bot = self._build_target_pushplus_bot(target) or self._build_global_pushplus_bot()

        self._pushplus_bots[target] = bot
        return bot

    def _build_target_pushplus_bot(self, target: str) -> Optional[PushPlusBot]:
        try:
            enabled, token, topic = self.cfg.pushplus_target(target)
        except Exception:
            return None
        token = str(token or '').strip()
        topic = str(topic or '').strip()
        if not enabled or not token:
            return None
        self.log(f'推送目标「{TARGET_LABELS.get(target, target)}」使用独立 PushPlus')
        return PushPlusBot(token=token, topic=topic, logger=self.log)

    def _build_global_pushplus_bot(self) -> Optional[PushPlusBot]:
        token = str(getattr(self.cfg, 'pushplus_token', '') or '').strip()
        if not token:
            return None
        topic = str(getattr(self.cfg, 'pushplus_topic', '') or '').strip()
        return PushPlusBot(token=token, topic=topic, logger=self.log)

    def _single_delivery_bot(self) -> Optional[tuple[str, str, object]]:
        """为一条测试或运行汇总选择一个渠道、一个目标和对应的发送器。

        * 渠道优先级：PushPlus > 企业微信。
        * 同一渠道内优先全局默认配置；没有全局配置时按 ``ALL_TARGETS``
          顺序取第一个独立配置。
        """
        if getattr(self.cfg, 'pushplus_enabled', False):
            bot = self._build_global_pushplus_bot()
            if bot is not None and bot.configured:
                return CHANNEL_PUSHPLUS, getattr(self.cfg, 'primary_target', ALL_TARGETS[0]), bot
            for target in ALL_TARGETS:
                bot = self.pushplus_bot_for(target)
                if bot is not None and bot.configured:
                    return CHANNEL_PUSHPLUS, target, bot

        if getattr(self.cfg, 'wechat_enabled', False):
            bot = self._build_global_bot()
            if bot is not None and bot.configured:
                return CHANNEL_WECHAT, getattr(self.cfg, 'primary_target', ALL_TARGETS[0]), bot
            for target in ALL_TARGETS:
                bot = self.bot_for(target)
                if bot is not None and bot.configured:
                    return CHANNEL_WECHAT, target, bot
        return None

    # ---------------------------------------------------------------- 发送
    def _allow(self, kind: str) -> bool:
        if kind == 'start':
            return bool(getattr(self.cfg, 'notify_on_start', True))
        if kind == 'finish':
            return bool(getattr(self.cfg, 'notify_on_finish', True))
        if kind == 'error':
            return bool(getattr(self.cfg, 'notify_on_error', True))
        return True

    def notify(
        self,
        target: str,
        title: str,
        content: str = '',
        image: Optional[bytes] = None,
        kind: str = 'info',
    ) -> bool:
        """记录一条本轮状态，等待运行结束时合并推送。

        Args:
            target: ``launcher`` 或游戏 ID。
            kind: ``start`` / ``finish`` / ``error`` / ``info``，
                ``info`` 不受开关限制。
            image: 兼容旧调用保留；合并汇总固定为纯文字，不发送截图。

        Returns:
            是否已记入本次运行汇总。没有任何可用推送渠道时返回 ``False``。
        """
        if not self._allow(kind):
            return False

        if self._single_delivery_bot() is None:
            return False

        self._pending.append(
            {
                'target': target,
                'title': title,
                'content': content,
                'kind': kind,
            }
        )
        label = TARGET_LABELS.get(target, target)
        self.log(f'已记录「{label}」状态，等待运行结束合并推送：{title}')
        return True

    # ---------------------------------------------------------------- 测试
    def test_once(self) -> Optional[tuple[str, bool]]:
        """只发送一条测试消息。

        优先使用已配置的 PushPlus；没有可用的 PushPlus 配置时再使用企业微信。
        同一渠道内只选择按 ``ALL_TARGETS`` 顺序找到的第一个可用目标，
        不会因为多个目标共用全局配置而重复发送。

        Returns:
            ``(渠道说明, 是否成功)``；没有任何可用渠道时返回 ``None``。
        """
        selected = self._single_delivery_bot()
        if selected is None:
            return None

        channel, target, bot = selected
        label = getattr(
            self.cfg, 'test_target_label', TARGET_LABELS.get(target, target)
        )
        if channel == CHANNEL_PUSHPLUS:
            channel_label = CHANNEL_LABELS[channel]
            label = f'{label} · {channel_label}'
            stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            # PushPlus 限制相同内容 1 小时最多 3 条；测试消息加入毫秒时间，
            # 让每次点击都是新内容，也便于区分测试时间。
            ok = bot.send(
                f'【测试】{label} · {stamp}',
                f'米游启动器更新助手推送测试 ✅\n发送时间：{stamp}',
            )
        else:
            ok = bot.send(f'【测试】{label}', '米游启动器更新助手推送测试 ✅')
        return label, ok

    def test_all(self) -> list[tuple[str, bool]]:
        """兼容旧调用的列表返回值；现在最多包含一条测试结果。"""
        result = self.test_once()
        return [result] if result is not None else []

    def flush(self) -> bool:
        """把本轮暂存的状态合并成一条纯文字汇总并发送。

        Returns:
            是否成功发送。没有待发送状态或没有可用渠道时返回 ``False``。
        """
        if not self._pending:
            return False

        events = self._pending
        self._pending = []
        selected = self._single_delivery_bot()
        if selected is None:
            return False

        channel, _target, bot = selected
        channel_label = CHANNEL_LABELS[channel]
        self.log(
            f'向「{channel_label}」发送本次运行汇总'
            f'（合并 {len(events)} 条状态，纯文字）'
        )
        # 不传 image，企业微信只发一条文字；PushPlus 也只有一个文字请求。
        return bot.send(SUMMARY_TITLE, format_run_summary(events))
