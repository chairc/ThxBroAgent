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
