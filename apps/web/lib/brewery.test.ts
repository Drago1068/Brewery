import { beforeEach, describe, expect, it, vi } from "vitest";

import { DEFAULT_NAME, cachedLogo, cachedName, fitLogo, initials, onBreweryChange, rememberBrewery } from "./brewery";

describe("brewery name", () => {
  beforeEach(() => window.localStorage.clear());

  it("makes a two-letter badge", () => {
    expect(initials(DEFAULT_NAME)).toBe("BP");
    expect(initials("Hop & Barrel Brewing")).toBe("HB");
    expect(initials("kettleworks")).toBe("KE");
    expect(initials("&")).toBe("");
  });

  it("falls back to the default and tells the header about changes", () => {
    const listener = vi.fn();
    const stop = onBreweryChange(listener);
    expect(cachedName()).toBe(DEFAULT_NAME);
    rememberBrewery({ brewery_name: "Test Kettle Works", brewery_logo_version: "abc" });
    rememberBrewery({ brewery_name: "Test Kettle Works", brewery_logo_version: "abc" });
    expect(cachedLogo()).toBe("abc");
    expect(cachedName()).toBe("Test Kettle Works");
    expect(listener).toHaveBeenCalledTimes(1);
    rememberBrewery({ brewery_name: null, brewery_logo_version: null });
    expect(cachedName()).toBe(DEFAULT_NAME);
    expect(cachedLogo()).toBe("");
    stop();
  });

  it("shrinks big logos and keeps their shape", () => {
    expect(fitLogo(1024, 512)).toEqual([256, 128]);
    expect(fitLogo(100, 60)).toEqual([100, 60]);
    expect(fitLogo(0, 0)).toEqual([256, 256]);
  });
});

describe("several breweries", () => {
  it("sends the brewery the page shows, and refuses quietly swapping it", async () => {
    vi.resetModules();
    window.localStorage.clear();
    window.sessionStorage.setItem("csrf_token", "t");
    const { apiFetch, noteOpenBrewery } = await import("./api");
    const fetchMock = vi.fn(async () => new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const sent = () => (fetchMock.mock.calls.at(-1) as unknown as [string, { headers: Record<string, string> }])[1].headers["X-Brewery-Id"];

    await apiFetch("/recipes");
    expect(sent()).toBeUndefined();
    noteOpenBrewery("home");
    await apiFetch("/recipes");
    expect(sent()).toBe("home");

    // Another tab opened "production": this page still says "home", the next one starts right.
    noteOpenBrewery("production");
    await apiFetch("/recipes");
    expect(sent()).toBe("home");
    expect(window.localStorage.getItem("brewing.breweryId")).toBe("production");

    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: "x", code: "BREWERY_CHANGED" }), { status: 409 }));
    await expect(apiFetch("/recipes")).rejects.toThrow("Another brewery was opened");
    vi.unstubAllGlobals();
  });
  it("gets a new token and resends when another tab replaced this one's", async () => {
    vi.resetModules();
    window.sessionStorage.setItem("csrf_token", "old");
    const { apiFetch } = await import("./api");
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ code: "CSRF_REJECTED" }), { status: 403 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ csrf_token: "new" }), { status: 200 }))
      .mockResolvedValueOnce(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/recipes", { method: "POST", body: "{}" });
    expect(fetchMock.mock.calls[2][1].headers["X-CSRF-Token"]).toBe("new");
    vi.unstubAllGlobals();
  });
});
