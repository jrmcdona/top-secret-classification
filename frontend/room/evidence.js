// Shows the item itself: a cable, an email, a scanned page, a recording, or a web lead.
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const KIND = { stations: "Cable", inbox: "Email", docs: "Scanned document", calls: "Recording", tips: "Web lead" };
const SENDER = { 10: ["Teller 4", "First Omaha branch", "The note he left"], 13: ["Weigh station 12", "Eastbound I-70", "Same truck, twice"], 16: ["Compliance desk", "Las Vegas", "Ledger question"], 18: ["Unknown sender", "No return address", "she has a new name"] };
const PAPER = { 3: "Charter agreement", 7: "Pharmacy record", 9: "Invoice 20417", 15: "Letter, postmarked Boise", 19: "Customs declaration" };
/** Marks the secret parts, so they can be blacked out later. */
const mark = (p) => { let t = esc(p.headline); const s = esc(p.source), n = esc(p.name); if (p.secret || /^(asset|intercept) /.test(p.source)) t = t.replaceAll(s, `<s class="src">${s}</s>`); return t.replaceAll(n, `<s class="nm">${n}</s>`); };
export function evidence(p, when) {
  const body = mark(p), ref = String(100000 + p.id * 7919 % 899999);
  if (p.from === "stations") return `<div class="cable"><p>FLASH ${ref}<br>FROM: STATION<br>TO: HEADQUARTERS<br>TIME: ${when} CENTRAL</p><p class="type">${body}</p><p>END</p></div>`;
  if (p.from === "inbox") { const [a, b, s] = SENDER[p.id] ?? ["Field desk", "", "New information"]; return `<div class="mail"><h3>${esc(s)}</h3><p>From <b>${esc(a)}</b>${b ? `, ${esc(b)}` : ""}<br>To the duty desk, ${when}</p><p class="type">${body}</p></div>`; }
  if (p.from === "docs") return `<div class="page"><i class="scan"></i><p>${esc(PAPER[p.id] ?? "Document")}<span>${ref}</span></p><hr><p class="type">${body}</p><hr><p class="lines">${[92, 78, 96, 64, 88, 41].map((w) => `<u style="width:${w}%"></u>`).join("")}</p></div>`;
  if (p.from === "calls") return `<div class="tape"><canvas id="wave" width="640" height="150"></canvas><p><span id="secs">0:00</span> Caller, number withheld</p><p class="type">${body}</p></div>`;
  return `<div class="lead"><p>Tip ${ref}, sent ${when}<br>No name given</p><p class="type">${body}</p></div>`;
}
/** The same for a real item in live mode. Nothing here is made up: what the record doesn't say is left out */
export function record(item, name) {
  const day = new Date(item.receivedAt).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }), voice = item.seconds != null, lines = item.transcript?.segments ?? [];
  const p = { name: name ?? "\0", source: item.contact || "\0", secret: !!item.contact }, text = (t) => mark({ ...p, headline: t }), head = [`Received ${day}`, item.contact ? `From ${item.contact}` : "No name given", item.office].filter(Boolean).map(esc).join("<br>"), body = item.text ? `<p class="type">${text(item.text)}</p>` : "";
  if (voice) return `<div class="tape real"><canvas id="wave" width="640" height="150"></canvas><p><button type="button" id="hear" disabled>Play</button> <span id="secs">0:00</span> of ${Math.floor(item.seconds / 60)}:${String(Math.floor(item.seconds) % 60).padStart(2, "0")}</p><p class="meta">${head}</p>${lines.length ? `<ol class="said">${lines.map((l) => `<li><button type="button" data-at="${Number(l.from) || 0}"><b>${esc(l.speaker ?? "")}</b> ${text(l.text)}</button></li>`).join("")}</ol>` : body}${!item.text && item.draft ? `<p class="meta">What the sender’s browser heard:</p><p class="type">${text(item.draft)}</p>` : ""}</div>`;
  return `<div class="${item.from === "inbox" ? "mail" : item.from === "docs" ? "page" : "lead"}">${item.subject ? `<h3>${text(item.subject)}</h3>` : ""}<p>${head}</p>${body}</div>`;
}
/** The shape of a real sound, for the wave */
export async function peaksOf(blob, n = 128) { const c = new OfflineAudioContext(1, 1, 44100), d = (await c.decodeAudioData(await blob.arrayBuffer())).getChannelData(0), out = [], w = d.length / n; for (let i = 0; i < n; i++) { let m = 0; for (let k = Math.floor(i * w); k < (i + 1) * w; k += 8) m = Math.max(m, Math.abs(d[k] ?? 0)); out.push(m); } const top = Math.max(.05, ...out); return out.map((v) => v / top); }
/** Draws a real wave, heard up to "u", from 0 to 1 */
export function heard(peaks, u) { const c = document.getElementById("wave"); if (!c) return; const g = c.getContext("2d"), n = peaks.length || 128; g.clearRect(0, 0, 640, 150); for (let i = 0; i < n; i++) { const h = Math.max(3, (peaks[i] ?? 0) * 132); g.fillStyle = i / n < u ? "#ff4a3f" : "#33585f"; g.fillRect(i * 5, 75 - h / 2, 3, h); } }
/** Types the text, letter by letter, without disturbing the marks inside it. */
export function type(root, ms, now) {
  const p = root.querySelector(".type"); if (!p || now) return; const nodes = [], w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); while (w.nextNode()) nodes.push([w.currentNode, w.currentNode.data]);
  const total = nodes.reduce((a, [, t]) => a + t.length, 0), t0 = performance.now(); p.style.minHeight = p.offsetHeight + "px"; for (const [n] of nodes) n.data = "";
  const f = (t) => { let left = Math.ceil(total * Math.min(1, (t - t0) / ms)); for (const [n, s] of nodes) { n.data = s.slice(0, Math.max(0, left)); left -= s.length; } if (t - t0 < ms && p.isConnected) requestAnimationFrame(f); }; requestAnimationFrame(f);
}
/** real: { peaks, seconds } from an actual recording. Without it, the wave is drawn. */
export function wave(ms, real) {
  const c = document.getElementById("wave"); if (!c) return; const g = c.getContext("2d"), t0 = performance.now(), n = 128, len = real?.seconds || 41, a = real?.peaks?.length === n ? real.peaks : Array.from({ length: n }, (_, i) => (.12 + .88 * Math.abs(Math.sin(i * .31) * Math.sin(i * .083 + 1))) * (.35 + .65 * Math.random()));
  const f = (t) => { if (!c.isConnected) return; const u = Math.min(1, (t - t0) / ms); g.clearRect(0, 0, 640, 150); for (let i = 0; i < n; i++) { const h = Math.max(3, a[i] * 132), on = i / n < u; g.fillStyle = on ? "#ff4a3f" : "#33585f"; g.fillRect(i * 5, 75 - h / 2, 3, h); } const s = document.getElementById("secs"); if (s) s.textContent = `${Math.floor(u * len / 60)}:${String(Math.floor(u * len) % 60).padStart(2, "0")}`; if (u < 1) requestAnimationFrame(f); }; requestAnimationFrame(f);
}
