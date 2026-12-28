# 3dgrep v2.1 (`3DGIDX06`): publication benchmark

3dgrep v2.1 beside 3dgrep v2.0 (`3DGIDX05`), 3dgrep v0.1 (`3DGIDX04`), Folddisco (default and
`--confident`) and Foldseek. Sections 2 to 5 are complete: the full M-CSA (743 catalytic sites, 189
development and 554 held-out), mirror images of those sites (E-value calibration), the human proteome
with every window of the long proteins, and the 1,112-complex holo set (`audit-split`).
**Section 6, AlphaFold's 550,122 models of Swiss-Prot, has not been run with v2.1 and is marked
pending**; the v2.0 figures of that corpus are kept there as a reference, in a block of their own.

The v2.0 report, its notes and its result files are in `bench/archive_v20/`, unchanged.

Every table of sections 2 to 5 is printed by a script in `bench/` from a JSON file of results and
spliced in here (section 9 has the commands); no figure in those tables was typed. Three kinds of
figures are typed, and are marked where they stand: the trials on the development split that led to
the constants (sections 1 and 7), which were read off the development runs and are not in a result
file; the v2.0 Swiss-Prot figures of section 6, copied from the archived report; and figures quoted in
the prose from the tables beside it.

Two things a reader should know before the tables.

- **The machine is a laptop, and it was not idle.** v2.0 was measured on a 16-core workstation
  (`delta`), which was unavailable for the whole of this evaluation. Everything here ran on one Apple
  M4 Pro MacBook, every tool timed again on it, so that each table compares like with like; but a
  browser and a chat application stayed open, no timed step started below a load average of 1.0, and
  the starting load is printed with every timing table (section 1). Counts do not depend on load.
  Times do: read them as ratios between tools measured minutes apart, not as absolute figures.
- **The v2.0 binary on this laptop is not quite the released v2.0.** It was built before v2.0's two
  E-value constants were finalised (section 1, "The two builds of v2.0"). Its hits, its counts without
  an E-value cut, its index and its timings are those of the release; its E-values are not. Every v2.0
  row is labelled *laptop build* or *as released, delta run*, and where a v2.0 figure depends on the
  E-value the released one is given beside it.

## Summary

The task set a scoreboard. Each line says whether it was met, on which data, and where to look.

| Aim | Result | Met? |
|---|---|---|
| M-CSA development split: sensitivity to the first false positive > 79%, mean AP > 80%, at most 125 false positives (Folddisco `--confident`: 77.5%, 78.5%, 123) | 88.3%, 89.3%, 84 | yes |
| The same on the 554 held-out sites, run once after the freeze (Folddisco `--confident`: 74.8%, 75.5%, 345) | 81.8%, 82.8%, 293 | yes, by a smaller margin |
| A high-recall mode near or above 82% with fewer than 5,000 false positives (Folddisco default, dev: 82.0%, 84.3%, 88,318) | `--sensitive`: 88.3% / 231 (dev), 82.3% / 586 (held-out); `--flexible`: 89.2% / 111 (dev), 84.1% / 317 (held-out) | yes |
| Human proteome, 15 templates, better than Folddisco `--confident` (1,707 / 102) with no flag | default 1,786 / 187: 79 more positives and 85 more false positives. `--strict` 1,765 / 107 | **no** for the default; with one flag, 58 more positives for 5 more false positives |
| Substantially more of the 37 human tyrosine phosphatases (1BZC; v2.0: 3 rigid, 9 with `--partial auto`) | 9 by default, 10 with conservative completion | **no**: the default now finds what `--partial auto` found, no more |
| Query time on the human proteome < 90 ms at the median, 12 threads | 63.5 ms on this laptop (v2.0 492 ms, Folddisco 1,154 ms beside it) | yes on this machine; not measured on `delta` |
| Index under 30 KiB per model on the human proteome | 24.5 KiB | yes (unchanged from v2.0) |
| Stage-1 pass rate of 15% or less at ≥ 88% sensitivity (dev) | 55% at 88.3%; 12% at 81.8% (`--fast`) | **no** |
| Pair reach of 20 Å; pair-IDF in the E-value; short-contact residual; tip-dominated cross-fold acceptance | tried on the development split and not adopted, or not built (section 7) | **no** |
| Swiss-Prot: build < 4.0 GiB, query < 1.2 GiB and < 1.2 s | not run | **pending** (section 6) |

**Where v2.1 is ahead.**

- **M-CSA, default search.** 83.4% sensitivity to the first false positive and 84.4% mean AP over all
  743 sites with 377 false positives, against 75.4%, 76.3% and 468 for Folddisco `--confident`, and
  65.9%, 66.8% and 2,432 for v2.0's default (section 2.3). On the held-out sites alone: 81.8% against
  74.8% (Folddisco `--confident`) and 81.1% (Folddisco default, which brings 247,167 false positives).
- **False positives.** A sixth of v2.0's on M-CSA (377 against 2,432) and a third on the human
  proteome (187 against 591), because the default now cuts at E ≤ 1 and asks for size-aware coverage.
- **Speed.** A default query takes 30 ms at the median on M-CSA and 64 ms on the human proteome, on
  12 threads; v2.0 takes 193 ms and 492 ms on the same laptop, Folddisco 599 ms and 1,154 ms
  (sections 2.8, 4.3). v2.0 searched on one core and searched the mirror image as well.
- **Memory of the index build.** 2.1 GiB for the human proteome against 2.6 GiB for v2.0 and 13.1 GiB
  for Folddisco; 560 MiB for M-CSA against 1,191 MiB and 7,694 MiB (sections 2.2, 4.2).
- **An E-value that is not optimistic on held-out sites.** Mirror images of the held-out sites match
  unrelated structures 0.002, 0.022, 0.094 and 0.491 times a search at E ≤ 0.01, 0.1, 1 and 10: at or
  below the prediction at every level (section 3). v2.0's default scale was ten times too optimistic
  for three-residue sites at E ≤ 0.01.

**Where it is level.**

- **Against Folddisco's default on the held-out sites**: +0.7 points of sensitivity, −0.1 of AP
  (81.8% / 82.8% against 81.1% / 82.9%), with 293 false positives against 247,167.
- **The human proteome templates against v2.0 and v0.1**: 1,786 positives, the same count as v2.0's
  rigid search; fewer false positives.
- **Holo `audit-split`**: every count is the same as v2.0's (section 5).
- **Index size and build time**: the same size as v2.0; the build is not faster (16.5 s against 15.2 s
  on the human proteome).
- **Ranking by E-value or by RMSD, conservative completion, `--plddt-weight`, `--flexible` on the
  human proteome**: no difference worth the name (sections 2.6, 4.4).

**Where it is behind, or an aim was not met.**

- **The human proteome by default** is not a clean win over Folddisco `--confident` (above), and the
  E-value does not remove the extra false positives: 156 of the 187 remain at E ≤ 0.01 (section 4.6).
  Released v2.0 had 86 there.
- **The tyrosine phosphatases**: 9 of 37 (section 4.5). Foldseek finds 37.
- **A pocket query has no default E-value cut**, and the 1IEP screen now returns 300 proteins that
  are not kinases where v2.0 returned 8. `--max-evalue 1` removes all 300 (section 4.7).
- **The drop from development to held-out sites is larger than the other tools'**: 6.5 points
  (88.3% to 81.8%) against 2.7 for Folddisco `--confident` and 4.1 for v2.0. The constants were set on
  the development sites; the held-out figure is the one to quote.
- **Foldseek finds 98.8%** of M-CSA's homologues. For finding homologues, use a fold search.
- **Convergent sites in another fold**: 8 on-site hits at 3 sites of 82, all on held-out sites and all
  among structures that share three or more residue types with the query; Folddisco's default has 18
  at 6 sites (section 2.7).
- **Fold-disjoint holo splits pass 3 of 5**, as before.
- **`--group`** on a pocket query is not selective (9,334 proteins); **metal ions as query residues**
  lower sensitivity; **`--strict`** loses 14 points of sensitivity on M-CSA.

## 1. Setup

**Machine.** One laptop: Apple M4 Pro, 12 cores (8 performance, 4 efficiency), 24 GiB of memory
(`hw.memsize` 25,769,803,776), macOS 27.2.1 (26B131), internal SSD (926 GiB, 80 GiB free at the end
of the evaluation). No GPU is used by any tool. v2.0's report was measured on `delta` (AMD Ryzen 9
9950X, 125 GB); rows copied from it are labelled *delta run*.

**Tools.**

| Tool | Version | Index | How it is run |
|---|---|---|---|
| 3dgrep v2.1 | 0.2.1, this tree, built with blood 0.0.23; binary sha256 `e6c49c2cb911d619cd922d4ca9365b814ec0dae0417fbddf3ea3ed413f0cad6f` | `3DGIDX06` | `bench/bin/3dgrep_v21 query INDEX -s FILE -r RESIDUES --max-hits 1000000 --json`, plus the options of the arm |
| 3dgrep v2.0 | 0.2.0, laptop build of 27 Dec 2026 (see below) | `3DGIDX05` | `bench/bin/3dgrep_v2`, same command |
| 3dgrep v0.1 | 0.1.0, the frozen release | `3DGIDX04` | `bench/bin/3dgrep_m10`, same command |
| Folddisco | commit `c2da49dcce1f0492899166ba6a8963095b955583`, the commit used on `delta` | its own | `folddisco query -p FILE -q RESIDUES -i INDEX -t 12`, default and `--confident` |
| Foldseek | commit `da3e12287c662f91caa07313f83f6731b7ced430` (`delta` had `ac3762bfbc7b0a86483cb62a733c24322a92dbf3`) | `createdb` | `foldseek easy-search`, defaults (3Di+AA) |

3dgrep and Folddisco are given the site residues and answer with matched residues, so their hits are
judged residue by residue. Foldseek is given the whole reference structure and answers with
structures: it is in the tables as the fold-level reference, not as a motif search. Each tool is
ranked in its own output order (3dgrep v2.x by E-value, v0.1 and Folddisco as they print their hits,
Foldseek by bit score).

Folddisco, Foldseek and v0.1 give exactly the counts on this laptop that they gave on `delta`, on
every M-CSA table (the report script prints both and they are identical row for row; the `delta`
copies are left out below). The different Foldseek commit therefore changes nothing that is counted.

**The two builds of v2.0.** The v2.0 binary on this laptop reports 0.2.0 and reads and writes
`3DGIDX05`, but it was built on 27 December before v2.0's last calibration step. Asked for
`--calibrate fixed` it prints "chance deviations of 2.000 Å"; the released v2.0 printed 2.500 Å, and
set `POINT_SHARE` to 0.72 in the same step. The scales it fits per query are 0.65 to 0.72 of the
released ones (serine triad 1.62 Å against 2.50 Å, trypsin 1.67 against 2.60, papain 2.27 against
3.14). The released v2.0 cannot be rebuilt here: its source is no longer in the tree, and the
released binary is a Linux one on `delta`. What follows from this:

- *Not affected*: which structures v2.0 finds and at what RMSD, hence found / false-positive counts
  without an E-value cut (1,786 / 591 on the human proteome and 1,468 / 2,432 on M-CSA, as released),
  index sizes, build and query times.
- *Affected*: anything that uses v2.0's E-value. Ranking, by a few tenths of a point (development
  split, `--partial auto`: 82.5% / 83.6% on the laptop build, 82.9% / 83.9% as released); counts at
  an E-value cut (human proteome at E ≤ 0.01: 1,757 / 98 on the laptop build, 1,742 / 86 as
  released; kinases at E ≤ 0.01: 310 against 295); and the arm
  `v2.0 --partial auto --calibrate fixed --max-evalue 1`, which exists only as a laptop-build figure.
  The differences are confined to three-residue templates.

The released figures are in the tables wherever the archive holds them
(`bench/archive_v20/paper_human.json`, and the *delta run* rows of the M-CSA tables).

**Counts and timings are separate passes.** Counts (hits, true and false positives) were collected
with 6 threads; they do not depend on what else the machine does, and part of the M-CSA counting pass
ran on battery. Wall times are from passes with 12 threads on mains power, each tool one after the
other, one process at a time. The M-CSA timing pass also recorded counts: they differ from the
counting pass on 0 sites.

**Conditions of every timed step.** The steps were meant to start below a load average of 1.0. That
was never reached with the applications that stayed open, and after waits of ten to twenty minutes
the gate was dropped (`--busy-ok`) on instruction. The loads below are what the machine showed when each
step started; much of it is the step before.

| Step (28 Dec 2026) | Started | Threads | Load average (1, 5, 15 min) | Power |
|---|---|---:|---|---|
| Human proteome, index builds | 17:33:00 | 12 | 2.91, 3.92, 4.82 | mains |
| Human proteome, 15-template counts | 17:37:19 | 6 | 9.51, 6.45, 5.68 | mains |
| Human proteome, deep sites in the giant proteins | 17:40:49 | 6 | 4.35, 5.39, 5.39 | mains |
| M-CSA, index builds | 17:40:53 | 12 | 4.48, 5.40, 5.39 | mains |
| M-CSA, query timing (743 sites, every tool) | 17:41:38 to 18:27 | 12 | 8.15, 6.17, 5.67 | mains |
| Human proteome, query latency | 18:29:06 | 12 | 3.54, 10.74, 10.72 | mains |
| Human proteome, 1IEP kinase screen | 18:40:55 | 12 | 10.00, 8.92, 9.32 | mains |
| M-CSA counts, mirror images, holo study | from 15:26 | 6 | not gated | partly battery (16:32 to 17:32) |

The table the human-proteome script prints from its own record:

| Step | Started | Threads | Load average (1, 5, 15 min) | Power source | Power mode |
|---|---|---:|---|---|---|
| index | 2026-12-28 17:33:00 | 12 | 2.91, 3.92, 4.82 | mains | automatic |
| latency | 2026-12-28 18:29:06 | 12 | 3.54, 10.74, 10.72 | mains | automatic |
| kinase | 2026-12-28 18:40:55 | 12 | 10.00, 8.92, 9.32 | mains | automatic |
| templates | 2026-12-28 17:37:19 | 6 | 9.51, 6.45, 5.68 | mains | automatic |
| giants | 2026-12-28 17:40:49 | 6 | 4.35, 5.39, 5.39 | mains | automatic |

Other things that happened and are not hidden: a first latency and kinase pass ran on battery and
was run again on mains (battery: 69.5 ms at the median and 1,537 ms for the kinase screen; mains:
63.5 ms and 1,428 ms; the mains figures are the ones reported); the first human-proteome index
timing ran while Spotlight was indexing the folder (16.0 s and 19.3 s, the same as the later pass);
every benchmark child ran under `bench/guard.py` (one process at a time behind a lock, `nice -n 15`,
killed if its process group passes 14 GiB): no child was killed.

**What was tuned, and on what.** Everything below was set on the 189 development sites of M-CSA
(entry id divisible by 4) and their mirror images, before the sources were frozen (28 Dec 2026,
15:22:55; section 8). The 554 held-out sites were searched once, after the freeze, and nothing was
changed after seeing them. Nothing was tuned on a human-proteome query or on the holo set.

| Constant | Value | What it does | v2.0 |
|---|---|---|---|
| Pair window (`DEFAULT_MAX_FF`, `DEFAULT_MAX_CA`) | 15 Å tip–tip, 16 Å CA–CA | which residue pairs are indexed | the same; 20 Å tried and not adopted (section 7) |
| Pair-key bins (`TAU_BINS` 16, 262,144 keys in 256 shards) | | | the same; coarser angular bins tried and not adopted |
| `DEFAULT_PROBE_SCALE`, `DEFAULT_PROBE_REACH` | 1.6, 1.0 | stage 1 looks up the buckets inside an ellipsoid of the slacks, not their box | box |
| `DEFAULT_CLIQUE_MISS` | 1 | each query residue may have one pair unmet among those a structure holds | pair count only |
| `FAST_PROBE_SCALE`, `FAST_CLIQUE_MISS` | 0.9, 0 | `--fast` | – |
| `DEFAULT_ROT_SLACK` | 0.5 Å | extra tip slack for Arg, Lys, Glu, Gln, Met, His, Leu, Phe, Tyr, Trp | none |
| `DEFAULT_SEED_CB`, `DEFAULT_SEED_FF` | 1.5 Å, 2.0 Å | stage 2 seeds from continuous distances in the decoded structure, not from bucket hits | bucket hits |
| `DEFAULT_TIP_CAP` | 1.5 Å | a tip counts for at most this much in the fit statistic | none |
| `DEFAULT_PARTIAL_SHARE` | 0.70 | sites of five or more: at least max(4, ⌈0.70 k⌉) residues | all, or `--partial auto` |
| `DEFAULT_FOUR_EVALUE` | 0.1 | three of four residues only at E ≤ 0.1 | – |
| `DEFAULT_MAX_EVALUE` | 1 (10 with `--sensitive`; none for pocket queries) | default cut | none |
| Calibration | fixed scale by default | no search of the mirror image | per-query mirror fit |
| `DEFAULT_SIGMA0` | 2.0 Å | scale of chance deviations, for the capped statistic | 2.5 Å (uncapped) |
| `POINT_SHARE` | 0.72 | | the same |
| Hinge limits (0.90 Å, 45°, 12 Å) | | `--flexible`, two-lobe fits only | the same, plus tethered fits |
| Tip weight 0.2, miss penalty 0.35 | | | carried over from v0.1 |

