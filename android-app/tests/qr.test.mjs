import assert from "node:assert/strict";
import test from "node:test";
import jsQR from "jsqr";
import { qrMatrix, qrSvg } from "../www/qr.mjs";

function decode(modules, scale = 4) {
  const quiet = 4, size = (modules.length + quiet * 2) * scale;
  const pixels = new Uint8ClampedArray(size * size * 4).fill(255);
  modules.forEach((row, y) => row.forEach((dark, x) => {
    if (!dark) return;
    for (let dy = 0; dy < scale; dy++) for (let dx = 0; dx < scale; dx++) {
      const at = (((y + quiet) * scale + dy) * size + (x + quiet) * scale + dx) * 4;
      pixels[at] = pixels[at + 1] = pixels[at + 2] = 0;
    }
  }));
  return jsQR(pixels, size, size)?.data;
}

test("every supported version decodes back to the same text", () => {
  const seen = new Set();
  for (const length of [1, 10, 20, 26, 40, 60, 80, 100, 120, 150, 180, 213]) {
    const text = "https://saq-bol.test/r/" + "x".repeat(Math.max(0, length - 23)).slice(0, Math.max(0, length - 23));
    const value = text.slice(0, length);
    const modules = qrMatrix(value);
    seen.add((modules.length - 17) / 4);
    assert.equal(decode(modules), value, `length ${length}`);
  }
  assert.deepEqual([...seen].sort((a, b) => a - b), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  assert.throws(() => qrMatrix("x".repeat(214)), RangeError);
});

test("a receipt check link stays small and the SVG escapes its label", () => {
  const url = "https://saq-bol-jury.up.railway.app/r/AbCdEfGhIjKlMnOpQrStUv.7f3a91c20b4e";
  assert.ok(qrMatrix(url).length <= 37);
  assert.equal(decode(qrMatrix(url)), url);
  const svg = qrSvg(url, 'Проверка "квитанции" <1>');
  assert.match(svg, /^<svg class="qr"/);
  assert.ok(svg.includes('aria-label="Проверка &#34;квитанции&#34; &#60;1&#62;"'));
  assert.ok(!svg.includes("<1>"));
  assert.ok(svg.length < 6000, "row runs keep the markup small");
  assert.equal(decode(qrMatrix("Түбіртек · Квитанция")), "Түбіртек · Квитанция");
});
