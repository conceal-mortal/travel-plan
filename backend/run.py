"""后端启动脚本。

用法::

    cd backend
    venv\\Scripts\\python.exe run.py

注意：必须在 ``backend/`` 目录下启动，或使用本脚本（它会把工作目录切到
backend/），否则相对路径资源可能找不到。配置文件的定位已改为基于
``__file__`` 的绝对路径，因此不再依赖启动目录。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 确保 backend/ 在 sys.path 中，且工作目录为 backend/
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

import uvicorn  # noqa: E402

from app.config import get_settings  # noqa: E402


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
