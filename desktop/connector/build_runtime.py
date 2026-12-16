# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""P3内嵌Python运行时组装: 下载embeddable+核心wheels→组装runtime目录→生成manifest
产物: desktop/connector/runtime/{python/, manifest.json}
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

# 产物目录按本文件位置推导(desktop/connector/runtime), 不绑定本机绝对路径
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime")
PY_VER = "3.12.8"
EMBED_URL = f"https://mirrors.huaweicloud.com/python/{PY_VER}/python-{PY_VER}-embed-amd64.zip"
GETPIP_URL = "https://bootstrap.pypa.io/get-pip.py"
# 核心数据栈最小集(对齐云端沙箱能力面的办公场景子集)
WHEELS = ["pandas", "openpyxl", "python-docx", "python-pptx", "pypdf", "requests"]
PYPI_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"

tmp = os.path.join(ROOT, "_dl")
os.makedirs(tmp, exist_ok=True)


def download(url: str, dest: str) -> None:
    print(f"[下载] {url}", flush=True)
    urllib.request.urlretrieve(url, dest)


def main() -> None:
    py_dir = os.path.join(ROOT, "python")
    if not os.path.exists(os.path.join(py_dir, "python.exe")):
        embed_zip = os.path.join(tmp, "python-embed.zip")
        download(EMBED_URL, embed_zip)
        with zipfile.ZipFile(embed_zip) as zf:
            zf.extractall(py_dir)
        print("[解压] embeddable完成", flush=True)

    # 启用site + 追加site-packages(embeddable默认禁用import site)
    pth = os.path.join(py_dir, f"python{PY_VER[0]}{PY_VER[2]}.{PY_VER[4]}._pth".replace("3.12.8", "312") if False else "python312._pth")
    with open(pth, "w", encoding="utf-8") as f:
        f.write("python312.zip\n.\nLib\\site-packages\nimport site\n")
    site_dir = os.path.join(py_dir, "Lib", "site-packages")
    os.makedirs(site_dir, exist_ok=True)

    # pip安装核心wheels(内嵌pip方式: get-pip到site)
    getpip = os.path.join(tmp, "get-pip.py")
    if not os.path.exists(getpip):
        download(GETPIP_URL, getpip)
    py_exe = os.path.join(py_dir, "python.exe")
    r = subprocess.run([py_exe, getpip, "--no-warn-script-location", "-i", PYPI_INDEX],
                       capture_output=True, text=True)
    print("[pip]", (r.stdout or r.stderr)[-200:], flush=True)
    r2 = subprocess.run(
        [py_exe, "-m", "pip", "install", "--no-warn-script-location", "-i", PYPI_INDEX,
         "--no-cache-dir"] + WHEELS,
        capture_output=True, text=True)
    print("[wheels]", (r2.stdout or r2.stderr)[-300:], flush=True)

    # 验证运行时可用
    r3 = subprocess.run([py_exe, "-c", "import pandas, openpyxl, docx, pptx, pypdf, requests; print('runtime-ok')"],
                        capture_output=True, text=True, env={**os.environ, "PYTHONHOME": py_dir})
    print("[验证]", r3.stdout.strip() or r3.stderr[-200:], flush=True)

    # 生成manifest: python关键文件+wheels清单(哈希锁定, sidecar启动校验)
    manifest = {"python_version": PY_VER, "wheels": [], "core_files": {}}
    for core in ("python.exe", "python312.zip", "python312._pth"):
        p = os.path.join(py_dir, core)
        if os.path.exists(p):
            manifest["core_files"][core] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    try:
        listed = subprocess.run([py_exe, "-m", "pip", "list", "--format", "json"],
                                capture_output=True, text=True)
        for item in json.loads(listed.stdout or "[]"):
            manifest["wheels"].append({"name": item["name"], "version": item["version"]})
    except Exception as e:
        print("[pip list失败]", e, flush=True)
    with open(os.path.join(ROOT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("[manifest] 已生成:", json.dumps(manifest["wheels"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
