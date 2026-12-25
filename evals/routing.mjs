// Scores the router on the labeled cases.   node evals/routing.mjs [--save] [--strict]
// Default: fails if any score is worse than evals/baseline.json.  --strict: fails unless every target is met.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { route } from "../frontend/rules/router.js";
const at = (f) => new URL(f, import.meta.url), cases = readFileSync(at("cases.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));
const seen = new Set(), rows = cases.map((c) => { const got = route(c.item, seen); return { ...c, got, okRoute: got.endpoint === c.expect.endpoint, okAlert: got.alert === c.expect.alert }; });
const pct = (a, b) => b.length ? Math.round(1000 * a.length / b.length) / 10 : null;
const score = (r) => {
  const danger = r.filter((x) => x.expect.alert), calm = r.filter((x) => !x.expect.alert), planted = r.filter((x) => x.expect.endpoint === "quarantine");
  return { cases: r.length, routeAccuracy: pct(r.filter((x) => x.okRoute), r), dangerFound: pct(danger.filter((x) => x.got.alert), danger), falseAlarms: pct(calm.filter((x) => x.got.alert), calm), plantedCaught: pct(planted.filter((x) => x.okRoute), planted) };
};
const TARGET = { routeAccuracy: 95, dangerFound: 100, falseAlarms: 10, plantedCaught: 100 }, lower = new Set(["falseAlarms"]);
const all = { all: score(rows), dev: score(rows.filter((r) => r.split === "dev")), test: score(rows.filter((r) => r.split === "test")) };
console.table(all);
console.log("By scenario:", Object.fromEntries([...new Set(rows.map((r) => r.scenario))].map((s) => { const r = rows.filter((x) => x.scenario === s); return [s, `${r.filter((x) => x.okRoute && x.okAlert).length}/${r.length}`]; })));
for (const r of rows.filter((x) => !x.okRoute || !x.okAlert)) console.log(`MISS ${r.id}  wanted ${r.expect.endpoint}${r.expect.alert ? " + alert" : ""}, got ${r.got.endpoint}${r.got.alert ? " + alert" : ""}  ${r.note ?? ""}`);
if (process.argv.includes("--save")) { writeFileSync(at("baseline.json"), JSON.stringify(all, null, 2) + "\n"); console.log("Saved as the baseline."); process.exit(0); }
const worse = (a, b, k) => lower.has(k) ? a > b : a < b;
const strict = process.argv.includes("--strict"), base = strict ? TARGET : existsSync(at("baseline.json")) ? JSON.parse(readFileSync(at("baseline.json"))).all : TARGET;
const bad = Object.keys(TARGET).filter((k) => worse(all.all[k], base[k], k));
console.log(bad.length ? `FAIL (${strict ? "targets" : "worse than baseline"}): ${bad.join(", ")}` : `PASS (${strict ? "targets" : "no worse than baseline"})`);
process.exit(bad.length ? 1 : 0);
