# 3dgrep v2 (`3DGIDX05`): publication benchmark

3dgrep v2 beside 3dgrep v0.1 (`3DGIDX04`), Folddisco (default and `--confident`) and Foldseek, on five
corpora: the full M-CSA (743 catalytic sites), mirror images of those sites (E-value calibration), the
human proteome with every window of the long proteins, the 1,112-complex holo set (`audit-split`), and
AlphaFold's models of Swiss-Prot.

Every table below is printed by a script in `bench/` from a JSON file of results (section 9 has the
commands); no figure in a table was typed. The text around the tables says what was measured, what
came out worse than hoped, and what the benchmark cannot show. Section 7 collects the negative and
neutral results in one place.

## Summary

**Where v2 is ahead.**

- **Index size.** 107 MiB against 745 MiB (v0.1) and 337 MiB (Folddisco) for the 2,527 M-CSA structures;
  24.5 KiB per model on the human proteome against 118.5 (v0.1) and 56.7 (Folddisco), with the
  coordinates inside the file, built in under ten seconds with 2.4 GiB of memory (sections 2.2, 4.2).
  The task's targets were under 30 KiB per protein and under 4 GiB.
- **Reach.** v0.1 cannot search 147 of the 743 M-CSA sites; v2 searches all of them. v2 indexes every
  window of the proteins longer than 2,700 residues and reports hits in the protein's own numbering
  (sections 2.5, 4.7).
- **An E-value that can be checked.** Over mirror images of all 743 sites, the fixed-scale E-value is on
  the prediction at E ≤ 0.01 and cautious above it: 0.008, 0.040, 0.164 and 0.637 chance matches per
  search at E ≤ 0.01, 0.1, 1 and 10 (section 3).
- **The E-value as a cut-off on the human proteome.** `--max-evalue 0.01` keeps 1,742 of the rigid
  search's 1,786 positives and 86 of its 591 false positives. Folddisco `--confident` has 1,707 and 102
  on the same templates. The lead is small and comes from one template, the four-residue zinc finger
  (section 4.6).
- **`audit-split`** reads all 1,112 holo complexes (v0.1: 1,102) and no longer reports four-residue
  additive sites as leaks (section 5).

**Where it is level.**

- **Against v0.1 on the sites both can search**: 66.9% against 68.2% sensitivity to the first false
  positive by default, with a third fewer false positives; 81.4% against 79.4% with `--partial auto`
  (section 2.5). v2's lead on the whole of M-CSA (65.9% against 54.1%) is reach, not ranking.
- **On the human proteome templates**: 1,786 positives and 591 false positives against v0.1's 1,777 and
  501 (section 4.4).
- **Ranking by E-value or by RMSD**, `--atoms cacb`, `--plddt-weight`: no difference worth the name.

**Where it is behind, or an aim was not met.**

- **Folddisco `--confident` is better than v2's default** on M-CSA (75.4% against 65.9%, 468 false
  positives against 2,432; section 2.3). v2 passes it on sensitivity only with `--partial auto`
  (79.0%), with more false positives. On the human proteome v2 needs the E-value cut-off to match it
  (section 4.6).
- **Foldseek finds 98.8%** of M-CSA's homologues. For finding homologues, use a fold search.
- **Speed**: a v2 query takes about eight times as long as a v0.1 query on M-CSA (227 ms against 29 ms
  at the median) and six times as long on the human proteome (558 ms against 91 ms). Half of that is
  the second search of the mirror image, which `--calibrate fixed` skips (sections 2.8, 4.3). v2 is
  faster than Folddisco on both (571 ms and 841 ms).
- **`--flexible`** adds seven points of sensitivity for twelve times the false positives, and nothing on
  the human tyrosine phosphatases (sections 2.6, 4.5). **`--group`** and **metal ions as query residues**
  lower precision or sensitivity (sections 2.4, 2.6).
- **Convergent sites in another fold**: none found by default (section 2.7).
- **Fold-disjoint holo splits pass 3 of 5**, not 5 of 5; pocket-disjoint splits pass 5 of 5 (section 5).
- **The fitted E-value scale** is optimistic for three-residue queries on held-out sites, by a factor of
  ten at E ≤ 0.01 (section 3.3). E-values of sites of five residues or more could not be checked at all.

