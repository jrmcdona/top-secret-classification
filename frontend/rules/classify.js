// The first thing that happens to anything that arrives: how secret is it?
// This is a suggestion with reasons. For Secret and above, a person confirms the marking later.
// When two rules disagree, the higher level wins.
const RULES = [
  ["Top Secret", /\b(asset|intercept|source codename)\s+[A-Z]{3,}/, "It names a hidden source"],
  ["Secret", /\b(judge|senator|witness)('s)?\b/i, "Someone under protection is in it"],
  ["Secret", /\b(bank|account|wire|money)\b.{0,30}\b(in|to|from)\s+(Macau|Zurich|Cyprus|Panama|Tallinn|the Caymans)\b/i, "Foreign bank records"],
  ["Secret", /\b(being held|hostage|kidnapp?ed|ransom)\b/i, "A life depends on it staying quiet"],
];
const ORDER = ["Unclassified", "Sensitive", "Secret", "Top Secret"];
export function classify({ text = "", names = [], from = "" }) {
  const hits = RULES.filter(([, r]) => r.test(text)).map(([level, , why]) => ({ level, why }));
  if (from === "stations" && !hits.length) hits.push({ level: "Secret", why: "It came from overseas" });
  if (!hits.length) hits.push(names.some((n) => text.includes(n)) ? { level: "Sensitive", why: "It names a person in an open case" } : { level: "Unclassified", why: "Nothing in it needs protecting" });
  hits.sort((a, b) => ORDER.indexOf(b.level) - ORDER.indexOf(a.level));
  return { level: hits[0].level, why: hits.filter((h) => h.level === hits[0].level).map((h) => h.why), confirm: ORDER.indexOf(hits[0].level) >= 2 };
}
