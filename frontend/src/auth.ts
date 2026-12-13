import {UserManager, WebStorageStateStore, type User} from 'oidc-client-ts';

const authority = import.meta.env.VITE_COGNITO_AUTHORITY;
const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID;
const redirectUri = import.meta.env.VITE_COGNITO_REDIRECT_URI;
const domain = import.meta.env.VITE_COGNITO_DOMAIN;
const base = import.meta.env.VITE_API_BASE_URL;
if (base && (!authority || !clientId || !redirectUri || !domain)) throw new Error('Missing Cognito configuration');
export const auth = base ? new UserManager({
  authority, client_id:clientId, redirect_uri:redirectUri, response_type:'code', scope:'openid',
  userStore:new WebStorageStateStore({store:window.sessionStorage}),
  stateStore:new WebStorageStateStore({store:window.sessionStorage}),
  automaticSilentRenew:false,
}) : null;
export async function accessToken():Promise<string> {
  if (!auth) throw new Error('Authentication is not configured');
  const user:User|null = await auth.getUser();
  if (!user || user.expired) { await auth.removeUser(); window.dispatchEvent(new Event('cloudpixels-session-expired')); throw new Error('Session expired. Sign in again.'); }
  return user.access_token;
}
export async function signOut() {
  if (!auth) return;
  await auth.removeUser();
  const url = new URL('/logout', domain);
  url.searchParams.set('client_id',clientId);
  url.searchParams.set('logout_uri',new URL('/',redirectUri).href);
  window.location.assign(url.toString());
}
