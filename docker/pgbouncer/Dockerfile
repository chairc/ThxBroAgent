FROM postgres:15-alpine

# 安装PgBouncer + gettext(envsubst用于配置模板渲染) + su-exec(非root运行)
RUN apk add --no-cache pgbouncer gettext su-exec

# 复制入口脚本和配置模板
COPY entrypoint.sh /entrypoint.sh
COPY pgbouncer.ini.tmpl /etc/pgbouncer/pgbouncer.ini.tmpl
RUN chmod +x /entrypoint.sh && \
    mkdir -p /etc/pgbouncer && \
    chown -R postgres:postgres /etc/pgbouncer

# PgBouncer监听端口
EXPOSE 5432

ENTRYPOINT ["/entrypoint.sh"]
