# desktop/app

`main.js` 读取输出前为每个进程单独设置两条管道的编码。`frame_codec.js` 标准输入继续使用 ASCII 安全行，输出通过流式 UTF-8 解码。`package.json` 桌面壳补丁版本 0.5.10。`package-lock.json` 仅同步根包版本，依赖不变。
