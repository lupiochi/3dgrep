# 3dgrep against Folddisco and Foldseek

Tables written by `python3 -I bench/run_folddisco_comparison.py`; the summary and the analysis are written by hand and kept by the script. Raw numbers: `bench/comparison.json` (not tracked).

<!-- hand:summary:begin (written by hand; run_folddisco_comparison.py keeps this block) -->

## Summary

Three tools, the same 256 and 1,000 mmCIF files, the same judge (`bench/scoring.py`), one machine. Every number below is in a table further down. Timings were taken on a laptop on battery in Low Power Mode (see Caveats): compare them with each other, not with other machines.

**Where 3dgrep wins**

- **Convergent motifs.** With the trypsin triad as the query, 3dgrep finds every subtilisin (12/12 in Tier 1, 13/13 in Tier 2). Folddisco finds none in any of its four settings; Foldseek finds 2 to 4.
- **Precision at its defaults on 4- and 5-residue sites.** Over the twelve M-CSA queries 3dgrep reports 20 false positives in all (all on the 3-residue trypsin query), mean precision 95%. Folddisco's default reports 583 (mean precision 28%); its `--confident` mode reports 1.
- **Query latency.** A whole 3dgrep query process takes 6 to 8 ms (p50) on either corpus. Folddisco takes 39 to 68 ms with 12 threads and 97 to 350 ms with one; Foldseek 0.8 to 3.3 s.
- **Footprint.** 2.2 MiB binary, 5,381 lines, no dependency outside the Blood standard library.

**Where Folddisco wins**

- **The primary metric of experiment 2.** Mean sensitivity up to the first false positive over the twelve M-CSA queries: Folddisco default 0.95, `--confident` 0.83, `--sensitive` 0.81, 3dgrep default 0.78. 3dgrep's default demands every query residue with its exact type and misses members that Folddisco's partial matches reach.
- **Kinase states at default settings.** Folddisco `--confident` finds 9/12 DFG-out and 7/13 DFG-in kinases with no wrong-state hit; 3dgrep's default finds 7/12 and 3/13, also with none.
- **Index size.** 111 MiB against 822 MiB for 1,000 structures (114 against 842 KiB per structure).
- **Index time with threads.** 10 s against 30 s for 1,000 structures on 12 threads. 3dgrep gains almost nothing from threads.
- **Precision on the 3-residue queries** with `--confident` (no false positive on the triad or the 3-residue zinc finger; 3dgrep has 7 and 6 at `--max-rmsd 1.0` in Tier 2).

**Ties**

- The triad in Tier 2: sensitivity up to the first false positive is 0.52 for all three tools, for different reasons. Folddisco and Foldseek stop at the homologous clan; 3dgrep finds both clans but ranks unrelated structures (the first at 0.67 Å) ahead of every subtilisin.
- The zinc-finger queries: every tool ranks all 25 fingers first, apart from Folddisco `--confident`, which misses one on the 4-residue query.

**Foldseek** answers a different question. It ranks every family member first in experiment 2 (1.00 on all twelve), because family members share a fold, and it cannot find the subtilisins or tell DFG-in from DFG-out.

**The #28 1LPB accounting.** A match on a control structure is now a false positive unless it lies on that structure's own catalytic triad. 3dgrep's 1LPB match (`B:75 B:105 B:110`, 0.849 Å) is its first false positive in Tier 1: 24 of 25 positives rank ahead of it (0.96), not 25 of 25.

**The ranking upgrade (Task 4) is a negative result.** The IDF, length-normalised score was added (`--sort score`) and did not help: equal or worse than RMSD order on the development families (0.779 against 0.796 at `--coverage 0.75`) and worse on the held-out ones (0.777 against 0.836 at the default coverage, 0.907 against 1.000 at 0.75). The length term is what hurts. It stays an option, not the default.

**What does close most of the gap is partial matching**, which 3dgrep already had. `--coverage 0.75` (one residue of four or five may be left out) lifts the mean over the twelve queries from 0.78 to 0.90: 0.796 on the development half and 1.000 on the held-out half, against Folddisco's 0.912 and 0.985. It costs precision (118 false positives over the twelve queries instead of 20). The default was left at 1.0.

<!-- hand:summary:end -->

## 1. What was run

