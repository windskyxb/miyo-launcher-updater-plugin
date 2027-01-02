"""独立版对外公开的运行接口。"""

from .config import StandaloneConfig, default_config_path
from .runner import UpdateRunResult, run_update

__all__ = [
    'StandaloneConfig',
    'UpdateRunResult',
    'default_config_path',
    'run_update',
]