The default for a query of `k` residues is therefore: `k = 3`, all three and E ≤ 1; `k = 4`, all
four at E ≤ 1 or three at E ≤ 0.1; `k ≥ 5`, at least max(4, ⌈0.70 k⌉) at E ≤ 1 (4 of 5, 5 of 6 or
7, 6 of 8, 7 of 9 or 10). `--strict` asks for every residue; `--sensitive` raises the cut to 10;
`--max-evalue` sets it.

## 2. Full M-CSA benchmark

### 2.1 Corpus and judging

The corpus, the positives and the strata are those of the v2.0 report, unchanged (the next
paragraphs are its text).

`bench/fetch_mcsa_full.py` builds the corpus from M-CSA and RCSB annotations and the deposited coordinates only; no search tool is run and no tool's output is read while it is built.

- **Site.** For each M-CSA entry, the catalytic residues that act through their side chain and are one of the twenty standard amino acids, in the entry's reference structure. An entry is used when three or more remain, all are present in the file under the residue name M-CSA gives, and they hold together (one connected set at 20 Å CA–CA). **743 sites** qualify; 78 entries are rejected, 48 of them because the site is completed by a symmetry copy that is not in the file.
- **Corpus.** The reference structure of every site and up to four conserved homologues of it (X-ray, 2.5 Å or better, at most 6,000 residues, one per protein): **2,527 structures**, 1.99 million residues.
- **Positive.** A structure that M-CSA's homologue table maps every site residue into, with the same amino acid at each. The reference structure itself is left out. A hit elsewhere in a positive structure is a false positive ("off-site"). 653 sites have a positive in the corpus; there are 2,186 positives in all.
- **Neutral** (taken out of the ranking, counted neither way): the reference structure; homologues with a substituted or missing site residue; structures that share a CATH superfamily or a Pfam family with the reference; structures of other entries with the same EC number to three levels, or to four levels in another fold.
- **Negative.** Every other structure. A hit on an unrelated enzyme that happens to hold the same arrangement of residues is a false positive, for every tool alike.
- **Strata**, fixed before any tool ran: (a) *convergent*, the entry shares a four-digit EC number with an entry of another fold (82 sites); (b) *hinge*, protein tyrosine phosphatases (EC 3.1.3.48), lysozymes (EC 3.2.1.17) and kinases (26 sites); (c) *metal*, a Zn, Mg, Mn, Fe, Cu or Ca ion within 3.0 Å of side-chain atoms of two or more site residues (190 sites).

Measures, per site and then averaged over the sites that have a positive: **sensitivity to the first false positive** (share of the positives ranked ahead of the first false positive), **PR-AUC** (average precision) and recall. Pooled counts are beside them. False positives are summed over all 743 sites. A site a tool fails on counts as nothing found.

The positives are *homologues*. A tool that recognises the fold finds them without looking at the
site, and Foldseek does (98.8%). The figures say how well a search for a handful of residues recovers
a family, and how many unrelated structures it brings along. The cross-fold question is asked
separately in section 2.7.

### 2.2 Index over the 2,527 structures

Index builds: 12 threads, started 2026-12-28 17:40:53, load average 4.48, 5.40, 5.39 (1, 5, 15 min).

| Index | Size | Build time | Peak RSS |
|---|---:|---:|---:|
| 3dgrep v2.1 (`3DGIDX06`) | 107.1 MiB | 3.2 s | 560 MiB |
| 3dgrep v2.0 (`3DGIDX05`) | 107.0 MiB | 1.9 s | 1191 MiB |
| 3dgrep v0.1 (`3DGIDX04`) | 745.2 MiB | 6.4 s | 2238 MiB |
| Folddisco | 336.6 MiB | 28.8 s | 7694 MiB |
| Foldseek database | 16.6 MiB | 1.7 s | 494 MiB |

- v2.1's index is the size of v2.0's (107.1 MiB against 107.0): the pair window and the key layout
  are unchanged, and the new file format (`3DGIDX06`, one contiguous record per structure) costs
  nothing.
- The build uses half the memory (560 MiB against 1,191 MiB) and takes longer (3.2 s against 1.9 s).
  Records are now written to the file as each batch is hashed, in three phases; which phase the extra
  second goes to was not profiled.
- Folddisco's build takes 28.8 s and 7.7 GiB for an index three times the size.

### 2.3 All 743 sites

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 653 | 2186 | 83.4% | 84.4% | 85.2% | 1798 (82.3%) | 1844 (84.4%) | 377 | 96 of 743 |
| 3dgrep v2.1 `--sensitive` | 653 | 2186 | 83.8% | 84.9% | 85.6% | 1809 (82.8%) | 1855 (84.9%) | 817 | 199 of 743 |
| 3dgrep v2.1 `--strict` | 653 | 2186 | 69.3% | 70.0% | 70.4% | 1496 (68.4%) | 1526 (69.8%) | 148 | 56 of 743 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 653 | 2186 | 85.4% | 86.5% | 87.3% | 1843 (84.3%) | 1896 (86.7%) | 428 | 111 of 743 |
| 3dgrep v2.1 `--fast` | 653 | 2186 | 77.6% | 78.3% | 78.9% | 1667 (76.3%) | 1702 (77.9%) | 285 | 81 of 743 |
| 3dgrep v2.1 `--fast --sensitive` | 653 | 2186 | 77.7% | 78.5% | 79.0% | 1671 (76.4%) | 1706 (78.0%) | 457 | 140 of 743 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 653 | 2186 | 65.9% | 66.8% | 67.4% | 1429 (65.4%) | 1468 (67.2%) | 2432 | 177 of 743 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 653 | 2186 | 78.5% | 80.0% | 81.6% | 1701 (77.8%) | 1776 (81.2%) | 5309 | 355 of 743 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 653 | 2186 | 78.5% | 79.8% | 80.9% | 1701 (77.8%) | 1763 (80.6%) | 2051 | 280 of 743 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 653 | 2186 | 65.9% | 66.8% | 67.4% | 1430 (65.4%) | 1468 (67.2%) | 2432 | 177 of 743 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 653 | 2186 | 79.0% | 80.4% | 81.6% | 1711 (78.3%) | 1776 (81.2%) | 5309 | 355 of 743 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 653 | 2186 | 73.0% | 74.4% | 76.4% | 1592 (72.8%) | 1674 (76.6%) | 29645 | 278 of 743 |
| 3dgrep v0.1 (default) | 653 (147 failed) | 2186 | 54.1% | 54.7% | 55.4% | 1192 (54.5%) | 1221 (55.9%) | 2575 | 113 of 743 |
| 3dgrep v0.1 `--partial auto` | 653 (147 failed) | 2186 | 63.0% | 64.1% | 65.3% | 1386 (63.4%) | 1441 (65.9%) | 3910 | 214 of 743 |
| Folddisco, default | 653 | 2186 | 81.3% | 83.2% | 86.0% | 1774 (81.2%) | 1884 (86.2%) | 335485 | 743 of 743 |
| Folddisco, default, re-ranked by RMSD | 653 | 2186 | 9.7% | 19.8% | 86.0% | 182 (8.3%) | 1884 (86.2%) | 335485 | 743 of 743 |
| Folddisco `--confident` | 653 | 2186 | 75.4% | 76.3% | 76.9% | 1642 (75.1%) | 1677 (76.7%) | 468 | 143 of 743 |
| Foldseek, default (3Di+AA) | 653 | 2186 | 98.8% | 99.0% | 99.1% | 2161 (98.9%) | 2174 (99.5%) | 163266 | 735 of 743 |

653 of the 743 sites have a positive; the means are over those, the false positives over all 743.

- **v2.1's default leads every residue-level search on sensitivity to the first false positive and
  on AP** (83.4%, 84.4%), with fewer false positives than Folddisco `--confident` (377 against 468)
  and far fewer than anything else in the table.
- Against **Folddisco's default** (81.3%, 83.2%, 335,485 false positives) the lead is 2.1 and 1.2
  points. Folddisco's default finds more positives in all (1,884 against 1,844); its ranking is what
  keeps them useful, and re-ranked by RMSD it falls to 9.7%.
- **`--sensitive`** adds 11 positives and 440 false positives. **`--flexible`** adds 52 positives and
  51 false positives and is the best row of the table for recall (86.7% pooled) at seven times the
  query time (section 2.8). **`--fast`** gives up 6 points for a third less time. **`--strict`**
  gives up 14 points for 229 fewer false positives.
- The v2.0 rows of the laptop build rank by the laptop build's E-values; the released rows are
  beside them. The counts agree; the percentages differ by up to 0.6 points.

### 2.4 Strata

**(a) Convergent EC numbers** (82 sites, 77 with a positive).

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 77 | 243 | 86.5% | 88.2% | 89.6% | 212 (87.2%) | 220 (90.5%) | 54 | 13 of 82 |
| 3dgrep v2.1 `--sensitive` | 77 | 243 | 86.5% | 88.2% | 89.6% | 212 (87.2%) | 220 (90.5%) | 103 | 20 of 82 |
| 3dgrep v2.1 `--strict` | 77 | 243 | 70.7% | 71.5% | 72.2% | 168 (69.1%) | 172 (70.8%) | 17 | 9 of 82 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 77 | 243 | 87.4% | 89.1% | 90.6% | 215 (88.5%) | 223 (91.8%) | 71 | 17 of 82 |
| 3dgrep v2.1 `--fast` | 77 | 243 | 79.2% | 80.4% | 81.3% | 197 (81.1%) | 203 (83.5%) | 44 | 12 of 82 |
| 3dgrep v2.1 `--fast --sensitive` | 77 | 243 | 79.2% | 80.4% | 81.3% | 197 (81.1%) | 203 (83.5%) | 62 | 17 of 82 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 77 | 243 | 67.3% | 68.4% | 70.1% | 162 (66.7%) | 168 (69.1%) | 372 | 21 of 82 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 77 | 243 | 79.9% | 81.3% | 84.3% | 197 (81.1%) | 207 (85.2%) | 815 | 38 of 82 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 77 | 243 | 79.9% | 81.1% | 83.0% | 197 (81.1%) | 205 (84.4%) | 273 | 33 of 82 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 77 | 243 | 67.3% | 68.4% | 70.1% | 162 (66.7%) | 168 (69.1%) | 372 | 21 of 82 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 77 | 243 | 80.2% | 81.6% | 84.3% | 198 (81.5%) | 207 (85.2%) | 815 | 38 of 82 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 77 | 243 | 74.9% | 76.8% | 79.3% | 187 (77.0%) | 197 (81.1%) | 3130 | 32 of 82 |
| 3dgrep v0.1 (default) | 77 (13 failed) | 243 | 60.0% | 61.2% | 62.7% | 148 (60.9%) | 154 (63.4%) | 385 | 15 of 82 |
| 3dgrep v0.1 `--partial auto` | 77 (13 failed) | 243 | 68.7% | 69.8% | 71.8% | 173 (71.2%) | 180 (74.1%) | 586 | 23 of 82 |
| Folddisco, default | 77 | 243 | 79.7% | 83.8% | 87.3% | 198 (81.5%) | 214 (88.1%) | 37121 | 82 of 82 |
| Folddisco, default, re-ranked by RMSD | 77 | 243 | 8.5% | 19.3% | 87.3% | 16 (6.6%) | 214 (88.1%) | 37121 | 82 of 82 |
| Folddisco `--confident` | 77 | 243 | 77.5% | 78.8% | 79.6% | 193 (79.4%) | 199 (81.9%) | 39 | 18 of 82 |
| Foldseek, default (3Di+AA) | 77 | 243 | 97.8% | 98.2% | 98.7% | 239 (98.4%) | 241 (99.2%) | 14643 | 81 of 82 |

**(b) Hinge enzymes** (26 sites, 25 with a positive).

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 25 | 104 | 74.7% | 75.2% | 75.7% | 80 (76.9%) | 81 (77.9%) | 13 | 3 of 26 |
| 3dgrep v2.1 `--sensitive` | 25 | 104 | 75.0% | 75.5% | 76.0% | 81 (77.9%) | 82 (78.8%) | 23 | 5 of 26 |
| 3dgrep v2.1 `--strict` | 25 | 104 | 59.9% | 60.4% | 60.9% | 63 (60.6%) | 64 (61.5%) | 3 | 2 of 26 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 25 | 104 | 77.0% | 77.5% | 78.0% | 83 (79.8%) | 84 (80.8%) | 13 | 3 of 26 |
| 3dgrep v2.1 `--fast` | 25 | 104 | 52.7% | 52.7% | 52.7% | 52 (50.0%) | 52 (50.0%) | 11 | 3 of 26 |
| 3dgrep v2.1 `--fast --sensitive` | 25 | 104 | 52.7% | 52.7% | 52.7% | 52 (50.0%) | 52 (50.0%) | 16 | 5 of 26 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 25 | 104 | 54.8% | 54.8% | 54.8% | 62 (59.6%) | 62 (59.6%) | 100 | 5 of 26 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 25 | 104 | 66.4% | 66.8% | 68.4% | 77 (74.0%) | 79 (76.0%) | 276 | 13 of 26 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 25 | 104 | 66.4% | 66.4% | 66.4% | 77 (74.0%) | 77 (74.0%) | 104 | 10 of 26 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 25 | 104 | 54.8% | 54.8% | 54.8% | 62 (59.6%) | 62 (59.6%) | 100 | 5 of 26 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 25 | 104 | 67.4% | 67.7% | 68.4% | 78 (75.0%) | 79 (76.0%) | 276 | 13 of 26 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 25 | 104 | 59.5% | 59.9% | 64.5% | 67 (64.4%) | 69 (66.3%) | 1256 | 8 of 26 |
| 3dgrep v0.1 (default) | 25 (8 failed) | 104 | 41.5% | 41.5% | 41.5% | 58 (55.8%) | 58 (55.8%) | 24 | 3 of 26 |
| 3dgrep v0.1 `--partial auto` | 25 (8 failed) | 104 | 46.7% | 49.1% | 50.7% | 66 (63.5%) | 70 (67.3%) | 139 | 6 of 26 |
| Folddisco, default | 25 | 104 | 71.7% | 72.2% | 76.0% | 82 (78.8%) | 87 (83.7%) | 11534 | 26 of 26 |
| Folddisco, default, re-ranked by RMSD | 25 | 104 | 1.0% | 6.7% | 76.0% | 1 (1.0%) | 87 (83.7%) | 11534 | 26 of 26 |
| Folddisco `--confident` | 25 | 104 | 64.1% | 64.1% | 64.1% | 74 (71.2%) | 74 (71.2%) | 32 | 5 of 26 |
| Foldseek, default (3Di+AA) | 25 | 104 | 100.0% | 100.0% | 100.0% | 104 (100.0%) | 104 (100.0%) | 4958 | 26 of 26 |

**(c) Metal sites** (190 sites, 165 with a positive).

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 165 | 571 | 90.5% | 91.6% | 92.6% | 527 (92.3%) | 537 (94.0%) | 146 | 28 of 190 |
| 3dgrep v2.1 `--sensitive` | 165 | 571 | 90.5% | 91.6% | 92.6% | 527 (92.3%) | 537 (94.0%) | 178 | 32 of 190 |
| 3dgrep v2.1 `--strict` | 165 | 571 | 68.3% | 68.7% | 68.9% | 404 (70.8%) | 407 (71.3%) | 20 | 9 of 190 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 165 | 571 | 92.2% | 93.3% | 94.3% | 535 (93.7%) | 545 (95.4%) | 166 | 32 of 190 |
| 3dgrep v2.1 `--fast` | 165 | 571 | 85.3% | 86.3% | 87.2% | 501 (87.7%) | 510 (89.3%) | 132 | 24 of 190 |
| 3dgrep v2.1 `--fast --sensitive` | 165 | 571 | 85.3% | 86.3% | 87.2% | 501 (87.7%) | 510 (89.3%) | 149 | 26 of 190 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 165 | 571 | 67.2% | 67.7% | 68.0% | 399 (69.9%) | 403 (70.6%) | 199 | 13 of 190 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 165 | 571 | 81.5% | 83.1% | 85.3% | 483 (84.6%) | 502 (87.9%) | 729 | 49 of 190 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 165 | 571 | 82.1% | 83.3% | 85.0% | 485 (84.9%) | 500 (87.6%) | 418 | 42 of 190 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 165 | 571 | 67.2% | 67.7% | 68.0% | 399 (69.9%) | 403 (70.6%) | 199 | 13 of 190 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 165 | 571 | 82.4% | 83.7% | 85.3% | 487 (85.3%) | 502 (87.9%) | 729 | 49 of 190 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 165 | 571 | 75.3% | 76.1% | 76.8% | 447 (78.3%) | 454 (79.5%) | 2087 | 38 of 190 |
| 3dgrep v0.1 (default) | 165 (9 failed) | 571 | 66.9% | 67.4% | 67.8% | 398 (69.7%) | 403 (70.6%) | 279 | 13 of 190 |
| 3dgrep v0.1 `--partial auto` | 165 (9 failed) | 571 | 78.3% | 79.8% | 81.3% | 464 (81.3%) | 480 (84.1%) | 573 | 41 of 190 |
| Folddisco, default | 165 | 571 | 84.9% | 85.9% | 87.7% | 496 (86.9%) | 511 (89.5%) | 117758 | 190 of 190 |
| Folddisco, default, re-ranked by RMSD | 165 | 571 | 6.3% | 13.5% | 87.7% | 21 (3.7%) | 511 (89.5%) | 117758 | 190 of 190 |
| Folddisco `--confident` | 165 | 571 | 81.0% | 81.6% | 81.9% | 477 (83.5%) | 482 (84.4%) | 61 | 18 of 190 |
| Foldseek, default (3Di+AA) | 165 | 571 | 99.4% | 99.4% | 99.4% | 567 (99.3%) | 567 (99.3%) | 40576 | 188 of 190 |
| 3dgrep v2.1, metal ions added to the query | 165 | 571 | 83.2% | 84.3% | 85.6% | 493 (86.3%) | 502 (87.9%) | 288 | 43 of 190 |

