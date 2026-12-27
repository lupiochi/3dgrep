# 3dgrep against Folddisco and Foldseek

Tables written by `python3 -I bench/run_folddisco_comparison.py`; the summary and the analysis are written by hand and kept by the script. Raw numbers: `bench/comparison.json` (not tracked).

<!-- hand:summary:begin (written by hand; run_folddisco_comparison.py keeps this block) -->

## Summary

Three tools, the same 256 and 1,000 mmCIF files, the same judge (`bench/scoring.py`), one machine. This is the Milestone 9 run: 3dgrep has a new index format (`3DGIDX04`), aligns on CA, CB and a functional-tip point per residue by default (`--atoms func`; `--atoms cacb` is the previous alignment), and has a calibrated partial-match mode (`--partial auto`). Every number below is in a table further down. The timings of section 6 were taken on mains power with Low Power Mode off; the accuracy experiments ran earlier the same night on battery, which does not affect them. The three new constants were fixed on development data before any held-out run (section 2).

**Where 3dgrep wins**

- **Convergent motifs.** With the trypsin triad as the query, 3dgrep finds every subtilisin (12/12 in Tier 1, 13/13 in Tier 2). Folddisco finds none in any of its four settings; Foldseek finds 2 to 4.
- **The triad in the larger corpus, which was a tie before.** With functional tips the first false positive of the Tier-2 triad query moves from rank 15 to rank 27: sensitivity up to the first false positive 0.96 (26 of 27) against 0.52 for the previous alignment, for Folddisco and for Foldseek, and false positives fall from 21 to 8.
- **The held-out half of the twelve M-CSA families, with partial matching.** `--partial auto` reaches 1.000 mean sensitivity up to the first false positive there (68 of 68 members, 10 false positives); Folddisco's default 0.985 (68 of 68, 149 false positives), `--confident` 0.885 (61 of 68, none).
- **Kinase states, with partial matching.** `--partial auto` finds 11/12 DFG-out and 8/13 DFG-in kinases with no wrong-state kinase and no non-kinase. Folddisco `--confident` finds 9/12 and 7/13, also clean; its default finds 10/12 and 10/13 together with 9 and 6 wrong-state kinases and 178 and 124 non-kinases.
- **Index build.** 1,000 structures in 0.67 s on 12 threads (4.37 s on one, 6.5 times), 1.3 GiB peak memory. Folddisco: 6.36 s and 8.4 GiB. The previous 3dgrep: 20.4 s and 4.4 GiB.
- **Query latency.** A whole query process takes 4 to 8 ms (p50) on either corpus. Folddisco takes 27 to 50 ms with 12 threads and 62 to 227 ms with one; Foldseek 0.6 to 2.1 s.
- **Footprint.** 2.2 MiB binary, 6,575 lines, no dependency outside the Blood standard library, and no structure file needed at query time.

**Where Folddisco wins**

- **The primary metric of experiment 2 over all twelve families.** Mean sensitivity up to the first false positive: Folddisco default 0.949, 3dgrep `--partial auto` 0.898, Folddisco `--confident` 0.832, 3dgrep default 0.783. Folddisco's default is ahead on the development half (0.912 against 0.796), mostly through one family: it ranks all ten protein tyrosine phosphatases first, where 3dgrep finds four. It pays with 583 false positives over the twelve queries against 12.
- **Precision of `--confident`.** One false positive over the twelve family queries (3dgrep default 8, `--partial auto` 12), none on the Tier-2 triad (3dgrep 8), none on the 3-residue zinc finger in Tier 2 (3dgrep 5), none on the held-out ligand pocket (3dgrep 73).
- **Index size.** 111 MiB against 211 MiB for 1,000 structures (114 against 216 KiB per structure). The gap was 7.4 times and is now 1.9 times.

**Where 3dgrep lost against its own previous version**

- **Queries are slower on the new index.** The twelve family queries on Tier 2: 7.9 ms (p50) and 16.4 ms (slowest) against 5.4 and 8.4 ms; 3dgrep's own search timer 3.7 against 1.7 ms. The ligand-pocket query: 133 against 94 ms, and 1.31 against 0.59 s with `--group`. The new postings name structures only, so the residues of a triangle are found again at query time.
- **`--partial auto` adds false positives where every residue was already matched.** The 4-residue zinc finger goes from 0 to 2 (Tier 1) and 0 to 8 (Tier 2) false positives, all ranked after the 25 fingers.

**Ties**

- The zinc-finger queries: every tool ranks all 25 fingers first, apart from Folddisco `--confident`, which misses one on the 4-residue query.
- Nine of the twelve families (trypsin, subtilisin, papain, carbonic anhydrase, thermolysin, carboxypeptidase A, lysozyme, RNase A, enolase): 3dgrep `--partial auto` and Folddisco's default have the same sensitivity up to the first false positive. 3dgrep is ahead on the class A beta-lactamases (1.00 against 0.91), Folddisco on triosephosphate isomerase (0.90 against 0.80) and the tyrosine phosphatases (1.00 against 0.40).

**Neutral and negative results**

- **Functional tips do not find more family members.** Under every-residue matching the mean of experiment 2 is 0.783 with or without tips, on both halves. What the tips change is the false positives (20 to 8) and, with partial matching, how many decoys the looser match lets in (78 to 12).
- **The miss penalty did nothing.** 0.25, 0.35 and 0.5 Å gave identical results in every arm on the development data. 0.35 was kept without evidence for it.
- **`--partial auto` did not become the default.** The rule set beforehand was that it must improve both sensitivity and precision on the development data. It raised sensitivity (0.819 to 0.864 over the nine development queries) and lowered precision (2 to 5 false positives), so the default stays every-residue matching and `--partial auto` is the recommended mode for family searches.
- **The specificity score (`--sort score`) is still no better than RMSD order**: 0.886 against 0.898.
- **`--plddt-weight` is implemented and unit-tested but not benchmarked**: the corpus is crystal structures, whose B-factors are not confidences.

**Folddisco's subtilisin miss (the angle-tolerance probe).** Widening Folddisco's distance tolerance alone (`-d 1.5 -a 5`) recovers no subtilisin. Leaving the angles unconstrained (`-a 180`) recovers 1CSE and 5 of the 12, with 12 to 15 false positives, at 42 to 45 ms against 30 ms. Reaching 10 or 11 of 12 also needs `--expand-radius`, and then 110 to 181 of the 256 structures are reported as false positives and a query takes 150 to 235 ms. The feature table in section 3 shows why: not one of the 12 subtilisin triads shares the query's bin for the torsion N–CA–CB–CB' on any of its three residue pairs. The hypothesis that angles tied to the backbone cause the miss is supported; relaxing them is not a usable fix.

**Foldseek** answers a different question. It ranks every family member first in experiment 2 (1.00 on all twelve), because family members share a fold, and it cannot find the subtilisins or tell DFG-in from DFG-out.

<!-- hand:summary:end -->

## 1. What was run

