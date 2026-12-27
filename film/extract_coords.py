#!/usr/bin/env python3
"""Write the trailer's data: real atomic coordinates and the real viewer frame.

Run from the 3dgrep root, after capture_tui.py:

    python3 -I film/extract_coords.py

What it reads
  testdata/serine_proteases/1SGT.cif   Streptomyces griseus trypsin, chain A
  testdata/serine_proteases/1CSE.cif   subtilisin Carlsberg, chain E
  film/data/tui_frame.json             the `3dgrep query --tui` screen (capture_tui.py)

What it does
  1. Runs `./3dgrep query --json` for the trypsin triad (A:57, A:102, A:195) against an index
     of the two files and takes the rotation and translation 3dgrep reports for the 1CSE hit.
     Nothing is refitted here: the superposition in the film is 3dgrep's own.
  2. Reads the triad residues and the backbone either side of them (FLANK residues each way),
     moves 1SGT into the frame of 1CSE with that transform, and turns the pair so the triad
     faces the camera.
  3. Writes film/data/triad.json (the numbers, in angstroms, for inspection) and
     film/src/trailer_data.blood (the same numbers in scene units, as Blood source).

Only the Python standard library is used and nothing is fetched.
"""
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILM = os.path.join(ROOT, "film")
FLANK = 7             # backbone residues kept either side of a triad residue
SCALE = 0.1           # scene units per angstrom
SGT = ("1SGT", "testdata/serine_proteases/1SGT.cif", "A", [("HIS", 57), ("ASP", 102), ("SER", 195)])
CSE = ("1CSE", "testdata/serine_proteases/1CSE.cif", "E", [("HIS", 64), ("ASP", 32), ("SER", 221)])
BACKBONE = {"N", "C", "O", "OXT"}
BOND_MAX = 1.9        # angstroms; heavy atoms of one residue closer than this are bonded


