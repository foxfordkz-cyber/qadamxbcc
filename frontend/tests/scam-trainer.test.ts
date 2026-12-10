import assert from "node:assert/strict";
import { test } from "node:test";
import { trainerScenarios, trainerUi } from "../src/content/trainer";

test("the trainer has exactly eight situations with unique ids", () => {
  assert.equal(trainerScenarios.length, 8);
  assert.equal(new Set(trainerScenarios.map(item => item.id)).size, 8);
});

test("every situation has non-empty Kazakh and Russian text", () => {
  for (const item of trainerScenarios) {
    for (const field of [item.source, item.text, item.explanation]) {
      assert.ok(field.kk.trim(), `${item.id} kk is empty`);
      assert.ok(field.ru.trim(), `${item.id} ru is empty`);
    }
    for (const option of item.options) {
      assert.ok(option.label.kk.trim() && option.label.ru.trim(), `${item.id} option ${option.id} label is empty`);
    }
  }
  for (const [key, value] of Object.entries(trainerUi)) {
    assert.ok(value.kk.trim() && value.ru.trim(), `ui ${key} is empty`);
  }
});

test("each situation has two distinct answers and exactly one correct one", () => {
  for (const item of trainerScenarios) {
    assert.equal(item.options.length, 2, `${item.id} must have two answers`);
    assert.notEqual(item.options[0].id, item.options[1].id, `${item.id} answers must differ`);
    const correct = item.options.filter(option => option.id === item.correct);
    assert.equal(correct.length, 1, `${item.id} must have exactly one correct answer`);
  }
});
