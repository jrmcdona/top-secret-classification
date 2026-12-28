// The board: the twenty, and everyone found since. It opens over the room.
import { describe, unknown } from "../rules/subject.js";
import { TIPS } from "./tips.js";
/** The demo tip for one of the twenty, as if it was seen yesterday */
const secret = (id) => { const t = TIPS[id - 1], d = new Date(Date.now() - 864e5).toLocaleDateString("en-US", { month: "long", day: "numeric" }); return t && { ...t, tip: t.tip.replace("{day}", d) }; };
const NUM = "None One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen Twenty".split(" ");
const usd = (n) => "$" + n.toLocaleString("en-US"), day = (d) => new Date(String(d).length > 10 ? d : d + "T12:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }), sentence = (a) => a.filter(Boolean).join(". ").replace(/\.*$/, ".");

/** x: { $, esc, face, custody(), added(), trailOf(p), sightings(p), report(id, how), free(), shut() }. added: the people found since, each with n, id, look, and what else is known */
export function wanted(x) {
  const { $, esc } = x, P = window.PEOPLE; let on = 1, extra = [];
  const all = () => [...P, ...extra], got = (id) => x.custody().has(id), pic = (p) => p.look ? (p.picture ?? x.face(p)) : `assets/${p.id}.jpg`, words = (p) => p.look ? [p.n, describe(p), p.marks, p.vehicle, p.why] : [p.n, ...p.aka, p.for, p.city, p.car, p.marks, p.code];
  function grid() {
    const q = $("wq").value.trim().toLowerCase(), hits = all().filter((p) => !q || words(p).filter(Boolean).join(" ").toLowerCase().includes(q)), in20 = P.filter((p) => got(p.id)).length;
    $("wh").textContent = `${NUM[20 - in20]} still at large`; $("wn").textContent = q ? `${hits.length} of ${all().length}` : [in20 && `${in20} in custody`, extra.length && `${extra.length} new on the board`].filter(Boolean).join(". "); $("wf").hidden = !x.free || !(in20 || extra.length);
    $("wg").innerHTML = hits.map((p) => `<li><button type="button" data-id="${esc(p.id)}" aria-pressed="${p.id === on}"${got(p.id) ? ' class="got"' : ""}><img src="${esc(pic(p))}" alt="" loading="lazy">${got(p.id) ? "<u>In custody</u>" : ""}<span><b>${p.look ? "" : `${p.id}. `}${esc(p.n)}</b>${esc(p.look ? "New on the board" : p.for)}</span></button></li>`).join("") || "<li>Nobody fits that.</li>";
  }
  let asked = 0;
  async function file(again) {
    const p = all().find((q) => q.id === on) ?? P[0], gone = p.look ? unknown(p) : [];
    const rows = p.look ? [["Look for", p.marks], ["Last seen in", p.clothes], ["Vehicle", p.vehicle], ["Not known", gone.join(", ")]] : [["Age", 2026 - p.born], ["Height and weight", `${p.ht}, ${p.wt} lb`], ["Hair and eyes", `${p.hair}, ${p.eyes.toLowerCase()}`], ["Look for", p.marks], ["Vehicle", p.car], ["Reward", `Up to ${usd(p.reward)}`]];
    if (!p.look && !again) { const me = ++asked; x.trailOf(p).then((t) => { if (t !== p.trail) { p.trail = t; if (me === asked && on === p.id) file(true); } }).catch(() => {}); }
    const trail = p.look ? (p.trail ?? []).map((t) => [t.at, t.place, t.why]) : p.trail;
    $("wd").innerHTML = `<div id="wp"><img src="${esc(pic(p))}" alt="${p.look ? "A dark outline. No face has been drawn yet" : `${esc(p.n)}, a 3D render`}"><div><h3>${esc(p.n)}</h3><p>${esc(p.look ? sentence([p.why, describe(p)]) : `${p.for}. Also known as ${p.aka.join(", ").replace(/\.$/, "")}.`)}</p>${p.story ? `<p>${esc(p.story)}</p>` : ""}${got(p.id) ? '<p class="got">In custody</p>' : ""}</div></div>
      <dl>${rows.filter(([, v]) => v).map(([a, b]) => `<div><dt>${a}</dt><dd>${esc(b)}</dd></div>`).join("")}</dl>${trail.length ? `<h4>The trail</h4><ol>${trail.map(([d, c, t]) => `<li>${esc(c ?? "Place unknown")}, ${esc(day(d))}<small>${esc(t ?? "")}</small></li>`).join("")}</ol>` : ""}
      <div class="row"><button type="button" class="go" data-how="say">Record a sighting</button><button type="button" data-how="form">Fill in a tip</button></div>${((t) => t ? `<details><summary>Secret: a tip that leads to arrest</summary><div><p>Send this in Live:</p><blockquote>${esc(t.tip)}</blockquote><p>When Contact asks for the address, text back. “Use this tip” copies it, ready to paste:</p><blockquote>${esc(t.address)}</blockquote><p>That is the only question. If it ends up with Local Authorities, click Local Authorities on the map and press “Go ahead”.</p><div class="row"><button type="button" class="go" data-demo="tip">Use this tip</button><button type="button" data-demo="address">Copy the address</button></div></div></details>` : "")(p.look ? null : secret(p.id))}<p class="foot">${p.code ? `Case ${esc(p.code)}. ` : ""}Do not approach. Do not follow.</p>`;
    $("wd").scrollTop = 0; const who = p.id; x.sightings(p).then((l) => { if (on !== who || !l.length) return; $("wd").querySelector("#ws")?.remove(); const b = document.createElement("div"); b.id = "ws"; b.innerHTML = `<h4>Alleged sightings</h4><ol>${l.map((s) => `<li>${esc(s.name)}, ${esc(day(s.last))}<small>${s.tips} ${s.tips === 1 ? "tip" : "tips"}. Not confirmed</small></li>`).join("")}</ol>`; $("wd").querySelector(".row").before(b); }).catch(() => {});
  }
  $("wq").oninput = grid; $("wx").onclick = x.shut; $("wf").onclick = () => { x.free?.(); extra = []; on = 1; grid(); file(); };
  $("wg").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; on = +b.dataset.id; for (const o of $("wg").querySelectorAll("button")) o.setAttribute("aria-pressed", o === b); file(); };
  $("wd").onclick = async (e) => { const b = e.target.closest("[data-demo]"); if (b) { const t = secret(on); if (b.dataset.demo === "tip") { navigator.clipboard?.writeText(t.address).catch(() => {}); return x.demo(on, t.tip); } try { await navigator.clipboard.writeText(t.address); b.textContent = "Copied"; } catch { b.textContent = "Select it and copy"; } return; } const how = e.target.closest("[data-how]")?.dataset.how; if (how) x.report(on, how); };
  return async (id) => { if (id) on = id; $("wq").value = ""; grid(); file(); $("wanted").hidden = false; $("wq").focus({ preventScroll: true }); try { extra = await x.added(); } catch { extra = []; } grid(); if (on > 20 || got(on)) file(); };
}