**At 550,122 models** (AlphaFold's Swiss-Prot, section 6): v2's index is 9.86 GiB against Folddisco's
22.27 GiB, built in 38 minutes against 113, with a peak of 10.3 GiB of memory against 59.7 GiB. v2's
10.3 GiB misses the task's 4 GiB target, which it meets on the human proteome. A query takes 6.5 s at
the median for v2 and 7.6 s for Folddisco, and 3.8 GiB of memory against 0.8 GiB. Every human positive
that either tool found in the human proteome alone is found again, apart from the proteins this archive
does not hold.

## 1. Setup

**Machine.** One shared workstation: AMD Ryzen 9 9950X (16 cores, 32 threads), 125 GB RAM, Ubuntu 24.04.5, Linux 7.0.0, local disk. Every tool runs with 12 threads (`BLOOD_THREADS=12`, Folddisco `-t 12`, Foldseek `--threads 12`). No GPU is used by any tool.

**Tools.**

| Tool | Version | Index | How it is run |
|---|---|---|---|
| 3dgrep v2 | 0.2.0, this tree, built with blood 0.0.23 | `3DGIDX05` | `bench/bin/3dgrep_v2 query INDEX -s FILE -r RESIDUES --max-hits 1000000 --json`, plus the options of the arm |
| 3dgrep v0.1 | 0.1.0, the frozen release, built on the same machine | `3DGIDX04` | `bench/bin/3dgrep_m10`, same command |
| Folddisco | commit `c2da49dcce1f0492899166ba6a8963095b955583` | its own | `folddisco query -p FILE -q RESIDUES -i INDEX -t 12`, default and `--confident` |
| Foldseek | commit `ac3762bfbc7b0a86483cb62a733c24322a92dbf3` | `createdb` | `foldseek easy-search`, defaults (3Di+AA) |

3dgrep and Folddisco are given the site residues and answer with matched residues, so their hits are judged residue by residue. Foldseek is given the whole reference structure and answers with structures, so it is judged structure by structure: it is in the tables as the fold-level reference, not as a motif search. Each tool is ranked in its own output order (3dgrep v2 by E-value, v0.1 and Folddisco as they print their hits, Foldseek by bit score). A query is stopped after 600 s; none was.

**Counts and timings are separate passes.** Hits, true and false positives do not depend on what else the machine does, and were collected while the Swiss-Prot download was running. Every wall-clock figure in this report is from a step that was started only when the one-minute load average was below 1.0 and nothing else of this benchmark was running; the load at the start of each timed step is printed with it. The two exceptions are named where they occur (section 2.8).

**What was tuned, and on what.** Nothing was tuned on a held-out M-CSA entry or on a human-proteome query.

| Constant | Value | Set on |
|---|---|---|
| Pair-key bins, pair window (15 Å tip–tip, 16 Å CA–CA) | the task's | not fitted |
| Lookup slack shares (`FF_SLACK_SHARE` 0.6, `ANGLE_SLACK_SHARE` 0.4) | | the 1SGT/1CSE pair and the Tier 2 development templates of v0.1, before any run here |
| Hinge limits (0.90 Å, 0.70 Å, 45°, 12 Å, 3.8 Å per residue) | the task's | not fitted; one dev-only trial of a looser core limit is in section 2.6 |
| `POINT_SHARE` | 0.72 | mirror images of the 189 development sites (section 3) |
| `DEFAULT_SIGMA0` | 2.5 Å | mirror images of the 189 development sites (section 3) |
| v0.1 constants carried over (tip weight 0.2, miss penalty 0.35) | | frozen in Milestone 9 |

The development split is every M-CSA entry whose id is divisible by 4 (189 sites); the other 554 are held out. The held-out figures below were computed once, after the constants were fixed, and nothing was changed after seeing them. Where a held-out figure is worse than its development counterpart, both are shown.

## 2. Full M-CSA benchmark

### 2.1 Corpus and judging

`bench/fetch_mcsa_full.py` builds the corpus from M-CSA and RCSB annotations and the deposited coordinates only; no search tool is run and no tool's output is read while it is built.

- **Site.** For each M-CSA entry, the catalytic residues that act through their side chain and are one of the twenty standard amino acids, in the entry's reference structure. An entry is used when three or more remain, all are present in the file under the residue name M-CSA gives, and they hold together (one connected set at 20 Å CA–CA). **743 sites** qualify; 78 entries are rejected, 48 of them because the site is completed by a symmetry copy that is not in the file.
- **Corpus.** The reference structure of every site and up to four conserved homologues of it (X-ray, 2.5 Å or better, at most 6,000 residues, one per protein): **2,527 structures**, 1.99 million residues.
- **Positive.** A structure that M-CSA's homologue table maps every site residue into, with the same amino acid at each. The reference structure itself is left out. A hit elsewhere in a positive structure is a false positive ("off-site"). 653 sites have a positive in the corpus; there are 2,186 positives in all.
- **Neutral** (taken out of the ranking, counted neither way): the reference structure; homologues with a substituted or missing site residue; structures that share a CATH superfamily or a Pfam family with the reference; structures of other entries with the same EC number to three levels, or to four levels in another fold.
- **Negative.** Every other structure. A hit on an unrelated enzyme that happens to hold the same arrangement of residues is a false positive, for every tool alike.
- **Strata**, fixed before any tool ran: (a) *convergent*, the entry shares a four-digit EC number with an entry of another fold (82 sites); (b) *hinge*, protein tyrosine phosphatases (EC 3.1.3.48), lysozymes (EC 3.2.1.17) and kinases (26 sites); (c) *metal*, a Zn, Mg, Mn, Fe, Cu or Ca ion within 3.0 Å of side-chain atoms of two or more site residues (190 sites).

Measures, per site and then averaged over the sites that have a positive: **sensitivity to the first false positive** (share of the positives ranked ahead of the first false positive), **PR-AUC** (average precision) and recall. Pooled counts are beside them. False positives are summed over all 743 sites. A site a tool fails on counts as nothing found.

What this benchmark measures should be said plainly: the positives are *homologues*. A tool that recognises the fold finds them without looking at the site, and Foldseek does (98.8%). The figures say how well a search for a handful of residues recovers a family, and how many unrelated structures it brings along. The cross-fold question is asked separately in section 2.7.

### 2.2 Index over the 2,527 structures

Built on the idle machine (load 0.14 at the start).

| Index | Size | Build time | Peak RSS |
|---|---:|---:|---:|
| v2 | 107.0 MiB | 2.3 s | 887 MiB |
| v01 | 745.2 MiB | 5.5 s | 1714 MiB |
| folddisco | 336.7 MiB | 24.3 s | 19770 MiB |
| foldseek | 16.6 MiB | 2.5 s | 694 MiB |

The v2 index is 7.0 times smaller than v0.1's and 3.1 times smaller than Folddisco's, and builds in 4.5% of Folddisco's peak memory (0.87 GiB against 19.3 GiB). Foldseek's database is smaller still; it stores no motif index.

### 2.3 All 743 sites

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 653 | 2186 | 65.9% | 66.8% | 67.4% | 1430 (65.4%) | 1468 (67.2%) | 2432 | 177 of 743 |
| 3dgrep v2 `--flexible` | 653 | 2186 | 73.0% | 74.4% | 76.4% | 1592 (72.8%) | 1674 (76.6%) | 29645 | 278 of 743 |
| 3dgrep v2 `--partial auto` | 653 | 2186 | 79.0% | 80.4% | 81.6% | 1711 (78.3%) | 1776 (81.2%) | 5309 | 355 of 743 |
| 3dgrep v0.1 (default) | 653 (147 failed) | 2186 | 54.1% | 54.7% | 55.4% | 1192 (54.5%) | 1221 (55.9%) | 2575 | 113 of 743 |
| 3dgrep v0.1 `--partial auto` | 653 (147 failed) | 2186 | 63.0% | 64.1% | 65.3% | 1386 (63.4%) | 1441 (65.9%) | 3910 | 214 of 743 |
| Folddisco, default | 653 | 2186 | 81.3% | 83.2% | 86.0% | 1774 (81.2%) | 1884 (86.2%) | 335485 | 743 of 743 |
| Folddisco, default, re-ranked by RMSD | 653 | 2186 | 9.7% | 19.8% | 86.0% | 182 (8.3%) | 1884 (86.2%) | 335485 | 743 of 743 |
| Folddisco `--confident` | 653 | 2186 | 75.4% | 76.3% | 76.9% | 1642 (75.1%) | 1677 (76.7%) | 468 | 143 of 743 |
| Foldseek, default (3Di+AA) | 653 | 2186 | 98.8% | 99.0% | 99.1% | 2161 (98.9%) | 2174 (99.5%) | 163266 | 735 of 743 |

- **v2 against v0.1.** Default against default, sensitivity to the first false positive goes from 54.1% to 65.9% with slightly fewer false positives (2,575 to 2,432); with `--partial auto`, from 63.0% to 79.0% with more (3,910 to 5,309). **By default, all of that gain is reach, not ranking.** v0.1's triangle index needs three query residues within 3.0–12.0 Å CA–CA of each other, and 147 sites (80 of the 170 three-residue sites) have none; v0.1 fails on them and v2 does not. On the 596 sites that v0.1 can search, v0.1's default is a little ahead of v2's on sensitivity (68.2% against 66.9%, 1,221 positives against 1,194) and behind on false positives (2,575 against 1,696); with `--partial auto` v2 is two points ahead (81.4% against 79.4%) with slightly more false positives (4,147 against 3,910). The table is in 2.5.
- **v2 against Folddisco.** Folddisco's default finds more (86.0% recall, 81.3% to the first false positive) and returns 335,485 false positives, some on every one of the 743 sites; its own ordering is what keeps them behind the positives (re-ranked by RMSD the same list scores 9.7%). **Folddisco `--confident` is better than v2's default on both axes**: 75.4% against 65.9%, with 468 false positives against 2,432. v2 `--partial auto` is ahead of `--confident` on sensitivity (79.0%) and behind on false positives (5,309).
- **Foldseek** finds nearly every homologue, as it should, and 163,266 unrelated structures at its default E-value limit.

### 2.4 Strata

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 77 | 243 | 67.3% | 68.4% | 70.1% | 162 (66.7%) | 168 (69.1%) | 372 | 21 of 82 |
| 3dgrep v2 `--flexible` | 77 | 243 | 74.9% | 76.8% | 79.3% | 187 (77.0%) | 197 (81.1%) | 3130 | 32 of 82 |
| 3dgrep v2 `--partial auto` | 77 | 243 | 80.2% | 81.6% | 84.3% | 198 (81.5%) | 207 (85.2%) | 815 | 38 of 82 |
| 3dgrep v0.1 (default) | 77 (13 failed) | 243 | 60.0% | 61.2% | 62.7% | 148 (60.9%) | 154 (63.4%) | 385 | 15 of 82 |
| 3dgrep v0.1 `--partial auto` | 77 (13 failed) | 243 | 68.7% | 69.8% | 71.8% | 173 (71.2%) | 180 (74.1%) | 586 | 23 of 82 |
| Folddisco, default | 77 | 243 | 79.7% | 83.8% | 87.3% | 198 (81.5%) | 214 (88.1%) | 37121 | 82 of 82 |
| Folddisco, default, re-ranked by RMSD | 77 | 243 | 8.5% | 19.3% | 87.3% | 16 (6.6%) | 214 (88.1%) | 37121 | 82 of 82 |
| Folddisco `--confident` | 77 | 243 | 77.5% | 78.8% | 79.6% | 193 (79.4%) | 199 (81.9%) | 39 | 18 of 82 |
| Foldseek, default (3Di+AA) | 77 | 243 | 97.8% | 98.2% | 98.7% | 239 (98.4%) | 241 (99.2%) | 14643 | 81 of 82 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 25 | 104 | 54.8% | 54.8% | 54.8% | 62 (59.6%) | 62 (59.6%) | 100 | 5 of 26 |
| 3dgrep v2 `--flexible` | 25 | 104 | 59.5% | 59.9% | 64.5% | 67 (64.4%) | 69 (66.3%) | 1256 | 8 of 26 |
| 3dgrep v2 `--partial auto` | 25 | 104 | 67.4% | 67.7% | 68.4% | 78 (75.0%) | 79 (76.0%) | 276 | 13 of 26 |
| 3dgrep v0.1 (default) | 25 (8 failed) | 104 | 41.5% | 41.5% | 41.5% | 58 (55.8%) | 58 (55.8%) | 24 | 3 of 26 |
| 3dgrep v0.1 `--partial auto` | 25 (8 failed) | 104 | 46.7% | 49.1% | 50.7% | 66 (63.5%) | 70 (67.3%) | 139 | 6 of 26 |
| Folddisco, default | 25 | 104 | 71.7% | 72.2% | 76.0% | 82 (78.8%) | 87 (83.7%) | 11534 | 26 of 26 |
| Folddisco, default, re-ranked by RMSD | 25 | 104 | 1.0% | 6.7% | 76.0% | 1 (1.0%) | 87 (83.7%) | 11534 | 26 of 26 |
| Folddisco `--confident` | 25 | 104 | 64.1% | 64.1% | 64.1% | 74 (71.2%) | 74 (71.2%) | 32 | 5 of 26 |
| Foldseek, default (3Di+AA) | 25 | 104 | 100.0% | 100.0% | 100.0% | 104 (100.0%) | 104 (100.0%) | 4958 | 26 of 26 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 165 | 571 | 67.2% | 67.7% | 68.0% | 399 (69.9%) | 403 (70.6%) | 199 | 13 of 190 |
| 3dgrep v2 `--flexible` | 165 | 571 | 75.3% | 76.1% | 76.8% | 447 (78.3%) | 454 (79.5%) | 2087 | 38 of 190 |
| 3dgrep v2 `--partial auto` | 165 | 571 | 82.4% | 83.7% | 85.3% | 487 (85.3%) | 502 (87.9%) | 729 | 49 of 190 |
| 3dgrep v0.1 (default) | 165 (9 failed) | 571 | 66.9% | 67.4% | 67.8% | 398 (69.7%) | 403 (70.6%) | 279 | 13 of 190 |
| 3dgrep v0.1 `--partial auto` | 165 (9 failed) | 571 | 78.3% | 79.8% | 81.3% | 464 (81.3%) | 480 (84.1%) | 573 | 41 of 190 |
| Folddisco, default | 165 | 571 | 84.9% | 85.9% | 87.7% | 496 (86.9%) | 511 (89.5%) | 117758 | 190 of 190 |
| Folddisco, default, re-ranked by RMSD | 165 | 571 | 6.3% | 13.5% | 87.7% | 21 (3.7%) | 511 (89.5%) | 117758 | 190 of 190 |
| Folddisco `--confident` | 165 | 571 | 81.0% | 81.6% | 81.9% | 477 (83.5%) | 482 (84.4%) | 61 | 18 of 190 |
| Foldseek, default (3Di+AA) | 165 | 571 | 99.4% | 99.4% | 99.4% | 567 (99.3%) | 567 (99.3%) | 40576 | 188 of 190 |
| 3dgrep v2, metal ions added to the query | 165 | 571 | 50.9% | 51.1% | 51.2% | 294 (51.5%) | 296 (51.8%) | 76 | 6 of 190 |

- **(a) Convergent.** The same picture as overall. These are homologue figures for the entries that have a convergent partner; whether the partner itself is found is section 2.7.
- **(b) Hinge.** The stratum v2 does worst on: 54.8% rigid. `--flexible` adds five points (59.5%) and twelve times the false positives (100 to 1,256); `--partial auto` adds more (67.4%) for fewer (276). Folddisco `--confident` reaches 64.1% with 32 false positives. Only 25 sites are scored here, so one site is four points.
- **(c) Metal.** v2 and v0.1 are level by default (67.2% and 66.9%); v2 `--partial auto` 82.4%, Folddisco `--confident` 81.0% with a twelfth of the false positives (61 against 729).
- **Negative: naming the metal ion in the query makes it worse.** v2 indexes a bound catalytic ion as a residue of its own, so a query may include it. Adding the ions to the 190 metal sites lowers sensitivity from 67.2% to 50.9% (false positives 199 to 76): a homologue crystallised without the ion, or with another one, no longer matches. The ion as a typed node is useful for asking for a metal site on purpose; it is not a better default query for M-CSA sites.

### 2.5 Development and held-out sites; site size

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 162 | 539 | 69.0% | 70.0% | 70.8% | 384 (71.2%) | 393 (72.9%) | 719 | 40 of 189 |
| 3dgrep v2 `--flexible` | 162 | 539 | 75.8% | 77.3% | 80.2% | 418 (77.6%) | 436 (80.9%) | 8271 | 69 of 189 |
| 3dgrep v2 `--partial auto` | 162 | 539 | 82.9% | 83.9% | 84.8% | 455 (84.4%) | 465 (86.3%) | 1294 | 84 of 189 |
| 3dgrep v0.1 (default) | 162 (32 failed) | 539 | 59.3% | 60.2% | 61.2% | 328 (60.9%) | 335 (62.2%) | 881 | 25 of 189 |
| 3dgrep v0.1 `--partial auto` | 162 (32 failed) | 539 | 69.9% | 70.9% | 72.0% | 384 (71.2%) | 393 (72.9%) | 1119 | 53 of 189 |
| Folddisco, default | 162 | 539 | 82.0% | 84.3% | 87.0% | 448 (83.1%) | 474 (87.9%) | 88318 | 189 of 189 |
| Folddisco, default, re-ranked by RMSD | 162 | 539 | 10.3% | 19.9% | 87.0% | 42 (7.8%) | 474 (87.9%) | 88318 | 189 of 189 |
| Folddisco `--confident` | 162 | 539 | 77.5% | 78.5% | 79.4% | 422 (78.3%) | 432 (80.1%) | 123 | 39 of 189 |
| Foldseek, default (3Di+AA) | 162 | 539 | 99.0% | 99.2% | 99.4% | 536 (99.4%) | 538 (99.8%) | 42789 | 187 of 189 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 491 | 1647 | 64.9% | 65.7% | 66.3% | 1046 (63.5%) | 1075 (65.3%) | 1713 | 137 of 554 |
| 3dgrep v2 `--flexible` | 491 | 1647 | 72.1% | 73.5% | 75.1% | 1174 (71.3%) | 1238 (75.2%) | 21374 | 209 of 554 |
| 3dgrep v2 `--partial auto` | 491 | 1647 | 77.8% | 79.2% | 80.6% | 1256 (76.3%) | 1311 (79.6%) | 4015 | 271 of 554 |
| 3dgrep v0.1 (default) | 491 (115 failed) | 1647 | 52.4% | 52.9% | 53.5% | 864 (52.5%) | 886 (53.8%) | 1694 | 88 of 554 |
| 3dgrep v0.1 `--partial auto` | 491 (115 failed) | 1647 | 60.7% | 61.8% | 63.1% | 1002 (60.8%) | 1048 (63.6%) | 2791 | 161 of 554 |
| Folddisco, default | 491 | 1647 | 81.1% | 82.9% | 85.6% | 1326 (80.5%) | 1410 (85.6%) | 247167 | 554 of 554 |
| Folddisco, default, re-ranked by RMSD | 491 | 1647 | 9.5% | 19.8% | 85.6% | 140 (8.5%) | 1410 (85.6%) | 247167 | 554 of 554 |
| Folddisco `--confident` | 491 | 1647 | 74.8% | 75.5% | 76.1% | 1220 (74.1%) | 1245 (75.6%) | 345 | 104 of 554 |
| Foldseek, default (3Di+AA) | 491 | 1647 | 98.7% | 98.9% | 99.0% | 1625 (98.7%) | 1636 (99.3%) | 120477 | 548 of 554 |

v2's default drops four points from the development to the held-out split (69.0% to 64.9%); Folddisco's default drops one (82.0% to 81.1%), `--confident` three (77.5% to 74.8%), v0.1 seven (59.3% to 52.4%). The held-out sites are somewhat harder for every residue-level tool, and v2's drop is within that range; the held-out figures are the ones to quote.

**Sites v0.1 can and cannot search.** The split behind the reading of 2.3, computed after the runs:

| Method | 596 sites v0.1 can search: sens. to 1st FP | found | FP | 147 sites v0.1 cannot search: sens. to 1st FP | found | FP |
|---|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 66.9% | 1194 of 1739 | 1696 | 62.2% | 274 of 447 | 736 |
| 3dgrep v2 `--partial auto` | 81.4% | 1461 of 1739 | 4147 | 69.8% | 315 of 447 | 1162 |
| 3dgrep v0.1 (default) | 68.2% | 1221 of 1739 | 2575 | 0.0% | 0 of 447 | 0 |
| 3dgrep v0.1 `--partial auto` | 79.4% | 1441 of 1739 | 3910 | 0.0% | 0 of 447 | 0 |
| Folddisco, default | 83.3% | 1518 of 1739 | 304390 | 73.9% | 366 of 447 | 31095 |
| Folddisco `--confident` | 78.0% | 1382 of 1739 | 300 | 65.8% | 295 of 447 | 168 |

On the 147 sites that are out of v0.1's reach, v2's default finds 274 of 447 positives (62.2%), a little below its figure elsewhere; Folddisco `--confident` finds 295 (65.8%) with a quarter of the false positives.

| Method | 3 residues: sens. to 1st FP | found | FP | 4 residues: sens. to 1st FP | found | FP | 5 residues: sens. to 1st FP | found | FP | 6 or more residues: sens. to 1st FP | found | FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 69.1% | 391 of 549 | 2378 | 69.6% | 345 of 486 | 40 | 66.2% | 329 of 493 | 7 | 61.2% | 403 of 658 | 7 |
| 3dgrep v2 `--flexible` | 72.8% | 446 of 549 | 29369 | 78.8% | 396 of 486 | 215 | 72.3% | 368 of 493 | 33 | 69.7% | 464 of 658 | 28 |
| 3dgrep v2 `--partial auto` | 69.1% | 391 of 549 | 2378 | 84.9% | 437 of 486 | 2856 | 84.0% | 423 of 493 | 53 | 78.9% | 525 of 658 | 22 |
| 3dgrep v2 `--flexible --partial auto` | 72.8% | 446 of 549 | 29369 | 85.5% | 441 of 486 | 3015 | 85.6% | 433 of 493 | 53 | 81.0% | 540 of 658 | 24 |
| 3dgrep v0.1 (default) | 36.3% | 232 of 549 | 2520 | 53.9% | 267 of 486 | 43 | 62.4% | 318 of 493 | 5 | 61.5% | 404 of 658 | 7 |
| 3dgrep v0.1 `--partial auto` | 36.3% | 232 of 549 | 2520 | 58.2% | 308 of 486 | 1329 | 74.2% | 382 of 493 | 39 | 77.8% | 519 of 658 | 22 |
| Folddisco, default | 74.5% | 448 of 549 | 20504 | 84.5% | 440 of 486 | 50207 | 88.3% | 448 of 493 | 60549 | 79.8% | 548 of 658 | 204225 |
| Folddisco `--confident` | 73.0% | 404 of 549 | 378 | 73.5% | 361 of 486 | 20 | 81.5% | 407 of 493 | 44 | 74.9% | 505 of 658 | 26 |
| Foldseek, default (3Di+AA) | 96.7% | 545 of 549 | 36453 | 98.7% | 480 of 486 | 37086 | 99.2% | 491 of 493 | 30988 | 100.0% | 658 of 658 | 58739 |

Sites: 170 of 3 residues, 175 of 4 residues, 142 of 5 residues, 256 of 6 or more residues.

Where the false positives are: **2,378 of v2's 2,432 are on three-residue sites.** From four residues up the rigid search returns 1,077 positives with 54 false positives. `--partial auto` allows one residue to be missing, which turns a four-residue site into a three-residue search (2,856 false positives there) and costs little above that: on sites of five residues or more it finds 948 of 1,151 positives with 75 false positives, where Folddisco `--confident` finds 912 with 70. On three-residue sites Folddisco `--confident` is plainly better than any v2 arm (73.0% with 378 false positives). This split was computed after the runs and nothing was tuned from it.

### 2.6 Ablations of v2

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 653 | 2186 | 65.9% | 66.8% | 67.4% | 1430 (65.4%) | 1468 (67.2%) | 2432 | 177 of 743 |
| 3dgrep v2 `--flexible` | 653 | 2186 | 73.0% | 74.4% | 76.4% | 1592 (72.8%) | 1674 (76.6%) | 29645 | 278 of 743 |
| 3dgrep v2 `--partial auto` | 653 | 2186 | 79.0% | 80.4% | 81.6% | 1711 (78.3%) | 1776 (81.2%) | 5309 | 355 of 743 |
| 3dgrep v2 `--flexible --partial auto` | 653 | 2186 | 81.1% | 82.7% | 85.0% | 1760 (80.5%) | 1860 (85.1%) | 32461 | 378 of 743 |
| 3dgrep v2 `--group` | 162 | 539 | 71.6% | 72.5% | 74.6% | 393 (72.9%) | 407 (75.5%) | 14334 | 80 of 189 |
| 3dgrep v2 `--sort rmsd --calibrate fixed` | 653 | 2186 | 65.9% | 66.8% | 67.4% | 1427 (65.3%) | 1468 (67.2%) | 2432 | 177 of 743 |
| 3dgrep v2 `--atoms cacb` | 653 | 2186 | 65.7% | 66.7% | 67.4% | 1436 (65.7%) | 1472 (67.3%) | 4789 | 229 of 743 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 162 | 539 | 69.0% | 70.0% | 70.8% | 384 (71.2%) | 393 (72.9%) | 719 | 40 of 189 |
| 3dgrep v2 `--flexible` | 162 | 539 | 75.8% | 77.3% | 80.2% | 418 (77.6%) | 436 (80.9%) | 8271 | 69 of 189 |
| 3dgrep v2 `--partial auto` | 162 | 539 | 82.9% | 83.9% | 84.8% | 455 (84.4%) | 465 (86.3%) | 1294 | 84 of 189 |
| 3dgrep v2 `--flexible --partial auto` | 162 | 539 | 84.6% | 86.0% | 88.7% | 464 (86.1%) | 482 (89.4%) | 8838 | 91 of 189 |
| 3dgrep v2 `--group` | 162 | 539 | 71.6% | 72.5% | 74.6% | 393 (72.9%) | 407 (75.5%) | 14334 | 80 of 189 |
| 3dgrep v2 `--sort rmsd --calibrate fixed` | 162 | 539 | 68.9% | 70.0% | 70.8% | 383 (71.1%) | 393 (72.9%) | 719 | 40 of 189 |
| 3dgrep v2 `--atoms cacb` | 162 | 539 | 69.3% | 70.2% | 70.9% | 387 (71.8%) | 394 (73.1%) | 1424 | 55 of 189 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 25 | 104 | 54.8% | 54.8% | 54.8% | 62 (59.6%) | 62 (59.6%) | 100 | 5 of 26 |
| 3dgrep v2 `--flexible` | 25 | 104 | 59.5% | 59.9% | 64.5% | 67 (64.4%) | 69 (66.3%) | 1256 | 8 of 26 |
| 3dgrep v2 `--partial auto` | 25 | 104 | 67.4% | 67.7% | 68.4% | 78 (75.0%) | 79 (76.0%) | 276 | 13 of 26 |
| 3dgrep v2 `--flexible --partial auto` | 25 | 104 | 68.4% | 69.1% | 74.4% | 79 (76.0%) | 82 (78.8%) | 1435 | 14 of 26 |
| 3dgrep v2 `--group` | 5 | 22 | 35.0% | 35.0% | 40.0% | 13 (59.1%) | 14 (63.6%) | 420 | 3 of 6 |
| 3dgrep v2 `--sort rmsd --calibrate fixed` | 25 | 104 | 54.5% | 54.8% | 54.8% | 61 (58.7%) | 62 (59.6%) | 100 | 5 of 26 |
| 3dgrep v2 `--atoms cacb` | 25 | 104 | 54.8% | 54.8% | 54.8% | 62 (59.6%) | 62 (59.6%) | 229 | 7 of 26 |

- **`--flexible`: a gain with a large cost.** +7.1 points of sensitivity (65.9% to 73.0%), and twelve times the false positives (2,432 to 29,645), nearly all on three-residue sites. The fit-mode table below shows where they come from.
- **`--partial auto`: the largest gain per false positive** of the v2 options (+13.1 points for 2.2 times the false positives).
- **`--sort rmsd --calibrate fixed`: neutral.** Ranking by E-value instead of by RMSD changes sensitivity to the first false positive by nothing overall (65.9% both; 69.0% against 68.9% on the development split). The E-value is worth having for what it says (section 3), not for the order it gives. With a fixed scale the mirror search is skipped and the query takes half the time.
- **`--atoms cacb`: neutral on sensitivity, negative on false positives.** Without the functional tips the same positives are found (67.4% recall both) with twice the false positives (4,789 against 2,432).
- **`--group`: negative on this benchmark** (development split only, because of its cost). Matching by physicochemical class finds 14 more positives than the default (407 against 393) and 14,334 false positives against 719, at twenty times the time.
- **A looser core for the tethered fit: negative** (development split, not adopted). Raising the core limit of the tethered mode from 0.70 Å to 0.90 Å gave one more positive (21 to 22 tethered) and took the tethered false positives from 7,371 to 16,654; at 1.10 Å they are 23,217 with no further positive. The task's 0.70 Å stays.

**How the hits were fitted.**

| Stratum | Method | TP rigid | TP tethered | TP two-lobe | FP rigid | FP tethered | FP two-lobe |
|---|---|---:|---:|---:|---:|---:|---:|
| All sites | 3dgrep v2, rigid (default) | 1468 | 0 | 0 | 2432 | 0 | 0 |
| All sites | 3dgrep v2 `--flexible` | 1545 | 93 | 36 | 3064 | 26473 | 108 |
| (a) Multi-clan convergent EC numbers | 3dgrep v2, rigid (default) | 168 | 0 | 0 | 372 | 0 | 0 |
| (a) Multi-clan convergent EC numbers | 3dgrep v2 `--flexible` | 184 | 10 | 3 | 434 | 2677 | 19 |
| (b) Hinge-split enzymes | 3dgrep v2, rigid (default) | 62 | 0 | 0 | 100 | 0 | 0 |
| (b) Hinge-split enzymes | 3dgrep v2 `--flexible` | 66 | 3 | 0 | 112 | 1142 | 2 |

- Of the 206 positives `--flexible` adds, 93 are tethered fits, 36 two-lobe fits, and **77 are plain rigid fits**. The last group is not a hinge effect: under `--flexible` stage 1 lets through structures with fewer of the query's pairs, and some of those then fit rigidly. Read the other way, **the default stage-1 gate (`--pair-share 0.5`) loses about 5% of the rigid matches** (77 of 1,545), in exchange for 632 fewer rigid false positives.
- **The tethered mode is where the cost is: 93 true and 26,473 false positives.** A core of two residues plus one residue anywhere within reach of the chain is a weak constraint. On the hinge stratum, the one it was built for, it adds 3 positives for 1,142 false positives. The two-lobe mode is cheap (36 true, 108 false) because it needs four residues.

### 2.7 Convergent evolution: the same EC number in another fold

For the 82 convergent sites, the 421 corpus structures that carry the same four-digit EC number in another fold are neutral in the ranking and counted here: was the structure hit at all, and was it hit on its own annotated catalytic residues?

| Method | Sites | Other-fold structures of the same EC number | Hit | Hit on the annotated site | Sites with an on-site hit |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2, rigid (default) | 82 | 421 | 2 | 0 | 0 |
| 3dgrep v2 `--flexible` | 82 | 421 | 7 | 0 | 0 |
| 3dgrep v2 `--partial auto` | 82 | 421 | 13 | 8 | 3 |
| 3dgrep v0.1 (default) | 82 | 421 | 3 | 0 | 0 |
| 3dgrep v0.1 `--partial auto` | 82 | 421 | 13 | 8 | 3 |
| Folddisco, default | 82 | 421 | 83 | 18 | 6 |
| Folddisco, default, re-ranked by RMSD | 82 | 421 | 83 | 18 | 6 |
| Folddisco `--confident` | 82 | 421 | 4 | 4 | 1 |
| Foldseek, default (3Di+AA) | 82 | 421 | 37 | 0 | 0 |
| 3dgrep v2 `--group` | 23 | 107 | 2 | 0 | 0 |

**No tool finds convergent sites to speak of, and v2's default finds none.** The scaffold-free pair key was designed for this case; on this corpus it does not deliver it. v2's default hits 2 of 421 structures, neither on the annotated site. With `--partial auto` 8 hits in 3 sites are on the annotated residues, exactly the count of v0.1 with the same option. Folddisco's default is the best (18 on-site hits in 6 sites) among 335,485 false positives; `--confident` keeps 4. Most pairs of entries that share an EC number across folds do not share a residue arrangement at all (different residues do the chemistry), so the ceiling of this test is unknown and may be low; but nothing here supports a claim that v2 detects convergent active sites better than v0.1.

### 2.8 Query time

The 189 sites of the development split, searched again in a pass of their own on the idle machine, one
query process at a time, 12 threads, index files in the page cache. The pass started two and a half
minutes after an earlier job of this benchmark had ended, so the one-minute load average at its start
was still running down (0.94); nothing else was running.

(a separate pass; load average at its start: 0.94)

| Method | Sites searched | Median | Mean |
|---|---:|---:|---:|
| 3dgrep v2, rigid (default) | 189 | 227 ms | 433 ms |
| 3dgrep v2 `--flexible` | 189 | 936 ms | 2034 ms |
| 3dgrep v2 `--partial auto` | 189 | 609 ms | 897 ms |
| 3dgrep v2 `--flexible --partial auto` | 189 | 1290 ms | 2548 ms |
| 3dgrep v2 `--sort rmsd --calibrate fixed` | 189 | 112 ms | 218 ms |
| 3dgrep v2 `--atoms cacb` | 189 | 222 ms | 429 ms |
| 3dgrep v0.1 (default) | 157 | 29 ms | 54 ms |
| 3dgrep v0.1 `--partial auto` | 157 | 35 ms | 85 ms |
| Folddisco, default | 189 | 571 ms | 676 ms |
| Folddisco `--confident` | 189 | 565 ms | 674 ms |
| Foldseek, one run for 189 query structures | 189 | 6.1 s in all | |

- **v2 is slower per query than v0.1, by a factor of eight** (227 ms against 29 ms at the median; 251 ms
  against 29 ms on the 157 sites both can search). Half of it is the mirror-image search that sets the
  E-value scale: with `--calibrate fixed` v2 takes 112 ms. The remaining factor of four was not profiled; the
  likely cause is that a pair key is less selective than a triangle key, so more candidates reach
  verification. v0.1 refuses 32 of the 189 sites
  (section 2.3); a refusal returns at once and is not timed.
- v2's default is faster than Folddisco (571 ms) on this corpus; `--partial auto` is level with it
  (609 ms), and `--flexible` takes four times the default (936 ms; mean 2.0 s).
- Foldseek searches all 189 query structures in one run of 6.1 s.
- **Two arms were not in the idle pass**, and their times are from the count run, made while a download
  was running: `--group` (median 4,199 ms, mean 9,182 ms over the same 189 sites, about twenty times the
  default) and the metal-ion queries (median 84 ms, mean 115 ms over the 190 metal sites). For the default
  arm the count run and the idle pass agree to the millisecond on these 189 sites (227 ms and 434 ms
  against 227 ms and 433 ms), so the download made no measurable difference; the two figures are marked
  all the same.

## 3. Mirror-decoy E-value calibration

### 3.1 What is being checked

Every v2 hit carries an E-value: the number of matches at least this good that the index is expected to give by chance,

`E = structures × tries × P(ν/2, m r² / 2σ²)`

where `P` is the regularized lower incomplete gamma function (pure Blood, `src/core/stats.blood`), `r` the weighted RMSD of the fit, `m` its effective number of points, `ν = max(1, 3m − 6 − ν_hinge)` its degrees of freedom (`ν_hinge` is 3 for a tethered fit and 6 for a two-lobe fit), and `tries` the number of ways the matched residues could be picked in a structure of that size and composition (pairs of the structure over the mean, mean length, `C(n, m)`, the type share of each matched residue, the local contact density to the power `m − 1`; all read from the index's background block). `σ` is the scale of chance deviations. It is either fixed (`DEFAULT_SIGMA0`, used by `--calibrate fixed` and whenever there is nothing to fit to) or fitted for the query from the hits of its own mirror image (the default, `--calibrate mirror`).

The check is the mirror image. Reflect the query (`x → −x`) and search for it with the same options in the same index (`--mirror`). Proteins are made of L-amino acids and the pair key's dihedral field changes sign under reflection, so a structure that matches the reflected site does so by chance. If the E-values are right, matches with `E ≤ x` turn up about `x` times per search.

Two things are kept apart in the tables.

- **A reflected site is not always a decoy.** Three residues nearly in a plane, or a site on a symmetry axis, are close to their own mirror image and are found in their own homologues (1XA8: 13 such hits at 0.61 Å). So the rows used for the check count *unrelated structures* only (not a positive and not neutral for the site). The rows with every match and every structure are in the appendix.
- **A scale fitted on the decoys cannot be checked on the same decoys.** For the fitted arm, σ is fitted on the mirror hits in the even-numbered structures and the hits in the odd-numbered ones are counted against an index of that size, and the other way round (`--calibrate even`, `odd`): two searches per site.

### 3.2 How the two constants were set (development sites only)

Both constants of the E-value were set on the mirror images of the 189 development sites, before any held-out mirror search was run. Only three-residue sites have mirror matches in a corpus of this size (section 3.4), so the 42 three-residue development sites carry the whole decision.

Mean mirror-image matches per search on unrelated structures, three-residue development sites. The rows in bold are the values kept.

| Trial | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| `POINT_SHARE` 1.00 (three points a residue), σ fitted on the other half | 84 | 0.107 | 0.488 | 1.226 | 3.357 |
| **`POINT_SHARE` 0.72**, σ fitted on the other half | 84 | 0.000 | 0.143 | 0.833 | 3.452 |
| `POINT_SHARE` 0.54, σ fitted on the other half | 84 | 0.000 | 0.024 | 0.583 | 3.595 |
| `POINT_SHARE` 0.40, σ fitted on the other half | 84 | 0.000 | 0.024 | 0.357 | 3.738 |
| `POINT_SHARE` 0.72, fixed σ0 = 2.0 Å | 42 | 0.000 | 0.000 | 0.095 | 0.929 |
| **`POINT_SHARE` 0.72, fixed σ0 = 2.5 Å** | 42 | 0.000 | 0.119 | 1.048 | 3.738 |
| `POINT_SHARE` 0.72, fixed σ0 = 3.0 Å | 42 | 0.095 | 0.833 | 3.405 | 8.357 |

Sites of four residues and more gave no mirror match on an unrelated structure in any trial.

- `POINT_SHARE = 0.72`. CA, CB and tip of one residue hang together; counted as three independent points the E-values of decoys were about ten times too small at the low end. At 0.72 a residue counts for two points, that is six coordinates, the degrees of freedom of a rigid body. Smaller shares are too cautious.
- `DEFAULT_SIGMA0 = 2.5 Å` (it was 2.0). Of 2.0, 2.5 and 3.0 it is the value at which decoys came as often as predicted at E ≤ 0.1 and E ≤ 1 (0.12 and 1.05). At 2.0 the E-values are ten times too large; at 3.0 they are eight times too small at E ≤ 0.1. At E ≤ 10 the chosen value is still cautious (3.7 for 10).

Neither constant changes which structures are found or their RMSD, only the E-values and, with them, the default order: the rigid search over the development split gave 393 true and 719 false positives before and after.

### 3.3 Result

Mean number of mirror-image matches per search on unrelated structures, at the default `--max-rmsd 1.5`. A calibrated E-value reproduces the first row.

**All 743 sites**

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, unrelated structures | 743 | 0.008 | 0.040 | 0.164 | 0.637 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 170 | 0.012 | 0.088 | 0.571 | 2.588 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 175 | 0.023 | 0.086 | 0.143 | 0.189 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 398 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 1486 | 0.019 | 0.083 | 0.268 | 0.744 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 340 | 0.079 | 0.332 | 1.118 | 3.141 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 350 | 0.003 | 0.029 | 0.051 | 0.106 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 796 | 0.000 | 0.000 | 0.000 | 0.000 |
| the site itself (default): structures judged false positives | 743 | 0.104 | 0.176 | 0.367 | 0.917 |
| the site itself (default): positives found | 743 | 1.902 | 1.948 | 1.966 | 1.972 |

**Held-out sites (554)**

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, unrelated structures | 554 | 0.011 | 0.045 | 0.141 | 0.570 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 128 | 0.016 | 0.078 | 0.414 | 2.211 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 134 | 0.030 | 0.112 | 0.187 | 0.246 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 292 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 1108 | 0.025 | 0.100 | 0.296 | 0.736 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 256 | 0.105 | 0.395 | 1.211 | 3.039 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 268 | 0.004 | 0.037 | 0.067 | 0.138 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 584 | 0.000 | 0.000 | 0.000 | 0.000 |
| the site itself (default): structures judged false positives | 554 | 0.116 | 0.191 | 0.395 | 0.933 |
| the site itself (default): positives found | 554 | 1.881 | 1.908 | 1.928 | 1.935 |

**Development sites (189)**, the ones the constants were set on

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, unrelated structures | 189 | 0.000 | 0.026 | 0.233 | 0.831 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 42 | 0.000 | 0.119 | 1.048 | 3.738 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 41 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 106 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 378 | 0.000 | 0.032 | 0.185 | 0.767 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 84 | 0.000 | 0.143 | 0.833 | 3.452 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 82 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 212 | 0.000 | 0.000 | 0.000 | 0.000 |
| the site itself (default): structures judged false positives | 189 | 0.069 | 0.132 | 0.286 | 0.868 |
| the site itself (default): positives found | 189 | 1.963 | 2.063 | 2.079 | 2.079 |

- **Fixed scale: calibrated, on the cautious side at the high end.** Over all 743 sites 0.008, 0.040, 0.164 and 0.637 chance matches per search at E ≤ 0.01, 0.1, 1 and 10. On the held-out sites 0.011, 0.045, 0.141, 0.570: the first is on the prediction and the others are two to seventeen times fewer than predicted, which is the safe direction. For three-residue sites alone, the only ones with enough decoys to say anything, held-out gives 0.016, 0.078, 0.414, 2.211.
- **Fitted scale: optimistic at the low end for three-residue sites, on held-out data.** With σ fitted per query the three-residue held-out sites give 0.105 chance matches per search at E ≤ 0.01 and 0.395 at E ≤ 0.1: **ten and four times more than predicted.** At E ≤ 1 and 10 it agrees (1.211, 3.039). On the development sites the same arm read 0 and 0.143 (84 searches against 256 here), so this did not show where the constants were set; it shows on the held-out sites and is reported as measured. Nothing was retuned: there is no development evidence to retune on, and a constant changed after seeing held-out decoys would no longer be checked by them.
- **What to make of it.** The default (`--calibrate mirror`) fits σ on all mirror hits, not half, which is the better-conditioned version of the arm that fails; it was not measurable without reusing the decoys. For a three-residue query an E-value from the default mode should be read as about ten times larger at 0.01 and four times larger at 0.1. `--calibrate fixed` has the checked calibration, costs half the time and ranks the same (section 2.6); it is the mode to quote E-values from.
- **Real searches.** The last two rows are the sites themselves, not their mirror images: at E ≤ 0.01 the default search returns 1.9 positives and 0.10 structures judged false positives per site. That is ten times the chance rate, and it is not a calibration failure: a "false positive" of the benchmark is an unrelated structure that holds the arrangement, by chance or not, and the E-value only counts chance. At E ≤ 0.1 the figure is 0.18, and from E ≤ 1 on it is below the prediction (0.37 and 0.92).

### 3.4 What this table cannot show

- **Four residues: too few decoys to tell.** 175 sites give 0.023 chance matches at E ≤ 0.01 (four matches in all) and 0.189 at E ≤ 10. The E-values are too large by a factor of fifty at the high end, i.e. cautious, and the low end rests on a handful of matches.
- **Five residues or more: no decoy at all.** None of the 398 sites has a single mirror-image match on an unrelated structure at `--max-rmsd 1.5`, in 2,527 structures. Zero observed against a small prediction is consistent and proves nothing: the E-values of larger sites are an extrapolation of the model, not a measurement. At `--max-rmsd 3.0` a few appear (appendix): with the fitted scale 0.004, 0.006, 0.008, 0.009 per search, again below prediction.
- **A corpus of 2,527 structures.** At the scale of a proteome the number of tries grows and the same E-value corresponds to a tighter fit. The human-proteome table of section 4 is the check at 20,000 structures; it uses UniProt annotations, not mirror images.

## 4. The human proteome, every window of every protein

### 4.1 What was searched and how it was judged

AlphaFold's models of the human reference proteome `UP000005640` (version 6 of the models), read from the
proteome archive for the first window of each protein and fetched one by one for the later windows of the
proteins longer than 2,700 residues, which AlphaFold models as overlapping windows of 1,400 residues
(`-F1`, `-F2`, …). Models: 20550 first windows, 23586 windows in all. Two v2 indexes were built: "F1", the first window of every protein, which
is what v0.1 and Folddisco are given too, and "F1..Fn", every window. In the second, each window is cut
to its core interval of 200 residues plus the residues within 18 Å of it, and renumbered to the protein's
own numbering, so that a hit is reported under the protein's accession with the residue numbers of the
whole protein and a site that two neighbouring windows both hold is reported once (section 4.7 checks
this).

The templates, what each is judged against, and the kinase screen are those of the v0.1 study
(`bench/archive_v01/HUMAN_PROTEOME.md`), unchanged, so the v0.1 columns here are a re-run of that study
on this machine. A positive is a reviewed human protein of the template's Pfam family that has an
active-site annotation in UniProt (for the zinc finger, a C2H2 zinc-finger annotation); the family's
other members are neutral; every other reviewed protein hit is a false positive. Three of the fifteen
templates are generic motifs (the serine triad and two zinc fingers), six are sites of families that
study developed on and six of families it held out; the table marks which. Nothing in v2 was tuned on this proteome.

### 4.2 The index

| Index | Models | Size | KiB / model | Build time | Peak RSS |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2 (`3DGIDX05`), F1 | 20550 | 491.4 MiB | 24.5 | 7.3 s (median of 3: 7.4, 7.3, 7.3) | 2438 MiB |
| 3dgrep v2 (`3DGIDX05`), F1..Fn | 23586 | 550.6 MiB | 23.9 | 8.8 s (median of 3: 9.3, 8.7, 8.8) | 2506 MiB |
| 3dgrep v0.1 (`3DGIDX04`), F1 | 20550 | 2378.5 MiB | 118.5 | 28.5 s | 2950 MiB |
| Folddisco, F1 | 20550 | 1138.1 MiB | 56.7 | 80.9 s | 19354 MiB |

The task's target was under 30 KiB per protein with the coordinates kept in the file, and under 4 GiB of
memory while building. Both indexes of v2 meet it: 24.5 KiB per model for the first windows and 23.9 for
all windows, about a fifth of v0.1's 118.5 and under half of Folddisco's 56.7, built in a few seconds
with a peak of about 2.4 GiB. Folddisco's build needs 19 GiB here. The v2 build was run three times and
the median is given; the others were run once.

### 4.3 Query time

(median of 5 warm runs each; 12 threads; load average at the start 0.45)

| Search | Process p50 | Process p95 | Search alone p50 | Search alone p95 | Peak RSS |
|---|---:|---:|---:|---:|---:|
| v2, F1, rigid (default) | 557.6 ms | 1861.9 ms | 556.2 ms | 1860.7 ms | 230 MiB |
| v2, F1, `--calibrate fixed` (no mirror-image search) | 282.5 ms | 1023.5 ms | 281.6 ms | 1009.6 ms | 230 MiB |
| v2, F1, `--flexible` | 1888.7 ms | 7591.5 ms | 1888.0 ms | 7590.1 ms | 232 MiB |
| v2, F1..Fn, rigid (default) | 591.5 ms | 1963.7 ms | 590.5 ms | 1962.7 ms | 256 MiB |
| v2, F1..Fn, `--flexible` | 2077.5 ms | 8248.1 ms | 2076.6 ms | 8246.8 ms | 257 MiB |
| v0.1, F1 (default) | 91.2 ms | 476.4 ms | 90.0 ms | 462.9 ms | 291 MiB |
| Folddisco, F1, default | 841.1 ms | 3262.8 ms | – | – | 544 MiB |

"Process" is the wall time of the whole command, including opening the index; "search alone" is the
time the program reports for the search itself. Both are the median and the 95th percentile over the 15
templates, each the median of five warm runs.

- **v2 is six times slower than v0.1 here** (558 ms against 91 ms at the median, 1.9 s against 0.5 s at
  the 95th percentile). A default v2 query runs the search twice, once for the query and once for its
  mirror image, which is where its E-value scale comes from; `--calibrate fixed` skips the second and
  takes half the time (283 ms), still three times v0.1's.
- v2's default is faster than Folddisco's (841 ms, 3.3 s). `--flexible` is the slowest arm: 1.9 s at the
  median and 7.6 s at the 95th percentile.
- Searching all windows instead of the first costs 6% more time (592 ms) for 12% more residues.
- The peak memory of a v2 query is 230 MiB; the 491 MiB index is mapped, not read whole (v0.1: 291 MiB
  for a 2,379 MiB index; Folddisco: 544 MiB).

### 4.4 The 15 templates

| Template | Positives | v2, F1, rigid (default) | v2, F1, `--flexible` | v2, F1, `--partial auto` | v2, F1, `--plddt-weight` | v2, F1..Fn, rigid (default) | v2, F1..Fn, `--flexible` | v0.1, F1 (default) | v0.1, F1, `--partial auto` | Folddisco, F1, default | Folddisco, F1, `--confident` |
|---|---:|---|---|---|---|---|---|---|---|---|---|
| serine_triad (-) | 118 | 112 / 247 (32%) | 114 / 1311 (32%) | 112 / 247 (32%) | 112 / 251 (31%) | 112 / 261 (32%) | 114 / 1369 (32%) | 112 / 185 (39%) | 112 / 185 (39%) | 105 / 355 (19%) | 102 / 5 (19%) |
| zinc_finger_4 (-) | 790 | 744 / 36 (2%) | 753 / 55 (2%) | 757 / 147 (2%) | 744 / 36 (2%) | 745 / 37 (2%) | 754 / 59 (2%) | 744 / 36 (2%) | 755 / 131 (2%) | 749 / 501 (1%) | 697 / 13 (1%) |
| zinc_finger_3 (-) | 790 | 764 / 62 (0%) | 770 / 282 (0%) | 764 / 62 (0%) | 762 / 66 (1%) | 764 / 66 (0%) | 769 / 298 (0%) | 755 / 60 (2%) | 755 / 60 (2%) | 747 / 398 (2%) | 736 / 24 (2%) |
| trypsin (held out) | 107 | 102 / 217 (6%) | 104 / 1349 (6%) | 102 / 217 (6%) | 102 / 215 (6%) | 102 / 229 (6%) | 104 / 1411 (6%) | 102 / 190 (6%) | 102 / 190 (6%) | 102 / 360 (13%) | 98 / 8 (13%) |
| subtilisin (held out) | 11 | 9 / 0 (82%) | 10 / 1 (91%) | 10 / 56 (91%) | 9 / 0 (82%) | 9 / 0 (82%) | 10 / 1 (91%) | 9 / 0 (82%) | 10 / 16 (91%) | 10 / 386 (91%) | 9 / 0 (82%) |
| papain (held out) | 11 | 11 / 17 (73%) | 11 / 41 (73%) | 11 / 62 (73%) | 11 / 17 (73%) | 11 / 17 (73%) | 11 / 42 (73%) | 11 / 17 (73%) | 11 / 68 (73%) | 11 / 539 (91%) | 11 / 14 (91%) |
| carbonic_anhydrase (held out) | 12 | 9 / 0 (75%) | 9 / 0 (75%) | 10 / 3 (83%) | 9 / 0 (75%) | 9 / 0 (75%) | 9 / 0 (75%) | 9 / 0 (75%) | 10 / 3 (83%) | 12 / 696 (83%) | 10 / 0 (83%) |
| thermolysin (development) | 0 | 0 / 10 (0%) | 0 / 13 (0%) | 0 / 34 (0%) | 0 / 10 (0%) | 0 / 10 (0%) | 0 / 13 (0%) | 0 / 10 (0%) | 0 / 33 (0%) | 0 / 4730 (0%) | 0 / 27 (0%) |
| carboxypeptidase_a (development) | 21 | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (81%) | 21 / 2 (81%) | 21 / 1040 (33%) | 21 / 2 (33%) |
| lysozyme_c (held out) | 6 | 2 / 0 (33%) | 2 / 1 (33%) | 5 / 74 (83%) | 2 / 0 (33%) | 2 / 0 (33%) | 2 / 1 (33%) | 2 / 0 (33%) | 4 / 67 (67%) | 5 / 510 (83%) | 2 / 0 (33%) |
| rnase_a (development) | 9 | 5 / 0 (56%) | 6 / 0 (67%) | 8 / 6 (89%) | 5 / 0 (56%) | 5 / 0 (56%) | 6 / 0 (67%) | 5 / 0 (56%) | 8 / 3 (89%) | 9 / 1151 (89%) | 8 / 0 (89%) |
| enolase (development) | 4 | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 4 / 1147 (75%) | 3 / 0 (75%) |
| beta_lactamase_a (held out) | 0 | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 1 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 1 (0%) | 0 / 2378 (0%) | 0 / 0 (0%) |
| triosephosphate_isomerase (development) | 1 | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 1 (100%) | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 1 (100%) | 1 / 1030 (100%) | 1 / 1 (100%) |
| tyrosine_phosphatase (development) | 37 | 3 / 0 (8%) | 3 / 0 (8%) | 9 / 10 (11%) | 3 / 0 (8%) | 3 / 0 (8%) | 3 / 0 (8%) | 3 / 1 (5%) | 9 / 11 (5%) | 37 / 3798 (0%) | 9 / 8 (0%) |
| **all** | 1917 | **1786 / 591**; mean sens. 40.9%, mean AP 66.4% | **1807 / 3055**; mean sens. 42.2%, mean AP 68.0% | **1813 / 922**; mean sens. 47.8%, mean AP 74.1% | **1784 / 597**; mean sens. 40.8%, mean AP 66.4% | **1787 / 622**; mean sens. 40.9%, mean AP 66.4% | **1807 / 3196**; mean sens. 42.2%, mean AP 68.0% | **1777 / 501**; mean sens. 41.9%, mean AP 66.4% | **1801 / 771**; mean sens. 47.5%, mean AP 72.9% | **1813 / 19019**; mean sens. 45.4%, mean AP 76.9% | **1707 / 102**; mean sens. 41.4%, mean AP 68.1% |

Read across the bottom row.

- **v2 against v0.1, both by default.** v2 finds 9 more positives (1,786 against 1,777) and 90 more false
  positives (591 against 501). The mean sensitivity to the first false positive is one point lower
  (40.9% against 41.9%) and the mean average precision is the same (66.4%). On this proteome the new
  index is five times smaller and the ranking is no better and no worse. That is the honest summary: the
  gain of v2 here is the size, the E-value and the later windows of the long proteins, not precision.
- **`--partial auto`** helps both versions about equally (v2: 1,813 found, mean sensitivity 47.8%, mean
  average precision 74.1%; v0.1: 1,801, 47.5%, 72.9%) at the cost of about three hundred false
  positives in each (331 and 270).
- **`--flexible`** finds 21 more positives than the rigid search and five times the false positives
  (3,055 against 591). Of the 2,464 added, 2,196 are on the serine triad and the trypsin template: with
  three residues in the query, the tethered mode is a pair of residues plus one hinged residue, which is
  easy to satisfy by chance. As on M-CSA, it is a recall option to be
  used with an E-value cut-off, not a better default.
- **`--plddt-weight`** is neutral: 1,784 found, 597 false positives.
- **All windows instead of the first** changes little for these templates (1,787 found, 622 false
  positives), as it should: the added windows are 12% more residues, and the positives of these families
  are mostly short proteins.
- **Folddisco** by default finds the same number of positives as v2 with `--partial auto` (1,813) with
  19,019 false positives, and has the best mean average precision of the table (76.9%), because its
  ranking puts most of those false positives last. With `--confident` it has by far the fewest false
  positives of any arm, 102, for 1,707 positives: 79 fewer positives than default v2 and 489 fewer false
  positives. Without a cut-off, Folddisco `--confident` gives the shortest clean list from this proteome;
  v2's answer to it is the E-value cut-off of section 4.6.

The low sensitivity to the first false positive on the largest families (2% and 0% on the zinc fingers,
6% on trypsin) is the same for every tool, and says more about the annotation than about the tools: with
790 annotated positives, a single early false positive, which may well be a protein that has the motif
and no annotation, ends the count.

### 4.5 The 37 human tyrosine phosphatases

The task singles out the row of the tyrosine phosphatase template (1BZC, development split), whose 37
human positives are the classic case for a hinged site: the catalytic cysteine and arginine sit in the
rigid P-loop, and the aspartate of the WPD loop swings several ångström between the open and closed
forms.

| Search | Phosphatases found of 37 | False positives |
|---|---:|---:|
| v2, rigid | 3 | 0 |
| v2, `--flexible` | 3 | 0 |
| v2, `--partial auto` | 9 | 10 |
| v0.1, default | 3 | 1 |
| v0.1, `--partial auto` | 9 | 11 |
| Folddisco, default | 37 | 3,798 |
| Folddisco, `--confident` | 9 | 8 |

`--flexible` does not help here, which is a negative result for the option on the very family it was
motivated by. The reason was looked into after the fact, on this template only and without changing
anything. The template has five residues: Asp181 of the WPD loop, Cys215, Arg221 and Ser222 of the P-loop, and
Gln262. Searching for Cys215, Arg221 and Gln262 alone finds 21 of the 37 phosphatases, so the rigid part
of the site is there in most models. Only four of the 21 fit it within 0.70 Å (0.30, 0.32, 0.65 and
0.67 Å); the other 17 fit at 0.74 to 0.88 Å. In 17 of the 21 a WPD aspartate lies next to that core: in
eight the loop is open (its CA 2.7 to 5.2 Å further from the core than in the template), and in nine it
is closed, with the carboxylate 1 to 3 Å nearer the core than in the template. The fifth residue, Ser222,
is a threonine in part of the family (the signature motif is C-X5-R-[S/T]), which an exact-residue search
does not accept; `--partial auto`, which lets one residue go, is what raises the count from 3 to 9. The tethered mode asks for a rigid core of at most 0.70 Å before it will hinge the
last residue, and the AlphaFold models miss that by a little; loosening the core limit was tried on the
M-CSA development split (section 2.6) and bought one positive for nine thousand false positives, so it
was left where it was. Folddisco finds all 37, among 3,798 other proteins.

### 4.6 E-value as a cut-off

| Search | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 | any E |
|---|---:|---:|---:|---:|---:|
| v2, F1, rigid (default) | 1742 / 86 | 1758 / 96 | 1767 / 104 | 1775 / 121 | 1786 / 591 |
| v2, F1, `--flexible` | 1744 / 102 | 1765 / 125 | 1773 / 133 | 1783 / 155 | 1807 / 3055 |
| v2, F1, `--partial auto` | 1749 / 138 | 1773 / 160 | 1787 / 200 | 1799 / 267 | 1813 / 922 |
| v2, F1, `--plddt-weight` | 1740 / 88 | 1755 / 97 | 1765 / 106 | 1773 / 125 | 1784 / 597 |
| v2, F1..Fn, rigid (default) | 1744 / 89 | 1760 / 99 | 1768 / 107 | 1776 / 124 | 1787 / 622 |
| v2, F1..Fn, `--flexible` | 1746 / 106 | 1767 / 129 | 1774 / 137 | 1784 / 159 | 1807 / 3196 |

| Template | v2, F1, rigid (default) | v2, F1, `--flexible` | v2, F1, `--partial auto` | v2, F1, `--plddt-weight` | v2, F1..Fn, rigid (default) | v2, F1..Fn, `--flexible` |
|---|---:|---:|---:|---:|---:|---:|
| serine_triad | 102 / 2 | 102 / 2 | 102 / 2 | 102 / 2 | 102 / 2 | 102 / 2 |
| zinc_finger_4 | 743 / 34 | 745 / 36 | 740 / 28 | 743 / 34 | 744 / 35 | 746 / 37 |
| zinc_finger_3 | 732 / 19 | 732 / 19 | 732 / 19 | 730 / 21 | 733 / 21 | 733 / 21 |
| trypsin | 101 / 2 | 101 / 2 | 101 / 2 | 101 / 2 | 101 / 2 | 101 / 2 |
| subtilisin | 9 / 0 | 9 / 0 | 10 / 0 | 9 / 0 | 9 / 0 | 9 / 0 |
| papain | 11 / 17 | 11 / 29 | 11 / 50 | 11 / 17 | 11 / 17 | 11 / 30 |
| carbonic_anhydrase | 9 / 0 | 9 / 0 | 10 / 0 | 9 / 0 | 9 / 0 | 9 / 0 |
| thermolysin | 0 / 10 | 0 / 12 | 0 / 33 | 0 / 10 | 0 / 10 | 0 / 12 |
| carboxypeptidase_a | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 |
| lysozyme_c | 2 / 0 | 2 / 0 | 5 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| rnase_a | 5 / 0 | 5 / 0 | 8 / 0 | 5 / 0 | 5 / 0 | 5 / 0 |
| enolase | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| beta_lactamase_a | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| triosephosphate_isomerase | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 |
| tyrosine_phosphatase | 3 / 0 | 3 / 0 | 5 / 2 | 3 / 0 | 3 / 0 | 3 / 0 |

This is the practical use of the E-value, and the one place on this proteome where v2's list of hits is
ahead of the others'.

- **Rigid search, E ≤ 0.01: 1,742 positives and 86 false positives.** The cut-off removes 505 of the
  591 false positives and 44 of the 1,786 positives. Folddisco `--confident` has 1,707 and 102, so
  `--max-evalue 0.01` on v2 gives 35 more positives and 16 fewer false positives in the totals. By
  template it is mixed (the table above against the `--confident` column of 4.4). v2's lead in
  positives is the four-residue zinc finger alone (743 against 697, with 34 false positives against 13).
  Folddisco finds more of the phosphatases (9 against 3, with 8 false positives against none) and of
  the ribonucleases (8 against 5). v2 has fewer false positives on thermolysin (10 against 27), trypsin
  (2 against 8) and the serine triad (2 against 5). "Level, with a small lead that one template makes" is
  the fair reading. The four levels were fixed before the run; no cut-off was chosen from this table.
- **`--flexible` under the same cut-off: 1,744 and 102.** The cut-off removes the tethered-fit false
  positives (3,055 to 102), and with them what the option had added (two positives remain of 21). So
  `--flexible` with a cut-off is harmless here and gains nothing.
- **`--partial auto`: 1,749 and 138.** 96% of its positives and 15% of its false positives.
- **What the remaining false positives are.** Chance predicts 0.15 matches at E ≤ 0.01 for 15 searches;
  there are 86. Of these, 80 are on four templates: the two zinc fingers (53), papain (17) and thermolysin
  (10). They have E-values far below chance and are proteins outside the template's Pfam family or
  without the UniProt annotation: other zinc-binding sites, and for papain and thermolysin most likely
  other cysteine proteases and other zinc proteases. They were not looked at one by one, so that reading
  is a supposition, not a result. The E-value says a match is not chance; it does not say that the
  protein belongs to the family.

### 4.7 The imatinib pocket of 1IEP against the kinome

The pocket of imatinib in the ABL1 kinase domain (1IEP, `--ligand STI`), searched against every human
protein. v2 takes the 16 first-shell residues of the pocket; v0.1 took all 28 within its radius.

| Search | Pocket residues | Proteins hit | Kinases | Kinases ahead of the first other protein | Kinases in top 50 / 100 | Imatinib targets found | Process time |
|---|---:|---:|---:|---:|---:|---|---:|
| v2, F1, rigid (default) | 16 | 364 | 356 | 323 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #22, PDGFRA #28, PDGFRB #25, DDR1 #5, DDR2 #9, CSF1R #39, LCK #10, SRC #59 | 24306 ms |
| v2, F1, `--flexible` | 16 | 364 | 356 | 323 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #22, PDGFRA #28, PDGFRB #25, DDR1 #5, DDR2 #9, CSF1R #39, LCK #10, SRC #59 | 144760 ms |
| v2, F1, `--plddt-weight` | 16 | 364 | 356 | 325 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #24, PDGFRA #33, PDGFRB #30, DDR1 #5, DDR2 #9, CSF1R #39, LCK #10, SRC #58 | 24305 ms |
| v2, F1..Fn, rigid (default) | 16 | 366 | 357 | 324 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #22, PDGFRA #28, PDGFRB #24, DDR1 #5, DDR2 #9, CSF1R #39, LCK #10, SRC #59 | 26995 ms |
| v2, F1..Fn, `--flexible` | 16 | 366 | 357 | 324 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #22, PDGFRA #28, PDGFRB #24, DDR1 #5, DDR2 #9, CSF1R #39, LCK #10, SRC #59 | 165442 ms |
| v0.1, F1 (default) | 28 | 280 | 280 | 280 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #11, PDGFRA #5, PDGFRB #4, DDR1 #3, DDR2 #7, CSF1R #27, LCK #49, SRC #82 | 16220 ms |
| v2, F1, `--group` | 16 | 2345 | 315 | 236 | 50 / 100 | 10/10: ABL1 #2, ABL2 #3, KIT #6, PDGFRA #13, PDGFRB #11, DDR1 #1, DDR2 #5, CSF1R #31, LCK #147, SRC #160 | 304112 ms |
| v2, F1..Fn, `--group --flexible` | 16 | 2448 | 317 | 237 | 50 / 100 | 10/10: ABL1 #2, ABL2 #3, KIT #6, PDGFRA #13, PDGFRB #11, DDR1 #1, DDR2 #5, CSF1R #31, LCK #147, SRC #160 | 439527 ms |
| Folddisco, F1, default, the same residues | – | 15529 | 490 | 253 | 50 / 100 | 10/10: ABL1 #1, ABL2 #6, KIT #49, PDGFRA #45, PDGFRB #44, DDR1 #21, DDR2 #41, CSF1R #104, LCK #19, SRC #73 | 9863 ms |

| Search | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|
| v2, F1, rigid (default) | 295 / 0 | 317 / 0 | 328 / 1 | 337 / 1 |
| v2, F1, `--flexible` | 295 / 0 | 317 / 0 | 328 / 1 | 337 / 1 |
| v2, F1, `--plddt-weight` | 296 / 0 | 319 / 0 | 331 / 1 | 341 / 1 |
| v2, F1..Fn, rigid (default) | 296 / 0 | 318 / 0 | 329 / 1 | 338 / 1 |
| v2, F1..Fn, `--flexible` | 296 / 0 | 318 / 0 | 329 / 1 | 338 / 1 |
| v2, F1, `--group` | 236 / 0 | 246 / 3 | 257 / 6 | 267 / 18 |
| v2, F1..Fn, `--group --flexible` | 236 / 0 | 247 / 3 | 255 / 6 | 268 / 17 |

- The rigid v2 search hits 364 proteins, 356 of them protein kinases, and ranks 323 kinases ahead of
  the first protein that is not one; all ten imatinib targets are found, ABL1 and ABL2 first. At
  E ≤ 0.1 the list is 317 kinases and no other protein.
- v0.1 with its larger pocket hits 280 proteins, all kinases. v2 finds 76 more kinases and lets in 8
  other proteins; SRC and LCK move up the list, KIT and the PDGF receptors move down.
- `--flexible` returns exactly the same list as the rigid search and takes six times as long (145 s against 24 s). On a
  16-residue pocket every match already fits rigidly, so the hinge modes have nothing to add.
- `--group` (residues matched by chemical class) is a loss here: fewer kinases (315), 2,030 other
  proteins, and twelve times the time (304 s).
- Folddisco, given the same 16 residues, hits 490 of the 491 kinases among 15,529 proteins, and ranks
  253 kinases ahead of the first other protein. It is the more sensitive screen and the less specific.

**The giant kinases.** The task asks whether the kinase domains of the giant proteins are reached.

| Search | TTN | OBSCN | ATM | PRKDC | BRCA2 |
|---|---|---|---|---|---|
| v2, F1, rigid (default) | – | – | – | – | – |
| v2, F1, `--flexible` | – | – | – | – | – |
| v2, F1, `--plddt-weight` | – | – | – | – | – |
| v2, F1..Fn, rigid (default) | – | – | – | – | – |
| v2, F1..Fn, `--flexible` | – | – | – | – | – |
| v0.1, F1 (default) | – | – | – | – | – |
| v2, F1, `--group` | #851, AF-Q8WZ42-F1-MODEL_V6, E 8.9e+03, 1.31 Å, rigid, residues 110–190 | – | – | #1966, AF-P78527-F1-MODEL_V6, E 5.5e+05, 1.40 Å, rigid, residues 204–270 | – |
| v2, F1..Fn, `--group --flexible` | #172, AF-Q8WZ42-F158-MODEL_V6, E 1.2e-07, 1.10 Å, rigid, residues 32205–32318 | #564, AF-Q5VST9-F12-MODEL_V6, E 1.6e+03, 1.29 Å, rigid, residues 2833–2885 | – | #1986, AF-P78527-F1-MODEL_V6, E 4.3e+05, 1.40 Å, rigid, residues 204–270 | #739, AF-P51587-F12-MODEL_V6, E 4.4e+03, 1.28 Å, rigid, residues 2819–3039 |
| Folddisco, F1, default, the same residues | #1497, 9.70 Å, residues 1290–1351 | #3509, 6.05 Å, residues 439–493 | #794, 6.49 Å, residues 1020–1068 | #3434, 5.32 Å, residues 651–1328 | – |

With the default search none of TTN, OBSCN, ATM, PRKDC or BRCA2 is hit, in either index. That is the
right answer for ATM, PRKDC (PI3K-like kinases, a different pocket) and BRCA2 (not a kinase), and a miss
for the protein-kinase domains of TTN and OBSCN, which a search for the exact 16 residue types does not
match. With `--group --flexible` on the index of all windows, the TTN
kinase domain is found at rank 172 with E = 1.2e-07 and 1.10 Å, at residues 32,205–32,318 of the
protein, in a window that the first-window index does not contain. The other entries of the two `--group` rows have
E-values of 1,000 and more and are chance matches. Folddisco's hits on the giants are at 5 to 10 Å and
outside the kinase domains.

**Is a site deep inside a giant protein found at all?** A direct check of the all-windows index: five
residues were cut from the core of a late window of each giant protein and searched for.

| Protein | Windows | Site (protein numbering) | Cut from | First windows only | All windows | Rank | RMSD | E-value | Reported from |
|---|---:|---|---|---:|---:|---:|---:|---:|---|
| TTN (Q8WZ42) | 166 | 32298, 32303, 32318, 32321, 32356 | window 159 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 2.3e-78 | AF-Q8WZ42-F159-MODEL_V6 |
| OBSCN (Q5VST9) | 34 | 6571, 6575, 6584, 6588, 6592 | window 30 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 3.1e-76 | AF-Q5VST9-F30-MODEL_V6 |
| OBSCN (Q5VST9) | 34 | 7791, 7796, 7812, 7849, 7852 | window 34 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 6e-76 | AF-Q5VST9-F34-MODEL_V6 |
| ATM (Q13315) | 10 | 2870, 2875, 2892, 2897, 3052 | window 10 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 7.1e-70 | AF-Q13315-F10-MODEL_V6 |
| PRKDC (P78527) | 15 | 3922, 3927, 3944, 3949, 3957 | window 15 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 1.3e-78 | AF-P78527-F15-MODEL_V6 |
| BRCA2 (P51587) | 12 | 2672, 2688, 2723, 2727, 2793 | window 11 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 4.1e-71 | AF-P51587-F11-MODEL_V6 |

Each site is found exactly once, at rank 1, under the protein's own numbering, in the index of all
windows, and not at all in the index of first windows. For these six sites, overlapping windows produce
neither duplicates nor gaps.

## 5. Holo `audit-split` re-verification (1,112 complexes)

`python3 -I bench/run_paper_holo.py` repeats the `pockets` and `splits` steps of the v0.1 study (`bench/SPLIT_LEAKAGE.md`, frozen in `bench/archive_v01/`) with the v2 binary on the same 1,112 protein–ligand complexes, the same five seeds and the same test share (20%). The sequence and fold relations between complexes (MMseqs2 at 30% identity; Foldseek, TM-score ≥ 0.5 or E ≤ 10⁻³) are those of the v0.1 study: they do not depend on 3dgrep. The audit is `3dgrep audit-split --train INDEX --test DIR --min-matched 6 --max-rmsd 1.0`: a test pocket is *leaked* when a training complex holds at least half of its residues and at least six of them, with the same amino acids, within 1.0 Å.

**Parsing.** v2 reads the designated ligand's pocket in **1,112 of 1,112** complexes. v0.1 read 1,102: in ten files (2W3B, 3GJU, 5FEW, 5M3Z, 5RC4, 5SAO, 6XBT, 7L7X, 7V1G, 8SA9) the ligand exists only as alternate conformer `B`, which v0.1 dropped. v2 keeps the first conformer in the file when an atom has no `A` or blank one.

| | v2 (`3DGIDX05`) | v0.1 (`3DGIDX04`) |
|---|---:|---:|
| Index of the 1,112 complexes | 39.5 MiB | 309.0 MiB |
| Designated pockets read | 1,112 of 1,112 | 1,102 of 1,112 |
| Pockets found by `audit-split` without naming a ligand | 1,523 in 1,112 complexes | 1,518 in 1,109 |
| Pockets left out as smaller than `--min-matched` | 30 | 10 |
| Designated pockets found again in another complex | 761 | 655 |
| Pocket groups (complexes linked by a shared pocket) | 417 | 500 |

The two columns are not the same quantity measured twice. v2 cuts a pocket to its first shell (at most 16 residues, polar and aromatic contacts within 3.8 Å first), where v0.1 took every residue within the radius; and v2 leaves a pocket of fewer than six residues out of the automatic audit and lists it, where v0.1 audited some of them at a lower count. The first-shell pocket is the smaller and better-conserved part, and more of them are found again elsewhere (761 against 655).

**Leaked test pockets, by how the split was made** (five seeds each; an audit passes when no pocket is leaked).

| Split | v2: leaked pockets per seed | v2: audits passing | v0.1: leaked pockets per seed | v0.1: audits passing |
|---|---|---:|---|---:|
| random | 181, 171, 172, 185, 179 | 0 of 5 | 167, 166, 156, 161, 165 | 0 of 5 |
| sequence-disjoint (< 30% identity) | 43, 36, 38, 56, 58 | 0 of 5 | 7, 20, 11, 12, 14 | 0 of 5 |
| fold-disjoint (Foldseek) | 0, 0, 1, 0, 1 | **3 of 5** | 1, 0, 1, 0, 0 | 3 of 5 |
| pocket-disjoint (`audit-split` groups) | 0, 0, 0, 0, 0 | **5 of 5** | 0, 0, 0, 0, 0 | 5 of 5 |

Each test set holds 287 to 324 pockets.

- **5 of 5 holds for the split the audit itself makes, not for the fold-disjoint split.** The task text expected five of five fold-disjoint splits to pass. They do not, in either version: three of five pass. The split that passes five times out of five is the one built from 3dgrep's own pocket groups, which is the claim the audit can make about itself (a split it calls clean, it finds clean).
- **The two v2 fold-disjoint failures are one pair of complexes, and it is a real shared site.** The ADP pocket of the cell-division ATPase FtsE (6Z4W, Pfam PF00005) is found in thymidylate kinase (4EDH, ADP, PF02223): seven of thirteen pocket residues at 0.207 Å, E = 5.0 × 10⁻²⁴, Pro38/Gly40/Ala41/Gly42/Lys43/Ser44/Thr45 onto Pro11/Gly13/Ala14/Gly15/Lys16/Ser17/Thr18. That is the Walker A motif (P-loop) holding the phosphates. The pair is in neither the MMseqs2 nor the Foldseek relation of the study, so a fold-disjoint split may put one in training and one in test, and a model that has learnt the P-loop has seen the test pocket. v0.1 had no hit for this pocket.
- **The two v0.1 failures are gone, for the reason the task gave.** Both were one four-residue additive site (5ZW7, ligand O4B, found in 6DEB at 0.93 Å over four residues). Under `--min-matched 6` a pocket of four residues cannot meet the audit's own rule, so v2 leaves it out and lists it (`left_out`). The count of three passing audits is the same in both versions by coincidence: one spurious failure went and one real one came.
- **Sequence-disjoint splits leak three to four times more pockets than v0.1 reported** (36 to 58 per test set against 7 to 20). Both the first-shell pocket and the pair index contribute; the benchmark does not separate them.
- No timing is given for this section: the study ran while other steps of the benchmark were running.

## 6. AlphaFold Swiss-Prot, 550,122 models

### 6.1 What was done

`bench/run_swissprot_542k.py`. The task calls this the 542k set; the archive of the day (named in
the line below) holds 550,122 models, and all were used. The disk had 9.2 TB free, far above
the 45 GB the task asks for, so nothing had to be left out. The archive is never written to disk: it is
read from the network as a stream and each model is unpacked as it goes by.

`swissprot_cif_v6.tar` (40.1 GB, Sun, 24 Aug 2025 11:14:40 GMT): 550122 models, 182.6 GB unpacked, 0 refused, read as a stream in 278 min; listing sha256 `19c5e109882ed398e286f01a9875cda9924801194466541ab9987f331ac765d5`.

Nothing says which of 550,000 proteins hold which site, so most hits here have no label. The human
proteins among them do (the annotations of section 4), so each search is judged on those alone: is what
was found among 20,000 proteins still found, and still ranked first, among 27 times as many? The rest
is counted, by E-value. The queries are the 15 templates of section 4.

### 6.2 The indexes

| Index | Models | Size | KiB / model | Build time | Peak RSS |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2 (`3DGIDX05`) | 550122 | 9.86 GiB | 18.8 | 37.7 min | 10.27 GiB |
| Folddisco | 550122 | 22.27 GiB | 42.5 | 112.7 min | 59.67 GiB |

Both tools index all 550,122 models, and neither was stopped by the harness's caps (4 hours, 96 GiB).
Each build was started on an idle machine (load average 0.89 and 0.45), one after the other.

- **Size.** v2's index is 9.86 GiB, 18.8 KiB per model, with the coordinates inside; Folddisco's is
  22.27 GiB, 2.3 times as large. Per model v2 is below its human-proteome figure (24.5 KiB) only because
  Swiss-Prot proteins are shorter (355 residues a model against 528); per residue it is slightly above
  it (54 bytes against 47).
- **Build time.** 37.7 minutes for v2 and 112.7 for Folddisco. The models are 183 GB of small files on
  a hard disk, and v2's build was waiting for the disk most of the time (sampled after 31 minutes it
  had used 21 minutes of one core, with 12 threads allowed). So the 37.7 minutes measure this disk more
  than the indexer. Folddisco read the same files second, with part of them in the page cache, which
  is in its favour.
- **Memory. v2 misses the task's target here.** The build peaked at 10.27 GiB. The target of under
  4 GiB is met on the human proteome (2.4 GiB, section 4.2) and is not met at 27 times the size: the
  key memory is bounded by `--key-memory`, but something else in the build grows with the corpus. It
  was not traced. Folddisco's build peaked at 59.67 GiB.

### 6.3 Query time

(median of 3 warm runs; 12 threads; load average at the start 0.82)

| Search | Process p50 | Process p95 | Search alone p50 | Search alone p95 | Peak RSS | Proteins hit (median) |
|---|---:|---:|---:|---:|---:|---:|
| 3dgrep v2 (default) | 6506 ms | 14287 ms | 6479 ms | 14284 ms | 3.77 GiB | 363 |
| 3dgrep v2, `--calibrate fixed` | 3656 ms | 7239 ms | 3629 ms | 7237 ms | 3.76 GiB | 363 |
| 3dgrep v2, `--flexible` | 29806 ms | 58044 ms | 29804 ms | 58041 ms | 3.83 GiB | 455 |
| Folddisco (default) | 7638 ms | 49672 ms | – | – | 0.77 GiB | 14563 |

Times are of the whole command, the median of three runs after a first; the 95th percentile is over the
15 templates.

- **v2: 6.5 s at the median, 14.3 s at the 95th percentile**, for 27 times the models of section 4.3
  (0.56 s and 1.9 s there): the time grows by a factor of 12. `--calibrate fixed` again halves it
  (3.7 s). `--flexible` takes 30 s at the median and 96 s for the slowest template.
- **Folddisco: 7.6 s at the median, 49.7 s at the 95th percentile**, 125 s for the slowest template.
  The medians of the two tools are close; v2's times are the more even.
- **The first run of a query is another matter for Folddisco.** The first run of each template took
  Folddisco between 5 and 472 s (median 90 s) and v2 about what the later runs took, except the very
  first query of the session (30.5 s against 7.3 s). The indexes are on a hard disk. The table gives
  the later runs, which is the usual convention and the kinder one to Folddisco here.
- **Memory.** A v2 query peaks at 3.8 GiB of the mapped 9.86 GiB file; Folddisco at 0.8 GiB. Folddisco
  is five times lighter.
- The two times the v2 query process was looked at during the run, it was using one core. These
  figures were not profiled further.

### 6.4 The human proteins among the hits

| Template | Human positives | 3dgrep v2 (default) | 3dgrep v2, `--calibrate fixed` | 3dgrep v2, `--flexible` | Folddisco (default) |
|---|---:|---|---|---|---|
| serine_triad | 118 | 112 / 246 (32%); 4990 hit | 112 / 246 (32%); 4990 hit | 114 / 1285 (32%); 31268 hit | 105 / 341 (19%); 8269 hit |
| zinc_finger_4 | 790 | 740 / 36 (2%); 2282 hit | 740 / 36 (2%); 2282 hit | 749 / 55 (2%); 3140 hit | 745 / 489 (1%); 11592 hit |
| zinc_finger_3 | 790 | 759 / 62 (0%); 3936 hit | 759 / 62 (0%); 3936 hit | 765 / 281 (0%); 12464 hit | 743 / 386 (2%); 9267 hit |
| trypsin | 107 | 102 / 216 (6%); 4431 hit | 102 / 216 (6%); 4431 hit | 104 / 1323 (6%); 35560 hit | 102 / 345 (13%); 8877 hit |
| subtilisin | 11 | 9 / 0 (82%); 363 hit | 9 / 0 (82%); 363 hit | 10 / 1 (91%); 421 hit | 10 / 374 (91%); 8947 hit |
| papain | 11 | 11 / 17 (73%); 323 hit | 11 / 17 (73%); 323 hit | 11 / 41 (73%); 455 hit | 11 / 530 (91%); 8643 hit |
| carbonic_anhydrase | 12 | 9 / 0 (75%); 83 hit | 9 / 0 (75%); 83 hit | 9 / 0 (75%); 83 hit | 12 / 674 (83%); 14563 hit |
| thermolysin | 0 | 0 / 10 (0%); 483 hit | 0 / 10 (0%); 483 hit | 0 / 13 (0%); 642 hit | 0 / 4630 (0%); 89744 hit |
| carboxypeptidase_a | 21 | 21 / 2 (71%); 266 hit | 21 / 2 (71%); 266 hit | 21 / 2 (71%); 273 hit | 21 / 1013 (33%); 27410 hit |
| lysozyme_c | 6 | 2 / 0 (33%); 122 hit | 2 / 0 (33%); 122 hit | 2 / 1 (33%); 193 hit | 5 / 497 (83%); 13898 hit |
| rnase_a | 9 | 5 / 0 (56%); 128 hit | 5 / 0 (56%); 128 hit | 6 / 0 (67%); 136 hit | 9 / 1119 (89%); 26511 hit |
| enolase | 4 | 3 / 0 (75%); 889 hit | 3 / 0 (75%); 889 hit | 3 / 0 (75%); 889 hit | 4 / 1117 (75%); 26589 hit |
| beta_lactamase_a | 0 | 0 / 0 (0%); 80 hit | 0 / 0 (0%); 80 hit | 0 / 0 (0%); 117 hit | 0 / 2309 (0%); 49399 hit |
| triosephosphate_isomerase | 1 | 1 / 0 (100%); 641 hit | 1 / 0 (100%); 641 hit | 1 / 0 (100%); 641 hit | 1 / 1013 (100%); 22255 hit |
| tyrosine_phosphatase | 37 | 3 / 0 (8%); 8 hit | 3 / 0 (8%); 8 hit | 3 / 0 (8%); 10 hit | 37 / 3729 (0%); 85686 hit |
| **all** | 1917 | **1777 / 589**; 19025 hit | **1777 / 589**; 19025 hit | **1798 / 3002**; 86292 hit | **1805 / 18566**; 411650 hit |

| Search | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 | any E |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2 (default) | 9302; 1709 / 75 | 9708; 1739 / 92 | 10007; 1754 / 100 | 10271; 1756 / 104 | 19025; 1777 / 589 |
| 3dgrep v2, `--calibrate fixed` | 9742; 1737 / 98 | 10022; 1750 / 101 | 10183; 1756 / 104 | 10474; 1758 / 108 | 19025; 1777 / 589 |
| 3dgrep v2, `--flexible` | 9438; 1709 / 77 | 9932; 1740 / 99 | 10328; 1757 / 118 | 10735; 1763 / 133 | 86292; 1798 / 3002 |

- **What v2 found among 20,288 human proteins it finds again among 550,122.** 1,777 positives and 589
  false positives here, 1,786 and 591 in section 4.4. The nine positives that are gone are, template by
  template, exactly the positives of section 4 whose protein has no model in this archive: the archive
  holds single-model proteins only, so 218 of the 20,288 judged human proteins are absent from it. The
  sensitivity to the first human false positive is the same as in section 4 for every template. The
  same holds for `--flexible` (1,798 against 1,807, nine absent) and for Folddisco (1,805 against
  1,813, eight absent).
- **The E-value moves with the size of the database, as it should.** At E ≤ 0.01 the human positives
  are 1,709 with 75 human false positives; against the human proteome alone they were 1,742 and 86. A
  match that was significant among 20,000 proteins can fail to be among 550,000. With the fixed scale
  the figures are 1,737 and 98.
- **What cannot be judged.** v2 hits 19,025 proteins over the 15 templates, 9,302 of them at E ≤ 0.01,
  and Folddisco 411,650. Chance predicts 0.15 at that level; nearly all of the 9,302 are therefore
  not chance, and are presumably the same enzymes in other species. That is a supposition: nothing
  here labels them, and this section makes no claim about precision or recall outside the human
  proteins.
- The strict five-residue tyrosine phosphatase template hits 8 proteins in all of Swiss-Prot with v2
  (3 of the 37 human ones) and 85,686 with Folddisco (all 37).

## 7. Negative and neutral results, and what this report does not show

Collected in one place, with the section each comes from.

**Where another tool is better.**

- **Foldseek finds the homologues that M-CSA lists, almost all of them** (98.8% sensitivity to the first false positive; section 2.3). M-CSA's positives are homologues of the reference enzyme, and a fold search is the right tool for homologues. No motif search here comes close on that question, v2 included. What a motif search adds is the answer in residues and the cases with no fold in common, and on those (section 2.7) v2 has little to show.
- **Folddisco `--confident` is better than v2's default** on M-CSA (75.4% against 65.9%, with 468 false positives against 2,432; section 2.3), on three-residue sites in particular (section 2.5), and without a cut-off it gives the cleanest list on the human proteome (1,707 positives and 102 false positives against v2's 1,786 and 591; section 4.4). On M-CSA v2 passes it only with `--partial auto`, and then with more false positives (5,309). On the human proteome v2 matches it only with `--max-evalue 0.01` (1,742 and 86; section 4.6).
- **Folddisco's default has the highest recall of the motif tools** (86.0% on M-CSA, all 37 human tyrosine phosphatases, 490 of 491 kinases), with 335,485 false positives on M-CSA and 19,019 on the human templates, which its own ordering keeps mostly behind the positives.

