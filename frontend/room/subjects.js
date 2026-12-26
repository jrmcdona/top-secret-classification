// The people added since the twenty. Kept in this browser until POST /api/subjects exists.
// A name from a signal is never kept here, shown or spoken. They are only ever "Subject 21", "Subject 22"…
const KEY = "dragnet-subjects"; let mem = [];
export const all = () => { try { return JSON.parse(localStorage.getItem(KEY)) ?? mem; } catch { return mem; } };
const save = (a) => { mem = a; try { localStorage.setItem(KEY, JSON.stringify(a)); } catch {} };
export const find = (id) => all().find((s) => s.id === id) ?? null;
export const face = (s) => `assets/unknown-${s.look.style === "hood" ? "x" : s.look.sex === "f" ? "f" : s.look.sex === "m" ? "m" : "x"}.jpg`;
const sighting = (place, why) => ({ at: new Date().toISOString(), place: place ?? "Place unknown", why });
export function add(s, place) { const a = all(), id = Math.max(20, ...a.map((q) => q.id)) + 1, one = { id, look: s.look, marks: s.marks, clothes: s.clothes, vehicle: s.vehicle, why: s.why, trail: [sighting(place, s.why)] }; save([...a, one]); return one; }
/** A second signal about the same person adds what was missing. It never overwrites what is known. */
export function again(id, s, place) { const a = all(), one = a.find((q) => q.id === id); if (!one) return null; for (const k in one.look) one.look[k] ??= s.look[k] ?? null; for (const k of ["marks", "vehicle"]) one[k] ??= s[k]; one.clothes = s.clothes ?? one.clothes; one.trail.push(sighting(place, s.why)); save(a); return one; }
export const clear = () => save([]);
