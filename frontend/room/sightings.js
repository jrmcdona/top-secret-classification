// Where a tip says someone was. For drawing only: no rule or agent uses it, and it decides nothing.
// A tip is only a claim, so the pages call these alleged sightings. A place that isn't clearly named is not guessed.
import CITIES from "./cities.js";
const STATES = { alabama: "AL", alaska: "AK", arizona: "AZ", arkansas: "AR", california: "CA", colorado: "CO", connecticut: "CT", delaware: "DE", florida: "FL", georgia: "GA", hawaii: "HI", idaho: "ID", illinois: "IL", indiana: "IN", iowa: "IA", kansas: "KS", kentucky: "KY", louisiana: "LA", maine: "ME", maryland: "MD", massachusetts: "MA", michigan: "MI", minnesota: "MN", mississippi: "MS", missouri: "MO", montana: "MT", nebraska: "NE", nevada: "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC", "north dakota": "ND", ohio: "OH", oklahoma: "OK", oregon: "OR", pennsylvania: "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", tennessee: "TN", texas: "TX", utah: "UT", vermont: "VT", virginia: "VA", washington: "WA", "west virginia": "WV", wisconsin: "WI", wyoming: "WY", "d.c.": "DC", dc: "DC" };
const CODES = new Set(Object.values(STATES)), names = new Intl.DisplayNames(["en"], { type: "region" }), byName = new Map();
for (const c of CITIES.split(";")) { const [n, r, lon, lat] = c.split("|"), k = n.toLowerCase(), us = r === r.toUpperCase(); if (!byName.has(k)) byName.set(k, []); byName.get(k).push({ n, r, at: [+lon, +lat], us, land: us ? "" : names.of(r.toUpperCase()) }); }
// A place someone is at counts more than one he left, and that more than one he may be going to
const AT = /\b(?:in|at|near|outside|around|downtown|central|by|through|across|over in|down in|up in)(?: of)?(?: the| downtown| central| north| south| east| west)* $/i, LEFT = /\b(?:from|left|leaving|fled) $/i, TO = /\b(?:to|for|toward|towards) $/i, NOT = /\b(?:not|never|isn['’]t|wasn['’]t)(?: \w+)? (?:in|at|near) $/i;
const label = (c) => `${c.n}, ${c.us ? c.r : c.land}`;

/** { name, at: [lon, lat] }, or null. text: a tip, or a place such as "Tulsa, OK" */
export function placeIn(text) {
  const t = String(text ?? "").replace(/\s+/g, " "), words = [...t.matchAll(/[\p{L}][\p{L}.'’-]*/gu)]; let best = null;
  for (let i = 0; i < words.length; i++) for (let n = Math.min(4, words.length - i); n > 0; n--) {
    const start = words[i].index, last = words[i + n - 1], end = last.index + last[0].length, raw = t.slice(start, end).replace(/[.'’]s$|[.]$/, ""), found = byName.get(raw.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()); if (!found) continue;
    const before = t.slice(Math.max(0, start - 40), start), after = t.slice(end), s = /^,? (new hampshire|new jersey|new mexico|new york|north carolina|north dakota|rhode island|south carolina|south dakota|west virginia|d\.c\.?|[a-z]+)(?![a-z])/i.exec(after), word = s?.[1], state = word && (STATES[word.toLowerCase()] ?? (CODES.has(word) ? word : /^,/.test(after) && CODES.has(word.toUpperCase()) ? word.toUpperCase() : null));
    const land = found.find((c) => c.land && new RegExp(`^,? ${c.land.replace(/[^\p{L} ]/gu, ".")}\\b`, "iu").test(after)), sure = land ?? (state && found.find((c) => c.r === state)); if (NOT.test(before)) break;
    // Without a state or a country, it has to look like a place: a capital letter, and a word such as "in" before it
    const how = AT.test(before) ? 3 : LEFT.test(before) ? 2 : TO.test(before) ? 1 : 0; if (!sure && (!how || !/^\p{Lu}/u.test(raw) || (state && !sure))) break;
    const score = how * 2 + (sure ? 3 : 0) + n * .1, c = sure ?? found[0]; if (!best || score > best.score) best = { score, name: label(c), at: c.at }; i += n - 1; break;
  }
  return best && { name: best.name, at: best.at };
}