**Options of v2 that cost more than they give.**

- **`--flexible`**: +7 points on M-CSA for twelve times the false positives; +3 positives for 1,142 false positives on the hinge stratum; no gain on the human tyrosine phosphatases, the family it was meant for (sections 2.6, 4.5). The tethered mode is the cause. It is kept as an option, off by default, and is usable with an E-value cut-off.
- **`--group`**: 14 more positives and twenty times the false positives on the development split; a worse kinase screen; the slowest arm by far (sections 2.6, 4.7). Its one success is the TTN kinase domain.
- **Metal ions as query nodes**: adding the bound metal to the query of a metalloenzyme site lowers sensitivity (50.9% against 67.2% on the metal stratum; section 2.4). Metal nodes are indexed and can be searched; on this corpus they should not be added by default. A site whose reference has the metal and whose homologue was crystallised without it cannot match.
- **`--atoms cacb`, `--plddt-weight`, ranking by E-value instead of RMSD**: neutral (sections 2.6, 4.4).

**Design aims that were not met.**

- **Convergent sites in other folds**: the scaffold-free key finds none by default and as many as v0.1 with `--partial auto` (section 2.7).
- **Fold-disjoint splits pass 3 of 5, not 5 of 5** (section 5). The two failures are a real shared site (the Walker-A loop of two P-loop NTPase families), not an error of the tool, but the task's expected figure was 5/5 and it is not what was measured. Pocket-disjoint splits pass 5/5.
- **The index build does not stay under 4 GiB at Swiss-Prot scale**: 10.27 GiB for 550,122 models
  (section 6.2). It does on the human proteome (2.4 GiB). What grows with the corpus was not traced.
