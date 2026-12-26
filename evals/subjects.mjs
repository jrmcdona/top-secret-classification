// Tests the rules that decide whether a signal puts someone new on the board. No model is called.
import { clean, decideSubject, describe, facts, LOOK } from "../frontend/rules/subject.js";
import { random } from "../frontend/rules/engine.js";
let n = 0, bad = 0; const check = (ok, what) => { n++; if (!ok) { bad++; console.log("MISS", what); } };
const S = (o = {}, look = {}) => clean({ role: "suspect", why: "Carried a painting out of a gallery", look: { sex: "f", hair: "red", ...look }, ...o }), D = (s, r = {}, known) => decideSubject({ subject: s, person: null, planted: false, ...r }, known);
check(D(S()).open, "a described suspect should open a case");
check(!D(S({ role: "victim" })).open, "a victim became a suspect"); check(!D(S({ role: "witness" })).open, "a witness became a suspect"); check(!D(S({}, { age: 11 })).open, "a child was put on the board");
check(!D(S({}, { hair: null })).open, "one detail was enough"); check(!D(S({ why: null })).open, "a case opened with no reason"); check(!D(S(), { planted: true }).open, "a planted signal opened a case"); check(!D(S(), { person: { id: 3 } }).open, "one of the twenty got a second case");
check(!D(S({ clothes: "green coat" }, { hair: null })).open, "clothes counted as a lasting detail");
const K = (look, o = {}) => [{ id: 21, look, marks: null, vehicle: null, ...o }], T = (o, l, k) => D(S({ same_as: 21, ...o }, l), {}, k);
check(T({}, { height: "tall" }, K({ sex: "f", hair: "red", height: "tall" })).same === 21, "a repeat sighting was not joined"); check(!T({}, { height: "tall" }, K({ sex: "f", hair: "red" })).same, "joined on one detail");
check(T({}, { height: "tall" }, K({ sex: "m", hair: "red", height: "tall" })).open, "joined a woman to a man because the model said so"); check(T({}, {}, K({ sex: "f", hair: "black", build: "heavy" })).open, "joined with nothing in common");
check(T({ marks: "Limping" }, {}, K({ sex: "f", hair: "red" }, { marks: "Limps on her left leg" })).same === 21, "a limp was not recognized"); check(D(S({ same_as: 99 }), {}, K({})).open, "an unknown number blocked a new case");
check(!JSON.stringify(clean({ role: "suspect", why: "Vera Stone ran", marks: "Stone tattoo" }, "Vera Stone")).match(/Vera|Stone/), "a name got through");
const odd = clean({ role: "king", look: { sex: "x", hair: "<b>red</b>", age: "forty", eyes: "blue" }, marks: 7, why: " ".repeat(5) }); check(odd.role === "none" && Object.values(odd.look).every((v) => v === null) && !odd.marks && !odd.why, "odd values got through"); check(clean(null) === null && !D(null).open, "nothing should open nothing");
check(!describe(S()).includes("eyes"), "an unknown detail was described"); check(describe(S({}, { age: 40, height: "tall", style: "long" })) === "Woman, about 40, tall, long red hair", `description reads: ${describe(S({}, { age: 40, height: "tall", style: "long" }))}`);
const r = random(5), any = (a) => a[Math.floor(r() * a.length)]; let opened = 0;
for (let i = 0; i < 20000; i++) { const look = {}; for (const k in LOOK) if (r() < .35) look[k] = r() < .9 ? any(LOOK[k]) : "nonsense"; if (r() < .5) look.age = Math.floor(r() * 90); const role = any(["suspect", "victim", "witness", "none", "?"]), s = clean({ role, look, why: r() < .8 ? "x" : null, marks: r() < .3 ? "limp" : null }), planted = r() < .1, person = r() < .1 ? {} : null, d = decideSubject({ subject: s, planted, person }); if (d.open) { opened++; if (role !== "suspect" || planted || person || facts(s) < 2 || !s.why || look.age < 18) check(false, "a random signal opened a case it should not"); } }
check(opened > 500, "almost nothing opens a case"); console.log(`New people: ${n - bad} of ${n} checks passed. 20,000 random readings, ${opened} opened a case.`); console.log(bad ? "FAIL" : "PASS"); process.exit(bad ? 1 : 0);
