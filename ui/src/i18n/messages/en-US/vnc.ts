// Copyright 2026 ThxBro Contributors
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

/**
 * VNC 远程桌面文案
 */
export const vnc = {
  'vnc.status.disconnected': 'Connection closed',
  'vnc.status.errorDisconnected':
    'The sandbox may have shut down or the connection dropped unexpectedly',
  'vnc.status.authFailed': 'Authentication failed, unable to connect to the sandbox',
  'vnc.status.connectFailed': 'Unable to establish a connection; the sandbox may not be running',
  'vnc.status.failed': 'Connection failed',
  'vnc.live': 'Live',
  'vnc.embedded.connecting': 'Connecting to remote desktop...',
  'vnc.overlay.connecting': 'Connecting to the sandbox...',
  'vnc.overlay.errorTitle': 'Unable to connect to the sandbox',
  'vnc.overlay.errorDetail':
    'The sandbox may have shut down; make sure the task is still running',
  'vnc.exit': 'Exit remote desktop',
} as const
