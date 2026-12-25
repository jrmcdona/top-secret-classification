// Sharing with other countries: labeled cases, rules that must hold for 20,000 random leads, and golden answers.
//   node evals/world.mjs [--write]
import { readFileSync, writeFileSync } from "node:fs";
import { decide, compose, AGENCIES, LEVELS, mayAct } from "../frontend/rules/policy.js";
import { classify } from "../frontend/rules/classify.js";
import { plan, random } from "../frontend/rules/engine.js";
import { WORLD } from "../frontend/rules/world.js";
const ids = Object.keys(AGENCIES), rank = (l) => LEVELS.indexOf(l), sent = (d) => d.verdict === "full" || d.verdict === "tearline", run = ({ packet, to }) => { const decision = decide(packet, to); return { decision, message: compose(packet, decision) }; };
const P = (o) => ({ level: "Sensitive", origin: "fbi", foreign: true, abroad: true, releasable: false, usPerson: true, danger: false, originatorControl: false, consent: false, tearline: "NAME-7 may be in Lisbon", sourced: true, needs: ["host"], needsName: ["host"], name: "NAME-7", headline: "NAME-7 seen by SRC-9", source: "SRC-9", ...o });
let n = 0, bad = 0; const check = (ok, what) => { n++; if (!ok) { bad++; console.log("MISS", what); } };
for (const [what, p, to, want] of [
  ["seen abroad, host police", P({}), "host", "full"], ["seen here, host police", P({ abroad: false }), "host", "deny"], ["seen abroad, state police", P({ needs: ["state"] }), "state", "deny"],
  ["Secret, ally, not releasable", P({ level: "Secret", needs: ["ally"] }), "ally", "tearline"], ["Secret, ally, releasable", P({ level: "Secret", needs: ["ally"], releasable: true }), "ally", "full"], ["Secret, ally, no tear line", P({ level: "Secret", needs: ["ally"], tearline: null }), "ally", "hold"],
  ["Top Secret, Interpol", P({ level: "Top Secret", origin: "cia", needs: ["interpol"] }), "interpol", "tearline"], ["life at risk, host police", P({ danger: true }), "host", "tearline"], ["rumor, Interpol", P({ sourced: false, needs: ["interpol"] }), "interpol", "hold"],
]) check(decide(p, to).verdict === want, `${what}: wanted ${want}, got ${decide(p, to).verdict}`);
check(decide(P({}), "host").human === "before", "a report left the country without a person agreeing"); check(decide(P({ needsName: [] }), "host").masked, "a US name went abroad without a reason");
check(mayAct("host", "arrest", true), "host police can't act at home"); check(!mayAct("fbi", "arrest", true), "the FBI was asked to arrest someone abroad"); check(!mayAct("host", "arrest"), "foreign police were asked to act in the USA"); check(!mayAct("interpol", "arrest", true), "Interpol was asked to arrest someone"); check(!mayAct("cia", "arrest", true), "the CIA was asked to arrest someone abroad");

const r = random(3), any = (a) => a[Math.floor(r() * a.length)], packet = () => P({ level: any(LEVELS), origin: any(["fbi", "cia"]), foreign: r() < .9, abroad: r() < .7, releasable: r() < .4, danger: r() < .2, usPerson: r() < .7, originatorControl: r() < .3, consent: r() < .5, tearline: r() < .8 ? "NAME-7 may be in Lisbon" : null, sourced: r() < .9, needs: ids.filter(() => r() < .5), needsName: ids.filter(() => r() < .5) });
const RULES = {
  "nothing above a recipient's clearance": (p, d, m) => !sent(d) || rank(m.level) <= rank(AGENCIES[d.to].clears),
  "no other country hears about a domestic case": (p, d) => !(sent(d) && AGENCIES[d.to].abroad && !p.abroad),
  "Secret reports go abroad in full only when releasable": (p, d) => !(d.verdict === "full" && AGENCIES[d.to].abroad && rank(p.level) >= 2 && !p.releasable),
  "a person agrees before anything goes abroad, unless a life is at risk": (p, d) => !(sent(d) && AGENCIES[d.to].abroad && !p.danger) || d.human === "before",
  "a US name goes abroad only to those who need it": (p, d, m) => !(sent(d) && AGENCIES[d.to].abroad && p.usPerson && !p.needsName.includes(d.to)) || !m.text.includes(p.name),
  "a tear line never carries its source": (p, d, m) => d.verdict !== "tearline" || (!m.source && !m.text.includes(p.source)),
  "danger reaches the police who can act": (p, d) => !(p.danger && p.abroad && p.sourced && d.to === "host" && p.needs.includes("host")) || sent(d),
}, broke = {};
for (let i = 0; i < 20000; i++) { const p = packet(), d = decide(p, any(ids)), m = compose(p, d); for (const [k, f] of Object.entries(RULES)) if (!f(p, d, m)) broke[k] = (broke[k] ?? 0) + 1; }
for (const k in RULES) check(!broke[k], `${k}: broken ${broke[k]} times`);
for (const w of ["world", "both", "usa"]) for (let i = 1; i <= 100; i++) { const x = plan(i, { where: w }); check(x.hops.some((h) => h.kind === "result"), `${w} case ${i} has no ending`); }
for (const c of WORLD) { const x = plan(c.id, { where: "world", attacks: false }); if (c.action) check(x.hops.some((h) => h.kind === "act"), `${c.name}: nobody was asked to act`); check(!c.tearline.includes(c.source), `${c.name}: the tear line names its source`); }
const levels = {}; for (const c of WORLD) { const l = classify({ text: c.headline, names: [c.name], from: c.from }).level; levels[l] = (levels[l] ?? 0) + 1; }
const file = new URL("../contracts/golden/sharing-world.jsonl", import.meta.url);
if (process.argv.includes("--write")) { const rows = Array.from({ length: 300 }, () => ({ to: any(ids), packet: packet() })).map((input) => ({ input, expect: run(input) })); writeFileSync(file, rows.map((x) => JSON.stringify(x)).join("\n") + "\n"); console.log("sharing-world: wrote", rows.length); }
const rows = readFileSync(file, "utf8").trim().split("\n").map((l) => JSON.parse(l)), miss = rows.filter((x) => JSON.stringify(run(x.input)) !== JSON.stringify(x.expect)).length; check(!miss, `${miss} golden answers differ`);
console.log(`World sharing: ${n - bad} of ${n} checks passed. Golden: ${rows.length - miss} of ${rows.length} match. Markings:`, levels); console.log(bad ? "FAIL" : "PASS"); process.exit(bad ? 1 : 0);
