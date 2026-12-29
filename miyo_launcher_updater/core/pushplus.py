"""PushPlus（推送加）消息推送。

使用 PushPlus 官方发送接口：``POST https://www.pushplus.plus/send``。
接口返回 ``code == 200`` 仅表示 PushPlus 已受理请求；最终送达结果由
PushPlus 异步处理，以微信公众号等接收渠道的实际消息为准。

PushPlus 的标准消息接口不支持上传本地图片，因此 ``image_bytes`` 只用于
保持和各推送渠道一致的调用签名，不会发送截图。
"""

from __future__ import annotations

import time
from typing import Optional

import requests

PUSHPLUS_SEND_URL = 'https://www.pushplus.plus/send'
DEFAULT_TIMEOUT = 20.0
DEFAULT_TEMPLATE = 'txt'


class PushPlusBot:
    """PushPlus 消息发送器。

    Args:
        token: PushPlus 用户 token 或消息 token。
        topic: 可选的群组编码；留空时只发送给自己。
        logger: 可选日志回调 ``callable(str)``。
        timeout: 单次 HTTP 请求超时时间（秒）。
        template: PushPlus 消息模板，插件消息使用纯文本 ``txt``。
    """

    def __init__(
        self,
        token: str = '',
        topic: str = '',
        logger=None,
        timeout: float = DEFAULT_TIMEOUT,
        template: str = DEFAULT_TEMPLATE,
    ) -> None:
        self.token = (token or '').strip()
        self.topic = (topic or '').strip()
        self.logger = logger
        self.timeout = timeout
        self.template = template

    @property
    def configured(self) -> bool:
        return bool(self.token)

    def _log(self, message: str) -> None:
        if self.logger:
            self.logger(message)

    def _payload(self, title: str, content: str) -> dict:
        # PushPlus 要求 content 不能为空；没有单独正文时用标题兜底。
        body = content or title
        payload = {
            'token': self.token,
            'title': title or '',
            'content': body or '',
            'template': self.template,
        }
        if self.topic:
            payload['topic'] = self.topic
        return payload

    def _post(self, payload: dict) -> bool:
        try:
            response = requests.post(
                PUSHPLUS_SEND_URL,
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # 网络异常不应中断整轮更新
            self._log(f'PushPlus 推送失败：{exc}')
            return False

        if not isinstance(data, dict):
            self._log('PushPlus 推送返回格式异常')
            return False

        code = data.get('code')
        if str(code) != '200':
            detail = data.get('msg') or data.get('data') or ''
            self._log(f'PushPlus 推送被拒绝：code={code} msg={detail}')
            return False
        return True

    def send_text(self, text: str) -> bool:
        """发送纯文本消息。"""
        if not self.configured:
            return False
        return self._post(self._payload('', text))

    def send(
        self,
        title: str,
        content: str = '',
        image_bytes: Optional[bytes] = None,
        retries: int = 2,
    ) -> bool:
        """发送标题和正文。

        标准 PushPlus 接口不支持上传本地图片，``image_bytes`` 会被忽略。
        返回 ``True`` 表示 PushPlus 已受理（``code=200``），不保证异步投递已完成。
        """
        if not self.configured:
            return False

        payload = self._payload(title, content)
        for attempt in range(max(1, retries)):
            if self._post(payload):
                return True
            if attempt < retries - 1:
                time.sleep(1.5)
        return False

    def test(self) -> bool:
        """发送一条测试消息，用于校验配置。"""
        return self.send('米游启动器更新助手', 'PushPlus 推送测试成功 ✅')
