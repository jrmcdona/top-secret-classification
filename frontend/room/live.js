// The control center on the real back end. It plays what the network really does, one message at a time.
// It decides nothing: marks, routes and shares arrive as they were decided. Nobody signs in: whoever is at the screen can read items,
// approve releases, open a case and make an arrest.
import * as api from "./api.js";
import { LOOK, describe, unknown } from "../rules/subject.js";
import { record, peaksOf, heard } from "./evidence.js";
import { placeIn } from "./sightings.js";
import { outcome } from "./filed.js";
import { cctv } from "./camera.js";
import { BUSY } from "./agents.js";
const LEVELS = ["Top Secret", "Secret", "Sensitive", "Unclassified"], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NAMED = { Classification: "classify", "Fact Finder": "intake", "Face Match": "cameras", "Case agent": "case", Skeptic: "skeptic", Liaison: "liaison", Contact: "contact" };

/** x: the tools of index.html */
export function startLive(x) {
  const { $, esc } = x, PEOPLE = window.PEOPLE, byCode = (c) => PEOPLE.find((p) => p.code === c) ?? null, q = [], custody = new Set(), sentBy = new Set();
  let up = null; const heads = new Map(), past = new Map();   // the messages about each item, since the last reset
  let cur = null, item = null, busy = false, waiting = [], stuck = [];
  const fail = (e) => { x.say(e.message); x.log(e.message, "bad"); };

  const due = () => stuck.length + waiting.length;
  function faces() { const n = due(), o = $("n-officer"); $("revs").hidden = false; $("revs").className = n ? "due" : ""; $("revs").innerHTML = `Local Authorities${n ? `<b>${n}</b>` : ""}`; o.classList.toggle("due", n > 0); o.firstChild.textContent = n || ""; $("newp").hidden = !(cur && item && !item.caseId && ["done", "failed", "waiting"].includes(item.status)); }

  // ---- The item on the left ----
  const unread = () => { $("item").className = ""; $("item").innerHTML = `<div class="lead"><p>${esc(cur.itemId)}</p><p class="type">This tip can’t be read right now.</p></div>`; };
  /** Gets the item again. False if someone else's item is on the screen by now. */
  async function read(play) {
    const me = cur;
    try { const got = await api.getItem(me.itemId); if (cur !== me) return false; item = got; } catch (e) { if (cur === me) { item = null; unread(); } if (e.status !== 404) fail(e); return false; }
    const c = byCode(item.caseId), now = `${item.id} ${item.transcript?.status ?? ""}`; $("kind").textContent = item.seconds != null ? "Recording" : { web: "Web tip", text: "Text message", phone: "Phone call", email: "Email", document: "Document", social: "Social media" }[item.channel] ?? "Item";
    if (!play && $("item").dataset.id === now) return true; stopTape(); $("item").className = ""; $("item").dataset.id = now; $("item").innerHTML = record(item, c?.n); if (item.seconds != null) listen(me); if (play) x.type($("item"), Math.min(4000, 40 * (item.text?.length ?? 0)), x.calm); return true;
  }
  // ---- The sound, from the back end ----
  let tape = null; const stopTape = () => { if (!tape) return; tape.pause(); URL.revokeObjectURL(tape.src); tape = null; };
  async function listen(me) {
    heard([], 0); let blob; try { blob = await api.getAudio(me.itemId); } catch { if (cur === me && $("hear")) $("hear").textContent = "No sound"; return; } if (cur !== me || !$("hear")) return;
    const t = tape = new Audio(URL.createObjectURL(blob)), long = item.seconds || 1, peaks = await peaksOf(blob).catch(() => []); if (cur !== me || tape !== t) return; const show = () => { heard(peaks, t.currentTime / long); if ($("secs")) $("secs").textContent = `${Math.floor(t.currentTime / 60)}:${String(Math.floor(t.currentTime) % 60).padStart(2, "0")}`; if ($("hear")) $("hear").textContent = t.paused ? "Play" : "Pause"; };
    t.ontimeupdate = t.onplay = t.onpause = t.onended = show; $("hear").disabled = false; $("hear").onclick = () => { if (t.paused) { x.hush(); t.play().catch(() => {}); } else t.pause(); }; show();
  }
  $("item").addEventListener("click", (e) => { const b = e.target.closest("[data-at]"); if (!b || !tape) return; tape.currentTime = +b.dataset.at; x.hush(); tape.play().catch(() => {}); });
  // ---- The duty officer's list: danger first, then what an agent could not finish, then what waits to be sent ----
  const notes = new Map(), WANTS = { act: "Act on it", watch: "Watch", discard: "Discard it" }, OFFER = { go_on: ["Go ahead", "The Liaison goes on with it"], again: ["Let it try again", "The same agent has another go"], file: ["File it", "Nothing more is done with it"], seen: ["I’ve seen it", "Takes it off the list. The agents go on either way"] };
  const STEP = { mark: "The router", hear: "The transcriber", transcriber: "The transcriber", intake: "Fact Finder", case: "The case agent", skeptic: "The skeptic", liaison: "The liaison", contact: "Contact" }, SAID = { go_on: "you said go ahead", again: "it tries again", file: "filed", seen: "you have seen the alert" };
  const GO = { act: "Go ahead: tell the police, and arrest", watch: "Go ahead: share it, no arrest" };
  /** What came of each "go ahead": read from the messages that follow, and from nothing else */
  const went = new Map();
  function follow(h) {
    const w = went.get(h.itemId); if (!w) return; const n = x.nameOf(h.to), put = (name, list) => { for (const k of ["told", "asks", "not"]) w[k].delete(name); w[list].add(name); };
    if (h.from === "liaison" && h.to === "exchange") w.of = h.says.endsWith("no other agency") ? 0 : h.says.startsWith("Liaison suggests: ") ? h.says.split(",").length : parseInt(h.says.match(/\d+/)?.[0] ?? "0", 10);
    else if (h.from === "exchange" && (h.kind === "full" || h.kind === "tearline")) put(n, "told");
    else if (h.kind === "approve") put(h.says.replace(/^Release to (.*?)\?.*$/, "$1"), "asks");
    else if (h.from === "exchange" && (h.kind === "deny" || h.kind === "hold")) put(h.says.split(": ")[0], "not");
    else if (h.from === "exchange" && h.to === "vault") w.before.push(h.says.replace(/\. Nothing new was sent$/, ""));
    else if (h.kind === "act") w.arrest = true; else if (h.to === "officer" && h.kind === "hold") w.stuck = true; else return;
    if (!$("queue").hidden && !typing()) queue();
  }
  const news = ([id, w]) => { const l = (s) => esc([...s].join(", ")), n = w.told.size + w.asks.size + w.not.size + w.before.length, all = w.of !== null && n >= w.of, rows = [["Told", l(w.told)], ["Told before", esc(w.before.join(". "))], ["Waits for you", l(w.asks)], ["Not told", l(w.not)], ["Arrest", w.arrest ? "Made" : ""]].filter(([, v]) => v);
    return `<li data-went="${esc(id)}"><h4>${esc(w.name)}</h4>${rows.length ? `<dl>${rows.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>` : ""}${w.stuck ? '<p class="st">It needs you again.</p>' : all ? (n ? "" : '<p class="st try">No agency needed it.</p>') : '<p class="st try">Telling the agencies.</p>'}</li>`; };
  const who = (code) => esc(byCode(code)?.n ?? "No match yet"), words = (q) => q.text || q.subject ? `<blockquote>${esc([q.subject, q.text].filter(Boolean).join(". "))}</blockquote>` : "";
  const tip = (q) => `<li data-id="${esc(q.itemId)}"><h4>${who(q.caseId)}</h4><p class="st${q.state === "trying" ? " try" : ""}">${esc(q.why)}.${q.state === "trying" ? ` ${STEP[q.step]} is trying again by itself. You can decide now, or wait.` : q.texting ? " Contact has texted the tipper a question. You can decide now, or wait for the answer." : ""}</p>${words(q)}${q.recommended || q.doubts.length ? `<dl>${q.recommended ? `<dt>It suggests</dt><dd>${esc(WANTS[q.recommended.recommendation] ?? "")}, ${Math.round(q.recommended.confidence * 100)}% sure. ${esc(q.recommended.action)}</dd>` : ""}${q.doubts.length ? `<dt>The doubts</dt><dd>${q.doubts.map(esc).join("<br>")}</dd>` : ""}</dl>` : ""}${q.recommended && q.choices.includes("go_on") ? `<label>Why? The agents learn from it<input maxlength="300" value="${esc(notes.get(q.itemId) ?? "")}"></label>` : ""}<div class="row">${q.choices.map((c) => `<button type="button" data-do="${c}" title="${OFFER[c][1]}"${c === "go_on" || c === "seen" ? ' class="go"' : ""}>${c === "go_on" ? GO[q.recommended?.recommendation] ?? OFFER[c][0] : OFFER[c][0]}</button>`).join("")}</div><p class="err" role="alert"></p></li>`;
  /** One entry for each tip. Agencies that get the same words share one text, and each can be left out */
  const letter = ([id, rs]) => `<li data-rel="${esc(id)}"><h4>${who(rs[0].caseId)}</h4>${Object.values(Object.groupBy(rs, (r) => r.text)).map((g) => `<section><blockquote>${esc(g[0].text)}</blockquote><div class="to">${g.map((r) => `<label title="${esc(r.rule)}"><input type="checkbox" value="${esc(r.id)}" checked>${esc(x.nameOf(r.to))}</label>`).join("")}</div><div class="row"><button type="button" class="go" data-ok="1">${g[0].human === "after" ? "I agree" : "Send it"}</button><button type="button" data-ok="">${g[0].human === "after" ? "I don’t agree" : "Don’t send"}</button></div></section>`).join("")}<p class="err" role="alert"></p></li>`;
  function queue() {
    const n = due(), danger = stuck.filter((q) => q.danger), rest = stuck.filter((q) => !q.danger), mail = (after) => Object.entries(Object.groupBy(waiting.filter((r) => (r.human === "after") === after), (r) => r.itemId)).map(letter), part = (t, l) => l.length ? `<li class="part"><h3>${t}</h3></li>${l.join("")}` : "";
    $("quh").textContent = n ? `Local Authorities: ${n} waiting` : "Local Authorities: nothing is waiting"; $("qup").hidden = !n; const top = $("queue").scrollTop;
    $("qul").innerHTML = part("You said go ahead", [...went].map(news)) + part("Danger", danger.map(tip)) + part("The agents are stuck", rest.map(tip)) + part("Ready to send", mail(false)) + part("Already sent, because a life was at risk. Was that right?", mail(true)); $("queue").scrollTop = top;
  }
  const typing = () => ($("qul").contains(document.activeElement) && document.activeElement.matches("input")) || !!$("qul").querySelector("input[type=checkbox]:not(:checked)");
  /** Reads the list again. loud: says so when something new came in, and never opens by itself */
  async function review(loud) {
    const [a, b] = await Promise.allSettled([api.reviews(), api.releases()]), had = new Set([...stuck.map((q) => q.itemId), ...waiting.map((r) => r.id)]), was = had.size;
    if (a.status === "fulfilled") stuck = a.value; if (b.status === "fulfilled") waiting = b.value; faces();
    const more = [...stuck.map((q) => q.itemId), ...waiting.map((r) => r.id)].some((k) => !had.has(k)); if (!$("queue").hidden && !typing()) queue();
    if (loud && more && $("queue").hidden) { x.tone(520, .5, .2, "square"); if (!was) x.voice("Local Authorities, you are needed"); }
  }
  const openQueue = async () => { queue(); $("queue").hidden = false; $("qux").focus({ preventScroll: true }); await review(); }, shutQueue = () => { $("queue").hidden = true; went.clear(); $("revs").focus({ preventScroll: true }); };
  $("revs").onclick = openQueue; $("qux").onclick = shutQueue; addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("queue").hidden) { e.preventDefault(); shutQueue(); } });
  { const o = $("n-officer"); o.setAttribute("role", "button"); o.dataset.open = "1"; o.addEventListener("click", openQueue); o.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openQueue(); } }); }
  $("qul").addEventListener("input", (e) => { if (e.target.type !== "checkbox") notes.set(e.target.closest("li").dataset.id, e.target.value); });
  $("qul").addEventListener("click", async (e) => {
    const b = e.target.closest("button"), li = b?.closest("li"); if (!b) return; const all = [...li.querySelectorAll("button")], off = (v) => { for (const o of all) o.disabled = v; }; off(true); let done = "";
    try {
      if (b.dataset.do) { const id = li.dataset.id, q = stuck.find((s) => s.itemId === id); if (b.dataset.do === "go_on") went.set(id, { name: byCode(q?.caseId)?.n ?? "A tip", of: null, told: new Set(), asks: new Set(), not: new Set(), before: [], arrest: false, stuck: false }); try { await api.review(id, b.dataset.do, notes.get(id)?.trim()); done = `${byCode(q?.caseId)?.n ?? "A tip"}: ${SAID[b.dataset.do]}`; } catch (err) { went.delete(id); if (err.status !== 409) throw err; done = "Someone else had already decided"; } notes.delete(id); stuck = stuck.filter((s) => s.itemId !== id); }
      else {
        const picked = new Set([...b.closest("section").querySelectorAll("input:checked")].map((i) => i.value)), rs = waiting.filter((r) => picked.has(r.id)), ok = !!b.dataset.ok; if (!picked.size) throw new Error("Pick at least one agency");
        for (const r of rs) { try { if (ok) sentBy.add(`${r.itemId}|${r.to}`); await api.decide(r.id, ok); } catch (err) { if (err.status !== 409) { sentBy.delete(`${r.itemId}|${r.to}`); throw err; } } waiting = waiting.filter((w) => w.id !== r.id); }
        done = rs.length ? `You ${rs[0].human === "after" ? (ok ? "agreed" : "did not agree") : ok ? "sent it" : "did not send it"}: ${rs.map((r) => x.nameOf(r.to)).join(", ")}` : "Someone else had already decided";
      }
    } catch (err) { off(false); li.querySelector(".err").textContent = err.status === undefined ? `${err.message}.` : `${err.message}. Try again.`; faces(); return; }
    x.log(done); queue(); faces(); $("qux").focus({ preventScroll: true }); if (!due() && !went.size) shutQueue(); await review();
  });

  // ---- One tip at a time. The next one waits until this one is filed, with the duty officer, or ends in an arrest ----
  let run = null;   // { id, at }: the tip in progress, and when something last happened to it
  const mine = (id) => q.some((h) => h.itemId === id), others = () => new Set(q.filter((h) => h.itemId !== run?.id).map((h) => h.itemId)).size;
  /** It can't block the room for good: not when the agents are silent for three minutes, nor when the tipper doesn't answer for one while others wait */
  const holding = () => { if (!run) return false; const t = Date.now() - run.at, asked = item?.id === run.id && item.texting === "asked"; if (asked ? t > 60000 && others() : t > 200000) run = null; return !!run; };
  // ---- Waiting. It has to be plain that nothing is wrong, and that the room is ready ----
  const WORKING = ["received", "routed", "read", "transcribing"];
  function rest() {
    const on = holding(); if (!on || (item?.id === run?.id && item.texting === "asked")) x.work(null); x.radar(!on && !busy && !q.length); if (busy || !$("filed").hidden || (q.length && !on) || x.quiet() < 3500) return;
    if (on) { const k = others(), asked = item?.id === run.id && item.texting === "asked"; return x.idle("Tip in progress", `${asked ? "Waiting for the tipper to answer on the phone" : BUSY[past.get(run.id)?.at(-1)?.to] ?? "The agents are working on it"}${k ? `. ${k} more ${k === 1 ? "tip waits" : "tips wait"}` : ""}`); }
    const n = past.size, l = [...past.values()].at(-1)?.[0], at = l && new Date(l.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    if (item && WORKING.includes(item.status) && !["rules", "quarantine"].includes(item.route?.endpoint) && Date.now() - new Date(item.receivedAt) < 180000) return x.idle("The agents are working on it", "The next answer shows here by itself");
    x.idle("Waiting for a new tip", n ? `${n} so far. The last one came in at ${at}` : "Press New tip to send one"); if (cur && !$("kind").textContent.startsWith("Last tip")) $("kind").textContent = `Last tip: ${$("kind").textContent.toLowerCase()}`;
  }
  setInterval(() => { if (up) rest(); }, 700);
  function answers() {
    if (!item) return; const s = item.steps ?? {}, yes = (v) => v ? "Yes" : "No", pc = (n) => `${Math.round(n * 100)}% sure`, off = (r) => r.error ? "No answer. A person decides" : null, rows = [["Rules", item.held ? `Held as Secret until it is words.${item.route?.alert ? " Danger now" : ""}` : item.mark ? `${s.classify?.ruled ?? item.mark.level}. ${item.route?.alert ? "Danger now" : "No danger found"}` : "Not marked yet"]];
    if (item.seconds != null) rows.push(["Transcriber", item.status === "needs_listener" ? "It couldn’t make out the words. A person has to listen" : item.transcript ? `Done. ${item.transcript.segments?.length ?? 0} lines` : "Working on it, or switched off while nobody uses the agents"]);
    if (s.classify) { rows.push(["Classification", s.classify.error ? "No answer. The mark from the rules stands" : s.classify.raised ? `Raised it from ${s.classify.ruled} to ${s.classify.level}` : s.classify.level === s.classify.ruled ? `Agrees: ${s.classify.level}` : `Suggested ${s.classify.level}. The mark from the rules stands`]); }
    if (item.review && item.review.state !== "closed") rows.unshift(["Local Authorities", `${item.review.why}. ${item.review.state === "trying" ? "It is trying again by itself" : "Waiting for you"}`]); else if (item.review) rows.push(["A person", item.review.by === "agent" ? "Not needed. It was solved on another try" : item.review.by === "the arrest" ? "Not needed. The arrest was made" : item.review.by === "tipper" ? "Not needed. The tipper answered" : { go_on: "Said go ahead", file: "Filed it" }[item.review.decision] ?? "Asked for another try"]);
    if (s.intake) rows.push(["Fact Finder", off(s.intake) ?? `Danger: ${yes(s.intake.danger)}. ${s.intake.facts.length} ${s.intake.facts.length === 1 ? "fact" : "facts"} with a quote${s.intake.dropped ? `, ${s.intake.dropped} thrown out` : ""}`]);
    if (item.cameras) rows.push(["Face Match", item.cameras.score === null ? "No match" : `${item.cameras.score}% match${item.cameras.score < 80 ? ". Too weak to count" : ""}`]); else if (item.cameras === null && s.cameras) rows.push(["Face Match", "No answer. The tip goes on without it"]);
    if (s.case) rows.push(["Case agent", off(s.case) ?? `${{ act: "Act", watch: "Watch", discard: "Discard" }[s.case.recommendation]}, ${pc(s.case.confidence)}. ${s.case.action}`]);
    if (s.skeptic) rows.push(["Skeptic", off(s.skeptic) ?? `${s.skeptic.agrees ? "No strong objection" : "Disagrees"}${s.skeptic.objections[0] ? `. ${s.skeptic.objections[0]}` : ""}`]);
    if (s.liaison) rows.push(["Liaison", off(s.liaison) ?? `Asked for ${s.liaison.needs.map(x.nameOf).join(", ") || "no one"}`]);
    if (item.followUp) rows.push(["Contact", item.texting === "asked" ? `Waits for an answer: ${item.thread.at(-1).text}` : item.texting === "stopped" ? "The tipper wants no more texts" : item.thread.length ? `${item.thread.length / 2} of 3 questions answered` : s.contact?.error ? "No question was sent" : "May text the tipper. Not needed so far"]);
    if (item.status === "routed" && !s.intake && !["rules", "quarantine"].includes(item.route?.endpoint)) rows.push(["Agents", "Waiting for them. They are switched off when nobody uses them"]);
    $("cmp").innerHTML = `<table>${rows.map(([a, b]) => `<tr><td>${NAMED[a] ? `<button type="button" class="again" data-agent="${NAMED[a]}">${a}</button>` : a}</td><td>${esc(b)}</td></tr>`).join("")}</table>`; $("cmp").hidden = false; x.answered();
  }
  function person() {
    const c = byCode(cur.caseId); $("img").hidden = !c; if (!c) { $("img").removeAttribute("src"); x.stamp(null); $("name").textContent = "No match yet"; $("crime").textContent = "The network hasn’t tied it to a case"; return; }
    $("img").src = `assets/${c.id}.jpg`; $("img").alt = `${c.n}, a 3D render`; $("img").style.opacity = 1; x.stamp(c.id); $("name").textContent = c.n; $("crime").textContent = c.for;
  }
  async function focus(h, fresh) {
    cur = { itemId: h.itemId, caseId: h.caseId }; item = null; const me = cur; $("item").dataset.id = ""; $("item").innerHTML = ""; $("cmp").hidden = true; $("lvl").hidden = true; $("who").innerHTML = ""; $("newp").hidden = true; $("kind").textContent = "Incoming";
    shownAt = ""; x.stage(byCode(h.caseId)); person(); await x.tick(fresh ? 1500 : 500); if (fresh) x.beacon(h.says);
    const before = fresh ? [] : past.get(h.itemId) ?? []; for (const p of before) { if (p.kind === "mark") level(levelOf(p)); shared(p); }
    if (phone.id !== h.itemId && !phone.open) $("phone").hidden = true;
    if (await read(fresh) && !fresh) { if (item.texting === "asked" && !phone.open) texts(item); if (item.held) level("Secret"); else if (item.mark) level(item.mark.level); answers(); } if (fresh) await x.tick(1700); await whereabouts(fresh);
  }
  // ---- The tipper's phone, simulated. Contact's questions come in on it, and whoever is at the screen answers ----
  const phone = { id: null, open: false };
  function texts(it) {
    const ask = it.texting === "asked", asked = `${it.id} ${it.thread.filter((m) => m.from === "contact").length}`; if (ask && phone.answered === asked) return; phone.asked = asked;   // an older copy of the tip must not bring back a question that has its answer
    phone.id = it.id; phone.open = ask; clearTimeout(phone.away); if ($("phone").hidden) { $("phone").className = "off"; $("phone").hidden = false; void $("phone").offsetWidth; } $("phone").className = ask ? "ask" : ""; $("phc").textContent = new Date().toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }).replace(/ [AP]M$/, ""); $("phn").textContent = it.contact ?? "The tipper";
    $("phl").innerHTML = it.thread.map((m) => `<li class="${m.from === "contact" ? "contact" : "tipper"}">${esc(m.text)}</li>`).join(""); $("phl").scrollTop = 1e6;
    $("phs").textContent = ask ? "Text STOP to end it" : { stopped: "No more texts", closed: "Closed. Local Authorities have decided" }[it.texting] ?? (["done", "waiting", "failed"].includes(it.status) ? "Thanks. Nothing else to ask for now" : "The agents are reading the answer");
  }
  /** The message about a question can be faster than the question itself */
  async function ring(id) { for (let i = 0; i < 8; i++) { const it = await api.getItem(id).catch(() => null); if (it?.texting === "asked") { $("pht").value = ""; texts(it); if (cur?.itemId === id) { item = it; answers(); } x.tone(880, .12, .2); setTimeout(() => x.tone(1175, .2, .2), 160); x.voice("Contact has a question for the tipper"); return; } await sleep(400); } }
  /** It slides out of the way. What was said stays in Contact's panel */
  const putAway = () => { phone.open = false; clearTimeout(phone.away); $("phone").classList.add("off"); phone.away = setTimeout(() => { if (!phone.open) $("phone").hidden = true; }, 600); };
  $("phx").onclick = putAway;
  $("phone").onsubmit = async (e) => {
    e.preventDefault(); const t = $("pht").value.trim(), id = phone.id, b = $("phone").querySelector(".go"); if (!t || b.disabled) return; b.disabled = true;
    const q = phone.asked;
    try { await api.reply(id, t); phone.answered = q; $("pht").value = ""; $("phl").insertAdjacentHTML("beforeend", `<li class="tipper">${esc(t)}</li>`); $("phl").scrollTop = 1e6; $("phone").className = ""; $("phs").textContent = "Delivered"; phone.open = false; const now = phone.away = setTimeout(() => { if (phone.away === now) putAway(); }, 1500); } catch (err) { if (err.status === 409) { phone.answered = q; $("phone").className = ""; $("phs").textContent = "This question is closed"; phone.open = false; phone.away = setTimeout(putAway, 1500); } else $("phs").textContent = `${err.message}. Try again.`; } finally { b.disabled = false; }
  };
  // ---- Alleged sightings: where the tips say someone was. Found in the words of each item, in the page, and only drawn ----
  const said = new Map(), day = (t) => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  function claim(it) { const words = [it.subject, it.text || it.draft, ...(it.thread ?? []).filter((m) => m.from === "tipper").map((m) => m.text)].filter(Boolean).join(". "), place = placeIn(words); if (it.text) said.set(it.id, place && { ...place, day: it.receivedAt }); return place; }
  /** Where the tips about one person place them, oldest first. One entry for each stay: tips in a row from the same place count as one */
  async function claims(code) {
    if (!code) return []; const ids = [...past].filter(([, l]) => l.at(-1).caseId === code || l.some((h) => h.caseId === code)).map(([i]) => i).slice(-40), ask = ids.filter((i) => !said.has(i));
    await Promise.all(Array.from({ length: 5 }, async () => { for (let i; (i = ask.shift());) try { claim(await api.getItem(i)); } catch { /* one that can't be read is left out */ } }));
    const out = []; for (const s of ids.map((i) => said.get(i)).filter(Boolean).sort((a, b) => a.day < b.day ? -1 : 1)) { const l = out.at(-1); if (l?.name === s.name) { l.tips++; l.last = s.day; } else out.push({ name: s.name, at: s.at, tips: 1, first: s.day, last: s.day }); }
    return out.map((s, i) => ({ ...s, n: i + 1, note: `${day(s.last)}${s.tips > 1 ? `. ${s.tips} tips` : ""}` }));
  }
  let shownAt = "";
  /** Moves the map to the place this tip names, and draws the others. Without a place, the map stays at the last known one */
  async function whereabouts(loud) {
    const me = cur; if (!me || !item) return; const here = claim(item), p = byCode(me.caseId), list = await claims(p?.code); if (cur !== me) return;
    const key = `${me.itemId} ${here?.name} ${p?.code}`, home = p && placeIn(p.city), steps = [...(home ? [{ ...home, known: true, note: "Last known" }] : []), ...list], mark = steps.map((s) => ({ ...s, here: s.name === (here ?? home)?.name }));
    if (here && key !== shownAt) { x.goTo(here, mark); if (loud) { x.say(`Alleged sighting: ${here.name}`); x.voice(`Alleged sighting. ${here.name.split(",")[0]}`); } } shownAt = key; x.trace(list.length ? mark : []); if (here && loud) await x.tick(2600);
  }
  const levelOf = (h) => LEVELS.find((v) => h.says.startsWith(v)), nameIn = (h) => { const [who, ...rest] = h.says.split(": "); return [who, rest.join(": ").replace(/^(full report|tear line only|held\. |refused\. )(, )?/, "").replace(/^./, (c) => c.toUpperCase())]; };
  /** Adds one line to the list of who was told. Nothing for any other message */
  function shared(h) { if (h.kind === "approve") x.verdict(h.says.replace(/^Release to (.*?)\?.*$/, "$1"), "wait", "The officer decides"); else if (x.WORD[h.kind] && h.from === "exchange" && h.says.includes(": ")) x.verdict(...((a) => [a[0], h.kind, a[1]])(nameIn(h))); }
  function count(h) { if (h.kind === "arrive") x.sum.cases++; if (h.kind === "alert") x.sum[h.from === "sentinel" ? "stopped" : "alerts"]++; if (h.from === "exchange" && x.WORD[h.kind] && h.says.includes(": ")) x.sum[{ full: "full", tearline: "tear", deny: "refused", hold: "refused" }[h.kind]]++; }
  const keep = (h) => { if (!past.has(h.itemId)) past.set(h.itemId, []); past.get(h.itemId).push(h); };
  const name = (id, code) => { const c = byCode(code), [b, says] = heads.get(id) ?? []; if (b) b.textContent = c ? `${says}: ${c.n}` : says; };
  /** The line in the log that starts an item. Press it to look at that item again */
  function heading(h, at) {
    const li = x.log(h.says, "new", at), b = document.createElement("button"); b.type = "button"; b.className = "again"; heads.set(h.itemId, [b, h.says]); name(h.itemId, h.caseId); li.lastChild.replaceChildren(b);
    b.onclick = async () => { if (busy || q.length) return x.say("Wait until this one is finished"); busy = true; try { const l = past.get(h.itemId) ?? [h]; await focus({ itemId: h.itemId, caseId: l.at(-1).caseId }, false); x.say(l.at(-1).says); const who = byCode(l.at(-1).caseId)?.n; if (who) x.beacon([who, $("lvl").hidden ? "" : $("lvl").textContent].filter(Boolean).join(". ")); faces(); } finally { busy = false; } };
  }
  const level = (l, hit) => { $("lvl").hidden = false; $("lvl").textContent = l; $("lvl").className = hit ? "hit" : ""; };

  // ---- How it ends. A tip never just stops: an arrest, a question on the phone, or a folder that shows where it went ----
  const acted = new Set(), closed = new Set(), moved = new Set();   // moved: something happened to it while this page was open. Older tips have had their ending
  /** Looks whether the agents are done with the tip on the screen, and plays its ending once */
  async function finish() {
    const me = cur, over = () => { if (run?.id === me.itemId) run = null; }; if (!me || !moved.has(me.itemId)) return; if (acted.has(me.itemId)) return over();
    for (let i = 0; i < 9; i++) {
      const it = await api.getItem(me.itemId).catch(() => null), l = past.get(me.itemId) ?? [], last = l.at(-1); if (cur !== me || mine(me.itemId)) return; if (!it) continue; if (it.texting === "asked") { item = it; return; }
      const waits = (it.review && it.review.state !== "closed") || ["waiting", "needs_listener", "failed"].includes(it.status), plain = it.status === "routed" && it.route?.endpoint === "rules", asking = last?.to === "contact" && last.kind === "ask";
      if (!asking && (waits || plain || it.status === "done")) {
        const told = [...new Set(l.filter((h) => h.from === "exchange" && ["full", "tearline"].includes(h.kind)).map((h) => h.to))], e = outcome({ told, waits, copy: plain && it.route.why.some((w) => w.includes("copy")) }, x.nameOf), key = [it.id, e.kind, told.length, it.thread?.length ?? 0].join(); if (closed.has(key)) return over(); closed.add(key);
        item = it; answers(); const c = byCode(it.caseId), advice = it.steps?.case?.recommendation;
        await x.ending(e, { name: c?.n, picture: c && `assets/${c.id}.jpg`, place: claim(it)?.name }, told.map(x.nameOf), waits ? (it.review?.state === "trying" ? "The agent tries again, or a person decides" : "A person decides") : { act: "Officers go and check", watch: "Watch, and wait for more" }[advice] ?? "Kept, in case more comes in"); return over();
      }
      await sleep(800);
    }
  }

  // ---- One message ----
  async function show(h) {
    moved.add(h.itemId); run = { id: h.itemId, at: Date.now() };
    const fresh = h.kind === "arrive"; if (fresh) heading(h, h.at); if (cur?.itemId !== h.itemId) await focus(h, fresh); keep(h); count(h);
    if (h.caseId && h.caseId !== cur.caseId) { cur.caseId = h.caseId; name(h.itemId, h.caseId); person(); if (item && claim(item)) shownAt = ""; else x.stage(byCode(h.caseId)); await whereabouts(false); await x.tick(1500); }
    if (h.from === "cameras" && !h.says.startsWith("No answer")) { const it = await api.getItem(h.itemId).catch(() => null), p = byCode(it?.caseId); for (let i = 0; it && !it.cameras && i < 6; i++) { await sleep(400); it.cameras = (await api.getItem(h.itemId).catch(() => null))?.cameras; } if (it?.cameras && p) await cctv(it.cameras, p, { ...x, ids: PEOPLE.map((q) => q.id).filter((i) => i <= 20) }).catch(console.error); }
    const bad = h.kind === "alert"; x.say(h.says); if (!fresh) x.log(h.says, bad ? "bad" : "", h.at); x.tone(bad ? 660 : h.kind === "deny" ? 110 : 320, .16, .1);
    if (h.kind === "mark") { const l = levelOf(h); if (l) { const same = $("lvl").textContent === l && !$("lvl").hidden; level(l, true); if (!same) { x.tone(150, .3, .3, "square"); x.voice(l); } } }
    if (bad) { x.voice(h.from === "sentinel" ? "Sentinel has stopped a message" : "Local Authorities are alerted"); if (h.from === "sentinel") x.sentinel(h.says); }
    if (h.kind === "tearline") $("item").classList.add("cut");
    if (x.known(h.from) && x.known(h.to)) await x.send(h.from === "exchange" && sentBy.delete(`${h.itemId}|${h.to}`) ? { ...h, from: "officer" } : h); else await x.tick(400);
    x.work(h.to);
    shared(h); if (BUSY[h.to]) { x.say(BUSY[h.to]); await x.tick(1600); }
    if (h.from === "officer" || h.kind === "result" || h.kind === "hold" || h.kind === "ok" || h.kind === "mark" || h.kind === "store" || h.from === "transcriber") { if (await read()) { answers(); if ((h.from === "transcriber" || h.to === "contact") && item.text) await whereabouts(true); } } 
    if (h.from === "officer" || h.to === "officer" || h.from === "exchange") await review(true);
    if (h.from === "contact" && h.kind === "ask") await ring(h.itemId);
    if (h.kind === "act") acted.add(h.itemId);
    if (h.kind === "act" && byCode(h.caseId)) { const p = byCode(h.caseId); $("queue").hidden = true; x.voice(`${p.n}. Move in`); await x.tick(1800); await x.film(p, (item && claim(item)?.name) || p.city); run = null; }
    x.total(); faces(); await x.tick(h.kind === "result" ? 1500 : 450);
  }
  (async () => { for (;;) { const on = holding(), id = on ? run.id : cur?.itemId, wiped = q.findIndex((h) => h.kind === "reset"); let i = wiped >= 0 ? wiped : q.findIndex((h) => h.itemId === id); if (!q.length || (i < 0 && on)) { if (busy) { busy = false; x.hurry(false); await sleep(600); if (!mine(cur?.itemId) && await read()) { answers(); faces(); await finish().catch(console.error); } } await sleep(120); continue; } busy = true; if (i < 0) i = 0; const [h] = q.splice(i, 1); if (h.kind === "reset") { clear(); x.log(h.says, "new", h.at); continue; } x.hurry(q.length > 24); try { await show(h); } catch (e) { console.error(e); } } })();
  /** Empties the room, after a reset. The database keeps what was here */
  function clear() { stopTape(); cur = item = null; busy = false; q.length = 0; waiting = []; stuck = []; notes.clear(); went.clear(); $("queue").hidden = true; past.clear(); heads.clear(); said.clear(); shownAt = ""; sentBy.clear(); custody.clear(); run = null; acted.clear(); closed.clear(); moved.clear(); $("filed").hidden = $("cctv").hidden = true; phone.id = null; phone.open = false; $("phone").hidden = true; $("item").replaceChildren(); $("who").replaceChildren(); $("log").replaceChildren(); $("cmp").hidden = $("lvl").hidden = $("newp").hidden = $("look").hidden = $("img").hidden = true; $("kind").textContent = "Incoming"; $("name").textContent = $("crime").textContent = ""; for (const k in x.sum) x.sum[k] = 0; x.total(); x.hurry(false); x.empty(); faces(); x.idle("Waiting for a new tip", "Press New tip to send one"); }
  /** Puts back what happened before this page was opened */
  async function restore() {
    let h; try { h = await api.history(); } catch (e) { x.log("What came in earlier can’t be read", "bad"); return null; } if (!h.hops.length) { x.empty(); x.idle("Waiting for a new tip", "Press New tip to send one"); x.voice("Waiting for a new tip"); return h.last; }
    const cut = h.hops.findIndex((m) => m.kind === "arrive"); for (const m of cut > 0 ? h.hops.slice(cut) : h.hops) { keep(m); count(m); if (m.caseId) name(m.itemId, m.caseId); if (m.kind === "arrive") heading(m, m.at); else x.log(m.says, m.kind === "alert" ? "bad" : "", m.at); }
    x.total(); const all = [...past.values()], l = all.findLast((v) => byCode(v.at(-1).caseId)) ?? all.at(-1), n = past.size;   // the latest that is about someone we know
     busy = true; await focus({ itemId: l[0].itemId, caseId: l.at(-1).caseId }, false); busy = false; if (item && (item.texting === "asked" || (WORKING.includes(item.status) && item.route?.endpoint !== "rules" && Date.now() - new Date(l.at(-1).at) < 180000))) { run = { id: item.id, at: Date.now() }; moved.add(item.id); x.work(l.at(-1).to); } if (!q.length) { const all = `${n} ${n === 1 ? "tip" : "tips"} so far`, who = byCode(l.at(-1).caseId)?.n; x.say(all); (who ? x.beacon : x.voice)(`${all}. ${who ? `The latest is about ${who}. ` : ""}Waiting for a new tip`); } faces(); return h.last;
  }
  roster().catch(() => x.log("The case files can’t be read from the back end", "bad")).then(restore).then((from) => api.events((h) => { if (h?.kind === "reset") q.length = 0; if (h?.itemId && typeof h.says === "string") { q.push(h); follow(h); if (h.to === "officer" && h.itemId !== run?.id) review(true); } }, (ok) => { if (ok === up) return; if (!ok && up !== null) { x.log("The line to the network is down. Trying again", "bad"); x.say("The line is down"); } if (ok && up === false) x.log("The line is back. Nothing was missed", "new"); up = ok; $("net").textContent = ok ? "Live" : "No line"; $("net").className = ok ? "" : "bad"; }, from));

  // ---- Someone new ----
  const LABEL = { sex: "Sex", build: "Build", height: "Height", skin: "Skin", hair: "Hair", style: "Hair style", beard: "Beard", eyes: "Eyes" }, WORDS = { f: "Woman", m: "Man" }, cap = (s) => s[0].toUpperCase() + s.slice(1);
  $("lookf").innerHTML = `<label for="l-age">Age<input id="l-age" type="number" min="18" max="95" placeholder="Not said"></label>` + Object.entries(LOOK).map(([k, v]) => `<label for="l-${k}">${LABEL[k]}<select id="l-${k}"><option value="">Not said</option>${v.map((o) => `<option value="${o}">${WORDS[o] ?? cap(o)}</option>`).join("")}</select></label>`).join("");
  let about = null; $("newp").onclick = () => { about = cur.itemId; $("look").reset(); $("lkerr").textContent = ""; $("lkq").textContent = [item.subject, item.text].filter(Boolean).join(". "); $("look").hidden = false; $("l-age").focus({ preventScroll: true }); }; $("lkno").onclick = () => { $("look").hidden = true; };
  $("look").onsubmit = async (e) => {
    e.preventDefault(); const look = { age: $("l-age").value ? +$("l-age").value : null }; for (const k in LOOK) look[k] = $(`l-${k}`).value || null; if (Object.entries(look).filter(([k, v]) => v && k !== "sex" && v !== "none" && v !== "average").length < 2) { $("lkerr").textContent = "Two details are needed, besides the sex. One fits too many people."; return; }
    try { const s = await api.openSubject(about, look); $("look").hidden = true; x.log(`${s.n} is on the board`, "bad"); x.say(`${s.n} is on the board`); x.voice(`${s.n} is on the board`); if (cur?.itemId === about) { $("newp").hidden = true; $("img").hidden = false; $("img").src = `assets/unknown-${look.style === "hood" ? "x" : look.sex ?? "x"}.jpg`; $("img").alt = `${s.n}. No face has been drawn yet`; $("img").style.opacity = 1; $("name").textContent = s.n; $("crime").textContent = `${describe(s)}. Not known: ${unknown(s).join(", ") || "nothing"}.`; } }
    catch (err) { $("lkerr").textContent = err.status === 409 ? "This item already has a case." : err.message; }
  };

  // ---- Custody ----
  /** Who they are, and who is in custody: from the back end. What the page knew before is overwritten */
  async function roster() { const all = await api.cases(); custody.clear(); for (const c of all) { if (c.state === "in custody") custody.add(c.id); const p = byCode(c.code); if (p) for (const [k, v] of Object.entries(c)) if (v != null && k !== "id") p[k] = v; } return all; }
  let sure = 0; const calm = () => { clearTimeout(sure); sure = 0; $("loose").textContent = "Reset"; $("loose").classList.remove("go"); };
  $("loose").onclick = async () => { if (!sure) { $("loose").textContent = "Clear the room? Press again"; $("loose").classList.add("go"); sure = setTimeout(calm, 5000); return; } calm(); try { await api.reset(); x.say("Resetting"); }   // the message about it clears this screen, and every other one that is open
     catch (e) { fail(e); } };
  /** True if the arrest is on record, so the broadcast may start */
  async function arrest(p) { try { await api.arrest(p.code); } catch (e) { if (e.status === 409) { custody.add(p.id); x.restamp(); x.say(`${p.n} is already in custody`); } else fail(e); return false; } return true; }
  $("loose").hidden = false; faces(); review();
  /** What one agent answered about the item on the screen */
  const agent = (k) => cur ? { mode: "live", step: item?.steps?.[k], thread: item?.thread, waiting: item?.status === "routed", about: cur.itemId } : { mode: "idle" };
  /** The people found since. Their pictures only once they are ready, and only from a safe address */
  const added = async () => (await roster()).filter((c) => c.id > 20 && c.look).map((c) => ({ ...c, trail: [{ at: c.seen, place: c.city, why: "First seen in a tip" }], picture: c.images?.status === "ready" && /^https:\/\//.test(c.images.face ?? "") ? c.images.face : null }));
  const trailOf = async (p) => (await api.getCase(p.code)).trail ?? [];
  /** Sends a signal. A voice goes as sound. If the server can't take it, the words go instead, and the sender is told */
  async function send(t) {
    const item = { channel: t.channel, text: t.plain, ...(t.code && { caseHint: t.code }), ...(t.contact && { contact: t.contact }), ...(t.followUp && { followUp: true }) }, audio = t.sound?.audio; if (!audio) { await api.addItem(item); return null; }
    try { await api.addRecording({ audio, draft: t.plain, caseHint: t.code, contact: t.contact, followUp: t.followUp }); return null; }
    catch (e) { if (![415, 429, 503].includes(e.status)) throw e; if (!t.plain) throw new api.ApiError(e.status, "The server can’t take the sound right now. Type what was said, and send that"); await api.addItem(item); return "The words were sent, but not the sound. The server can’t take recordings right now"; }
  }
  const sightings = (p) => claims(p.code);
  return { custody, added, trailOf, sightings, arrest, agent, send, review };
}
