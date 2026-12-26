// How secret 27 invented items are: text, level, and for some the name in it and where it came from. sharing.mjs tests the rules on them, marks.py the agent.
import { pathToFileURL } from "node:url";
import { CASES } from "../frontend/rules/cases.js";

export const MARKS = [...CASES.map((c) => [c.headline, c.level, c.name, c.from]),
  ["The cafeteria closes at noon on Friday.", "Unclassified"], ["Ray Colter's truck was towed.", "Sensitive", "Ray Colter"],
  ["The witness in the port trial has moved to a new address.", "Secret"], ["asset COLD HARBOR wants to meet.", "Top Secret"],
  ["Someone wired him forty thousand from Cyprus.", "Secret"], ["Our man inside the crew says they move on Sunday.", "Top Secret"], ["She won't say where the boy is until she gets the money.", "Secret"]];

if (import.meta.url === pathToFileURL(process.argv[1]).href) console.log(JSON.stringify(MARKS));
