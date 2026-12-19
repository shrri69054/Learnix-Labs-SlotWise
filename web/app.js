const PALETTE = ["#cfe8ff", "#ffe2c2", "#d9f2d0", "#f5d0ef", "#fff3b0", "#d6d4ff", "#ffd0d0", "#c9f1ee", "#e8dcc8", "#e0e0e0", "#ffd9ec", "#d4f5b5"];
const colorOf = (name) => PALETTE[[...name].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length];
const overlaps = (o, d, p, L) => o.day === d && o.start <= p + L - 1 && p <= o.start + o.len - 1;

// Every hard rule, checked for session s placed at (day d, first period p). Returns a list of problems.
function conflicts(S, meta, FAC, s, d, p) {
  const L = s.len, day = meta.days[d], msgs = [], others = S.filter((o) => o.id !== s.id);
  if (p < 1 || p + L - 1 > meta.periods) msgs.push("It does not fit inside the day.");
  const la = meta.lunch_after;
  if (L === 2 && la > 0 && la < meta.periods && p === la) msgs.push("A lab block cannot straddle the lunch break.");
  for (let q = p; q < p + L; q++)
    if (FAC[s.faculty].unavailable.some(([ud, uq]) => ud === d && uq === q)) msgs.push(`${s.faculty} is unavailable on ${day} P${q}.`);
  for (const o of others) {
    if (!overlaps(o, d, p, L)) continue;
    if (o.cls === s.cls) msgs.push(`${s.cls} already has ${o.course} then.`);
    if (o.faculty === s.faculty) msgs.push(`${s.faculty} is already teaching ${o.course} (${o.cls}) then.`);
    if (o.room === s.room) msgs.push(`${s.room} is already used by ${o.course} (${o.cls}) then.`);
  }
  const load = others.filter((o) => o.faculty === s.faculty && o.day === d).reduce((a, o) => a + o.len, 0) + L;
  if (load > FAC[s.faculty].max) msgs.push(`${s.faculty} would teach ${load}h on ${day} (max ${FAC[s.faculty].max}).`);
  const same = others.filter((o) => o.course === s.course && o.cls === s.cls && o.day === d).length + 1;
  const cap = s.type === "theory" ? meta.max_theory_per_day : 1;
  if (same > cap) msgs.push(`${s.course} would have ${same} sessions on ${day} (max ${cap}).`);
  return [...new Set(msgs)];
}
function verifyAll(S, meta, FAC) {
  const all = [];
  for (const s of S) for (const m of conflicts(S, meta, FAC, s, s.day, s.start)) all.push(`${s.course} (${s.cls}): ${m}`);
  return all;
}
function gapsCount(S, classes) {
  let g = 0;
  for (const c of classes) for (let d = 0; d < 7; d++) {
    const used = new Set();
    S.filter((s) => s.cls === c && s.day === d).forEach((s) => { for (let q = s.start; q < s.start + s.len; q++) used.add(q); });
    if (used.size) g += Math.max(...used) - Math.min(...used) + 1 - used.size;
  }
  return g;
}
if (typeof module !== "undefined") module.exports = { conflicts, verifyAll, gapsCount };

