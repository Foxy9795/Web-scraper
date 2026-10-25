// The dashboard must not claim more than the data shows (project rule: no verdict or "verified" claim without real evidence).
// This scans the page text in src for wording that earlier versions used and that overstated what PriceHound knows.
import test from "node:test";
import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SRC = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "src");
const FORBIDDEN = [
  /Zero Synthetic/i,
  /100% Live Scraped/i,
  /verified 90-day/i,
  /90-Day Verified/i,
  /90-Day Authentic/i,
  /Authenticated with Zero Mock/i,
  />\s*VERIFIED DEAL\s*</,
  /enterprise retailers with verified/i,
  /In-Stock Verified/i,
  /Total Savings Found/,
];

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(p, out);
    else if (/\.(tsx|ts)$/.test(entry.name)) out.push(p);
  }
  return out;
}

test("no page text claims verified or synthetic-free data that the app cannot know", () => {
  const hits = [];
  for (const file of walk(SRC)) {
    const text = fs.readFileSync(file, "utf8");
    for (const re of FORBIDDEN) if (re.test(text)) hits.push(`${path.relative(SRC, file)}: ${re}`);
  }
  assert.deepStrictEqual(hits, []);
});
