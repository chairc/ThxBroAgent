# ============================================================
# 沙箱应用层镜像(S3.3 镜像分层治理) → sandbox:latest
# 内容: 本仓库FastAPI代码 + 字体自动配置模块 + supervisord配置
# 变更频率: 日级(沙箱API代码变更, 秒级构建, 无网络依赖)
# 构建: docker build -t sandbox:latest .
# 前置: 需先构建 sandbox-base / sandbox-runtime(变更频率低, 构建脚本自动处理)
# ============================================================
FROM sandbox-runtime:latest

# 1.设置工作空间
WORKDIR /sandbox

# 2.拷贝当前整个项目文件
COPY . .

# 3.安装 matplotlib 中文字体自动配置模块
# Python 启动时通过 .pth 文件自动加载 sandbox_font_config 模块,
# 在 matplotlib 首次 import 时自动配置中文字体 + 注册 SimHei 等别名
# 覆盖 shell_execute(python3 script.py) 与 python_kernel(fork) 两条执行路径
# 防御 LLM 硬编码 `plt.rcParams['font.sans-serif'] = ['SimHei']` 导致中文乱码
#
# 实现方式:
# 1. 将自包含的 sitecustomize.py 复制为 site-packages/sandbox_font_config.py
# 2. 创建 .pth 文件触发模块加载(Python 启动时自动执行 import 语句)
# 3. 不修改系统 sitecustomize.py(Ubuntu apport hook),避免破坏系统功能
RUN SITE_PACKAGES=$(python3 -c "from distutils.sysconfig import get_python_lib; print(get_python_lib())") && \
    cp /sandbox/app/core/sitecustomize.py "$SITE_PACKAGES/sandbox_font_config.py" && \
    echo "import sandbox_font_config" > "$SITE_PACKAGES/sandbox_font_config.pth" && \
    python3 -c "import sandbox_font_config; print('sandbox_font_config OK')" && \
    python3 -c "import sandbox_font_config; print('module:', sandbox_font_config.__file__)"

# 4.预编译所有 .pyc 文件 - 避免运行时首次 import 时的 .py -> .pyc 编译开销
# compileall 会递归编译 /sandbox 与 site-packages 下的 .py
# 对数据分析场景(数十次 python 调用)可节省每次 50-100ms 的 .pyc 生成时间
RUN python3 -m compileall -q /sandbox /usr/local/lib/python3.10/dist-packages 2>/dev/null || true

# 5.将supervisord.conf拷贝至supervisor服务配置目录中
COPY supervisord.conf /etc/supervisor/conf.d/sandbox.conf

# 6.暴露端口: 8080(FastAPI) 9222(CDP) 5900(vnc) 5901(websockify)
EXPOSE 8080 9222 5900 5901

# 7.额外的环境变量配置
ENV CHROME_ARGS=""
ENV UVI_ARGS=""
# S2.3 VNC密码: 非空时x11vnc启用密码认证(由api侧调度器按需注入)
ENV VNC_PASSWORD=""

# 8.使用supervisor管理所有进程
CMD ["supervisord", "-n", "-c", "/sandbox/supervisord.conf"]
