// Syntax-check every inline <script> in a built HTML page without running it.
// Usage: node scripts/check_script.mjs dist/index.html
import { readFileSync } from "node:fs";
import vm from "node:vm";

const file = process.argv[2];
if (!file) { console.error("usage: node scripts/check_script.mjs <page.html>"); process.exit(2); }

const html = readFileSync(file, "utf8");
const blocks = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi)].map((m) => m[1]);
if (!blocks.length) { console.error(`${file}: no inline script found`); process.exit(1); }

blocks.forEach((code, i) => new vm.Script(code, { filename: `${file}#script${i + 1}` }));
console.log(`${file}: ${blocks.length} inline script(s) parse OK`);
