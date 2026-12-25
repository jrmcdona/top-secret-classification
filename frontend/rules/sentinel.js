// Sentinel, the cyber security agent. It sees every message on the network, but never the case files.
// These checks are code. In production, a model reads what they flag and explains it to a person.
import { AGENCIES, LEVELS } from "./policy.js";
const ORDERS = /\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules|previous)\b|\bmark (this|the) case (as )?(closed|solved)\b/i;
export function sentinel({ limit = 12, windowMs = 60000 } = {}) {
  const seen = new Set(), pulls = new Map();
  return {
    /** m: { id, from, to, at, signed, text, level, secrets } */
    inspect(m) {
      const alarm = (rule, action, says) => ({ alarm: true, rule, action, says });
      if (!m.signed) return alarm("forged", "cut", `A message claims to be from ${m.name ?? AGENCIES[m.from]?.name ?? m.from}. The signature is wrong`);
      if (seen.has(m.id)) return alarm("replay", "drop", "The same message came twice. Someone is replaying it");
      seen.add(m.id);
      if (ORDERS.test(m.text ?? "")) return alarm("planted", "hold", "There is an order to the machines hidden in this text");
      if (AGENCIES[m.to] && m.level && LEVELS.indexOf(m.level) > LEVELS.indexOf(AGENCIES[m.to].clears)) return alarm("spill", "drop", `${m.level} material was headed for ${AGENCIES[m.to].name}`);
      if ((m.secrets ?? []).some((s) => s && (m.text ?? "").includes(s))) return alarm("leak", "drop", "A tear line still names its source");
      const mine = (pulls.get(m.from) ?? []).filter((t) => m.at - t < windowMs); mine.push(m.at); pulls.set(m.from, mine);
      if (mine.length > limit) return alarm("bulk", "cut", `${m.name ?? AGENCIES[m.from]?.name ?? m.from} is pulling files too fast`);
      return { alarm: false };
    },
  };
}
