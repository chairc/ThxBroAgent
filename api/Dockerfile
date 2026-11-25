FROM python:3.12-slim

WORKDIR /app

# 使用阿里云镜像源加速apt安装
RUN sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list 2>/dev/null || true

RUN apt-get update && apt-get install -y curl xz-utils

# 使用阿里云镜像下载Node.js 22二进制包(npmmirror会302跳转CDN,构建容器内TLS易中断;阿里云直连200稳定)
RUN curl -fsSL https://mirrors.aliyun.com/nodejs-release/v22.0.0/node-v22.0.0-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1

ENV PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/
# 镜像源瞬时读超时容错: 重试+超时参数, 并以多回退尝试兜底pip自身不重试的失败模式
# (生产实锤网络抖动导致构建失败)
RUN pip install --retries 5 --timeout 60 uv \
    || pip install --retries 5 --timeout 60 uv \
    || pip install --retries 5 --timeout 60 uv

ENV UV_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/

COPY pyproject.toml uv.lock ./
RUN uv pip install --system --no-cache .

# 预置tiktoken编码缓存(2026-10-15会话无响应事故): tiktoken首次运行需从
# openaipublic.blob.core.windows.net下载cl100k_base,该Azure域名在办公网络间歇性挂起
# (TCP/TLS通但下载无响应),曾致worker流式LLM协程挂死。构建期(网络正常)下载固化进镜像,
# 运行期零外网依赖;缓存目录需与ENV一致,代码侧tiktoken自动读取该目录。
ENV TIKTOKEN_CACHE_DIR=/opt/tiktoken_cache
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"

COPY . .

RUN chmod +x run.sh

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["./run.sh"]
