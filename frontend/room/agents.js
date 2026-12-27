// The AI agents: where they stand on the wall, and what each one answered, in full.
// What a model wrote is shown here only, as text.
export const AGENTS = { classify: ["Classification", 76, 21.4], intake: ["Fact Finder", 76, 31.2], cameras: ["Face Match", 76, 41.1], case: ["Case agent", 76, 50.9], skeptic: ["Skeptic", 76, 60.8], liaison: ["Liaison", 76, 70.6], contact: ["Contact", 76, 80.5] };
export const AGENT_LINKS = [["classify", "intake"], ["intake", "cameras"], ["cameras", "case"], ["case", "skeptic"], ["skeptic", "liaison"], ["liaison", "contact"]];
/** What the screen says while this agent has the tip. Without one, it says that the agents are working on it */
export const BUSY = { cameras: "Face Match is comparing the pictures", liaison: "Liaison is writing and sending the report" };
/** What each stop is, for its tooltip. Only AGENTS are AI */
const AGENCY = "Agency";
export const ABOUT = {
  cia: [AGENCY, "Gets foreign matters only."], fbi: [AGENCY, "Runs the manhunt."],
  officer: ["A person", "Decides what the machines may not: alerts, doubts and releases."],
};
export const about = (k) => AGENTS[k] ? ["AI agent", JOB[k]] : ABOUT[k] ?? [AGENCY, "Is told only what the rules allow."];
const JOB = {
  classify: "Judges how secret each tip is, and quotes the words that say so. It can raise the mark that the rules gave, and never lower it.",
  intake: "Takes out the facts, each with the exact words that say so, and says who it is about.",
  cameras: "Compares the known good photo with a still from a camera nearby, and gives a score. It never decides anything by itself.",
  case: "Compares the facts with what is known about this person, and recommends what to do.",
  skeptic: "Looks for what is wrong with the recommendation. It isn’t told the reasons, so that it doesn’t just repeat them.",
  liaison: "Picks which agencies to alert, writes the report, and sends it out. The rules decide who is allowed to get it.",
  contact: "Texts the tipper a question when something is missing. Three at most, only if they agreed, and never when someone may be in danger. It doesn’t see the case file.",
};
const DO = { act: "Act on it", watch: "Watch, and wait", discard: "Discard it" }, WORD = { full: "Full report", tearline: "Tear line", hold: "Held", deny: "Refused" };

/** The answers for the demo, made from the script. No model gives them, and the panel says so */
export function scripted(p, decisions, mark, seen) {
  const act = p.action?.[1];
  return {
    classify: { level: mark.level, ruled: mark.level, raised: false, dropped: 0, reasons: mark.level === "Unclassified" ? [] : mark.why.map((why) => ({ why, quote: p.headline })) },
    intake: { danger: !!p.danger, facts: [{ what: `About ${p.name}`, quote: p.headline }], dropped: 0 },
    ...(seen && { cameras: { same: seen.score, why: seen.why } }),
    case: { recommendation: act && act !== "watch" ? "act" : "watch", action: { arrest: "Make the arrest.", stop: "Stop them on the way out.", search: "Search the place.", watch: "Watch the place, and wait." }[act] ?? "Keep the case open.", reasons: ["The name is one of the twenty.", ...(p.danger ? ["Someone may be hurt if nobody goes."] : [])] },
    skeptic: { agrees: true, objections: [p.sourced ? "Only one source says so." : "There is no source behind it."] },
    liaison: { needs: [...new Set(p.needs)], headline: p.headline, tearline: p.tearline, decided: decisions },
  };
}

