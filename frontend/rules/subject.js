// Turns what a model heard into a person on the board, or refuses to. Plain code: the model suggests, this decides.
const PICK = {
  sex: ["f", "m"], build: ["thin", "average", "heavy", "muscular"], height: ["short", "average", "tall"], skin: ["pale", "fair", "olive", "tan", "brown", "deep"],
  hair: ["black", "dark", "brown", "red", "blond", "gray", "white"], style: ["bald", "buzz", "short", "slick", "curly", "long", "bun", "hood"], beard: ["none", "stubble", "short", "full", "mustache"], eyes: ["Blue", "Green", "Brown", "Gray", "Hazel"],
};
export const LOOK = PICK, ROLES = ["suspect", "victim", "witness", "none"];
const tidy = (v, n) => typeof v === "string" && v.trim() ? v.trim().replace(/\s+/g, " ").slice(0, n) : null;
// A name that slipped into a description is taken out, whole or in part
const noName = (v, name) => { for (const w of [name, ...(typeof name === "string" ? name.split(/\s+/) : [])]) if (typeof w === "string" && w.length > 2) v = v?.replace(new RegExp(`(?<![\\p{L}])${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}])`, "giu"), "they"); return v; };
/** Keeps only what is allowed. Anything unknown, odd or left out becomes null. Nothing is filled in. */
export function clean(raw, name) {
  if (!raw || typeof raw !== "object") return null; const words = (v, n) => noName(tidy(v, n), name), l = raw.look && typeof raw.look === "object" ? raw.look : {}, look = {};
  for (const k in PICK) look[k] = PICK[k].includes(l[k]) ? l[k] : null;
  look.age = Number.isFinite(l.age) && l.age >= 18 && l.age <= 95 ? Math.round(l.age) : null; const minor = Number.isFinite(l.age) && l.age < 18;
  return { role: ROLES.includes(raw.role) ? raw.role : "none", minor, look, marks: words(raw.marks, 90), clothes: words(raw.clothes, 90), vehicle: words(raw.vehicle, 90), why: words(raw.why, 90), same: Number.isInteger(raw.same_as) ? raw.same_as : null };
}
export const facts = (s) => [...Object.values(s.look), s.marks, s.vehicle].filter((v) => v && v !== "none").length;   // clothes change, so they don't count
const near = (a, b) => { const w = (t) => new Set((t ?? "").toLowerCase().match(/\p{L}{4,}|\d{3,}/gu) ?? []), A = w(a), B = w(b); return [...A].filter((x) => B.has(x) || [...B].some((y) => x.slice(0, 4) === y.slice(0, 4))).length; };
/** Compares two descriptions. Sex and average height or build are too common to count as a match, but sex can rule one out. */
export function compareTo(s, one) {
  let agree = 0, clash = 0; for (const k in s.look) { const a = s.look[k], b = one.look?.[k]; if (a == null || b == null) continue; if (k === "age") Math.abs(a - b) <= 8 ? agree++ : Math.abs(a - b) > 15 ? clash++ : 0; else if (a === b) k === "sex" || a === "average" || a === "none" ? 0 : agree++; else if (["sex", "eyes", "skin"].includes(k)) clash++; }   // hair, beard and weight can change
  if (near(s.marks, one.marks)) agree++; if (near(s.vehicle, one.vehicle) >= 2) agree++; return { agree, clash };
}
/** known: the subjects already on the board. The model may point to one. The details decide. Returns { open, same, reason } */
export function decideSubject(reading, known = []) {
  const s = reading?.subject; if (reading?.person) return { open: false, reason: "Already one of the twenty" };
  if (!s || s.role === "none") return { open: false, reason: "No one is described" };
  if (s.role !== "suspect") return { open: false, reason: `The person described is a ${s.role}, not a suspect` };
  if (s.minor) return { open: false, reason: "A child is never put on the board" };
  if (reading.planted) return { open: false, reason: "The signal gives orders to the machine" };
  if (!s.why) return { open: false, reason: "Nothing says what they did" };
  const one = s.same && known.find((k) => k.id === s.same); if (one) { const { agree, clash } = compareTo(s, one); if (agree >= 2 && !clash) return { open: false, same: one.id, reason: `Agrees with Subject ${one.id} on ${agree} details` }; if (agree && !clash) return { open: false, reason: `Could be Subject ${one.id}, but one detail is not enough` }; }
  if (facts(s) < 2) return { open: false, reason: "Too little to go on. Two details are needed" };
  return { open: true, reason: `${facts(s)} details, and a reason to look for them` };
}
/** The description in words. What nobody said is left out. */
export function describe(s) {
  const l = s.look, who = { f: "Woman", m: "Man" }[l.sex] ?? "Person", hair = l.style === "bald" ? "bald" : [l.style && !["hood", "bun"].includes(l.style) ? l.style : null, l.hair, l.hair || ["short", "long", "curly"].includes(l.style) ? "hair" : null].filter(Boolean).join(" ");
  return [who + (l.age ? `, about ${l.age}` : ""), l.height && l.height !== "average" ? l.height : null, l.build && l.build !== "average" ? l.build : null, hair || null, l.style === "bun" ? "worn up" : l.style === "hood" ? "wears a hood" : null, l.beard && l.beard !== "none" ? { stubble: "stubble", mustache: "mustache" }[l.beard] ?? `${l.beard} beard` : null, l.skin ? `${l.skin} skin` : null, l.eyes ? `${l.eyes.toLowerCase()} eyes` : null].filter(Boolean).join(", ");
}
export const unknown = (s) => Object.entries({ age: "age", height: "height", build: "build", hair: "hair", eyes: "eyes" }).filter(([k]) => !s.look[k] && !(k === "hair" && s.look.style === "bald")).map(([, v]) => v);
