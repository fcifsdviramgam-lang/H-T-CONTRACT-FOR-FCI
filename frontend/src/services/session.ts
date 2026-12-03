const TOKEN_KEY = "fci_ht_jwt_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

// This ID partitions browser drafts only. The server independently validates JWTs.
export function getSessionOwner(): string | null {
  try {
    const encoded = getToken()?.split(".")[1];
    if (!encoded) return null;
    const data = JSON.parse(atob(encoded.replace(/-/g, "+").replace(/_/g, "/")));
    return typeof data.sub === "string" ? data.sub : null;
  } catch {
    return null;
  }
}
