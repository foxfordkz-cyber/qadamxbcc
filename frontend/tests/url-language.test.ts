import assert from "node:assert/strict";
import test from "node:test";
import { langFromSearch } from "../src/lib/i18n";

test("?lang= in a shared link picks the language", () => {
  assert.equal(langFromSearch("?lang=ru"), "ru");
  assert.equal(langFromSearch("?tour=1&lang=kk"), "kk");
  assert.equal(langFromSearch("?lang=en"), null);
  assert.equal(langFromSearch(""), null);
});
