// Turns one lead into the list of messages that cross the network. The screen only plays them back.
import { decide, compose, mayAct, AGENCIES } from "./policy.js";
import { classify } from "./classify.js";
import { route } from "./router.js";
import { CASES } from "./cases.js";
export const ATTACKS = ["forged", "replay", "planted", "bulk", "leak"];
export function random(seed) { let a = seed >>> 0; return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

export function plan(n, { seed = 7, attacks = true } = {}) {
  const r = random(seed * 1000 + n), base = CASES[(n - 1) % CASES.length], p = { ...base, consent: false }, hops = [], decisions = [];
  const hop = (from, to, kind, says, extra = {}) => hops.push({ from, to, kind, says, ...extra });
  const desk = p.origin, deskName = AGENCIES[desk].name, item = { channel: p.channel, mime: p.channel === "document" ? "application/pdf" : "text/plain", text: p.headline };
  const routed = route(item); p.danger ||= routed.alert;
  const what = { stations: "A cable from overseas", inbox: "New email", docs: "New document", calls: "New recording", tips: "New lead" }[p.from], mark = classify({ text: p.headline, names: [p.name], from: p.from });
  p.level = mark.level;
  hop(p.from, "classify", "arrive", `${what}`);
  hop("classify", "vault", "store", "Sealed copy stored");
  hop("classify", "router", "mark", `${mark.level}. ${mark.why[0]}`, { mark });
  hop("router", desk, "read", `Routed to ${routed.endpoint}. ${deskName} reads it`, { endpoint: routed.endpoint });
  if (p.danger) hop("router", "officer", "alert", "Danger now. The duty officer is awake");
  hop(desk, "exchange", "ask", `${deskName} asks who should know`);
  for (const to of [...new Set([...p.needs, ...p.wants])]) {
    let d = decide(p, to);
    if (d.verdict === "hold" && p.originatorControl && !p.consent && p.sourced) {
      decisions.push(d); hop("exchange", desk, "ask", `${d.rule}. Asking ${deskName}`);
      p.consent = true; hop(desk, "exchange", "ok", `${deskName} agrees, if the source stays hidden`); d = decide(p, to);
    }
    decisions.push(d);
    const name = AGENCIES[to].name;
    if (d.verdict === "deny") { hop("exchange", to, "deny", `${name}: refused. ${d.rule}`); continue; }
    if (d.verdict === "hold") { hop("exchange", "officer", "hold", `${name}: held. ${d.rule}`); continue; }
    if (d.human === "before") hop("exchange", "officer", "approve", `Release to ${name}? ${d.rule}`, { gate: to });
    const m = compose(p, d);
    hop("exchange", to, d.verdict, `${name}: ${d.verdict === "full" ? "full report" : "tear line only"}${d.masked ? ", name hidden" : ""}`, { message: m, after: to });
  }
  const [who, act] = p.action ?? [], got = decisions.some((d) => d.to === who && ["full", "tearline"].includes(d.verdict));
  if (who && (who === desk || got) && mayAct(who, act)) { hop("exchange", who, "act", `${AGENCIES[who].name}: ${({ arrest: "make the arrest", stop: "stop them", search: "go in", watch: "watch, and wait" })[act]}`, { after: who }); hop(who, "vault", "result", p.end, { after: who }); }
  else hop(desk, "vault", "result", p.end);
  if (attacks && r() < 0.34) {
    const kind = ATTACKS[Math.floor(r() * ATTACKS.length)], open = hops.map((h, i) => [h, i]).filter(([h]) => ["full", "tearline", "ask"].includes(h.kind));
    const [h, i] = open[Math.floor(r() * open.length)]; hops.splice(i + 1, 0, { from: h.from, to: h.to, kind: "attack", attack: kind, says: "", after: h.after });
  }
  return { n, lead: p, mark, routed, decisions, hops };
}
