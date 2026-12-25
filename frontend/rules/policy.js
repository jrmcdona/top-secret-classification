// Who may be told what. Plain code, so every decision can be repeated, tested and explained.
// A simplified model for a story. It is not the real rulebook of any agency.
export const LEVELS = ["Unclassified", "Sensitive", "Secret", "Top Secret"];
export const AGENCIES = {
  fbi:      { name: "FBI",             clears: "Top Secret", acts: true },
  cia:      { name: "CIA",             clears: "Top Secret", acts: false },   // no police powers, no domestic role
  marshals: { name: "US Marshals",     clears: "Secret",     acts: true },
  border:   { name: "Border",          clears: "Secret",     acts: true },
  fusion:   { name: "Fusion center",   clears: "Secret",     acts: false, home: true },
  state:    { name: "State police",    clears: "Sensitive",  acts: true,  home: true },
  local:    { name: "Local police",    clears: "Sensitive",  acts: true,  home: true },
  host:     { name: "Host police",     clears: "Sensitive",  acts: true,  abroad: true },   // the country where it happens
  interpol: { name: "Interpol",        clears: "Sensitive",  acts: false, abroad: true },   // passes notices on, arrests no one
  ally:     { name: "Allied service",  clears: "Secret",     acts: false, abroad: true },
};
const rank = (l) => LEVELS.indexOf(l);

/** p: { level, origin, foreign, abroad, releasable, usPerson, danger, needs, needsName, originatorControl, consent, tearline, sourced }
 *  abroad: it is happening in another country.   releasable: other countries may read the full report
 *  verdict: full | tearline | hold | deny.   human: before | after | none */
export function decide(p, to) {
  const a = AGENCIES[to], out = (verdict, rule, human = "none", masked = false) => ({ to, verdict, rule, human, masked });
  if (!a) return out("deny", "Unknown recipient");
  if (to === p.origin) return out("deny", "Already has it");
  if (to === "cia" && !p.foreign) return out("deny", "Domestic matter. Not the CIA’s business");
  if (a.abroad && !p.abroad) return out("deny", "It is happening here. No other country needs it");
  if (a.home && p.abroad) return out("deny", "Beyond its reach");
  if (!p.needs.includes(to)) return out("deny", "No need to know");
  if (!p.sourced) return out("hold", "No source behind it", "before");
  const above = rank(p.level) > rank(a.clears), masked = p.usPerson && (p.origin === "cia" || !!a.abroad) && !(p.needsName ?? []).includes(to);
  if (p.danger && a.acts) return above || p.originatorControl || a.abroad ? out("tearline", "Life at risk. Send what they need to act, now", "after", masked) : out("full", "Life at risk. Send now", "after", masked);
  if (p.originatorControl && !p.consent) return out("hold", "The originator has to agree first", "before", masked);
  if (above) return p.tearline ? out("tearline", `Above ${a.clears}. Tear line only`, "before", masked) : out("hold", `Above ${a.clears}, and no tear line exists`, "before", masked);
  if (a.abroad && rank(p.level) >= 2 && !p.releasable) return p.tearline ? out("tearline", "Not for other countries. Tear line only", "before", masked) : out("hold", "Not for other countries, and no tear line exists", "before", masked);
  return out("full", "Cleared, and needs it", a.abroad || rank(p.level) >= 2 ? "before" : "none", masked);
}
/** What actually leaves the building. A tear line never carries the source or the full report. */
export function compose(p, d) {
  if (d.verdict !== "full" && d.verdict !== "tearline") return null;
  const name = d.masked ? "a US person" : p.name;
  return d.verdict === "full" ? p.originatorControl ? { level: p.level, text: p.headline.replaceAll(p.source, "A source").replaceAll(p.name, name) } : { level: p.level, text: p.headline.replaceAll(p.name, name), source: p.source } : { level: AGENCIES[d.to].clears, text: (p.tearline ?? "Act now. Details follow.").replaceAll(p.name, name) };
}
/** Requests to act. The CIA can inform, but it can't be asked to arrest, search or follow anyone.
 *  In another country, only that country's police can act. They can't act here. */
export const mayAct = (to, action, abroad = false) => !!AGENCIES[to]?.acts && !!AGENCIES[to].abroad === abroad && ["arrest", "stop", "search", "watch"].includes(action);