- **Precision on the human proteome is not better than v0.1's** (591 false positives against 501 for 9 more positives; section 4.4). The gain there is the index, a fifth of the size.

**Costs of v2's own defaults.**

- The default stage-1 gate loses about 5% of the rigid matches that a looser gate finds (section 2.6).
- 2,378 of v2's 2,432 false positives on M-CSA are on three-residue sites (section 2.5). A three-residue query needs an E-value cut-off or a look at the hits.
- **A v2 query is about eight times slower than a v0.1 query** on the M-CSA corpus (227 ms against 29 ms; section 2.8). Half of that is the second search of the mirror image, which `--calibrate fixed` skips; the rest was not profiled (a pair key is less selective than a triangle key, so more candidates probably reach verification). On the human proteome the factor is six (558 ms against 91 ms at the median, 1.9 s against 0.5 s at the 95th percentile; section 4.3), three with `--calibrate fixed`.

- **A v2 query needs more memory than a Folddisco query at scale**: 3.8 GiB against 0.8 GiB on the
  Swiss-Prot index (section 6.3), and the two looks at the v2 query process during that run found it on
  one core of the twelve it was allowed.

**Limits of the E-value.**

- With the per-query fitted scale, three-residue held-out sites give ten times more chance matches than predicted at E ≤ 0.01 and four times more at E ≤ 0.1 (section 3.3). The fixed scale is calibrated.
- For sites of five residues or more there is not one decoy match to check against: those E-values are an extrapolation (section 3.4).
- The E-value counts chance. Unrelated proteins that really hold the motif have small E-values and are counted as false positives by a benchmark that goes by family (sections 3.3, 4.6). On the human templates 86 such hits remain at E ≤ 0.01 where chance predicts 0.15; they were not examined one by one, so whether they are real sites is not shown here.

