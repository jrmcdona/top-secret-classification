// The only file that talks to the back end. The calls are described in contracts/API.md.
const BASE = (window.DRAGNET_API ?? "").replace(/\/+$/, ""), LOCAL = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/;
/** Is there a back end? Never over plain http, except on this machine: what people send would travel in the open. */
export const on = /^https:\/\//.test(BASE) || LOCAL.test(BASE);
export class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }
const SAYS = { 0: "The back end didn’t answer", 404: "It isn’t there", 409: "That was already done", 413: "It is too long to send", 415: "The server can’t read that recording", 422: "The back end didn’t accept it", 429: "Too many at once. Try again in a minute", 503: "The database can’t be reached. Try again" };

async function call(path, { method = "GET", body, form, blob = false, ms = 12000 } = {}) {
  const headers = {}; if (body) headers["content-type"] = "application/json";
  let r; try { r = await fetch(BASE + path, { method, headers, body: form ?? (body && JSON.stringify(body)), signal: AbortSignal.timeout(ms), credentials: "omit" }); } catch { throw new ApiError(0, SAYS[0]); }
  if (!r.ok) throw new ApiError(r.status, SAYS[r.status] ?? "The back end had a problem"); return r.status === 204 ? null : blob ? r.blob() : r.json();
}
const id = encodeURIComponent;
export const awake = (ms = 30000) => call("/healthz", { ms }).then(() => true, () => false);   // it may be asleep, and take a while
export const addItem = (item) => call("/api/items", { method: "POST", body: item, ms: 30000 }).then((r) => r.id);
export const getItem = (i) => call(`/api/items/${id(i)}`);
/** What the tipper texts back */
export const reply = (i, text) => call(`/api/items/${id(i)}/replies`, { method: "POST", body: { text } });
/** A voice: the sound itself, and the words the browser heard, if any. The server makes its own transcript */
export function addRecording({ audio, draft, caseHint, contact, followUp }) {
  const form = new FormData(), type = audio.type || "audio/webm"; form.append("file", audio, `tip.${type.includes("mp4") ? "mp4" : type.includes("ogg") ? "ogg" : "webm"}`);
  for (const [k, v] of Object.entries({ draft: draft?.slice(0, 600), caseHint, contact, followUp })) if (v) form.append(k, v); return call("/api/recordings", { method: "POST", form, ms: 60000 }).then((r) => r.id);
}
export const getAudio = (i) => call(`/api/items/${id(i)}/audio`, { blob: true, ms: 60000 });
export const getCase = (code) => call(`/api/cases/${id(code)}`);
export const cases = () => call("/api/cases", { ms: 30000 });
export const releases = () => call("/api/releases");
export const decide = (r, approve) => call(`/api/releases/${id(r)}`, { method: "POST", body: { approve } });
/** What an agent could not finish. decision: again, go_on or file */
export const reviews = () => call("/api/reviews");
export const review = (i, decision, why) => call(`/api/reviews/${id(i)}`, { method: "POST", body: { decision, ...(why && { why }) } });
export const openSubject = (itemId, look) => call("/api/subjects", { method: "POST", body: { itemId, look } });
export const arrest = (caseId) => call("/api/arrests", { method: "POST", body: { caseId } });
/** What has happened since the last reset, and the number to go on from */
export const history = () => call("/api/hops", { ms: 30000 });
/** Makes everything so far inactive. Nothing is deleted. The route that does delete is left out of the pages on purpose */
export const reset = () => call("/api/reset", { method: "POST", ms: 60000 });

/** What the back end writes in its logs, newest first. The reason comes along when they can't be read */
export async function logs() {
  let r; try { r = await fetch(`${BASE}/api/logs`, { signal: AbortSignal.timeout(30000), credentials: "omit", cache: "no-store" }); } catch { throw new ApiError(0, SAYS[0]); }
  const body = await r.json().catch(() => ({})); if (!r.ok) throw new ApiError(r.status, r.status === 503 && typeof body.detail === "string" ? body.detail : r.status === 404 ? "This back end doesn’t have the logs yet" : "The logs can’t be read right now"); return body.logs;
}

/** Live hops. Goes on where it was after a break, so none is missed. A fetch, because EventSource gives up for good after an error. */
export function events(hop, state, from = null) {
  let last = from, stop = null, over = false;
  (async () => {
    while (!over) {
      stop = new AbortController(); let quiet = 0; const alive = () => { clearTimeout(quiet); quiet = setTimeout(() => stop.abort(), 40000); };   // the server says something every 15 seconds
      try {
        alive(); const r = await fetch(`${BASE}/api/events`, { headers: last === null ? {} : { "last-event-id": last }, signal: stop.signal, cache: "no-store", credentials: "omit" }); if (!r.ok) throw r.status; state(true);
        const read = r.body.pipeThrough(new TextDecoderStream()).getReader(); let buf = "";
        for (;;) { const { value, done } = await read.read(); if (done) break; alive(); buf += value.replaceAll("\r", ""); let i; while ((i = buf.indexOf("\n\n")) >= 0) { const m = {}; for (const l of buf.slice(0, i).split("\n")) { const k = l.indexOf(":"); if (k > 0) m[l.slice(0, k)] = l.slice(k + 1).trimStart(); } buf = buf.slice(i + 2); if (m.id) last = m.id; if (m.event === "hop") try { hop(JSON.parse(m.data)); } catch { /* one bad message is not worth the line */ } } }
      } catch { /* try again below */ }
      clearTimeout(quiet); if (over) break; state(false); await new Promise((r) => setTimeout(r, 2500));
    }
  })();
  return () => { over = true; stop?.abort(); };
}
