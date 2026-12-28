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

{{table human |  | }}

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

{{archive 103:112}}

The positives are *homologues*. A tool that recognises the fold finds them without looking at the
site, and Foldseek does (98.8%). The figures say how well a search for a handful of residues recovers
a family, and how many unrelated structures it brings along. The cross-fold question is asked
separately in section 2.7.

### 2.2 Index over the 2,527 structures

{{line mcsa | Index builds}}

{{table mcsa |  | relabel}}

- v2.1's index is the size of v2.0's (107.1 MiB against 107.0): the pair window and the key layout
  are unchanged, and the new file format (`3DGIDX06`, one contiguous record per structure) costs
  nothing.
- The build uses half the memory (560 MiB against 1,191 MiB) and takes longer (3.2 s against 1.9 s).
  Records are now written to the file as each batch is hashed, in three phases; which phase the extra
  second goes to was not profiled.
- Folddisco's build takes 28.8 s and 7.7 GiB for an index three times the size.

### 2.3 All 743 sites

{{table mcsa | All 743 sites | nodup mark}}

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

{{table mcsa | (a) Multi-clan convergent EC numbers | nodup mark}}

**(b) Hinge enzymes** (26 sites, 25 with a positive).

{{table mcsa | (b) Hinge-split enzymes | nodup mark}}

**(c) Metal sites** (190 sites, 165 with a positive).

{{table mcsa | (c) Metalloenzymes | nodup mark merge}}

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

{{table mcsa | Development split (189 sites) | nodup mark}}

**Held-out split (554 sites, 491 with a positive, 1,647 positives).** Searched once, after the
freeze.

{{table mcsa | Held-out split (554 sites) | nodup mark}}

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

{{table mcsa | By the number of residues in the site (all sites) | mark}}

{{line mcsa | Sites: 170 of 3 residues}}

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

{{table mcsa | Ablations of v2.1, development split | }}

{{table mcsa | Ablations of v2.1, held-out split | }}

{{table mcsa | Ablations of v2.1, all sites | }}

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

{{table mcsa | 2.7 The same EC number in another fold, all sites | nodup mark}}

New in this report, the 421 structures are split by whether a residue-level match is chemically
possible at all: **2.7a**, the other entry's annotated site holds three or more residues of the
query's amino-acid types (122 structures); **2.7b**, it holds fewer, i.e. the same reaction with
different catalytic residues (299 structures). The split uses M-CSA annotations only and is computed
for every tool alike.

{{table mcsa | 2.7a (three or more residues of the query's amino acids in the annotated site) and 2.7b (fewer), all sites | nodup mark}}

{{line mcsa | Sites with other-fold structures of their EC number: 82}}

Development split:

{{table mcsa | 2.7a (three or more residues of the query's amino acids in the annotated site) and 2.7b (fewer), development split | nodup mark}}

{{line mcsa | Sites with other-fold structures of their EC number: 23}}

Held-out split:

{{table mcsa | 2.7a (three or more residues of the query's amino acids in the annotated site) and 2.7b (fewer), held-out split | nodup mark}}

{{line mcsa | Sites with other-fold structures of their EC number: 59}}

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

{{table mcsa | Wall time of one query process, 12 threads | mark}}

{{line mcsa | Sites whose counts differ between the counting pass and the timing pass}}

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

{{table mcsa | Mean chance matches per mirror-image search, development split (189) | only=^(predicted|default,|.--max-evalue\sinf.,)}}

**Held-out split (554 sites).**

{{table mcsa | Mean chance matches per mirror-image search, held-out split (554) | only=^(predicted|default,|.--max-evalue\sinf.,)}}

**All 743 sites.**

{{table mcsa | Mean chance matches per mirror-image search, all 743 sites | only=^(predicted|default,|.--max-evalue\sinf.,)}}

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

{{line human | Models:}}

{{table human | Models: | mark}}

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

{{table human | Query time over the 15 templates | mark}}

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

{{table human | The 15 templates, summed | mark}}

20,288 reviewed proteins. v2.0 rows are the laptop build: their TP and FP are the released ones for
the rigid and `--flexible` searches (1,786 / 591 and 1,807 / 3,055); `--partial auto` is 1,814 / 921
here and 1,813 / 922 as released; the sensitivity and AP columns depend on the E-value order and may
differ from the release in the last digit.

{{table human | The 15 templates, 20288 reviewed proteins | }}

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

{{table human | The tyrosine phosphatases (1BZC | mark}}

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

{{table human | E-value as a cut-off, every search, summed over the 15 templates | }}

At E ≤ 0.01, template by template:

{{table human | At E ≤ 0.01, by template | }}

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

{{table human | The imatinib pocket of 1IEP against 20288 proteins | mark}}

12 threads, mains power, load average 10.00 (1 min) at the start: the times of this table were taken
on the busiest machine of the whole evaluation.

By E-value, for every search (kinases / other proteins); released v2.0 from the archive:

{{table human | E-value as a cut-off in the kinase screen, every search | }}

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

{{table human | The giant proteins | mark}}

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

{{table human | A site deep inside each giant protein, searched for | }}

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

{{table holo |  | }}

**Leaked test pockets, by how the split was made** (five seeds each; an audit passes when no pocket
is leaked).

{{table holo | @2 | }}

{{line holo | largest RMSD of a site}}

{{line holo | largest RMSD of a hit}}

{{line holo | designated test pockets on which}}

{{line holo | audit-split wall per split}}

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

{{table mcsa | Mean chance matches per mirror-image search, development split (189) | }}

**Held-out split (554 sites).**

{{table mcsa | Mean chance matches per mirror-image search, held-out split (554) | }}

**All 743 sites.**

{{table mcsa | Mean chance matches per mirror-image search, all 743 sites | }}