**Limits of the benchmark itself.**

- **v0.1 fails on 147 of the 743 M-CSA sites** because no three of their residues lie within its 3–12 Å CA–CA window; those sites count as nothing found. v2's default lead over v0.1 on M-CSA is therefore reach, not ranking: on the 596 sites v0.1 can search, v0.1's default is 1.3 points ahead of v2's (68.2% against 66.9%), with half again as many false positives (2,575 against 1,696); with `--partial auto` v2 is 2.0 points ahead (section 2.5).
- **78 M-CSA entries were left out** when the corpus was built, 48 of them because the site is completed by a symmetry copy that is not in the deposited file (section 2.1). Sites that span two copies of a chain are not tested.
- **One reference structure per site, one machine, one run of each count.** No confidence intervals are given. Differences of a point or two between arms (v2 rigid against `--atoms cacb`, development against held-out for Folddisco) are within what a different choice of reference structure would move.
- **Timings** were taken on a shared workstation when it was idle; the two that were not are marked (section 2.8). The M-CSA times are single passes; the human-proteome times are medians of three or five runs (two for the `--group` screens). Query times of tools with different start-up costs (v0.1 and v2 map one file, Folddisco opens several) are compared as whole commands.
- **Swiss-Prot has no labels here.** Section 6 judges the human proteins among the hits and counts the
  rest; it says nothing about precision or recall on the other 530,000 proteins. Its models and indexes
  were on a hard disk, so its build times measure that disk as much as the tools, and its query times
  are of runs after the first.
