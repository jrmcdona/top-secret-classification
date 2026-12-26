// The control center on the real back end. It plays what the network really does, one message at a time.
// It decides nothing: marks, routes and shares arrive as they were decided. An officer who has signed in can read items,
// approve releases, open a case and make an arrest.
import * as api from "./api.js";
import { LOOK, describe, unknown } from "../rules/subject.js";
import { record, peaksOf, heard } from "./evidence.js";
const LEVELS = ["Top Secret", "Secret", "Sensitive", "Unclassified"], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NAMED = { Classification: "classify", Intake: "intake", "Case agent": "case", Skeptic: "skeptic", Liaison: "liaison" };

/** x: the tools of index.html */
export function startLive(x) {
  const { $, esc } = x, PEOPLE = window.PEOPLE, byCode = (c) => PEOPLE.find((p) => p.code === c) ?? null, q = [], custody = new Set(), later = new Set();
  const heads = new Map(), past = new Map();   // the messages about each item, since the last reset
  let cur = null, item = null, busy = false, waiting = [], shown = null;
  const fail = (e) => { if (e?.status === 401) { faces(); login("Sign in to do that"); } else { x.say(e.message); x.log(e.message, "bad"); } };

  // ---- Who is asking ----
  function faces() { const s = api.signedIn(); $("signin").textContent = s ? "Sign out" : "Sign in"; for (const i of ["rels", "loose"]) $(i).hidden = !s; $("rels").innerHTML = `Releases${waiting.length ? `<b>${waiting.length}</b>` : ""}`; $("newp").hidden = !(s && cur && item && !item.caseId && ["done", "failed", "waiting"].includes(item.status)); }
  function login(why = "") { $("login").hidden = false; $("lerr").textContent = why; $("pass").value = ""; $("pass").focus({ preventScroll: true }); }
  $("signin").onclick = () => { if (!api.signedIn()) return login(); api.signOut(); waiting = []; $("ask").hidden = true; shown = null; item = null; if (cur) { sealed(); $("cmp").hidden = true; } faces(); x.log("The officer signed out"); };
  $("lno").onclick = () => { $("login").hidden = true; $("pass").value = ""; };
  $("login").onsubmit = async (e) => { e.preventDefault(); const typed = $("pass").value; $("pass").value = ""; if (!typed.trim()) return; $("lerr").textContent = "Checking"; try { waiting = await api.signIn(typed); $("login").hidden = true; x.log("The release officer has signed in", "new"); x.voice("Officer on deck"); if (cur && await read()) { if (item.held) level("Secret"); else if (item.mark) level(item.mark.level); answers(); } faces(); next(); } catch (err) { $("lerr").textContent = err.message; } };

  // ---- The item on the left ----
  const sealed = () => { $("item").className = ""; $("item").innerHTML = `<div class="lead"><p>${esc(cur.itemId)}</p><p class="type">Sealed. Sign in to read it.</p></div>`; };
  /** Gets the item again. False if someone else's item is on the screen by now. */
  async function read(play) {
    const me = cur; if (!api.signedIn()) { sealed(); return false; }
    try { const got = await api.getItem(me.itemId); if (cur !== me) return false; item = got; } catch (e) { if (cur === me) { item = null; sealed(); } if (e.status !== 404) fail(e); return false; }
    const c = byCode(item.caseId), now = `${item.id} ${item.transcript?.status ?? ""}`; $("kind").textContent = item.seconds != null ? "Recording" : { web: "Web lead", text: "Text message", phone: "Phone call", email: "Email", document: "Document", social: "Social media" }[item.channel] ?? "Item";
    if (!play && $("item").dataset.id === now) return true; stopTape(); $("item").className = ""; $("item").dataset.id = now; $("item").innerHTML = record(item, c?.n); if (item.seconds != null) listen(me); if (play) x.type($("item"), Math.min(4000, 40 * (item.text?.length ?? 0)), x.calm); return true;
  }
  // ---- The sound, from the back end. It is private, so it is fetched with the passcode ----
  let tape = null; const stopTape = () => { if (!tape) return; tape.pause(); URL.revokeObjectURL(tape.src); tape = null; };
  async function listen(me) {
    heard([], 0); let blob; try { blob = await api.getAudio(me.itemId); } catch { if (cur === me && $("hear")) $("hear").textContent = "No sound"; return; } if (cur !== me || !$("hear")) return;
    const t = tape = new Audio(URL.createObjectURL(blob)), long = item.seconds || 1, peaks = await peaksOf(blob).catch(() => []); if (cur !== me || tape !== t) return; const show = () => { heard(peaks, t.currentTime / long); if ($("secs")) $("secs").textContent = `${Math.floor(t.currentTime / 60)}:${String(Math.floor(t.currentTime) % 60).padStart(2, "0")}`; if ($("hear")) $("hear").textContent = t.paused ? "Play" : "Pause"; };
    t.ontimeupdate = t.onplay = t.onpause = t.onended = show; $("hear").disabled = false; $("hear").onclick = () => { if (t.paused) { x.hush(); t.play().catch(() => {}); } else t.pause(); }; show();
  }
  $("item").addEventListener("click", (e) => { const b = e.target.closest("[data-at]"); if (!b || !tape) return; tape.currentTime = +b.dataset.at; x.hush(); tape.play().catch(() => {}); });
  function answers() {
    if (!item) return; const s = item.steps ?? {}, yes = (v) => v ? "Yes" : "No", pc = (n) => `${Math.round(n * 100)}% sure`, off = (r) => r.error ? "No answer. A person decides" : null, rows = [["Rules", item.held ? `Held as Secret until it is words.${item.route?.alert ? " Danger now" : ""}` : item.mark ? `${s.classify?.ruled ?? item.mark.level}. ${item.route?.alert ? "Danger now" : "No danger found"}` : "Not marked yet"]];
    if (item.seconds != null) rows.push(["Transcriber", item.status === "needs_listener" ? "It couldn’t make out the words. A person has to listen" : item.transcript ? `Done. ${item.transcript.segments?.length ?? 0} lines` : "Working on it, or switched off while nobody uses the agents"]);
    if (s.classify) { x.judge(); rows.push(["Classification", s.classify.error ? "No answer. The mark from the rules stands" : s.classify.raised ? `Raised it from ${s.classify.ruled} to ${s.classify.level}` : s.classify.level === s.classify.ruled ? `Agrees: ${s.classify.level}` : `Suggested ${s.classify.level}. The mark from the rules stands`]); }
    if (s.intake) rows.push(["Intake", off(s.intake) ?? `Danger: ${yes(s.intake.danger)}. ${s.intake.facts.length} ${s.intake.facts.length === 1 ? "fact" : "facts"} with a quote${s.intake.dropped ? `, ${s.intake.dropped} thrown out` : ""}`]);
    if (s.case) rows.push(["Case agent", off(s.case) ?? `${{ act: "Act", watch: "Watch", discard: "Discard" }[s.case.recommendation]}, ${pc(s.case.confidence)}. ${s.case.action}`]);
    if (s.skeptic) rows.push(["Skeptic", off(s.skeptic) ?? `${s.skeptic.agrees ? "No strong objection" : "Disagrees"}${s.skeptic.objections[0] ? `. ${s.skeptic.objections[0]}` : ""}`]);
    if (s.liaison) rows.push(["Liaison", off(s.liaison) ?? `Asked for ${s.liaison.needs.map(x.nameOf).join(", ") || "no one"}`]);
    if (item.status === "routed" && !s.intake && !["rules", "quarantine"].includes(item.route?.endpoint)) rows.push(["Agents", "Waiting for them. They are switched off when nobody uses them"]);
    $("cmp").innerHTML = `<table>${rows.map(([a, b]) => `<tr><td>${NAMED[a] ? `<button type="button" class="again" data-agent="${NAMED[a]}">${a}</button>` : a}</td><td>${esc(b)}</td></tr>`).join("")}</table>`; $("cmp").hidden = false; x.answered();
  }
  function person() {
    const c = byCode(cur.caseId); $("img").hidden = !c; if (!c) { $("img").removeAttribute("src"); x.stamp(null); $("name").textContent = "No match yet"; $("crime").textContent = "The network hasn’t tied it to a case"; return; }
    $("img").src = `assets/${c.id}.jpg`; $("img").alt = `${c.n}, a 3D render`; $("img").style.opacity = 1; x.stamp(c.id); $("name").textContent = c.n; $("crime").textContent = c.for;
  }
  async function focus(h, fresh) {
    cur = { itemId: h.itemId, caseId: h.caseId }; item = null; const me = cur; $("item").dataset.id = ""; $("item").innerHTML = ""; $("cmp").hidden = true; $("lvl").hidden = true; $("who").innerHTML = ""; $("newp").hidden = true; $("kind").textContent = "Incoming";
    x.stage(byCode(h.caseId)); person(); await x.tick(fresh ? 1500 : 500); if (fresh) x.beacon(h.says);
    const before = fresh ? [] : past.get(h.itemId) ?? []; for (const p of before) { if (p.kind === "mark") level(levelOf(p)); shared(p); }
    if (await read(fresh) && !fresh) { if (item.held) level("Secret"); else if (item.mark) level(item.mark.level); answers(); } if (fresh) await x.tick(1700);
  }
  const levelOf = (h) => LEVELS.find((v) => h.says.startsWith(v)), nameIn = (h) => { const [who, ...rest] = h.says.split(": "); return [who, rest.join(": ").replace(/^(full report|tear line only|held\. |refused\. )(, )?/, "").replace(/^./, (c) => c.toUpperCase())]; };
  /** Adds one line to the list of who was told. Nothing for any other message */
  function shared(h) { if (h.kind === "approve") x.verdict(h.says.replace(/^Release to (.*?)\?.*$/, "$1"), "wait", "The officer decides"); else if (x.WORD[h.kind] && h.from === "exchange" && h.says.includes(": ")) x.verdict(...((a) => [a[0], h.kind, a[1]])(nameIn(h))); }
  function count(h) { if (h.kind === "arrive") x.sum.cases++; if (h.kind === "alert") x.sum[h.from === "sentinel" ? "stopped" : "alerts"]++; if (h.from === "exchange" && x.WORD[h.kind] && h.says.includes(": ")) x.sum[{ full: "full", tearline: "tear", deny: "refused", hold: "refused" }[h.kind]]++; }
  const keep = (h) => { if (!past.has(h.itemId)) past.set(h.itemId, []); past.get(h.itemId).push(h); if (h.to === "classify" && h.from === "router") x.judge(); };
  const name = (id, code) => { const c = byCode(code), [b, says] = heads.get(id) ?? []; if (b) b.textContent = c ? `${says}: ${c.n}` : says; };
  /** The line in the log that starts an item. Press it to look at that item again */
  function heading(h, at) {
    const li = x.log(h.says, "new", at), b = document.createElement("button"); b.type = "button"; b.className = "again"; heads.set(h.itemId, [b, h.says]); name(h.itemId, h.caseId); li.lastChild.replaceChildren(b);
    b.onclick = async () => { if (busy || q.length) return x.say("Wait until this one is finished"); busy = true; try { const l = past.get(h.itemId) ?? [h]; await focus({ itemId: h.itemId, caseId: l.at(-1).caseId }, false); x.say(l.at(-1).says); faces(); } finally { busy = false; } };
  }
  const level = (l, hit) => { $("lvl").hidden = false; $("lvl").textContent = l; $("lvl").className = hit ? "hit" : ""; };

  // ---- One message ----
  async function show(h) {
    const fresh = h.kind === "arrive"; if (fresh) heading(h, h.at); if (cur?.itemId !== h.itemId) await focus(h, fresh); keep(h); count(h);
    if (h.caseId && h.caseId !== cur.caseId) { cur.caseId = h.caseId; name(h.itemId, h.caseId); x.stage(byCode(h.caseId)); person(); await x.tick(1500); }
    const bad = h.kind === "alert"; x.say(h.says); if (!fresh) x.log(h.says, bad ? "bad" : "", h.at); x.tone(bad ? 660 : h.kind === "deny" ? 110 : 320, .16, .1);
    if (h.kind === "mark") { const l = levelOf(h); if (l) { const same = $("lvl").textContent === l && !$("lvl").hidden; level(l, true); if (!same) { x.tone(150, .3, .3, "square"); x.voice(l); } } }
    if (bad) { x.voice(h.from === "sentinel" ? "Sentinel has stopped a message" : "Wake the duty officer"); if (h.from === "sentinel") x.sentinel(h.says); }
    if (h.kind === "tearline") $("item").classList.add("cut");
    if (x.known(h.from) && x.known(h.to)) await x.send(h); else await x.tick(400);
    shared(h); if (h.from === "exchange" && h.kind !== "deny") await refresh();   // also after one that went out at once: it needs a review
    if (h.from === "officer" || h.kind === "result" || h.kind === "hold" || h.kind === "ok" || h.kind === "mark" || h.kind === "store" || h.from === "transcriber") { if (await read()) answers(); } 
    x.total(); faces(); await x.tick(h.kind === "result" ? 1500 : 450);
  }
  (async () => { for (;;) { if (!q.length) { if (busy) { busy = false; x.hurry(false); await sleep(600); if (!q.length && await read()) { answers(); faces(); } } await sleep(120); continue; } busy = true; let i = cur ? q.findIndex((h) => h.itemId === cur.itemId) : -1; if (i < 0) i = 0; const [h] = q.splice(i, 1); if (h.kind === "reset") { clear(); x.log(h.says, "new", h.at); continue; } x.hurry(q.length > 24); try { await show(h); } catch (e) { console.error(e); } } })();
  /** Empties the room, after a reset. The database keeps what was here */
  function clear() { stopTape(); cur = item = shown = null; busy = false; q.length = 0; waiting = []; past.clear(); heads.clear(); later.clear(); custody.clear(); $("item").replaceChildren(); $("who").replaceChildren(); $("log").replaceChildren(); $("cmp").hidden = $("lvl").hidden = $("newp").hidden = $("ask").hidden = $("look").hidden = $("img").hidden = true; $("kind").textContent = "Incoming"; $("name").textContent = $("crime").textContent = ""; for (const k in x.sum) x.sum[k] = 0; x.total(); x.hurry(false); x.empty(); faces(); x.say("The room is listening"); }
  /** Puts back what happened before this page was opened */
  async function restore() {
    let h; try { h = await api.history(); } catch (e) { x.log("What came in earlier can’t be read", "bad"); return null; } if (!h.hops.length) { x.empty(); x.say("The room is listening"); return h.last; }
    const cut = h.hops.findIndex((m) => m.kind === "arrive"); for (const m of cut > 0 ? h.hops.slice(cut) : h.hops) { keep(m); count(m); if (m.caseId) name(m.itemId, m.caseId); if (m.kind === "arrive") heading(m, m.at); else x.log(m.says, m.kind === "alert" ? "bad" : "", m.at); }
    x.total(); x.arcs([...past.values()].map((l) => byCode(l.at(-1).caseId)?.id).filter(Boolean)); const all = [...past.values()], l = all.findLast((v) => byCode(v.at(-1).caseId)) ?? all.at(-1), n = past.size;   // the latest that is about someone we know
     busy = true; await focus({ itemId: l[0].itemId, caseId: l.at(-1).caseId }, false); busy = false; if (!q.length) x.say(`${n} ${n === 1 ? "signal" : "signals"} so far. The room is listening`); faces(); return h.last;
  }
  let up = null; roster().catch(() => x.log("The case files can’t be read from the back end", "bad")).then(restore).then((from) => api.events((h) => { if (h?.kind === "reset") q.length = 0; if (h?.itemId && typeof h.says === "string") q.push(h); }, (ok) => { if (ok === up) return; if (!ok && up !== null) { x.log("The line to the network is down. Trying again", "bad"); x.say("The line is down"); } if (ok && up === false) x.log("The line is back. Nothing was missed", "new"); up = ok; $("net").textContent = ok ? "Live" : "No line"; $("net").className = ok ? "" : "bad"; }, from));

  // ---- Releases: a person reads the exact text first ----
  async function refresh() { if (!api.signedIn()) return; try { waiting = await api.releases(); } catch (e) { return fail(e); } faces(); next(); }
  function next(all) {
    if (all) later.clear(); if (!$("ask").hidden || !api.signedIn()) return; const r = shown = waiting.find((w) => !later.has(w.id)); if (!r) { if (all) x.say("Nothing is waiting for you"); return; } const after = r.human === "after", name = x.nameOf(r.to);
    $("askt").textContent = after ? `Already sent to ${name}` : `Release to ${name}?`; $("askp").textContent = `${r.level}. ${r.rule}. ${after ? "A life was at risk, so it didn’t wait. This is what they read:" : "This is all they would read:"}`; $("askq").textContent = r.text; $("yes").textContent = after ? "I agree" : "Release it"; $("noo").textContent = after ? "I don’t agree" : "Refuse"; $("later").hidden = false; $("ask").hidden = false; $("yes").focus({ preventScroll: true });
  }
  const answer = (ok) => async () => { const r = shown; if (!r) return; $("yes").disabled = $("noo").disabled = true; try { await api.decide(r.id, ok); x.log(`${x.nameOf(r.to)}: you ${r.human === "after" ? (ok ? "agreed" : "did not agree") : ok ? "approved" : "refused"}`); } catch (e) { if (e.status !== 409) { later.add(r.id); fail(e); } else x.log("Someone else had already decided"); } $("yes").disabled = $("noo").disabled = false; $("ask").hidden = true; shown = null; await refresh(); };
  $("yes").onclick = answer(true); $("noo").onclick = answer(false); $("later").onclick = () => { if (shown) later.add(shown.id); $("ask").hidden = true; shown = null; next(); }; $("rels").onclick = async () => { later.clear(); await refresh(); next(true); };

  // ---- Someone new ----
  const LABEL = { sex: "Sex", build: "Build", height: "Height", skin: "Skin", hair: "Hair", style: "Hair style", beard: "Beard", eyes: "Eyes" }, WORDS = { f: "Woman", m: "Man" }, cap = (s) => s[0].toUpperCase() + s.slice(1);
  $("lookf").innerHTML = `<label for="l-age">Age<input id="l-age" type="number" min="18" max="95" placeholder="Not said"></label>` + Object.entries(LOOK).map(([k, v]) => `<label for="l-${k}">${LABEL[k]}<select id="l-${k}"><option value="">Not said</option>${v.map((o) => `<option value="${o}">${WORDS[o] ?? cap(o)}</option>`).join("")}</select></label>`).join("");
  let about = null; $("newp").onclick = () => { about = cur.itemId; $("look").reset(); $("lkerr").textContent = ""; $("lkq").textContent = [item.subject, item.text].filter(Boolean).join(". "); $("look").hidden = false; $("l-age").focus({ preventScroll: true }); }; $("lkno").onclick = () => { $("look").hidden = true; };
  $("look").onsubmit = async (e) => {
    e.preventDefault(); const look = { age: $("l-age").value ? +$("l-age").value : null }; for (const k in LOOK) look[k] = $(`l-${k}`).value || null; if (Object.entries(look).filter(([k, v]) => v && k !== "sex" && v !== "none" && v !== "average").length < 2) { $("lkerr").textContent = "Two details are needed, besides the sex. One fits too many people."; return; }
    try { const s = await api.openSubject(about, look); $("look").hidden = true; x.log(`${s.n} is on the board`, "bad"); x.say(`${s.n} is on the board`); x.voice(`${s.n} is on the board`); if (cur?.itemId === about) { $("newp").hidden = true; $("img").hidden = false; $("img").src = `assets/unknown-${look.style === "hood" ? "x" : look.sex ?? "x"}.jpg`; $("img").alt = `${s.n}. No face has been drawn yet`; $("img").style.opacity = 1; $("name").textContent = s.n; $("crime").textContent = `${describe(s)}. Not known: ${unknown(s).join(", ") || "nothing"}.`; } }
    catch (err) { if (err.status === 401) { $("look").hidden = true; fail(err); } else $("lkerr").textContent = err.status === 409 ? "This item already has a case." : err.message; }
  };

  // ---- Custody ----
  /** Who they are, and who is in custody: from the back end. What the page knew before is overwritten */
  async function roster() { const all = await api.cases(); custody.clear(); for (const c of all) { if (c.state === "in custody") custody.add(c.id); const p = byCode(c.code); if (p) for (const [k, v] of Object.entries(c)) if (v != null && k !== "id") p[k] = v; } return all; }
  let sure = 0; const calm = () => { clearTimeout(sure); sure = 0; $("loose").textContent = "Reset"; $("loose").classList.remove("go"); };
  $("loose").onclick = async () => { if (!sure) { $("loose").textContent = "Clear the room? Press again"; $("loose").classList.add("go"); sure = setTimeout(calm, 5000); return; } calm(); try { await api.reset(); x.say("Resetting"); }   // the message about it clears this screen, and every other one that is open
     catch (e) { fail(e); } };
  /** True if the arrest is on record, so the broadcast may start */
  async function arrest(p) { if (!api.signedIn()) { login("Sign in to order an arrest"); return false; } try { await api.arrest(p.code); } catch (e) { if (e.status === 409) { custody.add(p.id); x.restamp(); x.say(`${p.n} is already in custody`); } else fail(e); return false; } return true; }
  faces();
  /** What one agent answered about the item on the screen */
  const agent = (k) => cur ? { mode: "live", signed: api.signedIn(), step: item?.steps?.[k], waiting: item?.status === "routed", about: cur.itemId } : { mode: "idle" };
  /** The people found since. Their pictures only once they are ready, and only from a safe address */
  const added = async () => (await roster()).filter((c) => c.id > 20 && c.look).map((c) => ({ ...c, trail: [{ at: c.seen, place: c.city, why: "First seen in a signal" }], picture: c.images?.status === "ready" && /^https:\/\//.test(c.images.face ?? "") ? c.images.face : null }));
  const trailOf = async (p) => (await api.getCase(p.code)).trail ?? [];
  /** Sends a signal. A voice goes as sound. If the server can't take it, the words go instead, and the sender is told */
  async function send(t) {
    const item = { channel: t.channel, text: t.plain, ...(t.code && { caseHint: t.code }), ...(t.contact && { contact: t.contact }) }, audio = t.sound?.audio; if (!audio) { await api.addItem(item); return null; }
    try { await api.addRecording({ audio, draft: t.plain, caseHint: t.code, contact: t.contact }); return null; }
    catch (e) { if (![415, 429, 503].includes(e.status)) throw e; if (!t.plain) throw new api.ApiError(e.status, "The server can’t take the sound right now. Type what was said, and send that"); await api.addItem(item); return "The words were sent, but not the sound. The server can’t take recordings right now"; }
  }
  return { custody, added, trailOf, arrest, agent, send };
}
