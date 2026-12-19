import { signUp, confirmSignUp, signIn, resetPassword, confirmResetPassword,
  resendSignUpCode } from 'aws-amplify/auth';

export async function authenticate(mode, { email, password, code, displayName }) {
  const username = email.trim().toLowerCase();
  const confirmationCode = code.trim();
  if (mode === 'forgot') {
    await resetPassword({ username });
    return 'reset';
  }
  if (mode === 'reset') {
    await confirmResetPassword({ username, confirmationCode, newPassword: password });
    return 'sign-in';
  }
  if (mode === 'resend') {
    await resendSignUpCode({ username });
    return 'verify';
  }
  if (mode === 'register') {
    const result = await signUp({ username, password,
      options: { userAttributes: { email: username, name: displayName.trim() } } });
    if (!result.isSignUpComplete) return 'verify';
  }
  if (mode === 'verify') {
    await confirmSignUp({ username, confirmationCode });
    if (!password) return 'sign-in';
  }
  const result = await signIn({ username, password });
  if (result.isSignedIn) return 'done';
  switch (result.nextStep.signInStep) {
    case 'CONFIRM_SIGN_UP': return 'verify';
    case 'RESET_PASSWORD':
    case 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED': return 'forgot';
    default: throw new Error('Additional verification is required. Contact the lodge.');
  }
}
