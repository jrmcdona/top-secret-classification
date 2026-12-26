// Golden answers: inputs with the decision the rules must give. The Python back end is tested against the same files.
//   node evals/golden.mjs           checks that the JavaScript rules still match
//   node evals/golden.mjs --write   rewrites them. Do this only after changing a rule on purpose
import { readFileSync, writeFileSync } from "node:fs";
import { decide, compose, AGENCIES, LEVELS } from "../frontend/rules/policy.js";
import { classify } from "../frontend/rules/classify.js";
import { route } from "../frontend/rules/router.js";
import { CASES } from "../frontend/rules/cases.js";
import { random } from "../frontend/rules/engine.js";
const file = (n) => new URL(`../contracts/golden/${n}.jsonl`, import.meta.url), r = random(42), any = (a) => a[Math.floor(r() * a.length)], ids = Object.keys(AGENCIES).filter((k) => !AGENCIES[k].abroad);
const RUN = {
  classification: ({ item }) => classify(item),
  routing: ({ item, seen }) => route(item, new Set(seen)),
  sharing: ({ packet, to }) => { const decision = decide(packet, to); return { decision, message: compose(packet, decision) }; },
};
const INPUT = {
  classification: () => [...CASES.map((c) => ({ item: { text: c.headline, names: [c.name], from: c.from } })), { item: { text: "The cafeteria closes at noon.", names: [], from: "inbox" } }, { item: { text: "Nothing to report.", names: [], from: "stations" } }, { item: { text: "asset COLD HARBOR met the judge.", names: [], from: "stations" } }],
  routing: () => { const seen = new Set(); return readFileSync(new URL("cases.jsonl", import.meta.url), "utf8").trim().split("\n").map((l) => { const { item } = JSON.parse(l), x = { item, seen: [...seen] }; if (item.contentHash) seen.add(item.contentHash); return x; }); },
  sharing: () => Array.from({ length: 400 }, () => ({ to: any(ids), packet: { name: "NAME-7", headline: "NAME-7 seen by SRC-9", source: "SRC-9", tearline: r() < 0.8 ? "NAME-7 may be in Tulsa" : null, level: any(LEVELS), origin: any(["fbi", "cia"]), foreign: r() < 0.5, danger: r() < 0.2, usPerson: r() < 0.7, originatorControl: r() < 0.3, consent: r() < 0.5, sourced: r() < 0.9, needs: ids.filter(() => r() < 0.5), needsName: ids.filter(() => r() < 0.5) } })),
};
let bad = 0;
for (const [name, run] of Object.entries(RUN)) {
  if (process.argv.includes("--write")) { const rows = INPUT[name]().map((input) => ({ input, expect: run(input) })); writeFileSync(file(name), rows.map((x) => JSON.stringify(x)).join("\n") + "\n"); console.log(`${name}: wrote ${rows.length}`); continue; }
  const rows = readFileSync(file(name), "utf8").trim().split("\n").map((l) => JSON.parse(l)), miss = rows.filter((x) => JSON.stringify(run(x.input)) !== JSON.stringify(x.expect)); bad += miss.length;
  console.log(`Golden ${name}: ${rows.length - miss.length} of ${rows.length} match`);
}
process.exit(bad ? 1 : 0);
