/* Petits graphiques SVG sans dépendance.
   Chaque graphique se redessine à la largeur de son conteneur
   et s'accompagne d'une infobulle au survol et d'un tableau de données. */

(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const css = getComputedStyle(document.documentElement);
  const C = (name) => css.getPropertyValue(name).trim();
  const col = (v) => (typeof v === "string" && v.indexOf("var(") === 0 ? C(v.slice(4, -1)) : v);

  const fr = (x, d = 1) =>
    x == null || Number.isNaN(x) ? "nd" : x.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, str, attrs = {}) {
    const t = el("text", Object.assign({ x, y, fill: C("--ink-2") }, attrs), parent);
    t.textContent = str;
    return t;
  }

  /* Infobulle partagée */
  const tip = document.createElement("div");
  tip.className = "tooltip";
  tip.setAttribute("role", "status");
  document.addEventListener("DOMContentLoaded", () => document.body.appendChild(tip));
  function showTip(evt, html) {
    tip.innerHTML = html;
    tip.classList.add("on");
    const pad = 14;
    let x = evt.clientX + pad, y = evt.clientY + pad;
    const r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = evt.clientX - r.width - pad;
    if (y + r.height > window.innerHeight - 8) y = evt.clientY - r.height - pad;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  function hideTip() { tip.classList.remove("on"); }
  function bindTip(node, html) {
    node.addEventListener("mousemove", (e) => showTip(e, html));
    node.addEventListener("mouseleave", hideTip);
    node.setAttribute("tabindex", "0");
    node.addEventListener("focus", () => {
      const b = node.getBoundingClientRect();
      showTip({ clientX: b.left + b.width / 2, clientY: b.top }, html);
    });
    node.addEventListener("blur", hideTip);
  }

  /* Tableau de données, sous le graphique */
  function dataTable(host, columns, rows) {
    if (host.parentNode.querySelector("details.data")) return;
    const d = document.createElement("details");
    d.className = "data";
    const s = document.createElement("summary");
    s.textContent = "Voir les données";
    d.appendChild(s);
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    const t = document.createElement("table");
    const thead = t.createTHead().insertRow();
    columns.forEach((c) => {
      const th = document.createElement("th");
      th.textContent = c.label;
      if (c.num) th.className = "num";
      thead.appendChild(th);
    });
    const tb = t.createTBody();
    rows.forEach((r) => {
      const tr = tb.insertRow();
      columns.forEach((c) => {
        const td = tr.insertCell();
        td.textContent = c.get(r);
        if (c.num) td.className = "num";
      });
    });
    wrap.appendChild(t);
    d.appendChild(wrap);
    host.insertAdjacentElement("afterend", d);
  }

  /* Redessin à la largeur du conteneur */
  function responsive(host, draw) {
    let last = 0;
    const render = () => {
      const w = Math.round(host.clientWidth);
      if (!w || w === last) return;
      last = w;
      host.innerHTML = "";
      draw(w);
    };
    render();
    if ("ResizeObserver" in window) new ResizeObserver(render).observe(host);
    else window.addEventListener("resize", render);
  }

  function labelWidth(w, wanted) { return Math.min(wanted, Math.max(96, w * 0.34)); }

  /* ---------------------------------------------------------------
     1. Barres horizontales, une série
     rows : [{label, value, tip}]
  --------------------------------------------------------------- */
  function bars(host, rows, o = {}) {
    const max = o.max || Math.max(...rows.map((r) => r.value)) * 1.1;
    const fmt = o.fmt || ((v) => fr(v) + (o.unit || ""));
    responsive(host, (w) => {
      const lw = labelWidth(w, o.labelWidth || 160);
      const rowH = 34, top = 6, h = top + rows.length * rowH + 22;
      const right = 54;
      const x = (v) => lw + (v / max) * (w - lw - right);
      const svg = el("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.aria || "" }, host);
      const g = el("g", { class: "grid" }, svg);
      (o.ticks || []).forEach((t) => {
        el("line", { x1: x(t), x2: x(t), y1: top, y2: h - 20 }, g);
        text(svg, x(t), h - 4, (o.tickFmt || fmt)(t), { "text-anchor": "middle", fill: C("--muted"), "font-size": 11.5 });
      });
      rows.forEach((r, i) => {
        const y = top + i * rowH;
        const row = el("g", { class: "row" }, svg);
        el("rect", { class: "hit", x: 0, y, width: w, height: rowH }, row);
        text(row, lw - 12, y + rowH / 2 + 4, r.label, { "text-anchor": "end" });
        const bw = Math.max(2, x(r.value) - lw);
        el("rect", { x: lw, y: y + 8, width: bw, height: rowH - 16, rx: 3, fill: col(r.color || o.color) || C("--accent") }, row);
        text(row, lw + bw + 8, y + rowH / 2 + 4, fmt(r.value), { "font-weight": 600 });
        bindTip(row, r.tip || `<b>${r.label}</b><br>${fmt(r.value)}`);
      });
      el("line", { class: "baseline", x1: lw, x2: lw, y1: top, y2: top + rows.length * rowH }, svg);
    });
    if (o.table) dataTable(host, o.table, rows);
  }

  /* ---------------------------------------------------------------
     2. Barres horizontales groupées, deux séries
     rows : [{label, a, b, n}]
  --------------------------------------------------------------- */
  function bars2(host, rows, o) {
    const max = o.max;
    const fmt = o.fmt || ((v) => fr(v, 0));
    responsive(host, (w) => {
      const lw = labelWidth(w, o.labelWidth || 190);
      const rowH = 52, top = 4, h = top + rows.length * rowH + 24;
      const right = 44;
      const x0 = o.min || 0;
      const x = (v) => lw + ((v - x0) / (max - x0)) * (w - lw - right);
      const svg = el("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.aria || "" }, host);
      const g = el("g", { class: "grid" }, svg);
      (o.ticks || []).forEach((t) => {
        el("line", { x1: x(t), x2: x(t), y1: top, y2: h - 22 }, g);
        text(svg, x(t), h - 6, fmt(t), { "text-anchor": "middle", fill: C("--muted"), "font-size": 11.5 });
      });
      rows.forEach((r, i) => {
        const y = top + i * rowH;
        const row = el("g", { class: "row" }, svg);
        el("rect", { class: "hit", x: 0, y, width: w, height: rowH }, row);
        text(row, lw - 12, y + rowH / 2 + 1, r.label, { "text-anchor": "end" });
        if (r.n != null) text(row, lw - 12, y + rowH / 2 + 16, "n = " + r.n, { "text-anchor": "end", fill: C("--muted"), "font-size": 11.5 });
        [["a", C("--terra")], ["b", C("--accent")]].forEach(([k, col], j) => {
          const by = y + 7 + j * 20;
          const bw = Math.max(2, x(r[k]) - lw);
          el("rect", { x: lw, y: by, width: bw, height: 16, rx: 3, fill: col }, row);
          text(row, lw + bw + 6, by + 12.5, fmt(r[k]), { "font-size": 12 });
        });
        bindTip(row, `<b>${r.label}</b>${r.n != null ? " (n = " + r.n + ")" : ""}<br>${o.aName} : ${fmt(r.a)}<br>${o.bName} : ${fmt(r.b)}`);
      });
      el("line", { class: "baseline", x1: lw, x2: lw, y1: top, y2: top + rows.length * rowH }, svg);
    });
    if (o.table) dataTable(host, o.table, rows);
  }

  /* ---------------------------------------------------------------
     3. Haltères avant / après sur une échelle 0-100
     rows : [{label, a, b, n}]
  --------------------------------------------------------------- */
  function dumbbell(host, rows, o) {
    const fmt = (v) => fr(v) + " %";
    responsive(host, (w) => {
      const narrow = w < 560;
      const lw = narrow ? 8 : labelWidth(w, o.labelWidth || 190);
      const rowH = narrow ? 54 : 40, top = 6, h = top + rows.length * rowH + 26;
      const right = narrow ? 22 : 20;
      const x = (v) => lw + (v / 100) * (w - lw - right);
      const svg = el("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.aria || "" }, host);
      const g = el("g", { class: "grid" }, svg);
      [0, 25, 50, 75, 100].forEach((t) => {
        el("line", { x1: x(t), x2: x(t), y1: top, y2: h - 24 }, g);
        text(svg, x(t), h - 7, t + " %", { "text-anchor": "middle", fill: C("--muted"), "font-size": 11.5 });
      });
      (o.thresholds || []).forEach((t) => el("line", { class: "ref", x1: x(t), x2: x(t), y1: top, y2: h - 24 }, svg));
      rows.forEach((r, i) => {
        const y = top + i * rowH + rowH / 2 + (narrow ? 8 : 0);
        const row = el("g", { class: "row" + (r.dim ? " dim" : "") }, svg);
        el("rect", { class: "hit", x: 0, y: y - rowH / 2 - (narrow ? 8 : 0), width: w, height: rowH }, row);
        if (narrow) {
          text(row, 0, y - 15, r.label + (r.n != null ? "  (n = " + r.n + ")" : ""), { "font-weight": r.bold ? 600 : 400, "font-size": 12, class: "lbl" });
        } else {
          text(row, lw - 12, y + (r.n != null ? -1 : 4), r.label, { "text-anchor": "end", "font-weight": r.bold ? 600 : 400 });
          if (r.n != null) text(row, lw - 12, y + 13, "n = " + r.n, { "text-anchor": "end", fill: C("--muted"), "font-size": 11 });
        }
        el("line", { x1: x(Math.min(r.a, r.b)), x2: x(Math.max(r.a, r.b)), y1: y, y2: y, stroke: C("--rule-strong"), "stroke-width": 3, "stroke-linecap": "round" }, row);
        el("circle", { cx: x(r.a), cy: y, r: 6, fill: C("--terra"), stroke: C("--paper"), "stroke-width": 2 }, row);
        el("circle", { cx: x(r.b), cy: y, r: 6, fill: C("--accent"), stroke: C("--paper"), "stroke-width": 2 }, row);
        if (o.directLabels !== false) {
          const leftV = Math.min(r.a, r.b), rightV = Math.max(r.a, r.b);
          text(row, x(leftV) - 11, y + 4, fr(leftV, 0), { "text-anchor": "end", "font-size": 11.5, fill: C("--muted"), class: "lbl" });
          text(row, x(rightV) + 11, y + 4, fr(rightV, 0), { "font-size": 11.5, fill: C("--muted"), class: "lbl" });
        }
        const d = r.b - r.a;
        bindTip(row, `<b>${r.label}</b>${r.n != null ? " (n = " + r.n + ")" : ""}<br>${o.aName} : ${fmt(r.a)}<br>${o.bName} : ${fmt(r.b)}<br>Écart : ${d >= 0 ? "+" : ""}${fr(d)} points`);
      });
    });
    if (o.table) dataTable(host, o.table, rows);
  }

  /* ---------------------------------------------------------------
     4. Barres empilées à 100 %
     rows : [{label, parts: [v1, v2, v3]}], o.names, o.colors
  --------------------------------------------------------------- */
  function stack(host, rows, o) {
    responsive(host, (w) => {
      const narrow = w < 560;
      const lw = narrow ? 0 : labelWidth(w, o.labelWidth || 150);
      const rowH = narrow ? 62 : 46, top = 4, h = top + rows.length * rowH + 4;
      const right = 4;
      const svg = el("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.aria || "" }, host);
      rows.forEach((r, i) => {
        const y = top + i * rowH + (narrow ? 16 : 0);
        const total = r.parts.reduce((a, b) => a + b, 0);
        if (narrow) text(svg, 0, y + 2, r.label, { "font-size": 12 });
        else text(svg, lw - 12, y + rowH / 2 + 4, r.label, { "text-anchor": "end" });
        let cx = lw;
        const span = w - lw - right;
        r.parts.forEach((v, j) => {
          const pw = (v / total) * span;
          const seg = el("g", { class: "row" }, svg);
          el("rect", { x: cx + (j ? 1 : 0), y: y + 8, width: Math.max(0, pw - (j ? 2 : 0) - (j < r.parts.length - 1 ? 1 : 0)), height: 30, rx: 3, fill: col(o.colors[j]) }, seg);
          const pct = (100 * v) / total;
          if (pw > 40) text(seg, cx + pw / 2, y + 27, fr(pct, 0) + " %", { "text-anchor": "middle", "font-size": 12, "font-weight": 600, fill: o.textOn[j] });
          bindTip(seg, `<b>${r.label}</b><br>${o.names[j]} : ${v} structures sur ${total} (${fr(pct)} %)`);
          cx += pw;
        });
      });
    });
    if (o.table) dataTable(host, o.table, rows);
  }

  /* ---------------------------------------------------------------
     5. Diagramme en forêt (odds ratios, échelle logarithmique)
     rows : [{label, sub, or, lo, hi, or2, lo2, hi2, strong}]
  --------------------------------------------------------------- */
  function forest(host, rows, o) {
    const lmin = Math.log10(o.min), lmax = Math.log10(o.max);
    responsive(host, (w) => {
      const narrow = w < 600;
      const lw = narrow ? 10 : labelWidth(w, o.labelWidth || 250);
      const rowH = narrow ? 66 : 50, top = 8, h = top + rows.length * rowH + 30;
      const right = 16;
      const x = (v) => lw + ((Math.log10(Math.min(Math.max(v, o.min), o.max)) - lmin) / (lmax - lmin)) * (w - lw - right);
      const svg = el("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.aria || "" }, host);
      const g = el("g", { class: "grid" }, svg);
      o.ticks.forEach((t) => {
        el("line", { x1: x(t), x2: x(t), y1: top, y2: h - 26 }, g);
        text(svg, x(t), h - 8, t.toLocaleString("fr-FR"), { "text-anchor": "middle", fill: C("--muted"), "font-size": 11.5 });
      });
      el("line", { class: "ref", x1: x(1), x2: x(1), y1: top - 4, y2: h - 26 }, svg);
      rows.forEach((r, i) => {
        const y = top + i * rowH + rowH / 2 + (narrow ? 10 : 0);
        const row = el("g", { class: "row" + (r.strong ? "" : " dim") }, svg);
        el("rect", { class: "hit", x: 0, y: y - rowH / 2 - (narrow ? 10 : 0), width: w, height: rowH }, row);
        if (narrow) {
          text(row, 0, y - 20, r.label, { "font-weight": r.strong ? 600 : 400, "font-size": 12, class: "lbl" });
        } else {
          text(row, lw - 14, y - 2, r.label, { "text-anchor": "end", "font-weight": r.strong ? 600 : 400 });
          if (r.sub) text(row, lw - 14, y + 13, r.sub, { "text-anchor": "end", fill: C("--muted"), "font-size": 11 });
        }
        const draw = (or, lo, hi, dy, col, shape) => {
          const yy = y + dy;
          el("line", { x1: x(lo), x2: x(hi), y1: yy, y2: yy, stroke: col, "stroke-width": 2, "stroke-linecap": "round" }, row);
          if (hi > o.max) el("path", { d: `M${x(o.max) - 6},${yy - 4} L${x(o.max)},${yy} L${x(o.max) - 6},${yy + 4}`, fill: "none", stroke: col, "stroke-width": 2 }, row);
          if (shape === "sq") el("rect", { x: x(or) - 5, y: yy - 5, width: 10, height: 10, rx: 2, fill: col, stroke: C("--paper"), "stroke-width": 2 }, row);
          else el("circle", { cx: x(or), cy: yy, r: 5.5, fill: col, stroke: C("--paper"), "stroke-width": 2 }, row);
        };
        draw(r.or, r.lo, r.hi, -7, C("--accent"), "sq");
        if (r.or2 != null) draw(r.or2, r.lo2, r.hi2, 8, C("--terra"), "ci");
        const ci = (a, b, c) => `${fr(a, 2)} [${fr(b, 2)} ; ${fr(c, 2)}]`;
        bindTip(row, `<b>${r.label}</b><br>${o.aName} : ${ci(r.or, r.lo, r.hi)}` + (r.or2 != null ? `<br>${o.bName} : ${ci(r.or2, r.lo2, r.hi2)}` : "") + (r.note ? `<br><span style="opacity:.8">${r.note}</span>` : ""));
      });
    });
    if (o.table) dataTable(host, o.table, rows);
  }

  /* Table des matières : section active */
  function tocSpy() {
    const links = [...document.querySelectorAll(".toc a")];
    if (!links.length || !("IntersectionObserver" in window)) return;
    const map = new Map(links.map((a) => [a.getAttribute("href").slice(1), a]));
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          links.forEach((a) => a.classList.remove("active"));
          const a = map.get(e.target.id);
          if (a) a.classList.add("active");
        }
      });
    }, { rootMargin: "-30% 0px -60% 0px" });
    map.forEach((_, id) => { const s = document.getElementById(id); if (s) io.observe(s); });
  }

  function headShadow() {
    const h = document.querySelector(".site-head");
    if (!h) return;
    const f = () => h.classList.toggle("scrolled", window.scrollY > 8);
    f();
    window.addEventListener("scroll", f, { passive: true });
  }

  document.addEventListener("DOMContentLoaded", () => { tocSpy(); headShadow(); });

  window.Charts = { bars, bars2, dumbbell, stack, forest, fr };
})();
