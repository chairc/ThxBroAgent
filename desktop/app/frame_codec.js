/**
 * sidecar stdin帧编码器(cbfaf8d7) - 纯函数, 独立单测
 *
 * 根因实证(2026-10-24): PyInstaller子进程的Python stdin默认按locale(GBK)
 * 解码管道, 而Node的JSON.stringify输出原始UTF-8中文——中文目录帧被解码成
 * 乱码("D:\文档"→"D:\鏂囨。"), set_dirs从未生效(0.3.31~0.3.33三轮授权
 * 不回显的统一根因); approve/set_token帧纯ASCII不受影响, 故审批链路一直正常。
 *
 * 修复: 非ASCII字符统一\uXXXX转义(JSON标准, 字节流纯ASCII)——解码侧无论
 * GBK/UTF-8均零歧义, json.loads还原出正确中文。
 */

/** 对象→ASCII-safe单行JSON字符串(非ASCII字符转\uXXXX) */
function toAsciiJson(obj) {
  return JSON.stringify(obj).replace(
    /[\u007f-\uffff]/g,
    (ch) => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0'),
  );
}

/** 组装stdin协议帧(行结尾换行) */
function toFrame(obj) {
  return toAsciiJson(obj) + '\n';
}

module.exports = { toAsciiJson, toFrame };
