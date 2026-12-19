import { UserManager, WebStorageStateStore } from 'oidc-client-ts';

export const localMode = !import.meta.env.VITE_API_URL;
const origin = window.location.origin;
const endpoint = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '');
const host = import.meta.env.VITE_COGNITO_HOST;

export const auth = localMode ? null : new UserManager({
  authority: import.meta.env.VITE_COGNITO_ISSUER,
  metadata: {
    issuer: import.meta.env.VITE_COGNITO_ISSUER,
    authorization_endpoint: host + '/oauth2/authorize',
    token_endpoint: host + '/oauth2/token',
    jwks_uri: import.meta.env.VITE_COGNITO_ISSUER + '/.well-known/jwks.json',
  },
  client_id: import.meta.env.VITE_COGNITO_CLIENT_ID,
  redirect_uri: origin + '/',
  response_type: 'code',
  scope: 'openid email',
  userStore: new WebStorageStateStore({ store: window.sessionStorage }),
});

export async function signOut() {
  await auth.removeUser();
  const query = new URLSearchParams({ client_id: import.meta.env.VITE_COGNITO_CLIENT_ID, logout_uri: origin + '/' });
  window.location.assign(host + '/logout?' + query);
}

export async function api(token, path, method = 'GET', body) {
  const headers = token ? { Authorization: 'Bearer ' + token } : {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(endpoint + path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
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
