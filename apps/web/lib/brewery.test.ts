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
