const assert = require('node:assert/strict');
const { PassThrough } = require('node:stream');
const { test } = require('node:test');
const { configureSidecarEncoding, toFrame } = require('../frame_codec');

test('each child stream preserves Chinese and emoji at every byte boundary', function () {
  const child = { stdout: new PassThrough(), stderr: new PassThrough() };
  configureSidecarEncoding(child);
  const out = '{"path":"资料📁"}\n{"name":"文件"}\n';
  const err = '连接失败🔌';
  let received = '';
  let diagnostic = '';
  child.stdout.on('data', function collect(text) { received += text; });
  child.stderr.on('data', function collectError(text) { diagnostic += text; });
  const output = Buffer.from(out);
  const errors = Buffer.from(err);
  for (let i = 0; i < output.length; i++) {
    child.stdout.write(output.subarray(i, i + 1));
    if (i < errors.length) child.stderr.write(errors.subarray(i, i + 1));
  }
  child.stdout.end();
  child.stderr.end();
  assert.equal(received, out);
  assert.equal(diagnostic, err);
});

test('stdin remains a single ASCII-safe line', function () {
  const payload = { path: '文档📁', text: 'first\nsecond' };
  const frame = toFrame(payload);
  assert.match(frame, /^[\x20-\x7e]+\n$/);
  assert.deepEqual(JSON.parse(frame), payload);
});
