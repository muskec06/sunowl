import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./client";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  it("refreshes once on 401 and retries", async () => {
    const f = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(json(401, { error: { code: "unauthorized", message: "x" } }))
      .mockResolvedValueOnce(json(200, { id: 1 })) // /auth/refresh
      .mockResolvedValueOnce(json(200, [{ id: 7 }]));
    await expect(api("/sites", { fetchImpl: f })).resolves.toEqual([{ id: 7 }]);
    expect(f.mock.calls.map((c) => c[0])).toEqual(["/api/sites", "/api/auth/refresh", "/api/sites"]);
    expect(f.mock.calls[0]![1]!.credentials).toBe("include");
  });

  it("does not loop when refresh fails and maps the uniform error body", async () => {
    const f = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(json(401, { error: { code: "unauthorized", message: "oturum yok", request_id: "r1" } }))
      .mockResolvedValueOnce(json(401, { error: { code: "unauthorized", message: "no refresh" } }));
    const err = await api("/sites", { fetchImpl: f }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 401, code: "unauthorized", message: "oturum yok", requestId: "r1" });
    expect(f).toHaveBeenCalledTimes(2);
  });

  it("never refreshes for the login call itself", async () => {
    const f = vi.fn<typeof fetch>().mockResolvedValue(json(401, { error: { code: "unauthorized", message: "bad" } }));
    await expect(api("/auth/login", { method: "POST", body: {}, fetchImpl: f })).rejects.toBeInstanceOf(ApiError);
    expect(f).toHaveBeenCalledTimes(1);
    expect(f.mock.calls[0]![1]!.headers).toEqual({ "Content-Type": "application/json" });
  });

  it("handles 204 and non-JSON errors", async () => {
    const f = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response("boom", { status: 502, statusText: "Bad Gateway" }));
    await expect(api("/auth/logout", { method: "POST", fetchImpl: f })).resolves.toBeUndefined();
    await expect(api("/version", { fetchImpl: f })).rejects.toMatchObject({ status: 502, code: "http_502" });
  });
});
