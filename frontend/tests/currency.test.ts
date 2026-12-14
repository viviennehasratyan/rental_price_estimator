// Currency switching on the estimator form: the figure the user typed must be
// converted, and switching back and forth must not walk it away.
import { describe, expect, it } from "vitest";
import { limitIn, rateFreshness, toAmd, toDisplay } from "../src/lib/format";

const RATE = 359.29;

describe("currency conversion", () => {
  it("converts a USD entry into AMD", () => {
    expect(toAmd(500, "USD", RATE)).toBeCloseTo(500 * RATE, 6);
  });

  it("leaves an AMD entry alone", () => {
    expect(toAmd(400_000, "AMD", RATE)).toBe(400_000);
    expect(toDisplay(400_000, "AMD", RATE)).toBe(400_000);
  });

  it("switching USD to AMD converts $500, it does not read it as 500 AMD", () => {
    const entered = 500;
    const shown = toDisplay(toAmd(entered, "USD", RATE), "AMD", RATE);
    expect(Math.round(shown)).toBe(Math.round(500 * RATE));
    expect(shown).not.toBe(500);
  });

  it("does not drift when the currency is switched repeatedly", () => {
    let amount = 450_000;
    for (let i = 0; i < 50; i += 1) {
      amount = toAmd(toDisplay(amount, "USD", RATE), "USD", RATE);
    }
    expect(amount).toBeCloseTo(450_000, 6);
  });

  it("stays in AMD when no rate is available", () => {
    expect(toDisplay(400_000, "USD", null)).toBe(400_000);
    expect(toAmd(400_000, "USD", null)).toBe(400_000);
  });
});

describe("dynamic limits", () => {
  it("shows the AMD band as entered", () => {
    expect(limitIn(30_000, "AMD", RATE)).toBe("30,000 AMD");
    expect(limitIn(5_000_000, "AMD", RATE)).toBe("5,000,000 AMD");
  });

  it("derives the USD band from the live rate rather than hardcoding it", () => {
    expect(limitIn(30_000, "USD", RATE)).toBe(`$${Math.round(30_000 / RATE)}`);
    expect(limitIn(5_000_000, "USD", RATE)).toBe(`$${Math.round(5_000_000 / RATE).toLocaleString("en-US")}`);
  });

  it("moves the USD band when the rate moves", () => {
    expect(limitIn(30_000, "USD", 300)).not.toBe(limitIn(30_000, "USD", 400));
  });
});

describe("rate freshness wording", () => {
  it("names the fallback tiers", () => {
    expect(rateFreshness("live", true)).toBe("live");
    expect(rateFreshness("cached", true)).toBe("cached");
    expect(rateFreshness("cached", false)).toBe("cached, not refreshed recently");
    expect(rateFreshness("dataset", false)).toBe("historical reference rate");
  });
});
