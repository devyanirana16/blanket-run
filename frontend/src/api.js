import { Amplify } from 'aws-amplify';
import { fetchAuthSession, signOut } from 'aws-amplify/auth';
import { cognitoUserPoolsTokenProvider } from 'aws-amplify/auth/cognito';
import { sessionStorage as tokenStorage } from 'aws-amplify/utils';

export { signOut };
export const localMode = !import.meta.env.VITE_API_URL;
const endpoint = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '');

if (!localMode) {
  Amplify.configure({ Auth: { Cognito: {
    userPoolId: import.meta.env.VITE_COGNITO_ISSUER.replace(/\/$/, '').split('/').pop(),
    userPoolClientId: import.meta.env.VITE_COGNITO_CLIENT_ID,
  } } });
  cognitoUserPoolsTokenProvider.setKeyValueStorage(tokenStorage);
}

// Keep only the subject in React. Amplify owns and refreshes the JWTs.
export async function currentSubject() {
  return (await fetchAuthSession()).tokens?.accessToken.payload.sub;
}

async function accessToken(subject, forceRefresh = false) {
  const jwt = (await fetchAuthSession({ forceRefresh })).tokens?.accessToken;
  if (!jwt || jwt.payload.sub !== subject) {
    window.dispatchEvent(new Event('session-expired'));
    throw new Error('Please sign in again.');
  }
  return jwt.toString();
}

export async function api(token, path, method = 'GET', body) {
  const protectedRequest = !localMode && token;
  const bearer = protectedRequest ? await accessToken(token) : token;
  const headers = bearer ? { Authorization: 'Bearer ' + bearer } : {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const send = () => fetch(endpoint + path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  let response = await send();
  if (protectedRequest && response.status === 401) {
    headers.Authorization = 'Bearer ' + await accessToken(token, true);
    response = await send();
    if (response.status === 401) window.dispatchEvent(new Event('session-expired'));
  }
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.message || 'Request failed.'), data, { status: response.status });
  return data;
}

export async function upload(token, target, file) {
  const form = new FormData();
  if (target.method === 'POST') {
    Object.entries(target.fields).forEach(([key, value]) => form.append(key, value));
    form.append('file', file);
  }
  const response = await fetch(target.url, {
    method: target.method, body: target.method === 'POST' ? form : file,
    headers: target.method === 'PUT' ? { Authorization: 'Bearer ' + token } : undefined,
  });
  if (!response.ok) {
    const data = target.method === 'PUT' ? await response.json() : {};
    throw new Error(data.message || 'Photo upload failed. Please try again.');
  }
}