def tokens(line):
    out, i, n = [], 0, len(line)
    while i < n:
        c = line[i]
        if c.isspace():
            i += 1
        elif c in "'\"":
            j = i + 1
            while j < n and not (line[j] == c and (j + 1 == n or line[j + 1].isspace())):
                j += 1
            out.append(line[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < n and not line[j].isspace():
                j += 1
            out.append(line[i:j])
            i = j
    return out


def read_atoms(path, chain):
    """Atoms of one author chain, first model, first alternate location."""
    names, rows, in_loop = [], [], False
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("_atom_site."):
                names.append(line.strip().split(".", 1)[1])
                in_loop = True
            elif in_loop:
                if line.startswith(("ATOM", "HETATM")):
                    rows.append(tokens(line))
                elif line.startswith("#") or line.startswith("loop_") or line.startswith("_"):
                    if rows:
                        break
    col = {n: i for i, n in enumerate(names)}
    residues, order = {}, []
    first_model = None
    for r in rows:
        if r[col["group_PDB"]] != "ATOM" or r[col["auth_asym_id"]] != chain:
            continue
        model = r[col["pdbx_PDB_model_num"]]
        first_model = first_model or model
        if model != first_model or r[col["label_alt_id"]] not in (".", "?", "A"):
            continue
        key = (int(r[col["auth_seq_id"]]), r[col["pdbx_PDB_ins_code"]])
        if key not in residues:
            residues[key] = {"name": r[col["auth_comp_id"]], "number": key[0], "atoms": {}}
            order.append(key)
        xyz = tuple(float(r[col[c]]) for c in ("Cartn_x", "Cartn_y", "Cartn_z"))
        residues[key]["atoms"].setdefault(r[col["label_atom_id"]], (xyz, r[col["type_symbol"]]))
    return [residues[k] for k in order]


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a): return math.sqrt(dot(a, a))
def unit(a): return mul(a, 1.0 / norm(a))
def mean(ps): return mul(tuple(map(sum, zip(*ps))), 1.0 / len(ps))


def collect(spec, move):
    """Triad side chains and flanking CA traces of one protein, after `move`."""
    pdb, path, chain, triad = spec
    chain_residues = read_atoms(path, chain)
    out = {"id": pdb, "chain": chain, "residues": [], "segments": []}
    for name, number in triad:
        at = next(i for i, r in enumerate(chain_residues) if r["number"] == number and r["name"] == name)
        res = chain_residues[at]
        atoms = [(n, move(xyz), el) for n, (xyz, el) in res["atoms"].items()
                 if n not in BACKBONE and el != "H"]
        bonds = [(i, j) for i in range(len(atoms)) for j in range(i + 1, len(atoms))
                 if norm(sub(atoms[i][1], atoms[j][1])) < BOND_MAX]
        out["residues"].append({"label": "%s%d" % (name, number), "atoms": atoms, "bonds": bonds})
        lo, hi = max(0, at - FLANK), min(len(chain_residues), at + FLANK + 1)
        trace = [move(r["atoms"]["CA"][0]) for r in chain_residues[lo:hi] if "CA" in r["atoms"]]
        out["segments"].append({"around": "%s%d" % (name, number),
                                "from": chain_residues[lo]["number"],
                                "to": chain_residues[hi - 1]["number"], "ca": trace})
    return out


def run_3dgrep():
    index = os.path.join(FILM, "target", "triad.3dg")
    if not os.path.exists(index):
        subprocess.run(["./3dgrep", "index", "-o", index, "testdata/serine_proteases"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    done = subprocess.run(["./3dgrep", "query", "--structure", SGT[1], "-r", "A:57,A:102,A:195",
                           "--json", index], cwd=ROOT, check=True, capture_output=True, text=True)
    hit = next(h for h in json.loads(done.stdout)["hits"] if h["structure"] == "1CSE")
    return hit


def blood_floats(name, values, doc):
    body = ", ".join("%.4f" % v for v in values)
    return "/// %s\npriv fn %s() -> Vec<f32> {\n    [%s]\n}\n" % (doc, name, body)


def blood_text(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")


def tui_data():
    """The captured viewer frame as dots, text runs and the highlighted row."""
    frame = json.load(open(os.path.join(FILM, "data", "tui_frame.json"), encoding="utf-8"))
    neutral = [222, 226, 231]
    dots, runs, bars = [], [], []
    for row, cells in enumerate(frame["cells"]):
        run = None
        gap = 0
        for col, (ch, rgb, bold, dim, inverse) in enumerate(cells):
            rgb = rgb or neutral
            code = ord(ch)
            if inverse:
                if bars and bars[-1][1] == row and bars[-1][0] + bars[-1][2] == col:
                    bars[-1][2] += 1
                else:
                    bars.append([col, row, 1])
                rgb = [15, 18, 22]
            elif dim and rgb == neutral:
                rgb = [138, 141, 146]
            if 0x2800 <= code <= 0x28FF:
                bits = code - 0x2800
                for bit, (dx, dy) in enumerate([(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]):
                    if bits >> bit & 1:
                        dots.append((col + 0.25 + 0.5 * dx, row + 0.125 + 0.25 * dy, rgb))
                run = None
                continue
            if ch == " " or 0x2500 <= code <= 0x257F:
                gap += 1
                if gap >= 2 or 0x2500 <= code <= 0x257F:
                    run = None
                elif run is not None:
                    run["text"] += " "
                continue
            gap = 0
            if run is None or run["rgb"] != rgb or run["bold"] != bold:
                run = {"col": col, "row": row, "rgb": rgb, "bold": bold, "text": ""}
                runs.append(run)
            run["text"] += ch
            if code > 127:
                run = None            # keep a fallback glyph's width from shifting what follows
    for r in runs:
        r["text"] = r["text"].rstrip()
    return frame, dots, [r for r in runs if r["text"]], bars


def main():
    hit = run_3dgrep()
    R, t = hit["rotation"], hit["translation"]

    def into_cse(p):
        return (R[0] * p[0] + R[1] * p[1] + R[2] * p[2] + t[0],
                R[3] * p[0] + R[4] * p[1] + R[5] * p[2] + t[1],
                R[6] * p[0] + R[7] * p[1] + R[8] * p[2] + t[2])

    sgt = collect(SGT, into_cse)
    cse = collect(CSE, lambda p: p)

    # Check the transform against what 3dgrep printed: CA to CA distance of each matched pair.
    for a, b, pair in zip(sgt["residues"], cse["residues"], hit["pairs"]):
        ca_a = next(x for n, x, _ in a["atoms"] if n == "CA")
        ca_b = next(x for n, x, _ in b["atoms"] if n == "CA")
        d = norm(sub(ca_a, ca_b))
        if abs(d - pair["ca_dev"]) > 0.01:
            sys.exit("transform check failed for %s: %.3f vs %.3f" % (a["label"], d, pair["ca_dev"]))

    # View frame: origin at the middle of the six side chains, z out of the plane of the three
    # residue centres and towards the side with less backbone, y towards the histidine.
    centres = [mean([x for _, x, _ in a["atoms"]] + [x for _, x, _ in b["atoms"]])
               for a, b in zip(sgt["residues"], cse["residues"])]
    origin = mean(centres)
    z = unit(cross(sub(centres[1], centres[0]), sub(centres[2], centres[0])))
    trace = [p for prot in (sgt, cse) for seg in prot["segments"] for p in seg["ca"]]
    if sum(1 for p in trace if dot(sub(p, origin), z) > 0) > len(trace) / 2:
        z = mul(z, -1.0)
    up = sub(centres[0], origin)
    y = unit(sub(up, mul(z, dot(up, z))))
    x = cross(y, z)

    def view(p):
        d = sub(p, origin)
        return (dot(d, x), dot(d, y), dot(d, z))

    for prot in (sgt, cse):
        for res in prot["residues"]:
            res["atoms"] = [(n, view(p), el) for n, p, el in res["atoms"]]
        for seg in prot["segments"]:
            seg["ca"] = [view(p) for p in seg["ca"]]

    os.makedirs(os.path.join(FILM, "data"), exist_ok=True)
    with open(os.path.join(FILM, "data", "triad.json"), "w", encoding="utf-8") as fh:
        json.dump({"units": "angstrom", "frame": "1CSE, turned to face the triad",
                   "from_3dgrep": {k: hit[k] for k in ("rmsd", "cacb_rmsd", "max_dist_dev", "matched",
                                                       "query_residues", "rotation", "translation", "pairs")},
                   "proteins": [sgt, cse]}, fh, indent=1)

    frame, dots, runs, bars = tui_data()
    parts = ["// GENERATED by film/extract_coords.py. Do not edit: run the script again.\n"
             "// Coordinates are those of PDB 1SGT chain A and 1CSE chain E, superposed with the\n"
             "// transform `3dgrep query` reported (weighted RMSD %.3f A, CA+CB RMSD %.3f A, %d/%d),\n"
             "// in scene units of %.1f per angstrom. The terminal data is one captured frame of\n"
             "// `%s`.\n" % (hit["rmsd"], hit["cacb_rmsd"], hit["matched"], hit["query_residues"],
                             SCALE, frame["command"])]
    for tag, prot in (("sgt", sgt), ("cse", cse)):
        for i, seg in enumerate(prot["segments"]):
            flat = [c * SCALE for p in seg["ca"] for c in p]
            parts.append(blood_floats("%s_trace_%d" % (tag, i), flat,
                                      "%s chain %s CA trace, residues %d to %d (around %s): x, y, z." % (
                                          prot["id"], prot["chain"], seg["from"], seg["to"], seg["around"])))
        atoms, bonds, labels = [], [], []
        for res in prot["residues"]:
            for n, p, el in res["atoms"]:
                atoms += [c * SCALE for c in p] + [{"N": 1.0, "O": 2.0}.get(el, 0.0)]
            for i, j in res["bonds"]:
                bonds += [c * SCALE for c in res["atoms"][i][1]] + [c * SCALE for c in res["atoms"][j][1]]
            tip = max(res["atoms"], key=lambda a: norm(sub(a[1], next(x for n, x, _ in res["atoms"] if n == "CA"))))
            labels += [c * SCALE for c in tip[1]]
        parts.append(blood_floats(tag + "_atoms", atoms,
                                  "%s triad side-chain heavy atoms and CA: x, y, z, element (0 C, 1 N, 2 O)." % prot["id"]))
        parts.append(blood_floats(tag + "_bonds", bonds, "%s triad covalent bonds: ax, ay, az, bx, by, bz." % prot["id"]))
        parts.append(blood_floats(tag + "_tips", labels, "%s: the atom farthest from CA in each triad residue, for labels." % prot["id"]))

    flat = []
    for cx, cy, rgb in dots:
        flat += [cx, cy, rgb[0], rgb[1], rgb[2]]
    parts.append(blood_floats("tui_dots", flat, "Braille dots of the viewer frame: column, row (in cells), r, g, b."))
    flat = []
    for col, row, width in bars:
        flat += [col, row, width]
    parts.append(blood_floats("tui_bars", flat, "Highlighted (inverse) cells: column, row, width."))
    lines = ["/// Text of the viewer frame, one run per colour change or gap.",
             "priv fn tui_runs() -> Vec<TuiRun> {", "    ["]
    for r in runs:
        lines.append('        TuiRun { col: %d.0, row: %d.0, r: %du8, g: %du8, b: %du8, bold: %s, text: "%s" }' % (
            r["col"], r["row"], r["rgb"][0], r["rgb"][1], r["rgb"][2],
            "true" if r["bold"] else "false", blood_text(r["text"])))
    lines += ["    ]", "}", ""]
    parts.append("\n".join(lines))

    os.makedirs(os.path.join(FILM, "src"), exist_ok=True)
    with open(os.path.join(FILM, "src", "trailer_data.blood"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    print("1SGT -> 1CSE: rmsd %.3f, CA+CB %.3f, %d/%d" % (hit["rmsd"], hit["cacb_rmsd"], hit["matched"], hit["query_residues"]))
    for prot in (sgt, cse):
        print(prot["id"], "atoms", sum(len(r["atoms"]) for r in prot["residues"]),
              "bonds", sum(len(r["bonds"]) for r in prot["residues"]),
              "trace", [len(s["ca"]) for s in prot["segments"]],
              "ranges", [(s["from"], s["to"]) for s in prot["segments"]])
    ext = [max(abs(p[i]) for prot in (sgt, cse) for s in prot["segments"] for p in s["ca"]) for i in range(3)]
    print("trace half-extent (A): %.1f %.1f %.1f" % tuple(ext))
    print("terminal: %d dots, %d runs, %d bars" % (len(dots), len(runs), len(bars)))


if __name__ == "__main__":
    main()
