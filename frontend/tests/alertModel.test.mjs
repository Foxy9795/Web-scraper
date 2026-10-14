import test from "node:test";
import assert from "node:assert/strict";
import { groupOf, describeTrigger, gapToTarget, needsHistory } from "../src/app/alerts/alertModel.ts";

const fmt = (n) => `$${n.toFixed(2)}`;

test("alerts are grouped as paused, fired or waiting", () => {
  assert.equal(groupOf({ is_active: false, last_triggered_at: "2026-10-01T00:00:00Z" }), "paused");
  assert.equal(groupOf({ is_active: true, last_triggered_at: "2026-10-01T00:00:00Z" }), "fired");
  assert.equal(groupOf({ is_active: true, last_triggered_at: null }), "waiting");
});

test("the trigger is described in words, in the alert's own currency", () => {
  assert.equal(describeTrigger({ alert_type: "TARGET_PRICE", target_price: 229, threshold_value: null, notify_on_restock: false }, fmt), "Price at or below $229.00");
  assert.equal(describeTrigger({ alert_type: "PERCENT_BELOW_TARGET", target_price: 200, threshold_value: 15, notify_on_restock: false }, fmt), "15% or more below $200.00");
  assert.equal(describeTrigger({ alert_type: "RESTOCK", target_price: 0, threshold_value: null, notify_on_restock: true }, fmt), "Back in stock");
});

test("an unknown alert type is named, not guessed", () => {
  assert.equal(describeTrigger({ alert_type: "PERCENT_DROP", target_price: 0, threshold_value: 10, notify_on_restock: false }, fmt), 'Alert type "PERCENT_DROP"');
});

test("history-based alerts say they need history", () => {
  assert.equal(needsHistory("ALL_TIME_LOW"), true);
  assert.equal(needsHistory("PERCENTILE_RANGE"), true);
  assert.equal(needsHistory("TARGET_PRICE"), false);
});

test("the gap to the target is only computed from real prices", () => {
  assert.equal(gapToTarget(null, 100), null);
  assert.equal(gapToTarget(0, 100), null);
  assert.equal(gapToTarget(120, undefined), null);
  const g = gapToTarget(250, 200);
  assert.equal(g.amount, 50);
  assert.equal(Math.round(g.pct), 20);
  assert.equal(g.reached, false);
  assert.equal(gapToTarget(190, 200).reached, true);
});
