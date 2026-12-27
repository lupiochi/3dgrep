# 3dgrep on the whole human AlphaFold proteome

Tables written by `python3 -I bench/run_human_proteome_bench.py`; the summary is written by hand and kept by the script. Raw numbers: `bench/human_results.json` (not tracked).

<!-- hand:summary:begin (written by hand; human_report.py keeps this block) -->

## Summary

All 20,550 first models of the human AlphaFold proteome (10.9 million residues), on one laptop, 12 threads, AC power. Folddisco is the official binary with its defaults. Wins, ties and losses as measured:

**Index build: 3dgrep is faster and now bounded in memory; Folddisco's index is half the size.**

- 3dgrep builds in 37.4 s with a peak of 3.72 GiB; Folddisco takes 86.2 s and 13.08 GiB. That is 2.3 times faster in 3.5 times less memory.
- The bound is new in this milestone. The Milestone 9 indexer kept every key in memory and peaked at 11.48 GiB on this corpus, so the indexer now spills sorted runs of keys to temporary files once they pass `--key-memory` (default 512 MiB) and merges them. With `--key-memory 128` the peak is 2.11 GiB; build time does not get worse (33 to 37 s at every setting). Every setting writes the same bytes as the in-memory build.
- Loss: the 3dgrep index is 2,379 MiB (119 KiB per protein) against Folddisco's 1,139 MiB (57 KiB per protein).

**Query latency: 3dgrep is about 7 times faster.** Over the 12 M-CSA catalytic-site queries the whole command takes 155 ms at the median and 592 ms at the 95th percentile, against 1,121 ms and 4,014 ms for Folddisco; nearly all of 3dgrep's time is the search itself (150 ms and 587 ms). Peak memory of a query is 207 MiB against 1,171 MiB.

**Imatinib pocket of 1IEP: every protein 3dgrep returns is a kinase, and all ten known targets are among them.**

- 3dgrep returns 280 proteins in 15.3 s; all 280 are protein kinases, and ABL1, ABL2, DDR1, PDGFRB and PDGFRA are ranks 1 to 5 (DDR2 7, KIT 11, CSF1R 27, LCK 49, SRC 82).
- Folddisco returns 19,326 proteins in 17.4 s, which is nearly the whole proteome; its ranking is good at the top (246 kinases before the first non-kinase, all ten targets in the first 92) and it reaches all 491 human kinases, which 3dgrep does not: 211 kinases are not in 3dgrep's list at all. Folddisco ranks LCK (4) and CSF1R (16) higher than 3dgrep; 3dgrep ranks KIT, PDGFRA, PDGFRB and DDR1 higher. Run time is a tie.
- A limitation of the Milestone 10 binary that produced the tables below, fixed in Milestone 10B: with `--group` (residues matched by physicochemical class) this 28-residue pocket produces more seeds than the search's limit of 4,000,000 across 20,550 proteins, so that binary stopped early and returned nothing. It said so on standard error, but the answer was not usable at this scale. The `--group` rows of section 4 still show that run (0 hits). The current binary returns 384 proteins, 375 of them kinases, with all ten known targets, in 64.8 s; see the Milestone 10B addendum at the end of this summary.

**Confidence on predicted structures: `--plddt-weight` does not help; a hard floor does, a little.**

- `--plddt-weight` is neutral to slightly negative: over all 15 queries, false positives go from 501 to 510 and one positive is lost (1,777 to 1,776). It changes how a match is superposed, not whether disordered residues may be matched.
- Dropping matches that touch a residue with pLDDT below 50 removes 23 of the 501 false positives (every one that ran through a low-confidence stretch) and loses no positive: precision 0.780 to 0.788. A floor of 70 removes 76 but loses 4 positives, and in the kinase screen it loses 4 of the 10 known targets, so 70 is too strict.
- Because of that, 3dgrep gained `--min-plddt N` (also in the MCP search tools): residues below the floor are never matched. At 50 it gives exactly the numbers of the filter applied afterwards (478 false positives, 1,777 positives; kinase screen unchanged at 280 of 280). The floor of 50 was picked after reading these results on this corpus, so it is a finding of this report and not a held-out result; it is off by default.
- The low-confidence problem is smaller for 3dgrep than expected: only 23 of 501 false positives (4.6 %) are below pLDDT 50, although 27 % of all residues are. For Folddisco it is 2,558 of 19,019.

**Accuracy against UniProt annotations: 3dgrep is far more precise; Folddisco finds a few more members of three families.**

- All 15 queries, every residue matched (`--atoms func`): 1,777 of 1,917 positives with 501 false positives (precision 0.780). Folddisco: 1,813 positives with 19,019 false positives (precision 0.087), 38 times as many.
- With partial matches (`--partial auto`): 1,801 positives, 771 false positives. Folddisco still finds 12 more positives.
- Functional-tip atoms halve the false positives of `--atoms cacb` (997 to 501) at the same number of positives.
- Losses, by family: tyrosine phosphatase 3 of 37 (9 with partial matches) against Folddisco's 37 of 37; lysozyme C 2 of 6 (4) against 5; carbonic anhydrase 9 of 12 (10) against 12. On mean sensitivity up to the first false positive, 3dgrep's strict mode is behind Folddisco (0.484 against 0.524) and its partial mode ahead (0.548); on precision at K Folddisco is ahead of both (0.878 against 0.765 and 0.843).
- Development and held-out families are reported separately in section 5. The constants frozen in Milestone 9 (tip weight 0.2, miss penalty 0.35, strict matching by default) were not touched.

**Limits of this benchmark.** The 215 proteins too long for one AlphaFold model are represented by their first 1,400 residues only. Judging relies on UniProt's Pfam and active-site annotations, so an unannotated true site counts as a false positive. Two of the 12 families (thermolysin, class A beta-lactamase) have no human member, so every hit for them is a false positive by construction.

### Milestone 10B addendum: `1IEP --ligand STI --group` after rarity-ordered seeding

Added after the tables of this report were measured. Nothing else in this file was re-run; every table below is the Milestone 10 run as it was.

**What changed.** Up to Milestone 10 the search grew seeds query triplet by query triplet, in the order of the query, until it reached its limit of 4,000,000 seeds, and stopped there. A large `--group` pocket spent the whole limit on its first, most common triplets and returned nothing. Since Milestone 10B, when the seeds of all query triplets exceed the limit, the triplets are ordered by how many index entries they match and the rarest that fit under the limit are searched across every structure. The result is still marked as truncated, and the report says how many triplets were left out. A query under the limit runs exactly as before.

**What was measured.** The same query, the same grouped index (`human_groups.3dg`), the same 20,550 proteins and the same judging as section 4, by `python3 -I bench/check_group_seeding.py`, which runs the Milestone 10 binary (`bench/bin/3dgrep_m10`) and the current one side by side:

