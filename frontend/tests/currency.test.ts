import test from "node:test";
import assert from "node:assert/strict";
import { convertPriceInput } from "../src/lib/format.ts";

test("repeated switches use the original input even with fractional rates", () => {
  for (const rate of [359.29, 380.23]) {
    for (let i = 0; i < 20; i++) {
      assert.equal(Number(convertPriceInput("400000", "AMD", "USD", rate)), Number((400000 / rate).toFixed(2)));
      assert.equal(convertPriceInput("400000", "AMD", "AMD", rate), "400000");
    }
  }
});
