// The four agents: where they stand on the wall, and what each one answered, in full.
// What a model wrote is shown here only, as text, and only to a signed-in person in live mode.
export const AGENTS = { intake: ["Intake", 66, 28.5], case: ["Case agent", 75.5, 28.5], skeptic: ["Skeptic", 85, 28.5], liaison: ["Liaison", 94, 28.5] };
export const AGENT_LINKS = [["router", "intake"], ["intake", "case"], ["case", "skeptic"], ["skeptic", "liaison"], ["liaison", "exchange"]];
const JOB = {
  intake: "Reads the signal first. Takes out the facts, each with the exact words that say so, and says who it is about.",
  case: "Compares the facts with what is known about this person, and recommends what to do.",
  skeptic: "Looks for what is wrong with the recommendation. It isn’t told the reasons, so that it doesn’t just repeat them.",
  liaison: "Says who else needs to know, and writes it for them. Rules decide who is really told.",
};
const DO = { act: "Act on it", watch: "Watch, and wait", discard: "Discard it" }, WORD = { full: "Full report", tearline: "Tear line", hold: "Held", deny: "Refused" };

/** The answers for story mode, made from the script. No model gives them, and the panel says so */
export function scripted(p, decisions) {
  const act = p.action?.[1];
  return {
    intake: { danger: !!p.danger, facts: [{ what: `About ${p.name}`, quote: p.headline }], dropped: 0 },
    case: { recommendation: act && act !== "watch" ? "act" : "watch", action: { arrest: "Make the arrest.", stop: "Stop them on the way out.", search: "Search the place.", watch: "Watch the place, and wait." }[act] ?? "Keep the case open.", reasons: ["The name is one of the twenty.", ...(p.danger ? ["Someone may be hurt if nobody goes."] : [])] },
    skeptic: { agrees: true, objections: [p.sourced ? "Only one source says so." : "There is no source behind it."] },
    liaison: { needs: [...new Set(p.needs)], headline: p.headline, tearline: p.tearline, decided: decisions },
  };
}

/** d: { mode: live | story | alone | idle, signed, step, waiting }   tools: { esc, nameOf } */
export function panel(k, d, { esc, nameOf }) {
  const say = (t) => `<p>${esc(t)}</p>`, part = (t, html) => html ? `<h3>${t}</h3>${html}` : "", list = (a) => a?.length ? `<ul>${a.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "";
  const top = `<p class="job">${JOB[k]}</p>`, s = d.step;
  if (d.mode === "idle") return top + say("No signal is on the screen.");
  if (d.mode === "alone") return top + say("In story mode, one model reads the signals you send. The four agents work on them in live mode.");
  if (d.mode === "live" && !d.signed) return top + say("Its answer is sealed. Sign in to read it.");
  if (!s) return top + say(d.waiting ? "Hasn’t started on this signal. The agents are switched off between demos." : "It hasn’t answered about this signal.");
  const foot = d.mode === "story" ? "Story mode: this answer is part of the script. No model gave it." : `${s.model ? `Model: ${s.model}. ` : ""}${s.at ? `Answered at ${new Date(s.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}.` : ""}`;
  let body = "";
  if (s.error) body = say("It gave no answer, so a person decides.") + part("Why", say(s.error));
  else if (k === "intake") body = `<p class="big">${s.danger ? "Danger now" : "No danger now"}</p>` + part("Facts, and the words that say so", s.facts.length ? `<ul>${s.facts.map((f) => `<li>${esc(f.what)}<q>${esc(f.quote)}</q></li>`).join("")}</ul>` : say("None.")) + (s.dropped ? say(`${s.dropped} thrown out by the code, because the quote isn’t in the signal.`) : "");
  else if (k === "case") body = `<p class="big">${DO[s.recommendation] ?? esc(s.recommendation)}${Number.isFinite(s.confidence) ? `, ${Math.round(s.confidence * 100)}% sure` : ""}</p>` + say(s.action) + part("Why", list(s.reasons));
  else if (k === "skeptic") body = `<p class="big">${s.agrees ? "No strong objection" : "Don’t act on this yet"}</p>` + part("Doubts", list(s.objections) || say("None."));
  else body = part("Asked for", say(s.needs.map(nameOf).join(", ") || "No one")) + part("For those who are cleared", say(s.headline)) + part("Tear line, for the others", s.tearline ? say(s.tearline) : "") + part("What the rules decided", s.decided?.length ? `<ul>${s.decided.map((x) => `<li>${esc(nameOf(x.to))}: ${esc(WORD[x.verdict] ?? x.verdict)}. ${esc(x.rule)}</li>`).join("")}</ul>` : "");
  return `${top}${body}<p class="foot">${esc(foot)}</p>`;
}
