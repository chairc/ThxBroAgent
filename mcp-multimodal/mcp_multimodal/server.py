#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""进程入口：初始化日志、加载配置并通过 uvicorn 启动 MCP 服务。"""
import logging
import os

from .app import create_app
from .config import AppConfig


def main() -> None:
    """启动 mcp-multimodal 服务。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    config_path = os.environ.get("MCP_CONFIG_PATH", "config.yaml")
    config = AppConfig.load(config_path)
    import uvicorn

    app = create_app(config)
    uvicorn.run(app, host=config.server.host, port=config.server.port)


if __name__ == "__main__":
    main()
