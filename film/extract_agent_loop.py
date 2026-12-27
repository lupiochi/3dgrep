#!/usr/bin/env python3
"""Write the data of the agent-loop animation: the real imatinib pocket and its three best hits.

Run from anywhere (about 16 seconds, nearly all of it the search):

    python3 -I film/extract_agent_loop.py

What it reads
  bench/data_1k/structures/kinase/1IEP.cif             ABL1 kinase domain with imatinib (STI), chain A
  bench/human_afdb/index/human.3dg                     the index of 20,550 human AlphaFold models
  bench/human_afdb/cif/AF-<accession>-F1-model_v6.cif  the three best hits, as 3dgrep names them

What it does
  1. Runs `./3dgrep query --ligand STI --max-hits 3 --json` and takes, for each hit, the residue
     pairs, the RMSD and the rotation and translation 3dgrep reports. Nothing is refitted here.
  2. Reads the heavy atoms of the 28 pocket residues and of the ligand from 1IEP, and the heavy
     atoms of the matched residues of each hit, and moves each hit onto the query with the
     inverse of 3dgrep's own transform. The transform is checked against the per-residue CA deviations in the same
     output, so a wrong convention cannot pass unnoticed.
  3. Centres everything on the pocket and turns it so its widest face is towards the camera.
  4. Writes film/data/agent_loop.json (for inspection) and film/data/agent_loop.js (the same
     object, as a script the animation page loads from file://).

Only the side chain and CA of each residue are kept (backbone N, C and O are dropped), and bonds
are heavy atoms of one residue closer than BOND_MAX. Only the Python standard library is used
and nothing is fetched.
"""
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILM = os.path.join(ROOT, "film")
QUERY = "bench/data_1k/structures/kinase/1IEP.cif"
INDEX = "bench/human_afdb/index/human.3dg"
LIGAND = "STI"
CHAIN = "A"
# UniProt accession of each expected hit, its gene name, and what the search must report:
# (RMSD to three decimals, residues matched). The animation's text is fixed, so a different
# result stops the run instead of drawing something the captions do not describe.
EXPECT = [
    ("AF-P00519-F1-model_v6", "ABL1", 0.659, 24),
    ("AF-P42684-F1-model_v6", "ABL2", 0.695, 22),
    ("AF-Q08345-F1-model_v6", "DDR1", 0.748, 18),
]
BACKBONE = {"N", "C", "O", "OXT"}
BOND_MAX = 1.9        # angstroms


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


def read_atoms(path):
    """Every heavy atom of the first model, first alternate location, as dicts."""
    names, rows, in_loop = [], [], False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("_atom_site."):
                names.append(line.strip().split(".", 1)[1])
                in_loop = True
            elif in_loop:
                if line.startswith(("ATOM", "HETATM")):
                    rows.append(tokens(line))
                elif line.startswith(("#", "loop_", "_")) and rows:
                    break
    col = {n: i for i, n in enumerate(names)}
    out, model = [], None
    for r in rows:
        m = r[col["pdbx_PDB_model_num"]] if "pdbx_PDB_model_num" in col else "1"
        if model is None:
            model = m
        if m != model or r[col["label_alt_id"]] not in (".", "?", "A"):
            continue
        if r[col["type_symbol"]] in ("H", "D"):
            continue
        out.append({
            "het": r[col["group_PDB"]] == "HETATM",
            "chain": r[col["auth_asym_id"]],
            "comp": r[col["auth_comp_id"]],
            "seq": int(r[col["auth_seq_id"]]),
            "atom": r[col["auth_atom_id"]],
            "xyz": (float(r[col["Cartn_x"]]), float(r[col["Cartn_y"]]), float(r[col["Cartn_z"]])),
        })
    return out


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def dist(a, b): return math.sqrt(dot(sub(a, b), sub(a, b)))
def mean(ps): return tuple(sum(c) / len(ps) for c in zip(*ps))
def apply(m, p): return (dot(m[0], p), dot(m[1], p), dot(m[2], p))


def parse_res(label):
    """'A:LEU248' as (chain, component, number)."""
    chain, rest = label.split(":", 1)
    return chain, rest[:3], int(rest[3:])


def residue(atoms, label):
    chain, comp, seq = parse_res(label)
    got = [a for a in atoms if not a["het"] and a["chain"] == chain and a["seq"] == seq]
    if not got or got[0]["comp"] != comp:
        sys.exit("residue %s not found as named" % label)
    return got


def sticks(groups):
    """Flatten residues to CA plus side chain: (points, bonds, CA indices)."""
    pts, bonds, cas = [], [], []
    for group in groups:
        keep = [a for a in group if a["atom"] not in BACKBONE]
        base = len(pts)
        for i, a in enumerate(keep):
            pts.append(a["xyz"])
            if a["atom"] == "CA":
                cas.append(base + i)
            for j in range(i):
                if dist(a["xyz"], keep[j]["xyz"]) < BOND_MAX:
                    bonds.append((base + j, base + i))
    return pts, bonds, cas


