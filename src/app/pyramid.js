  /* ---------- Pyramid view (#738): the same web stacked by feeding level, apex at the top. A species is listed once, at its own level (owner, 27 Dec). ---------- */
  var PYR_CAP = 8, pyrOpen = {};
  var pyrEl = document.getElementById("pyr"), vswEl = document.getElementById("vsw");
  function pyrDeg(n) { return adj.ins[n.id].length + adj.outs[n.id].length; }
  function pyrChip(n) {
    return '<button type="button" class="pyc' + (state.sel === n.id ? " on" : "") + '" data-n="' + n.id + '"><i style="--c:' + colorVar(n) + '"></i>' + escH(n.name) + "</button>";
  }
  function pyrBand(tl, list) {
    list.sort(function (a, b) { return pyrDeg(b) - pyrDeg(a) || a.name.localeCompare(b.name); });
    var key = state.eco + ":" + tl, open = pyrOpen[key], shown = open ? list : list.slice(0, PYR_CAP);
    return '<section class="pyl pyl' + tl + '"><h3>' + escH(TL[tl].label) + (tl ? " · " + list.length : "") + "</h3><div>" + (list.length ? shown.map(pyrChip).join("") : '<p>None recorded here</p>') +
      (list.length > PYR_CAP ? '<button type="button" class="pym" data-l="' + tl + '">' + (open ? "Show fewer" : "+" + (list.length - PYR_CAP) + " more") + "</button>" : "") + "</div></section>";
  }
  function renderPyramid() {
    var on = state.view === "pyr";
    pyrEl.hidden = !on; stage.classList.toggle("pyron", on);
    Array.prototype.forEach.call(vswEl.children, function (b) { b.setAttribute("aria-pressed", String((b.getAttribute("data-v") === "pyr") === on)); });
    if (!on) return;
    var by = { 0: [], 1: [], 2: [], 3: [], 4: [] };
    NODES.forEach(function (n) { if (isVis(n)) by[n.cat ? 0 : n.tl].push(n); });
    pyrEl.innerHTML = [4, 3, 2, 1].map(function (tl) { return pyrBand(tl, by[tl]); }).join("") + (by[0].length ? pyrBand(0, by[0]) : "");
    Array.prototype.forEach.call(pyrEl.querySelectorAll(".pyc"), function (b) {   /* the species picture, loaded as it scrolls into view; the coloured dot stays when there is none */
      var ph = photoOf(BY[b.getAttribute("data-n")]); if (!ph) return;
      var im = document.createElement("img"); im.alt = ""; im.referrerPolicy = "no-referrer"; im.loading = "lazy"; bindPhoto(im, ph); im.src = ph.src;
      b.firstChild.appendChild(im); b.classList.add("has");
    });
  }
  vswEl.addEventListener("click", function (ev) {
    var b = ev.target.closest("button"); if (!b) return;
    state.view = b.getAttribute("data-v"); renderPyramid();
  });
  pyrEl.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    if (!b) { clearSel(); return; }
    if (b.hasAttribute("data-n")) { select(b.getAttribute("data-n")); return; }
    var key = state.eco + ":" + b.getAttribute("data-l"); pyrOpen[key] = !pyrOpen[key]; renderPyramid();
  });
