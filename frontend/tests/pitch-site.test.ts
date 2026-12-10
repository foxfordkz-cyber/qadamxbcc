import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import * as pitch from "../src/content/pitch-site";

test("the pitch slides add up to exactly five minutes and have unique anchors", () => {
  assert.equal(pitch.totalSeconds, 300);
  const ids = pitch.slides.map(slide => slide.id);
  assert.equal(new Set(ids).size, ids.length);
  assert.deepEqual(ids.filter(id => id.startsWith("how-")), pitch.how.steps.map((_, i) => `how-${i + 1}`));
});

test("every pitch string has both a Kazakh and a Russian version", () => {
  const seen: string[] = [];
  const walk = (value: unknown, path: string) => {
    if (Array.isArray(value) && value.length === 2 && value.every(item => typeof item === "string")) {
      const [kk, ru] = value as [string, string];
      assert.ok(kk.trim() && ru.trim(), `${path} is empty`);
      seen.push(path);
      return;
    }
    if (Array.isArray(value)) value.forEach((item, i) => walk(item, `${path}[${i}]`));
    else if (value && typeof value === "object") for (const [key, item] of Object.entries(value)) walk(item, `${path}.${key}`);
  };
  for (const [name, value] of Object.entries(pitch)) walk(value, name);
  assert.ok(seen.length > 100, `only ${seen.length} bilingual strings found`);
});

test("evidence links point at files inside the repository", () => {
  for (const metric of pitch.proof.metrics) assert.match(metric.file, /^(docs\/|verify\.sh$)/);
  assert.match(pitch.REPO, /^https:\/\/github\.com\/.+\/blob\/.+\/$/);
});

test("every figure on the evidence and differences slides names a file that exists, on main", () => {
  const root = resolve(import.meta.dirname, "../..");
  for (const { file } of [...pitch.proof.metrics, ...pitch.edge.items, { file: pitch.tech.scaleFile }]) assert.ok(existsSync(resolve(root, file)), `${file} is missing`);
  assert.match(pitch.REPO, /\/blob\/main\/$/);
});

test("headline numbers are the held-out ones and carry the synthetic-data caveat", () => {
  const values = pitch.proof.metrics.map(metric => metric.value);
  for (const figure of ["89,5 %", "2,8 %", "0,086 %"]) assert.ok(values.includes(figure), `${figure} missing`);
  const flat = JSON.stringify(pitch);
  assert.match(flat, /синтетика/);
  assert.doesNotMatch(flat, /95 % точност|production ready|готово к продакшену/i);
  assert.equal(pitch.testCounts.reduce((sum, [, n]) => sum + n, 0), 1546);
});
