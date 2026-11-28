import { afterEach, describe, expect, it, vi } from "vitest";
import { errorMessage, getJson, METRICS, postJson } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("api helpers", () => {
  it("returns parsed JSON on success", async () => {
    stubFetch(200, { shots: [] });
    await expect(getJson("/api/shots")).resolves.toEqual({ shots: [] });
  });

  it("throws the server's error message on failure", async () => {
    stubFetch(400, { error: "Choose a supported golf club." });
    await expect(postJson("/api/settings", { club: "x" })).rejects.toThrow(
      "Choose a supported golf club."
    );
  });

  it("falls back to a status message when the error has no body", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 500 })));
    await expect(getJson("/api/status")).rejects.toThrow("Request failed (500).");
  });

  it("sends JSON bodies with a content type header", async () => {
    const fetchMock = stubFetch(200, {});
    await postJson("/api/analyze", { shot: { ball_speed: 1 } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/analyze");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });
    expect(JSON.parse(init.body)).toEqual({ shot: { ball_speed: 1 } });
  });

  it("converts unknown errors to text", () => {
    expect(errorMessage(new Error("boom"))).toBe("boom");
    expect(errorMessage("plain")).toBe("plain");
  });

  it("lists every metric the backend can send", () => {
    expect(METRICS.map((metric) => metric.key)).toHaveLength(15);
  });
});