- **The human-proteome truth is UniProt annotation**, which is incomplete; a false positive there may be an unannotated site (section 4.4).

## 8. Gates

Run on the benchmark machine on the sources the benchmark binary was built from, and `blood check` again on the working tree at the end.

| Gate | Result |
|---|---|
| `blood check` | ok, 0 warnings |
| `blood lint` | 0 findings |
| `blood test` | 182 picked, 182 passed, 0 failed |
| `blood test --seeds 0:200` | 42 property tests picked, 42 passed over 200 seeds each |
| `.Net`, `.Process`, `std.Unsafe` in `package.blood` and `src/` | none (`grep -rnE '\.Net\|\.Process\|std\.Unsafe' package.blood src` prints nothing) |

One test was changed after the calibration: `src/core/evalue_tests.blood` asserted the text of the E-value header with the old fixed scale in it (`2.000 Å`); it now reads `2.500 Å`. The assertion encodes the constant, not a behaviour.

## 9. Reproduction

Everything is Python standard library and the four binaries; run from the package root. Downloaded files are read as data only.

```sh
blood build -o bench/bin/3dgrep_v2

# corpora
python3 -I bench/fetch_mcsa_full.py                    # M-CSA: 2,527 structures, bench/mcsa_full_manifest.json
python3 -I bench/fetch_human_proteome.py               # UP000005640, first windows
python3 -I bench/fetch_human_proteome.py --fragments   # the windows F2..Fn of the long proteins
python3 -I bench/fetch_human_uniprot.py                # UniProt annotations the human hits are judged against
python3 -I bench/fetch_tier2.py                        # the template structures of the v0.1 study
python3 -I bench/fetch_holo.py                         # the 1,112 holo complexes

# section 2 and 3
python3 -I bench/run_paper_benchmark.py index
python3 -I bench/run_paper_benchmark.py search
python3 -I bench/run_paper_benchmark.py search --split dev --methods v2_group --out bench/paper_mcsa_group.json
python3 -I bench/run_paper_benchmark.py mirror --out bench/paper_mcsa_mirror.json
python3 -I bench/run_paper_benchmark.py search --split dev --fresh --out bench/paper_mcsa_timing.json \
    --methods v2,v2_flex,v2_auto,v2_flex_auto,v2_rmsd,v2_cacb,v01,v01_auto,fd,fd_conf,fs     # idle machine
python3 -I bench/run_paper_benchmark.py report --also bench/paper_mcsa_mirror.json \
    --also bench/paper_mcsa_group.json --timing bench/paper_mcsa_timing.json

# section 4
python3 -I bench/run_paper_human.py index && python3 -I bench/run_paper_human.py latency
python3 -I bench/run_paper_human.py templates && python3 -I bench/run_paper_human.py kinase
python3 -I bench/run_paper_human.py giants && python3 -I bench/run_paper_human.py report

# section 5
python3 -I bench/run_paper_holo.py

# section 6 (the unpacked models take 183 GB; `fetch` refuses to start under 45 GB free; `clean` deletes models and indexes)
python3 -I bench/run_swissprot_542k.py fetch
python3 -I bench/run_swissprot_542k.py index --only v2
python3 -I bench/run_swissprot_542k.py index --only folddisco --time-limit 4
python3 -I bench/run_swissprot_542k.py query && python3 -I bench/run_swissprot_542k.py report
```

