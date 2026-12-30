"""独立版的本地 OCR：使用 RapidOCR，不依赖一条龙。"""

from __future__ import annotations

from typing import Callable, Optional

from ..core.automation import OcrLine


class RapidOcrFunc:
    """懒加载 RapidOCR 的 ``callable(PIL.Image) -> list[OcrLine]``。"""

    def __init__(self, logger: Optional[Callable[[str], None]] = None) -> None:
        self.logger = logger
        self._engine = None
        self._load_error = False

    def _log(self, message: str) -> None:
        if self.logger:
            self.logger(message)

    def _ensure_engine(self):
        if self._engine is not None or self._load_error:
            return self._engine
        try:
            from rapidocr_onnxruntime import RapidOCR

            self._log('正在加载本地 OCR 模型…')
            self._engine = RapidOCR()
        except Exception as exc:
            self._load_error = True
            self._log(f'加载本地 OCR 失败：{exc}')
        return self._engine

    def __call__(self, image) -> list[OcrLine]:
        engine = self._ensure_engine()
        if engine is None:
            return []
        try:
            import numpy as np

            arr = np.asarray(image.convert('RGB'))
            result, _elapse = engine(arr)
        except Exception as exc:
            self._log(f'本地 OCR 识别失败：{exc}')
            return []

        lines: list[OcrLine] = []
        for item in result or []:
            try:
                box, text, score = item
                points = tuple(
                    (int(round(float(point[0]))), int(round(float(point[1]))))
                    for point in box
                )
                lines.append(OcrLine(text=str(text), score=float(score), box=points))
            except Exception:
                continue
        return lines