- On the **hinge** stratum v2.1's default is ahead of Folddisco `--confident` (74.7% against 64.1%)
  and of Folddisco's default (71.7%). `--flexible` adds 3 positives of 104 and no false positive.
  `--fast` is poor here (52.7%): sites that open and close are the ones that lose a pair in stage 1.
- On the **metal** stratum the default reaches 90.5%, against 81.0% (Folddisco `--confident`) and
  84.9% (Folddisco default).
- **Adding the metal ion to the query is a negative result**, as in v2.0: 83.2% against 90.5%, and
  twice the false positives (288 against 146). The ion is one more point that has to be present and
  placed alike in the homologue.

### 2.5 Development and held-out sites; site size

**Development split (189 sites, 162 with a positive, 539 positives).** The constants were set on
these sites.

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 162 | 539 | 88.3% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 84 | 22 of 189 |
| 3dgrep v2.1 `--sensitive` | 162 | 539 | 88.3% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 231 | 51 of 189 |
| 3dgrep v2.1 `--strict` | 162 | 539 | 72.6% | 73.7% | 74.4% | 396 (73.5%) | 404 (75.0%) | 49 | 14 of 189 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 162 | 539 | 89.2% | 90.1% | 91.0% | 486 (90.2%) | 494 (91.7%) | 111 | 28 of 189 |
| 3dgrep v2.1 `--fast` | 162 | 539 | 81.8% | 82.4% | 82.7% | 442 (82.0%) | 447 (82.9%) | 47 | 20 of 189 |
| 3dgrep v2.1 `--fast --sensitive` | 162 | 539 | 81.8% | 82.4% | 82.7% | 442 (82.0%) | 447 (82.9%) | 95 | 36 of 189 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 162 | 539 | 69.0% | 69.9% | 70.8% | 384 (71.2%) | 393 (72.9%) | 719 | 40 of 189 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 162 | 539 | 82.5% | 83.6% | 84.8% | 454 (84.2%) | 465 (86.3%) | 1294 | 84 of 189 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 162 | 539 | 82.5% | 83.5% | 84.5% | 454 (84.2%) | 464 (86.1%) | 435 | 70 of 189 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 162 | 539 | 69.0% | 70.0% | 70.8% | 384 (71.2%) | 393 (72.9%) | 719 | 40 of 189 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 162 | 539 | 82.9% | 83.9% | 84.8% | 455 (84.4%) | 465 (86.3%) | 1294 | 84 of 189 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 162 | 539 | 75.8% | 77.3% | 80.2% | 418 (77.6%) | 436 (80.9%) | 8271 | 69 of 189 |
| 3dgrep v0.1 (default) | 162 (32 failed) | 539 | 59.3% | 60.2% | 61.2% | 328 (60.9%) | 335 (62.2%) | 881 | 25 of 189 |
| 3dgrep v0.1 `--partial auto` | 162 (32 failed) | 539 | 69.9% | 70.9% | 72.0% | 384 (71.2%) | 393 (72.9%) | 1119 | 53 of 189 |
| Folddisco, default | 162 | 539 | 82.0% | 84.3% | 87.0% | 448 (83.1%) | 474 (87.9%) | 88318 | 189 of 189 |
| Folddisco, default, re-ranked by RMSD | 162 | 539 | 10.3% | 19.9% | 87.0% | 42 (7.8%) | 474 (87.9%) | 88318 | 189 of 189 |
| Folddisco `--confident` | 162 | 539 | 77.5% | 78.5% | 79.4% | 422 (78.3%) | 432 (80.1%) | 123 | 39 of 189 |
| Foldseek, default (3Di+AA) | 162 | 539 | 99.0% | 99.2% | 99.4% | 536 (99.4%) | 538 (99.8%) | 42789 | 187 of 189 |

**Held-out split (554 sites, 491 with a positive, 1,647 positives).** Searched once, after the
freeze.

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 491 | 1647 | 81.8% | 82.8% | 83.6% | 1318 (80.0%) | 1356 (82.3%) | 293 | 74 of 554 |
| 3dgrep v2.1 `--sensitive` | 491 | 1647 | 82.3% | 83.4% | 84.2% | 1329 (80.7%) | 1367 (83.0%) | 586 | 148 of 554 |
| 3dgrep v2.1 `--strict` | 491 | 1647 | 68.2% | 68.8% | 69.1% | 1100 (66.8%) | 1122 (68.1%) | 99 | 42 of 554 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 491 | 1647 | 84.1% | 85.3% | 86.1% | 1357 (82.4%) | 1402 (85.1%) | 317 | 83 of 554 |
| 3dgrep v2.1 `--fast` | 491 | 1647 | 76.2% | 77.0% | 77.6% | 1225 (74.4%) | 1255 (76.2%) | 238 | 61 of 554 |
| 3dgrep v2.1 `--fast --sensitive` | 491 | 1647 | 76.4% | 77.2% | 77.8% | 1229 (74.6%) | 1259 (76.4%) | 362 | 104 of 554 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 491 | 1647 | 64.9% | 65.7% | 66.3% | 1045 (63.4%) | 1075 (65.3%) | 1713 | 137 of 554 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 491 | 1647 | 77.2% | 78.9% | 80.6% | 1247 (75.7%) | 1311 (79.6%) | 4015 | 271 of 554 |
| 3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1` [laptop build of v2.0] | 491 | 1647 | 77.2% | 78.5% | 79.8% | 1247 (75.7%) | 1299 (78.9%) | 1616 | 210 of 554 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 491 | 1647 | 64.9% | 65.7% | 66.3% | 1046 (63.5%) | 1075 (65.3%) | 1713 | 137 of 554 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 491 | 1647 | 77.8% | 79.2% | 80.6% | 1256 (76.3%) | 1311 (79.6%) | 4015 | 271 of 554 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 491 | 1647 | 72.1% | 73.5% | 75.1% | 1174 (71.3%) | 1238 (75.2%) | 21374 | 209 of 554 |
| 3dgrep v0.1 (default) | 491 (115 failed) | 1647 | 52.4% | 52.9% | 53.5% | 864 (52.5%) | 886 (53.8%) | 1694 | 88 of 554 |
| 3dgrep v0.1 `--partial auto` | 491 (115 failed) | 1647 | 60.7% | 61.8% | 63.1% | 1002 (60.8%) | 1048 (63.6%) | 2791 | 161 of 554 |
| Folddisco, default | 491 | 1647 | 81.1% | 82.9% | 85.6% | 1326 (80.5%) | 1410 (85.6%) | 247167 | 554 of 554 |
| Folddisco, default, re-ranked by RMSD | 491 | 1647 | 9.5% | 19.8% | 85.6% | 140 (8.5%) | 1410 (85.6%) | 247167 | 554 of 554 |
| Folddisco `--confident` | 491 | 1647 | 74.8% | 75.5% | 76.1% | 1220 (74.1%) | 1245 (75.6%) | 345 | 104 of 554 |
| Foldseek, default (3Di+AA) | 491 | 1647 | 98.7% | 98.9% | 99.0% | 1625 (98.7%) | 1636 (99.3%) | 120477 | 548 of 554 |

- **The task's bar is passed on both splits.** Development: 88.3% / 89.3% / 84 false positives
  against Folddisco `--confident`'s 77.5% / 78.5% / 123. Held-out: 81.8% / 82.8% / 293 against
  74.8% / 75.5% / 345.
- **The drop from development to held-out is 6.5 points for v2.1**, 2.7 for Folddisco `--confident`,
  0.9 for Folddisco's default, 4.1 for v2.0's rigid search and 6.9 for v0.1. Part of it is how hard
  the held-out sites are (every 3dgrep version drops), part is that v2.1's constants were chosen on
  the development sites. The margin over Folddisco `--confident` shrinks from 10.8 to 7.0 points; the
  margin over Folddisco's default shrinks from 6.3 to 0.7. The held-out figures are the honest ones.
- False positives per site are about the same on both splits (0.44 and 0.53).

**By the number of residues in the site (all sites).**

| Method | 3 residues: sens. to 1st FP | found | FP | 4 residues: sens. to 1st FP | found | FP | 5 residues: sens. to 1st FP | found | FP | 6 or more residues: sens. to 1st FP | found | FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 73.9% | 405 of 549 | 104 | 82.8% | 420 of 486 | 186 | 87.4% | 434 of 493 | 46 | 87.8% | 585 of 658 | 41 |
| 3dgrep v2.1 `--sensitive` | 75.2% | 412 of 549 | 485 | 83.0% | 421 of 486 | 220 | 87.6% | 436 of 493 | 67 | 87.9% | 586 of 658 | 45 |
| 3dgrep v2.1 `--strict` | 73.9% | 405 of 549 | 104 | 76.3% | 375 of 486 | 29 | 69.6% | 343 of 493 | 8 | 61.3% | 403 of 658 | 7 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 76.8% | 426 of 549 | 122 | 83.0% | 421 of 486 | 201 | 90.9% | 454 of 493 | 59 | 89.6% | 595 of 658 | 46 |
| 3dgrep v2.1 `--fast` | 66.6% | 359 of 549 | 48 | 81.0% | 409 of 486 | 161 | 78.2% | 383 of 493 | 40 | 82.4% | 551 of 658 | 36 |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 69.0% | 391 of 549 | 2378 | 69.6% | 345 of 486 | 40 | 66.2% | 329 of 493 | 7 | 61.2% | 403 of 658 | 7 |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 69.0% | 391 of 549 | 2378 | 82.6% | 437 of 486 | 2856 | 84.0% | 423 of 493 | 53 | 78.9% | 525 of 658 | 22 |
| 3dgrep v0.1 (default) | 36.3% | 232 of 549 | 2520 | 53.9% | 267 of 486 | 43 | 62.4% | 318 of 493 | 5 | 61.5% | 404 of 658 | 7 |
| Folddisco, default | 74.5% | 448 of 549 | 20504 | 84.5% | 440 of 486 | 50207 | 88.3% | 448 of 493 | 60549 | 79.8% | 548 of 658 | 204225 |
| Folddisco `--confident` | 73.0% | 404 of 549 | 378 | 73.5% | 361 of 486 | 20 | 81.5% | 407 of 493 | 44 | 74.9% | 505 of 658 | 26 |
| Foldseek, default (3Di+AA) | 96.7% | 545 of 549 | 36453 | 98.7% | 480 of 486 | 37086 | 99.2% | 491 of 493 | 30988 | 100.0% | 658 of 658 | 58739 |

Sites: 170 of 3 residues, 175 of 4 residues, 142 of 5 residues, 256 of 6 or more residues.

- **Three residues** remain the weak point: 73.9%, level with Folddisco's default (74.5%) and with
  Folddisco `--confident` (73.0%). The false positives, 2,378 in v2.0, are 104: that is the default
  E-value cut. `--sensitive` buys 7 positives for 381 false positives here.
- **Four residues**: 82.8% with 186 false positives, against 69.6% and 40 for v2.0's rigid search and
  82.6% and 2,856 for v2.0's `--partial auto`. Allowing three of four only at E ≤ 0.1 is what keeps
  the sensitivity of the partial search and removes fifteen in sixteen of its false positives. Folddisco
  `--confident` has 20 false positives here and 73.5%.
- **Five and more**: 87.4% and 87.8%, where the rigid v2.0 search had 66.2% and 61.2%; 87 false
  positives in all. Folddisco's default is at 88.3% for five residues and 79.8% for six or more.

### 2.6 Ablations of v2.1

Each row changes one thing in the default. Development split, held-out split, all sites.

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 162 | 539 | 88.3% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 84 | 22 of 189 |
| 3dgrep v2.1 `--max-evalue inf` | 162 | 539 | 88.3% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 4339 | 109 of 189 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 162 | 539 | 88.3% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 84 | 22 of 189 |
| 3dgrep v2.1 `--sort rmsd` | 162 | 539 | 88.2% | 89.3% | 90.1% | 480 (89.1%) | 488 (90.5%) | 84 | 22 of 189 |
| 3dgrep v2.1 `--calibrate mirror` | 162 | 539 | 88.3% | 89.5% | 90.3% | 480 (89.1%) | 489 (90.7%) | 107 | 46 of 189 |
| 3dgrep v2.1 `--strict` | 162 | 539 | 72.6% | 73.7% | 74.4% | 396 (73.5%) | 404 (75.0%) | 49 | 14 of 189 |
| 3dgrep v2.1 `--fast` | 162 | 539 | 81.8% | 82.4% | 82.7% | 442 (82.0%) | 447 (82.9%) | 47 | 20 of 189 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 162 | 539 | 89.2% | 90.1% | 91.0% | 486 (90.2%) | 494 (91.7%) | 111 | 28 of 189 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 491 | 1647 | 81.8% | 82.8% | 83.6% | 1318 (80.0%) | 1356 (82.3%) | 293 | 74 of 554 |
| 3dgrep v2.1 `--max-evalue inf` | 491 | 1647 | 82.4% | 83.5% | 84.6% | 1330 (80.8%) | 1383 (84.0%) | 11573 | 324 of 554 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 491 | 1647 | 81.5% | 82.6% | 83.4% | 1317 (80.0%) | 1355 (82.3%) | 296 | 75 of 554 |
| 3dgrep v2.1 `--sort rmsd` | 491 | 1647 | 81.9% | 82.9% | 83.7% | 1320 (80.1%) | 1357 (82.4%) | 292 | 73 of 554 |
| 3dgrep v2.1 `--calibrate mirror` | 491 | 1647 | 82.6% | 83.7% | 84.5% | 1333 (80.9%) | 1371 (83.2%) | 432 | 152 of 554 |
| 3dgrep v2.1 `--strict` | 491 | 1647 | 68.2% | 68.8% | 69.1% | 1100 (66.8%) | 1122 (68.1%) | 99 | 42 of 554 |
| 3dgrep v2.1 `--fast` | 491 | 1647 | 76.2% | 77.0% | 77.6% | 1225 (74.4%) | 1255 (76.2%) | 238 | 61 of 554 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 491 | 1647 | 84.1% | 85.3% | 86.1% | 1357 (82.4%) | 1402 (85.1%) | 317 | 83 of 554 |

| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 653 | 2186 | 83.4% | 84.4% | 85.2% | 1798 (82.3%) | 1844 (84.4%) | 377 | 96 of 743 |
| 3dgrep v2.1 `--max-evalue inf` | 653 | 2186 | 83.8% | 84.9% | 85.9% | 1810 (82.8%) | 1871 (85.6%) | 15912 | 433 of 743 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 653 | 2186 | 83.2% | 84.3% | 85.1% | 1797 (82.2%) | 1843 (84.3%) | 380 | 97 of 743 |
| 3dgrep v2.1 `--sort rmsd` | 653 | 2186 | 83.5% | 84.5% | 85.2% | 1800 (82.3%) | 1845 (84.4%) | 376 | 95 of 743 |
| 3dgrep v2.1 `--calibrate mirror` | 653 | 2186 | 84.0% | 85.2% | 85.9% | 1813 (82.9%) | 1860 (85.1%) | 539 | 198 of 743 |
| 3dgrep v2.1 `--strict` | 653 | 2186 | 69.3% | 70.0% | 70.4% | 1496 (68.4%) | 1526 (69.8%) | 148 | 56 of 743 |
| 3dgrep v2.1 `--fast` | 653 | 2186 | 77.6% | 78.3% | 78.9% | 1667 (76.3%) | 1702 (77.9%) | 285 | 81 of 743 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 653 | 2186 | 85.4% | 86.5% | 87.3% | 1843 (84.3%) | 1896 (86.7%) | 428 | 111 of 743 |

- **The E-value cut is what the precision rests on.** Without it (`--max-evalue inf`) 27 more
  positives are found over all sites and 15,535 more false positives; sensitivity to the first false
  positive moves by 0.4 points, so the ranking is the same and the cut removes the tail.
- **Ranking by E-value or by RMSD: neutral** (83.4% against 83.5%), as in v2.0. The E-value earns its
  place as a cut-off and as a statement of significance, not as a better order.
- **Conservative stand-ins (`--knobs swap_reach=1.1`): neutral to slightly negative** (one positive
  fewer and three false positives more over all sites; no change at all on the development split). It
  is off by default.
- **`--calibrate mirror`: slightly better ranking, more false positives, twice the work.** +0.6
  points of sensitivity and +16 positives over all sites for 162 more false positives and a second
  search. The fixed scale stays the default.
- **`--flexible` (two-lobe fits only)**: +2.0 points and +52 positives for 51 more false positives.
  v2.0's `--flexible` also made tethered fits (a core plus one residue) and brought 29,645 false
  positives; that part is retired and stays documented as a negative result (section 7).

### 2.7 Convergent evolution: the same EC number in another fold

82 sites share a four-digit EC number with an entry of another fold; 421 structures of those other
folds are in the corpus. They are neutral in the tables above. Here they are the question: does a
search for one fold's catalytic residues find the site of an unrelated fold that does the same
chemistry? A hit is *on the annotated site* when it lands on the residues M-CSA annotates there.

| Method | Sites | Other-fold structures of the same EC number | Hit | Hit on the annotated site | Sites with an on-site hit |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 82 | 421 | 9 | 8 | 3 |
| 3dgrep v2.1 `--sensitive` | 82 | 421 | 11 | 8 | 3 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 82 | 421 | 9 | 8 | 3 |
| 3dgrep v2.1 `--fast` | 82 | 421 | 4 | 3 | 2 |
| 3dgrep v2.1 `--max-evalue inf` | 82 | 421 | 14 | 8 | 3 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 82 | 421 | 9 | 8 | 3 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 82 | 421 | 2 | 0 | 0 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 82 | 421 | 7 | 0 | 0 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 82 | 421 | 13 | 8 | 3 |
| 3dgrep v0.1 (default) | 82 | 421 | 3 | 0 | 0 |
| 3dgrep v0.1 `--partial auto` | 82 | 421 | 13 | 8 | 3 |
| Folddisco, default | 82 | 421 | 83 | 18 | 6 |
| Folddisco `--confident` | 82 | 421 | 4 | 4 | 1 |
| Foldseek, default (3Di+AA) | 82 | 421 | 37 | 0 | 0 |

New in this report, the 421 structures are split by whether a residue-level match is chemically
possible at all: **2.7a**, the other entry's annotated site holds three or more residues of the
query's amino-acid types (122 structures); **2.7b**, it holds fewer, i.e. the same reaction with
different catalytic residues (299 structures). The split uses M-CSA annotations only and is computed
for every tool alike.

| Method | 2.7a structures | hit | on the annotated site | sites with an on-site hit | 2.7b structures | hit | on the annotated site | sites with an on-site hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 122 | 9 | 8 | 3 | 299 | 0 | 0 | 0 |
| 3dgrep v2.1 `--sensitive` | 122 | 10 | 8 | 3 | 299 | 1 | 0 | 0 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 122 | 9 | 8 | 3 | 299 | 0 | 0 | 0 |
| 3dgrep v2.1 `--fast` | 122 | 4 | 3 | 2 | 299 | 0 | 0 | 0 |
| 3dgrep v2.1 `--max-evalue inf` | 122 | 10 | 8 | 3 | 299 | 4 | 0 | 0 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 122 | 9 | 8 | 3 | 299 | 0 | 0 | 0 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 122 | 0 | 0 | 0 | 299 | 2 | 0 | 0 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 122 | 0 | 0 | 0 | 299 | 7 | 0 | 0 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 122 | 9 | 8 | 3 | 299 | 4 | 0 | 0 |
| 3dgrep v0.1 (default) | 122 | 0 | 0 | 0 | 299 | 3 | 0 | 0 |
| 3dgrep v0.1 `--partial auto` | 122 | 9 | 8 | 3 | 299 | 4 | 0 | 0 |
| Folddisco, default | 122 | 40 | 16 | 5 | 299 | 43 | 2 | 1 |
| Folddisco `--confident` | 122 | 4 | 4 | 1 | 299 | 0 | 0 | 0 |
| Foldseek, default (3Di+AA) | 122 | 12 | 0 | 0 | 299 | 25 | 0 | 0 |

Sites with other-fold structures of their EC number: 82; 32 have a 2.7a structure, 56 a 2.7b structure.

Development split:

| Method | 2.7a structures | hit | on the annotated site | sites with an on-site hit | 2.7b structures | hit | on the annotated site | sites with an on-site hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.1 `--sensitive` | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.1 `--fast` | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.1 `--max-evalue inf` | 30 | 0 | 0 | 0 | 77 | 1 | 0 | 0 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 30 | 0 | 0 | 0 | 77 | 4 | 0 | 0 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| 3dgrep v0.1 (default) | 30 | 0 | 0 | 0 | 77 | 1 | 0 | 0 |
| 3dgrep v0.1 `--partial auto` | 30 | 0 | 0 | 0 | 77 | 1 | 0 | 0 |
| Folddisco, default | 30 | 7 | 0 | 0 | 77 | 13 | 0 | 0 |
| Folddisco `--confident` | 30 | 0 | 0 | 0 | 77 | 0 | 0 | 0 |
| Foldseek, default (3Di+AA) | 30 | 0 | 0 | 0 | 77 | 4 | 0 | 0 |

Sites with other-fold structures of their EC number: 23; 9 have a 2.7a structure, 16 a 2.7b structure.

Held-out split:

| Method | 2.7a structures | hit | on the annotated site | sites with an on-site hit | 2.7b structures | hit | on the annotated site | sites with an on-site hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 92 | 9 | 8 | 3 | 222 | 0 | 0 | 0 |
| 3dgrep v2.1 `--sensitive` | 92 | 10 | 8 | 3 | 222 | 1 | 0 | 0 |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 92 | 9 | 8 | 3 | 222 | 0 | 0 | 0 |
| 3dgrep v2.1 `--fast` | 92 | 4 | 3 | 2 | 222 | 0 | 0 | 0 |
| 3dgrep v2.1 `--max-evalue inf` | 92 | 10 | 8 | 3 | 222 | 3 | 0 | 0 |
| 3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`) | 92 | 9 | 8 | 3 | 222 | 0 | 0 | 0 |
| 3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [as released, delta run] | 92 | 0 | 0 | 0 | 222 | 2 | 0 | 0 |
| 3dgrep v2.0 `--flexible` (tethered + two-lobe) [as released, delta run] | 92 | 0 | 0 | 0 | 222 | 3 | 0 | 0 |
| 3dgrep v2.0 `--partial auto` [as released, delta run] | 92 | 9 | 8 | 3 | 222 | 4 | 0 | 0 |
| 3dgrep v0.1 (default) | 92 | 0 | 0 | 0 | 222 | 2 | 0 | 0 |
| 3dgrep v0.1 `--partial auto` | 92 | 9 | 8 | 3 | 222 | 3 | 0 | 0 |
| Folddisco, default | 92 | 33 | 16 | 5 | 222 | 30 | 2 | 1 |
| Folddisco `--confident` | 92 | 4 | 4 | 1 | 222 | 0 | 0 | 0 |
| Foldseek, default (3Di+AA) | 92 | 12 | 0 | 0 | 222 | 21 | 0 | 0 |