The timed steps refuse to start on a busy machine unless given `--busy-ok`; a run made with it is for counts only. Raw results: `bench/paper_mcsa.json`, `bench/paper_mcsa_mirror.json`, `bench/paper_mcsa_group.json`, `bench/paper_mcsa_timing.json`, `bench/paper_human.json`, `bench/holo_leakage_v2.json`, `bench/paper_swissprot.json`.

## Appendix: the full calibration tables

Every row the `mirror` step produces: all matches, one per structure, unrelated structures only; fixed and fitted scale; `--max-rmsd 1.5` (default) and 3.0.

**All 743 sites**

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, matches | 743 | 0.023 | 0.096 | 0.355 | 1.369 |
| mirror image, fixed σ0, structures | 743 | 0.013 | 0.066 | 0.223 | 0.809 |
| mirror image, fixed σ0, unrelated structures | 743 | 0.008 | 0.040 | 0.164 | 0.637 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 170 | 0.012 | 0.088 | 0.571 | 2.588 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 175 | 0.023 | 0.086 | 0.143 | 0.189 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 398 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, matches | 1486 | 0.069 | 0.194 | 0.577 | 1.528 |
| mirror image, σ0 fitted on the other half of the index, structures | 1486 | 0.035 | 0.122 | 0.344 | 0.923 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 1486 | 0.019 | 0.083 | 0.268 | 0.744 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 340 | 0.079 | 0.332 | 1.118 | 3.141 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 350 | 0.003 | 0.029 | 0.051 | 0.106 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 796 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, matches | 743 | 0.023 | 0.100 | 0.385 | 1.595 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, structures | 743 | 0.013 | 0.070 | 0.248 | 0.933 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures | 743 | 0.008 | 0.042 | 0.176 | 0.715 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 170 | 0.012 | 0.094 | 0.600 | 2.865 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 175 | 0.023 | 0.086 | 0.166 | 0.251 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 398 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, matches | 1486 | 0.252 | 0.505 | 1.167 | 2.843 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, structures | 1486 | 0.161 | 0.310 | 0.711 | 1.707 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures | 1486 | 0.087 | 0.197 | 0.499 | 1.236 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 340 | 0.197 | 0.588 | 1.715 | 4.682 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 350 | 0.171 | 0.251 | 0.434 | 0.677 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 796 | 0.004 | 0.006 | 0.008 | 0.009 |
| the site itself (default): structures judged false positives | 743 | 0.104 | 0.176 | 0.367 | 0.917 |
| the site itself (default): positives found | 743 | 1.902 | 1.948 | 1.966 | 1.972 |

