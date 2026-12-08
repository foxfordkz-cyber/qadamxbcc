// Android 11 ships WebView 83 when Chrome is not updated. A single newer construct makes a
// whole module fail to load and the app opens blank, so every shipped script is checked.
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "acorn";
import { ancestor } from "acorn-walk";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "www");
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) { if (!full.endsWith(path.join("vendor", "ocr"))) walk(full); }
    else if (/\.m?js$/.test(name)) files.push(full);
  }
})(root);

// Chrome 83 lacks these (first supported version in brackets).
const RUNTIME = [
  [/\.replaceAll\(/, "String#replaceAll (85)"],
  [/\.at\(-?\d/, "Array#at (92)"],
  [/Object\.hasOwn\(/, "Object.hasOwn (93)"],
  [/\.findLast(Index)?\(/, "findLast (97)"],
  [/structuredClone\(/, "structuredClone (98)"],
];

test("every shipped script parses and runs on WebView 83", () => {
  const problems = [];
  for (const file of files) {
    const source = readFileSync(file, "utf8");
    const name = path.relative(root, file);
    let ast;
    try {
      ast = parse(source, { ecmaVersion: 2022, sourceType: "module", locations: true, allowAwaitOutsideFunction: true });
    } catch (error) {
      problems.push(name + ": " + error.message);
      continue;
    }
    ancestor(ast, {
      AssignmentExpression(node) {
        if (["||=", "&&=", "??="].includes(node.operator)) problems.push(`${name}:${node.loc.start.line} logical assignment ${node.operator} (85)`);
      },
      AwaitExpression(node, _state, parents) {
        if (!parents.some((p) => /Function/.test(p.type))) problems.push(`${name}:${node.loc.start.line} top-level await (89)`);
      },
      MethodDefinition(node) {
        if (node.key.type === "PrivateIdentifier") problems.push(`${name}:${node.loc.start.line} private method (84)`);
      },
      StaticBlock(node) { problems.push(`${name}:${node.loc.start.line} static block (94)`); },
    });
    for (const [pattern, label] of RUNTIME) {
      const match = pattern.exec(source);
      if (match) problems.push(`${name}:${source.slice(0, match.index).split("\n").length} ${label}`);
    }
  }
  assert.deepEqual(problems, []);
});