- date 2026-12-27; Darwin 27.2.0 arm64, Apple M4 Pro, 12 logical CPUs; Python 3.12.2; drawing from AC Power (77 % charge), Low Power Mode off while the timings of section 6 were taken
- **3dgrep** 0.1.0 (Blood, release build of this repository; blood 0.0.23 (#d1b78d0b, store vintage #ce5d0f30))
- **Folddisco** `c2da49dcce1f0492899166ba6a8963095b955583` (official macOS universal binary, `bench/bin/folddisco/`)
- **Foldseek** `da3e12287c662f91caa07313f83f6731b7ced430` (official macOS universal binary, `bench/bin/foldseek/`)
- **Tier 1**: the 256 structures of `bench/manifest.json`. **Tier 2**: those plus 744 more, 1000 in all, pinned by SHA-256 in `bench/mcsa_manifest.json`: serine_pa 13, serine_sb 12, hydrolase_sc 8, zinc_finger 25, kinase 20, decoy 178, mcsa_trypsin 1, mcsa_subtilisin 1, mcsa_papain 10, mcsa_carbonic_anhydrase 10, mcsa_thermolysin 8, mcsa_carboxypeptidase_a 8, mcsa_lysozyme_c 10, mcsa_rnase_a 10, mcsa_enolase 10, mcsa_beta_lactamase_a 10, mcsa_triosephosphate_isomerase 10, mcsa_tyrosine_phosphatase 10, kinase_dfg_out 7, decoy_t2 639.
- All three tools read the same flat folder of mmCIF files (hard links, `bench/index/flat_t1/`, `flat_t2/`). Accuracy runs use 12 threads.

Index commands (Tier 2, 12 threads):

    BLOOD_THREADS=12 3dgrep index bench/index/flat_t2 --out bench/index/t2_12/grep3d.3dg
    BLOOD_THREADS=12 bench/bin/3dgrep_m8 index bench/index/flat_t2 --out bench/index/m8/t2_12.3dg
    bench/bin/folddisco/bin/folddisco index -p bench/index/flat_t2 -i bench/index/t2_12/folddisco/index -t 12
    bench/bin/foldseek/bin/foldseek createdb bench/index/flat_t2 bench/index/t2_12/foldseek/db --threads 12 -v 1

Query commands:

| method | command line of the triad query on Tier 2 |
| --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | `BLOOD_THREADS=12 3dgrep query bench/index/t2_12/grep3d.3dg --structure bench/data_1k/structures/serine_pa/1SGT.cif --residues A:57,A:102,A:195 --atoms cacb --partial strict --max-hits 1000000 --json` |
| 3dgrep `--atoms func`, every residue (the default) | `BLOOD_THREADS=12 3dgrep query bench/index/t2_12/grep3d.3dg --structure bench/data_1k/structures/serine_pa/1SGT.cif --residues A:57,A:102,A:195 --atoms func --partial strict --max-hits 1000000 --json` |
| 3dgrep `--atoms func --partial auto` | `BLOOD_THREADS=12 3dgrep query bench/index/t2_12/grep3d.3dg --structure bench/data_1k/structures/serine_pa/1SGT.cif --residues A:57,A:102,A:195 --atoms func --partial auto --max-hits 1000000 --json` |
| Folddisco, default | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --per-structure --header` |
| Folddisco `-d 0.5 -a 5` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 -d 0.5 -a 5 --per-structure --header` |
| Folddisco `--confident` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --confident --per-structure --header` |
| Folddisco `--sensitive --max-node N` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --sensitive --max-node 3 --per-structure --header` |
| Foldseek, default (3Di+AA) | `bench/bin/foldseek/bin/foldseek easy-search bench/data_1k/structures/serine_pa/1SGT.cif bench/index/t2_12/foldseek/db bench/tmp/foldseek_run/out.m8 bench/tmp/foldseek_run/tmp --threads 12 -v 1` |
| Foldseek `--exhaustive-search 1` | `bench/bin/foldseek/bin/foldseek easy-search bench/data_1k/structures/serine_pa/1SGT.cif bench/index/t2_12/foldseek/db bench/tmp/foldseek_run/out.m8 bench/tmp/foldseek_run/tmp --threads 12 -v 1 --exhaustive-search 1` |

3dgrep is always given `--max-hits 1000000` so that its default cap of 50 printed hits does not cut a list. Its three rows spell out `--atoms` and `--partial`: `--atoms func --partial strict` is what the binary does with neither flag (the default), `--atoms cacb` is the alignment of the previous milestone on the new index, and `--partial auto` adds calibrated partial matches. `Folddisco -d 0.5 -a 5` is the setting of the Folddisco paper's benchmark; in this build those are also the defaults, and the two rows gave the same matches in the same order for every query of experiments 1 and 2. Foldseek searches with the whole query structure, since it has no notion of a motif; a hit list is put in bit-score order and the chains of one entry are merged.

### How a result is judged

- **Truth is annotation.** Family membership is the Pfam accession RCSB gives a structure (CATH for the two serine-protease clans of Tier 1); the catalytic residues of each family's query come from M-CSA; kinase states come from KLIFS. No search tool had a say, and the families, the reference structures and the query residues were fixed before any of the three tools was run on them.
- **Structure level** (all tables unless they say otherwise): the first match of a structure in the tool's own order stands for the structure. That is `folddisco query --per-structure`, 3dgrep's hit list with later hits of the same file dropped, and Foldseek's list with chains merged.
- A structure outside the positives with a match is a **false positive**. That includes the α/β-hydrolase controls: a match on a control is a false positive unless it is exactly on that structure's own hydrogen-bonded catalytic triad (then it is neutral; this never happens here). Where the triad of a positive structure is known, a match beside it is a false positive too.
- **Sensitivity up to the 1st FP** (ROC1): the share of the positives ranked ahead of the first false positive. A method that reports no false positive at all gets its recall.
- 3dgrep orders hits by RMSD when every residue is matched. Under `--atoms func` that is the weighted RMSD over CA, CB and the functional tip of each residue pair (the tip takes 0.2 of the pair's weight, CA and CB share the rest; a pair without a tip on either side falls back to CA and CB); under `--atoms cacb` it is the CA+CB RMSD of the previous milestone, which every hit also carries as `cacb_rmsd`. Under `--partial auto` the order is `eff_rmsd`: the RMSD plus 0.35 Å for each query residue left out. With a fixed `--coverage` it is residues matched, then RMSD. Folddisco orders by its `structure_score` (matched residues squared, times the square root of the length-penalised IDF, over 1 + RMSD); Foldseek by bit score.
- Each query's own structure is in the corpus and counts as one of its positives, for every tool.

## 2. How the tip weight, the miss penalty and the default mode were chosen

Two constants are new in this version: the share of a residue pair's alignment weight that goes to the functional tip (`--tip-weight`), and what a missing query residue adds to the RMSD when partial matches are ranked (`--miss-penalty`). A third choice is whether `--partial auto` is on by default. All three were settled on development data only, before any run on the six held-out families, on the DFG kinase set or on Tier 2:

- the twelve families were split in two by a rule that knows no result (the six names with the smallest SHA-256 are the development half): **development** carboxypeptidase_a, enolase, rnase_a, thermolysin, triosephosphate_isomerase, tyrosine_phosphatase;
- the development corpus is Tier 1 plus the members of those six families (312 structures): no Tier-2 decoy, no DFG-out kinase, and no member of a held-out family that is not already in Tier 1;
- the rule: the highest mean sensitivity up to the 1st FP over the nine development queries, then the highest average precision, then the fewest false positives.

Every setting tried, on the development data and nothing else: the six development family queries against the 312 structures that are Tier 1 plus the members of those six families, and the three queries of experiment 1 against Tier 1. Means of the sensitivity up to the 1st FP over the six family queries and over all nine queries, mean average precision over the nine, and members found and false positives summed over the nine. The rows in bold are the compiled defaults (every residue) and the `--partial auto` mode.

| tip weight | matching | six families: sensitivity up to the 1st FP | nine queries: sensitivity up to the 1st FP | nine queries: average precision | members found | false positives |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (`--atoms cacb`) | every residue | 0.729 | 0.815 | 0.819 | 116/132 | 7 |
| 0 (`--atoms cacb`) | auto, miss penalty 0.25 Å | 0.796 | 0.859 | 0.864 | 120/132 | 17 |
| 0 (`--atoms cacb`) | auto, miss penalty 0.35 Å | 0.796 | 0.859 | 0.864 | 120/132 | 17 |
| 0 (`--atoms cacb`) | auto, miss penalty 0.5 Å | 0.796 | 0.859 | 0.864 | 120/132 | 17 |
| 0 (`--atoms cacb`) | `--coverage 0.75` | 0.796 | 0.859 | 0.864 | 120/132 | 19 |
| **0.2** | **every residue** | **0.729** | **0.819** | **0.819** | **116/132** | **2** |
| 0.2 | auto, miss penalty 0.25 Å | 0.796 | 0.864 | 0.864 | 120/132 | 5 |
| **0.2** | **auto, miss penalty 0.35 Å** | **0.796** | **0.864** | **0.864** | **120/132** | **5** |
| 0.2 | auto, miss penalty 0.5 Å | 0.796 | 0.864 | 0.864 | 120/132 | 5 |
| 0.2 | `--coverage 0.75` | 0.796 | 0.864 | 0.864 | 120/132 | 7 |
| 0.3333 | every residue | 0.729 | 0.819 | 0.819 | 116/132 | 1 |
| 0.3333 | auto, miss penalty 0.25 Å | 0.779 | 0.853 | 0.853 | 119/132 | 4 |
| 0.3333 | auto, miss penalty 0.35 Å | 0.779 | 0.853 | 0.853 | 119/132 | 4 |
| 0.3333 | auto, miss penalty 0.5 Å | 0.779 | 0.853 | 0.853 | 119/132 | 4 |
| 0.3333 | `--coverage 0.75` | 0.796 | 0.864 | 0.864 | 120/132 | 5 |
| 0.5 | every residue | 0.713 | 0.808 | 0.808 | 115/132 | 0 |
| 0.5 | auto, miss penalty 0.25 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.5 | auto, miss penalty 0.35 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.5 | auto, miss penalty 0.5 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.5 | `--coverage 0.75` | 0.779 | 0.853 | 0.853 | 119/132 | 4 |
| 0.6667 | every residue | 0.696 | 0.797 | 0.797 | 114/132 | 0 |
| 0.6667 | auto, miss penalty 0.25 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.6667 | auto, miss penalty 0.35 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.6667 | auto, miss penalty 0.5 Å | 0.779 | 0.853 | 0.853 | 119/132 | 2 |
| 0.6667 | `--coverage 0.75` | 0.779 | 0.853 | 0.853 | 119/132 | 4 |

The nine development queries under the previous method and the two chosen settings: sensitivity up to the 1st FP (members found / members, + false positives), then the first false positive.

| query | kind | CA+CB, every residue | tip weight 0.2, every residue | tip weight 0.2, `--partial auto` |
| --- | --- | --- | --- | --- |
| thermolysin | family | 0.88 (7/8, +0); none | 0.88 (7/8, +0); none | 0.88 (7/8, +1); 1FIN (other, rank 8, 1.061 Å) |
| carboxypeptidase_a | family | 1.00 (8/8, +0); none | 1.00 (8/8, +0); none | 1.00 (8/8, +0); none |
| rnase_a | family | 0.50 (5/10, +0); none | 0.50 (5/10, +0); none | 0.70 (7/10, +0); none |
| enolase | family | 1.00 (11/11, +0); none | 1.00 (11/11, +0); none | 1.00 (11/11, +0); none |
| triosephosphate_isomerase | family | 0.80 (8/10, +0); none | 0.80 (8/10, +0); none | 0.80 (8/10, +0); none |
| tyrosine_phosphatase | family | 0.20 (2/10, +0); none | 0.20 (2/10, +0); none | 0.40 (4/10, +0); none |
| serine_triad | experiment 1 | 0.96 (25/25, +6); 1LPB (control, rank 25, 0.850 Å) | 1.00 (25/25, +2); 1LPB (control, rank 26, 1.271 Å) | 1.00 (25/25, +2); 1LPB (control, rank 26, 1.271 Å) |
| zinc_finger_4 | experiment 1 | 1.00 (25/25, +0); none | 1.00 (25/25, +0); none | 1.00 (25/25, +2); 4G26 (other, rank 26, 0.532 Å) |
| zinc_finger_3 | experiment 1 | 1.00 (25/25, +1); 5YZP (other, rank 26, 0.805 Å) | 1.00 (25/25, +0); none | 1.00 (25/25, +0); none |

## 3. Experiment 1: discrete and partial motifs (Folddisco Fig. 1d)

### Serine peptidase triad, Tier 1 (256 structures)

`1SGT` `A:57,A:102,A:195`. Positives: 25 structures of the PA clan (trypsin fold, homologous to the query) and the SB clan (subtilisin fold: the same triad arrived at independently). Controls: 8 α/β hydrolases.

| method | PA clan (homologous) | SB clan (convergent) | positives found | false positives | precision | recall | F1 | precision@25 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 13/13 | 12/12 | 25/25 | 6 | 81% | 100% | 0.89 | 0.96 | 0.96 (24/25) | 1LPB (control, rank 25, 0.850 Å) |
| 3dgrep `--atoms func`, every residue (the default) | 13/13 | 12/12 | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 | 1.00 (25/25) | 1LPB (control, rank 26, 1.271 Å) |
| 3dgrep `--atoms func --partial auto` | 13/13 | 12/12 | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 | 1.00 (25/25) | 1LPB (control, rank 26, 1.271 Å) |
| Folddisco, default | 13/13 | 0/12 | 13/25 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (13/25) | none |
| Folddisco `-d 0.5 -a 5` | 13/13 | 0/12 | 13/25 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (13/25) | none |
| Folddisco `--confident` | 13/13 | 0/12 | 13/25 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (13/25) | none |
| Folddisco `--sensitive --max-node N` | 13/13 | 0/12 | 13/25 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (13/25) | none |
| Foldseek, default (3Di+AA) | 13/13 | 2/12 | 15/25 | 38 | 28% | 60% | 0.38 | 0.52 | 0.52 (13/25) | 3CQN (other, rank 14, 10 bits) |
| Foldseek `--exhaustive-search 1` | 13/13 | 4/12 | 17/25 | 42 | 29% | 68% | 0.40 | 0.52 | 0.52 (13/25) | 3CQN (other, rank 14, 10 bits) |
| Folddisco, default, re-ranked by RMSD | 13/13 | 0/12 | 13/25 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (13/25) | none |

Match level (one row per reported match; Foldseek reports chains, not motif matches):

| method | matches | on the site of a positive | of those, further matches of a structure already found | false: beside the known triad of a positive | false: on a control structure | false: on another structure | neutral | precision over matches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 35 | 28 | 3 | 0 | 2 | 5 | 0 | 80% |
| 3dgrep `--atoms func`, every residue (the default) | 31 | 28 | 3 | 0 | 2 | 1 | 0 | 90% |
| 3dgrep `--atoms func --partial auto` | 31 | 28 | 3 | 0 | 2 | 1 | 0 | 90% |
| Folddisco, default | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `-d 0.5 -a 5` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--confident` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--sensitive --max-node N` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |

What each method reports on the eight α/β-hydrolase controls:

| method | matches on control structures | counted as |
| --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 1LPB B:75 B:105 B:110 0.850 Å; 1LPB B:203 B:225 B:218 1.094 Å | false positive |
| 3dgrep `--atoms func`, every residue (the default) | 1LPB B:75 B:105 B:110 1.271 Å; 1LPB B:203 B:225 B:218 1.472 Å | false positive |
| 3dgrep `--atoms func --partial auto` | 1LPB B:75 B:105 B:110 1.271 Å; 1LPB B:203 B:225 B:218 1.472 Å | false positive |
| Folddisco, default | no match on a control | - |
| Folddisco `-d 0.5 -a 5` | no match on a control | - |
| Folddisco `--confident` | no match on a control | - |
| Folddisco `--sensitive --max-node N` | no match on a control | - |
| Foldseek, default (3Di+AA) | no match on a control | - |
| Foldseek `--exhaustive-search 1` | no match on a control | - |

### Serine peptidase triad, Tier 2 (1000 structures)

`1SGT` `A:57,A:102,A:195`. Positives: 27 structures of the PA clan (trypsin fold, homologous to the query) and the SB clan (subtilisin fold: the same triad arrived at independently). Controls: 8 α/β hydrolases.

| method | PA clan (homologous) | SB clan (convergent) | positives found | false positives | precision | recall | F1 | precision@27 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 14/14 | 13/13 | 27/27 | 21 | 56% | 100% | 0.72 | 0.89 | 0.52 (14/27) | 3MD1 (other, rank 15, 0.672 Å) |
| 3dgrep `--atoms func`, every residue (the default) | 14/14 | 13/13 | 27/27 | 8 | 77% | 100% | 0.87 | 0.96 | 0.96 (26/27) | 3MD1 (other, rank 27, 0.941 Å) |
| 3dgrep `--atoms func --partial auto` | 14/14 | 13/13 | 27/27 | 8 | 77% | 100% | 0.87 | 0.96 | 0.96 (26/27) | 3MD1 (other, rank 27, 0.941 Å) |
| Folddisco, default | 14/14 | 0/13 | 14/27 | 6 | 70% | 52% | 0.60 | 0.52 | 0.52 (14/27) | 3II2 (other, rank 15, 0.069 Å) |
| Folddisco `-d 0.5 -a 5` | 14/14 | 0/13 | 14/27 | 6 | 70% | 52% | 0.60 | 0.52 | 0.52 (14/27) | 3II2 (other, rank 15, 0.069 Å) |
| Folddisco `--confident` | 14/14 | 0/13 | 14/27 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (14/27) | none |
| Folddisco `--sensitive --max-node N` | 14/14 | 0/13 | 14/27 | 0 | 100% | 52% | 0.68 | 0.52 | 0.52 (14/27) | none |
| Foldseek, default (3Di+AA) | 14/14 | 2/13 | 16/27 | 118 | 12% | 59% | 0.20 | 0.52 | 0.52 (14/27) | 4Q63 (other, rank 15, 23 bits) |
| Foldseek `--exhaustive-search 1` | 14/14 | 2/13 | 16/27 | 123 | 12% | 59% | 0.19 | 0.52 | 0.52 (14/27) | 4Q63 (other, rank 15, 23 bits) |
| Folddisco, default, re-ranked by RMSD | 14/14 | 0/13 | 14/27 | 6 | 70% | 52% | 0.60 | 0.52 | 0.04 (1/27) | 3II2 (other, rank 2, 0.069 Å) |

Match level (one row per reported match; Foldseek reports chains, not motif matches):

| method | matches | on the site of a positive | of those, further matches of a structure already found | false: beside the known triad of a positive | false: on a control structure | false: on another structure | neutral | precision over matches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 57 | 30 | 3 | 0 | 2 | 25 | 0 | 53% |
| 3dgrep `--atoms func`, every residue (the default) | 41 | 30 | 3 | 0 | 2 | 9 | 0 | 73% |
| 3dgrep `--atoms func --partial auto` | 41 | 30 | 3 | 0 | 2 | 9 | 0 | 73% |
| Folddisco, default | 23 | 17 | 3 | 0 | 0 | 6 | 0 | 74% |
| Folddisco `-d 0.5 -a 5` | 23 | 17 | 3 | 0 | 0 | 6 | 0 | 74% |
| Folddisco `--confident` | 17 | 17 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--sensitive --max-node N` | 17 | 17 | 3 | 0 | 0 | 0 | 0 | 100% |

What each method reports on the eight α/β-hydrolase controls:

| method | matches on control structures | counted as |
| --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 1LPB B:75 B:105 B:110 0.850 Å; 1LPB B:203 B:225 B:218 1.094 Å | false positive |
| 3dgrep `--atoms func`, every residue (the default) | 1LPB B:75 B:105 B:110 1.271 Å; 1LPB B:203 B:225 B:218 1.472 Å | false positive |
| 3dgrep `--atoms func --partial auto` | 1LPB B:75 B:105 B:110 1.271 Å; 1LPB B:203 B:225 B:218 1.472 Å | false positive |
| Folddisco, default | no match on a control | - |
| Folddisco `-d 0.5 -a 5` | no match on a control | - |
| Folddisco `--confident` | no match on a control | - |
| Folddisco `--sensitive --max-node N` | no match on a control | - |
| Foldseek, default (3Di+AA) | no match on a control | - |
| Foldseek `--exhaustive-search 1` | no match on a control | - |

### Cys2His2 zinc finger, four residues, Tier 1

`1G2F` `F:207,F:212,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| 3dgrep `--atoms func`, every residue (the default) | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| 3dgrep `--atoms func --partial auto` | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 4G26 (other, rank 26, 0.532 Å) |
| Folddisco, default | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 1RK6 (other, rank 26, 1.845 Å) |
| Folddisco `-d 0.5 -a 5` | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 1RK6 (other, rank 26, 1.845 Å) |
| Folddisco `--confident` | 24/25 | 0 | 100% | 96% | 0.98 | 0.96 (24/25) | none |
| Folddisco `--sensitive --max-node N` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Foldseek, default (3Di+AA) | 25/25 | 6 | 81% | 100% | 0.89 | 1.00 (25/25) | 4DZD (other, rank 26, 14 bits) |
| Foldseek `--exhaustive-search 1` | 25/25 | 24 | 51% | 100% | 0.68 | 1.00 (25/25) | 1RUT (other, rank 26, 15 bits) |
| Folddisco, default, re-ranked by RMSD | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 3IHU (other, rank 26, 0.558 Å) |

Matches by the order of the matched residues along the chain (the query's residues are in rising order):

| method | same order as the query | reversed order | another order | across chains |
| --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| 3dgrep `--atoms func`, every residue (the default) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| 3dgrep `--atoms func --partial auto` | 136 true in 25 structures, 1 false | 0 | 56 true in 22 structures, 1 false | 0 |
| Folddisco, default | 114 true in 25 structures, 1 false | 0 | 0 true in 0 structures, 1 false | 0 |
| Folddisco `-d 0.5 -a 5` | 114 true in 25 structures, 1 false | 0 | 0 true in 0 structures, 1 false | 0 |
| Folddisco `--confident` | 84 true in 24 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, four residues, Tier 2

`1G2F` `F:207,F:212,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 25/25 | 1 | 96% | 100% | 0.98 | 1.00 (25/25) | 3NIS (other, rank 26, 1.376 Å) |
| 3dgrep `--atoms func`, every residue (the default) | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| 3dgrep `--atoms func --partial auto` | 25/25 | 8 | 76% | 100% | 0.86 | 1.00 (25/25) | 4G26 (other, rank 26, 0.532 Å) |
| Folddisco, default | 25/25 | 14 | 64% | 100% | 0.78 | 1.00 (25/25) | 1H8P (other, rank 26, 1.291 Å) |
| Folddisco `-d 0.5 -a 5` | 25/25 | 14 | 64% | 100% | 0.78 | 1.00 (25/25) | 1H8P (other, rank 26, 1.291 Å) |
| Folddisco `--confident` | 24/25 | 0 | 100% | 96% | 0.98 | 0.96 (24/25) | none |
| Folddisco `--sensitive --max-node N` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Foldseek, default (3Di+AA) | 25/25 | 20 | 56% | 100% | 0.71 | 1.00 (25/25) | 5D0I (other, rank 26, 20 bits) |
| Foldseek `--exhaustive-search 1` | 25/25 | 42 | 37% | 100% | 0.54 | 1.00 (25/25) | 5D0I (other, rank 26, 20 bits) |
| Folddisco, default, re-ranked by RMSD | 25/25 | 14 | 64% | 100% | 0.78 | 0.40 (10/25) | 3KXQ (other, rank 11, 0.251 Å) |

Matches by the order of the matched residues along the chain (the query's residues are in rising order):

| method | same order as the query | reversed order | another order | across chains |
| --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 1 false | 0 |
| 3dgrep `--atoms func`, every residue (the default) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| 3dgrep `--atoms func --partial auto` | 136 true in 25 structures, 4 false | 0 | 56 true in 22 structures, 8 false | 0 |
| Folddisco, default | 114 true in 25 structures, 15 false | 0 | 0 true in 0 structures, 3 false | 0 |
| Folddisco `-d 0.5 -a 5` | 114 true in 25 structures, 15 false | 0 | 0 true in 0 structures, 3 false | 0 |
| Folddisco `--confident` | 84 true in 24 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, three of the four residues (partial motif), Tier 1

`1G2F` `F:207,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 25/25 | 1 | 96% | 100% | 0.98 | 1.00 (25/25) | 5YZP (other, rank 26, 0.805 Å) |
| 3dgrep `--atoms func`, every residue (the default) | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| 3dgrep `--atoms func --partial auto` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Folddisco, default | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 1RK6 (other, rank 26, 0.387 Å) |
| Folddisco `-d 0.5 -a 5` | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 1RK6 (other, rank 26, 0.387 Å) |
| Folddisco `--confident` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Folddisco `--sensitive --max-node N` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Foldseek, default (3Di+AA) | 25/25 | 6 | 81% | 100% | 0.89 | 1.00 (25/25) | 4DZD (other, rank 26, 14 bits) |
| Foldseek `--exhaustive-search 1` | 25/25 | 24 | 51% | 100% | 0.68 | 1.00 (25/25) | 1RUT (other, rank 26, 15 bits) |
| Folddisco, default, re-ranked by RMSD | 25/25 | 2 | 93% | 100% | 0.96 | 1.00 (25/25) | 1RK6 (other, rank 26, 0.387 Å) |

Matches by the order of the matched residues along the chain (the query's residues are in rising order):

| method | same order as the query | reversed order | another order | across chains |
| --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 118 true in 25 structures, 0 false | 0 | 65 true in 23 structures, 1 false | 1 true in 1 structures, 0 false |
| 3dgrep `--atoms func`, every residue (the default) | 118 true in 25 structures, 0 false | 0 | 65 true in 23 structures, 0 false | 1 true in 1 structures, 0 false |
| 3dgrep `--atoms func --partial auto` | 118 true in 25 structures, 0 false | 0 | 65 true in 23 structures, 0 false | 1 true in 1 structures, 0 false |
| Folddisco, default | 113 true in 25 structures, 2 false | 0 | 0 | 0 |
| Folddisco `-d 0.5 -a 5` | 113 true in 25 structures, 2 false | 0 | 0 | 0 |
| Folddisco `--confident` | 102 true in 25 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, three of the four residues (partial motif), Tier 2

`1G2F` `F:207,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 25/25 | 7 | 78% | 100% | 0.88 | 1.00 (25/25) | 1PI1 (other, rank 26, 0.526 Å) |
| 3dgrep `--atoms func`, every residue (the default) | 25/25 | 5 | 83% | 100% | 0.91 | 1.00 (25/25) | 1VZI (other, rank 26, 0.774 Å) |
| 3dgrep `--atoms func --partial auto` | 25/25 | 5 | 83% | 100% | 0.91 | 1.00 (25/25) | 1VZI (other, rank 26, 0.774 Å) |
| Folddisco, default | 25/25 | 14 | 64% | 100% | 0.78 | 1.00 (25/25) | 4HEI (other, rank 26, 0.377 Å) |
| Folddisco `-d 0.5 -a 5` | 25/25 | 14 | 64% | 100% | 0.78 | 1.00 (25/25) | 4HEI (other, rank 26, 0.377 Å) |
| Folddisco `--confident` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Folddisco `--sensitive --max-node N` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| Foldseek, default (3Di+AA) | 25/25 | 20 | 56% | 100% | 0.71 | 1.00 (25/25) | 5D0I (other, rank 26, 20 bits) |
| Foldseek `--exhaustive-search 1` | 25/25 | 42 | 37% | 100% | 0.54 | 1.00 (25/25) | 5D0I (other, rank 26, 20 bits) |
| Folddisco, default, re-ranked by RMSD | 25/25 | 14 | 64% | 100% | 0.78 | 0.68 (17/25) | 6R7V (other, rank 18, 0.186 Å) |

Matches by the order of the matched residues along the chain (the query's residues are in rising order):

| method | same order as the query | reversed order | another order | across chains |
| --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 118 true in 25 structures, 2 false | 0 true in 0 structures, 1 false | 65 true in 23 structures, 8 false | 1 true in 1 structures, 0 false |
| 3dgrep `--atoms func`, every residue (the default) | 118 true in 25 structures, 2 false | 0 | 65 true in 23 structures, 6 false | 1 true in 1 structures, 0 false |
| 3dgrep `--atoms func --partial auto` | 118 true in 25 structures, 2 false | 0 | 65 true in 23 structures, 6 false | 1 true in 1 structures, 0 false |
| Folddisco, default | 113 true in 25 structures, 17 false | 0 true in 0 structures, 1 false | 0 | 0 |
| Folddisco `-d 0.5 -a 5` | 113 true in 25 structures, 17 false | 0 true in 0 structures, 1 false | 0 | 0 |
| Folddisco `--confident` | 102 true in 25 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Folddisco's distance and angle tolerances on the triad query

`1SGT` `A:57,A:102,A:195` against the Tier-1 Folddisco index, 12 threads. Structure level, judged as in the triad table above; *structures reported* counts every structure with a match; the time is the whole command, median of 5 runs after one unmeasured.

| setting | structures reported | PA clan found | SB clan found | 1CSE found | false positives | precision | sensitivity up to the 1st FP | first false positive | process ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Folddisco default (`-d 0.5 -a 5`) | 13 | 13/13 | 0/12 | no | 0 | 100% | 0.52 (13/25) | none | 29.87 |
| Folddisco `-d 1.5 -a 5` (wide distance) | 16 | 13/13 | 0/12 | no | 3 | 81% | 0.52 (13/25) | 5V7M (other, rank 14, 0.636 Å) | 32.90 |
| Folddisco `-d 1.5 -a 5 --expand-radius 7` (wide distance, every feature may move at once) | 17 | 13/13 | 0/12 | no | 4 | 76% | 0.52 (13/25) | 5V7M (other, rank 14, 0.636 Å) | 33.08 |
| Folddisco `-d 0.5 -a 180` (angles unconstrained) | 30 | 13/13 | 5/12 | yes | 12 | 60% | 0.56 (14/25) | 1EA5 (control, rank 15, 1.351 Å) | 41.53 |
| Folddisco `-d 1.5 -a 180` (wide distance, angles unconstrained) | 33 | 13/13 | 5/12 | yes | 15 | 55% | 0.56 (14/25) | 1EA5 (control, rank 15, 1.351 Å) | 45.45 |
| Folddisco `-d 1.5 -a 180 --expand-radius 2` | 137 | 13/13 | 10/12 | yes | 110 | 17% | 0.84 (21/25) | 1EA5 (control, rank 22, 1.351 Å) | 149.9 |
| Folddisco `-d 0.5 -a 180 --expand-radius 5` | 202 | 13/13 | 11/12 | yes | 174 | 12% | 0.60 (15/25) | 1LPB (control, rank 16, 0.849 Å) | 234.7 |
| Folddisco `-d 1.5 -a 180 --expand-radius 7` | 209 | 13/13 | 11/12 | yes | 181 | 12% | 0.56 (14/25) | 1RK6 (other, rank 15, 1.077 Å) | 218.1 |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 31 | 13/13 | 12/12 | yes | 6 | 81% | 0.96 (24/25) | 1LPB (control, rank 25, 0.850 Å) | 6.39 |
| 3dgrep `--atoms func`, every residue (the default) | 27 | 13/13 | 12/12 | yes | 2 | 93% | 1.00 (25/25) | 1LPB (control, rank 26, 1.271 Å) | 6.40 |

Why: the five geometric features Folddisco's default hash stores for a residue pair (`get_pdb_tr_feature` and `pdb_tr.rs` of its source: both distances in steps of 1.2 Å, each angle as a sine and a cosine in four steps), computed here from the mmCIF atoms for the catalytic triad of the query and of every triad `bench/run_benchmark.py` finds in the two clans (PA clan: 15 triads in 12 structures, SB clan: 12 triads in 12 structures). Per pair of the triad and per feature: the query's value, then for each clan the typical value (median distance, circular mean angle) and how many triads fall in the query's bin. A pair is found by an exact probe only when all five features are in the query's bins.

| pair | feature | query | PA clan: typical | PA clan: in the query's bin | SB clan: typical | SB clan: in the query's bin |
| --- | --- | --- | --- | --- | --- | --- |
| his-acid | CA-CA distance | 6.6 Å | 6.4 Å | 15/15 | 7.4 Å | 9/12 |
|  | CB-CB distance | 5.9 Å | 5.8 Å | 15/15 | 6.1 Å | 9/12 |
|  | angle between CA1→CB1 and CA2→CB2 | 33° | 32° | 15/15 | 141° | 0/12 |
|  | torsion N1-CA1-CB1-CB2 | -7° | -8° | 15/15 | 112° | 0/12 |
|  | torsion CB1-CB2-CA2-N2 | -138° | -143° | 15/15 | 178° | 3/12 |
|  | **all five features** |  |  | **15/15** |  | **0/12** |
| his-ser | CA-CA distance | 8.3 Å | 8.3 Å | 15/15 | 8.5 Å | 9/12 |
|  | CB-CB distance | 6.7 Å | 6.7 Å | 15/15 | 6.7 Å | 12/12 |
|  | angle between CA1→CB1 and CA2→CB2 | 100° | 91° | 10/15 | 87° | 4/12 |
|  | torsion N1-CA1-CB1-CB2 | 84° | 81° | 15/15 | -165° | 0/12 |
|  | torsion CB1-CB2-CA2-N2 | -165° | -175° | 13/15 | 172° | 5/12 |
|  | **all five features** |  |  | **10/15** |  | **0/12** |
| acid-ser | CA-CA distance | 10.1 Å | 10.0 Å | 13/15 | 10.0 Å | 11/12 |
|  | CB-CB distance | 9.0 Å | 8.6 Å | 10/15 | 8.4 Å | 3/12 |
|  | angle between CA1→CB1 and CA2→CB2 | 98° | 94° | 13/15 | 112° | 12/12 |
|  | torsion N1-CA1-CB1-CB2 | 172° | 165° | 15/15 | -124° | 0/12 |
|  | torsion CB1-CB2-CA2-N2 | -163° | -162° | 15/15 | -159° | 11/12 |
|  | **all five features** |  |  | **8/15** |  | **0/12** |

## 4. Experiment 2: twelve M-CSA catalytic sites (Folddisco Fig. 1g)

Tier 2 (1000 structures). Each query is the catalytic site of the M-CSA reference structure of one family; the positives are the structures carrying that family's Pfam accession. For the trypsin and subtilisin queries the other clan is neutral (the same triad in another fold is neither asked for nor wrong).

Sensitivity up to the first false positive, per query (structure level):

| family (query structure: residues) | members | 3dgrep `--atoms cacb`, every residue (the previous method) | 3dgrep `--atoms func`, every residue (the default) | 3dgrep `--atoms func --partial auto` | Folddisco, default | Folddisco `--confident` | Folddisco `--sensitive --max-node N` | Foldseek, default (3Di+AA) | Foldseek `--exhaustive-search 1` | Folddisco, default, re-ranked by RMSD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) (1PQ5: HIS56 ASP99 SER195) | 14 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.21 |
| SB clan serine peptidase (subtilisin) (1S01: ASP32 HIS64 ASN155 SER221) | 13 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 |
| Papain-family cysteine peptidase (1KHQ: GLN19 CYS25 HIS159 ASN175) | 10 | 0.50 | 0.50 | 1.00 | 1.00 | 0.50 | 0.50 | 1.00 | 1.00 | 1.00 |
| Alpha carbonic anhydrase (1CA2: HIS94 HIS96 GLU106 HIS119 THR199) | 10 | 0.90 | 0.90 | 1.00 | 1.00 | 1.00 | 0.90 | 1.00 | 1.00 | 0.10 |
| Thermolysin-like zinc metallopeptidase (1KEI: HIS142 GLU143 HIS146 GLU166 HIS231) | 8 | 0.88 | 0.88 | 0.88 | 0.88 | 0.88 | 0.88 | 1.00 | 1.00 | 0.12 |
| Carboxypeptidase A zinc peptidase (1M4L: HIS69 GLU72 ARG127 HIS196 GLU270) | 8 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.12 |
| C-type lysozyme (glycoside hydrolase family 22) (1DPX: GLU35 ASN46 ASP52 ASN59) | 10 | 0.80 | 0.80 | 1.00 | 1.00 | 0.90 | 1.00 | 1.00 | 1.00 | 0.10 |
| Pancreatic ribonuclease (RNase A) (1RUV: HIS12 LYS41 HIS119 ASP121) | 10 | 0.50 | 0.50 | 0.70 | 0.70 | 0.60 | 0.60 | 1.00 | 1.00 | 0.20 |
| Enolase (7ENL: GLU168 GLU211 LYS345 HIS373 LYS396) | 11 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.82 |
| Class A serine beta-lactamase (1BTL: SER70 LYS73 SER130 GLU166 LYS234) | 11 | 0.82 | 0.82 | 1.00 | 0.91 | 0.91 | 0.82 | 1.00 | 1.00 | 0.09 |
| Triosephosphate isomerase (1TPH: ASN11 LYS13 HIS95 GLU97 GLU165) | 10 | 0.80 | 0.80 | 0.80 | 0.90 | 0.80 | 0.80 | 1.00 | 1.00 | 0.10 |
| Protein tyrosine phosphatase (PTP1B) (1BZC: ASP181 CYS215 ARG221 SER222 GLN262) | 10 | 0.20 | 0.20 | 0.40 | 1.00 | 0.40 | 0.20 | 1.00 | 1.00 | 0.10 |
| **mean of the 12** |  | **0.78** | **0.78** | **0.90** | **0.95** | **0.83** | **0.81** | **1.00** | **1.00** | **0.32** |
| **mean of the 6 development families** |  | **0.73** | **0.73** | **0.80** | **0.91** | **0.78** | **0.75** | **1.00** | **1.00** | **0.24** |
| **mean of the 6 held-out families** |  | **0.84** | **0.84** | **1.00** | **0.98** | **0.88** | **0.87** | **1.00** | **1.00** | **0.40** |
| queries with all members ahead of the first FP |  | 4 | 4 | 8 | 8 | 5 | 5 | 12 | 12 | 1 |

F1 (structure level), precision and recall under each method's own cut-off:

| family: F1 (members found / members, + false positives) | 3dgrep `--atoms cacb`, every residue (the previous method) | 3dgrep `--atoms func`, every residue (the default) | 3dgrep `--atoms func --partial auto` | Folddisco, default | Folddisco `--confident` | Folddisco `--sensitive --max-node N` | Foldseek, default (3Di+AA) | Foldseek `--exhaustive-search 1` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | 0.58 (14/14, +20) | 0.78 (14/14, +8) | 0.78 (14/14, +8) | 0.76 (14/14, +9) | 1.00 (14/14, +0) | 1.00 (14/14, +0) | 0.24 (14/14, +89) | 0.24 (14/14, +90) |
| SB clan serine peptidase (subtilisin) | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 0.70 (13/13, +11) | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 0.21 (13/13, +96) | 0.21 (13/13, +100) |
| Papain-family cysteine peptidase | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 1.00 (10/10, +0) | 0.65 (10/10, +11) | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 0.19 (10/10, +84) | 0.14 (10/10, +120) |
| Alpha carbonic anhydrase | 0.95 (9/10, +0) | 0.95 (9/10, +0) | 1.00 (10/10, +0) | 0.43 (10/10, +26) | 1.00 (10/10, +0) | 0.95 (9/10, +0) | 0.15 (10/10, +117) | 0.14 (10/10, +119) |
| Thermolysin-like zinc metallopeptidase | 0.93 (7/8, +0) | 0.93 (7/8, +0) | 0.88 (7/8, +1) | 0.09 (7/8, +134) | 0.88 (7/8, +1) | 0.74 (7/8, +4) | 0.12 (8/8, +117) | 0.11 (8/8, +133) |
| Carboxypeptidase A zinc peptidase | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 0.30 (8/8, +37) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 0.11 (8/8, +132) | 0.10 (8/8, +143) |
| C-type lysozyme (glycoside hydrolase family 22) | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.91 (10/10, +2) | 0.49 (10/10, +21) | 0.95 (9/10, +0) | 1.00 (10/10, +0) | 0.69 (10/10, +9) | 0.50 (10/10, +20) |
| Pancreatic ribonuclease (RNase A) | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 0.78 (7/10, +1) | 0.32 (9/10, +37) | 0.75 (6/10, +0) | 0.75 (6/10, +0) | 0.14 (10/10, +122) | 0.13 (10/10, +130) |
| Enolase | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 0.36 (11/11, +39) | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 0.11 (11/11, +173) | 0.10 (11/11, +201) |
| Class A serine beta-lactamase | 0.90 (9/11, +0) | 0.90 (9/11, +0) | 1.00 (11/11, +0) | 0.24 (11/11, +71) | 0.95 (10/11, +0) | 0.86 (9/11, +1) | 0.11 (11/11, +178) | 0.10 (11/11, +195) |
| Triosephosphate isomerase | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.38 (9/10, +28) | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.11 (10/10, +163) | 0.10 (10/10, +179) |
| Protein tyrosine phosphatase (PTP1B) | 0.33 (2/10, +0) | 0.33 (2/10, +0) | 0.57 (4/10, +0) | 0.11 (10/10, +159) | 0.57 (4/10, +0) | 0.33 (2/10, +0) | 0.08 (10/10, +238) | 0.07 (10/10, +262) |
| **mean F1** | **0.82** | **0.83** | **0.90** | **0.40** | **0.89** | **0.85** | **0.19** | **0.16** |
| mean precision | 95% | 97% | 93% | 28% | 99% | 96% | 11% | 9% |
| mean recall | 78% | 78% | 90% | 97% | 83% | 81% | 100% | 100% |

First false positive of each query:

| family | 3dgrep `--atoms cacb`, every residue (the previous method) | 3dgrep `--atoms func`, every residue (the default) | 3dgrep `--atoms func --partial auto` | Folddisco, default | Folddisco `--confident` | Foldseek, default (3Di+AA) |
| --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | 2G7Z (other, rank 15, 0.622 Å) | 3MD1 (other, rank 15, 0.986 Å) | 3MD1 (other, rank 15, 0.986 Å) | 3II2 (other, rank 15, 0.099 Å) | none | 4Q63 (other, rank 15, 32 bits) |
| SB clan serine peptidase (subtilisin) | none | none | none | 1X9Z (other, rank 14, 1.112 Å) | none | 4RSH (other, rank 14, 31 bits) |
| Papain-family cysteine peptidase | none | none | none | 1LPB (other, rank 11, 0.865 Å) | none | 2X4J (other, rank 11, 23 bits) |
| Alpha carbonic anhydrase | none | none | none | 3CT6 (other, rank 11, 1.145 Å) | none | 2E12 (other, rank 11, 17 bits) |
| Thermolysin-like zinc metallopeptidase | none | none | 1FIN (other, rank 8, 1.061 Å) | 2V27 (other, rank 8, 1.349 Å) | 1FIN (other, rank 8, 0.769 Å) | 2E12 (other, rank 9, 18 bits) |
| Carboxypeptidase A zinc peptidase | none | none | none | 6NIF (other, rank 9, 0.800 Å) | none | 5TC6 (other, rank 9, 44 bits) |
| C-type lysozyme (glycoside hydrolase family 22) | none | none | 6A6F (other, rank 11, 0.853 Å) | 2QYZ (other, rank 11, 0.966 Å) | none | 4MLM (other, rank 11, 15 bits) |
| Pancreatic ribonuclease (RNase A) | none | none | 3UV1 (other, rank 8, 1.008 Å) | 2WBS (other, rank 8, 1.498 Å) | none | 2WKD (other, rank 11, 19 bits) |
| Enolase | none | none | none | 5W87 (other, rank 12, 1.297 Å) | none | 4Y9M (other, rank 12, 70 bits) |
| Class A serine beta-lactamase | none | none | none | 3U8V (other, rank 11, 0.718 Å) | none | 7CU9 (other, rank 12, 27 bits) |
| Triosephosphate isomerase | none | none | none | 1M40 (other, rank 10, 0.683 Å) | none | 1RHC (other, rank 11, 95 bits) |
| Protein tyrosine phosphatase (PTP1B) | none | none | none | 1LN0 (other, rank 11, 0.030 Å) | none | 6S5X (other, rank 11, 45 bits) |

## 5. Experiment 3: conformational states and a held-out pocket (Folddisco Fig. 2b)

Kinases in Tier 2 by KLIFS state: 13 DFG-in (1ATP, 1FGK, 1FIN, 1HCK, 1IR3, 1JNK, 1M17, 1QMZ, 1XKK, 2GQG, 2SRC, 3LCK, 3PP0), 12 DFG-out (1IEP, 1IRK, 1OPJ, 1T46, 1W82, 2HYY, 2OG8, 3BEA, 3CS9, 3F82, 4ASD, 4BKJ), 2 without a state (1A06, 1CSN). The motif is the β3 lysine, the αC glutamate and Asp-Phe-Gly.

### `dfg_out`: `1IEP` `A:271,A:286,A:381,A:382,A:383` (LYS GLU ASP PHE GLY), DFG-out

Positives: the 12 kinases KLIFS calls DFG-out. The 13 DFG-in kinases are the wrong state, and a hit on one is a false positive, as is a hit on a non-kinase. Kinases without a KLIFS state are neutral.

| method | DFG-out found | DFG-in found (wrong state) | non-kinases | precision | recall | F1 | sensitivity up to the 1st FP | AUROC, right state ahead of wrong state | RMSD Å of DFG-out hits: median (range) | RMSD Å of DFG-in hits: median (range) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.19 (0.00-0.76) | - |
| 3dgrep `--atoms func`, every residue (the default) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.21 (0.00-0.87) | - |
| 3dgrep `--atoms func --partial auto` | 11/12 | 0/13 | 0 | 100% | 92% | 0.96 | 0.92 | 0.96 | 0.46 (0.00-0.95) | - |
| 3dgrep `--atoms cacb --max-rmsd 3.0` (every candidate, to see the RMSD of both states) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.19 (0.00-0.76) | - |
| 3dgrep `--atoms func --max-rmsd 3.0` (the same, with tips) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.21 (0.00-0.87) | - |
| 3dgrep `--atoms func --coverage 0.75` (one of the five residues may be left out) | 11/12 | 0/13 | 0 | 100% | 92% | 0.96 | 0.92 | 0.96 | 0.46 (0.00-0.95) | - |
| Folddisco, default | 10/12 | 9/13 | 178 | 5% | 83% | 0.10 | 0.58 | 0.86 | 0.43 (0.00-0.91) | 0.71 (0.06-1.36) |
| Folddisco `--confident` | 9/12 | 0/13 | 0 | 100% | 75% | 0.86 | 0.75 | 0.88 | 0.40 (0.00-0.91) | - |
| Folddisco `--sensitive --max-node N` | 8/12 | 0/13 | 1 | 89% | 67% | 0.76 | 0.67 | 0.83 | 0.33 (0.00-0.91) | - |
| Foldseek, default (3Di+AA) | 12/12 | 13/13 | 108 | 9% | 100% | 0.17 | 0.33 | 0.79 | - | - |

### `dfg_in`: `1ATP` `E:72,E:91,E:184,E:185,E:186` (LYS GLU ASP PHE GLY), DFG-in

Positives: the 13 kinases KLIFS calls DFG-in. The 12 DFG-out kinases are the wrong state, and a hit on one is a false positive, as is a hit on a non-kinase. Kinases without a KLIFS state are neutral.

| method | DFG-in found | DFG-out found (wrong state) | non-kinases | precision | recall | F1 | sensitivity up to the 1st FP | AUROC, right state ahead of wrong state | RMSD Å of DFG-in hits: median (range) | RMSD Å of DFG-out hits: median (range) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.44 (0.00-0.72) | - |
| 3dgrep `--atoms func`, every residue (the default) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.53 (0.00-0.88) | - |
| 3dgrep `--atoms func --partial auto` | 8/13 | 0/12 | 0 | 100% | 62% | 0.76 | 0.62 | 0.81 | 0.59 (0.00-0.88) | - |
| 3dgrep `--atoms cacb --max-rmsd 3.0` (every candidate, to see the RMSD of both states) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.44 (0.00-0.72) | - |
| 3dgrep `--atoms func --max-rmsd 3.0` (the same, with tips) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.53 (0.00-0.88) | - |
| 3dgrep `--atoms func --coverage 0.75` (one of the five residues may be left out) | 8/13 | 0/12 | 0 | 100% | 62% | 0.76 | 0.62 | 0.81 | 0.59 (0.00-0.88) | - |
| Folddisco, default | 10/13 | 6/12 | 124 | 7% | 77% | 0.13 | 0.62 | 0.78 | 0.39 (0.00-1.41) | 2.97 (0.67-3.06) |
| Folddisco `--confident` | 7/13 | 0/12 | 0 | 100% | 54% | 0.70 | 0.54 | 0.77 | 0.44 (0.00-0.78) | - |
| Folddisco `--sensitive --max-node N` | 5/13 | 0/12 | 0 | 100% | 38% | 0.56 | 0.38 | 0.69 | 0.72 (0.00-2.86) | - |
| Foldseek, default (3Di+AA) | 13/13 | 12/12 | 98 | 11% | 100% | 0.19 | 0.69 | 0.88 | - | - |

### Holdout pocket: `3HS4` `--ligand AZM`

The pocket 3dgrep derives (13 residues within 5 Å of the ligand): A:GLN92 A:HIS94 A:HIS96 A:GLU106 A:HIS119 A:VAL121 A:PHE131 A:VAL143 A:SER197 A:LEU198 A:THR199 A:THR200 A:TRP209. Positives: the 10 structures of the family.

| method | family members found | false positives | precision | recall | F1 | precision@10 | sensitivity up to the 1st FP | first false positive | residues matched in members | most residues matched in a non-member |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--ligand --atoms cacb` (exact types, coverage 0.3) | 10/10 | 245 | 4% | 100% | 0.08 | 1.00 | 1.00 | 4XTL (other, rank 11, 1.133 Å) | 7-13 | 5 |
| 3dgrep `--ligand`, default (`--atoms func`, exact types, coverage 0.3) | 10/10 | 73 | 12% | 100% | 0.22 | 1.00 | 1.00 | 4XTL (other, rank 11, 1.408 Å) | 7-13 | 5 |
| 3dgrep `--ligand --group --atoms cacb` (coverage 0.3) | 10/10 | 985 | 1% | 100% | 0.02 | 1.00 | 1.00 | 2YMO (other, rank 11, 1.403 Å) | 9-13 | 7 |
| 3dgrep `--ligand --group` (`--atoms func`, coverage 0.3) | 10/10 | 837 | 1% | 100% | 0.02 | 1.00 | 1.00 | 6CZK (other, rank 11, 1.493 Å) | 9-13 | 6 |
| Folddisco, default, the same residues | 10/10 | 669 | 1% | 100% | 0.03 | 1.00 | 1.00 | 2R0X (other, rank 11, 7.614 Å) | 9-13 | 10 |
| Folddisco `--confident`, the same residues | 9/10 | 0 | 100% | 90% | 0.95 | 0.90 | 0.90 | none | 12-13 | 0 |
| Foldseek, default (whole structure) | 10/10 | 118 | 8% | 100% | 0.14 | 1.00 | 1.00 | 2XSQ (other, rank 11, 15 bits) | - | - |

## 6. Experiment 4: systems and scaling (Folddisco Fig. 1h)

Power while these were timed: drawing from AC Power (77 % charge), Low Power Mode off. Every row of this section was measured in the same session, the previous milestone's binary included, so rows compare with each other.

Index build. Median wall time of 3 builds, largest peak RSS of the three (`ru_maxrss` of the one process). *Speed-up* is the 1-thread time over this row's time.

| structures | threads | tool | wall s | speed-up | peak RSS MiB | on disk MiB | KiB / structure |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | 1 | 3dgrep (`3DGIDX04`) | 1.08 | - | 429 | 70.5 | 282 |
| 256 | 1 | 3dgrep of the previous milestone (`3DGIDX03`) | 4.44 | - | 1510 | 249.5 | 998 |
| 256 | 1 | Folddisco | 8.25 | - | 8021 | 45.2 | 181 |
| 256 | 1 | Foldseek (`createdb`) | 0.54 | - | 39 | 0.6 | 3 |
| 256 | 12 | 3dgrep (`3DGIDX04`) | 0.19 | 5.6x | 514 | 70.5 | 282 |
| 256 | 12 | 3dgrep of the previous milestone (`3DGIDX03`) | 4.13 | 1.1x | 1525 | 249.5 | 998 |
| 256 | 12 | Folddisco | 4.77 | 1.7x | 7613 | 45.2 | 181 |
| 256 | 12 | Foldseek (`createdb`) | 0.10 | 5.2x | 119 | 0.6 | 3 |
| 1000 | 1 | 3dgrep (`3DGIDX04`) | 4.37 | - | 1314 | 211.4 | 216 |
| 1000 | 1 | 3dgrep of the previous milestone (`3DGIDX03`) | 21.51 | - | 4442 | 821.8 | 842 |
| 1000 | 1 | Folddisco | 19.99 | - | 8427 | 111.3 | 114 |
| 1000 | 1 | Foldseek (`createdb`) | 2.07 | - | 60 | 2.5 | 3 |
| 1000 | 12 | 3dgrep (`3DGIDX04`) | 0.67 | 6.5x | 1291 | 211.4 | 216 |
| 1000 | 12 | 3dgrep of the previous milestone (`3DGIDX03`) | 20.39 | 1.1x | 4486 | 821.8 | 842 |
| 1000 | 12 | Folddisco | 6.36 | 3.1x | 8376 | 111.3 | 114 |
| 1000 | 12 | Foldseek (`createdb`) | 0.33 | 6.3x | 149 | 2.5 | 3 |

Where 3dgrep's build time goes (its own timers, median of the builds): files are parsed and hashed in parallel, the 256 shards are sorted and encoded in parallel, and the file is written by one thread.

| structures | threads | parse and hash ms | sort and encode shards ms | write ms |
| --- | --- | --- | --- | --- |
| 256 | 1 | 720.6 | 301.9 | 49.06 |
| 256 | 12 | 98.91 | 36.55 | 49.42 |
| 1000 | 1 | 2880.2 | 1360.9 | 112.8 |
| 1000 | 12 | 378.5 | 156.1 | 127.6 |

What is in a `.3dg` file (12-thread builds; the 1-thread files are byte-for-byte the same size):

| structures | residues | triangles hashed | residue table MiB | key directory MiB | postings MiB | file MiB | MiB / structure | previous format MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | 74,128 | 11,590,559 | 1.7 (24 B / residue) | 55.9 (7,323,106 keys, 8 B each) | 12.9 (10,142,968 postings, 1.33 B each) | 70.5 | 0.276 | 249.5 (3.5x larger) |
| 1000 | 285,938 | 44,533,843 | 6.7 (25 B / residue) | 146.2 (19,161,698 keys, 8 B each) | 58.5 (37,105,276 postings, 1.65 B each) | 211.4 | 0.211 | 821.8 (3.9x larger) |

Query latency over the 12 M-CSA queries: each query is run once unmeasured and then 5 times; the median of those is the query's time; the table gives the median (p50) and the 95th percentile (nearest rank, which with 12 queries is the slowest query) over the 12 queries. *Process* is the whole command from outside, the same for the three tools; *search* is 3dgrep's own timer; *peak RSS* is the largest of all the runs.

| structures | threads | tool | process p50 ms | process p95 ms | fastest query | slowest query | search p50 ms | search p95 ms | peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | 1 | 3dgrep, default (`--atoms func`, every residue) | 4.44 | 6.60 | 3.22 | 6.60 | 1.21 | 3.41 | 6 |
| 256 | 1 | 3dgrep `--atoms cacb` | 4.35 | 6.39 | 3.25 | 6.39 | 1.11 | 3.34 | 6 |
| 256 | 1 | 3dgrep `--partial auto` | 5.20 | 7.23 | 3.53 | 7.23 | 1.37 | 3.99 | 6 |
| 256 | 1 | 3dgrep of the previous milestone | 3.80 | 4.79 | 3.05 | 4.79 | 0.52 | 1.12 | 8 |
| 256 | 1 | Folddisco, default | 62.25 | 187.6 | 28.35 | 187.6 | - | - | 48 |
| 256 | 1 | Folddisco `--confident` | 62.35 | 187.1 | 28.53 | 187.1 | - | - | 48 |
| 256 | 1 | Foldseek, default | 2038.9 | 2052.5 | 2001.2 | 2052.5 | - | - | 872 |
| 256 | 12 | 3dgrep, default (`--atoms func`, every residue) | 4.20 | 6.17 | 3.06 | 6.17 | 1.11 | 3.25 | 6 |
| 256 | 12 | 3dgrep `--atoms cacb` | 4.23 | 6.28 | 3.15 | 6.28 | 1.10 | 3.19 | 6 |
| 256 | 12 | 3dgrep `--partial auto` | 4.52 | 7.05 | 3.19 | 7.05 | 1.31 | 3.86 | 6 |
| 256 | 12 | 3dgrep of the previous milestone | 3.89 | 4.86 | 2.98 | 4.86 | 0.52 | 1.08 | 8 |
| 256 | 12 | Folddisco, default | 26.78 | 40.74 | 15.32 | 40.74 | - | - | 111 |
| 256 | 12 | Folddisco `--confident` | 26.37 | 41.33 | 15.31 | 41.33 | - | - | 102 |
| 256 | 12 | Foldseek, default | 589.5 | 604.6 | 566.0 | 604.6 | - | - | 874 |
| 1000 | 1 | 3dgrep, default (`--atoms func`, every residue) | 7.95 | 17.27 | 4.70 | 17.27 | 3.80 | 12.91 | 10 |
| 1000 | 1 | 3dgrep `--atoms cacb` | 7.94 | 17.37 | 5.35 | 17.37 | 3.70 | 12.77 | 10 |
| 1000 | 1 | 3dgrep `--partial auto` | 9.05 | 20.30 | 5.43 | 20.30 | 4.74 | 15.78 | 10 |
| 1000 | 1 | 3dgrep of the previous milestone | 5.33 | 7.96 | 3.73 | 7.96 | 1.72 | 4.40 | 17 |
| 1000 | 1 | Folddisco, default | 227.4 | 714.0 | 101.8 | 714.0 | - | - | 70 |
| 1000 | 1 | Folddisco `--confident` | 227.0 | 719.7 | 101.3 | 719.7 | - | - | 70 |
| 1000 | 1 | Foldseek, default | 2097.9 | 2174.2 | 2032.9 | 2174.2 | - | - | 874 |
| 1000 | 12 | 3dgrep, default (`--atoms func`, every residue) | 7.86 | 16.35 | 5.36 | 16.35 | 3.68 | 12.04 | 10 |
| 1000 | 12 | 3dgrep `--atoms cacb` | 7.76 | 16.36 | 5.01 | 16.36 | 3.55 | 11.88 | 10 |
| 1000 | 12 | 3dgrep `--partial auto` | 8.88 | 19.30 | 5.73 | 19.30 | 4.58 | 14.91 | 10 |
| 1000 | 12 | 3dgrep of the previous milestone | 5.40 | 8.38 | 4.11 | 8.38 | 1.66 | 4.10 | 17 |
| 1000 | 12 | Folddisco, default | 50.00 | 111.9 | 26.61 | 111.9 | - | - | 147 |
| 1000 | 12 | Folddisco `--confident` | 47.63 | 110.2 | 26.99 | 110.2 | - | - | 152 |
| 1000 | 12 | Foldseek, default | 651.2 | 691.6 | 589.6 | 691.6 | - | - | 876 |

The ligand-pocket query of experiment 3 on the 1,000 structures (12 threads, median of 5 runs after one unmeasured):

| query | pocket residues | hits | structures hit | process ms | search ms | peak RSS MiB |
| --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--ligand`, default | 13 | 120 | 83 | 133.4 | 128.5 | 16 |
| 3dgrep `--ligand --atoms cacb` | 13 | 430 | 255 | 133.7 | 128.0 | 17 |
| 3dgrep of the previous milestone, `--ligand` | 13 | 429 | 254 | 93.77 | 88.42 | 32 |
| 3dgrep `--ligand --group`, default | 13 | 2312 | 847 | 1307.5 | 1298.1 | 27 |
| 3dgrep `--ligand --group --atoms cacb` | 13 | 7636 | 995 | 1299.6 | 1280.4 | 43 |
| 3dgrep of the previous milestone, `--ligand --group` | 13 | 7633 | 995 | 589.6 | 573.0 | 101 |

Binaries and source:

| tool | binary | dynamic libraries linked (arm64) | source | dependencies |
| --- | --- | --- | --- | --- |
| 3dgrep | 2.20 MiB | 1 | 6,575 lines of Blood in 15 files, plus 6,159 lines of tests in 17 files | none outside the Blood standard library |
| folddisco | 10.08 MiB universal, arm64 slice 4.93 MiB | 3 | 21,810 lines of Rust in 62 files under `src/` (25,634 in the repository) | 12 direct crates, 84 in `Cargo.lock` |
| foldseek | 49.26 MiB universal, arm64 slice 25.80 MiB | 10 | 22,938 lines of C/C++ in 73 files under `src/`, plus 709,687 lines in 1558 files of bundled libraries under `lib/` | bundled (MMseqs2 and others under `lib/`) |

## 7. Ablation: functional tips and partial matches (3dgrep only)

The twelve family queries against Tier 2 under each combination of the two changes: CA+CB alignment against CA+CB+tip, and every residue against calibrated partial matches (`--partial auto`: a query of four or more residues may leave one out if the rest fit within the RMSD limit times sqrt((m - 2) / (k - 2)), m of k residues matched) and against the fixed `--coverage 0.75` of the previous milestone (any match with three quarters of the residues, ordered by residues matched and then RMSD). The last arm orders the hits of the full method by the specificity score instead of `eff_rmsd`. **Development**: carboxypeptidase_a, enolase, rnase_a, thermolysin, triosephosphate_isomerase, tyrosine_phosphatase; **held out**: beta_lactamase_a, carbonic_anhydrase, lysozyme_c, papain, subtilisin, trypsin. The constants were fixed on the development data of section 2; the held-out half was run once, with those constants.

Sensitivity up to the first false positive per family, with (members found / members, + false positives). The two Folddisco columns are those of experiment 2, for comparison.

| family | split | query residues | 3dgrep `--atoms cacb`, every residue (the previous method) | 3dgrep `--atoms func`, every residue (the default) | 3dgrep `--atoms cacb --partial auto` | 3dgrep `--atoms func --partial auto` (the full method) | 3dgrep `--atoms cacb --coverage 0.75` | 3dgrep `--atoms func --coverage 0.75` | 3dgrep `--atoms func --partial auto --sort score` | Folddisco, default | Folddisco `--confident` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | held out | 3 | 1.00 (14/14, +20) | 1.00 (14/14, +8) | 1.00 (14/14, +20) | 1.00 (14/14, +8) | 1.00 (14/14, +20) | 1.00 (14/14, +8) | 0.86 (14/14, +8) | 1.00 (14/14, +9) | 1.00 (14/14, +0) |
| SB clan serine peptidase (subtilisin) | held out | 4 | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 1.00 (13/13, +4) | 1.00 (13/13, +0) | 1.00 (13/13, +7) | 1.00 (13/13, +5) | 1.00 (13/13, +0) | 1.00 (13/13, +11) | 1.00 (13/13, +0) |
| Papain-family cysteine peptidase | held out | 4 | 0.50 (5/10, +0) | 0.50 (5/10, +0) | 1.00 (10/10, +10) | 1.00 (10/10, +0) | 1.00 (10/10, +18) | 1.00 (10/10, +4) | 1.00 (10/10, +0) | 1.00 (10/10, +11) | 0.50 (5/10, +0) |
| Alpha carbonic anhydrase | held out | 5 | 0.90 (9/10, +0) | 0.90 (9/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +26) | 1.00 (10/10, +0) |
| Thermolysin-like zinc metallopeptidase | development | 5 | 0.88 (7/8, +0) | 0.88 (7/8, +0) | 0.88 (7/8, +3) | 0.88 (7/8, +1) | 0.88 (7/8, +3) | 0.88 (7/8, +2) | 0.88 (7/8, +1) | 0.88 (7/8, +134) | 0.88 (7/8, +1) |
| Carboxypeptidase A zinc peptidase | development | 5 | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +1) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +37) | 1.00 (8/8, +0) |
| C-type lysozyme (glycoside hydrolase family 22) | held out | 4 | 0.80 (8/10, +0) | 0.80 (8/10, +0) | 1.00 (10/10, +27) | 1.00 (10/10, +2) | 1.00 (10/10, +42) | 1.00 (10/10, +18) | 1.00 (10/10, +2) | 1.00 (10/10, +21) | 0.90 (9/10, +0) |
| Pancreatic ribonuclease (RNase A) | development | 4 | 0.50 (5/10, +0) | 0.50 (5/10, +0) | 0.70 (7/10, +8) | 0.70 (7/10, +1) | 0.70 (7/10, +19) | 0.70 (7/10, +2) | 0.70 (7/10, +1) | 0.70 (9/10, +37) | 0.60 (6/10, +0) |
| Enolase | development | 5 | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 1.00 (11/11, +39) | 1.00 (11/11, +0) |
| Class A serine beta-lactamase | held out | 5 | 0.82 (9/11, +0) | 0.82 (9/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 0.91 (11/11, +71) | 0.91 (10/11, +0) |
| Triosephosphate isomerase | development | 5 | 0.80 (8/10, +0) | 0.80 (8/10, +0) | 0.80 (8/10, +3) | 0.80 (8/10, +0) | 0.80 (8/10, +4) | 0.80 (8/10, +0) | 0.80 (8/10, +0) | 0.90 (9/10, +28) | 0.80 (8/10, +0) |
| Protein tyrosine phosphatase (PTP1B) | development | 5 | 0.20 (2/10, +0) | 0.20 (2/10, +0) | 0.40 (4/10, +1) | 0.40 (4/10, +0) | 0.40 (4/10, +2) | 0.40 (4/10, +0) | 0.40 (4/10, +0) | 1.00 (10/10, +159) | 0.40 (4/10, +0) |
| **mean, development** |  |  | **0.729** | **0.729** | **0.796** | **0.796** | **0.796** | **0.796** | **0.796** | **0.912** | **0.779** |
| **mean, held out** |  |  | **0.836** | **0.836** | **1.000** | **1.000** | **1.000** | **1.000** | **0.976** | **0.985** | **0.885** |
| **mean, all twelve** |  |  | **0.783** | **0.783** | **0.898** | **0.898** | **0.898** | **0.898** | **0.886** | **0.949** | **0.832** |

The same runs by split: mean sensitivity up to the 1st FP, mean average precision and mean F1 over the families of the split; members found and false positives summed over them, with the pooled precision (members found over structures reported); and how many of each came from a match that leaves a query residue out.

**Development** (6 families):

| setting | sensitivity up to the 1st FP | average precision | F1 | members found | false positives | pooled precision | members found through a partial match | false positives through a partial match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 0.729 | 0.729 | 0.804 | 41/57 | 0 | 100% | 0 | 0 |
| 3dgrep `--atoms func`, every residue (the default) | 0.729 | 0.729 | 0.804 | 41/57 | 0 | 100% | 0 | 0 |
| 3dgrep `--atoms cacb --partial auto` | 0.796 | 0.796 | 0.765 | 45/57 | 16 | 74% | 4 | 16 |
| 3dgrep `--atoms func --partial auto` (the full method) | 0.796 | 0.796 | 0.852 | 45/57 | 2 | 96% | 4 | 2 |
| 3dgrep `--atoms cacb --coverage 0.75` | 0.796 | 0.796 | 0.715 | 45/57 | 30 | 60% | 4 | 30 |
| 3dgrep `--atoms func --coverage 0.75` | 0.796 | 0.796 | 0.837 | 45/57 | 4 | 92% | 4 | 4 |
| 3dgrep `--atoms func --partial auto --sort score` | 0.796 | 0.796 | 0.852 | 45/57 | 2 | 96% | 4 | 2 |
| Folddisco, default | 0.912 | 0.933 | 0.262 | 54/57 | 434 | 11% | - | - |
| Folddisco `--confident` | 0.779 | 0.779 | 0.848 | 44/57 | 1 | 98% | - | - |

**Held out** (6 families):

| setting | sensitivity up to the 1st FP | average precision | F1 | members found | false positives | pooled precision | members found through a partial match | false positives through a partial match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 0.836 | 0.836 | 0.831 | 58/68 | 20 | 74% | 0 | 0 |
| 3dgrep `--atoms func`, every residue (the default) | 0.836 | 0.836 | 0.863 | 58/68 | 8 | 88% | 0 | 0 |
| 3dgrep `--atoms cacb --partial auto` | 1.000 | 1.000 | 0.750 | 68/68 | 62 | 52% | 10 | 42 |
| 3dgrep `--atoms func --partial auto` (the full method) | 1.000 | 1.000 | 0.948 | 68/68 | 10 | 87% | 10 | 2 |
| 3dgrep `--atoms cacb --coverage 0.75` | 1.000 | 1.000 | 0.696 | 68/68 | 88 | 44% | 10 | 68 |
| 3dgrep `--atoms func --coverage 0.75` | 1.000 | 1.000 | 0.829 | 68/68 | 35 | 66% | 10 | 27 |
| 3dgrep `--atoms func --partial auto --sort score` | 0.976 | 0.997 | 0.948 | 68/68 | 10 | 87% | 10 | 2 |
| Folddisco, default | 0.985 | 0.997 | 0.544 | 68/68 | 149 | 31% | - | - |
| Folddisco `--confident` | 0.885 | 0.885 | 0.928 | 61/68 | 0 | 100% | - | - |

**All twelve** (12 families):

| setting | sensitivity up to the 1st FP | average precision | F1 | members found | false positives | pooled precision | members found through a partial match | false positives through a partial match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--atoms cacb`, every residue (the previous method) | 0.783 | 0.783 | 0.817 | 99/125 | 20 | 83% | 0 | 0 |
| 3dgrep `--atoms func`, every residue (the default) | 0.783 | 0.783 | 0.834 | 99/125 | 8 | 93% | 0 | 0 |
| 3dgrep `--atoms cacb --partial auto` | 0.898 | 0.898 | 0.757 | 113/125 | 78 | 59% | 14 | 58 |
| 3dgrep `--atoms func --partial auto` (the full method) | 0.898 | 0.898 | 0.900 | 113/125 | 12 | 90% | 14 | 4 |
| 3dgrep `--atoms cacb --coverage 0.75` | 0.898 | 0.898 | 0.706 | 113/125 | 118 | 49% | 14 | 98 |
| 3dgrep `--atoms func --coverage 0.75` | 0.898 | 0.898 | 0.833 | 113/125 | 39 | 74% | 14 | 31 |
| 3dgrep `--atoms func --partial auto --sort score` | 0.886 | 0.896 | 0.900 | 113/125 | 12 | 90% | 14 | 4 |
| Folddisco, default | 0.949 | 0.965 | 0.403 | 122/125 | 583 | 17% | - | - |
| Folddisco `--confident` | 0.832 | 0.832 | 0.888 | 105/125 | 1 | 99% | - | - |

<!-- hand:analysis:begin (written by hand; run_folddisco_comparison.py keeps this block) -->

## 8. Analysis

### What the experiments say

**Experiment 1.** The two motif tools still differ most on the trypsin triad. Folddisco's four settings return the 13 (Tier 1) or 14 (Tier 2) PA-clan structures and no subtilisin; 3dgrep returns both clans in both tiers. The open problem of the previous report was the ranking in Tier 2: unrelated Ser-His-Asp triples fit the backbone atoms at 0.67 Å and better, ahead of every subtilisin (0.77 to 0.89 Å over CA and CB). Adding one point per residue for the functional group separates them. The nearest decoy, 3MD1, goes from 0.672 to 0.941 Å and the control 1LPB from 0.850 to 1.271 Å, while the worst true positive is at 0.946 Å, so 26 of the 27 positives now precede the first false positive (0.96, from 0.52) and the false positives fall from 21 to 8. The margin is thin: 3MD1 is 0.005 Å ahead of the last positive. Folddisco `--confident` and `--sensitive` remain the precise ones (no false positive), on half the positives. Neither tool reports a zinc finger with its ligands in reversed order, because there is none to find; 3dgrep reports order-permuted and cross-chain matches of the 3-residue motif (65 in 23 structures) that Folddisco does not list.

**The angle-tolerance probe.** Folddisco's default hash of a residue pair holds two distances and three angles, two of them torsions that start at the backbone nitrogen (N–CA–CB–CB'). In the 12 subtilisin triads that torsion is never in the query's bin, for any of the three pairs, and the angle between the two CA→CB vectors of the His-acid pair never is either; the distances mostly are (9 to 12 of 12, apart from the acid-Ser CB distance). That predicts what the probe then shows: a wider distance tolerance alone finds nothing new, unconstrained angles find 1CSE and 5 of 12 at about 1.5 times the query time, and the rest appear only when neighbouring distance bins are added as well, at which point more than half of the corpus is reported (137 to 209 of the 256 structures). 3dgrep's key has no angle in it (three CA distances, three CB distances, one handedness bit, residue types), which is why the same query returns all 12 in 6 ms. The price of having no angle is the larger number of chance matches a 3-residue query has to rank away, which is what the tips are for.

**Experiment 2.** On the measure Folddisco's paper uses, Folddisco's default is still first over the twelve families (0.949), now followed by 3dgrep `--partial auto` (0.898), Folddisco `--confident` (0.832), `--sensitive` (0.808) and 3dgrep's default (0.783). The two halves differ. On the held-out half `--partial auto` is at 1.000 and Folddisco's default at 0.985; on the development half 0.796 against 0.912, of which 0.10 is the tyrosine phosphatases alone (4 of 10 against 10 of 10) and 0.017 triosephosphate isomerase. Folddisco's default gets there by reporting 583 false positives after the families; with a cut-off applied the order by mean F1 is 3dgrep `--partial auto` 0.90, Folddisco `--confident` 0.89, `--sensitive` 0.85, 3dgrep default 0.83, Folddisco default 0.40. What 3dgrep still misses: 6 of 10 tyrosine phosphatases (the site moves between structures; five residues of which one may be left out is not enough), 3 of 10 RNase A, 2 of 10 triosephosphate isomerases and one thermolysin.

**Experiment 3.** No setting of 3dgrep reports a kinase in the wrong DFG state or a non-kinase, for either query. Every-residue matching finds 7/12 DFG-out and 3/13 DFG-in kinases, with or without tips; `--partial auto` finds 11/12 and 8/13, which is more than Folddisco `--confident` (9/12 and 7/13, also clean). In the previous report the same recall, through `--coverage 0.75` on CA and CB, came with four non-kinases in each list and one wrong-state kinase in the DFG-in list; with tips, `--coverage 0.75` and `--partial auto` are both clean. Raising `--max-rmsd` to 3.0 still adds nothing, so the kinases that are missed fail the distance bins of the index lookup, not the superposition. Folddisco's default and Foldseek list most kinases of both states.

The held-out pocket (carbonic anhydrase with acetazolamide) is found completely by all three tools, family first. 3dgrep's pocket default (30% of the residues) was chosen in Milestone 7 for CA+CB alignment and was not touched: it lets 245 non-members through on CA and CB and 73 with tips. That is better and still far too many: members match 7 to 13 of the 13 residues and no non-member more than 5, and the default does not use that. Folddisco `--confident` reports 9 of the 10 members and nothing else.

**Experiment 4.** The new index is what changed most. For 1,000 structures the build went from 20.4 s to 0.67 s on 12 threads and from 21.5 s to 4.37 s on one; peak memory from 4.4 to 1.3 GiB; the file from 822 to 211 MiB. The previous build gained 5% from 12 threads, this one 6.5 times: parsing and hashing (2.88 s to 0.38 s) and the per-shard sort and encode (1.36 s to 0.16 s) both scale, and what is left over is the single-threaded write (0.13 s, a fifth of the 12-thread build). Folddisco builds the same corpus in 6.36 s on 12 threads and 20.0 s on one, with about 8 GiB of peak memory at either corpus size. The same run on battery in Low Power Mode, earlier that night, read 0.99 s for 3dgrep and 7.48 s for Folddisco on 12 threads (`bench/raw/exp4_m9_battery.log`).

Folddisco's index is still the smaller one, by 1.9 times. Of 3dgrep's 211 MiB, 146 are the key directory: 19.2 million distinct keys at 8 bytes each, for 37.1 million postings that take 1.65 bytes each. A key is in fewer than two structures on average at this corpus size, so the directory, not the postings, sets the size; the residue table that replaces the structure files is 6.7 MiB. The directory grows more slowly than the corpus (7.3 million keys for 256 structures, 19.2 million for 1,000), so the cost per structure falls from 282 to 216 KiB and should keep falling, but this was not measured beyond 1,000 structures.

Queries pay for the smaller index. A posting no longer says where in a structure the triangle is, so for every structure that passes the vote the triangles are found again from its residue table. On Tier 2 the search itself takes 3.7 ms at the median against 1.7 ms before, and the slowest of the twelve queries 12.0 against 4.1 ms; as whole processes 7.9 against 5.4 ms. The pocket query, which touches most structures, is 1.4 times slower (133 against 94 ms), and 2.2 times with `--group` (1.31 against 0.59 s). Both remain well under Folddisco's 50 ms (12 threads) and 227 ms (one thread) for the family queries. On CA and CB the pocket query returns the previous version's 429 hits with the same residue mappings and RMSDs within 0.0006 Å, plus one more 4-residue hit (2EDM): coordinates are now stored on a per-structure grid (1/4096 Å or coarser) and keys are computed from the stored values, which is consistent with the four additional seeds the search reports for this query.

**Section 7 (the ablation).** The two changes do different things, and the table separates them. Partial matching is what finds more members: 99 to 113 of 125, with or without tips, and identically for `--partial auto` and the older `--coverage 0.75`. Tips are what keep that affordable: on CA and CB the calibrated partial mode brings 78 false positives (58 through a partial match), with tips 12 (4 through a partial match). The calibrated rule itself matters as well: at equal sensitivity the fixed `--coverage 0.75` with tips reports 39 false positives against 12, because it accepts a match with one residue missing at the full RMSD limit, where `auto` requires it to fit within the limit times sqrt((m - 2)/(k - 2)): 0.71 of it for three of four residues, 0.82 for four of five. The pattern is the same on both halves, and the held-out half was run once with the constants of section 2.

### Architecture

**Folddisco** indexes pairs of residues. A pair's residue types and geometry (two distances and three angles of the two backbone frames) are packed into a 32-bit key, and the posting of a key lists structures, not positions. That is why the index is small and why the design reaches the tens of millions of structures it was built for. The price is paid at query time, when candidate structures are opened again to locate the residues and compute an RMSD (checked in the previous milestone: with the structure folder moved away, a query against an intact index fails with `Failed to read CIF file`), and in what the angles exclude: a site rebuilt on another backbone, as in the subtilisins.

**3dgrep** indexes triangles of residues. Since this milestone its postings also list structures only, delta-coded and split over 256 shards by residue-type triple, and the file carries a 24-byte record per residue (CA, CB and tip as 16-bit coordinates, type, chain, number, confidence). Consequences measured here:

- A query needs no structure file. Candidates from the postings are re-triangulated, grown and superposed from the mapped residue table; that is the 4 to 8 ms.
- A hit is an explicit residue-to-residue mapping in any sequence order and across chains, with one RMSD definition for every hit (`rmsd`, and `cacb_rmsd` beside it). Convergent sites are found because nothing in a key depends on sequence order, backbone direction or fold.
- The index is 1.9 times Folddisco's at 1,000 structures and the build holds all postings in memory (1.3 GiB for 1,000 structures). Whether it stays practical at tens of thousands of structures has not been measured.

Outside search quality, three properties of 3dgrep have no counterpart in the other two tools:

- The capabilities of the binary are checked by the compiler. `package.blood` grants no `.Net` and no `.Process`; the MCP server and the index store declare `needs { std.sys.Fs }` and nothing else, so a reviewer can read from the signatures that a local query cannot make a network request. The server opens files without following symbolic links and compares the identity of the descriptor it opened with what it saw before opening.
- `--tui` draws a hit against the query in the terminal (Braille cells, heavy atoms and bonds of the motif residues and their neighbours) from the same single binary.
- One 2.2 MiB executable with one linked system library. Folddisco's arm64 slice is 4.9 MiB with 84 crates in its lock file; Foldseek's is 25.8 MiB. The line counts (6,575 against 21,810 and 22,938 plus bundled libraries) compare unequal scopes: Folddisco and Foldseek read more formats and do more than these experiments use.

### Limits that remain in 3dgrep

- Sites that move. The tyrosine phosphatases (4 of 10) and the DFG-in kinases (8 of 13) are missed at the distance bins of the lookup; neither tips nor one missing residue helps there, and Folddisco's default reaches them.
- Exact residue identity by default. A modified residue or a substitution loses the whole site unless `--partial auto`, `--coverage` or `--group` is given.
- Three-residue motifs have no partial mode, by design (three of three are required), and the Tier-2 triad's margin over its first decoy is 0.005 Å.
- The pocket default (30% of the residues) is too permissive on 1,000 structures, with or without tips.
- The index is twice Folddisco's, and its largest part is a directory of keys that mostly point to one or two structures.
- Queries on 1,000 structures are up to 2 times slower than on the previous index, pocket queries with `--group` 2.2 times.
- The 12 Å window: residues further apart than that are not connected by any triangle.
- `--plddt-weight` has not met a predicted structure yet.

### Caveats

- One machine (Apple M4 Pro, 12 cores, 24 GiB), a laptop in use; timings are medians of 3 builds or 5 queries. Section 6 was timed on mains power with Low Power Mode off. Sections 2 to 5 and 7 were computed on battery earlier in the same night; they contain no timing apart from the probe's process times in section 3, which are therefore battery times.
- **What the split protects.** The tip weight, the miss penalty and the decision on the default were made on Tier 1 and the six development families, and nothing was changed after the first run on the held-out families, the kinases or Tier 2. The split does not make the held-out half unseen: it had been run in the previous milestone with `--coverage 0.75` on CA and CB, where it already reached 1.000, and the Tier-2 triad's weakness was known from that report and is what motivated the tips. What is new on the held-out half is the number of false positives at that sensitivity (118 over the twelve queries then, 12 now), not the sensitivity. The form of the partial rule (one residue may be missing from four or more, limit scaled by sqrt((m - 2)/(k - 2))) was given in the task and not tuned.
- The tip weight was chosen among five values on nine queries; 0.2 and 1/3 were indistinguishable under every-residue matching and differed by one family member under `--partial auto`. The choice is not sharp.
- Truth is annotation (Pfam, CATH, M-CSA, KLIFS), not a structural judgement, and the families are small (8 to 14 members): one structure moves a family's figure by 0.07 to 0.13.
- Folddisco and Foldseek were run as their official binaries at the settings named, by someone who knows 3dgrep better than either. `-d 0.5 -a 5` is identical to the default in this Folddisco build. A `--per-structure` line of Folddisco lists every match of the structure; the match with the most residues, then the lowest RMSD, was taken to stand for it. The reading of Folddisco's hash features comes from its source at the commit named in section 1.
- Foldseek is given the whole query structure, and only rows of the chain that holds the motif are kept. It is a fold-search tool and is here as a reference point, not as a motif tool.
- The papain query comes from 1KHQ, not from M-CSA's reference 9PAP, whose catalytic cysteine is deposited in oxidised form; the residues are the corresponding ones.
- The query's own structure is in the corpus and counts as a positive for every tool.
- Peak RSS is `ru_maxrss` and counts mapped file pages that were touched.

<!-- hand:analysis:end -->

## Reproducing this

    python3 -I bench/fetch_benchmark.py           # Tier 1
    python3 -I bench/fetch_tier2.py               # Tier 2, from bench/mcsa_manifest.json
    python3 -I bench/fetch_tier2.py --sources     # Folddisco and Foldseek source, for the line counts
    blood build --release -o 3dgrep
    python3 -I bench/run_folddisco_comparison.py

Folddisco and Foldseek are the official macOS builds, unpacked under `bench/bin/` (not tracked):
`https://mmseqs.com/folddisco/folddisco-macos-universal.tar.gz` and `https://mmseqs.com/foldseek/foldseek-osx-universal.tar.gz`.
