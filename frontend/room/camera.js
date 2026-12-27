// The camera check: a night feed near the address, boxes that jump from face to face, and one that locks on.
// The feed is drawn here, for show. The result is real: the agent Face Match compared the known good photo with a still, and gave the score and the reason.
// In the demo no model runs, and the result is part of the script. Every face is one of our own 3D renders. No camera and no photo of anyone real is ever used.
const W = 384, H = 216, STRONG = 80, load = (src) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });

/** c: { near, count, camera, score, why, known, still } from the item. The last three are missing when nobody was seen. scripted: from the demo.   p: the person, one of the twenty.   x: { $, esc, tick, tone, voice, calm, ids }. Resolves when it is off the screen */
export async function cctv(c, p, x) {
  const { $, esc, tick } = x, box = $("cctv"), hit = c.score !== null, strong = hit && c.score >= STRONG, others = x.ids.filter((i) => i !== p.id), pick = (n) => others[(p.id * 7 + n * 5) % others.length];
  // In each feed five people walk by. In the one that matched, the second from the right is the one who counts. A weak match is somebody else
  const crowd = (cam) => [0, 1, 2, 3, 4].map((k) => hit && cam === c.camera && k === 3 ? (strong ? p.id : pick(40)) : pick(cam * 5 + k)), cams = Array.from({ length: c.count }, (_, i) => i + 1), order = hit ? [...cams.filter((n) => n !== c.camera).slice(0, 2), c.camera] : cams.slice(0, 3);
  const need = [...new Set(order.flatMap(crowd))], pics = new Map(await Promise.all(need.map(async (i) => [i, await load(`assets/${i}.jpg`)]))), two = hit ? Promise.all([c.known ?? `assets/${p.id}.jpg`, c.still].map(async (u) => u && (await load(u)) ? u : null)) : null;
  box.className = ""; box.innerHTML = `<header><b>Cameras near ${esc(c.near)}</b><span id="cvn"></span></header><div><canvas id="cvf" width="${W}" height="${H}" aria-hidden="true"></canvas><section><img src="assets/${p.id}.jpg" alt="${esc(p.n)}, a 3D render"><p>${esc(p.n)}</p><output id="cvs">0%</output></section></div><footer id="cvt" role="status">Looking for a face</footer>`;
  box.hidden = false; let over = false, snap = null, raf = 0, cam = order[0], box5 = 0, lock = 0, t0 = performance.now(); box.onclick = () => { over = true; };
  const g = $("cvf").getContext("2d"), spot = (k, now) => { const s = 40 + (k * 17) % 13, walk = x.calm ? 0 : Math.sin(now / 1900 + k * 2.1) * 9; return [22 + k * 70 + walk, 62 + (k * 23) % 30, s]; };
  /** A coat: shoulders under the head, down past the edge of the picture, with a little light on one side */
  const coat = (m, y, s, k) => { const w = s * (.92 + (k % 3) * .07), l = g.createLinearGradient(m - w, 0, m + w, 0); l.addColorStop(0, "#2c3835"); l.addColorStop(.3, "#101615"); l.addColorStop(1, "#060909"); g.fillStyle = l; g.beginPath(); g.moveTo(m - s * .2, y - s * .22); g.lineTo(m + s * .2, y - s * .22); g.quadraticCurveTo(m + s * .28, y + s * .1, m + w * .74, y + s * .24); g.quadraticCurveTo(m + w, y + s * .36, m + w * 1.02, y + s); g.lineTo(m + w * 1.12, H); g.lineTo(m - w * 1.12, H); g.lineTo(m - w * 1.02, y + s); g.quadraticCurveTo(m - w, y + s * .36, m - w * .74, y + s * .24); g.quadraticCurveTo(m - s * .28, y + s * .1, m - s * .2, y - s * .22); g.fill(); g.strokeStyle = "#0008"; g.lineWidth = 1; g.beginPath(); g.moveTo(m, y + s * .1); g.lineTo(m + 1, H); g.stroke(); };
  const frame = (now) => {
    if (over) return; g.globalCompositeOperation = "source-over"; g.filter = "none"; const sky = g.createLinearGradient(0, 0, 0, H); sky.addColorStop(0, "#0b1110"); sky.addColorStop(.62, "#1b2624"); sky.addColorStop(1, "#070a0a"); g.fillStyle = sky; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 6; i++) { const lx = ((i * 83 + cam * 47) % W), r = 34 + (i * 13) % 26, l = g.createRadialGradient(lx, 26 + (i * 19) % 34, 0, lx, 26 + (i * 19) % 34, r); l.addColorStop(0, "#d9e6dc66"); l.addColorStop(1, "#d9e6dc00"); g.fillStyle = l; g.fillRect(0, 0, W, 110); }
    g.fillStyle = "#0009"; for (let i = 0; i < 5; i++) g.fillRect((i * 97 + cam * 31) % W, 40, 26 + i * 6, 74);
    crowd(cam).forEach((id, k) => { const [a, b, s] = spot(k, now), im = pics.get(id); coat(a + s / 2, b + s * 1.02, s, k); if (!im) return; g.save(); g.filter = "grayscale(1) brightness(1.5) contrast(1.15)"; g.globalCompositeOperation = "lighten"; g.beginPath(); g.ellipse(a + s / 2, b + s * .6, s * .48, s * .66, 0, 0, 7); g.clip(); g.drawImage(im, im.width * .14, im.height * .06, im.width * .72, im.height * .74, a, b, s, s * 1.2); g.restore(); });
    if (!x.calm) { g.strokeStyle = "#dfe9e42e"; g.lineWidth = 1; g.beginPath(); for (let i = 0; i < 80; i++) { const rx = (i * 61 + now * .11) % W, ry = (i * 97 + now * .55) % H; g.moveTo(rx, ry); g.lineTo(rx - 1.5, ry + 9); } g.stroke(); for (let i = 0; i < 420; i++) { g.fillStyle = Math.random() < .5 ? "#ffffff1c" : "#00000033"; g.fillRect(Math.random() * W, Math.random() * H, 1.6, 1.2); } const y = now / 14 % (H + 40) - 20; g.fillStyle = "#cfe6dd12"; g.fillRect(0, y, W, 16); }
    g.fillStyle = "#0000002e"; for (let y = 0; y < H; y += 3) g.fillRect(0, y, W, 1);
    const k = lock ? 3 : box5, [a, b, s] = spot(k, now), m = lock ? 5 : 2; g.strokeStyle = lock ? (strong ? "#ff3b30" : "#e8c46a") : "#9fe8f2"; g.lineWidth = lock ? 2 : 1.2; const q = 9, l = a - m, t = b - m, r = a + s + m, d = b + s * 1.2 + m; g.beginPath(); for (const [u, v, i, j] of [[l, t, 1, 1], [r, t, -1, 1], [l, d, 1, -1], [r, d, -1, -1]]) { g.moveTo(u + q * i, v); g.lineTo(u, v); g.lineTo(u, v + q * j); } g.stroke();
    g.fillStyle = "#e9f2ec"; g.font = "10px monospace"; g.fillText(`CAM ${String(cam).padStart(2, "0")}  ${new Date().toLocaleTimeString("en-GB")}`, 8, 14); raf = requestAnimationFrame(frame);
  };
  raf = requestAnimationFrame(frame); void box.offsetWidth; box.classList.add("in"); x.tone(300, .1, .1);
  for (const n of order) {
    if (over) break; cam = n; $("cvn").textContent = `Camera ${n} of ${c.count}`; x.tone(190, .07, .12); const last = hit && n === c.camera;
    for (let k = 0; k < (last ? 4 : 5) && !over; k++) { box5 = k; if (last && k === 2 && !c.still) { const [a, b, s] = spot(3, performance.now()), t = document.createElement("canvas"); t.width = 300; t.height = 330; t.getContext("2d").drawImage($("cvf"), a - s * .3, b - s * .25, s * 1.6, s * 1.76, 0, 0, 300, 330); snap = t.toDataURL("image/jpeg", .9); } $("cvs").textContent = `${12 + (n * 13 + k * 17) % 26}%`; x.tone(760 + k * 40, .03, .05); await tick(hit ? 230 : 260); }
    if (last && !over) { lock = 1; box.classList.add(strong ? "hit" : "weak"); $("cvt").textContent = "Face found. Comparing it"; $("cvs").textContent = ""; x.tone(strong ? 1040 : 520, .16, .3); await tick(700); }
  }
  if (!over && !hit) { box.classList.add("none"); $("cvs").textContent = "None"; $("cvt").textContent = "No match"; for (let i = 0; i < 14 && !over; i++) await tick(100); }
  if (!over && hit) {   // the two pictures that were compared, side by side
    cancelAnimationFrame(raf); const [known, still] = await two, pic = (u, t) => `<figure>${u ? `<img src="${esc(u)}" alt="">` : "<span>The picture didn’t load</span>"}<figcaption>${t}</figcaption></figure>`;
    box.classList.add("pair"); box.querySelector("div").innerHTML = pic(known, "Known good photo") + pic(still ?? snap, "Camera still");
    $("cvt").insertAdjacentHTML("beforebegin", `<div class="why"><output id="cvs">0%</output><p>${esc(c.why ?? "")}</p>${c.scripted ? "<small>Scripted for the demo. No model compared these pictures</small>" : ""}</div>`); $("cvn").textContent = `Camera ${c.camera} of ${c.count}`; $("cvt").textContent = "Face Match";
    for (let v = 0; v < c.score && !over; v += 6) { box.querySelector(".why output").textContent = `${v}%`; await tick(55); }
    if (!over) { box.querySelector(".why output").textContent = `${c.score}%`; $("cvt").textContent = strong ? `${c.score}% match` : `${c.score}% match. Too weak to count`; if (strong) { x.tone(88, .5, .4, "sawtooth"); x.voice(`Face match. ${p.n}. ${c.score} percent`); } }
    for (let i = 0; i < 46 && !over; i++) await tick(100);
  }
  over = true; cancelAnimationFrame(raf); box.classList.remove("in"); await tick(260); box.hidden = true; box.innerHTML = "";
}