Sites with other-fold structures of their EC number: 59; 23 have a 2.7a structure, 40 a 2.7b structure.

- **Every on-site hit but two is in 2.7a.** Where the catalytic residues differ (2.7b), no
  residue-level search finds the site: Folddisco's default has 2 on-site hits in 299 structures, at
  one site, and no other tool has any. The stratification says what the task expected it to say: cross-fold recovery by
  matching residues is possible only where the residues are shared, and 71% of the same-EC other-fold
  structures are not such cases.
- **In 2.7a v2.1's default finds 8 on-site hits at 3 sites**, the same 8 that v2.0 and v0.1 found only
  with `--partial auto`, with one off-site hit. Folddisco's default finds 16 at 5 sites, with 24
  off-site hits; Folddisco `--confident` 4 at 1 site. Foldseek has 12 hits, none on the site.
- **The development split holds no on-site hit for any tool.** So nothing about cross-fold recovery
  could be tuned or checked on development data, and the tip-dominated acceptance test the task
  proposed (tips within 0.85 Å while CA diverges to 2.0–2.2 Å) was **not implemented**: there was no
  development signal to validate it on, and validating it on the held-out hits would have broken the
  split. All 8 hits are held-out.
- 8 hits at 3 sites is a small number. It shows the default no longer misses what partial matching
  could reach; it is not evidence that 3dgrep finds convergent sites in general.

### 2.8 Query time

| Method | Sites searched | Median | p95 | Mean | Peak RSS (largest) |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (default) | 743 | 30 ms | 72 ms | 35 ms | 79 MiB |
| 3dgrep v2.1 `--fast` | 743 | 20 ms | 53 ms | 24 ms | 77 MiB |
| 3dgrep v2.1 `--sensitive` | 743 | 30 ms | 74 ms | 35 ms | 78 MiB |
| 3dgrep v2.1 `--strict` | 743 | 19 ms | 38 ms | 21 ms | 75 MiB |
| 3dgrep v2.1 `--flexible` (two-lobe only) | 743 | 221 ms | 1088 ms | 351 ms | 80 MiB |
| 3dgrep v2.0, rigid (default) [laptop build of v2.0] | 743 | 193 ms | 1060 ms | 327 ms | 60 MiB |
| 3dgrep v2.0 `--partial auto` [laptop build of v2.0] | 743 | 521 ms | 2153 ms | 722 ms | 63 MiB |
| 3dgrep v0.1 (default) | 596 | 51 ms | 233 ms | 78 ms | 70 MiB |
| 3dgrep v0.1 `--partial auto` | 596 | 59 ms | 344 ms | 105 ms | 70 MiB |
| Folddisco, default | 743 | 599 ms | 1897 ms | 755 ms | 1368 MiB |
| Folddisco `--confident` | 743 | 625 ms | 1983 ms | 793 ms | 1383 MiB |
| Foldseek, one run for 739 query structures | 739 | 46.3 s in all | | | 1136 MiB |

Sites whose counts differ between the counting pass and the timing pass: 0

One process per query, wall time of the whole command including start-up and reading the index, 12
threads, started at a load average of 8.15 (1 min), on mains power. Each tool's 743 queries ran in a
block, one tool after another.

- **v2.1's default: 30 ms at the median, 72 ms at the 95th percentile.** v2.0's rigid default takes
  193 ms and 1,060 ms on the same machine in the same pass: 6 times at the median and 15 times at the
  tail. Three things changed: stage 2 runs on all threads, in batches of 24 structures; the mirror
  image is no longer searched by default; and a scalar check of the three distances of a seed triangle
  comes before the superposition.
- **Against v0.1** (51 ms on the 596 sites it can search) v2.1 is now the faster, on all 743.
- **Folddisco: 599 ms** at the median (625 ms with `--confident`), with 1.4 GiB of memory against
  79 MiB. Twenty times v2.1's median on this corpus.
- **`--flexible` costs seven times the default** (221 ms, 1,088 ms at the 95th percentile).
- **Threads**, on the development split during tuning (typed from the development runs): 169 ms at
  the median with 1 thread, 59 ms with 4, 41 ms with 8, with identical counts.
- **Stage-1 selectivity** is the aim that was not met; section 7 has the table.

## 3. Mirror-decoy E-value calibration

### 3.1 What is being checked

Every hit carries an E-value: the number of matches at least this good that the index is expected to
give by chance,

`E = structures × tries × P(ν/2, m r² / 2σ²)`

where `P` is the regularized lower incomplete gamma function (pure Blood, `src/core/stats.blood`),
`r` the fit statistic, `m` its effective number of points (`POINT_SHARE` 0.72 of the superposed
points), `ν = max(1, 3m − 6 − ν_hinge)` its degrees of freedom (`ν_hinge` is 6 for a two-lobe fit),
and `tries` the number of ways the matched residues could be picked in a structure of that size and
composition (read from the index's background block). The form is v2.0's. Three things differ:

- **`r` is the capped statistic.** A tip further than 1.5 Å from where the query puts it counts as
  1.5 Å (`DEFAULT_TIP_CAP`), so a side chain in another rotamer costs a match a bounded amount. This
  capped RMSD (`fit_rmsd` in the JSON) is what `--max-rmsd`, the ranking and the E-value use. **The
  reported `rmsd` is the plain, uncapped RMSD over CA, CB and tip**, and `cacb_rmsd` the plain RMSD
  over CA and CB, so no reported RMSD is smaller than the physical one.
- **σ is fixed by default** (`DEFAULT_SIGMA0` = 2.0 Å, chosen for the capped statistic). The fit to
  the query's own mirror image is kept as `--calibrate mirror`.
- **`tries` still assumes an isotropic background.** The pair-rarity (IDF) replacement the task asked
  for was built and tested on the development split and made things worse at every weight; it is in
  the engine as a knob that is off (section 7).

The check is the mirror image. Reflect the query (`x → −x`) and search for it with the same options
in the same index (`--mirror`). Proteins are made of L-amino acids and the pair key's dihedral field
changes sign under reflection, so a structure that matches the reflected site does so by chance. If
the E-values are right, matches with `E ≤ x` turn up about `x` times per search. A reflected site is
not always a decoy (three residues nearly in a plane are close to their own mirror image and are
found in their own homologues), so the rows used for the check count *unrelated structures* only: not
a positive and not neutral for the site. With a fixed scale there is nothing fitted on the decoys, so
the cross-fitting of v2.0's report is not needed.

### 3.2 How the constants were set (development sites only)

On the mirror images of the 189 development sites, before any held-out mirror search. As in v2.0,
only small sites have chance matches in a corpus of this size, so the 42 three-residue development
sites carry the decision.

- `DEFAULT_TIP_CAP` 1.5 Å and `DEFAULT_SIGMA0` 2.0 Å were set together. Capping the tips makes the
  statistic of a true match smaller and leaves a chance match about where it was, so the scale that
  was right for the uncapped statistic (2.5 Å in v2.0) is too generous for the capped one. With the
  pair kept, three-residue development decoys come 0.048 and 1.071 times a search at E ≤ 0.1 and
  E ≤ 1, for a prediction of 0.1 and 1 (first table of section 3.3).
- `POINT_SHARE` stays 0.72.
- `DEFAULT_MAX_EVALUE` = 1 and `DEFAULT_FOUR_EVALUE` = 0.1 were chosen on the development positives
  and false positives (section 7 has the steps), not on the decoys.

One wart is left in the frozen source: the comment above `DEFAULT_SIGMA0` in `src/core/search.blood`
still carries v2.0's sentence about 2.5 Å. The constant is 2.0; the comment is wrong and could not be
corrected after the freeze.

### 3.3 Result

Mean number of mirror-image matches per search. *default* is what a user gets (cut at E ≤ 1, so its
E ≤ 10 column repeats E ≤ 1); `--max-evalue inf` shows the whole scale. The full tables, with
`--fast`, `--strict` and `--max-rmsd 3.0`, are in the appendix.

**Development split (189 sites).**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 189 | 0.011 | 0.111 | 0.471 | 0.471 |
| default, unrelated structures | all sizes | 189 | 0.000 | 0.021 | 0.270 | 0.270 |
| default, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.071 | 1.071 |
| default, unrelated structures | 4 residues | 41 | 0.000 | 0.049 | 0.073 | 0.073 |
| default, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.079 | 0.079 |
| default, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 189 | 0.011 | 0.111 | 0.471 | 1.524 |
| `--max-evalue inf`, unrelated structures | all sizes | 189 | 0.000 | 0.021 | 0.270 | 1.048 |
| `--max-evalue inf`, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.071 | 4.381 |
| `--max-evalue inf`, unrelated structures | 4 residues | 41 | 0.000 | 0.049 | 0.073 | 0.073 |
| `--max-evalue inf`, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.079 | 0.289 |
| `--max-evalue inf`, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |

**Held-out split (554 sites).**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 554 | 0.009 | 0.076 | 0.255 | 0.255 |
| default, unrelated structures | all sizes | 554 | 0.002 | 0.022 | 0.094 | 0.094 |
| default, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 0.195 |
| default, unrelated structures | 4 residues | 134 | 0.000 | 0.060 | 0.194 | 0.194 |
| default, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.010 | 0.010 |
| default, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 554 | 0.009 | 0.076 | 0.255 | 0.957 |
| `--max-evalue inf`, unrelated structures | all sizes | 554 | 0.002 | 0.022 | 0.094 | 0.491 |
| `--max-evalue inf`, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 1.609 |
| `--max-evalue inf`, unrelated structures | 4 residues | 134 | 0.000 | 0.060 | 0.194 | 0.358 |
| `--max-evalue inf`, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.010 | 0.173 |
| `--max-evalue inf`, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |

**All 743 sites.**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 743 | 0.009 | 0.085 | 0.310 | 0.310 |
| default, unrelated structures | all sizes | 743 | 0.001 | 0.022 | 0.139 | 0.139 |
| default, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.412 | 0.412 |
| default, unrelated structures | 4 residues | 175 | 0.000 | 0.057 | 0.166 | 0.166 |
| default, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.028 | 0.028 |
| default, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 743 | 0.009 | 0.085 | 0.310 | 1.101 |
| `--max-evalue inf`, unrelated structures | all sizes | 743 | 0.001 | 0.022 | 0.139 | 0.633 |
| `--max-evalue inf`, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.412 | 2.294 |
| `--max-evalue inf`, unrelated structures | 4 residues | 175 | 0.000 | 0.057 | 0.166 | 0.291 |
| `--max-evalue inf`, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.028 | 0.204 |
| `--max-evalue inf`, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |

- **On unrelated structures the E-value is never optimistic by more than the noise, on either
  split.** All sites: 0.001, 0.022, 0.139 and 0.633 chance matches per search at E ≤ 0.01, 0.1, 1 and
  10. That is cautious by a factor of 4 to 16: a match reported at E ≤ 1 turns up by chance about
  once in seven searches, not once a search.
- **Three-residue sites are where it is tight.** Development: 0.048 and 1.071 at E ≤ 0.1 and 1, on
  the prediction (they were fitted there). Held-out: 0.031 and 0.195, cautious by a factor of 3 to 5,
  and 0.008 at E ≤ 0.01 (one match in 128 searches; the prediction is 0.01). v2.0's default, the
  per-query fitted scale, gave three-residue held-out decoys ten times too often at E ≤ 0.01; the
  fixed scale does not.
- **The development and held-out three-residue figures differ by a factor of five at E ≤ 1** (1.071
  against 0.195). The 42 development sites happen to hold a few sites with many decoys; with samples
  of this size the E-value of a three-residue match is good to within a factor of about five, and no
  better.
- **Counting every structure, not only unrelated ones**, the default gives 0.009, 0.085 and 0.310
  matches per search over all sites. The excess over the unrelated rows is the self-mirror effect of
  section 3.1, not chance.
- **A default search returns 0.14 chance matches on unrelated structures per query** in a corpus of
  2,527 structures (0.27 on the development split, 0.09 on the held-out).

### 3.4 What this table cannot show

- **Four residues: few decoys.** 0.057, 0.166 and 0.291 per search at E ≤ 0.1, 1 and 10 over 175
  sites, below the prediction throughout; the estimate rests on a few dozen matches.
- **Five residues: almost none; six or more: none at all** at the default `--max-rmsd`. Zero observed
  against a small prediction is consistent and proves nothing: the E-values of larger sites are an
  extrapolation of the model, not a measurement. At `--max-rmsd 3.0` six-or-more-residue sites give
  0.008 per search at E ≤ 10 (appendix).
- **A corpus of 2,527 structures.** In a proteome the number of tries grows and the same E-value
  corresponds to a tighter fit. Section 4.6 is the check at 20,000 proteins; it uses UniProt
  annotations, not mirror images, and it shows what the mirror images cannot: matches that are not
  chance and are still judged false.
- **Being cautious is not free.** An E-value that overstates chance by a factor of seven at E ≤ 1
  cuts real matches at the default threshold. `--max-evalue inf` finds 27 more positives over all
  sites (section 2.6), which bounds what this costs on M-CSA.

## 4. The human proteome, every window of every protein

### 4.1 What was searched and how it was judged

AlphaFold's models of the human reference proteome `UP000005640` (version 6 of the models), read
from the proteome archive for the first window of each protein and fetched one by one for the later
windows of the proteins longer than 2,700 residues, which AlphaFold models as overlapping windows of
1,400 residues (`-F1`, `-F2`, …): 20,550 first windows, 23,586 windows in all. As in v2.0, two indexes
are built: "F1", the first window of every protein, which is what v0.1, Folddisco and Foldseek are
given too, and "F1..Fn", every window, each cut to its core interval of 200 residues plus the residues
within 18 Å of it and renumbered to the protein's own numbering, so that a hit is reported under the
protein's accession with the residue numbers of the whole protein.

The templates, what each is judged against, and the kinase screen are those of the v0.1 study
(`bench/archive_v01/HUMAN_PROTEOME.md`), unchanged. A positive is a reviewed human protein of the
template's Pfam family that has an active-site annotation in UniProt (for the zinc finger, a C2H2
zinc-finger annotation); the family's other members are neutral; every other reviewed protein hit is
a false positive. Three of the fifteen templates are generic motifs (the serine triad and two zinc
fingers), six are sites of families the v0.1 study developed on and six of families it held out; the
tables mark which. Nothing in v2.1 was tuned on this proteome: the development-family template 1BZC
was looked at during development (section 4.5), and no constant was changed for it.