if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  const el = (t, text, css) => { const e = document.createElement(t); if (text != null) e.textContent = text; if (css) e.style.cssText = css; return e; };
  let D, S, ORIG;
  const OTHER = { cls: ["faculty", "room"], faculty: ["cls", "room"], room: ["cls", "faculty"] };

  function names(by) { return by === "cls" ? D.classes : by === "faculty" ? Object.keys(D.faculty) : D.rooms; }

  function renderGrid() {
    const by = $("by").value, who = $("who").value, [a, b] = OTHER[by], m = D.meta, host = $("grid");
    const cell = {};
    S.filter((s) => s[by] === who).forEach((s) => { for (let k = 0; k < s.len; k++) cell[`${s.day}-${s.start + k}`] = { s, cont: k > 0 }; });
    const B = "border:1px solid #888;padding:6px;color:#1f2328;";
    const t = el("table"); t.style.cssText = "border-collapse:collapse;width:100%;font-size:13px";
    const h = el("tr"); h.append(el("th", "Period", B + "background:#eee"));
    m.days.forEach((d) => h.append(el("th", d, B + "background:#eee"))); t.append(h);
    for (let p = 1; p <= m.periods; p++) {
      const tr = el("tr"); tr.append(el("td", m.labels[p - 1], B + "background:#f6f6f6;white-space:nowrap"));
      for (let d = 0; d < m.days.length; d++) {
        const c = cell[`${d}-${p}`], td = el("td", null, B + `background:${c ? colorOf(c.s.course) : "#fff"}`);
        if (c) {
          if (c.cont) { const i = el("i", c.s.course + " (cont.)"); td.append(i); }
          else { td.append(el("b", c.s.course), el("br"), document.createTextNode(c.s[a]), el("br"), document.createTextNode(c.s[b])); }
        }
        tr.append(td);
      }
      t.append(tr);
      if (p === m.lunch_after) { const lr = el("tr"), lc = el("td", "Lunch break", B + "background:#eee;text-align:center;padding:3px"); lc.colSpan = m.days.length + 1; lr.append(lc); t.append(lr); }
    }
    host.replaceChildren(t);
    const sel = $("sess"), keep = sel.value;
    sel.replaceChildren();
    S.filter((s) => s[by] === who).sort((x, y) => x.day - y.day || x.start - y.start)
      .forEach((s) => sel.add(new Option(`${s.course} (${s.cls}) - ${m.days[s.day]} P${s.start}${s.len > 1 ? "-" + (s.start + s.len - 1) : ""}`, s.id)));
    if ([...sel.options].some((o) => o.value === keep)) sel.value = keep;
    syncMove();
  }

  function stats() {
    const v = verifyAll(S, D.meta, D.faculty);
    $("nSess").textContent = S.length; $("nGaps").textContent = gapsCount(S, D.classes);
    $("nViol").textContent = v.length; $("nViol").style.color = v.length ? "#d62f2f" : "#2e9e4f";
    $("status").textContent = D.stats.status;
  }

  function syncMove() {
    const s = S.find((x) => x.id === Number($("sess").value));
    if (!s) return;
    $("mday").value = s.day; $("mstart").value = s.start;
  }
  function currentMove() {
    const s = S.find((x) => x.id === Number($("sess").value));
    return { s, d: Number($("mday").value), p: Number($("mstart").value) };
  }
  function check(apply) {
    const { s, d, p } = currentMove(), out = $("moveout");
    if (!s) return;
    const msgs = conflicts(S, D.meta, D.faculty, s, d, p);
    out.replaceChildren();
    if (msgs.length) {
      out.className = "msg bad"; out.append(el("b", "Move blocked:"));
      const ul = el("ul"); msgs.forEach((m) => ul.append(el("li", m))); out.append(ul);
    } else {
      out.className = "msg good";
      if (apply) { s.day = d; s.start = p; out.textContent = "Moved. All rules still hold."; renderGrid(); stats(); }
      else out.textContent = "No conflicts: this move is allowed.";
    }
  }

  function setup() {
    $("by").addEventListener("change", () => { $("who").replaceChildren(); names($("by").value).forEach((n) => $("who").add(new Option(n, n))); renderGrid(); });
    $("who").addEventListener("change", renderGrid);
    $("sess").addEventListener("change", () => { syncMove(); $("moveout").replaceChildren(); });
    D.meta.days.forEach((d, i) => $("mday").add(new Option(d, i)));
    for (let p = 1; p <= D.meta.periods; p++) $("mstart").add(new Option("P" + p, p));
    $("btnCheck").addEventListener("click", () => check(false));
    $("btnApply").addEventListener("click", () => check(true));
    $("btnReset").addEventListener("click", () => { S = JSON.parse(JSON.stringify(ORIG)); $("moveout").replaceChildren(); renderGrid(); stats(); });
    names("cls").forEach((n) => $("who").add(new Option(n, n)));
    renderGrid(); stats();
  }

  fetch("schedule.json").then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then((j) => { D = j; S = JSON.parse(JSON.stringify(j.sessions)); ORIG = j.sessions; setup(); })
    .catch((e) => { $("fatal").hidden = false; $("fatal").textContent = "Could not load schedule.json (" + e.message + "). Open the site through Netlify or a local server, not by double-clicking index.html."; });
}
