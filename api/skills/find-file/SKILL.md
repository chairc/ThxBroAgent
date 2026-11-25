---
name: find-file
description: 本机文件分层检索方法论：常识目录优先、盘符骨架兜底、每步限时防阻塞。
file_extensions: []
enabled: true
metadata:
  version: 1.0.0
---

# 本机文件分层检索方法论

> 来源：生产实证复盘（找一份 PDF 邀请函，全盘递归连续超时熔断失败；分层方法论数分钟定位）。
> 所有 shell 检索命令必须带 timeout（建议 ≤120 秒）并限定具体目录，禁止对整盘（尤其网络盘）无预算递归。

## 第一步：常识三连（秒级，命中率最高）

依次递归检索三个默认位置（用户主目录下）：
- `Desktop`（桌面）
- `Downloads`（下载）
- `Documents`（文档）

```powershell
Get-ChildItem -Path "$env:USERPROFILE\Desktop","$env:USERPROFILE\Downloads","$env:USERPROFILE\Documents" -Recurse -Filter "*关键词*" -File -ErrorAction SilentlyContinue | Select-Object FullName,Length,LastWriteTime
```

三处落空 → 立即停止在 C 盘用户目录打转，转第二步。

## 第二步：盘符骨架（看清地形，不递归）

只列根目录，确认有哪些盘、哪些大目录，**绝不在此步递归**：

```powershell
Get-PSDrive -PSProvider FileSystem | Select-Object Name,Used,Free
Get-ChildItem D:\ -Directory | Select-Object Name
```

网络盘（容量异常大/`\\` 开头）直接排除全扫，仅做定点。

## 第三步：盲区定点（现代文件的真实藏身处）

按优先级逐个定点检索（每命令限定该目录、带 timeout）：
1. **IM 接收目录**：`D:\xwechat_files`、`WeChat Files`、`WXWork`（别人发来的文件常驻点）
2. **云盘缓存**：`WPS Cloud Files`、`OneDrive`、`BaiduNetdisk`
3. **浏览器下载**：`360安全浏览器下载`、`Downloads`（非 C 盘）
4. **图片/素材目录**：`Pictures`、相册类目录（邀请函/海报类文件高概率）

## 第四步：限时分片兜底（仅前三步全落空才用）

- **按盘符分片**：一次只扫一个盘的一个子目录树，如 `D:\Pictures`、`E:\工作`；
- **每命令 timeout ≤ 120 秒**：超时立即缩小范围重试，禁止原样重试；
- **优先 `where.exe /r <目录> *关键词*`**（比 Get-ChildItem -Recurse 快数倍）：
  ```powershell
  where.exe /r D:\Pictures *邀请函*
  ```
- 网络盘（Y/Z 等）禁止递归，只查其已知子目录。

## 第五步：去重与推荐（多份命中时）

- 同名/多处命中 → 计算 MD5 比对，向用户说明哪些是同一文件：
  ```powershell
  Get-FileHash -Algorithm MD5 <文件路径>
  ```
- 推荐规则：**正式存放点**（旁边有同批业务文件）> 云盘缓存副本；明确告知推荐理由。

## 红线

1. 禁止对整盘/网络盘无 timeout 递归——会连续超时并阻塞后续所有命令；
2. 超时后必须缩小范围（换目录/换工具/换关键词），不得原样重试；
3. 检索用 local_file_search（索引）优先，本方法用于索引未覆盖的盘外范围。
