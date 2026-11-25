module.exports = {
  apps: [{
    // 应用名默认 web-app-ui, 可用 PM2_APP_NAME 覆盖; cwd 按本文件位置推导
    name: process.env.PM2_APP_NAME || 'web-app-ui',
    script: 'node',
    args: 'node_modules/next/dist/bin/next start',
    cwd: __dirname,
    env: {
      NODE_ENV: 'production',
      PORT: 3000,
    },
  }],
};
