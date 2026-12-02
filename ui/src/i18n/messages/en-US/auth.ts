/**
 * 登录页文案(SSO 与手机号密码两种方式)
 */
export const auth = {
  'auth.tab.sso': 'Single Sign-On',
  'auth.tab.password': 'Phone Number',
  'auth.tab.aria': 'Sign-in method',
  'auth.processing': 'Signing you in...',
  'auth.loggedOut': 'You have signed out. Choose a sign-in method to continue.',
  'auth.sso.description':
    'Sign in with your corporate single sign-on (OIDC). If you are already authenticated, you will be returned automatically.',
  'auth.sso.redirecting': 'Redirecting...',
  'auth.sso.submit': 'Sign in with SSO',
  'auth.sso.recommended': 'Recommended. No extra system password to remember.',
  'auth.password.phoneLabel': 'Phone number',
  'auth.password.phonePlaceholder': 'Enter your 11-digit phone number',
  'auth.password.passwordLabel': 'Password',
  'auth.password.passwordPlaceholder': 'Enter your password',
  'auth.password.show': 'Show password',
  'auth.password.hide': 'Hide password',
  'auth.password.submit': 'Sign in',
  'auth.password.submitting': 'Signing in...',
  'auth.password.hint':
    'The password is initialized by an administrator. Contact your system administrator if you forget it.',
  'auth.noMethod': 'No sign-in method is enabled. Contact a super administrator.',
  'auth.terms': 'By signing in, you agree to the platform usage policy.',
  'auth.error.invalidPhone': 'Enter a valid 11-digit phone number',
  'auth.error.passwordRequired': 'Enter your password',
  'auth.error.generic': 'Sign-in failed. Please try again later.',
  'auth.error.ssoFailed': 'Failed to redirect to the SSO page. Check your network or try again later.',
  'auth.error.ssoFailedDetail': 'Failed to redirect to the SSO page: {detail}',
  'auth.error.ssoCallback': 'SSO sign-in failed',
  'auth.callback.success': 'Signed in successfully',
  'auth.callback.failedTitle': 'Sign-in failed',
  'auth.callback.missingCode': 'No authorization code received. Please sign in again.',
  'auth.callback.signInAgain': 'Sign in again',
  'auth.expired.title': 'Session expired',
  'auth.expired.description':
    'You have been signed out automatically after a long period of inactivity. Please sign in again to continue.',
  'auth.error.ssoNotConfigured': 'SSO is not configured: the backend did not return an authorize URL',
  'auth.thirdParty.divider': 'Or continue with',
  'auth.thirdParty.continueWith': 'Continue with {provider}',
  'auth.error.thirdPartyFailed': 'Failed to start third-party sign-in. Please try again later.',
  'auth.error.thirdPartyFailedDetail': 'Failed to start third-party sign-in: {detail}',
  'auth.error.thirdPartyNotConfigured':
    'Third-party sign-in is not configured: the backend did not return an authorize URL',
  'auth.error.thirdPartyStateMissing': 'Third-party sign-in state is missing. Please start again.',
} as const
