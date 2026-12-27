// The only way into the 3dgrep WebAssembly module: structure parsing, the in-memory index, motif
// search, weighted Kabsch superposition, the bond graph and the camera projection, compiled from
// Blood. The module has no imports, so it cannot reach the network, the DOM or the file system.
//
// A classic script with no DOM access: it runs from file:// and http:// alike and under Node
// (web/make_bundle.mjs and web/test/check.cjs load this same file). It defines one global, Grep3D.
(function (root) {
  "use strict";

  var decoder = new TextDecoder();
  var encoder = new TextEncoder();

  /** Decodes base64 text into bytes. */
  function bytesFromBase64(text) {
    if (typeof text !== "string" || text.length === 0) throw new Error("the embedded WebAssembly module is missing from wasm_bundle.js");
    var raw;
    try { raw = atob(text); } catch (e) { throw new Error("the embedded WebAssembly module is not valid base64 (wasm_bundle.js is damaged or was cut short)"); }
    var bytes = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    return bytes;
  }

  /**
   * One stub per import the module declares. The shipped module declares none; if a rebuilt one
   * asks for host functions they get a stub here instead of an empty object that fails to link.
   */
  function importObject(module) {
    var imports = {};
    WebAssembly.Module.imports(module).forEach(function (im) {
      var space = imports[im.module] || (imports[im.module] = {});
      if (im.kind === "function") {
        space[im.name] = /exit|abort|trap|panic/i.test(im.name)
          ? function () { throw new Error("the module called " + im.module + "." + im.name); }
          : function () { return 0; };
      } else if (im.kind === "memory") {
        space[im.name] = new WebAssembly.Memory({ initial: 256 });
      } else if (im.kind === "table") {
        space[im.name] = new WebAssembly.Table({ initial: 0, element: "anyfunc" });
      } else if (im.kind === "global") {
        space[im.name] = new WebAssembly.Global({ value: "i32", mutable: false }, 0);
      }
    });
    return imports;
  }

  /**
   * Compiles the module once. `source` is the bundle (an object with `wasmBase64`), an
   * ArrayBuffer or a typed array. Nothing is fetched. Resolves to an Engine.
   */
  function loadEngine(source) {
    return Promise.resolve().then(function () {
      if (typeof WebAssembly !== "object") throw new Error("this browser has no WebAssembly support");
      var bytes = source;
      if (source && typeof source.wasmBase64 === "string") {
        bytes = bytesFromBase64(source.wasmBase64);
        if (source.wasmBytes && bytes.length !== source.wasmBytes) {
          throw new Error("the embedded module is " + bytes.length + " bytes, expected " + source.wasmBytes + " (wasm_bundle.js is damaged)");
        }
      }
      if (!(bytes instanceof Uint8Array) && !(bytes instanceof ArrayBuffer)) throw new Error("no WebAssembly bytes were given to the loader");
      var size = bytes.byteLength;
      return WebAssembly.compile(bytes).then(function (module) {
        var engine = new Engine(module, size);
        engine.fresh(); // link and start once now, so a broken module fails here with a message
        return engine;
      }, function (e) {
        throw new Error("the WebAssembly module did not compile: " + e.message);
      });
    });
  }

  function Engine(module, size) {
    this.module = module;
    this.size = size;
    this.imports = WebAssembly.Module.imports(module).length;
    this.exports = WebAssembly.Module.exports(module).map(function (x) { return x.name; });
    var need = ["memory", "blood_alloc", "g3d_search", "g3d_inspect", "g3d_project"];
    for (var i = 0; i < need.length; i++) {
      if (this.exports.indexOf(need[i]) < 0) throw new Error("the WebAssembly module has no export named " + need[i]);
    }
  }

  /** A new instance with its own memory. Each search uses one, so nothing accumulates. */
  Engine.prototype.fresh = function () {
    var instance;
    try { instance = new WebAssembly.Instance(this.module, importObject(this.module)); }
    catch (e) { throw new Error("the WebAssembly module did not link: " + e.message); }
    var exports = instance.exports;
    if (typeof exports.__wasm_call_ctors === "function") exports.__wasm_call_ctors();
    return exports;
  };

  /** Calls a `(inputs..., out) -> bytes written | -bytes needed` export and parses its JSON. */
  Engine.prototype.call = function (name, inputs) {
    var e = this.fresh();
    var args = [];
    for (var i = 0; i < inputs.length; i++) {
      var bytes = inputs[i];
      var at = e.blood_alloc(Math.max(bytes.length, 1), 16) >>> 0;
      if (at === 0) throw new Error("the module could not allocate " + bytes.length + " bytes; the structure is too large for the browser build");
      new Uint8Array(e.memory.buffer, at, bytes.length).set(bytes);
      args.push(at, bytes.length);
    }
    var room = 1 << 20;
    var out = e.blood_alloc(room, 16) >>> 0;
    var n;
    try {
      n = e[name].apply(null, args.concat([out, room]));
      if (n < 0) {
        room = -n;
        out = e.blood_alloc(room, 16) >>> 0;
        n = e[name].apply(null, args.concat([out, room]));
      }
    } catch (trap) {
      throw new Error("the module stopped (" + trap.message + "); the structure may be too large for the browser build");
    }
    var answer = JSON.parse(decoder.decode(new Uint8Array(e.memory.buffer, out, n)));
    if (!answer.ok) throw new Error(answer.error);
    return answer;
  };

  /**
   * Searches `target` for the motif `spec` names in `query` (both Uint8Array structure files).
   * spec: { queryId, targetId, residues, ligand, radius, atoms, maxRmsd, scenes }.
   */
  Engine.prototype.search = function (query, target, spec) {
    var request = {
      query_id: spec.queryId || "query",
      target_id: spec.targetId || "target",
      residues: spec.residues || "",
      ligand: spec.ligand || "",
      radius: spec.radius || 0,
      atoms: spec.atoms || "func",
      max_rmsd: spec.maxRmsd || 0,
      scenes: spec.scenes === undefined ? 8 : spec.scenes,
    };
    return this.call("g3d_search", [query, target, encoder.encode(JSON.stringify(request))]);
  };

  /** What a structure file holds: format, counts, chains, ligands. */
  Engine.prototype.inspect = function (data) {
    return this.call("g3d_inspect", [data]);
  };

  /** A long-lived projector for the viewport. */
  Engine.prototype.projector = function () {
    return new Projector(this.fresh());
  };

  /** Projects scene points through the module's camera, reusing its buffers between frames. */
  function Projector(exports) {
    this.e = exports;
    this.camera = exports.blood_alloc(80, 16) >>> 0;
    this.room = 0;
    this.points = 0;
    this.out = 0;
    this.count = 0;
    this.wasm = true;
  }

  /** Copies `points` (x, y, z triples in Å) into the module. Call when the scene changes. */
  Projector.prototype.load = function (points) {
    var e = this.e;
    if (points.length > this.room) {
      if (this.room > 0) {
        e.blood_free(this.points, this.room * 8);
        e.blood_free(this.out, this.room * 8);
      }
      this.room = Math.max(points.length, 3);
      this.points = e.blood_alloc(this.room * 8, 16) >>> 0;
      this.out = e.blood_alloc(this.room * 8, 16) >>> 0;
    }
    this.count = points.length;
    new Float64Array(e.memory.buffer, this.points, points.length).set(points);
  };

  /**
   * camera: [yaw, pitch, zoom, width, height, cx, cy, cz, radius, eye distance in radii].
   * Returns a view of (pixel x, pixel y, depth in Å) triples, valid until the next call.
   */
  Projector.prototype.project = function (camera) {
    var e = this.e;
    new Float64Array(e.memory.buffer, this.camera, 10).set(camera);
    var n = e.g3d_project(this.camera, 10, this.points, this.count, this.out, this.count);
    if (n < 0) throw new Error("projection buffers do not fit together");
    return new Float64Array(e.memory.buffer, this.out, this.count);
  };

  /**
   * The same camera in plain JavaScript. The page draws its first frame with it, before the
   * module has compiled, and keeps it as the fallback if the module cannot start.
   */
  function PlainProjector() {
    this.points = new Float64Array(0);
    this.out = new Float64Array(0);
    this.wasm = false;
  }

  PlainProjector.prototype.load = function (points) {
    this.points = points;
    if (this.out.length < points.length) this.out = new Float64Array(points.length);
    this.count = points.length;
  };

  PlainProjector.prototype.project = function (camera) {
    var p = this.points, out = this.out;
    var cy = Math.cos(camera[0]), sy = Math.sin(camera[0]);
    var cp = Math.cos(camera[1]), sp = Math.sin(camera[1]);
    var width = camera[3], height = camera[4];
    var radius = camera[8] > 0 ? camera[8] : 1;
    var half = (width < height ? width : height) / 2;
    var scale = camera[2] * 0.85 * half / radius;
    var eye = camera[9] * radius;
    for (var i = 0; i < this.count; i += 3) {
      var x = p[i] - camera[5], y = p[i + 1] - camera[6], z = p[i + 2] - camera[7];
      var x1 = x * cy + z * sy, z1 = -x * sy + z * cy; // about y by yaw
      var y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp; // then about x by pitch
      var near = eye > 0 && eye - z2 > 0.1 * eye ? eye / (eye - z2) : 1;
      out[i] = width / 2 + x1 * scale * near;
      out[i + 1] = height / 2 - y2 * scale * near;
      out[i + 2] = z2;
    }
    return out.length === this.count ? out : out.subarray(0, this.count);
  };

  // ---------------------------------------------------------------- presets

  var textCache = new Map();
  /** The bytes of one structure text of the bundle. */
  function structureBytes(bundle, id) {
    var text = bundle.structures[id];
    if (typeof text !== "string") throw new Error("the bundle holds no structure named " + id);
    if (!textCache.has(text)) textCache.set(text, encoder.encode(text));
    return textCache.get(text);
  }

  /** Which scene a result opens on: the closest match that is not the query itself. */
  function openingScene(result, skipSelf) {
    return skipSelf && result.scenes.length > 1 && result.report.hits[0].rmsd < 0.01 ? 1 : 0;
  }

  /**
   * Runs one preset of the bundle through the module.
   * Returns { key, preset, result, scene (index), ms }.
   */
  function runPreset(engine, bundle, key) {
    var preset = bundle.presets[key];
    if (!preset) throw new Error("there is no preset named " + key);
    var query = structureBytes(bundle, preset.query);
    var target = structureBytes(bundle, preset.target);
    var spec = { queryId: preset.queryId, targetId: preset.targetId, residues: preset.residues || "", ligand: preset.ligand || "", scenes: 8 };
    var now = typeof performance === "object" ? function () { return performance.now(); } : Date.now;
    var t0 = now();
    var result = engine.search(query, target, spec);
    var ms = now() - t0;
    if (result.scenes.length === 0) throw new Error("no site of " + preset.targetId + " matches this motif within 1.5 Å");
    return { key: key, preset: preset, result: result, scene: openingScene(result, preset.skipSelf), ms: ms };
  }

  // ---------------------------------------------------------------- geometry

  /**
   * Turns one scene of a result into what the canvas draws.
   * mode: "context" (motif atoms and both backbones), "atoms" (motif atoms only),
   * "stubs" (one CA to CB stub and a tip per matched residue, pairs linked).
   * Returns points (x, y, z triples in Å), segs [a, b, side, kind, pair], dots
   * [p, side, radius in Å, pair, bright], labels [p, text, side, pair] and rings [p, side, pair];
   * side 0 is the query, 1 the hit, 2 a link between them.
   */
  function buildGeometry(scene, mode) {
    var pts = [];
    var add = function (x, y, z) { pts.push(x, y, z); return pts.length / 3 - 1; };
    var segs = []; // [a, b, side, kind, pair]  kind: 0 trace, 1 bond, 2 stub, 3 link
    var dots = []; // [p, side, radius in Å, pair, bright]
    var labels = []; // [p, text, side, pair]
    var rings = []; // [p, side, pair]: the functional tip of each matched side chain
    var pairOf = [new Map(), new Map()];
    scene.pairs.forEach(function (p, i) { pairOf[0].set(p.query, i); pairOf[1].set(p.hit, i); });
    var key = function (x, y, z) { return x.toFixed(3) + "," + y.toFixed(3) + "," + z.toFixed(3); };
    var short = function (label) { return label.replace(/^.*:/, ""); };

    [scene.query, scene.hit].forEach(function (half, side) {
      if (mode === "stubs") return;
      var owner = new Map();
      half.residues.forEach(function (r) {
        if (!r.motif) return;
        var pair = pairOf[side].has(r.label) ? pairOf[side].get(r.label) : -1;
        for (var i = 0; i < r.names.length; i++) {
          var x = r.xyz[3 * i], y = r.xyz[3 * i + 1], z = r.xyz[3 * i + 2];
          owner.set(key(x, y, z), pair);
          var big = r.names[i] === "CA";
          var p = add(x, y, z);
          dots.push([p, side, big ? 0.42 : 0.34, pair, r.names[i][0] !== "C"]);
          if (big) labels.push([p, short(r.label), side, pair]);
        }
      });
      var b = half.bonds;
      for (var i = 0; i + 5 < b.length; i += 6) {
        var ka = key(b[i], b[i + 1], b[i + 2]), kb = key(b[i + 3], b[i + 4], b[i + 5]);
        var pair = owner.has(ka) ? owner.get(ka) : owner.has(kb) ? owner.get(kb) : -1;
        segs.push([add(b[i], b[i + 1], b[i + 2]), add(b[i + 3], b[i + 4], b[i + 5]), side, 1, pair]);
      }
      if (mode === "context") {
        var t = half.trace;
        for (var j = 0; j + 5 < t.length; j += 6) segs.push([add(t[j], t[j + 1], t[j + 2]), add(t[j + 3], t[j + 4], t[j + 5]), side, 0, -1]);
      }
    });

    // A glycine has no side chain, so its tip (and in a damaged file its CB) can be absent.
    var has = function (v) { return Array.isArray(v) && v.length === 3 && isFinite(v[0]) && isFinite(v[1]) && isFinite(v[2]); };

    if (mode !== "stubs") {
      scene.pairs.forEach(function (p, i) {
        var q = has(p.query_tip) ? add(p.query_tip[0], p.query_tip[1], p.query_tip[2]) : -1;
        var h = has(p.hit_tip) ? add(p.hit_tip[0], p.hit_tip[1], p.hit_tip[2]) : -1;
        if (q >= 0) rings.push([q, 0, i]);
        if (h >= 0) rings.push([h, 1, i]);
        if (q >= 0 && h >= 0) segs.push([q, h, 2, 3, i]);
      });
    }

    if (mode === "stubs") {
      scene.pairs.forEach(function (p, i) {
        var ends = [[p.query_ca, p.query_cb, p.query_tip, p.query], [p.hit_ca, p.hit_cb, p.hit_tip, p.hit]];
        var at = ends.map(function (end, side) {
          var radii = [0.42, 0.32, 0.26];
          var ids = [-1, -1, -1];
          var last = -1;
          for (var k = 0; k < 3; k++) {
            if (!has(end[k])) continue;
            ids[k] = add(end[k][0], end[k][1], end[k][2]);
            dots.push([ids[k], side, radii[k], i, k === 2]);
            if (last >= 0) segs.push([last, ids[k], side, 2, i]);
            if (k === 2) rings.push([ids[k], side, i]);
            last = ids[k];
          }
          if (ids[0] >= 0) labels.push([ids[0], short(end[3]), side, i]);
          return ids;
        });
        for (var k = 0; k < 3; k++) if (at[0][k] >= 0 && at[1][k] >= 0) segs.push([at[0][k], at[1][k], 2, 3, i]);
      });
    }

    var far = 1;
    var c = scene.centre;
    for (var n = 0; n < pts.length; n += 3) far = Math.max(far, Math.hypot(pts[n] - c[0], pts[n + 1] - c[1], pts[n + 2] - c[2]));
    return { points: new Float64Array(pts), segs: segs, dots: dots, labels: labels, rings: rings, radius: far + 0.8, centre: c, order: null };
  }

  var api = {
    loadEngine: loadEngine,
    Engine: Engine,
    Projector: Projector,
    PlainProjector: PlainProjector,
    bytesFromBase64: bytesFromBase64,
    importObject: importObject,
    structureBytes: structureBytes,
    openingScene: openingScene,
    runPreset: runPreset,
    buildGeometry: buildGeometry,
  };
  root.Grep3D = api;
  if (typeof module === "object" && module && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