- date 2026-12-26; Darwin 27.2.0 arm64, Apple M4 Pro, 12 logical CPUs; Python 3.12.2
- **3dgrep** 0.1.0 (Blood, release build of this repository; blood 0.0.23 (#d1b78d0b, store vintage #ce5d0f30))
- **Folddisco** `c2da49dcce1f0492899166ba6a8963095b955583` (official macOS universal binary, `bench/bin/folddisco/`)
- **Foldseek** `da3e12287c662f91caa07313f83f6731b7ced430` (official macOS universal binary, `bench/bin/foldseek/`)
- **Tier 1**: the 256 structures of `bench/manifest.json`. **Tier 2**: those plus 744 more, 1000 in all, pinned by SHA-256 in `bench/mcsa_manifest.json`: serine_pa 13, serine_sb 12, hydrolase_sc 8, zinc_finger 25, kinase 20, decoy 178, mcsa_trypsin 1, mcsa_subtilisin 1, mcsa_papain 10, mcsa_carbonic_anhydrase 10, mcsa_thermolysin 8, mcsa_carboxypeptidase_a 8, mcsa_lysozyme_c 10, mcsa_rnase_a 10, mcsa_enolase 10, mcsa_beta_lactamase_a 10, mcsa_triosephosphate_isomerase 10, mcsa_tyrosine_phosphatase 10, kinase_dfg_out 7, decoy_t2 639.
- All three tools read the same flat folder of mmCIF files (hard links, `bench/index/flat_t1/`, `flat_t2/`). Accuracy runs use 12 threads.

Index commands (Tier 2, 12 threads):

    BLOOD_THREADS=12 3dgrep index bench/index/flat_t2 --out bench/index/t2_12/grep3d.3dg
    bench/bin/folddisco/bin/folddisco index -p bench/index/flat_t2 -i bench/index/t2_12/folddisco/index -t 12
    bench/bin/foldseek/bin/foldseek createdb bench/index/flat_t2 bench/index/t2_12/foldseek/db --threads 12 -v 1

Query commands:

| method | command line of the triad query on Tier 2 |
| --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | `BLOOD_THREADS=12 3dgrep query bench/index/t2_12/grep3d.3dg --structure bench/data_1k/structures/serine_pa/1SGT.cif --residues A:57,A:102,A:195 --max-hits 1000000 --json` |
| 3dgrep `--max-rmsd 1.0` | `BLOOD_THREADS=12 3dgrep query bench/index/t2_12/grep3d.3dg --structure bench/data_1k/structures/serine_pa/1SGT.cif --residues A:57,A:102,A:195 --max-rmsd 1.0 --max-hits 1000000 --json` |
| Folddisco, default | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --per-structure --header` |
| Folddisco `-d 0.5 -a 5` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 -d 0.5 -a 5 --per-structure --header` |
| Folddisco `--confident` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --confident --per-structure --header` |
| Folddisco `--sensitive --max-node N` | `bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/serine_pa/1SGT.cif -q A57,A102,A195 -i bench/index/t2_12/folddisco/index -t 12 --sensitive --max-node 3 --per-structure --header` |
| Foldseek, default (3Di+AA) | `bench/bin/foldseek/bin/foldseek easy-search bench/data_1k/structures/serine_pa/1SGT.cif bench/index/t2_12/foldseek/db bench/tmp/foldseek_run/out.m8 bench/tmp/foldseek_run/tmp --threads 12 -v 1` |
| Foldseek `--exhaustive-search 1` | `bench/bin/foldseek/bin/foldseek easy-search bench/data_1k/structures/serine_pa/1SGT.cif bench/index/t2_12/foldseek/db bench/tmp/foldseek_run/out.m8 bench/tmp/foldseek_run/tmp --threads 12 -v 1 --exhaustive-search 1` |

3dgrep is always given `--max-hits 1000000` so that its default cap of 50 printed hits does not cut a list; nothing else is changed from its defaults except where a row says so. `Folddisco -d 0.5 -a 5` is the setting of the Folddisco paper's benchmark; in this build those are also the defaults, and the two rows gave the same matches in the same order for every query of experiments 1 and 2. Foldseek searches with the whole query structure, since it has no notion of a motif; a hit list is put in bit-score order and the chains of one entry are merged.

### How a result is judged

- **Truth is annotation.** Family membership is the Pfam accession RCSB gives a structure (CATH for the two serine-protease clans of Tier 1); the catalytic residues of each family's query come from M-CSA; kinase states come from KLIFS. No search tool had a say, and the families, the reference structures and the query residues were fixed before any of the three tools was run on them.
- **Structure level** (all tables unless they say otherwise): the first match of a structure in the tool's own order stands for the structure. That is `folddisco query --per-structure`, 3dgrep's hit list with later hits of the same file dropped, and Foldseek's list with chains merged.
- A structure outside the positives with a match is a **false positive**. That includes the α/β-hydrolase controls: a match on a control is a false positive unless it is exactly on that structure's own hydrogen-bonded catalytic triad (then it is neutral; this never happens here). Where the triad of a positive structure is known, a match beside it is a false positive too.
- **Sensitivity up to the 1st FP** (ROC1): the share of the positives ranked ahead of the first false positive. A method that reports no false positive at all gets its recall.
- 3dgrep orders hits by residues matched and then by CA+CB RMSD (`--sort rmsd`, the default: with every residue matched, as in all runs outside section 6, that is RMSD order); Folddisco by its `structure_score` (matched residues squared, times the square root of the length-penalised IDF, over 1 + RMSD); Foldseek by bit score.
- Each query's own structure is in the corpus and counts as one of its positives, for every tool.

## 2. Experiment 1: discrete and partial motifs (Folddisco Fig. 1d)

### Serine peptidase triad, Tier 1 (256 structures)

`1SGT` `A:57,A:102,A:195`. Positives: 25 structures of the PA clan (trypsin fold, homologous to the query) and the SB clan (subtilisin fold: the same triad arrived at independently). Controls: 8 α/β hydrolases.

| method | PA clan (homologous) | SB clan (convergent) | positives found | false positives | precision | recall | F1 | precision@25 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 13/13 | 12/12 | 25/25 | 6 | 81% | 100% | 0.89 | 0.96 | 0.96 (24/25) | 1LPB (control, rank 25, 0.849 Å) |
| 3dgrep `--max-rmsd 1.0` | 13/13 | 12/12 | 25/25 | 1 | 96% | 100% | 0.98 | 0.96 | 0.96 (24/25) | 1LPB (control, rank 25, 0.849 Å) |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 35 | 28 | 3 | 0 | 2 | 5 | 0 | 80% |
| 3dgrep `--max-rmsd 1.0` | 29 | 28 | 3 | 0 | 1 | 0 | 0 | 97% |
| Folddisco, default | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `-d 0.5 -a 5` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--confident` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--sensitive --max-node N` | 16 | 16 | 3 | 0 | 0 | 0 | 0 | 100% |

What each method reports on the eight α/β-hydrolase controls:

| method | matches on control structures | counted as |
| --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 1LPB B:75 B:105 B:110 0.849 Å; 1LPB B:203 B:225 B:218 1.094 Å | false positive |
| 3dgrep `--max-rmsd 1.0` | 1LPB B:75 B:105 B:110 0.849 Å | false positive |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 14/14 | 13/13 | 27/27 | 20 | 57% | 100% | 0.73 | 0.89 | 0.52 (14/27) | 3MD1 (other, rank 15, 0.672 Å) |
| 3dgrep `--max-rmsd 1.0` | 14/14 | 13/13 | 27/27 | 7 | 79% | 100% | 0.89 | 0.89 | 0.52 (14/27) | 3MD1 (other, rank 15, 0.672 Å) |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 56 | 30 | 3 | 0 | 2 | 24 | 0 | 54% |
| 3dgrep `--max-rmsd 1.0` | 39 | 30 | 3 | 0 | 1 | 8 | 0 | 77% |
| Folddisco, default | 23 | 17 | 3 | 0 | 0 | 6 | 0 | 74% |
| Folddisco `-d 0.5 -a 5` | 23 | 17 | 3 | 0 | 0 | 6 | 0 | 74% |
| Folddisco `--confident` | 17 | 17 | 3 | 0 | 0 | 0 | 0 | 100% |
| Folddisco `--sensitive --max-node N` | 17 | 17 | 3 | 0 | 0 | 0 | 0 | 100% |

What each method reports on the eight α/β-hydrolase controls:

| method | matches on control structures | counted as |
| --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 1LPB B:75 B:105 B:110 0.849 Å; 1LPB B:203 B:225 B:218 1.094 Å | false positive |
| 3dgrep `--max-rmsd 1.0` | 1LPB B:75 B:105 B:110 0.849 Å | false positive |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
| 3dgrep `--max-rmsd 1.0` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| 3dgrep `--max-rmsd 1.0` | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| Folddisco, default | 114 true in 25 structures, 1 false | 0 | 0 true in 0 structures, 1 false | 0 |
| Folddisco `-d 0.5 -a 5` | 114 true in 25 structures, 1 false | 0 | 0 true in 0 structures, 1 false | 0 |
| Folddisco `--confident` | 84 true in 24 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, four residues, Tier 2

`1G2F` `F:207,F:212,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 25/25 | 1 | 96% | 100% | 0.98 | 1.00 (25/25) | 3NIS (other, rank 26, 1.377 Å) |
| 3dgrep `--max-rmsd 1.0` | 25/25 | 0 | 100% | 100% | 1.00 | 1.00 (25/25) | none |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 1 false | 0 |
| 3dgrep `--max-rmsd 1.0` | 106 true in 25 structures, 0 false | 0 | 1 true in 1 structures, 0 false | 0 |
| Folddisco, default | 114 true in 25 structures, 15 false | 0 | 0 true in 0 structures, 3 false | 0 |
| Folddisco `-d 0.5 -a 5` | 114 true in 25 structures, 15 false | 0 | 0 true in 0 structures, 3 false | 0 |
| Folddisco `--confident` | 84 true in 24 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, three of the four residues (partial motif), Tier 1

`1G2F` `F:207,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 25/25 | 1 | 96% | 100% | 0.98 | 1.00 (25/25) | 5YZP (other, rank 26, 0.805 Å) |
| 3dgrep `--max-rmsd 1.0` | 25/25 | 1 | 96% | 100% | 0.98 | 1.00 (25/25) | 5YZP (other, rank 26, 0.805 Å) |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 118 true in 25 structures, 0 false | 0 | 65 true in 23 structures, 1 false | 1 true in 1 structures, 0 false |
| 3dgrep `--max-rmsd 1.0` | 118 true in 25 structures, 0 false | 0 | 63 true in 23 structures, 1 false | 1 true in 1 structures, 0 false |
| Folddisco, default | 113 true in 25 structures, 2 false | 0 | 0 | 0 |
| Folddisco `-d 0.5 -a 5` | 113 true in 25 structures, 2 false | 0 | 0 | 0 |
| Folddisco `--confident` | 102 true in 25 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

### Cys2His2 zinc finger, three of the four residues (partial motif), Tier 2

`1G2F` `F:207,F:225,F:229`. Positives: 25 zinc-finger structures.

| method | zinc-finger structures found | false positives | precision | recall | F1 | sensitivity up to the 1st FP | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 25/25 | 7 | 78% | 100% | 0.88 | 1.00 (25/25) | 1PI1 (other, rank 26, 0.526 Å) |
| 3dgrep `--max-rmsd 1.0` | 25/25 | 6 | 81% | 100% | 0.89 | 1.00 (25/25) | 1PI1 (other, rank 26, 0.526 Å) |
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
| 3dgrep, default (`--max-rmsd 1.5`) | 118 true in 25 structures, 2 false | 0 true in 0 structures, 1 false | 65 true in 23 structures, 8 false | 1 true in 1 structures, 0 false |
| 3dgrep `--max-rmsd 1.0` | 118 true in 25 structures, 2 false | 0 | 63 true in 23 structures, 7 false | 1 true in 1 structures, 0 false |
| Folddisco, default | 113 true in 25 structures, 17 false | 0 true in 0 structures, 1 false | 0 | 0 |
| Folddisco `-d 0.5 -a 5` | 113 true in 25 structures, 17 false | 0 true in 0 structures, 1 false | 0 | 0 |
| Folddisco `--confident` | 102 true in 25 structures, 0 false | 0 | 0 | 0 |
| Folddisco `--sensitive --max-node N` | 121 true in 25 structures, 0 false | 0 | 0 | 0 |

## 3. Experiment 2: twelve M-CSA catalytic sites (Folddisco Fig. 1g)

Tier 2 (1000 structures). Each query is the catalytic site of the M-CSA reference structure of one family; the positives are the structures carrying that family's Pfam accession. For the trypsin and subtilisin queries the other clan is neutral (the same triad in another fold is neither asked for nor wrong).

Sensitivity up to the first false positive, per query (structure level):

| family (query structure: residues) | members | 3dgrep, default (`--max-rmsd 1.5`) | 3dgrep `--max-rmsd 1.0` | Folddisco, default | Folddisco `--confident` | Folddisco `--sensitive --max-node N` | Foldseek, default (3Di+AA) | Foldseek `--exhaustive-search 1` | Folddisco, default, re-ranked by RMSD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) (1PQ5: HIS56 ASP99 SER195) | 14 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.21 |
| SB clan serine peptidase (subtilisin) (1S01: ASP32 HIS64 ASN155 SER221) | 13 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 |
| Papain-family cysteine peptidase (1KHQ: GLN19 CYS25 HIS159 ASN175) | 10 | 0.50 | 0.50 | 1.00 | 0.50 | 0.50 | 1.00 | 1.00 | 1.00 |
| Alpha carbonic anhydrase (1CA2: HIS94 HIS96 GLU106 HIS119 THR199) | 10 | 0.90 | 0.90 | 1.00 | 1.00 | 0.90 | 1.00 | 1.00 | 0.10 |
| Thermolysin-like zinc metallopeptidase (1KEI: HIS142 GLU143 HIS146 GLU166 HIS231) | 8 | 0.88 | 0.88 | 0.88 | 0.88 | 0.88 | 1.00 | 1.00 | 0.12 |
| Carboxypeptidase A zinc peptidase (1M4L: HIS69 GLU72 ARG127 HIS196 GLU270) | 8 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.12 |
| C-type lysozyme (glycoside hydrolase family 22) (1DPX: GLU35 ASN46 ASP52 ASN59) | 10 | 0.80 | 0.80 | 1.00 | 0.90 | 1.00 | 1.00 | 1.00 | 0.10 |
| Pancreatic ribonuclease (RNase A) (1RUV: HIS12 LYS41 HIS119 ASP121) | 10 | 0.50 | 0.50 | 0.70 | 0.60 | 0.60 | 1.00 | 1.00 | 0.20 |
| Enolase (7ENL: GLU168 GLU211 LYS345 HIS373 LYS396) | 11 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.82 |
| Class A serine beta-lactamase (1BTL: SER70 LYS73 SER130 GLU166 LYS234) | 11 | 0.82 | 0.82 | 0.91 | 0.91 | 0.82 | 1.00 | 1.00 | 0.09 |
| Triosephosphate isomerase (1TPH: ASN11 LYS13 HIS95 GLU97 GLU165) | 10 | 0.80 | 0.80 | 0.90 | 0.80 | 0.80 | 1.00 | 1.00 | 0.10 |
| Protein tyrosine phosphatase (PTP1B) (1BZC: ASP181 CYS215 ARG221 SER222 GLN262) | 10 | 0.20 | 0.20 | 1.00 | 0.40 | 0.20 | 1.00 | 1.00 | 0.10 |
| **mean of the 12** |  | **0.78** | **0.78** | **0.95** | **0.83** | **0.81** | **1.00** | **1.00** | **0.32** |
| queries with all members ahead of the first FP |  | 4 | 4 | 8 | 5 | 5 | 12 | 12 | 1 |

F1 (structure level), precision and recall under each method's own cut-off:

| family: F1 (members found / members, + false positives) | 3dgrep, default (`--max-rmsd 1.5`) | 3dgrep `--max-rmsd 1.0` | Folddisco, default | Folddisco `--confident` | Folddisco `--sensitive --max-node N` | Foldseek, default (3Di+AA) | Foldseek `--exhaustive-search 1` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | 0.58 (14/14, +20) | 0.80 (14/14, +7) | 0.76 (14/14, +9) | 1.00 (14/14, +0) | 1.00 (14/14, +0) | 0.24 (14/14, +89) | 0.24 (14/14, +90) |
| SB clan serine peptidase (subtilisin) | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 0.70 (13/13, +11) | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 0.21 (13/13, +96) | 0.21 (13/13, +100) |
| Papain-family cysteine peptidase | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 0.65 (10/10, +11) | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 0.19 (10/10, +84) | 0.14 (10/10, +120) |
| Alpha carbonic anhydrase | 0.95 (9/10, +0) | 0.95 (9/10, +0) | 0.43 (10/10, +26) | 1.00 (10/10, +0) | 0.95 (9/10, +0) | 0.15 (10/10, +117) | 0.14 (10/10, +119) |
| Thermolysin-like zinc metallopeptidase | 0.93 (7/8, +0) | 0.93 (7/8, +0) | 0.09 (7/8, +134) | 0.88 (7/8, +1) | 0.74 (7/8, +4) | 0.12 (8/8, +117) | 0.11 (8/8, +133) |
| Carboxypeptidase A zinc peptidase | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 0.30 (8/8, +37) | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 0.11 (8/8, +132) | 0.10 (8/8, +143) |
| C-type lysozyme (glycoside hydrolase family 22) | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.49 (10/10, +21) | 0.95 (9/10, +0) | 1.00 (10/10, +0) | 0.69 (10/10, +9) | 0.50 (10/10, +20) |
| Pancreatic ribonuclease (RNase A) | 0.67 (5/10, +0) | 0.67 (5/10, +0) | 0.32 (9/10, +37) | 0.75 (6/10, +0) | 0.75 (6/10, +0) | 0.14 (10/10, +122) | 0.13 (10/10, +130) |
| Enolase | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 0.36 (11/11, +39) | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 0.11 (11/11, +173) | 0.10 (11/11, +201) |
| Class A serine beta-lactamase | 0.90 (9/11, +0) | 0.90 (9/11, +0) | 0.24 (11/11, +71) | 0.95 (10/11, +0) | 0.86 (9/11, +1) | 0.11 (11/11, +178) | 0.10 (11/11, +195) |
| Triosephosphate isomerase | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.38 (9/10, +28) | 0.89 (8/10, +0) | 0.89 (8/10, +0) | 0.11 (10/10, +163) | 0.10 (10/10, +179) |
| Protein tyrosine phosphatase (PTP1B) | 0.33 (2/10, +0) | 0.33 (2/10, +0) | 0.11 (10/10, +159) | 0.57 (4/10, +0) | 0.33 (2/10, +0) | 0.08 (10/10, +238) | 0.07 (10/10, +262) |
| **mean F1** | **0.82** | **0.84** | **0.40** | **0.89** | **0.85** | **0.19** | **0.16** |
| mean precision | 95% | 97% | 28% | 99% | 96% | 11% | 9% |
| mean recall | 78% | 78% | 97% | 83% | 81% | 100% | 100% |

First false positive of each query:

| family | 3dgrep, default (`--max-rmsd 1.5`) | Folddisco, default | Folddisco `--confident` | Foldseek, default (3Di+AA) |
| --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | 2G7Z (other, rank 15, 0.623 Å) | 3II2 (other, rank 15, 0.099 Å) | none | 4Q63 (other, rank 15, 32 bits) |
| SB clan serine peptidase (subtilisin) | none | 1X9Z (other, rank 14, 1.112 Å) | none | 4RSH (other, rank 14, 31 bits) |
| Papain-family cysteine peptidase | none | 1LPB (other, rank 11, 0.865 Å) | none | 2X4J (other, rank 11, 23 bits) |
| Alpha carbonic anhydrase | none | 3CT6 (other, rank 11, 1.145 Å) | none | 2E12 (other, rank 11, 17 bits) |
| Thermolysin-like zinc metallopeptidase | none | 2V27 (other, rank 8, 1.349 Å) | 1FIN (other, rank 8, 0.769 Å) | 2E12 (other, rank 9, 18 bits) |
| Carboxypeptidase A zinc peptidase | none | 6NIF (other, rank 9, 0.800 Å) | none | 5TC6 (other, rank 9, 44 bits) |
| C-type lysozyme (glycoside hydrolase family 22) | none | 2QYZ (other, rank 11, 0.966 Å) | none | 4MLM (other, rank 11, 15 bits) |
| Pancreatic ribonuclease (RNase A) | none | 2WBS (other, rank 8, 1.498 Å) | none | 2WKD (other, rank 11, 19 bits) |
| Enolase | none | 5W87 (other, rank 12, 1.297 Å) | none | 4Y9M (other, rank 12, 70 bits) |
| Class A serine beta-lactamase | none | 3U8V (other, rank 11, 0.718 Å) | none | 7CU9 (other, rank 12, 27 bits) |
| Triosephosphate isomerase | none | 1M40 (other, rank 10, 0.683 Å) | none | 1RHC (other, rank 11, 95 bits) |
| Protein tyrosine phosphatase (PTP1B) | none | 1LN0 (other, rank 11, 0.030 Å) | none | 6S5X (other, rank 11, 45 bits) |

## 4. Experiment 3: conformational states and a held-out pocket (Folddisco Fig. 2b)

Kinases in Tier 2 by KLIFS state: 13 DFG-in (1ATP, 1FGK, 1FIN, 1HCK, 1IR3, 1JNK, 1M17, 1QMZ, 1XKK, 2GQG, 2SRC, 3LCK, 3PP0), 12 DFG-out (1IEP, 1IRK, 1OPJ, 1T46, 1W82, 2HYY, 2OG8, 3BEA, 3CS9, 3F82, 4ASD, 4BKJ), 2 without a state (1A06, 1CSN). The motif is the β3 lysine, the αC glutamate and Asp-Phe-Gly.

### `dfg_out`: `1IEP` `A:271,A:286,A:381,A:382,A:383` (LYS GLU ASP PHE GLY), DFG-out

Positives: the 12 kinases KLIFS calls DFG-out. The 13 DFG-in kinases are the wrong state, and a hit on one is a false positive, as is a hit on a non-kinase. Kinases without a KLIFS state are neutral.

| method | DFG-out found | DFG-in found (wrong state) | non-kinases | precision | recall | F1 | sensitivity up to the 1st FP | AUROC, right state ahead of wrong state | RMSD Å of DFG-out hits: median (range) | RMSD Å of DFG-in hits: median (range) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.19 (0.00-0.76) | - |
| 3dgrep `--max-rmsd 1.0` | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.19 (0.00-0.76) | - |
| 3dgrep `--max-rmsd 3.0` (every candidate, to see the RMSD of both states) | 7/12 | 0/13 | 0 | 100% | 58% | 0.74 | 0.58 | 0.79 | 0.19 (0.00-0.76) | - |
| 3dgrep `--coverage 0.75` (one of the five residues may be left out) | 11/12 | 0/13 | 4 | 73% | 92% | 0.81 | 0.92 | 0.96 | 0.45 (0.00-0.76) | - |
| Folddisco, default | 10/12 | 9/13 | 178 | 5% | 83% | 0.10 | 0.58 | 0.86 | 0.43 (0.00-0.91) | 0.71 (0.06-1.36) |
| Folddisco `--confident` | 9/12 | 0/13 | 0 | 100% | 75% | 0.86 | 0.75 | 0.88 | 0.40 (0.00-0.91) | - |
| Folddisco `--sensitive --max-node N` | 8/12 | 0/13 | 1 | 89% | 67% | 0.76 | 0.67 | 0.83 | 0.33 (0.00-0.91) | - |
| Foldseek, default (3Di+AA) | 12/12 | 13/13 | 108 | 9% | 100% | 0.17 | 0.33 | 0.79 | - | - |

### `dfg_in`: `1ATP` `E:72,E:91,E:184,E:185,E:186` (LYS GLU ASP PHE GLY), DFG-in

Positives: the 13 kinases KLIFS calls DFG-in. The 12 DFG-out kinases are the wrong state, and a hit on one is a false positive, as is a hit on a non-kinase. Kinases without a KLIFS state are neutral.

| method | DFG-in found | DFG-out found (wrong state) | non-kinases | precision | recall | F1 | sensitivity up to the 1st FP | AUROC, right state ahead of wrong state | RMSD Å of DFG-in hits: median (range) | RMSD Å of DFG-out hits: median (range) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--max-rmsd 1.5`) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.44 (0.00-0.72) | - |
| 3dgrep `--max-rmsd 1.0` | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.44 (0.00-0.72) | - |
| 3dgrep `--max-rmsd 3.0` (every candidate, to see the RMSD of both states) | 3/13 | 0/12 | 0 | 100% | 23% | 0.38 | 0.23 | 0.62 | 0.44 (0.00-0.72) | - |
| 3dgrep `--coverage 0.75` (one of the five residues may be left out) | 8/13 | 1/12 | 4 | 62% | 62% | 0.62 | 0.62 | 0.79 | 0.48 (0.00-0.72) | 1.24 (1.24-1.24) |
| Folddisco, default | 10/13 | 6/12 | 124 | 7% | 77% | 0.13 | 0.62 | 0.78 | 0.39 (0.00-1.41) | 2.97 (0.67-3.06) |
| Folddisco `--confident` | 7/13 | 0/12 | 0 | 100% | 54% | 0.70 | 0.54 | 0.77 | 0.44 (0.00-0.78) | - |
| Folddisco `--sensitive --max-node N` | 5/13 | 0/12 | 0 | 100% | 38% | 0.56 | 0.38 | 0.69 | 0.72 (0.00-2.86) | - |
| Foldseek, default (3Di+AA) | 13/13 | 12/12 | 98 | 11% | 100% | 0.19 | 0.69 | 0.88 | - | - |

### Holdout pocket: `3HS4` `--ligand AZM`

The pocket 3dgrep derives (13 residues within 5 Å of the ligand): A:GLN92 A:HIS94 A:HIS96 A:GLU106 A:HIS119 A:VAL121 A:PHE131 A:VAL143 A:SER197 A:LEU198 A:THR199 A:THR200 A:TRP209. Positives: the 10 structures of the family.

| method | family members found | false positives | precision | recall | F1 | precision@10 | sensitivity up to the 1st FP | first false positive | residues matched in members | most residues matched in a non-member |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--ligand`, default (exact types, coverage 0.3) | 10/10 | 244 | 4% | 100% | 0.08 | 1.00 | 1.00 | 4XTL (other, rank 11, 1.133 Å) | 7-13 | 5 |
| 3dgrep `--ligand --group` (coverage 0.3) | 10/10 | 985 | 1% | 100% | 0.02 | 1.00 | 1.00 | 2YMO (other, rank 11, 1.404 Å) | 9-13 | 7 |
| Folddisco, default, the same residues | 10/10 | 669 | 1% | 100% | 0.03 | 1.00 | 1.00 | 2R0X (other, rank 11, 7.614 Å) | 9-13 | 10 |
| Folddisco `--confident`, the same residues | 9/10 | 0 | 100% | 90% | 0.95 | 0.90 | 0.90 | none | 12-13 | 0 |
| Foldseek, default (whole structure) | 10/10 | 118 | 8% | 100% | 0.14 | 1.00 | 1.00 | 2XSQ (other, rank 11, 15 bits) | - | - |

## 5. Experiment 4: systems and scaling (Folddisco Fig. 1h)

Index build. Median wall time of 3 builds, largest peak RSS of the three (`ru_maxrss` of the one process).

| structures | threads | tool | wall s | peak RSS MiB | on disk MiB | KiB / structure |
| --- | --- | --- | --- | --- | --- | --- |
| 256 | 1 | 3dgrep | 6.78 | 1510 | 249.5 | 998 |
| 256 | 1 | folddisco | 13.30 | 8143 | 45.2 | 181 |
| 256 | 1 | foldseek | 0.87 | 47 | 0.6 | 3 |
| 256 | 12 | 3dgrep | 6.55 | 1528 | 249.5 | 998 |
| 256 | 12 | folddisco | 7.79 | 7759 | 45.2 | 181 |
| 256 | 12 | foldseek | 0.20 | 127 | 0.6 | 3 |
| 1000 | 1 | 3dgrep | 33.34 | 4477 | 821.8 | 842 |
| 1000 | 1 | folddisco | 31.89 | 8185 | 111.3 | 114 |
| 1000 | 1 | foldseek | 3.29 | 63 | 2.5 | 3 |
| 1000 | 12 | 3dgrep | 30.02 | 4481 | 821.8 | 842 |
| 1000 | 12 | folddisco | 10.21 | 7867 | 111.3 | 114 |
| 1000 | 12 | foldseek | 0.60 | 148 | 2.5 | 3 |

Query latency over the 12 M-CSA queries: each query is run once unmeasured and then 5 times; the median of those is the query's time; the table gives the median (p50) and the 95th percentile (nearest rank: the second slowest of 12 is not reached, so it is the slowest query) over the 12 queries. *Process* is the whole command from outside, the same for the three tools; *search* is 3dgrep's own timer.

| structures | threads | tool | process p50 ms | process p95 ms | fastest query | slowest query | search p50 ms | search p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | 1 | 3dgrep | 6.86 | 7.69 | 5.80 | 7.69 | 0.88 | 1.87 |
| 256 | 1 | folddisco | 97.43 | 291.3 | 44.12 | 291.3 | - | - |
| 256 | 1 | foldseek | 3177.5 | 3240.9 | 3143.4 | 3240.9 | - | - |
| 256 | 12 | 3dgrep | 6.42 | 7.54 | 5.01 | 7.54 | 0.87 | 1.84 |
| 256 | 12 | folddisco | 38.87 | 59.40 | 24.15 | 59.40 | - | - |
| 256 | 12 | foldseek | 830.4 | 866.0 | 801.9 | 866.0 | - | - |
| 1000 | 1 | 3dgrep | 8.44 | 12.81 | 6.70 | 12.81 | 2.83 | 7.09 |
| 1000 | 1 | folddisco | 350.1 | 1101.8 | 156.5 | 1101.8 | - | - |
| 1000 | 1 | foldseek | 3257.8 | 3395.9 | 3166.5 | 3395.9 | - | - |
| 1000 | 12 | 3dgrep | 8.41 | 12.89 | 6.36 | 12.89 | 2.82 | 7.09 |
| 1000 | 12 | folddisco | 68.14 | 179.2 | 39.62 | 179.2 | - | - |
| 1000 | 12 | foldseek | 887.2 | 948.2 | 786.8 | 948.2 | - | - |

Binaries and source:

| tool | binary | dynamic libraries linked (arm64) | source | dependencies |
| --- | --- | --- | --- | --- |
| 3dgrep | 2.17 MiB | 1 | 5,381 lines of Blood in 15 files, plus 4,812 lines of tests in 14 files | none outside the Blood standard library |
| folddisco | 10.08 MiB universal, arm64 slice 4.93 MiB | 3 | 21,810 lines of Rust in 62 files under `src/` (25,634 in the repository) | 12 direct crates, 84 in `Cargo.lock` |
| foldseek | 49.26 MiB universal, arm64 slice 25.80 MiB | 10 | 22,938 lines of C/C++ in 73 files under `src/`, plus 709,687 lines in 1558 files of bundled libraries under `lib/` | bundled (MMseqs2 and others under `lib/`) |

## 6. Ablation: the specificity score and partial matches (3dgrep only)

Every 3dgrep hit carries a `score`, and `--sort score` orders the hits by it instead of by residues matched and then RMSD:

    idf(hit)   = sum over the query triplets the hit matched of ln((N + 1) / (df + 1))
    score(hit) = idf(hit) / (sqrt(L) * (1 + rmsd))

N is the number of structures in the index, df the number of structures in which the index holds a triplet of the same residue types and distances as that query triplet, L the number of residues the hit's structure has in the index, rmsd the CA+CB RMSD of the hit. The score never decides which alignments are reported, only their order. `--coverage F` reports alignments that leave out query residues (at least F of them matched, never fewer than three).

The twelve families were split in two by a rule that knows no result (the six names with the smallest SHA-256 are the development half): **development** carboxypeptidase_a, enolase, rnase_a, thermolysin, triosephosphate_isomerase, tyrosine_phosphatase; **held out** beta_lactamase_a, carbonic_anhydrase, lysozyme_c, papain, subtilisin, trypsin. Settings were looked at on the development half only; the held-out half was run with the settings below once they were fixed.

Sensitivity up to the first false positive per family, with (members found / members, + false positives). The two Folddisco columns are those of experiment 2, for comparison.

| family | split | query residues | 3dgrep every residue, RMSD order (the default) | 3dgrep every residue, `--sort score` | 3dgrep `--coverage 0.75`, RMSD order | 3dgrep `--coverage 0.75 --sort score` | 3dgrep `--coverage 0.6`, RMSD order | 3dgrep `--coverage 0.6 --sort score` | Folddisco, default | Folddisco `--confident` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PA clan serine peptidase (trypsin) | held out | 3 | 1.00 (14/14, +20) | 0.64 (14/14, +20) | 1.00 (14/14, +20) | 0.64 (14/14, +20) | 1.00 (14/14, +20) | 0.64 (14/14, +20) | 1.00 (14/14, +9) | 1.00 (14/14, +0) |
| SB clan serine peptidase (subtilisin) | held out | 4 | 1.00 (13/13, +0) | 1.00 (13/13, +0) | 1.00 (13/13, +7) | 1.00 (13/13, +7) | 1.00 (13/13, +7) | 1.00 (13/13, +7) | 1.00 (13/13, +11) | 1.00 (13/13, +0) |
| Papain-family cysteine peptidase | held out | 4 | 0.50 (5/10, +0) | 0.50 (5/10, +0) | 1.00 (10/10, +18) | 0.80 (10/10, +18) | 1.00 (10/10, +18) | 0.80 (10/10, +18) | 1.00 (10/10, +11) | 0.50 (5/10, +0) |
| Alpha carbonic anhydrase | held out | 5 | 0.90 (9/10, +0) | 0.90 (9/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +0) | 1.00 (10/10, +25) | 1.00 (10/10, +25) | 1.00 (10/10, +26) | 1.00 (10/10, +0) |
| Thermolysin-like zinc metallopeptidase | development | 5 | 0.88 (7/8, +0) | 0.88 (7/8, +0) | 0.88 (7/8, +3) | 0.88 (7/8, +3) | 0.88 (7/8, +69) | 0.88 (7/8, +69) | 0.88 (7/8, +134) | 0.88 (7/8, +1) |
| Carboxypeptidase A zinc peptidase | development | 5 | 1.00 (8/8, +0) | 1.00 (8/8, +0) | 1.00 (8/8, +1) | 1.00 (8/8, +1) | 1.00 (8/8, +127) | 1.00 (8/8, +127) | 1.00 (8/8, +37) | 1.00 (8/8, +0) |
| C-type lysozyme (glycoside hydrolase family 22) | held out | 4 | 0.80 (8/10, +0) | 0.80 (8/10, +0) | 1.00 (10/10, +42) | 1.00 (10/10, +42) | 1.00 (10/10, +42) | 1.00 (10/10, +42) | 1.00 (10/10, +21) | 0.90 (9/10, +0) |
| Pancreatic ribonuclease (RNase A) | development | 4 | 0.50 (5/10, +0) | 0.50 (5/10, +0) | 0.70 (7/10, +19) | 0.60 (7/10, +19) | 0.70 (7/10, +19) | 0.60 (7/10, +19) | 0.70 (9/10, +37) | 0.60 (6/10, +0) |
| Enolase | development | 5 | 1.00 (11/11, +0) | 1.00 (11/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +1) | 1.00 (11/11, +60) | 1.00 (11/11, +60) | 1.00 (11/11, +39) | 1.00 (11/11, +0) |
| Class A serine beta-lactamase | held out | 5 | 0.82 (9/11, +0) | 0.82 (9/11, +0) | 1.00 (11/11, +1) | 1.00 (11/11, +1) | 1.00 (11/11, +170) | 1.00 (11/11, +170) | 0.91 (11/11, +71) | 0.91 (10/11, +0) |
| Triosephosphate isomerase | development | 5 | 0.80 (8/10, +0) | 0.80 (8/10, +0) | 0.80 (8/10, +4) | 0.80 (8/10, +4) | 0.80 (9/10, +63) | 0.80 (9/10, +63) | 0.90 (9/10, +28) | 0.80 (8/10, +0) |
| Protein tyrosine phosphatase (PTP1B) | development | 5 | 0.20 (2/10, +0) | 0.20 (2/10, +0) | 0.40 (4/10, +2) | 0.40 (4/10, +2) | 0.40 (9/10, +157) | 0.40 (9/10, +157) | 1.00 (10/10, +159) | 0.40 (4/10, +0) |
| **mean, development** |  |  | **0.729** | **0.729** | **0.796** | **0.779** | **0.796** | **0.779** | **0.912** | **0.779** |
| **mean, held out** |  |  | **0.836** | **0.777** | **1.000** | **0.907** | **1.000** | **0.907** | **0.985** | **0.885** |
| **mean, all twelve** |  |  | **0.783** | **0.753** | **0.898** | **0.843** | **0.898** | **0.843** | **0.949** | **0.832** |

The same runs by split: mean sensitivity up to the 1st FP, mean average precision and mean F1 over the families of the split, and members found and false positives summed over them.

| setting | development: sensitivity up to the 1st FP | development: average precision | development: F1 | development: members found | development: false positives | held out: sensitivity up to the 1st FP | held out: average precision | held out: F1 | held out: members found | held out: false positives |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep every residue, RMSD order (the default) | 0.729 | 0.729 | 0.804 | 41/57 | 0 | 0.836 | 0.836 | 0.831 | 58/68 | 20 |
| 3dgrep every residue, `--sort score` | 0.729 | 0.729 | 0.804 | 41/57 | 0 | 0.777 | 0.828 | 0.831 | 58/68 | 20 |
| 3dgrep `--coverage 0.75`, RMSD order | 0.796 | 0.796 | 0.715 | 45/57 | 30 | 1.000 | 1.000 | 0.696 | 68/68 | 88 |
| 3dgrep `--coverage 0.75 --sort score` | 0.779 | 0.794 | 0.715 | 45/57 | 30 | 0.907 | 0.988 | 0.696 | 68/68 | 88 |
| 3dgrep `--coverage 0.6`, RMSD order | 0.796 | 0.872 | 0.210 | 51/57 | 495 | 1.000 | 1.000 | 0.463 | 68/68 | 282 |
| 3dgrep `--coverage 0.6 --sort score` | 0.779 | 0.862 | 0.210 | 51/57 | 495 | 0.907 | 0.988 | 0.463 | 68/68 | 282 |
| Folddisco, default | 0.912 | 0.933 | 0.262 | 54/57 | 434 | 0.985 | 0.997 | 0.544 | 68/68 | 149 |
| Folddisco `--confident` | 0.779 | 0.779 | 0.848 | 44/57 | 1 | 0.885 | 0.885 | 0.928 | 61/68 | 0 |

What each term of the score does. The hits of the RMSD-ordered run at each coverage, put in the order of the score (A) and of the score with a term taken out (B, C, D): mean sensitivity up to the 1st FP / mean average precision.

| `--coverage` | order of the hits | development | held out | all twelve |
| --- | --- | --- | --- | --- |
| 1.0 | residues matched, then RMSD (the default order) | 0.729 / 0.729 | 0.836 / 0.836 | 0.783 / 0.783 |
| 1.0 | A: idf / (√L · (1 + rmsd)): the score | 0.729 / 0.729 | 0.777 / 0.828 | 0.753 / 0.778 |
| 1.0 | B: idf / (1 + rmsd): no length term | 0.729 / 0.729 | 0.836 / 0.836 | 0.783 / 0.783 |
| 1.0 | C: idf / √L: no RMSD term | 0.729 / 0.729 | 0.670 / 0.766 | 0.699 / 0.748 |
| 1.0 | D: idf alone | 0.729 / 0.729 | 0.836 / 0.836 | 0.783 / 0.783 |
| 0.75 | residues matched, then RMSD (the default order) | 0.796 / 0.796 | 1.000 / 1.000 | 0.898 / 0.898 |
| 0.75 | A: idf / (√L · (1 + rmsd)): the score | 0.779 / 0.794 | 0.907 / 0.988 | 0.843 / 0.891 |
| 0.75 | B: idf / (1 + rmsd): no length term | 0.796 / 0.796 | 1.000 / 1.000 | 0.898 / 0.898 |
| 0.75 | C: idf / √L: no RMSD term | 0.562 / 0.735 | 0.550 / 0.841 | 0.556 / 0.788 |
| 0.75 | D: idf alone | 0.796 / 0.796 | 0.883 / 0.936 | 0.840 / 0.866 |
| 0.6 | residues matched, then RMSD (the default order) | 0.796 / 0.872 | 1.000 / 1.000 | 0.898 / 0.936 |
| 0.6 | A: idf / (√L · (1 + rmsd)): the score | 0.779 / 0.862 | 0.907 / 0.988 | 0.843 / 0.925 |
| 0.6 | B: idf / (1 + rmsd): no length term | 0.796 / 0.875 | 1.000 / 1.000 | 0.898 / 0.938 |
| 0.6 | C: idf / √L: no RMSD term | 0.562 / 0.760 | 0.550 / 0.841 | 0.556 / 0.800 |
| 0.6 | D: idf alone | 0.796 / 0.849 | 0.883 / 0.936 | 0.840 / 0.892 |

The queries of experiment 1 in both orders (structure level). These queries are not part of the split: the triad on Tier 2 is the case that prompted the score.

| corpus | query | 3dgrep setting | positives found | false positives | PA clan, SB clan found | sensitivity up to the 1st FP | average precision | first false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tier 1 | serine_triad | `--max-rmsd 1.5`, RMSD order (the default) | 25/25 | 6 | 13/13, 12/12 | 0.96 (24/25) | 0.998 | 1LPB (control, rank 25, 0.849 Å) |
| Tier 1 | serine_triad | `--max-rmsd 1.5 --sort score` | 25/25 | 6 | 13/13, 12/12 | 1.00 (25/25) | 1.000 | 2GTI (other, rank 26, 1.168 Å) |
| Tier 1 | serine_triad | `--max-rmsd 1.0`, RMSD order | 25/25 | 1 | 13/13, 12/12 | 0.96 (24/25) | 0.998 | 1LPB (control, rank 25, 0.849 Å) |
| Tier 1 | serine_triad | `--max-rmsd 1.0 --sort score` | 25/25 | 1 | 13/13, 12/12 | 1.00 (25/25) | 1.000 | 1LPB (control, rank 26, 0.849 Å) |
| Tier 1 | zinc_finger_4 | `--max-rmsd 1.5`, RMSD order (the default) | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 1 | zinc_finger_4 | `--max-rmsd 1.5 --sort score` | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 1 | zinc_finger_4 | `--max-rmsd 1.0`, RMSD order | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 1 | zinc_finger_4 | `--max-rmsd 1.0 --sort score` | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 1 | zinc_finger_3 | `--max-rmsd 1.5`, RMSD order (the default) | 25/25 | 1 | - | 1.00 (25/25) | 1.000 | 5YZP (other, rank 26, 0.805 Å) |
| Tier 1 | zinc_finger_3 | `--max-rmsd 1.5 --sort score` | 25/25 | 1 | - | 0.96 (24/25) | 0.998 | 5YZP (other, rank 25, 0.805 Å) |
| Tier 1 | zinc_finger_3 | `--max-rmsd 1.0`, RMSD order | 25/25 | 1 | - | 1.00 (25/25) | 1.000 | 5YZP (other, rank 26, 0.805 Å) |
| Tier 1 | zinc_finger_3 | `--max-rmsd 1.0 --sort score` | 25/25 | 1 | - | 0.96 (24/25) | 0.998 | 5YZP (other, rank 25, 0.805 Å) |
| Tier 2 | serine_triad | `--max-rmsd 1.5`, RMSD order (the default) | 27/27 | 20 | 14/14, 13/13 | 0.52 (14/27) | 0.952 | 3MD1 (other, rank 15, 0.672 Å) |
| Tier 2 | serine_triad | `--max-rmsd 1.5 --sort score` | 27/27 | 20 | 14/14, 13/13 | 0.30 (8/27) | 0.898 | 3MD1 (other, rank 9, 0.672 Å) |
| Tier 2 | serine_triad | `--max-rmsd 1.0`, RMSD order | 27/27 | 7 | 14/14, 13/13 | 0.52 (14/27) | 0.952 | 3MD1 (other, rank 15, 0.672 Å) |
| Tier 2 | serine_triad | `--max-rmsd 1.0 --sort score` | 27/27 | 7 | 14/14, 13/13 | 0.30 (8/27) | 0.939 | 3MD1 (other, rank 9, 0.672 Å) |
| Tier 2 | zinc_finger_4 | `--max-rmsd 1.5`, RMSD order (the default) | 25/25 | 1 | - | 1.00 (25/25) | 1.000 | 3NIS (other, rank 26, 1.377 Å) |
| Tier 2 | zinc_finger_4 | `--max-rmsd 1.5 --sort score` | 25/25 | 1 | - | 0.96 (24/25) | 0.998 | 3NIS (other, rank 25, 1.377 Å) |
| Tier 2 | zinc_finger_4 | `--max-rmsd 1.0`, RMSD order | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 2 | zinc_finger_4 | `--max-rmsd 1.0 --sort score` | 25/25 | 0 | - | 1.00 (25/25) | 1.000 | none |
| Tier 2 | zinc_finger_3 | `--max-rmsd 1.5`, RMSD order (the default) | 25/25 | 7 | - | 1.00 (25/25) | 1.000 | 1PI1 (other, rank 26, 0.526 Å) |
| Tier 2 | zinc_finger_3 | `--max-rmsd 1.5 --sort score` | 25/25 | 7 | - | 0.92 (23/25) | 0.990 | 1PI1 (other, rank 24, 0.526 Å) |
| Tier 2 | zinc_finger_3 | `--max-rmsd 1.0`, RMSD order | 25/25 | 6 | - | 1.00 (25/25) | 1.000 | 1PI1 (other, rank 26, 0.526 Å) |
| Tier 2 | zinc_finger_3 | `--max-rmsd 1.0 --sort score` | 25/25 | 6 | - | 0.92 (23/25) | 0.991 | 1PI1 (other, rank 24, 0.526 Å) |

<!-- hand:analysis:begin (written by hand; run_folddisco_comparison.py keeps this block) -->

## 7. Analysis

### What the experiments say

**Experiment 1.** The two motif tools differ most on the trypsin triad. Folddisco's four settings all return the 13 (Tier 1) or 14 (Tier 2) PA-clan structures and no subtilisin; 3dgrep returns both clans in both tiers. Folddisco is the more precise of the two: no false positive in Tier 1, and none in Tier 2 with `--confident` or `--sensitive`, against 6 and 20 for 3dgrep at its default cut-off (1 and 7 at `--max-rmsd 1.0`). A 1,000-structure corpus holds enough chance Ser-His-Asp arrangements under 1 Å that RMSD alone cannot keep them below a convergent family whose own fits are 0.77 to 0.89 Å; that is why the sensitivity up to the first false positive falls from 0.96 to 0.52 between the tiers, and it is the open ranking problem of this report. Neither tool reports a zinc finger with its ligands in reversed order, because there is none to find; 3dgrep reports order-permuted and cross-chain matches of the 3-residue motif (65 in 23 structures) that Folddisco does not list.

**Experiment 2.** On the measure Folddisco's paper uses, Folddisco's default wins (0.95 against 0.78), and it does so by reporting much more: 583 false positives over the twelve queries, placed after the family by its score. Take that score away (its own hits put in RMSD order) and the figure falls to 0.32, since its partial matches of two residues have the smallest RMSD. With a cut-off applied the two tools are close: mean F1 0.89 for Folddisco `--confident`, 0.85 for `--sensitive`, 0.82 and 0.84 for 3dgrep, 0.40 for Folddisco's default. 3dgrep's misses have two causes that the default cannot get around: a catalytic residue that is not the standard amino acid in the deposited structure (in all five papain-family structures it misses, the catalytic cysteine is the one residue left unmatched at `--coverage 0.75`), and a site that moves between structures (the protein tyrosine phosphatase query finds 2 of 10 with all five residues, 4 with four, 9 with three).

**Experiment 3.** Neither motif tool, at a setting with a cut-off, ever reports a kinase in the wrong DFG state: 3dgrep's default and Folddisco's `--confident` both have 0 wrong-state hits for both queries. They differ in recall: Folddisco `--confident` 9/12 and 7/13, 3dgrep 7/12 and 3/13. For 3dgrep the separation is not a margin in RMSD: raising `--max-rmsd` to 3.0 adds nothing, so the missing kinases and all wrong-state kinases fail the pair-distance tolerance of the index lookup before any superposition. Folddisco's default lists kinases of both states (9/13 and 6/12 of the wrong one) and over a hundred non-kinases, with overlapping RMSD ranges, so its `--confident` filter is what separates the states. Foldseek finds every kinase of both states. The `--coverage 0.75` row was added after the ablation of section 6, with the setting taken from there and not chosen on kinases: 11/12 DFG-out with no wrong-state hit, 8/13 DFG-in with one (1W82 at 1.24 Å), and four non-kinases in each list.

The held-out pocket (carbonic anhydrase with acetazolamide, a family and ligand the pocket defaults were never tried on) is found completely by all three tools, family first. 3dgrep's default coverage of 0.3 is too loose at this corpus size: 244 non-members follow the family. Members match 7 to 13 of the 13 pocket residues and no non-member matches more than 5, so the information to cut the list is in the output, but the default does not use it. Folddisco `--confident` reports 9 of the 10 members and nothing else.

**Experiment 4.** 3dgrep answers in 6 to 8 ms because a query maps the index and reads only the postings it probes; its own search timer is 1 to 3 ms and the rest is process start. Partial matching costs little: with `--coverage 0.75` the same twelve queries on Tier 2 take 9.1 ms (p50) against 8.3 ms, measured separately in the same way. Its build is the weak side: 30 s and 4.5 GiB of peak memory for 1,000 structures, with 12 threads saving only 10% over one, because writing the index (one sort of all postings) is a single thread. Folddisco builds the same corpus in 10 s on 12 threads and its index is 7.4 times smaller. Its peak memory is about 8 GiB for both corpus sizes, which looks like a fixed allocation and not a cost per structure; 3dgrep's grows with the corpus (1.5 GiB for 256 structures, 4.5 GiB for 1,000) and would pass the 24 GiB of this machine at roughly 5,000 structures.

**Section 6 (the Task 4 ablation).** The score was specified before it was measured and was not changed afterwards. On the development families it was no better than RMSD order at any coverage; taking it apart there showed the length term as the cause (the order without it, B, ties RMSD order; the order without the RMSD term, C, is far worse). The held-out families, run once, agree: the score lowers the mean at both coverages, mostly through the trypsin query, where dividing by the square root of the structure's size pushes PA-clan entries with two chains in the file (3RP2, 1TRN, 4CHA: 448 to 477 residues) below a 162-residue unrelated protein that fits at 0.64 Å. With every residue matched all hits of a query have the same IDF, so the score can then only reorder by size. It improves one case, the triad in Tier 1 (0.96 to 1.00: 1LPB falls below the last positive), and makes the Tier 2 triad worse (0.52 to 0.30). Partial matching is the change that helps, on both halves, and its size on the held-out half (0.836 to 1.000) is larger than on the half where it was first looked at (0.729 to 0.796), which is the opposite of what overfitting would show. `--coverage 0.6` adds false positives (777 against 118 over the twelve queries) without a higher sensitivity. Neither default was changed: `--sort rmsd` and, for `--residues`, coverage 1.0.

### Architecture

**Folddisco** indexes pairs of residues. As its paper describes, a pair's residue types and geometry (distances and angles of the two backbone frames) are packed into a 32-bit key, and the posting of a key lists structures, not positions. That is why the index is small and why the design reaches the tens of millions of structures it was built for. The price is paid at query time, when candidate structures are opened again to locate the residues and compute an RMSD (checked here: with the structure folder moved away, a query against an intact index fails with `Failed to read CIF file`), and in specificity: a pair key carries less geometry than a triangle, which the IDF weighting and the `--confident` filter then make up for.

**3dgrep** indexes triangles of residues with the residue positions in each posting, and stores CA and virtual-CB coordinates of every residue in the index file. Consequences measured here:

- A query needs no structure file. Seeds from the postings are grown and superposed (Kabsch, CA+CB) from the mapped coordinates; that is the 6 to 8 ms.
- A hit is an explicit residue-to-residue mapping in any sequence order and across chains, with one RMSD definition for every hit. Convergent sites are found because nothing in a key depends on sequence order or fold.
- The index is large (842 KiB per structure at 1,000 structures against 114) and the build holds all postings in memory. Extrapolating the measured sizes linearly, 50 million structures would need about 39 TiB for 3dgrep and about 5 TiB for Folddisco, less if its cost per structure keeps falling as it does between the two tiers. 3dgrep is a tool for thousands of structures on a laptop, not for the AlphaFold database.

Outside search quality, three properties of 3dgrep have no counterpart in the other two tools:

- The capabilities of the binary are checked by the compiler. `package.blood` grants no `.Net` and no `.Process`; the MCP server and the index store declare `needs { std.sys.Fs }` and nothing else, so a reviewer can read from the signatures that a local query cannot make a network request. The server opens files without following symbolic links and compares the identity of the descriptor it opened with what it saw before opening.
- `--tui` draws a hit against the query in the terminal (Braille cells, heavy atoms and bonds of the motif residues and their neighbours) from the same single binary.
- One 2.2 MiB executable with one linked system library. Folddisco's arm64 slice is 4.9 MiB with 84 crates in its lock file; Foldseek's is 25.8 MiB. The line counts (5,381 against 21,810 and 22,938 plus bundled libraries) compare unequal scopes: Folddisco and Foldseek read more formats and do more than these experiments use.

### Limits that remain in 3dgrep

- Ranking of 3-residue motifs in a larger corpus (the Tier 2 triad). Neither RMSD order nor the IDF score solves it, and Folddisco does not solve it either; it avoids it by not finding the convergent family.
- Exact residue identity by default. A modified residue (oxidised cysteine in papain structures) or a substitution loses the whole site unless `--coverage` or `--group` is given.
- All-or-nothing matching by default. `--coverage 0.75` is better on the primary metric in both halves of the ablation and for both kinase queries, and is not the default because it costs precision; that trade is a decision for the maintainer.
- The pocket default (coverage 0.3) is too permissive on 1,000 structures.
- Index size, build memory five to six times the index file, and a single-threaded write phase.
- The 12 Å window: residues further apart than that are not connected by any triangle.

### Caveats

- One machine (Apple M4 Pro, 12 cores, 24 GiB), a laptop in use; timings are medians of 3 builds or 5 queries.
- **The timings were taken on battery.** The system power log shows the laptop on battery from 20:42 on the day of the run, and its battery setting is macOS Low Power Mode; experiment 4 ran from 21:58 to 22:16. All three tools were timed in that one state, in one run, so they are comparable with each other, but the absolute times are probably slower than on mains power. For scale: the 256-structure 3dgrep index build takes 6.3 to 6.8 s here and took 4.17 s when it was measured for Milestone 7 (earlier binary, power state not recorded). Whether that difference is the power mode or the binary was not separated. Accuracy figures do not depend on it. Peak RSS is `ru_maxrss` and counts mapped file pages that were touched.
- Truth is annotation (Pfam, CATH, M-CSA, KLIFS), not a structural judgement, and the families are small (8 to 14 members): one structure moves a family's figure by 0.07 to 0.13.
- Folddisco and Foldseek were run as their official binaries at the settings named, by someone who knows 3dgrep better than either. `-d 0.5 -a 5` is identical to the default in this Folddisco build. A `--per-structure` line of Folddisco lists every match of the structure; the match with the most residues, then the lowest RMSD, was taken to stand for it.
- Foldseek is given the whole query structure, and only rows of the chain that holds the motif are kept. It is a fold-search tool and is here as a reference point, not as a motif tool.
- The papain query comes from 1KHQ, not from M-CSA's reference 9PAP, whose catalytic cysteine is deposited in oxidised form; the residues are the corresponding ones.
- The query's own structure is in the corpus and counts as a positive for every tool.
- The Tier 2 triad was looked at before the score was written (it prompted it) and the twelve families had been run once at default settings before the split was made. The split protects the choice of coverage and of the score's form, not the default-settings numbers.
- The score's document frequency is the number of distinct structures holding a triangle like the query's, counted during the search, not the raw length of a posting list, which can exceed the number of structures.

<!-- hand:analysis:end -->

## Reproducing this

    python3 -I bench/fetch_benchmark.py           # Tier 1
    python3 -I bench/fetch_tier2.py               # Tier 2, from bench/mcsa_manifest.json
    python3 -I bench/fetch_tier2.py --sources     # Folddisco and Foldseek source, for the line counts
    blood build --release -o 3dgrep
    python3 -I bench/run_folddisco_comparison.py

Folddisco and Foldseek are the official macOS builds, unpacked under `bench/bin/` (not tracked):
`https://mmseqs.com/folddisco/folddisco-macos-universal.tar.gz` and `https://mmseqs.com/foldseek/foldseek-osx-universal.tar.gz`.