| `1IEP --ligand STI --group` | Milestone 10 binary (section 4) | Milestone 10B binary |
| --- | --- | --- |
| proteins returned | 0 | 384 |
| protein kinases among them | 0 | 375 (97.7 %) |
| known imatinib targets found | 0 / 10 | 10 / 10 |
| kinases before the first non-kinase | 0 | 343 |
| search complete | no, stopped at the seed limit | no, 243 query triplets left out |
| run time | 7.2 s | 64.8 s |
| peak memory | 491 MiB | 594 MiB |

- Ranks of the ten targets with `--group`: DDR1 1, ABL1 2, ABL2 3, PDGFRB 4, PDGFRA 5, DDR2 9, KIT 13, CSF1R 26, LCK 97, SRC 106.
- The first non-kinase is NPR2 at rank 344 (a guanylyl cyclase with a kinase-homology domain). Nine of the 384 proteins are not annotated as protein kinases.
- Against the exact search of this report (280 proteins, all kinases, 15.3 s), `--group` returns 375 of the 491 modelled kinases instead of 280, at the cost of nine non-kinases and about four times the run time. Folddisco still reaches all 491.
- The exact search is unchanged: the two binaries return the same 280 proteins, hit for hit.
- Still a limit: the answer is truncated. The 243 most common query triplets are not searched, so a protein that could only be reached through one of them is missed, and the search says so on standard error and in `--json`.

<!-- hand:summary:end -->

## 1. What was run

