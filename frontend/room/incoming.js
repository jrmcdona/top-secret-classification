// Carries tips from the website to the control center, in this browser. The sound goes with them.
// Later, POST /api/items does this for everyone. Until then, no one else receives anything.
const open = () => new Promise((ok, no) => { const r = indexedDB.open("dragnet", 1); r.onupgradeneeded = () => r.result.createObjectStore("incoming", { autoIncrement: true }); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const wire = "BroadcastChannel" in window ? new BroadcastChannel("dragnet-incoming") : null; let memory = [];
const store = async (mode, f) => { const db = await open(); try { return await new Promise((ok, no) => { const t = db.transaction("incoming", mode), out = f(t.objectStore("incoming")); t.oncomplete = () => ok(out?.v); t.onerror = () => no(t.error); }); } finally { db.close(); } };
/** s: { text, from, audio, seconds, peaks, tip } */
export async function push(s) { try { await store("readwrite", (o) => { o.add({ ...s, at: Date.now() }); }); } catch { memory.push(s); } wire?.postMessage("new"); }
export async function take() { try { const got = await store("readwrite", (o) => { const out = {}; o.openCursor().onsuccess = (e) => { const c = e.target.result; if (c && !out.v) { out.v = c.value; c.delete(); } }; return out; }); if (got) return got; } catch {} return memory.shift() ?? null; }
export async function waiting() { try { return memory.length + (await store("readonly", (o) => { const out = {}; o.count().onsuccess = (e) => { out.v = e.target.result; }; return out; })); } catch { return memory.length; } }
export const listen = (f) => { if (wire) wire.onmessage = f; };
/** Takes out the sound that belongs to one item of the back end, if it was recorded in this browser */
export async function pull(id) { const i = memory.findIndex((s) => s.item === id); if (i >= 0) return memory.splice(i, 1)[0]; try { return await store("readwrite", (o) => { const out = { v: null }; o.openCursor().onsuccess = (e) => { const c = e.target.result; if (!c) return; if (c.value.item === id) { out.v = c.value; c.delete(); } else c.continue(); }; return out; }); } catch { return null; } }
