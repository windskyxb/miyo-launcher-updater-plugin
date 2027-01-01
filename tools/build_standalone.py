"""构建不依赖一条龙的独立可执行程序。

需要安装独立版依赖：``pillow psutil pywin32 requests numpy pyyaml
rapidocr_onnxruntime pyinstaller``。

用法（在仓库根目录）::

    python tools/build_standalone.py

产物为 ``dist/miyo-updater.exe``（嵌入管理员权限清单，兼容需要提权的蓝色星原
启动器）和统一的 ``dist/miyo_updater_config.example.yml``。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FINAL_NAME = 'miyo-updater'


def main() -> int:
    dist_dir = ROOT / 'dist'
    work_dir = ROOT / 'build' / 'standalone'
    work_dir.mkdir(parents=True, exist_ok=True)
    dist_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        '-m',
        'PyInstaller',
        '--noconfirm',
        '--clean',
        '--onefile',
        '--uac-admin',
        '--console',
        '--name',
        FINAL_NAME,
        '--distpath',
        str(dist_dir),
        '--workpath',
        str(work_dir),
        '--specpath',
        str(work_dir),
        '--paths',
        str(ROOT),
        '--collect-all',
        'rapidocr_onnxruntime',
        '--collect-binaries',
        'onnxruntime',
        '--hidden-import',
        'miyo_launcher_updater.standalone.gui',
        str(ROOT / 'standalone_main.py'),
    ]
    print('RUN', ' '.join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        print(f'PyInstaller 失败，退出码 {proc.returncode}', file=sys.stderr)
        return proc.returncode

    exe = dist_dir / f'{FINAL_NAME}.exe'
    if not exe.exists():
        print(f'未找到构建产物：{exe}', file=sys.stderr)
        return 1
    example = dist_dir / 'miyo_updater_config.example.yml'
    shutil.copyfile(ROOT / 'config.example.yml', example)
    print(f'PASS exe {exe} ({exe.stat().st_size} bytes)')
    print(f'PASS example {example}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
