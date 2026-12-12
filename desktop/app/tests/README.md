# 桌面协议测试

从 desktop/app 运行 `npm test`，仅使用 Node 内置测试和流模块，无需启动 Electron。

`frame_codec.test.js` 逐字节交错写入两条流，检查中文、表情及输入协议。