### 4.2 The index

Models: 20,550 first windows, 23,586 windows in all. Builds at 12 threads, load average 2.91 at the start, Now drawing from 'AC Power'.

| Index | Models | Size | KiB / model | Build time | Peak RSS |
|---|---:|---:|---:|---:|---:|
| 3dgrep v2.1 (`3DGIDX06`), F1 | 20,550 | 492.4 MiB | 24.5 | 16.5 s (median of 3: 17.7, 16.5, 16.0) | 2148 MiB |
| 3dgrep v2.1 (`3DGIDX06`), F1..Fn | 23,586 | 551.7 MiB | 24.0 | 19.3 s (median of 3: 19.6, 19.3, 19.0) | 2314 MiB |
| 3dgrep v2.0 (`3DGIDX05`), F1 [laptop build of v2.0] | 20,550 | 492.1 MiB | 24.5 | 15.2 s (median of 3: 15.3, 15.2, 15.0) | 2681 MiB |
| 3dgrep v2.0 (`3DGIDX05`), F1..Fn [laptop build of v2.0] | 23,586 | 551.3 MiB | 23.9 | 18.0 s (median of 3: 18.6, 18.0, 17.8) | 2876 MiB |
| 3dgrep v0.1 (`3DGIDX04`), F1 | 20,550 | 2379.2 MiB | 118.6 | 41.0 s | 2860 MiB |
| Foldseek database, F1 | 20,550 | 86.8 MiB | 4.3 | 8.3 s | 346 MiB |
| Folddisco, F1 (built for the v0.1 study on this laptop, not built again) | 20,550 | 1141.9 MiB | 56.9 | 86.2 s | 13393 MiB |

The v2.1 indexer reports 10,858,487 residues and 235,664,785 residue pairs for F1, and 12,137,923
residues and 264,007,929 pairs for F1..Fn.

- **Size: 24.5 KiB a model, as v2.0** (492.4 MiB against 492.1 MiB). The task asked for a 20 Å pair
  reach inside 30 KiB a model; the 20 Å window was not adopted (section 7), so the size did not move.
- **Build time: not faster than v2.0** (16.5 s against 15.2 s for F1, 19.3 s against 18.0 s for
  F1..Fn, medians of three builds each, started at a load average of 2.91).
- **Build memory: 2.1 GiB against 2.6 GiB** for v2.0, 2.8 GiB for v0.1 and 13.1 GiB for Folddisco
  (2,148, 2,681, 2,860 and 13,393 MiB). The v2.1 build writes each structure's record to the file as
  its batch is hashed; whether the saving holds at 550,000 models, where v2.0 peaked at 10.3 GiB, is
  exactly what section 6 would measure and has not.
- Folddisco's index was built on this laptop for the v0.1 study and was not built again; its build
  time and memory are that study's.

### 4.3 Query time

| Search | Process p50 | Process p95 | Search alone p50 | Search alone p95 | Peak RSS |
|---|---:|---:|---:|---:|---:|
| v2.1, F1, default | 63.5 ms | 176.4 ms | 56.9 ms | 155.8 ms | 227 MiB |
| v2.1, F1, `--fast` | 23.7 ms | 167.5 ms | 17.2 ms | 147.1 ms | 84 MiB |
| v2.1, F1, `--sensitive` | 63.9 ms | 196.2 ms | 57.3 ms | 168.2 ms | 228 MiB |
| v2.1, F1, `--strict` | 30.5 ms | 132.2 ms | 24.1 ms | 105.0 ms | 142 MiB |
| v2.1, F1, `--flexible` | 382.9 ms | 1713.1 ms | 376.4 ms | 1706.7 ms | 237 MiB |
| v2.1, F1..Fn, default | 70.7 ms | 189.4 ms | 63.6 ms | 164.0 ms | 251 MiB |
| v2.1, F1..Fn, `--flexible` | 433.4 ms | 1924.0 ms | 426.9 ms | 1917.5 ms | 257 MiB |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 491.6 ms | 1639.5 ms | 485.0 ms | 1629.6 ms | 166 MiB |
| v2.0, F1, `--calibrate fixed` (no mirror-image search) [laptop build of v2.0] | 252.9 ms | 950.6 ms | 247.0 ms | 934.1 ms | 145 MiB |
| v2.0, F1, `--flexible` [laptop build of v2.0] | 1686.4 ms | 6761.2 ms | 1681.2 ms | 6755.9 ms | 215 MiB |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 485.8 ms | 1664.8 ms | 480.3 ms | 1659.8 ms | 179 MiB |
| v0.1, F1 (default) | 171.8 ms | 582.6 ms | 166.1 ms | 577.7 ms | 207 MiB |
| Folddisco, F1, default | 1153.6 ms | 4212.6 ms | – | – | 1006 MiB |
| Foldseek, F1, whole structure | 897.4 ms | 989.9 ms | – | – | 944 MiB |

Median of five warm runs per template, percentiles over the 15 templates; 12 threads, mains power,
load average 3.54 (1 min) and 10.74 (5 min) at the start. "Process" is the whole command; "search
alone" is what the tool reports for the search without start-up and index mapping.

- **v2.1's default: 63.5 ms at the median, 176 ms at the 95th percentile.** The task's bar was 90 ms
  on `delta`; this is another machine, so the bar is met here and unverified there. On the same
  laptop in the same pass v2.0 takes 492 ms (7.7 times) and Folddisco 1,154 ms (18 times).
- **`--fast`: 23.7 ms**, with 84 MiB of memory against 227 MiB. Its 95th percentile (167 ms) is the
  default's: the slow templates are slow in stage 2, which `--fast` does not change.
- **v0.1** takes 172 ms; v2.1 is now faster than v0.1 on the proteome as well as on M-CSA.
- **`--flexible`: 383 ms**, six times the default, for one more false positive and nothing else on
  these templates (section 4.4).
- **Foldseek: 897 ms** for a whole-structure search.
- Memory: 227 MiB for a default query against 166 MiB for v2.0. The cause was not profiled.

### 4.4 The 15 templates

| Search | TP | FP | FP below pLDDT 50 | Mean sens. to 1st FP | Mean AP | Development families TP / FP | Held-out families TP / FP |
|---|---:|---:|---:|---:|---:|---:|---:|
| v2.1, F1, default | 1,786 | 187 | 0 | 46.3% | 72.3% | 42 / 48 | 137 / 51 |
| v2.1, F1, `--sensitive` | 1,788 | 224 | 0 | 46.3% | 72.4% | 42 / 72 | 137 / 59 |
| v2.1, F1, `--strict` | 1,765 | 107 | 0 | 40.7% | 65.7% | 33 / 13 | 133 / 19 |
| v2.1, F1, `--fast` | 1,776 | 174 | 0 | 46.3% | 71.1% | 35 / 35 | 135 / 51 |
| v2.1, F1, `--flexible` | 1,786 | 188 | 0 | 46.3% | 72.3% | 42 / 49 | 137 / 51 |
| v2.1, F1, `--plddt-weight` | 1,784 | 188 | 0 | 46.2% | 72.3% | 42 / 48 | 137 / 51 |
| v2.1, F1, conservative completion (`--knobs swap_reach=1.1`) | 1,787 | 188 | 0 | 46.5% | 72.5% | 43 / 49 | 137 / 51 |
| v2.1, F1, `--max-evalue inf` | 1,806 | 1,149 | 17 | 46.3% | 72.9% | 42 / 123 | 137 / 455 |
| v2.1, F1..Fn, default | 1,787 | 186 | 0 | 46.3% | 72.3% | 42 / 45 | 137 / 52 |
| v2.1, F1..Fn, `--sensitive` | 1,788 | 224 | 0 | 46.3% | 72.4% | 42 / 71 | 137 / 58 |
| v2.1, F1..Fn, `--flexible` | 1,787 | 186 | 0 | 46.3% | 72.3% | 42 / 45 | 137 / 52 |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 1,786 | 591 | 7 | 41.0% | 66.5% | 33 / 12 | 133 / 234 |
| v2.0, F1, `--partial auto` [laptop build of v2.0] | 1,814 | 921 | 23 | 47.9% | 74.1% | 42 / 53 | 138 / 413 |
| v2.0, F1, `--flexible` [laptop build of v2.0] | 1,807 | 3,055 | 172 | 42.4% | 68.0% | 34 / 15 | 136 / 1392 |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 1,787 | 622 | 7 | 41.0% | 66.5% | 33 / 12 | 133 / 246 |
| v0.1, F1 (default) | 1,777 | 501 | 23 | 41.9% | 66.4% | 33 / 13 | 133 / 207 |
| v0.1, F1, `--partial auto` | 1,801 | 771 | 32 | 47.5% | 72.9% | 42 / 50 | 137 / 345 |
| Foldseek, F1, whole structure | 1,814 | 2,696 | 0 | 84.8% | 85.3% | 72 / 1670 | 147 / 893 |
| Folddisco, F1, default | 1,813 | 19,019 | 2,558 | 45.4% | 76.9% | 72 / 12896 | 140 / 4869 |
| Folddisco, F1, `--confident` | 1,707 | 102 | 0 | 41.4% | 68.1% | 42 / 38 | 130 / 22 |

20,288 reviewed proteins. v2.0 rows are the laptop build: their TP and FP are the released ones for
the rigid and `--flexible` searches (1,786 / 591 and 1,807 / 3,055); `--partial auto` is 1,814 / 921
here and 1,813 / 922 as released; the sensitivity and AP columns depend on the E-value order and may
differ from the release in the last digit.

| Template | Positives | v2.1, F1, default | v2.1, F1, `--sensitive` | v2.1, F1, `--fast` | v2.1, F1..Fn, default | v2.0, F1, rigid (default) | v2.0, F1, `--partial auto` | v0.1, F1 (default) | Foldseek, F1, whole structure | Folddisco, F1, default | Folddisco, F1, `--confident` |
|---|---:|---|---|---|---|---|---|---|---|---|---|
| serine_triad (-) | 118 | 102 / 3 (32%) | 104 / 3 (32%) | 101 / 3 (32%) | 102 / 2 (32%) | 112 / 247 (33%) | 112 / 247 (33%) | 112 / 185 (39%) | 107 / 115 (90%) | 105 / 355 (19%) | 102 / 5 (19%) |
| zinc_finger_4 (-) | 790 | 752 / 48 (2%) | 752 / 49 (2%) | 752 / 48 (2%) | 753 / 48 (2%) | 744 / 36 (2%) | 758 / 146 (2%) | 744 / 36 (2%) | 744 / 9 (94%) | 749 / 501 (1%) | 697 / 13 (1%) |
| zinc_finger_3 (-) | 790 | 753 / 37 (0%) | 753 / 41 (0%) | 753 / 37 (0%) | 753 / 39 (0%) | 764 / 62 (1%) | 764 / 62 (1%) | 755 / 60 (2%) | 744 / 9 (94%) | 747 / 398 (2%) | 736 / 24 (2%) |
| trypsin (held out) | 107 | 102 / 2 (6%) | 102 / 6 (6%) | 100 / 2 (6%) | 102 / 2 (6%) | 102 / 217 (7%) | 102 / 217 (7%) | 102 / 190 (6%) | 107 / 89 (98%) | 102 / 360 (13%) | 98 / 8 (13%) |
| subtilisin (held out) | 11 | 10 / 0 (91%) | 10 / 0 (91%) | 10 / 0 (91%) | 10 / 0 (91%) | 9 / 0 (82%) | 10 / 56 (91%) | 9 / 0 (82%) | 11 / 237 (100%) | 10 / 386 (91%) | 9 / 0 (82%) |
| papain (held out) | 11 | 11 / 49 (73%) | 11 / 49 (73%) | 11 / 49 (73%) | 11 / 50 (73%) | 11 / 17 (73%) | 11 / 62 (73%) | 11 / 17 (73%) | 11 / 84 (100%) | 11 / 539 (91%) | 11 / 14 (91%) |
| carbonic_anhydrase (held out) | 12 | 10 / 0 (83%) | 10 / 3 (83%) | 10 / 0 (83%) | 10 / 0 (83%) | 9 / 0 (75%) | 10 / 3 (83%) | 9 / 0 (75%) | 12 / 185 (100%) | 12 / 696 (83%) | 10 / 0 (83%) |
| thermolysin (development) | 0 | 0 / 34 (0%) | 0 / 35 (0%) | 0 / 33 (0%) | 0 / 34 (0%) | 0 / 10 (0%) | 0 / 34 (0%) | 0 / 10 (0%) | 0 / 63 (0%) | 0 / 4730 (0%) | 0 / 27 (0%) |
| carboxypeptidase_a (development) | 21 | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (71%) | 21 / 2 (81%) | 21 / 218 (100%) | 21 / 1040 (33%) | 21 / 2 (33%) |
| lysozyme_c (held out) | 6 | 4 / 0 (67%) | 4 / 1 (67%) | 4 / 0 (67%) | 4 / 0 (67%) | 2 / 0 (33%) | 5 / 74 (83%) | 2 / 0 (33%) | 6 / 4 (100%) | 5 / 510 (83%) | 2 / 0 (33%) |
| rnase_a (development) | 9 | 8 / 0 (89%) | 8 / 0 (89%) | 8 / 0 (89%) | 8 / 0 (89%) | 5 / 0 (56%) | 8 / 6 (89%) | 5 / 0 (56%) | 9 / 134 (100%) | 9 / 1151 (89%) | 8 / 0 (89%) |
| enolase (development) | 4 | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 3 / 0 (75%) | 4 / 173 (100%) | 4 / 1147 (75%) | 3 / 0 (75%) |
| beta_lactamase_a (held out) | 0 | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 0 (0%) | 0 / 1 (0%) | 0 / 0 (0%) | 0 / 294 (0%) | 0 / 2378 (0%) | 0 / 0 (0%) |
| triosephosphate_isomerase (development) | 1 | 1 / 0 (100%) | 1 / 1 (100%) | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 0 (100%) | 1 / 1 (100%) | 1 / 0 (100%) | 1 / 598 (100%) | 1 / 1030 (100%) | 1 / 1 (100%) |
| tyrosine_phosphatase (development) | 37 | 9 / 12 (5%) | 9 / 34 (5%) | 2 / 0 (5%) | 9 / 9 (5%) | 3 / 0 (8%) | 9 / 10 (11%) | 3 / 1 (5%) | 37 / 484 (97%) | 37 / 3798 (0%) | 9 / 8 (0%) |
| **all** | 1917 | **1786 / 187**; mean sens. 46.3%, mean AP 72.3% | **1788 / 224**; mean sens. 46.3%, mean AP 72.4% | **1776 / 174**; mean sens. 46.3%, mean AP 71.1% | **1787 / 186**; mean sens. 46.3%, mean AP 72.3% | **1786 / 591**; mean sens. 41.0%, mean AP 66.5% | **1814 / 921**; mean sens. 47.9%, mean AP 74.1% | **1777 / 501**; mean sens. 41.9%, mean AP 66.4% | **1814 / 2696**; mean sens. 84.8%, mean AP 85.3% | **1813 / 19019**; mean sens. 45.4%, mean AP 76.9% | **1707 / 102**; mean sens. 41.4%, mean AP 68.1% |

