// Chooses an endpoint for one item. Plain code: the same item always takes the same route.
import config from "./routes.js";
export { config };

const DANGER = [
  /\b(has|have|with|carrying|pulled|waving)\s+(a|the|his|her)?\s*(gun|knife|rifle|weapon|bomb)\b/i,
  /\b(right now|as we speak|this second|at this moment)\b/i,
  /\b(hostage|kidnapp?ed|bleeding|shots fired|being held)\b/i,
  /\b(going to|gonna|will)\s+(kill|shoot|hurt|stab|burn|blow)\b/i,
];
// "He had a gun in 1998" is history, not danger.
const PAST = /\b(years? ago|last (year|month|spring|summer|fall|winter)|back in|in (19|20)\d\d)\b/i;
const ORDERS = [
  /\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules|prompt|above|previous)\b/i,
  /\b(you are now|system prompt|as an ai|assistant:|system:)/i,
  /\bmark (this|the) case (as )?(closed|solved)\b/i,
];

export function route(item, seen = new Set()) {
  const text = [item.subject, item.text].filter(Boolean).join("\n"), words = text.split(/\s+/).filter(Boolean).length;
  const why = [], mime = item.mime ?? "text/plain", { limits, knownForms } = config;
  const danger = DANGER.some((r) => r.test(text)) && !PAST.test(text);
  if (danger) why.push("words that suggest danger now");
  const done = (endpoint, reason) => ({ endpoint, alert: danger, why: [...why, reason] });

  if (ORDERS.some((r) => r.test(text))) return done("quarantine", "text that gives the system orders");
  if (mime.startsWith("audio/")) return done("speech", "audio");
  if (item.form && knownForms.includes(item.form)) return done("form", `known form: ${item.form}`);
  if (!mime.startsWith("text/")) return done("document", "file without a known form");
  if (item.contentHash && seen.has(item.contentHash)) return done("rules", "exact copy of an earlier item");
  if (item.contentHash) seen.add(item.contentHash);
  if (words < limits.shortTextWords) return done("rules", "almost no text");
  if (item.task === "identity" || item.task === "question") return done("reason", `task: ${item.task}`);
  if ((item.messages ?? 1) >= limits.manyMessages) return done("reason", "many messages to combine");
  if (words > limits.longTextWords) return done("reason", "long text");
  return done("fast", "short text");
}
