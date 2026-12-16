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

/**
 * 登录页文案(SSO 与手机号密码两种方式)
 */
export const auth = {
  'auth.tab.sso': 'Single Sign-On',
  'auth.tab.password': 'Phone Number',
  'auth.tab.email': 'Email',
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
  'auth.email.emailLabel': 'Email address',
  'auth.email.emailPlaceholder': 'Enter your email address',
  'auth.registration.open': 'Create an account',
  'auth.registration.title': 'Create your account',
  'auth.registration.resendAfter': 'Resend in {seconds}s',
  'auth.registration.sendCode': 'Send code',
  'auth.registration.code': 'Verification code',
  'auth.registration.username': 'Username',
  'auth.registration.password': 'Password (at least 8 characters)',
  'auth.registration.submit': 'Create account',
  'auth.registration.backToSignIn': 'Back to sign in',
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
  'auth.thirdPartyRegistration.title': 'Verify your contact to finish sign-up',
  'auth.thirdPartyRegistration.description':
    'This is your first sign-in with this provider. Verify an email address to create your account.',
  'auth.thirdPartyRegistration.phoneUnavailable':
    'This platform requires phone verification, but phone verification is disabled. Contact a super administrator or use another sign-in method.',
  'auth.thirdPartyRegistration.emailLabel': 'Email address',
  'auth.thirdPartyRegistration.sendCode': 'Send code',
  'auth.thirdPartyRegistration.resendAfter': 'Resend in {seconds}s',
  'auth.thirdPartyRegistration.codeLabel': 'Verification code',
  'auth.thirdPartyRegistration.username': 'Username',
  'auth.thirdPartyRegistration.password': 'Password (at least 8 characters)',
  'auth.thirdPartyRegistration.submit': 'Create account and sign in',
  'auth.thirdPartyRegistration.submitting': 'Creating account...',
  'auth.thirdPartyRegistration.success': 'Account created',
  'auth.thirdPartyRegistration.backToSignIn': 'Back to sign in',
  'auth.recovery.title': 'Restore account',
  'auth.recovery.description':
    'Enter the verified email of a deactivated account to cancel its deletion during the grace period.',
  'auth.recovery.emailLabel': 'Email address',
  'auth.recovery.codeLabel': 'Verification code',
  'auth.recovery.sendCode': 'Send code',
  'auth.recovery.resendAfter': 'Resend in {seconds}s',
  'auth.recovery.requestedHint':
    'If the account is pending deletion, a verification code is sent to its verified email.',
  'auth.recovery.submit': 'Restore account',
  'auth.recovery.submitting': 'Restoring...',
  'auth.recovery.successDescription':
    'Your account is active again. Previous sessions stay signed out, so please sign in again.',
  'auth.recovery.backToSignIn': 'Go to sign in',
  'auth.recovery.failed': 'Failed to restore the account. Check the email or code and try again.',
} as const
