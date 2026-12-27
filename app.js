// The page script of the 3dgrep site. A classic script (no modules, no fetch), so the page works
// from a web server with any MIME table and when index.html is opened from disk.
// Order of work: draw preset 01 from the result stored in wasm_bundle.js, then start the
// WebAssembly engine from the same bundle and rerun the preset live. Every failure is written
// into #wasm-badge and the status line; nothing is ever laid over the canvas.
(function () {
  "use strict";

  var T0 = performance.now();
  var $ = function (id) { return document.getElementById(id); };
  var all = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  var badge = $("wasm-badge");
  var statusEl = $("status");
  var page = { firstFrameMs: null, firstFrameAt: null, firstPaintAt: null, engineMs: null, engine: "none", errors: [] };
  window.GREP3D_PAGE = page;

  function setBadge(state, text) {
    if (!badge) return;
    badge.setAttribute("data-state", state);
    badge.textContent = text;
    badge.title = text;
  }
  function setStatus(text, bad) {
    if (!statusEl) return;
    statusEl.textContent = text;
    statusEl.classList.toggle("bad", !!bad);
  }
  function message(err) { return err && err.message ? err.message : String(err); }
  /** A failure of the engine itself: the badge carries the exact text. */
  function engineError(err) {
    var text = message(err);
    page.errors.push(text);
    page.engine = "error";
    setBadge("error", "WASM ERROR: " + text);
    setStatus("The WebAssembly engine did not start: " + text + ". The view shows the stored result of preset 01; searches need the engine.", true);
  }
  window.addEventListener("error", function (e) {
    var where = e.filename ? " (" + String(e.filename).replace(/^.*\//, "") + ":" + e.lineno + ")" : "";
    var text = (e.message || "script error") + where;
    page.errors.push(text);
    setBadge("error", "PAGE ERROR: " + text);
    setStatus("A script on this page stopped: " + text, true);
  });
  window.addEventListener("unhandledrejection", function (e) {
    var text = message(e.reason);
    page.errors.push(text);
    setBadge("error", "PAGE ERROR: " + text);
    setStatus("A script on this page stopped: " + text, true);
  });

  if (typeof window.Grep3D !== "object" || !window.Grep3D) {
    setBadge("error", "PAGE ERROR: grep3d.js did not load; keep it next to index.html");
    setStatus("grep3d.js did not load. Keep grep3d.js, wasm_bundle.js and app.js in the folder of index.html.", true);
    return;
  }
  var G = window.Grep3D;
  var bundle = window.GREP3D_BUNDLE;

  // ------------------------------------------------------------------ viewer state

  var stage = $("stage");
  var canvas = $("view");
  var ctx = canvas.getContext("2d");
  // The colours of the view come from the style sheet, so they follow the theme: the query, the
  // hit, the links between partners, the ground that far atoms sink into, and the tone that
  // lifted atoms and labels are mixed towards (white on the dark ground, ink on the light one).
  var QUERY = [238, 63, 96], HIT = [210, 162, 115], LINK = [226, 232, 240], BG = [18, 28, 32], LIFT = [255, 255, 255];
  var SIDE = [QUERY, HIT, LINK];
  var CASING = "rgb(18,28,32)";
  function readPalette() {
    var css = getComputedStyle(document.documentElement);
    var read = function (name, into) {
      var m = /^#([0-9a-f]{6})$/i.exec(css.getPropertyValue(name).trim());
      if (!m) return;
      var v = parseInt(m[1], 16);
      into[0] = v >> 16; into[1] = (v >> 8) & 255; into[2] = v & 255;
    };
    read("--viz-query", QUERY); read("--viz-hit", HIT); read("--viz-link", LINK); read("--viz-bg", BG); read("--viz-lift", LIFT);
    CASING = "rgb(" + BG[0] + "," + BG[1] + "," + BG[2] + ")";
  }
  readPalette();
  var EYE = 4; // eye distance in scene radii
  var HOME = { yaw: 0.6, pitch: -0.25, zoom: 1.3 };
  var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var view = { yaw: HOME.yaw, pitch: HOME.pitch, zoom: HOME.zoom, radius: 10, radiusGoal: 10, mode: "context", hover: -1, spin: !still, dirty: true, visible: true };
  var size = { w: 1, h: 1, dpr: 1 };
  var proj = new G.PlainProjector();
  var engine = null;
  var current = null; // { key, preset, result, scene, ms }
  var sceneIndex = 0;
  var scene = null;
  var geo = null;
  var screen = null; // the last projection, for picking
  var pendingKey = null;
  var monoFont = "11px " + (getComputedStyle(document.documentElement).getPropertyValue("--mono").trim() || "monospace");

  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function mix(c, f, lift) {
    // f: 1 near the viewer, 0 far; far colours sink into the background. lift mixes in the
    // theme's lift tone.
    var k = 0.26 + 0.74 * f, l = lift || 0;
    var r = c[0] + (LIFT[0] - c[0]) * l, g = c[1] + (LIFT[1] - c[1]) * l, b = c[2] + (LIFT[2] - c[2]) * l;
    return "rgb(" + Math.round(BG[0] + (r - BG[0]) * k) + "," + Math.round(BG[1] + (g - BG[1]) * k) + "," + Math.round(BG[2] + (b - BG[2]) * k) + ")";
  }

  function resize() {
    var r = stage.getBoundingClientRect();
    var dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    var w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    size = { w: w, h: h, dpr: dpr };
    view.dirty = true;
  }

  /** Builds what the canvas draws for the current scene and view mode. */
  function rebuild(snap) {
    if (!scene) return;
    geo = G.buildGeometry(scene, view.mode);
    var n = geo.segs.length + geo.dots.length + geo.rings.length;
    geo.order = new Array(n);
    for (var i = 0; i < n; i++) geo.order[i] = i;
    geo.depth = new Float64Array(n);
    try {
      proj.load(geo.points);
    } catch (e) {
      proj = new G.PlainProjector();
      proj.load(geo.points);
      setStatus("The WebAssembly camera stopped (" + message(e) + "); the view continues with the JavaScript camera.", true);
    }
    view.radiusGoal = geo.radius;
    if (snap) view.radius = geo.radius;
    view.hover = -1;
    view.dirty = true;
  }

  function draw() {
    var w = size.w, h = size.h;
    ctx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!geo) return;
    var g = geo, R = view.radius;
    var p = proj.project([view.yaw, view.pitch, view.zoom, w, h, g.centre[0], g.centre[1], g.centre[2], R, EYE]);
    screen = p;
    var px = view.zoom * 0.85 * Math.min(w, h) / 2 / R; // pixels per Å at the centre's depth
    var eye = EYE * R;
    var near = function (z) { return eye - z > 0.1 * eye ? eye / (eye - z) : 1; };
    var fade = function (z) { return clamp((z + R) / (2 * R), 0, 1); };
    var ns = g.segs.length, nd = g.dots.length;
    var depth = g.depth, order = g.order, i, s, d;
    for (i = 0; i < ns; i++) { s = g.segs[i]; depth[i] = (p[3 * s[0] + 2] + p[3 * s[1] + 2]) / 2 - (s[3] === 0 ? 0.6 : 0); }
    for (i = 0; i < nd; i++) depth[ns + i] = p[3 * g.dots[i][0] + 2] + 0.05;
    for (i = 0; i < g.rings.length; i++) depth[ns + nd + i] = p[3 * g.rings[i][0] + 2] + 0.1;
    order.sort(function (a, b) { return depth[a] - depth[b]; });

    var hover = view.hover;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    for (var k = 0; k < order.length; k++) {
      var id = order[k];
      if (id < ns) {
        s = g.segs[id];
        var ax = p[3 * s[0]], ay = p[3 * s[0] + 1], bx = p[3 * s[1]], by = p[3 * s[1] + 1];
        var z = depth[id], f = fade(z), nz = near(z);
        var dim = hover >= 0 && s[4] !== hover ? 0.4 : 1;
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx, by);
        if (s[3] === 3) { // a link between partners
          ctx.setLineDash([3, 4]);
          ctx.lineWidth = 1;
          ctx.globalAlpha = (0.3 + 0.4 * f) * dim;
          ctx.strokeStyle = mix(LINK, f, 0);
          ctx.stroke();
          ctx.setLineDash([]);
        } else if (s[3] === 0) { // backbone trace
          ctx.lineWidth = Math.max(1.2, 0.13 * px * nz);
          ctx.globalAlpha = 0.5 * dim;
          ctx.strokeStyle = mix(SIDE[s[2]], f, 0);
          ctx.stroke();
        } else { // a bond or a stub: a dark casing first, so crossings read cleanly
          var lw = Math.max(1.8, (s[3] === 2 ? 0.26 : 0.2) * px * nz);
          ctx.globalAlpha = dim;
          ctx.lineWidth = lw + 2;
          ctx.strokeStyle = CASING;
          ctx.stroke();
          ctx.lineWidth = lw;
          ctx.strokeStyle = mix(SIDE[s[2]], f, 0);
          ctx.stroke();
        }
      } else if (id < ns + nd) {
        d = g.dots[id - ns];
        var x = p[3 * d[0]], y = p[3 * d[0] + 1], zd = p[3 * d[0] + 2];
        var fd = fade(zd);
        var r = Math.max(2, d[2] * px * near(zd));
        ctx.globalAlpha = hover >= 0 && d[3] !== hover ? 0.4 : 1;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 6.2832);
        ctx.fillStyle = mix(SIDE[d[1]], fd, d[4] ? 0.45 : 0);
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.globalAlpha *= 0.9;
        ctx.strokeStyle = CASING;
        ctx.stroke();
        if (r > 3) {
          ctx.beginPath();
          ctx.arc(x - r * 0.3, y - r * 0.3, r * 0.34, 0, 6.2832);
          ctx.fillStyle = "rgba(255,255,255," + (0.1 + 0.25 * fd).toFixed(3) + ")";
          ctx.fill();
        }
      } else {
        var ring = g.rings[id - ns - nd];
        var rx = p[3 * ring[0]], ry = p[3 * ring[0] + 1], rz = p[3 * ring[0] + 2];
        var rr = Math.max(5, 0.62 * px * near(rz));
        ctx.globalAlpha = hover >= 0 && ring[2] !== hover ? 0.35 : 1;
        ctx.beginPath();
        ctx.arc(rx, ry, rr, 0, 6.2832);
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = mix(SIDE[ring[1]], fade(rz), 0.55);
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;

    var few = g.labels.length <= 14;
    ctx.font = monoFont;
    ctx.textBaseline = "middle";
    ctx.lineWidth = 3;
    ctx.strokeStyle = CASING;
    for (i = 0; i < g.labels.length; i++) {
      var L = g.labels[i];
      if (!(few || L[3] === hover)) continue;
      if (hover >= 0 && L[3] !== hover) continue;
      // The two residues of a pair sit on top of each other: the query's name goes up and to the
      // left of its point, the hit's down and to the right.
      var q = L[2] === 0;
      ctx.textAlign = q ? "right" : "left";
      var lx = p[3 * L[0]] + (q ? -10 : 10), ly = p[3 * L[0] + 1] + (q ? -10 : 10);
      ctx.strokeText(L[1], lx, ly);
      ctx.fillStyle = mix(SIDE[L[2]], 1, 0.35);
      ctx.fillText(L[1], lx, ly);
    }
  }

  var raf = 0, last = 0, drawFailed = false;
  function frame(t) {
    raf = 0;
    if (drawFailed) return;
    var dt = Math.min(0.05, Math.max(0, (t - last) / 1000));
    last = t;
    if (view.spin) { view.yaw += dt * 0.28; view.dirty = true; }
    var gap = view.radiusGoal - view.radius;
    if (Math.abs(gap) > 0.01) { view.radius += gap * Math.min(1, dt * 9); view.dirty = true; }
    else if (gap !== 0) { view.radius = view.radiusGoal; view.dirty = true; }
    if (view.dirty) {
      view.dirty = false;
      try { draw(); }
      catch (e) {
        drawFailed = true;
        page.errors.push(message(e));
        setBadge("error", "VIEW ERROR: " + message(e));
        setStatus("The 3D view stopped: " + message(e), true);
        return;
      }
    }
    if (view.visible && (view.spin || Math.abs(view.radiusGoal - view.radius) > 0)) schedule();
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(frame); }
  function touch() { view.dirty = true; schedule(); }

  // ------------------------------------------------------------------ side panel

  /** "A:HIS57" as "A:HIS 57". */
  function label(text) { return String(text).replace(/^([^:]*:[A-Za-z]{3})(-?\d)/, "$1 $2"); }
  function num(v, digits) { return typeof v === "number" && isFinite(v) ? v.toFixed(digits) : "n/a"; }
  function cell(row, text, cls) {
    var td = document.createElement("td");
    td.textContent = text;
    if (cls) td.className = cls;
    row.appendChild(td);
    return td;
  }
  function setHover(pair) {
    if (view.hover === pair) return;
    view.hover = pair;
    all("#dev tbody tr").forEach(function (tr) { tr.classList.toggle("on", pair >= 0 && tr.getAttribute("data-pair") === String(pair)); });
    touch();
  }

  function showPanel() {
    var run = current, result = run.result, hit = result.report.hits[sceneIndex], sc = scene;
    $("legend-query").textContent = run.preset.legendQuery;
    $("legend-hit").textContent = run.preset.legendHit;
    $("scene-title").textContent = run.preset.title;
    $("scene-note").textContent = run.preset.note;
    $("st-rmsd").textContent = num(hit.rmsd, 3) + " Å";
    $("st-cacb").textContent = num(hit.cacb_rmsd, 3) + " Å";
    $("st-matched").textContent = hit.matched + " / " + hit.query_residues;
    $("engine-time").textContent = run.ms === null ? "stored" : (run.ms < 1 ? "< 1 ms" : Math.round(run.ms) + " ms");
    $("scene-meta").textContent = "Target: " + result.target_residues.toLocaleString("en-US") + " residues, indexed and searched in this tab (" + Math.round(result.index_bytes / 1024).toLocaleString("en-US") + " KiB index).";

    var hits = $("hits");
    hits.textContent = "";
    if (result.scenes.length > 1) {
      result.scenes.forEach(function (s, i) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "hit-btn";
        b.setAttribute("aria-pressed", i === sceneIndex ? "true" : "false");
        var first = s.pairs[0], lastPair = s.pairs[s.pairs.length - 1];
        var self = run.preset.skipSelf && i === 0 && result.report.hits[0].rmsd < 0.01;
        b.textContent = (i + 1) + "  " + label(first.hit) + " to " + label(lastPair.hit) + "  " + num(result.report.hits[i].rmsd, 3) + " Å" + (self ? "  (the query itself)" : "");
        b.addEventListener("click", function () { showScene(run, i, false); });
        hits.appendChild(b);
      });
      hits.hidden = false;
    } else {
      hits.hidden = true;
    }

    var body = $("dev").tBodies[0];
    body.textContent = "";
    var seen = {};
    sc.pairs.forEach(function (p, i) {
      seen[p.query] = true;
      var tr = document.createElement("tr");
      tr.setAttribute("data-pair", String(i));
      cell(tr, label(p.query));
      cell(tr, label(p.hit));
      [p.ca_dev, p.cb_dev, p.tip_dev].forEach(function (v) { cell(tr, num(v, 2), "num" + (typeof v === "number" && v > 1 ? " hot" : "")); });
      tr.addEventListener("mouseenter", function () { setHover(i); });
      tr.addEventListener("mouseleave", function () { setHover(-1); });
      body.appendChild(tr);
    });
    (result.report.residues || []).forEach(function (q) {
      if (seen[q]) return;
      var tr = document.createElement("tr");
      tr.className = "none";
      cell(tr, label(q));
      var td = cell(tr, "no partner");
      td.colSpan = 4;
      body.appendChild(tr);
    });
  }

  function showScene(run, index, snap) {
    current = run;
    sceneIndex = index;
    scene = run.result.scenes[index];
    rebuild(snap);
    showPanel();
    touch();
  }

  // ------------------------------------------------------------------ first frame

  resize();
  if (!bundle || !bundle.first || !bundle.presets) {
    setBadge("error", "PAGE ERROR: wasm_bundle.js did not load; keep it next to index.html");
    setStatus("wasm_bundle.js did not load, so there is no engine and no structure to draw. Keep it in the folder of index.html, or regenerate it with: node web/make_bundle.mjs", true);
    return;
  }
  try {
    var stored = $("engine-time").textContent;
    showScene({ key: bundle.first.key, preset: bundle.presets[bundle.first.key], result: bundle.first.result, scene: bundle.first.scene, ms: null }, bundle.first.scene, true);
    $("engine-time").textContent = stored;
    draw();
    view.dirty = false;
    page.firstFrameMs = performance.now() - T0;
    page.firstFrameAt = performance.now();
    requestAnimationFrame(function () { page.firstPaintAt = performance.now(); last = page.firstPaintAt; schedule(); });
  } catch (e) {
    page.errors.push(message(e));
    setBadge("error", "VIEW ERROR: " + message(e));
    setStatus("Preset 01 could not be drawn: " + message(e), true);
  }

  // ------------------------------------------------------------------ engine

  function activePreset(key) {
    all(".preset-btn[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-preset") === key ? "true" : "false"); });
  }

  function runPreset(key) {
    activePreset(key);
    if (!engine) {
      if (page.engine === "error") { setStatus("Preset " + key + " needs the WebAssembly engine, which did not start: " + page.errors[page.errors.length - 1], true); return; }
      pendingKey = key;
      setStatus("The engine is still starting; preset " + key + " runs as soon as it is ready.");
      return;
    }
    try {
      var run = G.runPreset(engine, bundle, key);
      view.yaw = HOME.yaw; view.pitch = HOME.pitch; view.zoom = HOME.zoom;
      showScene(run, run.scene, true);
      var n = run.result.report.hits.length;
      setStatus("Searched " + run.preset.targetId + " in " + Math.round(run.ms) + " ms: " + n + (n === 1 ? " site" : " sites") + " found. Drag to orbit; pinch, Ctrl + scroll or the buttons to zoom.");
    } catch (e) {
      setStatus("Preset " + key + " failed: " + message(e), true);
    }
  }

  setBadge("loading", "WASM ENGINE STARTING");
  var tEngine = performance.now();
  G.loadEngine(bundle).then(function (e) {
    engine = e;
    page.engineMs = performance.now() - tEngine;
    page.engine = "ready";
    try {
      var wasmProj = e.projector();
      if (geo) wasmProj.load(geo.points);
      proj = wasmProj;
    } catch (err) {
      setStatus("The WebAssembly camera could not start (" + message(err) + "); the view uses the JavaScript camera.", true);
    }
    setBadge("ready", "WASM READY, " + Math.round(e.size / 1024) + " KIB, " + e.imports + " IMPORTS, RUNS IN THIS TAB");
    var key = pendingKey || (current ? current.key : "convergent");
    pendingKey = null;
    var keep = { yaw: view.yaw, pitch: view.pitch, zoom: view.zoom };
    runPreset(key);
    if (key === "convergent") { view.yaw = keep.yaw; view.pitch = keep.pitch; view.zoom = keep.zoom; touch(); }
  }, engineError);

  // ------------------------------------------------------------------ controls

  all(".preset-btn[data-preset]").forEach(function (b) {
    b.addEventListener("click", function () { runPreset(b.getAttribute("data-preset")); });
  });

  all(".view-btn[data-view]").forEach(function (b) {
    b.addEventListener("click", function () {
      view.mode = b.getAttribute("data-view");
      all(".view-btn[data-view]").forEach(function (o) { o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
      rebuild(false);
      touch();
    });
  });

  function zoomBy(f) { view.zoom = clamp(view.zoom * f, 0.35, 8); touch(); }
  function resetView() { view.yaw = HOME.yaw; view.pitch = HOME.pitch; view.zoom = HOME.zoom; touch(); }
  $("zoom-in").addEventListener("click", function () { view.spin = false; zoomBy(1.25); });
  $("zoom-out").addEventListener("click", function () { view.spin = false; zoomBy(0.8); });
  $("zoom-reset").addEventListener("click", function () { view.spin = false; resetView(); });

  var pointers = {}, count = 0, pinch0 = 0, zoom0 = 1;
  function spread() {
    var ids = Object.keys(pointers);
    if (ids.length < 2) return 0;
    var a = pointers[ids[0]], b = pointers[ids[1]];
    return Math.hypot(a[0] - b[0], a[1] - b[1]);
  }
  function pick(e) {
    if (!geo || !screen) return;
    var r = canvas.getBoundingClientRect();
    var x = e.clientX - r.left, y = e.clientY - r.top;
    var best = -1, bestD = 16 * 16, bestZ = -Infinity;
    for (var i = 0; i < geo.dots.length; i++) {
      var d = geo.dots[i];
      if (d[3] < 0) continue;
      var dx = screen[3 * d[0]] - x, dy = screen[3 * d[0] + 1] - y, dd = dx * dx + dy * dy;
      if (dd < bestD && (dd < bestD - 30 || screen[3 * d[0] + 2] > bestZ)) { bestD = dd; best = d[3]; bestZ = screen[3 * d[0] + 2]; }
    }
    setHover(best);
  }
  canvas.addEventListener("pointerdown", function (e) {
    try { canvas.setPointerCapture(e.pointerId); } catch (x) { /* a synthetic pointer has nothing to capture */ }
    pointers[e.pointerId] = [e.clientX, e.clientY];
    count = Object.keys(pointers).length;
    if (count === 2) { pinch0 = spread(); zoom0 = view.zoom; }
    view.spin = false;
    canvas.classList.add("grabbing");
  });
  canvas.addEventListener("pointermove", function (e) {
    var prev = pointers[e.pointerId];
    if (!prev) { if (e.pointerType === "mouse") pick(e); return; }
    pointers[e.pointerId] = [e.clientX, e.clientY];
    if (count === 1) {
      view.yaw += (e.clientX - prev[0]) * 0.011;
      view.pitch = clamp(view.pitch + (e.clientY - prev[1]) * 0.011, -1.55, 1.55);
    } else if (count === 2 && pinch0 > 0) {
      view.zoom = clamp(zoom0 * spread() / pinch0, 0.35, 8);
    }
    touch();
  });
  function release(e) {
    if (!pointers[e.pointerId]) return;
    delete pointers[e.pointerId];
    count = Object.keys(pointers).length;
    if (count === 0) canvas.classList.remove("grabbing");
  }
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", function (e) { if (!pointers[e.pointerId]) setHover(-1); });
  canvas.addEventListener("dblclick", function () { view.spin = false; resetView(); });
  canvas.addEventListener("wheel", function (e) {
    // The wheel scrolls the page unless the viewer has the focus or Ctrl / Cmd is held.
    if (!(e.ctrlKey || e.metaKey || document.activeElement === canvas)) return;
    e.preventDefault();
    view.spin = false;
    zoomBy(Math.exp(-e.deltaY * 0.0015));
  }, { passive: false });
  canvas.addEventListener("keydown", function (e) {
    var used = true;
    if (e.key === "ArrowLeft") view.yaw -= 0.12;
    else if (e.key === "ArrowRight") view.yaw += 0.12;
    else if (e.key === "ArrowUp") view.pitch = clamp(view.pitch - 0.12, -1.55, 1.55);
    else if (e.key === "ArrowDown") view.pitch = clamp(view.pitch + 0.12, -1.55, 1.55);
    else if (e.key === "+" || e.key === "=") view.zoom = clamp(view.zoom * 1.2, 0.35, 8);
    else if (e.key === "-" || e.key === "_") view.zoom = clamp(view.zoom / 1.2, 0.35, 8);
    else if (e.key === "0") { view.yaw = HOME.yaw; view.pitch = HOME.pitch; view.zoom = HOME.zoom; }
    else used = false;
    if (used) { e.preventDefault(); view.spin = false; touch(); }
  });

  if (typeof ResizeObserver === "function") new ResizeObserver(function () { resize(); touch(); }).observe(stage);
  else window.addEventListener("resize", function () { resize(); touch(); });
  if (typeof IntersectionObserver === "function") {
    new IntersectionObserver(function (entries) {
      view.visible = entries[entries.length - 1].isIntersecting;
      if (view.visible) schedule();
    }).observe(stage);
  }

  // ------------------------------------------------------------------ your own files

  var own = { query: null, target: null };
  var ownMsg = $("own-msg");
  function ownSay(text, bad) {
    ownMsg.textContent = text;
    ownMsg.classList.toggle("bad", !!bad);
    setStatus(text, bad);
  }
  function stem(name) { return String(name).replace(/\.(cif|mmcif|pdb|ent)(\.txt)?$/i, "") || "structure"; }

  function takeFile(slot, file) {
    var info = $("own-" + slot + "-info");
    if (!engine) {
      var why = page.engine === "error" ? "The WebAssembly engine did not start, so " + file.name + " cannot be read: " + page.errors[page.errors.length - 1] : "The engine is still starting; add " + file.name + " again in a moment.";
      info.textContent = why;
      ownSay(why, true);
      return Promise.resolve(false);
    }
    return file.arrayBuffer().then(function (buf) {
      var bytes = new Uint8Array(buf);
      var seen = engine.inspect(bytes);
      own[slot] = { name: file.name, id: stem(file.name), bytes: bytes, seen: seen };
      info.textContent = file.name + ": " + (seen.mmcif ? "mmCIF" : "PDB") + ", " + seen.residues.toLocaleString("en-US") + " residues, " + (seen.chains.length === 1 ? "chain " : "chains ") + seen.chains.join(", ");
      if (slot === "query") {
        var sel = $("own-ligand");
        sel.textContent = "";
        var none = document.createElement("option");
        none.value = "";
        none.textContent = seen.ligands.length ? "no ligand: use the residues" : "no ligand in this file";
        sel.appendChild(none);
        seen.ligands.forEach(function (l) {
          var o = document.createElement("option");
          o.value = l.id;
          o.textContent = l.id + " (" + l.atoms + " atoms)";
          sel.appendChild(o);
        });
        sel.disabled = seen.ligands.length === 0;
      }
      ownSay(file.name + " read in this tab. " + (own.query && own.target ? "Name the residues or pick a ligand, then search." : own.query ? "Now add the structure to search in." : "Now add the structure that holds the motif."), false);
      return true;
    }).catch(function (e) {
      own[slot] = null;
      var text = file.name + " could not be read: " + message(e);
      info.textContent = text;
      ownSay(text, true);
      return false;
    });
  }

  function ownSearch() {
    if (!engine) { ownSay(page.engine === "error" ? "The WebAssembly engine did not start: " + page.errors[page.errors.length - 1] : "The engine is still starting; try again in a moment.", true); return; }
    if (!own.query) { ownSay("Add the structure that holds the motif (the query file).", true); return; }
    if (!own.target) { ownSay("Add the structure to search in (the target file). To search a file for repeats of its own motif, add the same file twice.", true); return; }
    var residues = $("own-residues").value.replace(/\s+/g, "");
    var ligand = $("own-ligand").value;
    if (!residues && !ligand) { ownSay("Name the motif: residues such as A:57,A:102,A:195, or pick a ligand of the query file.", true); return; }
    var limit = parseFloat($("own-rmsd").value);
    if (!(limit > 0)) limit = 1.5;
    try {
      var t0 = performance.now();
      var result = engine.search(own.query.bytes, own.target.bytes, { queryId: own.query.id, targetId: own.target.id, residues: ligand ? "" : residues, ligand: ligand, maxRmsd: limit, scenes: 8 });
      var ms = performance.now() - t0;
      if (!result.scenes.length) { ownSay("No site of " + own.target.id + " matches this motif within " + limit + " Å (searched in " + Math.round(ms) + " ms). Raise the RMSD limit or name fewer residues.", true); return; }
      var motif = ligand ? "the pocket around " + ligand : residues;
      var n = result.report.hits.length;
      var run = {
        key: "own",
        preset: {
          targetId: own.target.id,
          legendQuery: "QUERY " + own.query.id.toUpperCase(),
          legendHit: "HIT " + own.target.id.toUpperCase(),
          title: own.query.id + " motif found in " + own.target.id,
          note: "Query: " + motif + " of " + own.query.name + ". Target: " + own.target.name + ". " + n + (n === 1 ? " site" : " sites") + " within " + limit + " Å, closest first.",
          skipSelf: false,
        },
        result: result, scene: 0, ms: ms,
      };
      activePreset("");
      view.yaw = HOME.yaw; view.pitch = HOME.pitch; view.zoom = HOME.zoom;
      showScene(run, 0, true);
      ownSay("Searched " + own.target.name + " in " + Math.round(ms) + " ms: " + n + (n === 1 ? " site" : " sites") + " found, shown in the viewer.", false);
      stage.scrollIntoView({ block: "nearest" });
    } catch (e) {
      ownSay("The search was refused: " + message(e), true);
    }
  }

  ["query", "target"].forEach(function (slot) {
    var input = $("own-" + slot);
    input.addEventListener("change", function () { if (input.files && input.files[0]) takeFile(slot, input.files[0]); });
    var zone = input.closest(".drop");
    zone.addEventListener("dragover", function (e) { e.preventDefault(); zone.classList.add("over"); });
    zone.addEventListener("dragleave", function () { zone.classList.remove("over"); });
    zone.addEventListener("drop", function (e) {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.remove("over");
      if (e.dataTransfer && e.dataTransfer.files[0]) takeFile(slot, e.dataTransfer.files[0]);
    });
  });
  $("own-run").addEventListener("click", ownSearch);
  $("own-residues").addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); ownSearch(); } });

  // Files dropped on the viewer: the first is the query, the second the target.
  stage.addEventListener("dragover", function (e) { e.preventDefault(); stage.classList.add("over"); });
  stage.addEventListener("dragleave", function () { stage.classList.remove("over"); });
  stage.addEventListener("drop", function (e) {
    e.preventDefault();
    e.stopPropagation();
    stage.classList.remove("over");
    var files = e.dataTransfer ? Array.prototype.slice.call(e.dataTransfer.files) : [];
    if (!files.length) return;
    $("own").open = true;
    var first = files.length > 1 || !own.query ? "query" : "target";
    takeFile(first, files[0]).then(function () { if (files[1]) return takeFile("target", files[1]); });
  });
  // A file dropped beside a drop zone must not replace the page.
  window.addEventListener("dragover", function (e) { e.preventDefault(); });
  window.addEventListener("drop", function (e) { e.preventDefault(); });

  // ------------------------------------------------------------------ tabs and copy buttons

  var COMMANDS = {
    tui: "3dgrep query -s 1SGT.cif -r A:57,A:102,A:195 --tui human.3dg",
    ligand: "3dgrep query -s 1IEP.cif --ligand STI human.3dg",
    audit: "3dgrep audit-split --train train.3dg --test test/",
    mcp: "claude mcp add 3dgrep -- 3dgrep mcp --root structures/ human.3dg",
  };
  all(".cmd-tabs button[data-cmd]").forEach(function (b) {
    b.addEventListener("click", function () {
      all(".cmd-tabs button[data-cmd]").forEach(function (o) { o.setAttribute("aria-selected", o === b ? "true" : "false"); });
      $("hero-cmd").textContent = COMMANDS[b.getAttribute("data-cmd")];
    });
  });

  function copyText(text, button) {
    var done = function (ok) {
      var old = button.getAttribute("data-label") || button.textContent;
      button.setAttribute("data-label", old);
      button.textContent = ok ? "Copied" : "Select and copy";
      setTimeout(function () { button.textContent = old; }, 1400);
    };
    var fallback = function () {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(area);
      done(ok);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
    else fallback();
  }
  $("hero-copy").addEventListener("click", function () { copyText($("hero-cmd").textContent, this); });
  all("button[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () { copyText($(b.getAttribute("data-copy")).textContent, b); });
  });

  all("[role=tablist][data-tabs]").forEach(function (list) {
    var tabs = all("[role=tab]", list);
    var select = function (tab, focus) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        $(t.getAttribute("aria-controls")).hidden = !on;
      });
      if (focus) tab.focus();
    };
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { select(tab, false); });
      tab.addEventListener("keydown", function (e) {
        var to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
        if (to === null) return;
        e.preventDefault();
        select(tabs[(to + tabs.length) % tabs.length], true);
      });
    });
  });

  // Light and dark. The page starts in the theme its head script chose (the stored choice, else
  // the system's); the button flips it and stores the choice, and the 3D view is redrawn in the
  // new colours. Without a stored choice the page keeps following the system.
  var root = document.documentElement, themeBtn = $("theme-toggle");
  var storedTheme = function () { try { var t = localStorage.getItem("3dgrep-theme"); return t === "light" || t === "dark" ? t : null; } catch (e) { return null; } };
  var setTheme = function (t, keep) {
    root.setAttribute("data-theme", t);
    if (keep) { try { localStorage.setItem("3dgrep-theme", t); } catch (e) { /* private mode: the choice lasts for this visit */ } }
    readPalette();
    touch();
  };
  if (themeBtn) themeBtn.addEventListener("click", function () { setTheme(root.getAttribute("data-theme") === "light" ? "dark" : "light", true); });
  if (window.matchMedia) {
    var wantsLight = window.matchMedia("(prefers-color-scheme: light)");
    var follow = function () { if (!storedTheme()) setTheme(wantsLight.matches ? "light" : "dark", false); };
    if (wantsLight.addEventListener) wantsLight.addEventListener("change", follow);
    else if (wantsLight.addListener) wantsLight.addListener(follow);
  }

  // The tab line marks the section that crosses the middle of the window.
  var navLinks = all('.topnav a[href^="#"]');
  if (navLinks.length && "IntersectionObserver" in window) {
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        navLinks.forEach(function (a) {
          if (a.getAttribute("href") === "#" + entry.target.id) a.setAttribute("aria-current", "true");
          else a.removeAttribute("aria-current");
        });
      });
    }, { rootMargin: "-50% 0px -50% 0px", threshold: 0 });
    navLinks.forEach(function (a) { var sec = $(a.getAttribute("href").slice(1)); if (sec) spy.observe(sec); });
    var hero = $("top");
    if (hero) new IntersectionObserver(function (entries) {
      if (entries[entries.length - 1].isIntersecting) navLinks.forEach(function (a) { a.removeAttribute("aria-current"); });
    }, { rootMargin: "-50% 0px -50% 0px", threshold: 0 }).observe(hero);
  }

  // The trailer's keyframes jump the film to their moment.
  var film = $("film");
  all("[data-seek]").forEach(function (b) {
    b.addEventListener("click", function () {
      if (!film) return;
      var t = parseFloat(b.getAttribute("data-seek"));
      var go = function () { try { film.currentTime = t; } catch (e) { /* not seekable yet */ } var playing = film.play(); if (playing && playing.catch) playing.catch(function () {}); };
      if (film.readyState >= 1) go();
      else { film.addEventListener("loadedmetadata", go, { once: true }); film.load(); }
    });
  });

  // The agent workflow loop. It is silent and plays by itself while it is on screen, unless the
  // visitor asked for reduced motion: then it waits on its poster for a press. It is started
  // from here and not by an autoplay attribute, so that it can never move before that preference
  // has been read and so that its file is not fetched while the page is still drawing its first
  // frame. A browser that refuses to start it (a phone saving power, say) is asked again at the
  // first tap or key. A click on the video, or Enter or Space, pauses and resumes it.
  var loop = $("agent-loop-video");
  if (loop) {
    var watched = "IntersectionObserver" in window;
    var wantLoop = !still, loopOnScreen = !watched, loopBroken = false, loopRetry = false;
    loop.muted = loop.defaultMuted = true;
    var syncLoop = function () {
      if (loopBroken) return;
      loop.title = loop.paused ? "Play" : "Pause";
    };
    var loopFailed = function () {
      loopBroken = true;
      loop.title = "Unavailable";
    };
    var runLoop = function () {
      if (loopBroken) return;
      if (wantLoop && loopOnScreen) { var started = loop.play(); if (started && started.catch) started.catch(function (e) {
        if (e && e.name === "NotSupportedError") loopFailed();
        else if (e && e.name === "NotAllowedError") retryLoop();
      }); }
      else loop.pause();
    };
    var retryLoop = function () {
      if (loopRetry) return;
      loopRetry = true;
      var names = ["pointerup", "touchend", "keydown"];
      var once = function (e) {
        names.forEach(function (name) { document.removeEventListener(name, once, true); });
        loopRetry = false;
        if (e.target !== loop) runLoop();
      };
      names.forEach(function (name) { document.addEventListener(name, once, true); });
    };
    var toggleLoop = function () { wantLoop = loop.paused; if (wantLoop) loopOnScreen = true; runLoop(); };
    loop.tabIndex = 0;
    loop.addEventListener("click", toggleLoop);
    loop.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleLoop(); } });
    ["play", "playing", "pause"].forEach(function (name) { loop.addEventListener(name, syncLoop); });
    all("source", loop).forEach(function (s) { s.addEventListener("error", loopFailed); });
    loop.addEventListener("error", loopFailed);
    if (loop.error) loopFailed();
    if (watched) {
      new IntersectionObserver(function (entries) {
        loopOnScreen = entries[entries.length - 1].isIntersecting;
        runLoop();
      }, { threshold: 0.1 }).observe(loop);
    }
    syncLoop();
    runLoop();
  }
})();
