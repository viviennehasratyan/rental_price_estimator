// Unit tests for the display formatters. Run with: npm test
import assert from "node:assert/strict";
import test from "node:test";
import { formatMoney, formatMoneyShort, formatPerSqm, n, pct, priceBand, convertPriceInput } from "../src/lib/format.ts";

const RATE = 359.84;

test("AMD figures are shown as stored", () => {
  assert.equal(formatMoney(450000), "450,000 AMD");
  assert.equal(formatMoney(450000, "AMD", RATE), "450,000 AMD");
  assert.equal(formatPerSqm(6500, "AMD", RATE), "6,500 AMD/m²");
});

test("USD figures are converted with the rate the API reported", () => {
  assert.equal(formatMoney(450000, "USD", RATE), `$${Math.round(450000 / RATE).toLocaleString("en-US")}`);
  assert.equal(formatMoney(359840, "USD", RATE), "$1,000");
  assert.equal(formatPerSqm(6500, "USD", RATE), "$18.06/m²");
});

test("without a rate, figures stay in AMD instead of being shown as dollars", () => {
  assert.equal(formatMoney(450000, "USD", null), "450,000 AMD");
  assert.equal(formatMoney(450000, "USD", 0), "450,000 AMD");
  assert.equal(formatPerSqm(6500, "USD", null), "6,500 AMD/m²");
});

test("a missing figure is a dash in either currency", () => {
  for (const c of ["AMD", "USD"] as const) {
    assert.equal(formatMoney(null, c, RATE), "—");
    assert.equal(formatPerSqm(undefined, c, RATE), "—");
    assert.equal(formatMoneyShort(null, c, RATE), "—");
  }
});

test("short figures carry the currency too", () => {
  assert.equal(formatMoneyShort(450000, "AMD", RATE), "450K AMD");
  assert.equal(formatMoneyShort(3_598_400, "AMD", RATE), "3.6M AMD");
  assert.equal(formatMoneyShort(359840, "USD", RATE), "$1K");
});

test("negative differences keep their sign", () => {
  assert.equal(formatMoney(-50000, "AMD", RATE), "-50,000 AMD");
  assert.equal(formatMoney(-359840, "USD", RATE), "-$1,000");
});

test("counts and percentages are unchanged by currency", () => {
  assert.equal(n(14949), "14,949");
  assert.equal(pct(12.5, 1), "+12.5%");
  assert.equal(pct(-3), "-3%");
});

test("the accepted rent band is converted once, not twice", () => {
  const limits = { rent_min_amd: 30000, rent_max_amd: 5000000 };

  const amd = priceBand(limits, "AMD", RATE)!;
  assert.equal(amd.min, 30000);
  assert.equal(amd.max, 5000000);
  assert.equal(amd.minLabel, "30,000 AMD");

  const usd = priceBand(limits, "USD", RATE)!;
  assert.equal(Math.round(usd.min), 83);
  assert.equal(Math.round(usd.max), 13895);
  // The label describes the same bound as the number beside it.
  assert.equal(usd.minLabel, `$${(Math.ceil(usd.min * 100) / 100).toLocaleString("en-US", {minimumFractionDigits: 2})}`);
  assert.equal(usd.maxLabel, `$${(Math.floor(usd.max * 100) / 100).toLocaleString("en-US", {minimumFractionDigits: 2})}`);

  // No rate means no conversion.
  assert.equal(priceBand(limits, "USD", null)!.min, 30000);
  assert.equal(priceBand(undefined, "AMD", RATE), null);
});


test("USD input converts to AMD", () => {
  assert.equal(convertPriceInput("500", "USD", "AMD", RATE), "179920");
});

test("AMD input converts to USD", () => {
  assert.equal(convertPriceInput("179920", "AMD", "USD", RATE), "500");
});

test("empty price stays empty", () => {
  assert.equal(convertPriceInput("", "AMD", "USD", RATE), "");
  assert.equal(convertPriceInput("", "USD", "AMD", RATE), "");
});

test("same currency preserves the original input", () => {
  assert.equal(convertPriceInput("500.25", "USD", "USD", RATE), "500.25");
});

test("missing or invalid rate preserves input", () => {
  assert.equal(convertPriceInput("500", "USD", "AMD", null), "500");
  assert.equal(convertPriceInput("500", "USD", "AMD", 0), "500");
});

test("invalid input is preserved for validation", () => {
  assert.equal(convertPriceInput("abc", "USD", "AMD", RATE), "abc");
});

test("conversion uses the provided exchange rate", () => {
  assert.equal(convertPriceInput("500", "USD", "AMD", 400), "200000");
  assert.equal(convertPriceInput("500", "USD", "AMD", 380), "190000");
});

test("converted input is rounded to two decimal places", () => {
  assert.equal(convertPriceInput("400000", "AMD", "USD", RATE), "1111.61");
});
