"""独立版运行日志：按启动时间命名、等级过滤、按天数清理旧文件。"""

from __future__ import annotations

import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

LOG_LEVELS: tuple[str, ...] = ('DEBUG', 'INFO', 'WARNING', 'ERROR')
LOG_LEVEL_VALUES: dict[str, int] = {
    'DEBUG': 10,
    'INFO': 20,
    'WARNING': 30,
    'ERROR': 40,
}
LOG_LEVEL_LABELS: dict[str, str] = {
    'DEBUG': 'DEBUG（调试详情）',
    'INFO': 'INFO（普通）',
    'WARNING': 'WARNING（警告及以上）',
    'ERROR': 'ERROR（仅错误）',
}
DEFAULT_LOG_LEVEL = 'INFO'
DEFAULT_LOG_RETENTION_DAYS = 14
MIN_LOG_RETENTION_DAYS = 1
MAX_LOG_RETENTION_DAYS = 3650
LOG_FILE_RE = re.compile(r'^miyo-updater_\d{8}_\d{6}(?:_\d+)?\.log$')


def normalize_log_level(value, default: str = DEFAULT_LOG_LEVEL) -> str:
    text = str(value or '').strip().upper()
    return text if text in LOG_LEVEL_VALUES else default


def normalize_retention_days(value, default: int = DEFAULT_LOG_RETENTION_DAYS) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        return default
    if days < MIN_LOG_RETENTION_DAYS or days > MAX_LOG_RETENTION_DAYS:
        return default
    return days


def default_log_dir() -> Path:
    """日志目录：EXE 所在目录；源码运行时为仓库根目录。"""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _unique_log_path(directory: Path, now: Optional[float] = None) -> Path:
    stamp = datetime.fromtimestamp(time.time() if now is None else now).strftime(
        '%Y%m%d_%H%M%S'
    )
    candidate = directory / f'miyo-updater_{stamp}.log'
    suffix = 2
    while candidate.exists():
        candidate = directory / f'miyo-updater_{stamp}_{suffix}.log'
        suffix += 1
    return candidate


def purge_old_logs(
    directory: str | Path,
    retention_days: int,
    now: Optional[float] = None,
) -> list[Path]:
    """只删除本程序生成、且修改时间早于保留期的日志文件。"""
    days = normalize_retention_days(retention_days)
    cutoff = (time.time() if now is None else now) - days * 86400
    removed: list[Path] = []
    try:
        entries = list(Path(directory).iterdir())
    except OSError:
        return removed
    for path in entries:
        try:
            if not path.is_file() or not LOG_FILE_RE.match(path.name):
                continue
            if path.stat().st_mtime >= cutoff:
                continue
            path.unlink()
            removed.append(path)
        except OSError:
            continue
    return removed


def infer_log_level(message: object) -> str:
    """把现有流程的纯文本消息映射到合适等级。"""
    text = str(message)
    if any(
        token in text
        for token in ('运行异常', '错误：', '启动器更新失败', '保存配置失败', '异常：')
    ):
        return 'ERROR'
    if any(
        token in text
        for token in (
            '失败',
            '异常',
            '错误',
            '超时',
            '无法',
            '未找到',
            '未自动探测',
            '未能',
            '没有可用',
            '尚未找到',
            '暂未适配',
            '未成功',
            '警告',
        )
    ):
        return 'WARNING'
    return 'INFO'


class RunLog:
    """线程安全的文件日志，也可作为 ``callable(str)`` 传给核心流程。"""

    def __init__(
        self,
        path: Path,
        level: str = DEFAULT_LOG_LEVEL,
        retention_days: int = DEFAULT_LOG_RETENTION_DAYS,
        console_sink: Optional[Callable[[str], None]] = None,
        open_error: Optional[BaseException] = None,
    ) -> None:
        self.path = path
        self.retention_days = normalize_retention_days(retention_days)
        self.console_sink = console_sink
        self.open_error = open_error
        self._level = normalize_log_level(level)
        self._lock = threading.RLock()
        self._closed = False
        self._stream = None
        if open_error is None:
            try:
                self._stream = path.open('a', encoding='utf-8', newline='\n')
            except OSError as exc:
                self.open_error = exc

    @classmethod
    def create(
        cls,
        directory: str | Path | None = None,
        level: str = DEFAULT_LOG_LEVEL,
        retention_days: int = DEFAULT_LOG_RETENTION_DAYS,
        console_sink: Optional[Callable[[str], None]] = None,
        now: Optional[float] = None,
    ) -> 'RunLog':
        base = Path(directory) if directory is not None else default_log_dir()
        days = normalize_retention_days(retention_days)
        try:
            base.mkdir(parents=True, exist_ok=True)
            purge_old_logs(base, days, now=now)
        except OSError:
            pass
        path = _unique_log_path(base, now=now)
        log = cls(
            path=path,
            level=level,
            retention_days=days,
            console_sink=console_sink,
        )
        if log._stream is not None:
            stamp = datetime.fromtimestamp(
                time.time() if now is None else now
            ).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            try:
                log._stream.write(
                    f'{stamp} [INFO] 日志开始 | level={log.level} '
                    f'retention_days={days}\n'
                )
                log._stream.flush()
            except OSError as exc:
                log.open_error = exc
        return log

    @property
    def level(self) -> str:
        return self._level

    @property
    def available(self) -> bool:
        return self._stream is not None and not self._closed

    def set_level(self, level: str) -> None:
        self._level = normalize_log_level(level)

    def purge(self) -> list[Path]:
        """按当前保留天数清理旧日志（不会删除正在写入的当前文件）。"""
        self.retention_days = normalize_retention_days(self.retention_days)
        return purge_old_logs(self.path.parent, self.retention_days)

    def emit(self, level: str, message: object) -> bool:
        level_name = normalize_log_level(level)
        if LOG_LEVEL_VALUES[level_name] < LOG_LEVEL_VALUES[self._level]:
            return False
        text = str(message).rstrip('\r\n')
        with self._lock:
            if self._stream is not None and not self._closed:
                stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
                try:
                    for line in text.splitlines() or ['']:
                        self._stream.write(f'{stamp} [{level_name}] {line}\n')
                    self._stream.flush()
                except OSError as exc:
                    self.open_error = exc
        if self.console_sink is not None:
            try:
                self.console_sink(text)
            except Exception:
                pass
        return True

    def debug(self, message: object) -> bool:
        return self.emit('DEBUG', message)

    def info(self, message: object) -> bool:
        return self.emit('INFO', message)

    def warning(self, message: object) -> bool:
        return self.emit('WARNING', message)

    def error(self, message: object) -> bool:
        return self.emit('ERROR', message)

    def __call__(self, message: object) -> bool:
        return self.emit(infer_log_level(message), message)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._stream is not None:
                try:
                    self._stream.flush()
                    self._stream.close()
                except OSError:
                    pass
                self._stream = None
