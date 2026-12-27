// The FBI arrests one of the twenty in a hotel room. The room sees it first, on the field team's camera.
// Then the world finds out, as breaking news.
// At home it is the FBI. Abroad it is the police of that country, with the FBI beside them.
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`), KEY = "dragnet-caught";
export const caught = () => { try { return new Set(JSON.parse(localStorage.getItem(KEY)) ?? []); } catch { return mem; } };
/** The demo only: everyone is at large again */
export const loose = () => { mem.clear(); try { localStorage.removeItem(KEY); } catch {} };
const mem = new Set(), save = (s) => { for (const x of s) mem.add(x); try { localStorage.setItem(KEY, JSON.stringify([...s])); } catch {} };
const HOTEL = ["Hotel Marlowe", "The Saint Clair", "Hotel Meridian", "The Alder House", "Hotel Corvane", "The Night Palms", "Hotel Belgrave", "The Lantern Inn"];
const WORDS = { 0: "zero", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty" };
const LAST = { 1: "He had paid for one more night.", 2: "Three laptops were still open on the bed.", 3: "The suitcase was full of other people’s money.", 4: "A painting was hanging where the mirror should be.", 5: "She asked how they knew the room number.", 6: "The room smelled of gasoline.", 7: "She was humming when they came in.", 8: "He asked for his boat.", 9: "The ink on her hands was still wet.", 10: "It was a Tuesday.", 11: "She said nothing at all.", 12: "He offered the agents something for their nerves.", 13: "The truck was still running outside.", 14: "The donation box was on the nightstand.", 15: "A letter lay on the desk, half written.", 16: "She folded her cards first.", 17: "He was alone. They checked twice.", 18: "She gave them four different names.", 19: "Something moved inside the suitcase.", 20: "The briefcase was empty." };

/** tools: { speak, hush, tone, now, sound } */
export function broadcast(p, tools) {
  const box = document.getElementById("news"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches, hotel = HOTEL[p.id % HOTEL.length], room = 200 + (p.id * 37) % 90, town = p.city.split(",")[0], home = /, [A-Z]{2}$/.test(p.city), set = new Set(tools.custody ?? caught()); set.add(p.id); const left = 20 - set.size, count = WORDS[left], cap = count[0].toUpperCase() + count.slice(1);
  const shots = [
    { img: "corridor", ms: 6400, mode: "ops", head: home ? "Team in position" : "FBI and local police in position", sub: `${hotel}, ${p.city}. Second floor`, say: `Flash. ${home ? "F B I team" : "Local police and the F B I"} in position. ${town}. Second floor.`, cls: "in" },
    { img: "door", ms: 5000, mode: "ops", head: `Going in. Room ${room}`, sub: "Hands. Let me see your hands", say: "Go, go, go! Let me see your hands!", cls: "hit" },
    { img: "face", ms: 7400, mode: "ops", head: "Subject in custody", sub: `${p.n}. Number ${p.id} of the twenty`, say: `Subject in custody. ${p.n}. Number ${p.id}.`, cls: "face" },
    { img: "walk", ms: 9500, mode: "tv", head: `${p.n} arrested`, sub: LAST[p.id], say: `Breaking news. ${p.n} has been arrested in a ${town} hotel. ${left ? `${cap} ${left === 1 ? "is" : "are"} still at large.` : "No one is left on the list."}`, cls: "out" },
  ];
  box.innerHTML = `<div id="reel">${shots.map((s, i) => `<div class="shot ${s.cls}" data-i="${i}"><img alt="" src="assets/${{ face: p.id, walk: `walk-${p.id}` }[s.img] ?? `news-${s.img}`}.jpg"></div>`).join("")}<i id="siren"></i><canvas id="nrain" aria-hidden="true"></canvas></div>
    <p id="live"><b></b> <span id="nt"></span></p><p id="cam"><span>${home ? "Field team 2" : "Joint team"}, helmet camera</span><span>${esc(town)}</span><span>${esc(hotel)}, room ${room}</span></p><div id="third" aria-live="assertive"><strong></strong><span></span></div>
    <div id="tick"><b>Night Desk</b><p><span>${[`${p.n} arrested in ${town}`, `Reward of up to ${"$" + p.reward.toLocaleString("en-US")} under review`, left ? `${cap} of the twenty still at large` : "All twenty in custody", "This broadcast is part of a film simulation. No real person or event is shown"].map(esc).join(" &nbsp;•&nbsp; ")}</span></p></div><button id="nx">Close</button>`;
  box.hidden = false; box.className = calm ? "calm" : ""; const all = [...box.querySelectorAll(".shot")]; let over = false, timer, rain = 0;
  return new Promise((done) => {
    const end = (finished) => { if (over) return; over = true; clearTimeout(timer); cancelAnimationFrame(rain); tools.hush(); if (!tools.custody) save(set); box.classList.add("gone"); setTimeout(() => { box.hidden = true; box.innerHTML = ""; done({ finished, left }); }, calm ? 0 : 900); };
    document.getElementById("nx").onclick = () => end(false); box.onkeydown = (e) => e.key === "Escape" && end(false); document.getElementById("nx").focus({ preventScroll: true });
    const c = document.getElementById("nrain"), g = c.getContext("2d"); c.width = 960; c.height = 540; const D = Array.from({ length: 150 }, () => [Math.random() * 1000, Math.random() * 540, .4 + Math.random()]);
    const fall = () => { if (over) return; g.clearRect(0, 0, 960, 540); g.strokeStyle = "rgba(190,215,230,.34)"; for (const d of D) { d[1] += 17 * d[2]; d[0] -= 1.2 * d[2]; if (d[1] > 560) { d[1] = -30; d[0] = Math.random() * 1000; } g.lineWidth = .6 * d[2]; g.beginPath(); g.moveTo(d[0], d[1]); g.lineTo(d[0] - 1.6, d[1] + 24 * d[2]); g.stroke(); } rain = requestAnimationFrame(fall); };
    const go = (i) => {
      if (over) return; const s = shots[i]; if (!s) return end(true); all.forEach((e, k) => e.classList.toggle("on", k === i)); box.dataset.s = s.cls; box.dataset.m = s.mode; document.getElementById("live").firstChild.textContent = s.mode === "tv" ? "Breaking news" : "Flash"; document.getElementById("nt").textContent = `${tools.now()}${s.mode === "tv" ? "" : " Central. Live from the field"}`;
      const [h, u] = document.getElementById("third").children; h.textContent = s.head; u.textContent = s.sub; const t = document.getElementById("third"); t.classList.remove("up"); void t.offsetWidth; t.classList.add("up");
      if (s.cls === "in") { tools.tone(98, 1.6, .4, "sawtooth"); tools.tone(147, 1.6, .25, "sawtooth"); } if (s.cls === "hit") { tools.tone(46, 1.1, .8, "square"); tools.tone(61, .5, .5, "sawtooth"); } if (s.cls === "out" && !calm) fall();
      setTimeout(() => over || tools.speak(s.say), s.cls === "hit" ? 900 : 500); timer = setTimeout(() => go(i + 1), s.ms);
    };
    Promise.all([...box.querySelectorAll("img")].map((m) => m.decode().catch(() => {}))).then(() => go(0));
  });
}