- **Against Folddisco `--confident` (1,707 / 102), the default (1,786 / 187) finds 79 more positives
  and 85 more false positives.** The task asked for a win out of the box; this is a trade, not a win.
  `--strict` (1,765 / 107) is the nearer comparison: 58 more positives for 5 more false positives.
- **Against v2.0's default** the positives are the same count (1,786) and the false positives fall
  from 591 to 187. The fall is the E-value cut on the two three-residue serine templates (serine
  triad 247 to 3, trypsin 217 to 2).
- **Where the 187 false positives are**: the zinc fingers (48 and 37), papain (49) and thermolysin
  (34) make 168 of them. Papain's and thermolysin's come with partial matching (v2.0's rigid search
  had 17 and 10, its `--partial auto` 62 and 34); thermolysin has no positive in the human proteome
  at all, so every hit of it is counted false whatever it is.
- **Where positives were lost against v2.0**: the serine triad (102 against 112) and the three-residue
  zinc finger (753 against 764). The E ≤ 1 cut removes true three-residue matches along with the
  false ones.
- **Where they were gained**: lysozyme C (4 against 2), RNase A (8 against 5), the phosphatases (9
  against 3), the four-residue zinc finger (752 against 744), subtilisin and carbonic anhydrase (one
  each). These are the partial matches v2.0 needed `--partial auto` for.
- **F1..Fn** gives 1,787 / 186: one more positive than F1.
- **`--flexible`, `--plddt-weight`, conservative completion**: within one or two proteins of the
  default. No false positive of any v2.1 arm with the default cut has a mean pLDDT below 50.

### 4.5 The 37 human tyrosine phosphatases

| Search | Found | False positives | Sens. to 1st FP | AP |
|---|---:|---:|---:|---:|
| v2.1, F1, default | 9 / 37 | 12 | 5% | 21.1% |
| v2.1, F1, `--sensitive` | 9 / 37 | 34 | 5% | 21.1% |
| v2.1, F1, `--strict` | 3 / 37 | 1 | 5% | 7.4% |
| v2.1, F1, `--fast` | 2 / 37 | 0 | 5% | 5.4% |
| v2.1, F1, `--flexible` | 9 / 37 | 13 | 5% | 21.1% |
| v2.1, F1, `--plddt-weight` | 9 / 37 | 12 | 5% | 21.0% |
| v2.1, F1, conservative completion (`--knobs swap_reach=1.1`) | 10 / 37 | 13 | 8% | 23.8% |
| v2.1, F1, `--max-evalue inf` | 9 / 37 | 51 | 5% | 21.1% |
| v2.1, F1..Fn, default | 9 / 37 | 9 | 5% | 21.1% |
| v2.1, F1..Fn, `--sensitive` | 9 / 37 | 33 | 5% | 21.1% |
| v2.1, F1..Fn, `--flexible` | 9 / 37 | 9 | 5% | 21.1% |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 3 / 37 | 0 | 8% | 8.1% |
| v2.0, F1, `--partial auto` [laptop build of v2.0] | 9 / 37 | 10 | 11% | 20.8% |
| v2.0, F1, `--flexible` [laptop build of v2.0] | 3 / 37 | 0 | 8% | 8.1% |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 3 / 37 | 0 | 8% | 8.1% |
| v0.1, F1 (default) | 3 / 37 | 1 | 5% | 7.4% |
| v0.1, F1, `--partial auto` | 9 / 37 | 11 | 5% | 19.2% |
| Foldseek, F1, whole structure | 37 / 37 | 484 | 97% | 99.8% |
| Folddisco, F1, default | 37 / 37 | 3798 | 0% | 61.1% |
| Folddisco, F1, `--confident` | 9 / 37 | 8 | 0% | 17.1% |

The template is the site of PTP1B (1BZC): Asp181 of the WPD loop, Cys215, Arg221, Ser222 and Gln262.
It is a development template of the v0.1 study and was looked at while v2.1 was built.

- **v2.1 finds 9 of 37 by default, 12 false positives.** That is what v2.0 and v0.1 found with
  `--partial auto` (9 with 10 and 11 false positives) and what Folddisco `--confident` finds (9 with
  8). The task asked for substantially more than 9; **it was not achieved.**
- **Conservative completion finds a tenth** (`--knobs swap_reach=1.1`: 10 / 13), the case it was
  built for (the motif is C-X5-R-[S/T]). One protein for one more false positive, and nothing on
  M-CSA (section 2.6): it stays off.
- **`--flexible` does not help** (9 / 13). As the v2.0 report found, what moves is the WPD loop that
  carries Asp181, and a two-lobe fit needs two residues in each lobe; one aspartate on a loop is not
  a lobe.
- **`--sensitive` and `--max-evalue inf` add false positives only** (34 and 51) for the same 9: the
  other 28 phosphatases are not below the cut, they are not matched in stage 2 at all.
- **`--fast` finds 2**, `--strict` 3.
- Foldseek finds all 37; Folddisco's default finds all 37 among 3,798 false positives. For a family
  whose site moves with a loop, the residue-level searches at useful precision all stop at 9 or 10.

### 4.6 E-value as a cut-off

The count of proteins found at or below each E-value, summed over the 15 templates, for every
search. With 15 searches, chance alone predicts 0.15, 1.5, 15 and 150 matches at the four levels.
Tools without an E-value have only the last column. The v2.0 rows come twice: the laptop build
(section 1) and the release as measured on `delta`, read from `bench/archive_v20/paper_human.json`.

| Search | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 | any E |
|---|---:|---:|---:|---:|---:|
| matches expected by chance in 15 searches | 0.15 | 1.5 | 15 | 150 | |
| v2.1, F1, default | 1,766 / 156 | 1,784 / 173 | 1,786 / 187 | 1,786 / 187 | 1,786 / 187 |
| v2.1, F1, `--sensitive` | 1,766 / 156 | 1,784 / 173 | 1,786 / 187 | 1,788 / 224 | 1,788 / 224 |
| v2.1, F1, `--strict` | 1,749 / 100 | 1,762 / 103 | 1,765 / 107 | 1,765 / 107 | 1,765 / 107 |
| v2.1, F1, `--fast` | 1,760 / 155 | 1,774 / 170 | 1,776 / 174 | 1,776 / 174 | 1,776 / 174 |
| v2.1, F1, `--flexible` | 1,766 / 156 | 1,784 / 173 | 1,786 / 188 | 1,786 / 188 | 1,786 / 188 |
| v2.1, F1, `--plddt-weight` | 1,763 / 155 | 1,781 / 175 | 1,784 / 188 | 1,784 / 188 | 1,784 / 188 |
| v2.1, F1, conservative completion (`--knobs swap_reach=1.1`) | 1,769 / 157 | 1,785 / 174 | 1,787 / 188 | 1,787 / 188 | 1,787 / 188 |
| v2.1, F1, `--max-evalue inf` | 1,766 / 156 | 1,784 / 173 | 1,786 / 187 | 1,788 / 224 | 1,806 / 1,149 |
| v2.1, F1..Fn, default | 1,766 / 157 | 1,784 / 176 | 1,787 / 186 | 1,787 / 186 | 1,787 / 186 |
| v2.1, F1..Fn, `--sensitive` | 1,766 / 157 | 1,784 / 176 | 1,787 / 186 | 1,788 / 224 | 1,788 / 224 |
| v2.1, F1..Fn, `--flexible` | 1,766 / 157 | 1,784 / 176 | 1,787 / 186 | 1,787 / 186 | 1,787 / 186 |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 1,757 / 98 | 1,765 / 103 | 1,771 / 105 | 1,775 / 123 | 1,786 / 591 |
| v2.0, F1, `--partial auto` [laptop build of v2.0] | 1,773 / 163 | 1,786 / 188 | 1,796 / 222 | 1,801 / 283 | 1,814 / 921 |
| v2.0, F1, `--flexible` [laptop build of v2.0] | 1,755 / 126 | 1,770 / 136 | 1,775 / 141 | 1,781 / 160 | 1,807 / 3,055 |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 1,759 / 101 | 1,766 / 106 | 1,772 / 108 | 1,776 / 127 | 1,787 / 622 |
| v0.1, F1 (default) (no E-value) | – | – | – | – | 1,777 / 501 |
| v0.1, F1, `--partial auto` (no E-value) | – | – | – | – | 1,801 / 771 |
| Foldseek, F1, whole structure (no E-value) | – | – | – | – | 1,814 / 2,696 |
| Folddisco, F1, default (no E-value) | – | – | – | – | 1,813 / 19,019 |
| Folddisco, F1, `--confident` (no E-value) | – | – | – | – | 1,707 / 102 |
| v2.0 as released, rigid (default) [delta run, 27 Dec 2026] | 1,742 / 86 | 1,758 / 96 | 1,767 / 104 | 1,775 / 121 | 1,786 / 591 |
| v2.0 as released, `--partial auto` [delta run, 27 Dec 2026] | 1,749 / 138 | 1,773 / 160 | 1,787 / 200 | 1,799 / 267 | 1,813 / 922 |
| v2.0 as released, `--flexible` [delta run, 27 Dec 2026] | 1,744 / 102 | 1,765 / 125 | 1,773 / 133 | 1,783 / 155 | 1,807 / 3,055 |
| v2.0 as released, F1..Fn, rigid (default) [delta run, 27 Dec 2026] | 1,744 / 89 | 1,760 / 99 | 1,768 / 107 | 1,776 / 124 | 1,787 / 622 |

At E ≤ 0.01, template by template:

| Template | v2.1, F1, default | v2.1, F1, `--sensitive` | v2.1, F1, `--fast` | v2.1, F1..Fn, default | v2.0, F1, rigid (default) | v2.0, F1, `--partial auto` |
|---|---:|---:|---:|---:|---:|---:|
| serine_triad | 100 / 2 | 100 / 2 | 100 / 2 | 100 / 2 | 102 / 3 | 102 / 3 |
| zinc_finger_4 | 749 / 38 | 749 / 38 | 749 / 38 | 750 / 38 | 743 / 34 | 746 / 36 |
| zinc_finger_3 | 749 / 32 | 749 / 32 | 749 / 32 | 748 / 33 | 746 / 30 | 746 / 30 |
| trypsin | 93 / 2 | 93 / 2 | 92 / 2 | 93 / 2 | 102 / 2 | 102 / 2 |
| subtilisin | 10 / 0 | 10 / 0 | 10 / 0 | 10 / 0 | 9 / 0 | 10 / 0 |
| papain | 11 / 46 | 11 / 46 | 11 / 46 | 11 / 46 | 11 / 17 | 11 / 53 |
| carbonic_anhydrase | 10 / 0 | 10 / 0 | 10 / 0 | 10 / 0 | 9 / 0 | 10 / 0 |
| thermolysin | 0 / 33 | 0 / 33 | 0 / 33 | 0 / 33 | 0 / 10 | 0 / 33 |
| carboxypeptidase_a | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 | 21 / 2 |
| lysozyme_c | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | 2 / 0 | 5 / 1 |
| rnase_a | 8 / 0 | 8 / 0 | 8 / 0 | 8 / 0 | 5 / 0 | 8 / 0 |
| enolase | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| beta_lactamase_a | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| triosephosphate_isomerase | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 |
| tyrosine_phosphatase | 7 / 1 | 7 / 1 | 2 / 0 | 7 / 1 | 3 / 0 | 8 / 3 |

(The v2.0 columns of this second table are the laptop build. As released, v2.0's rigid search had
102 / 2 for the serine triad, 732 / 19 for the three-residue zinc finger and 101 / 2 for trypsin at
E ≤ 0.01; the other templates are the same.)

- **For v2.1 the E-value does little as a cut-off below the default.** From E ≤ 1 to E ≤ 0.01 the
  default goes from 1,786 / 187 to 1,766 / 156: 20 positives and 31 false positives fewer. Chance
  predicts 0.15 false matches at E ≤ 0.01 and there are 156, so these are not chance matches in the
  model's sense. They are tight fits on proteins outside the template's Pfam family: 70 on zinc
  fingers without a C2H2 annotation, 46 on papain's partial matches, 33 on thermolysin's. Whether they
  are convergent sites, unannotated relatives or accidents, the annotation rule counts them false and
  no E-value threshold removes them.
- **Released v2.0 was the more precise at a strict cut**: 1,742 / 86 at E ≤ 0.01 against v2.1's
  1,766 / 156. v2.1 has 24 more positives and 70 more false positives. The difference is the partial
  matches of papain and thermolysin (79 false positives against 27), which v2.1 admits by default and
  v2.0's rigid search did not. `--strict` at E ≤ 0.01 (1,749 / 100) is the like-for-like row: 7 more
  positives and 14 more false positives than released v2.0.
- **Against Folddisco `--confident` (1,707 / 102)**: v2.1 `--strict` at E ≤ 0.01 has 42 more
  positives and 2 fewer false positives; v2.1's default at any level has more of both.
- **`--sensitive`** (cut at 10) adds 2 positives and 37 false positives to the default; lifting the
  cut altogether adds 20 and 962.
- **`--max-evalue inf` shows the whole curve of v2.1**: 1,766 / 156, 1,784 / 173, 1,786 / 187,
  1,788 / 224 and, with no cut, 1,806 / 1,149. The default sits where the curve turns.

### 4.7 The imatinib pocket of 1IEP against the kinome

The query is the pocket of imatinib in ABL1 (1IEP), given by `--ligand`: 16 first-shell residues.
Positives are the 491 reviewed human protein kinases. A pocket query has no default E-value cut in
v2.1 (a pocket of 16 residues is matched in part by design, and the partial floor and the cut were
calibrated on catalytic sites, not on pockets), so "default" here means every match.

| Search | Pocket residues | Proteins hit | Kinases | Kinases ahead of the first other protein | Kinases in top 50 / 100 | Imatinib targets found | Process time |
|---|---:|---:|---:|---:|---:|---|---:|
| v2.1, F1, default | 16 | 661 | 361 | 328 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 1428 ms |
| v2.1, F1, `--fast` | 16 | 661 | 361 | 328 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 1417 ms |
| v2.1, F1, `--max-evalue 1` | 16 | 311 | 311 | 311 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 1464 ms |
| v2.1, F1, `--flexible` | 16 | 661 | 361 | 328 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 9482 ms |
| v2.1, F1, `--plddt-weight` | 16 | 656 | 361 | 327 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #21, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #15, CSF1R #31, LCK #12, SRC #59 | 1535 ms |
| v2.1, F1..Fn, default | 16 | 680 | 364 | 329 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 1628 ms |
| v2.1, F1..Fn, `--flexible` | 16 | 680 | 364 | 329 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #19, PDGFRA #7, PDGFRB #3, DDR1 #5, DDR2 #13, CSF1R #30, LCK #11, SRC #62 | 11456 ms |
| v2.1, F1, `--group` | 16 | 9334 | 359 | 74 | 50 / 92 | 9/10: ABL1 #9, ABL2 #11, KIT #5, PDGFRA #3, PDGFRB #2, DDR1 #1, DDR2 #4, CSF1R #54, SRC #9328 | 12782 ms |
| v2.1, F1..Fn, `--group --flexible` | 16 | 9422 | 360 | 74 | 50 / 91 | 9/10: ABL1 #9, ABL2 #11, KIT #5, PDGFRA #3, PDGFRB #2, DDR1 #1, DDR2 #4, CSF1R #54, SRC #9416 | 18641 ms |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 16 | 364 | 356 | 317 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #24, PDGFRA #48, PDGFRB #41, DDR1 #7, DDR2 #10, CSF1R #38, LCK #8, SRC #58 | 21633 ms |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 16 | 366 | 357 | 318 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #24, PDGFRA #48, PDGFRB #41, DDR1 #7, DDR2 #10, CSF1R #38, LCK #8, SRC #59 | 23700 ms |
| v0.1, F1 (default) | 28 | 280 | 280 | 280 | 50 / 100 | 10/10: ABL1 #1, ABL2 #2, KIT #11, PDGFRA #5, PDGFRB #4, DDR1 #3, DDR2 #7, CSF1R #27, LCK #49, SRC #82 | 16081 ms |
| Folddisco, F1, default, the same residues | – | 15529 | 490 | 253 | 50 / 100 | 10/10: ABL1 #1, ABL2 #6, KIT #49, PDGFRA #45, PDGFRB #44, DDR1 #21, DDR2 #41, CSF1R #104, LCK #19, SRC #73 | 12897 ms |
| Folddisco, F1, `--confident`, the same residues | – | 99 | 99 | 99 | 50 / 99 | 9/10: ABL1 #1, ABL2 #5, KIT #37, PDGFRA #36, PDGFRB #35, DDR1 #16, DDR2 #32, CSF1R #63, LCK #14 | 12862 ms |

