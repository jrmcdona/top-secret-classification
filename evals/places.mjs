// Does the globe turn to the place a tip names? Drawing only: a miss here changes no mark, route or release.
import { placeIn } from "../frontend/room/sightings.js";
import { readFileSync } from "node:fs";
const CASES = [
  ["I saw Ray Colter in Austin, Texas.", "Austin, TX"], ["Ray Colter was at a gas station in Austin this morning.", "Austin, TX"], ["i saw him in austin, texas", "Austin, TX"], ["Austin Texas, by the river, an hour ago.", "Austin, TX"],
  ["He is in Austin, TX right now.", "Austin, TX"], ["He left Austin for Dallas last night.", "Austin, TX"], ["He was in Dallas on his way to Houston.", "Dallas, TX"], ["She drove from Portland to Seattle and is now in Tacoma.", "Tacoma, WA"],
  ["I saw Maren Ostlund near Portland, Maine.", "Portland, ME"], ["I saw Maren Ostlund near Portland.", "Portland, OR"], ["He took a room in Springfield, Missouri.", "Springfield, MO"], ["She was at a hotel in Paris.", "Paris, France"], ["A cafe in Paris, Texas.", "Paris, TX"],
  ["Seen in downtown San Antonio.", "San Antonio, TX"], ["He sold a watch in New York.", "New York, NY"], ["I am sure it was him, outside Washington, D.C.", "Washington, DC"], ["In Mexico City, two days ago.", "Mexico City, Mexico"], ["At a market in Reykjavik.", "Reykjavik, Iceland"], ["Someone like him was in São Paulo.", "Sao Paulo, Brazil"],
  ["He was not in Austin. He was in Waco.", "Waco, TX"], ["Down in El Paso, by the bridge.", "El Paso, TX"], ["Tulsa, OK", "Tulsa, OK"], ["Bismarck, ND", "Bismarck, ND"],
  ["Austin told me he saw Ray Colter.", null], ["My friend Charlotte saw him.", null], ["He paid in cash and left in a hurry.", null], ["He may be mobile and will be reading a paper.", null], ["Ray Colter sat in the back booth at noon.", null], ["He is somewhere in Texas.", null], ["I saw him at the ferry.", null], ["", null], [null, null],
  ["He was with Jackson and Madison all day.", null], ["I work at a diner off the highway. He left in a white pickup.", null],
];
let bad = 0; for (const [text, want] of CASES) { const got = placeIn(text)?.name ?? null; if (got !== want) { bad++; console.log(`  MISS ${JSON.stringify(text)}: wanted ${want}, got ${got}`); } }
const files = JSON.parse(readFileSync(new URL("../backend/dragnet/cases.json", import.meta.url))), spots = files.flatMap((c) => [c.city, ...c.trail.map((t) => t[1])]), lost = [...new Set(spots.filter((s) => !placeIn(s)))];
console.log(`Places in a tip: ${CASES.length - bad} of ${CASES.length}. Places in the case files: ${spots.length - spots.filter((s) => lost.includes(s)).length} of ${spots.length}${lost.length ? ` (not known: ${lost.join("; ")})` : ""}`);
console.log(bad ? "FAIL" : "PASS"); process.exit(bad ? 1 : 0);
