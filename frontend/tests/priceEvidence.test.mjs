// Run with: npm test   (node --test, Node 22+ strips the TypeScript types on import)
import test from "node:test";
import assert from "node:assert/strict";
import {
  assessHistory,
  parseReadingTime,
  describeHistory,
  whatIsMissing,
  changeBetween,
  percentBelowList,
} from "../src/lib/priceEvidence.ts";

const day = 86_400_000;
const ago = (d) => new Date(Date.now() - d * day).toISOString();

test("no readings: nothing is enough", () => {
  const e = assessHistory([]);
  assert.equal(e.readings, 0);
  assert.equal(e.enough, false);
  assert.equal(describeHistory(e), "No price readings yet.");
});

test("two readings a day apart are not enough", () => {
  const e = assessHistory([ago(1), ago(0)]);
  assert.equal(e.readings, 2);
  assert.equal(e.enough, false);
  assert.match(describeHistory(e), /Not enough history yet: 2 readings over 1 day/);
  assert.match(whatIsMissing(e), /3\+ readings spread over 7\+ days/);
});

test("three readings inside one week are not enough", () => {
  assert.equal(assessHistory([ago(6), ago(3), ago(0)]).enough, false);
});

test("two readings far apart are not enough (needs 3 readings)", () => {
  assert.equal(assessHistory([ago(30), ago(0)]).enough, false);
});

test("three readings over 7+ days are enough", () => {
  const e = assessHistory([ago(8), ago(4), ago(0)]);
  assert.equal(e.enough, true);
  assert.equal(whatIsMissing(e), null);
  assert.equal(describeHistory(e), "3 readings over 8 days");
});

test("unreadable timestamps are dropped, never turned into 'now'", () => {
  assert.equal(parseReadingTime(null), null);
  assert.equal(parseReadingTime("not a date"), null);
  assert.equal(assessHistory([null, undefined, "", "garbage"]).readings, 0);
});

test("a stamp without a zone is read as UTC", () => {
  assert.equal(parseReadingTime("2026-10-01 12:00:00").toISOString(), "2026-10-01T12:00:00.000Z");
  assert.equal(parseReadingTime("2026-10-01T12:00:00+02:00").toISOString(), "2026-10-01T10:00:00.000Z");
});

test("change and list-price helpers never guess", () => {
  assert.equal(changeBetween(null, 10), null);
  assert.equal(changeBetween(0, 10), null);
  assert.equal(Math.round(changeBetween(100, 80)), -20);
  assert.equal(percentBelowList(80, 100), 20);
  assert.equal(percentBelowList(100, 100), null);
  assert.equal(percentBelowList(undefined, 100), null);
});
