"""按推送目标分发通知。

五个目标（启动器 / 绝区零 / 原神 / 星穹铁道 / 崩坏3）可以各自指向不同的企业微信群机器人
或 PushPlus 接收目标；企业微信与 PushPlus 的开关相互独立，可只启用一个或同时启用。
企业微信目标未单独启用时回退到全局默认机器人，PushPlus 同理。

配置通过 duck-typing 注入（见 :class:`TargetNotifier` 的 ``cfg`` 说明），
这样本模块不依赖一条龙的 ``ApplicationConfig`` 实现。
"""

from __future__ import annotations

from typing import Callable, Optional

from .consts import ALL_TARGETS, TARGET_LABELS
from .pushplus import PushPlusBot
from .wechat import WeChatWorkBot


class TargetNotifier:
    """按目标分发企业微信与 PushPlus 通知。

    ``cfg`` 需要提供以下属性/方法：

    * ``wechat_enabled: bool`` —— 推送总开关
    * ``wechat_key: str`` / ``wechat_webhook_url: str`` —— 全局默认机器人
    * ``wechat_target(target) -> tuple[bool, str, str]``
      —— 返回该目标的 ``(是否启用, key, webhook_url)``
    * ``notify_on_start: bool`` / ``notify_on_finish: bool`` / ``notify_on_error: bool``
    * ``attach_screenshot: bool``
    * ``pushplus_enabled: bool`` / ``pushplus_token: str`` / ``pushplus_topic: str``
      —— PushPlus 的开关、全局 token 与可选群组编码
    * ``pushplus_target(target) -> tuple[bool, str, str]``
      —— 返回该目标的 ``(是否启用, token, topic)``
    """

    def __init__(self, cfg, log: Callable[[str], None]) -> None:
        self.cfg = cfg
        self.log = log
        self._bots: dict[str, Optional[WeChatWorkBot]] = {}
        self._pushplus_bots: dict[str, Optional[PushPlusBot]] = {}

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
        """向指定目标推送一条通知。

        Args:
            target: ``launcher`` 或游戏 ID。
            kind: ``start`` / ``finish`` / ``error`` / ``info``，
                ``info`` 不受开关限制。
            image: 可选的 PNG 字节流；是否真的附带由 ``attach_screenshot`` 决定。
        """
        if not self._allow(kind):
            return False

        if image is not None and not getattr(self.cfg, 'attach_screenshot', True):
            image = None

        wechat_bot = self.bot_for(target)
        pushplus_bot = self.pushplus_bot_for(target)
        if wechat_bot is None and pushplus_bot is None:
            return False

        label = TARGET_LABELS.get(target, target)
        self.log(f'向「{label}」推送：{title}')

        wechat_ok = wechat_bot.send(title, content, image) if wechat_bot else False
        # PushPlus 标准接口不支持上传本地截图，仅发送标题与正文。
        pushplus_ok = pushplus_bot.send(title, content) if pushplus_bot else False
        return wechat_ok or pushplus_ok

    # ---------------------------------------------------------------- 测试
    def test_once(self) -> Optional[tuple[str, bool]]:
        """只发送一条测试消息。

        优先使用已配置的 PushPlus；没有可用的 PushPlus 配置时再使用企业微信。
        同一渠道内只选择按 ``ALL_TARGETS`` 顺序找到的第一个可用目标，
        不会因为多个目标共用全局配置而重复发送。

        Returns:
            ``(渠道说明, 是否成功)``；没有任何可用渠道时返回 ``None``。
        """
        for target in ALL_TARGETS:
            pushplus_bot = self.pushplus_bot_for(target)
            if pushplus_bot is not None and pushplus_bot.configured:
                label = f'{TARGET_LABELS.get(target, target)} · PushPlus'
                ok = pushplus_bot.send(
                    f'【测试】{label}',
                    '米游启动器更新助手推送测试 ✅',
                )
                return label, ok

        for target in ALL_TARGETS:
            wechat_bot = self.bot_for(target)
            if wechat_bot is not None and wechat_bot.configured:
                label = TARGET_LABELS.get(target, target)
                ok = wechat_bot.send(f'【测试】{label}', '米游启动器更新助手推送测试 ✅')
                return label, ok
        return None

    def test_all(self) -> list[tuple[str, bool]]:
        """兼容旧调用的列表返回值；现在最多包含一条测试结果。"""
        result = self.test_once()
        return [result] if result is not None else []