- date 2026-12-27; Darwin 27.2.0 arm64, Apple M4 Pro, 12 logical CPUs, 24.0 GiB of memory; Python 3.12.2
- **3dgrep** 0.1.0 (Blood, release build of this repository; blood 0.0.23 (#d1b78d0b, store vintage #ce5d0f30))
- **Folddisco** `c2da49dcce1f0492899166ba6a8963095b955583` (official macOS universal binary, `bench/bin/folddisco/`)
- **Corpus**: `UP000005640_9606_HUMAN_v6.tar` from the AlphaFold Protein Structure Database at EMBL-EBI (5.18 GB, SHA-256 `1de6f3d7df0373be…`, fetched 2026-12-27), fetched and unpacked by `bench/fetch_human_proteome.py`, which records what it kept in `bench/human_proteome_manifest.json`. The archive has 47172 members: 20550 first models in mmCIF (`AF-<accession>-F1-model_v6.cif.gz`), which are the corpus; 3036 further windows (`-F2`, `-F3`, ...) of the 215 proteins too long for one model, skipped; and the same 23586 models again in PDB format, skipped. For those 215 long proteins the corpus therefore holds the first 1,400 residues only.
- **20550 proteins, 10,858,487 residues**, 9.4 GiB of mmCIF; median length 412, longest 2699.
- **Annotations**: UniProtKB release 2026_04 (04-November-2026), the 20429 reviewed human entries, fetched by `bench/fetch_human_uniprot.py`. 20288 of the modelled proteins are reviewed entries and can be judged; 262 are not (hits on them are counted but not ranked); 141 reviewed entries have no model in the archive and cannot be found by any search here.
- **Confidence**: 27.4 % of all residues have pLDDT below 50 and 37.2 % below 70. The models keep pLDDT in two places, the `_ma_qa_metric_local` loop and the B-factor column of every atom (`_atom_site.B_iso_or_equiv`), which 3dgrep reads; on a sample of 24,903 residues (every 400th protein) the two differ on 0.

## 2. Building the index

20550 proteins, 12 threads, drawing from AC Power (100 % charge), Low Power Mode off. Wall time is the median of the completed builds, peak memory the largest resident size of any of them (`wait4`, and sampled once a second by the runner, which stops a build that passes its memory limit).

| build | wall s | peak GiB | index MiB | KiB / protein | builds | note |
| --- | --- | --- | --- | --- | --- | --- |
| 3dgrep of Milestone 9 (every key in memory) | 35.2 | 11.48 | 2379 | 119 | 1 of 1 | all keys in memory |
| 3dgrep `--key-memory 128` | 33.1 | 2.11 | 2379 | 119 | 1 of 1 | 39 temporary runs of keys |
| 3dgrep `--key-memory 2048` | 34.9 | 8.02 | 2379 | 119 | 1 of 1 | 4 temporary runs of keys |
| 3dgrep (default: `--key-memory 512`) | 37.4 | 3.72 | 2379 | 119 | 3 of 3 | 14 temporary runs of keys |
| 3dgrep `--groups` (also indexes physicochemical-group keys) | 69.5 | 3.98 | 3303 | 165 | 1 of 1 | 23 temporary runs of keys |
| Folddisco (default hash, 12 threads) | 86.2 | 13.08 | 1139 | 57 | 3 of 3 |  |

3dgrep's own account of the default build: `indexed 20550 structures (10858487 residues, 1001071620 triplets) into bench/human_afdb/index/human.3dg: 2.32 GiB in 37184.24 ms`.
Wall times of the three default builds: 37.5, 37.1, 37.4 s. Phases of the last: parse and hash 17.4 s, encode shards 19.8 s, write 0.0 s.

Every completed 3dgrep build without `--groups` (each memory limit, and the previous milestone's build where it finished) wrote the same bytes: SHA-256 `896d6c6483bd2a17…`.

## 3. Query latency

The 12 M-CSA catalytic-site queries against the whole proteome, 12 threads, drawing from AC Power (100 % charge), Low Power Mode off. Each query is run once and then 5 more times; a query's time is the median of those warm runs, and the table gives the median (p50), the 95th percentile and the largest over the 12 queries. *Process* is the wall time of the whole command, start to exit; *search* is 3dgrep's own timer around the search, without process start, argument parsing, reading the query structure or printing (Folddisco prints no such figure). *First run* is the median over the queries of the run that came first.

| tool | process p50 ms | p95 ms | max ms | search p50 ms | search p95 ms | first run ms | peak MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep, default (`--atoms func`, every residue) | 155.0 | 592.2 | 592.2 | 149.7 | 586.8 | 245 | 207 |
| 3dgrep `--atoms cacb` | 151.2 | 581.0 | 581.0 | 145.6 | 575.4 | 150 | 206 |
| 3dgrep `--partial auto` | 182.5 | 658.3 | 658.3 | 177.1 | 654.0 | 182 | 207 |
| Folddisco, default | 1121.1 | 4014.1 | 4014.1 | - | - | 1108 | 1171 |

Per query: process ms (matches printed).

| query | 3dgrep | 3dgrep_cacb | 3dgrep_auto | folddisco |
| --- | --- | --- | --- | --- |
| trypsin | 65 (324) | 63 (582) | 63 (324) | 488 (473) |
| subtilisin | 59 (9) | 57 (10) | 62 (133) | 452 (402) |
| papain | 111 (28) | 107 (33) | 121 (82) | 582 (554) |
| carbonic_anhydrase | 135 (12) | 132 (12) | 168 (16) | 731 (713) |
| thermolysin | 248 (10) | 242 (10) | 284 (34) | 4014 (4752) |
| carboxypeptidase_a | 370 (24) | 358 (24) | 420 (24) | 1141 (1064) |
| lysozyme_c | 133 (2) | 130 (4) | 146 (75) | 540 (517) |
| rnase_a | 65 (5) | 64 (8) | 71 (11) | 1264 (1164) |
| enolase | 175 (3) | 170 (3) | 197 (3) | 1413 (1155) |
| beta_lactamase_a | 592 (0) | 581 (0) | 658 (1) | 2391 (2388) |
| triosephosphate_isomerase | 225 (1) | 221 (1) | 244 (2) | 1101 (1032) |
| tyrosine_phosphatase | 516 (4) | 508 (4) | 595 (20) | 3313 (3857) |

## 4. The imatinib pocket of 1IEP against every human protein

`3dgrep query <index> --structure 1IEP.cif --ligand STI`: the residues of ABL1 within reach of imatinib in the crystal structure 1IEP are the query. The pocket 3dgrep takes is 28 residues: `A:LEU248, A:TYR253, A:VAL256, A:ALA269, A:VAL270, A:LYS271, A:GLU286, A:VAL289, A:MET290, A:ILE293, A:VAL299, A:ILE313, A:ILE314, A:THR315, A:GLU316, A:PHE317, A:MET318, A:GLY321, A:ASN322, A:PHE359, A:ILE360, A:HIS361, A:ARG362, A:LEU370, A:VAL379, A:ALA380, A:ASP381, A:PHE382`. 491 of the 20288 reviewed, modelled proteins belong to UniProt's protein kinase superfamily; those are counted as kinases below. A *protein hit* is a protein with at least one match; proteins are ranked by their best match. Times are the median of three runs after a first one, drawing from AC Power (100 % charge), Low Power Mode off.

| search | proteins hit | kinases | share | kinases before the first non-kinase | kinases in top 50 | in top 100 | known targets found | process ms | search ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3dgrep `--ligand STI`, default | 280 | 280 | 100.0 % | 280 | 50 | 100 | 10 / 10 | 15273 | 15266 |
| 3dgrep `--ligand STI --plddt-weight` | 280 | 280 | 100.0 % | 280 | 50 | 100 | 10 / 10 | 15543 | 15536 |
| 3dgrep `--ligand STI --atoms cacb` | 280 | 280 | 100.0 % | 280 | 50 | 100 | 10 / 10 | 15458 | 15451 |
| 3dgrep `--ligand STI --min-plddt 50` | 280 | 280 | 100.0 % | 280 | 50 | 100 | 10 / 10 | 15516 | 15509 |
| 3dgrep `--ligand STI --group` * | 0 | 0 | - | 0 | - | - | 0 / 10 | 7430 | 7422 |
| 3dgrep `--ligand STI --group --plddt-weight` * | 0 | 0 | - | 0 | - | - | 0 / 10 | 7432 | 7424 |
| Folddisco, default, the same residues | 19326 | 491 | 2.5 % | 246 | 50 | 100 | 10 / 10 | 17443 | - |

\* 3dgrep `--ligand STI --group` and 3dgrep `--ligand STI --group --plddt-weight`: the search stopped at its limit of 4,000,000 seeds before it had looked at every structure, and says so on standard error. With residues matched by physicochemical group, a pocket of this size produces more seeds than the limit across 20,550 proteins, so what these rows show is an incomplete search, not a finding about kinases. This was fixed after these tables were measured: see the Milestone 10B addendum at the end of the summary.

Rank of each kinase imatinib is known to bind (RMSD of its best match, residues matched, lowest pLDDT among them):

| gene | 3dgrep `--ligand STI`, default | 3dgrep `--ligand STI --plddt-weight` | 3dgrep `--ligand STI --atoms cacb` | 3dgrep `--ligand STI --min-plddt 50` | 3dgrep `--ligand STI --group` | 3dgrep `--ligand STI --group --plddt-weight` | Folddisco, default, the same residues |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ABL1 | 1 (0.66 Å, 24 res., pLDDT ≥ 84) | 1 (0.65 Å, 24 res., pLDDT ≥ 84) | 1 (0.54 Å, 24 res., pLDDT ≥ 84) | 1 (0.66 Å, 24 res., pLDDT ≥ 84) | not found | not found | 1 (3.48 Å, 28 res., pLDDT ≥ 67) |
| ABL2 | 2 (0.69 Å, 22 res., pLDDT ≥ 83) | 2 (0.69 Å, 22 res., pLDDT ≥ 83) | 2 (0.57 Å, 22 res., pLDDT ≥ 83) | 2 (0.69 Å, 22 res., pLDDT ≥ 83) | not found | not found | 2 (4.28 Å, 26 res., pLDDT ≥ 68) |
| KIT | 11 (0.67 Å, 15 res., pLDDT ≥ 57) | 10 (0.64 Å, 15 res., pLDDT ≥ 57) | 11 (0.56 Å, 15 res., pLDDT ≥ 57) | 11 (0.67 Å, 15 res., pLDDT ≥ 57) | not found | not found | 32 (8.68 Å, 25 res., pLDDT ≥ 27) |
| PDGFRA | 5 (0.90 Å, 18 res., pLDDT ≥ 62) | 5 (0.89 Å, 18 res., pLDDT ≥ 62) | 5 (0.63 Å, 18 res., pLDDT ≥ 62) | 5 (0.90 Å, 18 res., pLDDT ≥ 62) | not found | not found | 9 (6.07 Å, 25 res., pLDDT ≥ 62) |
| PDGFRB | 4 (0.88 Å, 18 res., pLDDT ≥ 58) | 4 (0.87 Å, 18 res., pLDDT ≥ 58) | 3 (0.56 Å, 18 res., pLDDT ≥ 58) | 4 (0.88 Å, 18 res., pLDDT ≥ 58) | not found | not found | 8 (5.01 Å, 23 res., pLDDT ≥ 49) |
| DDR1 | 3 (0.75 Å, 18 res., pLDDT ≥ 55) | 3 (0.68 Å, 18 res., pLDDT ≥ 55) | 4 (0.58 Å, 18 res., pLDDT ≥ 55) | 3 (0.75 Å, 18 res., pLDDT ≥ 55) | not found | not found | 5 (4.61 Å, 23 res., pLDDT ≥ 55) |
| DDR2 | 7 (0.68 Å, 16 res., pLDDT ≥ 76) | 7 (0.68 Å, 16 res., pLDDT ≥ 76) | 7 (0.47 Å, 16 res., pLDDT ≥ 76) | 7 (0.68 Å, 16 res., pLDDT ≥ 76) | not found | not found | 7 (5.85 Å, 24 res., pLDDT ≥ 47) |
| CSF1R | 27 (0.65 Å, 13 res., pLDDT ≥ 80) | 27 (0.64 Å, 13 res., pLDDT ≥ 80) | 25 (0.48 Å, 13 res., pLDDT ≥ 80) | 27 (0.65 Å, 13 res., pLDDT ≥ 80) | not found | not found | 16 (6.71 Å, 25 res., pLDDT ≥ 36) |
| LCK | 49 (0.57 Å, 12 res., pLDDT ≥ 91) | 49 (0.57 Å, 12 res., pLDDT ≥ 91) | 51 (0.49 Å, 12 res., pLDDT ≥ 91) | 49 (0.57 Å, 12 res., pLDDT ≥ 91) | not found | not found | 4 (4.64 Å, 24 res., pLDDT ≥ 75) |
| SRC | 82 (0.59 Å, 11 res., pLDDT ≥ 94) | 82 (0.59 Å, 11 res., pLDDT ≥ 94) | 82 (0.50 Å, 11 res., pLDDT ≥ 94) | 82 (0.59 Å, 11 res., pLDDT ≥ 94) | not found | not found | 92 (9.94 Å, 24 res., pLDDT ≥ 79) |

The first 25 proteins of 3dgrep `--ligand STI`, default:

| rank | gene | kinase | RMSD Å | residues matched | lowest pLDDT | family (UniProt) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | ABL1 | yes | 0.66 | 24 | 84 | Protein kinase superfamily, Tyr protein kinase family, ABL subfamily |
| 2 | ABL2 | yes | 0.69 | 22 | 83 | Protein kinase superfamily, Tyr protein kinase family, ABL subfamily |
| 3 | DDR1 | yes | 0.75 | 18 | 55 | Protein kinase superfamily, Tyr protein kinase family, Insulin recepto |
| 4 | PDGFRB | yes | 0.88 | 18 | 58 | Protein kinase superfamily, Tyr protein kinase family, CSF-1/PDGF rece |
| 5 | PDGFRA | yes | 0.90 | 18 | 62 | Protein kinase superfamily, Tyr protein kinase family, CSF-1/PDGF rece |
| 6 | CSK | yes | 0.59 | 17 | 88 | Protein kinase superfamily, Tyr protein kinase family, CSK subfamily |
| 7 | DDR2 | yes | 0.68 | 16 | 76 | Protein kinase superfamily, Tyr protein kinase family, Insulin recepto |
| 8 | FGFR1 | yes | 0.82 | 16 | 82 | Protein kinase superfamily, Tyr protein kinase family, Fibroblast grow |
| 9 | MATK | yes | 0.61 | 15 | 84 | Protein kinase superfamily, Tyr protein kinase family, CSK subfamily |
| 10 | KDR | yes | 0.67 | 15 | 77 | Protein kinase superfamily, Tyr protein kinase family, CSF-1/PDGF rece |
| 11 | KIT | yes | 0.67 | 15 | 57 | Protein kinase superfamily, Tyr protein kinase family, CSF-1/PDGF rece |
| 12 | TYRO3 | yes | 0.77 | 15 | 76 | Protein kinase superfamily, Tyr protein kinase family, AXL/UFO subfami |
| 13 | MUSK | yes | 0.84 | 15 | 69 | Protein kinase superfamily, Tyr protein kinase family |
| 14 | TXK | yes | 0.89 | 15 | 80 | Protein kinase superfamily, Tyr protein kinase family, TEC subfamily |
| 15 | ROS1 | yes | 0.65 | 14 | 79 | Protein kinase superfamily, Tyr protein kinase family, Insulin recepto |
| 16 | CLK3 | yes | 0.65 | 14 | 93 | Protein kinase superfamily, CMGC Ser/Thr protein kinase family, Lammer |
| 17 | GAK | yes | 0.68 | 14 | 89 | Protein kinase superfamily, Ser/Thr protein kinase family |
| 18 | FLT4 | yes | 0.69 | 14 | 82 | Protein kinase superfamily, Tyr protein kinase family, CSF-1/PDGF rece |
| 19 | FGFR4 | yes | 0.75 | 14 | 87 | Protein kinase superfamily, Tyr protein kinase family, Fibroblast grow |
| 20 | PTK2B | yes | 0.76 | 14 | 85 | Protein kinase superfamily, Tyr protein kinase family, FAK subfamily |
| 21 | AXL | yes | 0.77 | 14 | 73 | Protein kinase superfamily, Tyr protein kinase family, AXL/UFO subfami |
| 22 | FGFR2 | yes | 0.77 | 14 | 86 | Protein kinase superfamily, Tyr protein kinase family, Fibroblast grow |
| 23 | IGF1R | yes | 0.60 | 13 | 77 | Protein kinase superfamily, Tyr protein kinase family, Insulin recepto |
| 24 | FER | yes | 0.60 | 13 | 90 | Protein kinase superfamily, Tyr protein kinase family, Fes/fps subfami |
| 25 | INSR | yes | 0.61 | 13 | 72 | Protein kinase superfamily, Tyr protein kinase family, Insulin recepto |

3dgrep `--ligand STI`, default, with low-confidence matches removed afterwards:

| filter | proteins hit | kinases | share | kinases before the first non-kinase | known targets found |
| --- | --- | --- | --- | --- | --- |
| none | 280 | 280 | 100.0 % | 280 | 10 / 10 |
| only matches whose residues all have pLDDT ≥ 50 | 280 | 280 | 100.0 % | 280 | 10 / 10 |
| only matches whose residues all have pLDDT ≥ 70 | 266 | 266 | 100.0 % | 266 | 6 / 10 |

## 5. Confidence weighting on predicted structures

The catalytic triad, the zinc finger (four ligands, and three of the four) and the reference site of each of the 12 M-CSA families, searched against all 20288 reviewed, modelled human proteins. Every 3dgrep run uses the constants frozen in Milestone 9; `--atoms cacb`, `--atoms func` and `--atoms func --plddt-weight` require every query residue to be matched (`--partial strict`, the default), and the `--partial auto` runs are the calibrated partial mode. `--plddt-weight` gives a residue pair a weight between 0.25 (pLDDT ≤ 50) and 1 (pLDDT ≥ 95) in the superposition. The rows marked *pLDDT ≥ 50* and *≥ 70* are not separate searches: they are the hits of the run named, with every match dropped in which any matched residue has a lower pLDDT. Those two floors were named before any search. `--min-plddt 50` is the option added to 3dgrep after those rows were read, at the floor that lost no positive: residues of the indexed structures below the floor are never matched. It can differ from the filter applied afterwards in two ways: where a match is dropped, the search may find another match of the same protein on confident residues, and a partial match may leave the low-confidence residue out instead of being dropped.

### How a hit is judged

Fixed before the first search of the proteome, from UniProt alone:

- **Positives** of a family: reviewed human proteins that carry the family's Pfam accession (the membership rule of the Milestone 8 corpus) and have an active site annotated (`ACT_SITE`).
- **Neutral** (left out of the ranking): family members with no annotated active site (pseudo-enzymes and unannotated members: the residues may not be there to find), and members of the family UniProt puts the same motif in (trypsin and subtilisin for each other).
- **Triad queries** (the 1SGT triad, and the trypsin family's three-residue reference site): a hit on a positive counts only on its annotated charge-relay residues; a hit on any other protein with an annotated charge-relay triad is neutral when it lies on that triad and a false positive when not.
- **Zinc finger**: positives are the proteins with a C2H2-type zinc finger annotated, and a hit counts only inside one annotated finger; proteins with another kind of zinc finger, or the keyword `Zinc`, are neutral.
- **Everything else is a false positive**, including every hit of a family with no human member.
- A hit is **low-confidence** when the lowest pLDDT among the residues it matched is below 50.

Cells: positives found / positives · false positives (of which low-confidence) · sensitivity up to the first false positive · precision at K (K = number of positives) · rank of the first false positive.

**Every query residue matched**

| query | split | positives | `--atoms cacb` | `--atoms func` | `--atoms func --plddt-weight` | `--atoms func --min-plddt 50` | `--atoms func`, pLDDT ≥ 50 | `--atoms func`, pLDDT ≥ 70 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| serine_triad | - | 118 | 111/118 · 405 (20) · 0.25 · 0.86 · 31 | 112/118 · 185 (11) · 0.39 · 0.95 · 47 | 112/118 · 191 (14) · 0.39 · 0.95 · 47 | 112/118 · 174 (0) · 0.39 · 0.95 · 47 | 112/118 · 174 (0) · 0.39 · 0.95 · 47 | 112/118 · 152 (0) · 0.39 · 0.95 · 47 |
| zinc_finger_4 | - | 790 | 743/790 · 41 (1) · 0.02 · 0.94 · 16 | 744/790 · 36 (0) · 0.02 · 0.94 · 18 | 743/790 · 37 (0) · 0.02 · 0.94 · 17 | 744/790 · 36 (0) · 0.02 · 0.94 · 18 | 744/790 · 36 (0) · 0.02 · 0.94 · 18 | 742/790 · 36 (0) · 0.02 · 0.94 · 18 |
| zinc_finger_3 | - | 790 | 757/790 · 83 (1) · 0.01 · 0.95 · 5 | 755/790 · 60 (1) · 0.02 · 0.95 · 18 | 755/790 · 62 (1) · 0.02 · 0.95 · 14 | 755/790 · 59 (0) · 0.02 · 0.95 · 18 | 755/790 · 59 (0) · 0.02 · 0.95 · 18 | 753/790 · 53 (0) · 0.02 · 0.95 · 18 |
| trypsin | held out | 107 | 102/107 · 427 (22) · 0.05 · 0.94 · 6 | 102/107 · 190 (11) · 0.06 · 0.95 · 7 | 102/107 · 190 (12) · 0.06 · 0.95 · 7 | 102/107 · 179 (0) · 0.06 · 0.95 · 7 | 102/107 · 179 (0) · 0.06 · 0.95 · 7 | 102/107 · 155 (0) · 0.06 · 0.95 · 7 |
| subtilisin | held out | 11 | 9/11 · 1 (0) · 0.82 · 0.82 · 10 | 9/11 · 0 (0) · 0.82 · 0.82 · none | 9/11 · 0 (0) · 0.82 · 0.82 · none | 9/11 · 0 (0) · 0.82 · 0.82 · none | 9/11 · 0 (0) · 0.82 · 0.82 · none | 9/11 · 0 (0) · 0.82 · 0.82 · none |
| papain | held out | 11 | 11/11 · 22 (0) · 0.91 · 0.91 · 11 | 11/11 · 17 (0) · 0.73 · 0.91 · 9 | 11/11 · 17 (0) · 0.73 · 0.91 · 9 | 11/11 · 17 (0) · 0.73 · 0.91 · 9 | 11/11 · 17 (0) · 0.73 · 0.91 · 9 | 11/11 · 16 (0) · 0.73 · 0.91 · 9 |
| carbonic_anhydrase | held out | 12 | 9/12 · 0 (0) · 0.75 · 0.75 · none | 9/12 · 0 (0) · 0.75 · 0.75 · none | 9/12 · 0 (0) · 0.75 · 0.75 · none | 9/12 · 0 (0) · 0.75 · 0.75 · none | 9/12 · 0 (0) · 0.75 · 0.75 · none | 9/12 · 0 (0) · 0.75 · 0.75 · none |
| thermolysin | development | 0 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 | 0/0 · 10 (0) · 0.00 · 0.00 · 1 |
| carboxypeptidase_a | development | 21 | 21/21 · 2 (0) · 0.57 · 0.90 · 13 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 |
| lysozyme_c | held out | 6 | 2/6 · 2 (0) · 0.33 · 0.33 · 3 | 2/6 · 0 (0) · 0.33 · 0.33 · none | 2/6 · 0 (0) · 0.33 · 0.33 · none | 2/6 · 0 (0) · 0.33 · 0.33 · none | 2/6 · 0 (0) · 0.33 · 0.33 · none | 2/6 · 0 (0) · 0.33 · 0.33 · none |
| rnase_a | development | 9 | 5/9 · 3 (1) · 0.56 · 0.56 · 6 | 5/9 · 0 (0) · 0.56 · 0.56 · none | 5/9 · 0 (0) · 0.56 · 0.56 · none | 5/9 · 0 (0) · 0.56 · 0.56 · none | 5/9 · 0 (0) · 0.56 · 0.56 · none | 5/9 · 0 (0) · 0.56 · 0.56 · none |
| enolase | development | 4 | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none |
| beta_lactamase_a | held out | 0 | 0/0 · 0 (0) · 0.00 · 0.00 · none | 0/0 · 0 (0) · 0.00 · 0.00 · none | 0/0 · 0 (0) · 0.00 · 0.00 · none | 0/0 · 0 (0) · 0.00 · 0.00 · none | 0/0 · 0 (0) · 0.00 · 0.00 · none | 0/0 · 0 (0) · 0.00 · 0.00 · none |
| triosephosphate_isomerase | development | 1 | 1/1 · 0 (0) · 1.00 · 1.00 · none | 1/1 · 0 (0) · 1.00 · 1.00 · none | 1/1 · 0 (0) · 1.00 · 1.00 · none | 1/1 · 0 (0) · 1.00 · 1.00 · none | 1/1 · 0 (0) · 1.00 · 1.00 · none | 1/1 · 0 (0) · 1.00 · 1.00 · none |
| tyrosine_phosphatase | development | 37 | 3/37 · 1 (0) · 0.08 · 0.08 · 4 | 3/37 · 1 (0) · 0.05 · 0.08 · 3 | 3/37 · 1 (0) · 0.05 · 0.08 · 3 | 3/37 · 1 (0) · 0.05 · 0.08 · 3 | 3/37 · 1 (0) · 0.05 · 0.08 · 3 | 3/37 · 1 (0) · 0.05 · 0.08 · 3 |

**Partial matches allowed, and Folddisco**

| query | split | positives | `--partial auto` | `--partial auto --plddt-weight` | `--partial auto --min-plddt 50` | `--partial auto`, pLDDT ≥ 50 | `--partial auto`, pLDDT ≥ 70 | Folddisco, default |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| serine_triad | - | 118 | 112/118 · 185 (11) · 0.39 · 0.95 · 47 | 112/118 · 191 (14) · 0.39 · 0.95 · 47 | 112/118 · 174 (0) · 0.39 · 0.95 · 47 | 112/118 · 174 (0) · 0.39 · 0.95 · 47 | 112/118 · 152 (0) · 0.39 · 0.95 · 47 | 105/118 · 355 (103) · 0.19 · 0.88 · 24 |
| zinc_finger_4 | - | 790 | 755/790 · 131 (6) · 0.02 · 0.95 · 18 | 754/790 · 134 (7) · 0.02 · 0.95 · 17 | 755/790 · 125 (0) · 0.02 · 0.95 · 18 | 755/790 · 125 (0) · 0.02 · 0.95 · 18 | 755/790 · 112 (0) · 0.02 · 0.95 · 18 | 749/790 · 501 (156) · 0.01 · 0.95 · 9 |
| zinc_finger_3 | - | 790 | 755/790 · 60 (1) · 0.02 · 0.95 · 18 | 755/790 · 62 (1) · 0.02 · 0.95 · 14 | 755/790 · 59 (0) · 0.02 · 0.95 · 18 | 755/790 · 59 (0) · 0.02 · 0.95 · 18 | 753/790 · 53 (0) · 0.02 · 0.95 · 18 | 747/790 · 398 (153) · 0.02 · 0.94 · 13 |
| trypsin | held out | 107 | 102/107 · 190 (11) · 0.06 · 0.95 · 7 | 102/107 · 190 (12) · 0.06 · 0.95 · 7 | 102/107 · 179 (0) · 0.06 · 0.95 · 7 | 102/107 · 179 (0) · 0.06 · 0.95 · 7 | 102/107 · 155 (0) · 0.06 · 0.95 · 7 | 102/107 · 360 (104) · 0.13 · 0.92 · 15 |
| subtilisin | held out | 11 | 10/11 · 16 (1) · 0.91 · 0.91 · 11 | 10/11 · 14 (0) · 0.91 · 0.91 · 11 | 10/11 · 15 (0) · 0.91 · 0.91 · 11 | 10/11 · 15 (0) · 0.91 · 0.91 · 11 | 10/11 · 15 (0) · 0.91 · 0.91 · 11 | 10/11 · 386 (56) · 0.91 · 0.91 · 11 |
| papain | held out | 11 | 11/11 · 68 (1) · 0.73 · 0.91 · 9 | 11/11 · 67 (0) · 0.73 · 0.91 · 9 | 11/11 · 67 (0) · 0.73 · 0.91 · 9 | 11/11 · 67 (0) · 0.73 · 0.91 · 9 | 11/11 · 65 (0) · 0.73 · 0.91 · 9 | 11/11 · 539 (122) · 0.91 · 0.91 · 11 |
| carbonic_anhydrase | held out | 12 | 10/12 · 3 (0) · 0.83 · 0.83 · 11 | 10/12 · 3 (0) · 0.83 · 0.83 · 11 | 10/12 · 3 (0) · 0.83 · 0.83 · 11 | 10/12 · 3 (0) · 0.83 · 0.83 · 11 | 10/12 · 3 (0) · 0.83 · 0.83 · 11 | 12/12 · 696 (90) · 0.83 · 0.92 · 11 |
| thermolysin | development | 0 | 0/0 · 33 (0) · 0.00 · 0.00 · 1 | 0/0 · 33 (0) · 0.00 · 0.00 · 1 | 0/0 · 33 (0) · 0.00 · 0.00 · 1 | 0/0 · 33 (0) · 0.00 · 0.00 · 1 | 0/0 · 33 (0) · 0.00 · 0.00 · 1 | 0/0 · 4730 (512) · 0.00 · 0.00 · 1 |
| carboxypeptidase_a | development | 21 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 2 (0) · 0.81 · 0.95 · 18 | 21/21 · 1040 (108) · 0.33 · 0.90 · 8 |
| lysozyme_c | held out | 6 | 4/6 · 67 (1) · 0.67 · 0.67 · 5 | 4/6 · 66 (1) · 0.67 · 0.67 · 5 | 4/6 · 66 (0) · 0.67 · 0.67 · 5 | 4/6 · 66 (0) · 0.67 · 0.67 · 5 | 4/6 · 65 (0) · 0.67 · 0.67 · 5 | 5/6 · 510 (53) · 0.83 · 0.83 · 6 |
| rnase_a | development | 9 | 8/9 · 3 (0) · 0.89 · 0.89 · 9 | 8/9 · 3 (0) · 0.89 · 0.89 · 9 | 8/9 · 3 (0) · 0.89 · 0.89 · 9 | 8/9 · 3 (0) · 0.89 · 0.89 · 9 | 8/9 · 3 (0) · 0.89 · 0.89 · 9 | 9/9 · 1151 (189) · 0.89 · 0.89 · 9 |
| enolase | development | 4 | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 3/4 · 0 (0) · 0.75 · 0.75 · none | 4/4 · 1147 (215) · 0.75 · 0.75 · 4 |
| beta_lactamase_a | held out | 0 | 0/0 · 1 (0) · 0.00 · 0.00 · 1 | 0/0 · 1 (0) · 0.00 · 0.00 · 1 | 0/0 · 1 (0) · 0.00 · 0.00 · 1 | 0/0 · 1 (0) · 0.00 · 0.00 · 1 | 0/0 · 1 (0) · 0.00 · 0.00 · 1 | 0/0 · 2378 (366) · 0.00 · 0.00 · 1 |
| triosephosphate_isomerase | development | 1 | 1/1 · 1 (0) · 1.00 · 1.00 · 2 | 1/1 · 1 (0) · 1.00 · 1.00 · 2 | 1/1 · 1 (0) · 1.00 · 1.00 · 2 | 1/1 · 1 (0) · 1.00 · 1.00 · 2 | 1/1 · 1 (0) · 1.00 · 1.00 · 2 | 1/1 · 1030 (155) · 1.00 · 1.00 · 2 |
| tyrosine_phosphatase | development | 37 | 9/37 · 11 (0) · 0.05 · 0.24 · 3 | 9/37 · 11 (0) · 0.05 · 0.24 · 3 | 9/37 · 11 (0) · 0.05 · 0.24 · 3 | 9/37 · 11 (0) · 0.05 · 0.24 · 3 | 7/37 · 11 (0) · 0.05 · 0.19 · 3 | 37/37 · 3798 (176) · 0.00 · 0.62 · 1 |

### Totals

Sums over the queries of a group; the two means are over the queries of the group that have at least one positive (a family with no human member has no sensitivity to measure).

**The 3 motif queries** (3)

| search | positives found | false positives | of which pLDDT < 50 | pLDDT < 70 | positives found on pLDDT < 50 | precision | mean sensitivity to first FP | mean precision at K |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--atoms cacb` | 1611 / 1698 | 529 | 22 | 85 | 0 | 0.753 | 0.093 | 0.920 |
| `--atoms func` | 1611 / 1698 | 281 | 12 | 43 | 0 | 0.851 | 0.144 | 0.948 |
| `--atoms func --plddt-weight` | 1610 / 1698 | 290 | 15 | 53 | 0 | 0.847 | 0.142 | 0.947 |
| `--atoms func --min-plddt 50` | 1611 / 1698 | 269 | 0 | 31 | 0 | 0.857 | 0.144 | 0.948 |
| `--atoms func`, pLDDT ≥ 50 | 1611 / 1698 | 269 | 0 | 31 | 0 | 0.857 | 0.144 | 0.948 |
| `--atoms func`, pLDDT ≥ 70 | 1607 / 1698 | 241 | 0 | 0 | 0 | 0.870 | 0.144 | 0.946 |
| `--atoms func --plddt-weight`, pLDDT ≥ 50 | 1610 / 1698 | 275 | 0 | 38 | 0 | 0.854 | 0.142 | 0.947 |
| `--partial auto` | 1622 / 1698 | 376 | 18 | 62 | 0 | 0.812 | 0.144 | 0.951 |
| `--partial auto --plddt-weight` | 1621 / 1698 | 387 | 22 | 74 | 0 | 0.807 | 0.142 | 0.950 |
| `--partial auto --min-plddt 50` | 1622 / 1698 | 358 | 0 | 44 | 0 | 0.819 | 0.144 | 0.951 |
| `--partial auto`, pLDDT ≥ 50 | 1622 / 1698 | 358 | 0 | 44 | 0 | 0.819 | 0.144 | 0.951 |
| `--partial auto`, pLDDT ≥ 70 | 1620 / 1698 | 317 | 0 | 0 | 0 | 0.836 | 0.144 | 0.950 |
| Folddisco, default | 1601 / 1698 | 1254 | 412 | 548 | 0 | 0.561 | 0.073 | 0.921 |

**Development families** (6)

| search | positives found | false positives | of which pLDDT < 50 | pLDDT < 70 | positives found on pLDDT < 50 | precision | mean sensitivity to first FP | mean precision at K |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--atoms cacb` | 33 / 72 | 16 | 1 | 1 | 0 | 0.673 | 0.592 | 0.658 |
| `--atoms func` | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--atoms func --plddt-weight` | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--atoms func --min-plddt 50` | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--atoms func`, pLDDT ≥ 50 | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--atoms func`, pLDDT ≥ 70 | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--atoms func --plddt-weight`, pLDDT ≥ 50 | 33 / 72 | 13 | 0 | 0 | 0 | 0.717 | 0.634 | 0.668 |
| `--partial auto` | 42 / 72 | 50 | 0 | 0 | 0 | 0.457 | 0.700 | 0.767 |
| `--partial auto --plddt-weight` | 42 / 72 | 50 | 0 | 0 | 0 | 0.457 | 0.700 | 0.767 |
| `--partial auto --min-plddt 50` | 42 / 72 | 50 | 0 | 0 | 0 | 0.457 | 0.700 | 0.767 |
| `--partial auto`, pLDDT ≥ 50 | 42 / 72 | 50 | 0 | 0 | 0 | 0.457 | 0.700 | 0.767 |
| `--partial auto`, pLDDT ≥ 70 | 40 / 72 | 50 | 0 | 0 | 0 | 0.444 | 0.700 | 0.756 |
| Folddisco, default | 72 / 72 | 12896 | 1355 | 2786 | 1 | 0.006 | 0.594 | 0.833 |

**Held-out families** (6)

| search | positives found | false positives | of which pLDDT < 50 | pLDDT < 70 | positives found on pLDDT < 50 | precision | mean sensitivity to first FP | mean precision at K |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--atoms cacb` | 133 / 147 | 452 | 22 | 77 | 0 | 0.227 | 0.571 | 0.751 |
| `--atoms func` | 133 / 147 | 207 | 11 | 37 | 0 | 0.391 | 0.537 | 0.753 |
| `--atoms func --plddt-weight` | 133 / 147 | 207 | 12 | 37 | 0 | 0.391 | 0.537 | 0.753 |
| `--atoms func --min-plddt 50` | 133 / 147 | 196 | 0 | 26 | 0 | 0.404 | 0.537 | 0.753 |
| `--atoms func`, pLDDT ≥ 50 | 133 / 147 | 196 | 0 | 26 | 0 | 0.404 | 0.537 | 0.753 |
| `--atoms func`, pLDDT ≥ 70 | 133 / 147 | 171 | 0 | 0 | 0 | 0.438 | 0.537 | 0.753 |
| `--atoms func --plddt-weight`, pLDDT ≥ 50 | 133 / 147 | 195 | 0 | 25 | 0 | 0.405 | 0.537 | 0.753 |
| `--partial auto` | 137 / 147 | 345 | 14 | 42 | 0 | 0.284 | 0.638 | 0.854 |
| `--partial auto --plddt-weight` | 137 / 147 | 341 | 13 | 41 | 0 | 0.287 | 0.638 | 0.854 |
| `--partial auto --min-plddt 50` | 137 / 147 | 331 | 0 | 28 | 0 | 0.293 | 0.638 | 0.854 |
| `--partial auto`, pLDDT ≥ 50 | 137 / 147 | 331 | 0 | 28 | 0 | 0.293 | 0.638 | 0.854 |
| `--partial auto`, pLDDT ≥ 70 | 137 / 147 | 304 | 0 | 0 | 0 | 0.311 | 0.638 | 0.854 |
| Folddisco, default | 140 / 147 | 4869 | 791 | 1329 | 0 | 0.028 | 0.723 | 0.897 |

**All 12 families** (12)

| search | positives found | false positives | of which pLDDT < 50 | pLDDT < 70 | positives found on pLDDT < 50 | precision | mean sensitivity to first FP | mean precision at K |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--atoms cacb` | 166 / 219 | 468 | 23 | 78 | 0 | 0.262 | 0.582 | 0.705 |
| `--atoms func` | 166 / 219 | 220 | 11 | 37 | 0 | 0.430 | 0.585 | 0.710 |
| `--atoms func --plddt-weight` | 166 / 219 | 220 | 12 | 37 | 0 | 0.430 | 0.585 | 0.710 |
| `--atoms func --min-plddt 50` | 166 / 219 | 209 | 0 | 26 | 0 | 0.443 | 0.585 | 0.710 |
| `--atoms func`, pLDDT ≥ 50 | 166 / 219 | 209 | 0 | 26 | 0 | 0.443 | 0.585 | 0.710 |
| `--atoms func`, pLDDT ≥ 70 | 166 / 219 | 184 | 0 | 0 | 0 | 0.474 | 0.585 | 0.710 |
| `--atoms func --plddt-weight`, pLDDT ≥ 50 | 166 / 219 | 208 | 0 | 25 | 0 | 0.444 | 0.585 | 0.710 |
| `--partial auto` | 179 / 219 | 395 | 14 | 42 | 0 | 0.312 | 0.669 | 0.811 |
| `--partial auto --plddt-weight` | 179 / 219 | 391 | 13 | 41 | 0 | 0.314 | 0.669 | 0.811 |
| `--partial auto --min-plddt 50` | 179 / 219 | 381 | 0 | 28 | 0 | 0.320 | 0.669 | 0.811 |
| `--partial auto`, pLDDT ≥ 50 | 179 / 219 | 381 | 0 | 28 | 0 | 0.320 | 0.669 | 0.811 |
| `--partial auto`, pLDDT ≥ 70 | 177 / 219 | 354 | 0 | 0 | 0 | 0.333 | 0.669 | 0.805 |
| Folddisco, default | 212 / 219 | 17765 | 2146 | 4115 | 1 | 0.012 | 0.659 | 0.865 |

**All 15 queries** (15)

| search | positives found | false positives | of which pLDDT < 50 | pLDDT < 70 | positives found on pLDDT < 50 | precision | mean sensitivity to first FP | mean precision at K |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--atoms cacb` | 1777 / 1917 | 997 | 45 | 163 | 0 | 0.641 | 0.469 | 0.754 |
| `--atoms func` | 1777 / 1917 | 501 | 23 | 80 | 0 | 0.780 | 0.484 | 0.765 |
| `--atoms func --plddt-weight` | 1776 / 1917 | 510 | 27 | 90 | 0 | 0.777 | 0.483 | 0.765 |
| `--atoms func --min-plddt 50` | 1777 / 1917 | 478 | 0 | 57 | 0 | 0.788 | 0.484 | 0.765 |
| `--atoms func`, pLDDT ≥ 50 | 1777 / 1917 | 478 | 0 | 57 | 0 | 0.788 | 0.484 | 0.765 |
| `--atoms func`, pLDDT ≥ 70 | 1773 / 1917 | 425 | 0 | 0 | 0 | 0.807 | 0.484 | 0.765 |
| `--atoms func --plddt-weight`, pLDDT ≥ 50 | 1776 / 1917 | 483 | 0 | 63 | 0 | 0.786 | 0.483 | 0.765 |
| `--partial auto` | 1801 / 1917 | 771 | 32 | 104 | 0 | 0.700 | 0.548 | 0.843 |
| `--partial auto --plddt-weight` | 1800 / 1917 | 778 | 35 | 115 | 0 | 0.698 | 0.548 | 0.843 |
| `--partial auto --min-plddt 50` | 1801 / 1917 | 739 | 0 | 72 | 0 | 0.709 | 0.548 | 0.843 |
| `--partial auto`, pLDDT ≥ 50 | 1801 / 1917 | 739 | 0 | 72 | 0 | 0.709 | 0.548 | 0.843 |
| `--partial auto`, pLDDT ≥ 70 | 1797 / 1917 | 671 | 0 | 0 | 0 | 0.728 | 0.548 | 0.839 |
| Folddisco, default | 1813 / 1917 | 19019 | 2558 | 4663 | 1 | 0.087 | 0.524 | 0.878 |

Queries where `--plddt-weight` changed the count of positives, of false positives, or either metric under `--atoms func`: serine_triad (112/185 → 112/191 positives/false positives, sensitivity to first FP 0.39 → 0.39); zinc_finger_4 (744/36 → 743/37 positives/false positives, sensitivity to first FP 0.02 → 0.02); zinc_finger_3 (755/60 → 755/62 positives/false positives, sensitivity to first FP 0.02 → 0.02).

Matches on proteins UniProt has not reviewed, left out above: 101 over the 15 `--atoms func` runs.

First false positive of each `--atoms func` run:

| query | rank | protein | kind | RMSD Å | lowest pLDDT |
| --- | --- | --- | --- | --- | --- |
| serine_triad | 47 | Q9P0G3 | fp off-site | 0.19 | 97 |
| zinc_finger_4 | 18 | Q8IXZ3 | fp off-site | 0.27 | 76 |
| zinc_finger_3 | 18 | P52743 | fp off-site | 0.16 | 74 |
| trypsin | 7 | Q9P0G3 | fp off-site | 0.14 | 97 |
| papain | 9 | Q13867 | fp other | 0.23 | 98 |
| thermolysin | 1 | O75844 | fp other | 0.42 | 93 |
| carboxypeptidase_a | 18 | Q96HD9 | fp other | 0.53 | 98 |
| tyrosine_phosphatase | 3 | Q16667 | fp other | 0.80 | 96 |

## 6. Commands

Index:

    BLOOD_THREADS=12 bench/bin/3dgrep_m9 index bench/human_afdb/cif --out bench/human_afdb/index/human_m9.3dg
    BLOOD_THREADS=12 3dgrep index bench/human_afdb/cif --out bench/human_afdb/index/human_k128.3dg --key-memory 128
    BLOOD_THREADS=12 3dgrep index bench/human_afdb/cif --out bench/human_afdb/index/human_k2048.3dg --key-memory 2048
    BLOOD_THREADS=12 3dgrep index bench/human_afdb/cif --out bench/human_afdb/index/human.3dg
    BLOOD_THREADS=12 3dgrep index bench/human_afdb/cif --out bench/human_afdb/index/human_groups.3dg --groups
    bench/bin/folddisco/bin/folddisco index -p bench/human_afdb/cif -i bench/human_afdb/index/folddisco/index -t 12

Queries (one of each kind):

    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/mcsa_trypsin/1PQ5.cif --residues A:56,A:99,A:195 --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/mcsa_trypsin/1PQ5.cif --residues A:56,A:99,A:195 --atoms cacb --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/mcsa_trypsin/1PQ5.cif --residues A:56,A:99,A:195 --partial auto --max-hits 1000000 --json
    bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/mcsa_trypsin/1PQ5.cif -q A56,A99,A195 -i bench/human_afdb/index/folddisco/index -t 12 --per-structure --header
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --plddt-weight --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --atoms cacb --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --min-plddt 50 --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human_groups.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --group --max-hits 1000000 --json
    BLOOD_THREADS=12 3dgrep query bench/human_afdb/index/human_groups.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --group --plddt-weight --max-hits 1000000 --json
    bench/bin/folddisco/bin/folddisco query -p bench/data_1k/structures/kinase/1IEP.cif -q A248,A253,A256,A269,A270,A271,A286,A289,A290,A293,A299,A313,A314,A315,A316,A317,A318,A321,A322,A359,A360,A361,A362,A370,A379,A380,A381,A382 -i bench/human_afdb/index/folddisco/index -t 12 --per-structure --header
