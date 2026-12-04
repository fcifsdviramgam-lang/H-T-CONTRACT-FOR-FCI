// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "../App";
import { apiFetch, getToken, setToken } from "../services/api";

const session = vi.hoisted(() => ({ token: "saved-token" as string | null }));
vi.mock("../services/api", () => ({ apiFetch: vi.fn(), getToken: () => session.token,
  setToken: vi.fn((token: string | null) => { session.token = token; }), syncOfflineQueue: vi.fn(), downloadFile: vi.fn() }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: () => <div>Work dashboard</div> }));
vi.mock("../pages/LoginPage", () => ({ LoginPage: () => <div>Sign in form</div> }));
const api = vi.mocked(apiFetch);
const worker = { id: 5, username: "worker", full_name: "Worker", role: "FIELD_USER", role_name: "Field User",
  status: "ACTIVE", must_change_password: false, module_permissions: ["receipt"], preferred_language: "en", locations: [{ depot_id: 1 }] };

beforeEach(() => {
  localStorage.clear(); session.token = "saved-token"; vi.mocked(setToken).mockClear(); api.mockReset();
  api.mockImplementation(async (path) => path === "/api/v1/auth/me" ? worker : []);
});
afterEach(cleanup);

describe("saved session recovery", () => {
  it("retains a valid login when Master data fails and allows a refresh", async () => {
    let mastersFail = true;
    api.mockImplementation(async (path) => {
      if (path === "/api/v1/auth/me") return worker;
      if (path === "/api/v1/masters/depots" && mastersFail) throw new Error("Temporary connection failure");
      return [];
    });
    render(<App />);
    await screen.findByText("Work dashboard");
    expect(screen.getByRole("alert").textContent).toContain("Master data could not be loaded");
    expect(getToken()).toBe("saved-token"); expect(setToken).not.toHaveBeenCalled();
    expect(screen.getAllByRole("button", { name: "Receipt Operation" }).length).toBeGreaterThan(0);
    mastersFail = false;
    fireEvent.click(screen.getByRole("button", { name: "Refresh access" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(getToken()).toBe("saved-token");
  });

  it("preserves the saved token on a transient session failure and retries", async () => {
    api.mockRejectedValueOnce(new Error("Network unavailable"));
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Retry saved session" }));
    await screen.findByText("Work dashboard");
    expect(getToken()).toBe("saved-token"); expect(setToken).not.toHaveBeenCalled();
  });

  it("clears an expired token when the server responds with 401", async () => {
    api.mockRejectedValueOnce(Object.assign(new Error("Session expired"), { status: 401 }));
    render(<App />);
    await screen.findByText("Sign in form");
    expect(screen.getByRole("alert").textContent).toBe("Session expired");
    expect(getToken()).toBeNull(); expect(setToken).toHaveBeenCalledWith(null);
  });
});
