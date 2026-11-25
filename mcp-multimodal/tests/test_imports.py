import importlib
import pkgutil

import mcp_multimodal


def test_all_modules_import() -> None:
    for module in pkgutil.walk_packages(
        mcp_multimodal.__path__, mcp_multimodal.__name__ + "."
    ):
        importlib.import_module(module.name)