12 threads, mains power, load average 10.00 (1 min) at the start: the times of this table were taken
on the busiest machine of the whole evaluation.

By E-value, for every search (kinases / other proteins); released v2.0 from the archive:

| Search | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 | any E |
|---|---:|---:|---:|---:|---:|
| v2.1, F1, default | 246 / 0 | 284 / 0 | 311 / 0 | 334 / 1 | 361 / 300 |
| v2.1, F1, `--fast` | 246 / 0 | 284 / 0 | 311 / 0 | 334 / 1 | 361 / 300 |
| v2.1, F1, `--max-evalue 1` | 246 / 0 | 284 / 0 | 311 / 0 | 311 / 0 | 311 / 0 |
| v2.1, F1, `--flexible` | 246 / 0 | 284 / 0 | 311 / 0 | 334 / 1 | 361 / 300 |
| v2.1, F1, `--plddt-weight` | 248 / 0 | 286 / 0 | 312 / 0 | 336 / 2 | 361 / 295 |
| v2.1, F1..Fn, default | 245 / 0 | 285 / 0 | 309 / 0 | 335 / 1 | 364 / 316 |
| v2.1, F1..Fn, `--flexible` | 245 / 0 | 285 / 0 | 309 / 0 | 335 / 1 | 364 / 316 |
| v2.1, F1, `--group` | 24 / 0 | 29 / 0 | 33 / 0 | 41 / 0 | 359 / 8,975 |
| v2.1, F1..Fn, `--group --flexible` | 24 / 0 | 29 / 0 | 33 / 0 | 40 / 0 | 360 / 9,062 |
| v2.0, F1, rigid (default) [laptop build of v2.0] | 310 / 0 | 318 / 1 | 328 / 1 | 336 / 1 | 356 / 8 |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | 311 / 0 | 319 / 1 | 329 / 1 | 338 / 1 | 357 / 9 |
| v0.1, F1 (default) (no E-value) | – | – | – | – | 280 / 0 |
| Folddisco, F1, default, the same residues (no E-value) | – | – | – | – | 490 / 15,039 |
| Folddisco, F1, `--confident`, the same residues (no E-value) | – | – | – | – | 99 / 0 |
| v2.0 as released, F1, rigid (default) [delta run, 27 Dec 2026] | 295 / 0 | 317 / 0 | 328 / 1 | 337 / 1 | 356 / 8 |
| v2.0 as released, F1..Fn, rigid (default) [delta run, 27 Dec 2026] | 296 / 0 | 318 / 0 | 329 / 1 | 338 / 1 | 357 / 9 |

- **v2.1's default returns 361 kinases and 300 other proteins; v2.0 returned 356 and 8.** This is a
  regression in precision for pocket queries: v2.1 admits looser partial matches of a 16-residue
  pocket than v2.0 did, and no default cut holds them. The 300 are all at E > 1: **`--max-evalue 1`
  gives 311 kinases and no other protein**, and at E ≤ 10 there are 334 kinases and 1 other.
- **At a strict cut released v2.0 keeps more kinases**: 295 at E ≤ 0.01 against v2.1's 246, both
  with no other protein; 317 against 284 at E ≤ 0.1. At E ≤ 1 they are 328 / 1 and 311 / 0. v2.1's
  E-values are the more cautious (section 3.3) and that costs kinases at a given threshold.
- **The ranking is better**: 328 kinases ahead of the first other protein against 317 for v2.0, 280
  for v0.1, 253 for Folddisco's default and 99 for `--confident`; the ten imatinib targets are all
  found, KIT, PDGFRA and PDGFRB at ranks 19, 7 and 3 where v2.0 had 24, 48 and 41.
- **Time: 1.4 s against 21.6 s for v2.0**, 16.1 s for v0.1 and 12.9 s for Folddisco, at a load of 10.
- **`--group` is not selective**: 9,334 proteins, 74 kinases ahead of the first other, 12.8 s, and
  24 kinases at E ≤ 0.01. A negative result, as in v2.0.
- **`--flexible` changes nothing** but the time (9.5 s).

**The giant proteins.** TTN, OBSCN, ATM, PRKDC and BRCA2 are modelled in 10 to 166 windows. TTN, OBSCN
and the two PI3K-like kinases ATM and PRKDC carry kinase domains outside their first window.

| Search | TTN | OBSCN | ATM | PRKDC | BRCA2 |
|---|---|---|---|---|---|
| v2.1, F1, default | – | – | – | – | – |
| v2.1, F1, `--fast` | – | – | – | – | – |
| v2.1, F1, `--max-evalue 1` | – | – | – | – | – |
| v2.1, F1, `--flexible` | – | – | – | – | – |
| v2.1, F1, `--plddt-weight` | – | – | – | – | – |
| v2.1, F1..Fn, default | #358, AF-Q8WZ42-F86-MODEL_V6, E 3.5e+02, 2.02 Å, rigid, residues 17780–17816 | – | – | – | – |
| v2.1, F1..Fn, `--flexible` | #358, AF-Q8WZ42-F86-MODEL_V6, E 3.5e+02, 2.02 Å, rigid, residues 17780–17816 | – | – | – | – |
| v2.1, F1, `--group` | #7126, AF-Q8WZ42-F1-MODEL_V6, E 9.9e+09, 2.65 Å, rigid, residues 1267–1373 | – | #712, AF-Q13315-F1-MODEL_V6, E 1.3e+07, 1.95 Å, rigid, residues 542–720 | #7810, AF-P78527-F1-MODEL_V6, E 1.8e+10, 1.37 Å, rigid, residues 1228–1263 | – |
| v2.1, F1..Fn, `--group --flexible` | #316, AF-Q8WZ42-F64-MODEL_V6, E 2.3e+06, 1.98 Å, rigid, residues 13334–13370 | #275, AF-Q5VST9-F27-MODEL_V6, E 1.5e+06, 1.34 Å, rigid, residues 5903–5971 | #647, AF-Q13315-F1-MODEL_V6, E 1.2e+07, 1.95 Å, rigid, residues 542–720 | #2380, AF-P78527-F15-MODEL_V6, E 2.3e+08, 1.78 Å, rigid, residues 3885–3978 | #1493, AF-P51587-F11-MODEL_V6, E 7.3e+07, 1.08 Å, rigid, residues 2675–2780 |
| v2.0, F1, rigid (default) [laptop build of v2.0] | – | – | – | – | – |
| v2.0, F1..Fn, rigid (default) [laptop build of v2.0] | – | – | – | – | – |
| v0.1, F1 (default) | – | – | – | – | – |
| Folddisco, F1, default, the same residues | #1497, 9.70 Å, residues 1290–1351 | #3509, 6.05 Å, residues 439–493 | #794, 6.49 Å, residues 1020–1068 | #3434, 5.32 Å, residues 651–1328 | – |
| Folddisco, F1, `--confident`, the same residues | – | – | – | – | – |

- **None of the giants is found at a credible E-value by any v2.1 search.** With every window indexed
  the default reports one TTN hit, at rank 358 and E = 350, at residues 17,780–17,816, far from
  the kinase domain: a chance match. `--group --flexible` reports all five giants, each at an
  E-value of a million or more: chance again.
- **This is worse than v2.0's report in one respect**: there, `--group --flexible` over every window
  reported the TTN kinase domain (residues 32,205–32,318). v2.1 does not report it.
- Folddisco's default lists four of the giants at RMSDs of 5 to 10 Å in the first window, which holds
  no kinase domain.

**A site deep inside each giant protein.** What every-window indexing is for is checked directly:
five residues are cut from a late window of each giant and searched for in both indexes.

| Protein | Windows | Site (protein numbering) | Cut from | First windows only | All windows | Rank | RMSD | E-value | Reported from |
|---|---:|---|---|---:|---:|---:|---:|---:|---|
| TTN (Q8WZ42) | 166 | 32298, 32303, 32318, 32321, 32356 | window 159 | 0 (0 of the protein) | 1 (2 of the protein) | 1 | 0.001 Å | 7.5e-75 | AF-Q8WZ42-F159-MODEL_V6 |
| OBSCN (Q5VST9) | 34 | 6571, 6575, 6584, 6588, 6592 | window 30 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 5.5e-74 | AF-Q5VST9-F30-MODEL_V6 |
| OBSCN (Q5VST9) | 34 | 7791, 7796, 7812, 7849, 7852 | window 34 | 0 (0 of the protein) | 1 (2 of the protein) | 1 | 0.001 Å | 1.4e-72 | AF-Q5VST9-F34-MODEL_V6 |
| ATM (Q13315) | 10 | 2870, 2875, 2892, 2897, 3052 | window 10 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 1.1e-66 | AF-Q13315-F10-MODEL_V6 |
| PRKDC (P78527) | 15 | 3922, 3927, 3944, 3949, 3957 | window 15 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 3.4e-75 | AF-P78527-F15-MODEL_V6 |
| BRCA2 (P51587) | 12 | 2672, 2688, 2723, 2727, 2793 | window 11 | 0 (0 of the protein) | 1 (1 of the protein) | 1 | 0.001 Å | 9.3e-67 | AF-P51587-F11-MODEL_V6 |

All six sites are found at rank 1 in the F1..Fn index, in the protein's own numbering, and none in
the F1 index, as in v2.0. This is a self-match (the query was cut from the model it is found in): it
shows that the windows are indexed, renumbered and reported once, not that the search is sensitive.

## 5. Holo `audit-split` re-verification (1,112 complexes)

`python3 -I bench/run_v21_holo.py` repeats the study of the v2.0 report with the v2.1 binary on the
same 1,112 protein–ligand complexes, the same five seeds and the same test share (20%). The sequence
and fold relations between complexes (MMseqs2 at 30% identity; Foldseek, TM-score ≥ 0.5 or
E ≤ 10⁻³) are those of the v0.1 study. The audit is
`3dgrep audit-split --train INDEX --test DIR --min-matched 6 --max-rmsd 1.0`: a test pocket is
*leaked* when a training complex holds at least half of its residues and at least six of them, with
the same amino acids, within 1.0 Å.

| | v2.1 (this laptop) | v2.0 (delta) |
|---|---:|---:|
| Index of the 1,112 complexes | 39.5 MiB | 39.5 MiB |
| Designated pockets read | 1,112 of 1,112 | 1,112 of 1,112 |
| Pockets found by `audit-split` without naming a ligand | 1,523 in 1,112 | 1,523 in 1,112 |
| Pockets left out as smaller than `--min-matched` | 30 | 30 |
| Designated pockets found again in another complex | 761 | 761 |
| Pocket groups | 417 | 417 |

**Leaked test pockets, by how the split was made** (five seeds each; an audit passes when no pocket
is leaked).

| Split | v2.1: leaked pockets per seed | of pockets | passing | v2.0: leaked per seed | passing | v0.1: leaked per seed | passing |
|---|---|---|---:|---|---:|---|---:|
| random | 181, 171, 172, 185, 179 | 294–310 | 0 of 5 | 181, 171, 172, 185, 179 | 0 of 5 | 167, 166, 156, 161, 165 | 0 of 5 |
| sequence-disjoint (< 30 % identity) | 43, 36, 38, 56, 58 | 290–324 | 0 of 5 | 43, 36, 38, 56, 58 | 0 of 5 | 7, 20, 11, 12, 14 | 0 of 5 |
| fold-disjoint (TM-score < 0.5, E-value > 1e-3) | 0, 0, 1, 0, 1 | 287–299 | 3 of 5 | 0, 0, 1, 0, 1 | 3 of 5 | 1, 0, 1, 0, 0 | 3 of 5 |
| `3dgrep audit-split` de-leaked | 0, 0, 0, 0, 0 | 293–321 | 5 of 5 | 0, 0, 0, 0, 0 | 5 of 5 | 0, 0, 0, 0, 0 | 5 of 5 |

largest RMSD of a site `audit-split` calls leaked: 0.997 Å (limit 1.0)

largest RMSD of a hit of the pocket searches: 0.999 Å

designated test pockets on which `audit-split` and the `query` searches agree: 4,440; differ: 0

audit-split wall per split: median 30.3 s, max 48.4 s; index of a training set: median 0.7 s (6 threads, not an idle machine); whole study 1323 s; children stopped by the watchdog: 0

- **Every count is v2.0's.** `audit-split` runs with the tip cap off and without the stage-1
  coherence test, so that "within 1.0 Å" means the plain RMSD it always meant; the new default
  matching of `query` does not enter the audit. The check that this is so: the largest RMSD of a site
  called leaked is 0.997 Å, and `audit-split` and separate `query` searches agree on all 4,440
  designated test pockets.
- **Random splits leak 171 to 185 pockets of about 300; sequence-disjoint splits 36 to 58;
  fold-disjoint splits pass 3 of 5; the split built from `audit-split`'s own pocket groups passes 5
  of 5.** The two fold-disjoint failures are the pair of the v2.0 report: the ADP pocket of FtsE
  (6Z4W) found in thymidylate kinase (4EDH), seven of thirteen residues at 0.207 Å, the Walker A
  motif. A real shared site that neither the sequence nor the fold relation links.
- Times are not from an idle machine (6 threads, the whole study 1,323 s; one audit 30 s at the
  median).

## 6. AlphaFold Swiss-Prot, 550,122 models — PENDING for v2.1

**v2.1 has not been run on this corpus.** No v2.1 index of the 550,122 models was built and no v2.1
query was timed on them. The task's three aims here (index build below 4.0 GiB, query below 1.2 GiB
and below 1.2 s at the median) are therefore **neither met nor missed: untested.** Nothing in this
report should be read as a v2.1 result at this scale.

Why it was not run:

- The unpacked models take 182.6 GB (40.1 GB as an archive); the laptop has 80 GiB free. The frozen
  indexer reads a directory of files, not an archive.
- Folddisco's build of this corpus peaked at 59.67 GiB on `delta`; the laptop has 24 GiB. A Folddisco
  comparison here would need its prebuilt index (22.27 GiB) copied over.
- `delta`, which holds the models and both tools' v2.0-era results, was unavailable and off-limits
  for the whole evaluation.

What exists that bears on the aims, without being a measurement of them: the build writes each
structure's record to the file as its batch is hashed and keeps at most one key spill file, and it
gives byte-identical indexes whatever `--key-memory` is (on the 2,527 M-CSA structures: 547.5 MiB
peak and 5.19 s at the default, 81.7 MiB and 11.30 s with `--key-memory 1`; typed from the
development runs). On the human proteome the build peak fell from 2.6 to 2.1 GiB. Neither says what
550,122 models will take. Queries read the index through a read-only map and one contiguous record
per candidate; the query peak was 227 MiB on the human proteome.

### v2.0 reference figures (measured on `delta`, 27 Dec 2026; **not v2.1**)

Copied from section 6 of `bench/archive_v20/PAPER_BENCHMARK.md`, where the tables and the conditions
are. `swissprot_cif_v6.tar` (40.1 GB, 24 Aug 2025): 550,122 models, 182.6 GB unpacked. 12 threads,
AMD Ryzen 9 9950X, models and indexes on a hard disk.

| | 3dgrep v2.0 (`3DGIDX05`) | Folddisco | v2.1 |
|---|---:|---:|---:|
| Index size | 9.86 GiB (18.8 KiB / model) | 22.27 GiB (42.5 KiB / model) | pending |
| Build time | 37.7 min | 112.7 min | pending |
| Build peak RSS | 10.27 GiB | 59.67 GiB | pending (aim: < 4.0 GiB) |
| Query, process p50 over the 15 templates | 6.5 s | 7.6 s | pending (aim: < 1.2 s) |
| Query, process p95 | 14.3 s | 49.7 s | pending |
| Query with `--calibrate fixed`, p50 | 3.7 s | – | pending |
| Query with `--flexible`, p50 | 29.8 s | – | pending |
| Query peak RSS | 3.77 GiB | 0.77 GiB | pending (aim: < 1.2 GiB) |
| Human positives / false positives among the hits, 15 templates | 1,777 / 589 | – | pending |
| The same at E ≤ 0.01 | 1,709 / 75 | – | pending |

Two remarks of that report that a v2.1 run should answer: the v2.0 build's memory grew with the
corpus although the key memory was bounded, and the v2.0 query was seen on one core. v2.1 changed
both pieces of code; only the run will show by how much.

To run it: on `delta` once it is back, under the memory and CPU caps agreed for that machine; or on
an external disk of 250 GB or more with Folddisco's prebuilt index. `bench/run_swissprot_542k.py`
still drives the v2.0 binary and has to be pointed at `bench/bin/3dgrep_v21` first.

## 7. Negative and neutral results, and what this report does not show

**Tried on the development split and not adopted.** The figures of this part are typed from the
development runs (189 sites, E ≤ 1; sensitivity to the first false positive / mean AP / positives
found / false positives) and are not regenerated by a report script; the knobs that reproduce them
are named.

How the default came about, step by step:

