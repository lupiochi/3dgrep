# Task: Milestone 10B — Finish Holo-Ligand `audit-split` Leakage Study & Rarity-Ordered `--group` Seeding

Strict rules remain active: DO NOT run any `git` or `gh` commands, do not touch `bench/archive_m9/` or `bench/HUMAN_PROTEOME.md`, and keep zero `.Net`, `.Process`, or `std.Unsafe` in `package.blood` or `src/`.

## 1. Update `audit-split` Defaults & Buffer Filtering (`src/`)
1. Raise `3dgrep audit-split --min-matched` default from `4` to `6` (keeping `--min-matched N` configurable).
2. In automatic ligand-pocket extraction (`audit-split` / pocket extractor), require organic/drug-like `HETATM` ligands (`>= 6` heavy atoms) and exclude standard crystallographic buffers, salts, ions, and detergents by default: `HOH, DOD, WAT, GOL, EDO, PEG, PGE, PG4, 1PE, P6G, SO4, PO4, SUL, ACT, ACY, DMS, BME, MPD, MES, EPE, TRS, CIT, TLA, FMT, CL, NA, MG, ZN, CA, MN, FE, K, IOD, BR`.
3. Fix `--group` seed exhaustion on large pockets (`search.blood`): when a query has many triangles (such as the 28-residue `1IEP + STI` pocket with `--group` on the 20.5k human proteome), sort query triangle probes by total matched posting-list frequency ascending (rarest/most specific triangles seeded first!) before applying the seed cap so large `--group` pocket queries return top hits instead of hitting the seed limit empty. Verify on `1IEP + STI --group` against the human proteome index.

## 2. Full Holo-Ligand ML Data-Leakage & Predictor-Inflation Study (`bench/run_holo_leakage_study.py` -> `bench/SPLIT_LEAKAGE.md`)
The truncated first pass only had 247 pockets (including buffers) inside the catalytic-site corpus. Build a dedicated **~800–1,200 holo protein-ligand PDB benchmark** spanning **15–20 distinct ligand/cofactor/drug classes** (`ATP/ADP`, kinase Type-I/II inhibitors, `NAD/NADP`, `FAD/FMN`, `SAM/SAH`, `HEM`, carbonic anhydrase sulfonamides, protease inhibitors, folate/methotrexate, nucleoside analogs, etc., fetched cleanly via RCSB Search API into `bench/data_holo/`, gitignored):
1. Compare 3 train/test splits (80/20, 5 seeds):
   - **Sequence-Disjoint (`< 30%` sequence identity)** via `foldseek`/`mmseqs` sequence alignment or exact SW identity check.
   - **Global-Fold-Disjoint (`Foldseek` `TM < 0.5` and `evalue > 1e-3`)**.
   - **`3dgrep audit-split` De-Leaked (`--min-matched 6 --max-rmsd 1.0`, buffer-filtered)**.
2. Report two headline tables in `bench/SPLIT_LEAKAGE.md`:
   - **Table 1 (Hidden 3D Pocket Leakage Rate):** Fraction of `<30%` sequence-disjoint and `Foldseek`-fold-disjoint holo test complexes that still share a `< 1.0 Å` (`>= 6` residue) 3D binding pocket with a same-ligand-class training complex, listing 5–10 concrete biological PDB pairs (`train_pdb`, `test_pdb`, ligand class, sequence identity %, Foldseek TM-score, and `3dgrep` functional RMSD).
   - **Table 2 (Downstream ML Metric Inflation):** Train a lightweight baseline ligand-class predictor on the `<30%` sequence-disjoint training set (e.g., pocket/sequence physicochemical composition + k-mer logistic/MLP or structural nearest-neighbor classifier in pure Python/numpy if present) and measure Top-1 / Macro-F1 accuracy on **3D-pocket-leaked test complexes** vs. **3D-pocket-disjoint test complexes**, quantifying how much leaked 3D binding sites inflate apparent generalization!

Re-verify `blood check` (0 warnings), `blood lint` (0 findings), `blood test`, and `blood test --seeds 0:200` before reporting back.
