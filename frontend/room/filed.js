// How a tip ends when nobody is arrested: a case folder on the wall, a stamp, and then it goes to whoever has it now.
// It says only what really happened. Who was told comes from the messages, never from a guess.
const HERE = ["local", "host"];

/** told: the ids of who was sent something.   waits: a person has to decide first.   copy: the same tip was here before
 *  Returns { kind, title, stamp, to }.   to: the place on the wall that the folder goes to */
export function outcome({ told, waits, copy }, nameOf) {
  if (waits) return { kind: "desk", title: "Waiting for Local Authorities", stamp: "Waiting", to: "officer" };
  if (!told.length) return { kind: "kept", title: copy ? "Kept on file. It came in before" : "Kept on file", stamp: "On file", to: null };
  const near = told.find((k) => HERE.includes(k));
  return { kind: "filed", title: near ? "Filed with local authorities" : `Filed with ${told.map(nameOf).join(" and ").replace(/ and (?=.* and )/g, ", ")}`, stamp: "Filed", to: near ?? told[0] };
}

/** e: from outcome().   d: { name, picture, place, rows: [[what, words]] }   x: { $, esc, tick, tone, spot(k) }. Resolves when the folder is gone */
export async function file(e, d, x) {
  const { $, esc, tick } = x, box = $("filed"), me = (box.dataset.n = String(1 + +(box.dataset.n || 0))), mine = () => box.dataset.n === me && !box.hidden;
  box.className = e.kind; box.style.transform = ""; box.innerHTML = `<i class="tab">${esc(d.place || "Case file")}</i><div>${d.picture ? `<img src="${esc(d.picture)}" alt="">` : '<b class="none">No match</b>'}<section><h2>${esc(e.title)}</h2><h3>${esc(d.name || "Nobody we know")}</h3><dl>${d.rows.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("")}</dl></section></div><strong>${esc(e.stamp)}</strong>`;
  box.hidden = false; box.onclick = () => { box.hidden = true; }; void box.offsetWidth; box.classList.add("in"); x.tone(140, .25, .12); await tick(1500); if (!mine()) return;
  box.classList.add("hit"); x.tone(70, .35, .5, "square"); await tick(3300); if (!mine()) return;
  const at = e.to && x.spot(e.to), w = box.parentElement; if (at) box.style.transform = `translate(-50%,-50%) translate(${at[0] - w.clientWidth / 2}px,${at[1] - w.clientHeight / 2}px) scale(.04) rotate(4deg)`;
  box.classList.add("go"); x.tone(260, .3, .1); await tick(850); if (mine()) box.hidden = true;
}