/** d: { mode: live | demo | alone | idle, step, waiting }   tools: { esc, nameOf } */
export function panel(k, d, { esc, nameOf }) {
  const say = (t) => `<p>${esc(t)}</p>`, part = (t, html) => html ? `<h3>${t}</h3>${html}` : "", list = (a) => a?.length ? `<ul>${a.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "";
  const top = `<p class="job">${JOB[k]}</p>`, s = d.step;
  if (d.mode === "idle") return top + say("No tip is on the screen.");
  if (d.mode === "alone") return top + say("In the demo, one model reads the tips you send. The agents work on them one by one in live mode.");
  if (!s) return top + say(d.waiting ? "Hasn’t started on this tip. The agents are switched off when nobody uses them." : "It hasn’t answered about this tip.");
  const foot = d.mode === "demo" ? "Demo: this answer is part of the script. No model gave it." : `${s.model ? `Model: ${s.model}. ` : ""}${s.at ? `Answered at ${new Date(s.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}.` : ""}`;
  let body = "";
  const learned = s.learnedFrom ? say(`It learned from ${s.learnedFrom} earlier ${s.learnedFrom === 1 ? "decision" : "decisions"} by people.`) : "", changed = s.before ? say(`It thought again after the skeptic’s doubts. Before, it said: ${{ act: "act", watch: "watch", discard: "discard" }[s.before.recommendation]}. ${s.before.action}`) : "";
  if (s.error && k === "contact") body = say("No question was sent.") + part("Why", say(s.error));
  else if (s.error && k === "cameras") body = say("No answer. The tip goes on without it.") + part("Why", say(s.error));
  else if (s.error) body = say(k === "classify" ? "It gave no answer, so the mark from the rules stands." : "It gave no answer. It tries again by itself, or a person decides.") + part("Why", say(s.error));
  else if (k === "classify") body = `<p class="big">${esc(s.level)}</p>` + say(s.raised ? `The rules said ${s.ruled}. The agent found more to protect, so the mark went up.` : s.level === s.ruled ? "The rules said the same." : `The rules said ${s.ruled}. That mark stands, because the agent can’t lower it${s.dropped ? " or raise it without a real quote" : ""}.`) + part("Why, and the words that say so", s.reasons?.length ? `<ul>${s.reasons.map((r) => `<li>${esc(r.why)}<q>${esc(r.quote)}</q></li>`).join("")}</ul>` : say("Nothing in it needs protecting.")) + (s.dropped ? say(`${s.dropped} thrown out by the code, because the quote isn’t in the tip.`) : "");
  else if (k === "intake") body = `<p class="big">${s.danger ? "Danger now" : "No danger now"}</p>` + part("Facts, and the words that say so", s.facts.length ? `<ul>${s.facts.map((f) => `<li>${esc(f.what)}<q>${esc(f.quote)}</q></li>`).join("")}</ul>` : say("None.")) + (s.dropped ? say(`${s.dropped} thrown out by the code, because the quote isn’t in the tip.`) : "");
  else if (k === "cameras") body = Number.isFinite(s.same) ? `<p class="big">${s.same}% match</p>` + say(s.same < 80 ? "Too weak to count." : "A strong match. It is one detail for the case agent and the skeptic, and no more.") + part("Why", say(s.why)) : `<p class="big">No match</p>` + say("Nobody was on the cameras, so there was nothing to compare.");
  else if (k === "case") body = `<p class="big">${DO[s.recommendation] ?? esc(s.recommendation)}${Number.isFinite(s.confidence) ? `, ${Math.round(s.confidence * 100)}% sure` : ""}</p>` + say(s.action) + part("Why", list(s.reasons));
  else if (k === "skeptic") body = `<p class="big">${s.agrees ? "No strong objection" : "Don’t act on this yet"}</p>` + part("Doubts", list(s.objections) || say("None."));
  else if (k === "contact") body = part("Its latest question", `<p class="big">${esc(s.question)}</p>`) + part("The messages", d.thread?.length ? `<ul>${d.thread.map((m) => `<li>${m.from === "contact" ? "Contact" : "Tipper"}<q>${esc(m.text)}</q></li>`).join("")}</ul>` : "");
  else body = part("Asked for", say(s.needs.map(nameOf).join(", ") || "No one")) + part("For those who are cleared", say(s.headline)) + part("Tear line, for the others", s.tearline ? say(s.tearline) : "") + part("What the rules decided", s.decided?.length ? `<ul>${s.decided.map((x) => `<li>${esc(nameOf(x.to))}: ${esc(WORD[x.verdict] ?? x.verdict)}. ${esc(x.rule)}</li>`).join("")}</ul>` : "");
  return `${top}${body}${s.error ? "" : changed + learned}<p class="foot">${esc(foot)}</p>`;
}
