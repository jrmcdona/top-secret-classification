// Records a voice, shows it, and turns it into words. It uses whatever the browser allows:
// the sound (microphone), the words (Claude's dictation, or the browser's own speech service), or both.
// The recording stays in this browser. Nothing is sent until the person presses Send.
const MAX = 60, BARS = 128;
let dict = null; if (window.claude?.use) window.claude.use("dictation").then((d) => dict = d).catch(() => {});
const Speech = window.claude?.use ? null : window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s) % 60).padStart(2, "0")}`;
export const shrink = (a, n = BARS) => { if (!a.length) return []; const top = Math.max(.08, ...a); return Array.from({ length: n }, (_, i) => Math.max(...a.slice(Math.floor(i * a.length / n), Math.max(Math.floor(i * a.length / n) + 1, Math.floor((i + 1) * a.length / n)))) / top); };
export function bars(c, peaks, upTo = 1, color = "#ff4a3f") { const g = c.getContext("2d"), n = peaks.length || BARS, w = c.width / n; g.clearRect(0, 0, c.width, c.height); for (let i = 0; i < n; i++) { const h = Math.max(3, (peaks[i] ?? 0) * c.height * .9); g.fillStyle = i / n < upTo ? color : "#33585f"; g.fillRect(i * w, (c.height - h) / 2, Math.max(1, w * .6), h); } }

/** Puts a recorder into "host". on: { start, stop } */
export function recorder(host, on = {}) {
  host.innerHTML = `<div class="rec"><div class="rtop"><button type="button" class="rb" aria-pressed="false"><i></i><span>Record</span></button><b class="rt">0:00</b><canvas width="640" height="90" aria-hidden="true"></canvas></div>
    <p class="rs" role="status">Press Record and speak. Up to one minute.</p><label>What was said <small class="demo">You can correct it</small><small class="onlive">A rough draft from your browser. The Transcriber listens to the sound and writes the accurate version</small><textarea class="rw" maxlength="600"></textarea></label><div class="rp" hidden><button type="button" class="pl">Play it back</button><button type="button" class="ag">Start over</button></div></div>`;
  const q = (s) => host.querySelector(s), btn = q(".rb"), cv = q("canvas"), words = q(".rw"), state = q(".rs");
  let live = false, stream = null, tape = null, chunks = [], blob = null, level = [], peaks = [], t0 = 0, len = 0, timer = 0, ctx = null, sr = null, fixed = "", heard = false, player = null, run = 0, done = null;
  bars(cv, []);
  const show = (part = "") => { words.value = (fixed + (part ? (fixed ? " " : "") + part : "")).slice(0, 600); }, add = (t) => { t = (t ?? "").trim(); if (t) { heard = true; fixed = (fixed ? fixed + " " : "") + t; } show(); };
  let wired = false; const wire = () => { if (wired || !dict) return; wired = true; dict.onPartial(({ text }) => { if (live) { heard ||= !!text; show(text); } }); dict.onFinal(({ text }) => { if (live || done) add(text); }); };
  async function start() {
    const me = ++run; live = true; blob = null; chunks = []; level = []; peaks = []; fixed = ""; heard = false; show(); player?.pause(); on.start?.();
    btn.setAttribute("aria-pressed", "true"); btn.lastChild.textContent = "Stop"; q(".rp").hidden = true; state.textContent = "Waiting for the microphone"; q(".rt").textContent = "0:00";
    // Both have to be asked for straight from the click
    let toWords = null; wire(); if (dict) toWords = dict.start().then(() => true, (e) => { if (e?.code === "not_granted") dict = null; return false; });
    else if (Speech) toWords = new Promise((ok) => { sr = new Speech(); sr.continuous = true; sr.interimResults = true; sr.lang = navigator.language || "en-US"; sr.onstart = () => ok(true); sr.onerror = () => ok(false); sr.onresult = (e) => { let part = ""; for (let i = e.resultIndex; i < e.results.length; i++) e.results[i].isFinal ? add(e.results[i][0].transcript) : part += e.results[i][0].transcript; if (part) { heard = true; show(part); } }; sr.onend = () => { if (live && me === run) try { sr.start(); } catch {} else done?.(); }; try { sr.start(); } catch { ok(false); } });
    const toSound = navigator.mediaDevices?.getUserMedia ? navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then((s) => s, () => null) : Promise.resolve(null);
    // A speech service that never answers must not hold up the sound
    const snd = await toSound, wrd = await Promise.race([toWords ?? false, new Promise((ok) => setTimeout(ok, snd ? 1500 : 8000, false))]);
    if (me !== run || !live) { snd?.getTracks().forEach((t) => t.stop()); return; }
    stream = snd; if (!snd && !wrd) { live = false; idle(); state.textContent = "This app doesn’t allow the microphone here. Type what you would say, or open the page in Chrome."; on.stop?.(); words.focus({ preventScroll: true }); return; }
    if (snd) { ctx = new AudioContext(); const an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(snd).connect(an); const d = new Uint8Array(1024); tape = window.MediaRecorder ? new MediaRecorder(snd) : null; if (tape) { tape.ondataavailable = (e) => e.data.size && chunks.push(e.data); tape.start(250); } an.probe = () => { an.getByteTimeDomainData(d); let m = 0; for (const x of d) m = Math.max(m, Math.abs(x - 128) / 128); return m; }; stream.an = an; }
    t0 = performance.now(); state.textContent = snd && wrd ? "Recording. Speak now." : snd ? (on.live?.() ? "Recording. The transcriber will turn it into words." : "Recording the sound. This browser can’t turn it into words, so type them below.") : "Listening. This app gives the page your words, but not the sound.";
    timer = setInterval(() => { len = (performance.now() - t0) / 1000; q(".rt").textContent = clock(len); level.push(stream?.an ? stream.an.probe() : 0); const last = level.slice(-BARS); bars(cv, [...Array(BARS - last.length).fill(0), ...last.map((v) => Math.min(1, v * 2.2))]); if (len >= MAX) stop(); }, 80);
  }
  const idle = () => { btn.setAttribute("aria-pressed", "false"); btn.lastChild.textContent = "Record"; };
  async function stop() {
    if (!live) return; const got = t0 > 0; live = false; clearInterval(timer); idle(); state.textContent = "Finishing"; peaks = stream ? shrink(level) : [];
    const tail = new Promise((ok) => { done = ok; setTimeout(ok, 1500); }); if (dict && wired) await Promise.race([dict.stop().catch(() => {}), tail]); else if (sr) { try { sr.stop(); } catch {} await tail; } done = null; sr = null;
    if (tape && tape.state !== "inactive") await new Promise((ok) => { tape.onstop = ok; tape.stop(); setTimeout(ok, 1000); }); if (chunks.length) blob = new Blob(chunks, { type: tape?.mimeType || "audio/webm" }); tape = null; stream?.getTracks().forEach((t) => t.stop()); stream = null; ctx?.close(); ctx = null;
    if (peaks.length) bars(cv, peaks); q(".rp").hidden = !got; q(".pl").hidden = !blob; state.textContent = !got ? "Press Record and speak." : heard || words.value.trim() ? "Got it. Check the words, then send it." : blob ? on.live?.() ? "The sound is ready to send. The transcriber will turn it into words." : "The sound is saved, but no words came through. Type what was said." : "Nothing was heard. Try again, or type it."; t0 = 0; on.stop?.();
  }
  btn.onclick = () => live ? stop() : start();
  q(".pl").onclick = () => { if (!blob) return; if (player && !player.paused) { player.pause(); q(".pl").textContent = "Play it back"; return; } player = new Audio(URL.createObjectURL(blob)); q(".pl").textContent = "Stop"; player.ontimeupdate = () => bars(cv, peaks, Math.min(1, player.currentTime / (len || 1))); player.onended = () => { q(".pl").textContent = "Play it back"; bars(cv, peaks); }; player.play().catch(() => { q(".pl").textContent = "Play it back"; }); };
  const reset = () => { run++; if (live) { live = false; clearInterval(timer); dict?.stop?.().catch(() => {}); try { sr?.stop(); } catch {} stream?.getTracks().forEach((t) => t.stop()); stream = null; ctx?.close(); ctx = null; on.stop?.(); } player?.pause(); blob = null; peaks = []; len = 0; fixed = ""; words.value = ""; idle(); bars(cv, []); q(".rt").textContent = "0:00"; q(".rp").hidden = true; q(".pl").textContent = "Play it back"; state.textContent = "Press Record and speak. Up to one minute."; };
  q(".ag").onclick = reset;
  return { reset, stop, busy: () => live, say: (t) => { state.textContent = t; }, result: () => ({ text: words.value.trim(), audio: blob, seconds: len ? Math.round(len * 10) / 10 : null, peaks }) };
}
