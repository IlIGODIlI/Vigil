import {
  BrowserCacheLocation,
  PublicClientApplication,
  type Configuration,
  type RedirectRequest,
} from '@azure/msal-browser';

const clientId = import.meta.env.VITE_ENTRA_CLIENT_ID?.trim() ?? '';
const tenantId = import.meta.env.VITE_ENTRA_TENANT_ID?.trim() ?? '';
const redirectUri =
  import.meta.env.VITE_ENTRA_REDIRECT_URI?.trim() ||
  `${window.location.origin}/login`;

export const isEntraConfigured = Boolean(
  clientId && tenantId && redirectUri
);

const msalConfig: Configuration = {
  auth: {
    clientId,
    ...(tenantId
      ? {
          authority: `https://login.microsoftonline.com/${tenantId}`,
        }
      : {}),
    redirectUri,
    postLogoutRedirectUri: `${window.location.origin}/login`,
  },

  cache: {
    cacheLocation: BrowserCacheLocation.LocalStorage,
  },
};

export const loginRequest: RedirectRequest = {
  scopes: ['openid', 'profile', 'email'],
  redirectUri,
};

export const msalInstance = new PublicClientApplication(msalConfig);

let initPromise: Promise<void> | null = null;

export function ensureMsalInitialized(): Promise<void> {
  if (!initPromise) {
    initPromise = msalInstance.initialize();
  }

  return initPromise;
}

/**
 * The ID token for our API, or null when nobody signed in with Microsoft.
 * MSAL returns its cached token and renews it shortly before it expires.
 */
export async function getIdToken(): Promise<string | null> {
  if (!isEntraConfigured) return null;

  await ensureMsalInitialized();
  const account = msalInstance.getActiveAccount();
  if (!account) return null;

  try {
    const result = await msalInstance.acquireTokenSilent({ ...loginRequest, account });
    return result.idToken;
  } catch {
    return null; // the API answers 401 and the user signs in again
  }
}
