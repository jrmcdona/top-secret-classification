// Keeps the sound of a recording sent from this browser, until its item shows up in the room.
const open = () => new Promise((ok, no) => { const r = indexedDB.open("dragnet", 1); r.onupgradeneeded = () => r.result.createObjectStore("incoming", { autoIncrement: true }); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
let memory = [];
const store = async (mode, f) => { const db = await open(); try { return await new Promise((ok, no) => { const t = db.transaction("incoming", mode), out = f(t.objectStore("incoming")); t.oncomplete = () => ok(out?.v); t.onerror = () => no(t.error); }); } finally { db.close(); } };
/** s: { item, audio, seconds, peaks } */
export async function push(s) { try { await store("readwrite", (o) => { o.add({ ...s, at: Date.now() }); }); } catch { memory.push(s); } }
/** Takes out the sound that belongs to one item of the back end, if it was recorded in this browser */
export async function pull(id) { const i = memory.findIndex((s) => s.item === id); if (i >= 0) return memory.splice(i, 1)[0]; try { return await store("readwrite", (o) => { const out = { v: null }; o.openCursor().onsuccess = (e) => { const c = e.target.result; if (!c) return; if (c.value.item === id) { out.v = c.value; c.delete(); } else c.continue(); }; return out; }); } catch { return null; } }
