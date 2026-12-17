# 文件领域测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_file_presentation.py` | 文件交付展示决策（优先级、中间产物与脚本识别） |
| `test_media_coordinator_url.py` | 媒体协调器的 URL 处理与压缩回退 |

## 验证

```bash
cd api
python -m pytest tests/app/domain/files -q
```
