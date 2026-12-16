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

"""紧急停止开关：一秒钟让所有代操作动作停手

原理：在技能目录放一个 STOP 标记文件。act.py / web.py / vision.py 每次执行动作前
都会看它一眼，看见就立即中止（退出码 6），一个动作都不会执行。删掉文件立刻恢复。

为什么用文件而不是别的机制：文件是唯一「谁都能放、谁都能撤、放了立刻生效」的
通道 —— 用户可以直接建，上层 Agent 可以直接建，出问题时不需要任何进程还活着。

用法：
  python stop.py           看当前状态
  python stop.py on        立即停手（之后所有 click/type/key 都被挡下）
  python stop.py off       解除停止
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import guard  # noqa: E402

STOP = os.path.join(guard.HOME, "STOP")


def main():
    cmd = (sys.argv[1].lower() if len(sys.argv) > 1 else "")
    if cmd == "on":
        os.makedirs(guard.HOME, exist_ok=True)
        with open(STOP, "w", encoding="utf-8") as f:
            f.write("紧急停止。解除：python stop.py off\n")
        print("⛔ 已进入紧急停止 —— act.py / web.py / vision.py 的所有动作都会被挡下（退出码 6）。")
        print("   恢复：python stop.py off")
        guard.audit({"action": "stop", "target": "STOP", "decision": "on"})
        return 0
    if cmd == "off":
        if os.path.exists(STOP):
            os.remove(STOP)
            print("✅ 已解除紧急停止，动作恢复正常。")
        else:
            print("本来就没有处于紧急停止状态。")
        guard.audit({"action": "stop", "target": "STOP", "decision": "off"})
        return 0
    if os.path.exists(STOP):
        print("⛔ 当前处于**紧急停止**状态（%s）" % STOP)
        print("   所有代操作动作都被挡下。恢复：python stop.py off")
        return 6
    print("✅ 正常状态，没有紧急停止。")
    print("   需要立即停手：python stop.py on")
    return 0


if __name__ == "__main__":
    sys.exit(main())