**Development split**

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, matches | 189 | 0.048 | 0.090 | 0.476 | 1.884 |
| mirror image, fixed σ0, structures | 189 | 0.016 | 0.042 | 0.291 | 1.000 |
| mirror image, fixed σ0, unrelated structures | 189 | 0.000 | 0.026 | 0.233 | 0.831 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 42 | 0.000 | 0.119 | 1.048 | 3.738 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 41 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 106 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, matches | 378 | 0.005 | 0.074 | 0.421 | 1.521 |
| mirror image, σ0 fitted on the other half of the index, structures | 378 | 0.005 | 0.058 | 0.254 | 0.937 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 378 | 0.000 | 0.032 | 0.185 | 0.767 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 84 | 0.000 | 0.143 | 0.833 | 3.452 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 82 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 212 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, matches | 189 | 0.048 | 0.090 | 0.497 | 2.217 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, structures | 189 | 0.016 | 0.042 | 0.307 | 1.159 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures | 189 | 0.000 | 0.026 | 0.243 | 0.905 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 42 | 0.000 | 0.119 | 1.095 | 4.071 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 41 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 106 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, matches | 378 | 0.156 | 0.421 | 0.971 | 2.587 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, structures | 378 | 0.114 | 0.249 | 0.579 | 1.608 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures | 378 | 0.061 | 0.153 | 0.386 | 1.209 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 84 | 0.119 | 0.452 | 1.405 | 4.798 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 82 | 0.159 | 0.244 | 0.341 | 0.659 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 212 | 0.000 | 0.000 | 0.000 | 0.000 |
| the site itself (default): structures judged false positives | 189 | 0.069 | 0.132 | 0.286 | 0.868 |
| the site itself (default): positives found | 189 | 1.963 | 2.063 | 2.079 | 2.079 |

**Held-out split**

| Search | Sites | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---:|---:|---:|---:|---:|
| predicted | | 0.01 | 0.1 | 1 | 10 |
| mirror image, fixed σ0, matches | 554 | 0.014 | 0.097 | 0.314 | 1.193 |
| mirror image, fixed σ0, structures | 554 | 0.013 | 0.074 | 0.200 | 0.744 |
| mirror image, fixed σ0, unrelated structures | 554 | 0.011 | 0.045 | 0.141 | 0.570 |
| mirror image, fixed σ0, unrelated structures, sites of 3 residues | 128 | 0.016 | 0.078 | 0.414 | 2.211 |
| mirror image, fixed σ0, unrelated structures, sites of 4 residues | 134 | 0.030 | 0.112 | 0.187 | 0.246 |
| mirror image, fixed σ0, unrelated structures, sites of 5 residues or more | 292 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half of the index, matches | 1108 | 0.090 | 0.235 | 0.630 | 1.531 |
| mirror image, σ0 fitted on the other half of the index, structures | 1108 | 0.045 | 0.144 | 0.375 | 0.918 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures | 1108 | 0.025 | 0.100 | 0.296 | 0.736 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 3 residues | 256 | 0.105 | 0.395 | 1.211 | 3.039 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 4 residues | 268 | 0.004 | 0.037 | 0.067 | 0.138 |
| mirror image, σ0 fitted on the other half of the index, unrelated structures, sites of 5 residues or more | 584 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, matches | 554 | 0.014 | 0.103 | 0.347 | 1.383 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, structures | 554 | 0.013 | 0.079 | 0.227 | 0.856 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures | 554 | 0.011 | 0.047 | 0.153 | 0.650 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 128 | 0.016 | 0.086 | 0.438 | 2.469 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 134 | 0.030 | 0.112 | 0.216 | 0.328 |
| mirror image, fixed σ0, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 292 | 0.000 | 0.000 | 0.000 | 0.000 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, matches | 1108 | 0.285 | 0.534 | 1.234 | 2.931 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, structures | 1108 | 0.177 | 0.331 | 0.756 | 1.741 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures | 1108 | 0.097 | 0.212 | 0.537 | 1.245 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 3 residues | 256 | 0.223 | 0.633 | 1.816 | 4.645 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 4 residues | 268 | 0.175 | 0.254 | 0.463 | 0.683 |
| mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`, unrelated structures, sites of 5 residues or more | 584 | 0.005 | 0.009 | 0.010 | 0.012 |
| the site itself (default): structures judged false positives | 554 | 0.116 | 0.191 | 0.395 | 0.933 |
| the site itself (default): positives found | 554 | 1.881 | 1.908 | 1.928 | 1.935 |
