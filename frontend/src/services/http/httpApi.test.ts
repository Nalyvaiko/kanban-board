import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { loadCurrentUser, onSessionExpired } from "@/lib/session";

import { ApiError } from "../types";
import { HttpJiraApi } from "./httpApi";

const TOKEN_KEY = "kanban_auth_token";

function memoryStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
}

function respond(status: number, body: unknown, statusText = "") {
  const text = body === undefined ? "" : typeof body === "string" ? body : JSON.stringify(body);
  return Promise.resolve(new Response(status === 204 ? null : text, { status, statusText }));
}

let storage: ReturnType<typeof memoryStorage>;
let fetchMock: ReturnType<typeof vi.fn>;
let expired: number;
let unsubscribe: () => void;

beforeEach(() => {
  storage = memoryStorage();
  vi.stubGlobal("window", { localStorage: storage, location: { origin: "http://localhost" } });
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  expired = 0;
  unsubscribe = onSessionExpired(() => {
    expired += 1;
  });
});

afterEach(() => {
  unsubscribe();
  vi.unstubAllGlobals();
});

describe("a token the server no longer accepts", () => {
  it("is cleared and announced when an authenticated request gets a 401", async () => {
    storage.setItem(TOKEN_KEY, "stale-token");
    fetchMock.mockReturnValueOnce(respond(401, { message: "Sign in required", status: 401 }));

    await expect(new HttpJiraApi().listProjects()).rejects.toMatchObject({ status: 401 });
    expect(storage.getItem(TOKEN_KEY)).toBeNull();
    expect(expired).toBe(1);
  });

  it("does not announce an expiry for a 401 on a request sent without a token", async () => {
    fetchMock.mockReturnValueOnce(
      respond(401, { message: "Incorrect email or password", status: 401 }),
    );

    await expect(
      new HttpJiraApi().login({ email: "a@example.com", password: "nope" }),
    ).rejects.toThrow("Incorrect email or password");
    expect(expired).toBe(0);
  });

  it("leaves the token alone on other errors", async () => {
    storage.setItem(TOKEN_KEY, "good-token");
    fetchMock.mockReturnValueOnce(respond(403, { message: "Forbidden", status: 403 }));

    await expect(new HttpJiraApi().listProjects()).rejects.toMatchObject({ status: 403 });
    expect(storage.getItem(TOKEN_KEY)).toBe("good-token");
    expect(expired).toBe(0);
  });

  it("is dropped when /auth/me says there is no session", async () => {
    storage.setItem(TOKEN_KEY, "unknown-token");
    fetchMock.mockReturnValueOnce(respond(200, null));

    expect(await new HttpJiraApi().getCurrentUser()).toBeNull();
    expect(storage.getItem(TOKEN_KEY)).toBeNull();
  });
});

describe("logout", () => {
  it("clears the token even when the server can't be reached", async () => {
    storage.setItem(TOKEN_KEY, "token");
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(new HttpJiraApi().logout()).rejects.toThrow("Failed to fetch");
    expect(storage.getItem(TOKEN_KEY)).toBeNull();
  });
});

describe("error responses", () => {
  it("reads the top-level {message, status} shape", async () => {
    storage.setItem(TOKEN_KEY, "token");
    fetchMock.mockReturnValueOnce(respond(404, { message: "Project not found", status: 404 }));
    await expect(new HttpJiraApi().getProject("p1")).rejects.toThrow("Project not found");
  });

  it("still reads the older {detail: {message}} shape", async () => {
    storage.setItem(TOKEN_KEY, "token");
    fetchMock.mockReturnValueOnce(
      respond(404, { detail: { message: "Project not found", status: 404 } }),
    );
    await expect(new HttpJiraApi().getProject("p1")).rejects.toThrow("Project not found");
  });

  it("turns a non-JSON error page into an ApiError instead of a SyntaxError", async () => {
    storage.setItem(TOKEN_KEY, "token");
    fetchMock.mockReturnValueOnce(respond(502, "<html>Bad Gateway</html>", "Bad Gateway"));

    const error = await new HttpJiraApi().listProjects().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ message: "Bad Gateway", status: 502 });
  });
});

describe("loadCurrentUser", () => {
  it("returns the user", async () => {
    const user = { id: "u1", name: "Ada" } as never;
    expect(await loadCurrentUser(() => Promise.resolve(user))).toBe(user);
  });

  it("treats a failed lookup as signed out instead of throwing", async () => {
    expect(
      await loadCurrentUser(() => Promise.reject(new TypeError("Failed to fetch"))),
    ).toBeNull();
  });
});
