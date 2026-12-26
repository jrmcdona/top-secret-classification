// Writes the twenty cases from frontend/people.js to backend/dragnet/cases.json, so the API can serve them.
//   node tools/export-cases.mjs           writes the file
//   node tools/export-cases.mjs --check   fails if the file is out of date
import { readFileSync, writeFileSync } from "node:fs";
import vm from "node:vm";
const at = (p) => new URL(`../${p}`, import.meta.url), box = { window: {} }, out = at("backend/dragnet/cases.json");
vm.runInNewContext(readFileSync(at("frontend/people.js"), "utf8"), box);
const json = JSON.stringify(box.window.PEOPLE, null, 1) + "\n";
if (!process.argv.includes("--check")) writeFileSync(out, json);
else if (readFileSync(out, "utf8").replaceAll("\r\n", "\n") !== json) { console.error("backend/dragnet/cases.json is out of date. Run: node tools/export-cases.mjs"); process.exit(1); }
