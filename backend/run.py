import os
import sys

# 绕过 VPN 透明代理
os.environ.setdefault("NO_PROXY", "*")
os.environ.setdefault("no_proxy", "*")

import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 默认只监听本机回环地址。开发态后端带 DEBUG、/docs 与整个文档库，
# 不应暴露在校园网/局域网上（此前写死 0.0.0.0，同网段任意设备可直接访问）。
# 需要给同网段设备演示时显式放开：HOST=0.0.0.0 python run.py
DEFAULT_HOST = "127.0.0.1"

if __name__ == "__main__":
    from app.config import settings

    reload_flag = os.environ.get("RELOAD", "").lower() in ("true", "1") or settings.debug
    host = os.environ.get("HOST", "").strip() or DEFAULT_HOST
    uvicorn.run("app.main:app", host=host, port=8000, reload=reload_flag)