| Step | Sens. | AP | Found | FP |
|---|---:|---:|---:|---:|
| v2.1 at the start of tuning (new index, continuous seeding, size-aware partial, fixed scale, cut at 1) | 83.9% | 84.8% | 462 | 141 |
| + modified residues read as their parent (CSO as Cys, LLP as Lys, …) | 85.0% | 85.9% | 466 | 140 |
| + tip cap 1.5 Å with σ0 2.0 Å | 86.6% | 87.6% | 484 | 106 |
| + rotamer slack 0.5 Å | 88.6% | 89.6% | 491 | 114 |
| + three of four residues only at E ≤ 0.1 | 88.6% | 89.5% | 490 | 93 |
| + ellipsoid lookup and one-miss coherence in stage 1 (the frozen default) | 88.3% | 89.3% | 488 | 84 |

What did not make it:

| Trial | Outcome on the development split | Verdict |
|---|---|---|
| Pair window of 20 Å CA–CA (task, upgrade 1) | no gain in positives, slightly worse ranking, index 28% larger | not adopted; the window stays 15 Å / 16 Å |
| Coarser angular bins (2+2 bits of cone cosines, 3 bits of dihedral) | no gain | not adopted |
| Pair-IDF in the E-value: rarest spanning tree of the matched pairs (`--knobs idf_mix=…`) | 486 to 488 positives at ≤ 125 false positives against 491 without it, at every weight tried | **negative.** True and false matches have the same pair rarity (median 6.59 against 6.54). The tree is still computed and printed (`tree_idf`); it does not enter the E-value |
| Short-contact residual: deviation of tip–tip distances under 4.5 Å (`--knobs contact_weight=…`) | 484 positives against 491 at the same false positives | **negative**; printed (`contact_dev`), not used |
| Conservative completion (`--knobs swap_reach=1.1`) | no positive gained, no false positive added | neutral; off. On held-out sites −1 / +3, on the proteome +1 / +1 |
| Tighter gates for three-residue sites | 102 positives and 24 false positives against 110 and 51 | not adopted: loses a larger share of true than of false |
| Partial share 0.75 and 0.80 (task's two candidates) | 481 positives, 114 false positives, both | worse than 0.70 |
| Partial share 0.60 | 494 positives, 101 false positives | marginally better on these sites; 0.70 kept, to stay clear of three-residue sub-matches of five-residue sites |
| `--pair-share` 0.25 and 0.35; 0.65 to 0.75; wider seed bounds; seeds from key hits only | no change in positives | neutral |
| Tip-dominated acceptance for cross-fold sites (upgrade 4.2) | no on-site cross-fold hit exists on the development split for any tool | **not implemented** (section 2.7) |

**Stage-1 selectivity: the aim was missed.** The aim was to verify 15% of the structures or fewer
per query (5–12% hoped for) while keeping 88% sensitivity, 89% AP and at most 100 false positives.

| Stage 1 (development split) | Structures verified | Sens. | AP | FP |
|---|---:|---:|---:|---:|
| box of slacks, pair count (before) | 81–83% | 88.6% | 89.5% | 93–95 |
| **ellipsoid ×1.6, one pair unmet per residue (default)** | **55.4%** | 88.3% | 89.3% | 84 |
| ellipsoid ×1.0, one pair unmet | 24.0% | 84.7% | 85.4% | 48 |
| ellipsoid ×1.0, no pair unmet | 15.6% | 83.1% | 83.7% | 48 |
| **ellipsoid ×0.9, no pair unmet (`--fast`)** | **11.9%** | 81.8% | 82.4% | 47 |

There is no setting of these knobs at 15% and 88%. Getting there needs postings that say which
residue a pair belongs to, so that coherence can be tested before a structure is decoded; that is a
change of index format and was not made. The default is fast enough without it (section 2.8) because
stage 2 is parallel and pre-filtered; at 550,000 models the 55% may matter, and that is untested.

**Negative and neutral results of the frozen engine** (from the tables above).

- The human proteome by default is a trade against Folddisco `--confident`, not a win (4.4).
- 9 of 37 tyrosine phosphatases (4.5).
- Pocket queries: 300 non-kinases by default where v2.0 had 8 (4.7).
- Released v2.0 is more precise at E ≤ 0.01 on the proteome (86 false positives against 156) and
  keeps more kinases at E ≤ 0.01 (295 against 246) (4.6, 4.7).
- The TTN kinase domain is no longer reported by `--group --flexible` (4.7).
- `--strict` costs 14 points of sensitivity on M-CSA (2.3).
- Metal ions in the query: −7 points, twice the false positives (2.4).
- `--group`: not selective on a pocket (4.7).
- Ranking by E-value against RMSD: neutral (2.6).
- `--calibrate mirror`: +0.6 points for 43% more false positives and twice the work (2.6).
- `--flexible`: +2 points on M-CSA at seven times the time; nothing on the proteome (2.6, 4.4).
- Index build: not faster than v2.0 (2.2, 4.2).
- Fold-disjoint holo splits: 3 of 5 (5).
- The MCP server has no option for `--fast`.

**Kept from v2.0 as a negative ablation: tethered fits.** v2.0's `--flexible` accepted a rigid core
plus one residue on a tether as well as two-lobe fits. Over all 743 sites it found 1,674 positives
with 29,645 false positives (*as released* row of section 2.3); the task's breakdown of that run
attributes 93 true and 26,473 false positives to the tethered fits. v2.1's `--flexible` makes two-lobe
fits only (two residues or more in each lobe, sites of four or more): 1,896 positives, 428 false
positives.

**What this report does not show.**

- **Anything at 550,000 models** (section 6).
- **Anything on another machine.** Every time is from one laptop that was in use. The ratios between
  tools were measured back to back and are robust to that; the absolute figures are not, and the
  task's latency bars were set for `delta`.
- **v2.0 as released, where its E-value matters, on this laptop.** Those rows come from the `delta`
  run of 27 December (section 1).
- **Held-out data were looked at once.** The held-out M-CSA sites were unsealed after the freeze and
  nothing was changed afterwards; the human-proteome templates and the holo set were never tuned on.
  The human proteome's "held-out families" are those of the v0.1 study, not of this one.
- **Homology, not function.** M-CSA positives are homologues, and the human-proteome truth is a Pfam
  family with a UniProt annotation. A real site in an unannotated or unrelated protein is counted as
  a false positive, for every tool.
- **E-values of sites of six or more residues** have no decoy to be checked against (3.4).

## 8. Gates

The sources were frozen on 28 December 2026 at 15:22:55, before the held-out sites were searched.
`bench/v21_freeze.json` records the sha256 of the 46 files of `package.blood` and `src/`, of the
benchmark binary, and the gate results; every runner calls `guard.frozen_or_exit()` and refuses to
start if any of those files differs. Gate stamp: `c5c1c27877065cca`.

| Gate | Result |
|---|---|
| `blood check` | ok, 0 warnings |
| `blood lint` | 0 findings |
| `blood test` | 192 of 192 passed |
| `blood test --seeds 0:200` | 44 of 44 seeded tests passed, 200 seeds each |
| `.Net`, `.Process`, `std.Unsafe` in `package.blood` and `src/` | none |
| Symbolic links inside the package | none (corpora and indexes are in `../corpora/`) |

Known defect of the frozen sources, documentation only: the comment above `DEFAULT_SIGMA0` (section
3.2).

## 9. Reproduction

Everything is Python standard library and the binaries; run from the package root. Corpora and
indexes are kept outside the package, in `../corpora/`. Downloaded files are read as data only.

```sh
blood build -o bench/bin/3dgrep_v21

# corpora (as for v2.0)
python3 -I bench/fetch_mcsa_full.py                    # M-CSA: 2,527 structures
python3 -I bench/fetch_human_proteome.py               # UP000005640, first windows
python3 -I bench/fetch_human_proteome.py --fragments   # the windows F2..Fn of the long proteins
python3 -I bench/fetch_human_uniprot.py                # UniProt annotations
python3 -I bench/fetch_tier2.py                        # the template structures of the v0.1 study
python3 -I bench/fetch_holo.py                         # the 1,112 holo complexes

# sections 2 and 3 (counts at 6 threads; --timing is the 12-thread pass for wall times)
python3 -I bench/run_v21_mcsa.py index --busy-ok
python3 -I bench/run_v21_mcsa.py search --split dev        # the development split, while tuning
python3 -I bench/run_v21_mcsa.py search                    # all 743 sites, after the freeze
python3 -I bench/run_v21_mcsa.py mirror
python3 -I bench/run_v21_mcsa.py search --timing --busy-ok
python3 -I bench/run_v21_mcsa.py report

# section 4
python3 -I bench/run_v21_human.py index --busy-ok
python3 -I bench/run_v21_human.py latency --busy-ok
python3 -I bench/run_v21_human.py templates
python3 -I bench/run_v21_human.py kinase --busy-ok
python3 -I bench/run_v21_human.py giants
python3 -I bench/run_v21_human.py report

# section 5
python3 -I bench/run_v21_holo.py            # the study; `report` prints from the result file

# section 6: pending

# this file: the prose of bench/paper_v21_template.md with the tables of the three `report` steps
python3 -I bench/build_paper_v21.py
```

Without `--busy-ok` the timed steps (index builds, `search --timing`, `latency`, `kinase`) refuse
to start at a load average of 1.0 or more; every timed step of this report was run with it. `report`
runs no tool. Every child process goes through `bench/guard.py`.
Raw results: `bench/v21_mcsa.json`, `bench/v21_mcsa_timing.json`, `bench/v21_human.json`,
`bench/holo_leakage_v21.json`, `bench/human_fragments_manifest.json`, `bench/v21_freeze.json`. The
released v2.0 rows are read from `bench/archive_v20/`.

## Appendix: the full calibration tables

Mean number of mirror-image matches per search, every arm. "structures" counts every structure a
mirror image matched; "unrelated structures" leaves out the positives and the neutral structures of
the site.

**Development split (189 sites).**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 189 | 0.011 | 0.111 | 0.471 | 0.471 |
| default, unrelated structures | all sizes | 189 | 0.000 | 0.021 | 0.270 | 0.270 |
| default, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.071 | 1.071 |
| default, unrelated structures | 4 residues | 41 | 0.000 | 0.049 | 0.073 | 0.073 |
| default, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.079 | 0.079 |
| default, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--fast`, structures | all sizes | 189 | 0.005 | 0.063 | 0.196 | 0.196 |
| `--fast`, unrelated structures | all sizes | 189 | 0.000 | 0.005 | 0.053 | 0.053 |
| `--fast`, unrelated structures | 3 residues | 42 | 0.000 | 0.000 | 0.167 | 0.167 |
| `--fast`, unrelated structures | 4 residues | 41 | 0.000 | 0.024 | 0.024 | 0.024 |
| `--fast`, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.053 | 0.053 |
| `--fast`, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 189 | 0.011 | 0.111 | 0.471 | 1.524 |
| `--max-evalue inf`, unrelated structures | all sizes | 189 | 0.000 | 0.021 | 0.270 | 1.048 |
| `--max-evalue inf`, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.071 | 4.381 |
| `--max-evalue inf`, unrelated structures | 4 residues | 41 | 0.000 | 0.049 | 0.073 | 0.073 |
| `--max-evalue inf`, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.079 | 0.289 |
| `--max-evalue inf`, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, structures | all sizes | 189 | 0.005 | 0.042 | 0.339 | 1.286 |
| `--strict --max-evalue inf`, unrelated structures | all sizes | 189 | 0.000 | 0.011 | 0.243 | 0.979 |
| `--strict --max-evalue inf`, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.071 | 4.381 |
| `--strict --max-evalue inf`, unrelated structures | 4 residues | 41 | 0.000 | 0.000 | 0.024 | 0.024 |
| `--strict --max-evalue inf`, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf --max-rmsd 3.0`, structures | all sizes | 189 | 0.011 | 0.101 | 0.492 | 1.704 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | all sizes | 189 | 0.000 | 0.021 | 0.275 | 1.127 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 3 residues | 42 | 0.000 | 0.048 | 1.095 | 4.643 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 4 residues | 41 | 0.000 | 0.049 | 0.073 | 0.098 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 5 residues | 38 | 0.000 | 0.000 | 0.079 | 0.316 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 6 or more | 68 | 0.000 | 0.000 | 0.000 | 0.029 |

**Held-out split (554 sites).**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 554 | 0.009 | 0.076 | 0.255 | 0.255 |
| default, unrelated structures | all sizes | 554 | 0.002 | 0.022 | 0.094 | 0.094 |
| default, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 0.195 |
| default, unrelated structures | 4 residues | 134 | 0.000 | 0.060 | 0.194 | 0.194 |
| default, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.010 | 0.010 |
| default, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--fast`, structures | all sizes | 554 | 0.009 | 0.063 | 0.184 | 0.184 |
| `--fast`, unrelated structures | all sizes | 554 | 0.002 | 0.014 | 0.047 | 0.047 |
| `--fast`, unrelated structures | 3 residues | 128 | 0.008 | 0.023 | 0.078 | 0.078 |
| `--fast`, unrelated structures | 4 residues | 134 | 0.000 | 0.037 | 0.119 | 0.119 |
| `--fast`, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--fast`, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 554 | 0.009 | 0.076 | 0.255 | 0.957 |
| `--max-evalue inf`, unrelated structures | all sizes | 554 | 0.002 | 0.022 | 0.094 | 0.491 |
| `--max-evalue inf`, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 1.609 |
| `--max-evalue inf`, unrelated structures | 4 residues | 134 | 0.000 | 0.060 | 0.194 | 0.358 |
| `--max-evalue inf`, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.010 | 0.173 |
| `--max-evalue inf`, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, structures | all sizes | 554 | 0.004 | 0.049 | 0.186 | 0.706 |
| `--strict --max-evalue inf`, unrelated structures | all sizes | 554 | 0.002 | 0.016 | 0.087 | 0.444 |
| `--strict --max-evalue inf`, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 1.609 |
| `--strict --max-evalue inf`, unrelated structures | 4 residues | 134 | 0.000 | 0.037 | 0.172 | 0.299 |
| `--strict --max-evalue inf`, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf --max-rmsd 3.0`, structures | all sizes | 554 | 0.009 | 0.074 | 0.269 | 1.027 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | all sizes | 554 | 0.002 | 0.022 | 0.094 | 0.554 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 3 residues | 128 | 0.008 | 0.031 | 0.195 | 1.828 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 4 residues | 134 | 0.000 | 0.060 | 0.194 | 0.388 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 5 residues | 104 | 0.000 | 0.000 | 0.010 | 0.202 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 6 or more | 188 | 0.000 | 0.000 | 0.000 | 0.000 |

**All 743 sites.**

| Search | Sites | Searches | E ≤ 0.01 | E ≤ 0.1 | E ≤ 1 | E ≤ 10 |
|---|---|---:|---:|---:|---:|---:|
| predicted | | | 0.01 | 0.1 | 1 | 10 |
| default, structures | all sizes | 743 | 0.009 | 0.085 | 0.310 | 0.310 |
| default, unrelated structures | all sizes | 743 | 0.001 | 0.022 | 0.139 | 0.139 |
| default, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.412 | 0.412 |
| default, unrelated structures | 4 residues | 175 | 0.000 | 0.057 | 0.166 | 0.166 |
| default, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.028 | 0.028 |
| default, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--fast`, structures | all sizes | 743 | 0.008 | 0.063 | 0.187 | 0.187 |
| `--fast`, unrelated structures | all sizes | 743 | 0.001 | 0.012 | 0.048 | 0.048 |
| `--fast`, unrelated structures | 3 residues | 170 | 0.006 | 0.018 | 0.100 | 0.100 |
| `--fast`, unrelated structures | 4 residues | 175 | 0.000 | 0.034 | 0.097 | 0.097 |
| `--fast`, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.014 | 0.014 |
| `--fast`, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf`, structures | all sizes | 743 | 0.009 | 0.085 | 0.310 | 1.101 |
| `--max-evalue inf`, unrelated structures | all sizes | 743 | 0.001 | 0.022 | 0.139 | 0.633 |
| `--max-evalue inf`, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.412 | 2.294 |
| `--max-evalue inf`, unrelated structures | 4 residues | 175 | 0.000 | 0.057 | 0.166 | 0.291 |
| `--max-evalue inf`, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.028 | 0.204 |
| `--max-evalue inf`, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, structures | all sizes | 743 | 0.004 | 0.047 | 0.225 | 0.853 |
| `--strict --max-evalue inf`, unrelated structures | all sizes | 743 | 0.001 | 0.015 | 0.127 | 0.580 |
| `--strict --max-evalue inf`, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.412 | 2.294 |
| `--strict --max-evalue inf`, unrelated structures | 4 residues | 175 | 0.000 | 0.029 | 0.137 | 0.234 |
| `--strict --max-evalue inf`, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--strict --max-evalue inf`, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.000 |
| `--max-evalue inf --max-rmsd 3.0`, structures | all sizes | 743 | 0.009 | 0.081 | 0.326 | 1.199 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | all sizes | 743 | 0.001 | 0.022 | 0.140 | 0.700 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 3 residues | 170 | 0.006 | 0.035 | 0.418 | 2.524 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 4 residues | 175 | 0.000 | 0.057 | 0.166 | 0.320 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 5 residues | 142 | 0.000 | 0.000 | 0.028 | 0.232 |
| `--max-evalue inf --max-rmsd 3.0`, unrelated structures | 6 or more | 256 | 0.000 | 0.000 | 0.000 | 0.008 |
