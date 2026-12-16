// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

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
