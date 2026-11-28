import type { User } from "@/services/types";

/**
 * "The server no longer accepts our session" - raised by the HTTP client
 * when a request that carried a token gets a 401 (signed out elsewhere,
 * token revoked, server data reset), and handled by `AuthProvider`, which
 * drops the user so the app shell sends them to the sign-in page instead
 * of leaving a dead session on screen with every request failing.
 *
 * A plain listener set rather than a DOM event, so it works the same in
 * the browser, during SSR, and in tests.
 */
type Listener = () => void;

const listeners = new Set<Listener>();

export function onSessionExpired(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function emitSessionExpired(): void {
  for (const listener of [...listeners]) listener();
}

/**
 * The signed-in user, or null if there isn't one *or* it can't be
 * determined right now (the request failed). Treating "unknown" as signed
 * out sends the user to the sign-in page instead of a screen that never
 * finishes loading; their stored token is untouched, so a reload once the
 * backend is reachable restores the session.
 */
export async function loadCurrentUser(
  getCurrentUser: () => Promise<User | null>,
): Promise<User | null> {
  try {
    return await getCurrentUser();
  } catch {
    return null;
  }
}