def principal_axes(pts):
    """Rows are the axes of largest, middle and smallest spread, as a proper rotation."""
    c = mean(pts)
    a = [[sum((p[i] - c[i]) * (p[j] - c[j]) for p in pts) for j in range(3)] for i in range(3)]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(60):                                   # cyclic Jacobi rotations
        for p, q in ((0, 1), (0, 2), (1, 2)):
            if abs(a[p][q]) < 1e-12:
                continue
            th = 0.5 * math.atan2(2 * a[p][q], a[q][q] - a[p][p])
            cs, sn = math.cos(th), math.sin(th)
            for k in range(3):
                akp, akq = a[k][p], a[k][q]
                a[k][p], a[k][q] = cs * akp - sn * akq, sn * akp + cs * akq
            for k in range(3):
                apk, aqk = a[p][k], a[q][k]
                a[p][k], a[q][k] = cs * apk - sn * aqk, sn * apk + cs * aqk
            for k in range(3):
                vkp, vkq = v[k][p], v[k][q]
                v[k][p], v[k][q] = cs * vkp - sn * vkq, sn * vkp + cs * vkq
    order = sorted(range(3), key=lambda i: -a[i][i])
    x = tuple(v[k][order[0]] for k in range(3))
    y = tuple(v[k][order[1]] for k in range(3))
    z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    return (x, y, z)


def run_3dgrep():
    env = dict(os.environ, BLOOD_THREADS="12")
    out = subprocess.run(
        [os.path.join(ROOT, "3dgrep"), "query", INDEX, "--structure", QUERY, "--ligand", LIGAND,
         "--max-hits", "3", "--json"],
        cwd=ROOT, env=env, check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def main():
    found = run_3dgrep()
    if len(found["residues"]) != 28 or len(found["hits"]) != 3:
        sys.exit("expected a 28-residue pocket and three hits")
    q_atoms = read_atoms(os.path.join(ROOT, QUERY))
    pocket = [residue(q_atoms, label) for label in found["residues"]]
    lig = [a for a in q_atoms if a["het"] and a["comp"] == LIGAND and a["chain"] == CHAIN]
    lig = [a for a in lig if a["seq"] == lig[0]["seq"]]
    q_ca = {label: next(a["xyz"] for a in res if a["atom"] == "CA")
            for label, res in zip(found["residues"], pocket)}

    q_pts, q_bonds, q_cas = sticks(pocket)
    l_pts, l_bonds, _ = sticks([lig])
    centre = mean(q_pts)
    axes = principal_axes(q_pts)
    place = lambda p: [round(c, 2) for c in apply(axes, sub(p, centre))]

    hits = []
    for hit, (name, gene, rmsd, matched) in zip(found["hits"], EXPECT):
        if hit["structure"] != name or round(hit["rmsd"], 3) != rmsd or hit["matched"] != matched:
            sys.exit("unexpected hit: %s rmsd %.4f matched %d (wanted %s %.3f %d)" % (
                hit["structure"], hit["rmsd"], hit["matched"], name, rmsd, matched))
        h_atoms = read_atoms(hit["source"])
        rot = [hit["rotation"][0:3], hit["rotation"][3:6], hit["rotation"][6:9]]
        t = hit["translation"]
        # 3dgrep reports the motion that carries the query onto the hit (hit = R query + t), so
        # the hit comes back onto the query with the inverse: query frame = R^T (hit - t).
        move = lambda p: tuple(sum(rot[k][i] * (p[k] - t[k]) for k in range(3)) for i in range(3))
        groups, worst = [], 0.0
        for pair in hit["pairs"]:
            res = residue(h_atoms, pair["hit"])
            moved = [dict(a, xyz=move(a["xyz"])) for a in res]
            ca = next(a["xyz"] for a in moved if a["atom"] == "CA")
            worst = max(worst, abs(dist(ca, q_ca[pair["query"]]) - pair["ca_dev"]))
            groups.append(moved)
        if worst > 0.01:
            sys.exit("3dgrep's transform does not reproduce its own CA deviations (off by %.3f A)" % worst)
        pts, bonds, cas = sticks(groups)
        hits.append({
            "name": gene, "structure": name, "rmsd": round(hit["rmsd"], 4), "matched": hit["matched"],
            "atoms": [place(p) for p in pts], "bonds": bonds, "ca": cas,
        })
        print("%s %s rmsd %.4f matched %d, %d atoms, transform check %.4f A" % (
            gene, name, hit["rmsd"], hit["matched"], len(pts), worst))

    data = {
        "source": "3dgrep query %s --structure %s --ligand %s --max-hits 3 --json" % (INDEX, QUERY, LIGAND),
        "units": "angstrom, centred on the pocket, x and y its two widest directions",
        "query": {"name": "1IEP", "ligand": LIGAND, "residues": found["residues"],
                  "atoms": [place(p) for p in q_pts], "bonds": q_bonds, "ca": q_cas},
        "ligand": {"atoms": [place(p) for p in l_pts], "bonds": l_bonds},
        "hits": hits,
    }
    radius = max(math.sqrt(dot(p, p)) for p in data["query"]["atoms"])
    data["radius"] = round(radius, 2)
    text = json.dumps(data, separators=(",", ":"))
    os.makedirs(os.path.join(FILM, "data"), exist_ok=True)
    with open(os.path.join(FILM, "data", "agent_loop.json"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    with open(os.path.join(FILM, "data", "agent_loop.js"), "w", encoding="utf-8") as fh:
        fh.write("// Generated by film/extract_agent_loop.py. Do not edit.\n")
        fh.write("window.AGENT_LOOP_DATA = " + text + ";\n")
    print("pocket %d residues, %d atoms, %d ligand atoms, radius %.1f A" % (
        len(pocket), len(q_pts), len(l_pts), radius))


if __name__ == "__main__":
    main()
