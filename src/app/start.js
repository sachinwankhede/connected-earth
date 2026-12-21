  M.h0 = location.hash.slice(1);
  M.h0Plain = function () { try { return decodeURIComponent(M.h0); } catch (e) { return M.h0; } };   /* syncHash encodes what hashState returns, so the held address must be plain text: the raw one was encoded twice (%2520) and a reload before the first draw lost the region (#1011) */
  M.holdHash = M.h0Plain().replace(/(^|&)stub(?=&|$)/, "").replace(/^&/, "") || null;   /* the address is kept as it came while start-up draws the map and applies it (the first draw would otherwise write it back without the place, and a reload in that moment lost the link, #994) */
  buildMap();
  if (window.maplibregl || window.__mapLib) initMap(); else window.__mapReady = initMap;   /* the map library follows this script in the page: the places list draws first, the map starts the moment the library has arrived */
  M.fromHash = true;   /* start-up first draws the map and then applies the address: neither is a new history step, and the first draw must not wipe the entry's state (#412) */
  showMap();
  applyHash(M.h0);
  if (!M.waitLocals) M.holdHash = null;   /* applied; or waiting for the local places, which release it themselves */
  addEventListener("hashchange", function () { applyHash(); });
  var PB = location.pathname.replace(/[^\/]*$/, "").replace(/(pilot|preview\/[^\/]+)\/$/, "") + "photos/places/";
  var man = null, manAsked = false;   /* the stored place photo list: fetched when the photos are released (#397), not at start; nothing reads it before it has arrived */
  /* The stored list is keyed by place id (a row's `wiki` is its Wikipedia title, only a credit). A place's picture is registered under its own id (PhotoRegistry.placeKey), so two places on one title never share a picture (#968); no row is ever found by title (#973 phase 4). */
  function storedRow(e) { return man ? man[e.id] || null : null; }
  function stored(e) {
    var m = storedRow(e), candidate = m && PhotoRegistry.placeCandidate(m, PB);
    if (candidate) PhotoRegistry.register(PHOTOS, PhotoRegistry.placeKey(e.id), candidate);
  }
  /* Place photos are loaded only from the approved local manifest. */
  /* pictures wait for the map (or a touch, or 9 s): they competed with its tiles */
  M.photoGo = false; var HELD = [];
  M.loadD3 = loadD3;   /* the tests start the library download by hand */
  M.releasePhotos = function () {
    if (M.photoGo) return;
    M.photoGo = true;
    if (!manAsked) { manAsked = true; Data.placePhotos().then(function (m) { man = m || {}; var h = HELD; HELD = []; h.forEach(function (f) { f(); }); }); }   /* a failed fetch gives {} (Data.placePhotos) */
    /* tier 3 (ARCHITECTURE-APP.md "Loading tiers"): the diagram library and the US state outlines follow the map at low priority, not on data-saver or a 2g connection, and not after a first touch or key press (the touch loads what it needs: a food web or a state starts its own load at normal priority) */
    var quietLoad = function (f) { return function () { var cn = navigator.connection || {}; if (M.touched || cn.saveData || /^(slow-)?2g$/.test(cn.effectiveType)) return; f(true); }; };
    setTimeout(quietLoad(loadD3), 4500); setTimeout(quietLoad(ensureStates), 4000);
    if (M.heldLoad) { M.heldLoad = false; loadPhotos(); }
  };
  var wp = M.wantPhoto = function (e) {
    if (!e.id) return;
    if (!man) { if (!e.held) { e.held = 1; HELD.push(function () { e.held = 0; wp(e); }); } return; }
    stored(e);
    if (PHOTOS[PhotoRegistry.placeKey(e.id)]) { ecoPhoto(e); return; }
  };
  M.placePhotos = function (ids, done) {   /* the dropdown rows of places that have no card yet: release the photos, then read their entries from the stored list */
    M.releasePhotos(); var go = function () { ids.forEach(function (id) { if (ECO_BY[id]) stored(ECO_BY[id]); }); done(); }; if (man) go(); else HELD.push(go);
  };
  ECOS.forEach(function (e) { if (e.li) M.wantPhoto(e); });
  var goPhotos = function () { M.releasePhotos(); };
  var touched = function () { M.touched = 1; }; addEventListener("pointerdown", touched, { once: true, capture: true }); addEventListener("keydown", touched, { once: true, capture: true });   /* first: before goPhotos below, so its timers see it */
  addEventListener("pointerdown", loadCounts, { once: true, capture: true });   /* the per-region counts are fetched at the first touch, not at start: the first view makes no request for them (#261) */
  addEventListener("pointerdown", goPhotos, { once: true, capture: true }); addEventListener("keydown", goPhotos, { once: true, capture: true });
  setTimeout(goPhotos, 9000);
  if (/[#&](pg|p|e|j)=/.test(location.hash)) goPhotos();   // a link straight to a place or journey needs its picture now
  else {
    var hookIdle = function () { if (M.styleReady && M.map.loaded()) { goPhotos(); return; } M.map.on("idle", function f() { if (M.styleReady && M.map.loaded()) { M.map.off("idle", f); goPhotos(); } }); };
    if (M.map) hookIdle(); else M.mapHooks = (M.mapHooks || []).concat(hookIdle);   // the map library can arrive after this point: hook the map when it is created
  /* the attention pulse (#689), tier 3 in ARCHITECTURE-APP.md "Loading tiers": low priority, not in data-saver mode or on a slow connection; one quiet ripple, once, from a lazy chunk, a moment after the map settles; never with reduced motion, a link to a place, or after a first touch */
  if (!M.stub && !/[#&](pg|p|e|j)=/.test(location.hash) && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    addEventListener("pointerdown", function () { M.pt = 1; }, { once: true, capture: true }); addEventListener("keydown", function () { M.pt = 1; }, { once: true, capture: true });
    var hookPulse = function () { var go = function () { setTimeout(function () { var cn = navigator.connection || {}; if (M.pt || cn.saveData || /^(slow-)?2g$/.test(cn.effectiveType)) return; var sc = document.createElement("script"); sc.async = true; sc.fetchPriority = "low"; sc.src = chunkURL("pulse-__PULSEVER__"); sc.onload = function () { var f = (window.__chunk || {}).pulse; if (f) f({ map: M.map, eco: function () { return ECOS; }, touched: function () { return M.pt; } })(); }; document.head.appendChild(sc); }, 1200); }; if (M.styleReady && M.map.loaded()) go(); else M.map.once("idle", go); };
    if (M.map) hookPulse(); else M.mapHooks = (M.mapHooks || []).concat(hookPulse);
  }
  }
