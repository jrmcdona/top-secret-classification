// The demo tips: one for each case, about that person, with a place the globe knows and nothing that wakes the duty officer.
import { readFileSync } from "node:fs";
import { TIPS } from "../frontend/room/tips.js";
import { placeIn } from "../frontend/room/sightings.js";
import { route } from "../frontend/rules/router.js";
const cases = JSON.parse(readFileSync(new URL("../backend/dragnet/cases.json", import.meta.url))); let bad = 0, n = 0;
const check = (ok, what) => { n++; if (!ok) { bad++; console.log("  MISS", what); } };
check(TIPS.length === cases.length, "one for each");
for (const [i, t] of TIPS.entries()) { const c = cases[i], all = t.tip + " " + t.address, r = route({ text: t.tip, mime: "text/plain" }), others = cases.filter((o) => o !== c && all.includes(o.n));
  check(t.tip.includes(c.n), `${c.n}: the name`); check(!others.length, `${c.n}: someone else is in it`); check(t.tip.includes("{day}"), `${c.n}: the day`); check(!!placeIn(t.tip), `${c.n}: the globe finds no place`); check(!r.alert && r.endpoint === "fast", `${c.n}: ${r.endpoint} ${r.why}`); check(t.tip.length <= 600, `${c.n}: ${t.tip.length} characters, 600 fit in the box`); }
console.log(`Demo tips: ${n - bad} of ${n} checks passed.`); console.log(bad ? "FAIL" : "PASS"); process.exit(bad ? 1 : 0);
