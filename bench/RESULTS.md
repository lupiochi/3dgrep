# 3dgrep benchmark results

Written by `python3 -I bench/run_benchmark.py`; do not edit outside the last section, the next run replaces everything else. Raw numbers: `bench/results.json` (not tracked).

- date: 2026-12-26
- machine: Darwin 27.2.0 arm64, Apple M4 Pro, 12 logical CPUs; Python 3.12.2
- 3dgrep 0.1.0, built in release mode with blood 0.0.23 (#d1b78d0b, store vintage #ce5d0f30)
- corpus: 256 structures from the RCSB PDB, pinned by SHA-256 in `bench/manifest.json`: serine_pa 13, serine_sb 12, hydrolase_sc 8, zinc_finger 25, kinase 20, decoy 178

## Headline

|  | result |
| --- | --- |
| index, default | 249.5 MiB (0.97 MiB / structure), built in 6.24 s, peak RSS 1529.6 MiB |
| index, `--groups` | 406.7 MiB (1.59 MiB / structure), built in 13.55 s, peak RSS 2636.2 MiB |
| serine triad (1SGT) | PA clan 13/13, SB clan (convergent) 12/12; 6 false positives, precision 81%, recall 100%, F1 0.89, sensitivity up to the 1st false positive 0.96; search p50 1.08 ms, p95 1.23 ms; whole process p50 6.12 ms, p95 6.32 ms |
| zinc finger, 4 residues (1G2F) | 25/25 found, 0 other structures; precision 100%, recall 100%; search p50 7.67 ms, p95 7.72 ms; whole process p50 13.26 ms, p95 13.49 ms |
| zinc finger, 3 residues (1G2F) | 25/25 found, 1 other structures; precision 96%, recall 100%; search p50 3.11 ms, p95 3.16 ms; whole process p50 8.64 ms, p95 8.85 ms |
| kinase pocket, 1IEP + STI, exact | 14/20 kinases, 0 other structures; precision 100%, recall 70%; precision@20 of the ranking 0.95; search p50 225.2 ms, p95 237.6 ms; whole process p50 232.3 ms, p95 244.4 ms |
| kinase pocket, 1IEP + STI, `--group` | 19/20 kinases, 1 other structures; precision 95%, recall 95%; precision@20 of the ranking 0.95; search p50 1035.9 ms, p95 1059.5 ms; whole process p50 1044.1 ms, p95 1067.8 ms |
| kinase pocket, 1ATP + ATP, exact | 11/20 kinases, 0 other structures; precision 100%, recall 55%; precision@20 of the ranking 1.00; search p50 246.2 ms, p95 255.8 ms; whole process p50 252.8 ms, p95 262.4 ms |
| kinase pocket, 1ATP + ATP, `--group` | 10/20 kinases, 3 other structures; precision 77%, recall 50%; precision@20 of the ranking 0.60; search p50 960.6 ms, p95 972.4 ms; whole process p50 968.2 ms, p95 979.9 ms |

## How to read the numbers

- **Truth** is annotation, not 3dgrep: a structure belongs to a set when its CATH superfamily or Pfam family says so (`bench/fetch_benchmark.py`). The best hit of a structure stands for it (*structure level*; the rules are in `bench/scoring.py`). Precision = positives found / all structures with a hit; recall = positives found / positives. A control structure with a hit is a false positive, and so is a positive structure whose best hit is beside its known site (known for the serine proteases only).
- **Sensitivity up to the 1st false positive** is the share of the positives ranked ahead of the first false positive, in 3dgrep's order (lowest RMSD first; for `--ligand`, most residues matched first).
- Each query's own structure is in the corpus and is one of its positives; the column "recall without the query's own structure" leaves it out.
- **precision@K** ranks structures by their first hit in 3dgrep's order and takes K = the number of positives.
- **process** time is the whole `3dgrep query` process, measured from outside: it includes starting up, mapping the index file and parsing the query structure. **search** time is 3dgrep's own timer around the search. The index is memory-mapped, so the **first** run of a command also pays for reading the index pages it touches from disk, as far as they are not in the operating system's file cache; that cache was not emptied (it needs root), so "first" is a lower bound of a cold start, not a measurement of one.
- Warm figures are over 10 runs; with so few, p95 (nearest rank) is the slowest run.
- Peak RSS is `ru_maxrss` of the one child process, from `wait4`.
- The default pocket coverage (0.3) and the seed budget were chosen while looking at this same corpus (see the last section), so the kinase numbers are a fit to it, not a held-out test.

## Indexing

| index | structures | residues | triplets | `.3dg` size | MiB / structure | wall time | peak RSS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| default | 256 | 74,128 | 11,590,763 | 249.5 MiB | 0.97 | 6.24 s | 1529.6 MiB |
| `--groups` | 256 | 74,128 | 23,181,526 | 406.7 MiB | 1.59 | 13.55 s | 2636.2 MiB |

    3dgrep index bench/data/structures --out bench/bench.3dg

    3dgrep index bench/data/structures --out bench/bench_groups.3dg --groups

## Query latency and work done

| query | variant | residues | first: process ms | first: search ms | warm process mean | p50 | p95 | warm search p50 | p95 | probes | seeds | structures voted | alignments scored | hits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `serine_triad` | default options | 3 | 7.99 | 1.51 | 6.11 | 6.12 | 6.32 | 1.08 | 1.23 | 128 | 44 | 34 | 35 | 35 |
| `serine_triad` | `--max-rmsd 1.0` | 3 | 6.99 | 1.06 | 6.50 | 6.50 | 6.74 | 1.05 | 1.10 | 128 | 44 | 34 | 35 | 29 |
| `serine_triad` | `--group` (physicochemical groups: Asp and Glu are one class) | 3 | 10.81 | 5.37 | - | - | - | - | - | 256 | 355 | 143 | 204 | 204 |
| `zinc_finger_4` | default options | 4 | 13.31 | 7.81 | 13.23 | 13.26 | 13.49 | 7.67 | 7.72 | 1,024 | 835 | 32 | 130 | 107 |
| `zinc_finger_3` | default options | 3 | 8.88 | 3.15 | 8.67 | 8.64 | 8.85 | 3.11 | 3.16 | 256 | 202 | 26 | 187 | 185 |
| `kinase_imatinib` | exact residue types, default coverage (0.3) | 28 | 231.5 | 225.5 | 235.6 | 232.3 | 244.4 | 225.2 | 237.6 | 47,104 | 22,386 | 255 | 5,014 | 26 |
| `kinase_imatinib` | `--group`, default coverage (0.3) | 28 | 1038.6 | 1030.9 | 1046.2 | 1044.1 | 1067.8 | 1035.9 | 1059.5 | 99,072 | 2,091,251 | 256 | 6,144 | 33 |
| `kinase_imatinib` | exact, `--coverage 0.1`: every candidate, for the ranking | 28 | 261.8 | 244.3 | - | - | - | - | - | 47,104 | 22,386 | 255 | 5,014 | 4840 |
| `kinase_imatinib` | `--group --coverage 0.1`: every candidate, for the ranking | 28 | 1101.1 | 1080.5 | - | - | - | - | - | 99,072 | 2,091,251 | 256 | 6,144 | 5770 |
| `kinase_imatinib` | exact, `--coverage 1`: the whole pocket must match | 28 | 349.3 | 341.3 | - | - | - | - | - | 47,104 | 22,386 | 255 | 11 | 11 |
| `kinase_imatinib` | `--group --coverage 1`: the whole pocket must match | 28 | 20662.2 | 20653.1 | - | - | - | - | - | 99,072 | 2,091,251 | 256 | 11 | 11 |
| `kinase_atp` | exact residue types, default coverage (0.3) | 29 | 259.2 | 251.1 | 253.5 | 252.8 | 262.4 | 246.2 | 255.8 | 79,360 | 25,910 | 256 | 5,138 | 13 |
| `kinase_atp` | `--group`, default coverage (0.3) | 29 | 976.7 | 968.9 | 968.8 | 968.2 | 979.9 | 960.6 | 972.4 | 118,016 | 1,895,422 | 256 | 6,144 | 16 |
| `kinase_atp` | exact, `--coverage 0.1`: every candidate, for the ranking | 29 | 271.3 | 254.8 | - | - | - | - | - | 79,360 | 25,910 | 256 | 5,138 | 4897 |
| `kinase_atp` | `--group --coverage 0.1`: every candidate, for the ranking | 29 | 1022.0 | 1003.2 | - | - | - | - | - | 118,016 | 1,895,422 | 256 | 6,144 | 5713 |
| `kinase_atp` | exact, `--coverage 1`: the whole pocket must match | 29 | 240.2 | 232.9 | - | - | - | - | - | 79,360 | 25,910 | 256 | 1 | 1 |
| `kinase_atp` | `--group --coverage 1`: the whole pocket must match | 29 | 15898.8 | 15890.6 | - | - | - | - | - | 118,016 | 1,895,422 | 256 | 1 | 1 |

## Retrieval accuracy

| query | variant | positives found | false positives (structures) | precision | recall | recall without the query's own structure | F1 | precision@K | average precision | sensitivity up to the 1st false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `serine_triad` | default options | 25/25 | 6 | 81% | 100% | 100% | 0.89 | 0.96 (K=25) | 1.00 | 0.96 (24/25; then 1LPB at 0.849 Å) |
| `serine_triad` | `--max-rmsd 1.0` | 25/25 | 1 | 96% | 100% | 100% | 0.98 | 0.96 (K=25) | 1.00 | 0.96 (24/25; then 1LPB at 0.849 Å) |
| `serine_triad` | `--group` (physicochemical groups: Asp and Glu are one class) | 24/25 | 79 | 23% | 96% | 96% | 0.38 | 0.52 (K=25) | 0.69 | 0.48 (12/25; then 2GLI at 0.534 Å) |
| `zinc_finger_4` | default options | 25/25 | 0 | 100% | 100% | 100% | 1.00 | 1.00 (K=25) | 1.00 | 1.00 (25/25; no false positive) |
| `zinc_finger_3` | default options | 25/25 | 1 | 96% | 100% | 100% | 0.98 | 1.00 (K=25) | 1.00 | 1.00 (25/25; then 5YZP at 0.805 Å) |
| `kinase_imatinib` | exact residue types, default coverage (0.3) | 14/20 | 0 | 100% | 70% | 68% | 0.82 | 0.70 (K=20) | 0.70 | 0.70 (14/20; no false positive) |
| `kinase_imatinib` | `--group`, default coverage (0.3) | 19/20 | 1 | 95% | 95% | 95% | 0.95 | 0.95 (K=20) | 0.95 | 0.95 (19/20; then 5TC6 at 0.969 Å) |
| `kinase_imatinib` | exact, `--coverage 0.1`: every candidate, for the ranking | 20/20 | 231 | 8% | 100% | 100% | 0.15 | 0.95 (K=20) | 0.97 | 0.95 (19/20; then 3H05 at 0.970 Å) |
| `kinase_imatinib` | `--group --coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 100% | 0.14 | 0.95 (K=20) | 1.00 | 0.95 (19/20; then 5TC6 at 0.969 Å) |
| `kinase_imatinib` | exact, `--coverage 1`: the whole pocket must match | 4/20 | 0 | 100% | 20% | 16% | 0.33 | 0.20 (K=20) | 0.20 | 0.20 (4/20; no false positive) |
| `kinase_imatinib` | `--group --coverage 1`: the whole pocket must match | 4/20 | 0 | 100% | 20% | 16% | 0.33 | 0.20 (K=20) | 0.20 | 0.20 (4/20; no false positive) |
| `kinase_atp` | exact residue types, default coverage (0.3) | 11/20 | 0 | 100% | 55% | 53% | 0.71 | 0.55 (K=20) | 0.55 | 0.55 (11/20; no false positive) |
| `kinase_atp` | `--group`, default coverage (0.3) | 10/20 | 3 | 77% | 50% | 47% | 0.61 | 0.50 (K=20) | 0.50 | 0.50 (10/20; then 4CDP at 1.009 Å) |
| `kinase_atp` | exact, `--coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 100% | 0.14 | 1.00 (K=20) | 1.00 | 1.00 (20/20; then 3EST at 1.254 Å) |
| `kinase_atp` | `--group --coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 100% | 0.14 | 0.60 (K=20) | 0.66 | 0.50 (10/20; then 4CDP at 1.009 Å) |
| `kinase_atp` | exact, `--coverage 1`: the whole pocket must match | 1/20 | 0 | 100% | 5% | 0% | 0.10 | 0.05 (K=20) | 0.05 | 0.05 (1/20; no false positive) |
| `kinase_atp` | `--group --coverage 1`: the whole pocket must match | 1/20 | 0 | 100% | 5% | 0% | 0.10 | 0.05 (K=20) | 0.05 | 0.05 (1/20; no false positive) |

## Serine protease triad

`3dgrep query bench/bench.3dg -s 1SGT.cif -r A:57,A:102,A:195` (Streptomyces griseus trypsin, His57 / Asp102 / Ser195). Positives: every structure of the PA and SB clan sets. The SC clan set (α/β hydrolases, whose triad is arranged the other way round) is a control: **a hit on a control structure is a false positive**, unless it is exactly on the hydrogen-bonded catalytic triad of that structure, found independently below; such a hit would be neutral, and none occurs. A hit on a positive structure beside its known triad is a false positive too. *Structure level*: the best hit of each structure stands for it.

| options | PA clan found | SB clan found (convergent) | PA RMSD Å min / median / max | SB RMSD Å min / median / max | false positives (structures) | precision | recall | F1 | precision@25 | sensitivity up to the 1st false positive | lowest-RMSD false positive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| default (`--max-rmsd 1.5`) | 13/13 | 12/12 | 0.000 / 0.178 / 0.591 | 0.770 / 0.796 / 0.886 | 6 | 81% | 100% | 0.89 | 0.96 | 0.96 (24/25; then 1LPB at 0.849 Å) | 1LPB at 0.849 Å (B:HIS75 B:ASP105 B:SER110) |
| `--max-rmsd 1.0` | 13/13 | 12/12 | 0.000 / 0.178 / 0.591 | 0.770 / 0.796 / 0.886 | 1 | 96% | 100% | 0.98 | 0.96 | 0.96 (24/25; then 1LPB at 0.849 Å) | 1LPB at 0.849 Å (B:HIS75 B:ASP105 B:SER110) |
| `--group` | 13/13 | 11/12 | 0.000 / 0.178 / 0.591 | 0.770 / 0.794 / 0.886 | 79 | 23% | 96% | 0.38 | 0.52 | 0.48 (12/25; then 2GLI at 0.534 Å) | 2GLI at 0.534 Å (A:HIS220 A:ASP216 A:CYS202) |

Match level (every hit counted; a homodimer whose two chains both match gives two hits):

| options | hits | on a positive structure | of those, further hits of a structure already found | false: beside the known site of a positive | false: on a control structure | false: on any other structure | neutral | precision over hits | true hits ahead of the first false one |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| default (`--max-rmsd 1.5`) | 35 | 28 | 3 | 0 | 2 | 5 | 0 | 80% | 27 |
| `--max-rmsd 1.0` | 29 | 28 | 3 | 0 | 1 | 0 | 0 | 97% | 27 |
| `--group` | 204 | 28 | 3 | 28 | 9 | 139 | 0 | 14% | 15 |

No hydrogen-bonded triad was found in 1TON (see the table below), so hits on it are judged by the structure alone.

Best hit of each positive structure (default options):

| structure | set | RMSD Å | hits | residues matched |
| --- | --- | --- | --- | --- |
| 1ARB | serine_pa | 0.094 | 1 | A:HIS57 A:ASP113 A:SER194 |
| 1HCG | serine_pa | 0.393 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 1HNE | serine_pa | 0.361 | 1 | E:HIS57 E:ASP102 E:SER195 |
| 1PPB | serine_pa | 0.334 | 1 | H:HIS57 H:ASP102 H:SER195 |
| 1SGT | serine_pa | 0.000 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 1TON | serine_pa | 0.591 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 1TRN | serine_pa | 0.155 | 2 | B:HIS57 B:ASP102 B:SER195 |
| 2ALP | serine_pa | 0.204 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 2PTN | serine_pa | 0.137 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 3EST | serine_pa | 0.223 | 1 | A:HIS57 A:ASP102 A:SER195 |
| 3RP2 | serine_pa | 0.141 | 2 | B:HIS57 B:ASP102 B:SER195 |
| 3SGB | serine_pa | 0.149 | 1 | E:HIS57 E:ASP102 E:SER195 |
| 4CHA | serine_pa | 0.178 | 2 | B:HIS57 B:ASP102 C:SER195 |
| 1BH6 | serine_sb | 0.782 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1CSE | serine_sb | 0.842 | 1 | E:HIS64 E:ASP32 E:SER221 |
| 1GCI | serine_sb | 0.794 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1IC6 | serine_sb | 0.802 | 1 | A:HIS69 A:ASP39 A:SER224 |
| 1MEE | serine_sb | 0.827 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1SBT | serine_sb | 0.886 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1SCA | serine_sb | 0.790 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1ST3 | serine_sb | 0.819 | 1 | A:HIS62 A:ASP32 A:SER215 |
| 1SVN | serine_sb | 0.799 | 1 | A:HIS64 A:ASP32 A:SER221 |
| 1THM | serine_sb | 0.772 | 1 | A:HIS71 A:ASP38 A:SER225 |
| 2PRK | serine_sb | 0.773 | 1 | A:HIS69 A:ASP39 A:SER224 |
| 2TEC | serine_sb | 0.770 | 1 | E:HIS71 E:ASP38 E:SER225 |

False positives at structure level (default options), in rank order:

| structure | set | why | RMSD Å | residues matched |
| --- | --- | --- | --- | --- |
| 1LPB | hydrolase_sc | control | 0.849 | B:HIS75 B:ASP105 B:SER110 |
| 1RK6 | decoy | other | 1.066 | A:HIS67 A:ASP366 A:SER249 |
| 4EXJ | decoy | other | 1.123 | A:HIS81 A:ASP78 A:SER86 |
| 2GTI | decoy | other | 1.168 | A:HIS66 A:ASP155 A:SER62 |
| 3NZT | decoy | other | 1.213 | A:HIS82 A:ASP84 A:SER29 |
| 4U5U | decoy | other | 1.268 | A:HIS262 A:ASP264 A:SER271 |

### The α/β-hydrolase control and the handedness of the triad

The catalytic triad of each structure was found again without 3dgrep, from side-chain hydrogen bonds (Ser OG and an Asp/Glu carboxylate oxygen within 4 Å of the two ring nitrogens of one His), and its six CA and CB atoms were superposed on the query's in this script: once as they are (*proper*: rotation and translation only, what 3dgrep allows) and once after mirroring them (*mirror*). The last two columns say whether 3dgrep reported exactly that triad and at what RMSD.

The table also recomputes what 3dgrep's hash key is made of: the *volume* whose sign is the key's handedness bit, and how far the His-acid distances are from the query's (CA-CA 6.57 Å, CB-CB 5.93 Å in 1SGT).

| structure | set | triad (His, acid, Ser) | Ser-His / acid-His H-bond Å | proper RMSD Å | mirror RMSD Å | handedness volume Å³ | His-acid CA-CA / CB-CB vs query Å | 3dgrep exact | 3dgrep `--group` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1ARB | serine_pa | A:HIS57 A:ASP113 A:SER194 | 2.84 / 2.79 | 0.094 | 1.106 | -62.0 | -0.14 / -0.15 | 0.094 | 0.094 |
| 1HCG | serine_pa | A:HIS57 A:ASP102 A:SER195 | 3.01 / 2.63 | 0.393 | 1.176 | -61.1 | -0.21 / +0.03 | 0.393 | 0.393 |
| 1HNE | serine_pa | E:HIS57 E:ASP102 E:SER195 | 2.99 / 2.71 | 0.361 | 1.158 | -61.6 | -0.19 / -0.25 | 0.361 | 0.361 |
| 1PPB | serine_pa | H:HIS57 H:ASP102 H:SER195 | 2.95 / 2.71 | 0.334 | 1.142 | -58.6 | +0.02 / -0.13 | 0.334 | 0.334 |
| 1SGT | serine_pa | A:HIS57 A:ASP102 A:SER195 | 3.05 / 2.83 | 0.000 | 1.080 | -59.7 | +0.00 / +0.00 | 0.000 | 0.000 |
| 1TON | serine_pa | no hydrogen-bonded triad found | - | - | - | - | - | - | - |
| 1TRN | serine_pa | B:HIS57 B:ASP102 B:SER195 | 3.08 / 2.66 | 0.155 | 1.098 | -57.6 | -0.20 / -0.13 | 0.155 | 0.155 |
| 2ALP | serine_pa | A:HIS57 A:ASP102 A:SER195 | 3.06 / 2.70 | 0.204 | 1.097 | -56.5 | -0.35 / -0.27 | 0.204 | 0.204 |
| 2PTN | serine_pa | A:HIS57 A:ASP102 A:SER195 | 3.02 / 2.67 | 0.137 | 1.099 | -61.0 | -0.07 / -0.14 | 0.137 | 0.137 |
| 3EST | serine_pa | A:HIS57 A:ASP102 A:SER195 | 3.22 / 2.59 | 0.223 | 1.116 | -61.5 | -0.04 / -0.14 | 0.223 | 0.223 |
| 3RP2 | serine_pa | B:HIS57 B:ASP102 B:SER195 | 2.84 / 2.81 | 0.141 | 1.089 | -57.8 | +0.03 / +0.08 | 0.141 | 0.141 |
| 3SGB | serine_pa | E:HIS57 E:ASP102 E:SER195 | 2.55 / 2.78 | 0.149 | 1.115 | -62.6 | -0.27 / +0.19 | 0.149 | 0.149 |
| 4CHA | serine_pa | F:HIS57 F:ASP102 G:SER195 | 2.74 / 2.65 | 0.236 | 1.101 | -60.8 | -0.25 / -0.46 | 0.236 | 0.236 |
| 1BH6 | serine_sb | A:HIS64 A:ASP32 A:SER221 | 2.84 / 2.86 | 0.782 | 0.927 | +58.1 | +0.57 / -0.19 | 0.782 | 0.782 |
| 1CSE | serine_sb | E:HIS64 E:ASP32 E:SER221 | 2.68 / 2.68 | 0.842 | 0.937 | +76.0 | +1.08 / +0.46 | 0.842 | 0.842 |
| 1GCI | serine_sb | A:HIS64 A:ASP32 A:SER221 | 3.10 / 2.64 | 0.794 | 0.955 | +59.4 | +0.70 / +0.06 | 0.794 | 0.794 |
| 1IC6 | serine_sb | A:HIS69 A:ASP39 A:SER224 | 2.89 / 2.65 | 0.802 | 0.963 | +60.2 | +0.78 / +0.24 | 0.802 | 0.802 |
| 1MEE | serine_sb | A:HIS64 A:ASP32 A:SER221 | 2.76 / 2.74 | 0.827 | 0.951 | +74.0 | +1.01 / +0.47 | 0.827 | 0.827 |
| 1SBT | serine_sb | A:HIS64 A:ASP32 A:SER221 | 3.03 / 2.84 | 0.886 | 1.071 | +44.8 | +0.63 / -0.39 | 0.886 | 0.886 |
| 1SCA | serine_sb | A:HIS64 A:ASP32 A:SER221 | 2.82 / 2.60 | 0.790 | 0.942 | +63.9 | +0.80 / +0.23 | 0.790 | 0.790 |
| 1ST3 | serine_sb | A:HIS62 A:ASP32 A:SER215 | 3.39 / 2.77 | 0.819 | 0.974 | +61.6 | +0.73 / +0.16 | 0.819 | 0.819 |
| 1SVN | serine_sb | A:HIS64 A:ASP32 A:SER221 | 2.81 / 2.61 | 0.799 | 0.943 | +67.1 | +0.76 / +0.19 | 0.799 | 0.799 |
| 1THM | serine_sb | A:HIS71 A:ASP38 A:SER225 | 2.91 / 2.64 | 0.772 | 0.931 | +60.3 | +0.79 / +0.14 | 0.772 | 0.772 |
| 2PRK | serine_sb | A:HIS69 A:ASP39 A:SER224 | 3.03 / 2.68 | 0.773 | 0.940 | +60.8 | +0.82 / +0.25 | 0.773 | 0.773 |
| 2TEC | serine_sb | E:HIS71 E:ASP38 E:SER225 | 2.71 / 2.77 | 0.770 | 0.909 | +66.6 | +0.90 / +0.31 | 0.770 | 0.770 |
| 1CEX | hydrolase_sc | A:HIS188 A:ASP175 A:SER120 | 2.71 / 2.84 | 1.163 | 1.037 | -41.9 | -1.54 / -1.18 | no | no |
| 1CRL | hydrolase_sc | A:HIS449 A:GLU341 A:SER209 | 2.81 / 2.71 | 1.194 | 0.921 | -16.7 | -2.00 / -1.18 | no | no |
| 1EA5 | hydrolase_sc | A:HIS440 A:GLU327 A:SER200 | 2.96 / 2.57 | 1.208 | 0.890 | -14.9 | -2.10 / -1.04 | no | no |
| 1EX9 | hydrolase_sc | A:HIS251 A:ASP229 A:SER82 | 3.02 / 3.09 | 1.235 | 1.076 | -32.7 | -1.58 / -1.39 | no | no |
| 1LPB | hydrolase_sc | B:HIS263 B:ASP176 B:SER152 | 3.05 / 2.80 | 1.930 | 1.840 | +0.7 | -0.20 / -0.52 | no | no |
| 1TCA | hydrolase_sc | A:HIS224 A:ASP187 A:SER105 | 3.12 / 2.88 | 1.248 | 0.955 | -15.8 | -1.65 / -0.81 | no | no |
| 1THG | hydrolase_sc | A:HIS463 A:GLU354 A:SER217 | 2.71 / 2.87 | 1.193 | 0.885 | -13.3 | -1.87 / -0.96 | no | no |
| 3TGL | hydrolase_sc | A:HIS257 A:ASP203 A:SER144 | 2.88 / 2.78 | 1.173 | 1.041 | -39.1 | -1.71 / -1.08 | no | no |

- Query triad: handedness volume -59.7 Å³; at the default tolerance a query looks up both signs when its volume is within 129.5 Å³ of zero, so this query **probes both hands** and the handedness bit excludes nothing.
- `serine_pa` (12 triads): proper RMSD 0.00-0.39 Å (median 0.18), mirror RMSD 1.08-1.18 Å (median 1.10); the mirror image fits better in 0 of 12. Handedness volume -62.6 to -56.5 Å³: the same sign as the query in 12 of 12. His-acid CA-CA distance -0.35 to +0.03 Å from the query's.
- `serine_sb` (12 triads): proper RMSD 0.77-0.89 Å (median 0.80), mirror RMSD 0.91-1.07 Å (median 0.94); the mirror image fits better in 0 of 12. Handedness volume +44.8 to +76.0 Å³: the same sign as the query in 0 of 12. His-acid CA-CA distance +0.57 to +1.08 Å from the query's.
- `hydrolase_sc` (8 triads): proper RMSD 1.16-1.93 Å (median 1.20), mirror RMSD 0.88-1.84 Å (median 1.00); the mirror image fits better in 8 of 8. Handedness volume -41.9 to +0.7 Å³: the same sign as the query in 7 of 8. His-acid CA-CA distance -2.10 to -0.20 Å from the query's.
- Where 3dgrep reported the same triad (24 structures), its RMSD and the one computed here differ by at most 0.0000 Å.
- Control structures with any hit at default options: 1 of 8; 1LPB: 2 hit(s), best 0.849 Å on B:HIS75 B:ASP105 B:SER110, not its catalytic triad: **counted as a false positive**.

## Cys2His2 zinc finger

### `zinc_finger_4`: `-s 1G2F.cif -r F:207,F:212,F:225,F:229` (CYS CYS HIS HIS)

- zinc-finger structures found: **25/25**; other structures hit: 0; precision 100%, recall 100%, F1 1.00; sensitivity up to the 1st false positive 1.00 (25/25; no false positive)
- best-hit RMSD of the positives (min / median / max): 0.000 / 0.281 / 0.640 Å
- lowest-RMSD hit outside the positives: none
- missed: none

| structure | sites found | best RMSD Å |
| --- | --- | --- |
| 1A1F | 3 | 0.287 |
| 1AAY | 2 | 0.220 |
| 1F2I | 12 | 0.193 |
| 1G2D | 6 | 0.101 |
| 1G2F | 6 | 0.000 |
| 1JK1 | 2 | 0.193 |
| 1LLM | 3 | 0.486 |
| 1MEY | 6 | 0.471 |
| 1P47 | 4 | 0.182 |
| 1UBD | 4 | 0.429 |
| 1ZAA | 1 | 0.281 |
| 2DRP | 4 | 0.484 |
| 2GLI | 5 | 0.300 |
| 2I13 | 9 | 0.454 |
| 2J7J | 3 | 0.258 |
| 2WBS | 3 | 0.175 |
| 3UK3 | 3 | 0.495 |
| 3W5K | 2 | 0.461 |
| 4GZN | 1 | 0.640 |
| 4M9E | 3 | 0.279 |
| 4R2A | 3 | 0.180 |
| 4R2Q | 3 | 0.220 |
| 4X9J | 2 | 0.210 |
| 5EI9 | 7 | 0.448 |
| 5KKQ | 10 | 0.456 |

### `zinc_finger_3`: `-s 1G2F.cif -r F:207,F:225,F:229` (CYS HIS HIS)

- zinc-finger structures found: **25/25**; other structures hit: 1; precision 96%, recall 100%, F1 0.98; sensitivity up to the 1st false positive 1.00 (25/25; then 5YZP at 0.805 Å)
- best-hit RMSD of the positives (min / median / max): 0.000 / 0.151 / 0.316 Å
- lowest-RMSD hit outside the positives: 5YZP at 0.805 Å (A:CYS390 A:HIS254 A:HIS265)
- missed: none

| structure | sites found | best RMSD Å |
| --- | --- | --- |
| 1A1F | 5 | 0.163 |
| 1AAY | 5 | 0.151 |
| 1F2I | 16 | 0.107 |
| 1G2D | 8 | 0.058 |
| 1G2F | 9 | 0.000 |
| 1JK1 | 5 | 0.162 |
| 1LLM | 8 | 0.165 |
| 1MEY | 13 | 0.119 |
| 1P47 | 8 | 0.098 |
| 1UBD | 4 | 0.189 |
| 1ZAA | 6 | 0.206 |
| 2DRP | 7 | 0.133 |
| 2GLI | 7 | 0.277 |
| 2I13 | 20 | 0.151 |
| 2J7J | 2 | 0.220 |
| 2WBS | 4 | 0.136 |
| 3UK3 | 6 | 0.210 |
| 3W5K | 4 | 0.205 |
| 4GZN | 2 | 0.316 |
| 4M9E | 4 | 0.142 |
| 4R2A | 5 | 0.111 |
| 4R2Q | 4 | 0.151 |
| 4X9J | 5 | 0.114 |
| 5EI9 | 14 | 0.195 |
| 5KKQ | 13 | 0.145 |

## Kinase ligand pockets

`--ligand HET` takes every residue with an atom within 5 Å of the ligand as the motif. A pocket of 28 or 29 residues is never conserved whole across a family, so a hit may match part of it: `--coverage` is the smallest share of the motif a hit must match (default 0.3 with `--ligand`), and hits are ordered by the number of residues matched, then by RMSD. Positives: the 20 protein-kinase structures.

### `kinase_imatinib`: `-s 1IEP.cif --ligand STI` (28 residues)

| variant | kinases found | other structures hit | precision | recall | F1 | precision@20 | average precision | most residues matched by a non-kinase | search ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact residue types, default coverage (0.3) | 14/20 | 0 | 100% | 70% | 0.82 | 0.70 | 0.70 | 0 | 225.2 |
| `--group`, default coverage (0.3) | 19/20 | 1 | 95% | 95% | 0.95 | 0.95 | 0.95 | 10 | 1035.9 |
| exact, `--coverage 0.1`: every candidate, for the ranking | 20/20 | 231 | 8% | 100% | 0.15 | 0.95 | 0.97 | 6 | 244.3 |
| `--group --coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 0.14 | 0.95 | 1.00 | 10 | 1080.5 |
| exact, `--coverage 1`: the whole pocket must match | 4/20 | 0 | 100% | 20% | 0.33 | 0.20 | 0.20 | 0 | 341.3 |
| `--group --coverage 1`: the whole pocket must match | 4/20 | 0 | 100% | 20% | 0.33 | 0.20 | 0.20 | 0 | 20653.1 |

Residues matched by the best hit of each kinase (from the `--coverage 0.1` runs), against the non-kinases:

| types | kinases: residues matched | non-kinase structures by residues matched |
| --- | --- | --- |
| exact | 1IEP 28, 1OPJ 28, 2HYY 28, 3CS9 28, 2GQG 24, 3LCK 16, 4ASD 16, 1FGK 15, 1IR3 12, 1FIN 11, 1M17 11, 2SRC 11, 1QMZ 10, 1XKK 9, 1HCK 8, 3PP0 8, 1ATP 7, 1A06 6, 1JNK 6, 1CSN 5 | 3 residues: 33, 4 residues: 131, 5 residues: 58, 6 residues: 9 |
| `--group` | 1IEP 28, 1OPJ 28, 2HYY 28, 3CS9 28, 2GQG 24, 1FGK 21, 3LCK 21, 4ASD 20, 1FIN 19, 1QMZ 17, 2SRC 15, 1ATP 14, 1M17 14, 1HCK 13, 1IR3 13, 1XKK 13, 1JNK 12, 1CSN 11, 3PP0 11, 1A06 8 | 4 residues: 1, 5 residues: 51, 6 residues: 122, 7 residues: 52, 8 residues: 9, 10 residues: 1 |

### `kinase_atp`: `-s 1ATP.cif --ligand ATP` (29 residues)

| variant | kinases found | other structures hit | precision | recall | F1 | precision@20 | average precision | most residues matched by a non-kinase | search ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact residue types, default coverage (0.3) | 11/20 | 0 | 100% | 55% | 0.71 | 0.55 | 0.55 | 0 | 246.2 |
| `--group`, default coverage (0.3) | 10/20 | 3 | 77% | 50% | 0.61 | 0.50 | 0.50 | 9 | 960.6 |
| exact, `--coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 0.14 | 1.00 | 1.00 | 6 | 254.8 |
| `--group --coverage 0.1`: every candidate, for the ranking | 20/20 | 236 | 8% | 100% | 0.14 | 0.60 | 0.66 | 9 | 1003.2 |
| exact, `--coverage 1`: the whole pocket must match | 1/20 | 0 | 100% | 5% | 0.10 | 0.05 | 0.05 | 0 | 232.9 |
| `--group --coverage 1`: the whole pocket must match | 1/20 | 0 | 100% | 5% | 0.10 | 0.05 | 0.05 | 0 | 15890.6 |

Residues matched by the best hit of each kinase (from the `--coverage 0.1` runs), against the non-kinases:

| types | kinases: residues matched | non-kinase structures by residues matched |
| --- | --- | --- |
| exact | 1ATP 29, 1CSN 11, 1HCK 11, 1IR3 11, 1QMZ 11, 1FGK 10, 1JNK 10, 2SRC 10, 3PP0 10, 1FIN 9, 2GQG 9, 1XKK 8, 3LCK 8, 4ASD 8, 1A06 7, 1M17 7, 2HYY 7, 3CS9 7, 1IEP 6, 1OPJ 6 | 3 residues: 31, 4 residues: 139, 5 residues: 64, 6 residues: 2 |
| `--group` | 1ATP 29, 1CSN 16, 1HCK 15, 1JNK 14, 1IR3 13, 1FGK 12, 2SRC 12, 3PP0 11, 2GQG 10, 4ASD 10, 1A06 8, 1XKK 8, 1IEP 7, 1OPJ 7, 2HYY 7, 1FIN 6, 1M17 6, 1QMZ 6, 3CS9 5, 3LCK 5 | 4 residues: 13, 5 residues: 61, 6 residues: 111, 7 residues: 40, 8 residues: 8, 9 residues: 3 |

## Distance window against index size

`3dgrep index --max-dist D` stores triplets whose three CA-CA distances are at most D + 1.5 Å, and a query takes its triangles from pairs at most D apart. Each row is a fresh index of the same corpus (exact keys only); the search time is that of a second run of the query (warm p50 for the default row). A query whose residues are all further apart than D is refused.

| `--max-dist` Å | triplets | index size | build | peak RSS | `serine_triad`: positives found (+ others), search | `zinc_finger_4`: positives found (+ others), search | `zinc_finger_3`: positives found (+ others), search | `kinase_imatinib`: positives found (+ others), search | `kinase_atp`: positives found (+ others), search |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 4,879,805 | 108.2 MiB | 2.10 s | 721.6 MiB | refused: no three query residues lie within the index's CA-CA window of 3.0-10.0 Å | refused: no three query residues lie within the index's CA-CA window of 3.0-10.0 Å | refused: no three query residues lie within the index's CA-CA window of 3.0-10.0 Å | 14/20 (+0), 163.2 ms | 11/20 (+0), 161.3 ms |
| **12 (default)** | 11,590,763 | 249.5 MiB | 6.24 s | 1529.6 MiB | 25/25 (+6), 1.08 ms | 25/25 (+0), 7.67 ms | 25/25 (+1), 3.11 ms | 14/20 (+0), 225.2 ms | 11/20 (+0), 246.2 ms |
| 14 | 24,427,772 | 508.8 MiB | 14.80 s | 2794.3 MiB | 25/25 (+6), 1.56 ms | 25/25 (+0), 8.06 ms | 25/25 (+1), 3.40 ms | 14/20 (+0), 280.9 ms | 12/20 (+0), 282.9 ms |

## Folddisco and Foldseek

The head-to-head runs against the real `folddisco` and `foldseek` binaries, on this corpus and on a 1,000-structure one, are made by `bench/run_folddisco_comparison.py` and reported in `bench/FOLDDISCO_COMPARISON.md`. This script runs 3dgrep only.

## Findings and tuning log

<!-- findings:begin (written by hand; run_benchmark.py keeps this block as it is) -->

What the benchmark showed and what was changed because of it. "Before" numbers were measured on this corpus with the code and defaults as they were before each change.

### 1. Ligand pockets needed partial matching (changed)

**Problem.** A pocket query has 28 or 29 residues, and 3dgrep demanded that every one of them be matched. Homologous kinases share the pocket's core, not all of it, so almost nothing was found, and `--group` filled the seed table to its cap of 4,000,000 on the way.

**Change.** `--coverage F` (MCP: `coverage`): a hit needs only that share of the query's residues, never fewer than three. Seeds are ranked by how many residue pairs support them, at most 24 alignments are grown per structure, residues with no partner are passed over, the worst-fitting residues are dropped until the rest fits `--max-rmsd`, and hits are ordered by residues matched, then RMSD. The text table gained a `match` column. Default: 1.0 for `--residues` (nothing changes there), 0.3 for `--ligand`.

| query | before: kinases found, search time | after, on the same index (14 Å window): kinases found (+ others), search p50 |
| --- | --- | --- |
| 1IEP + STI, exact | 4/20, 566 ms | 14/20 (+0), 168 ms |
| 1IEP + STI, `--group` | 4/20, 22.2 s (seed cap hit) | 20/20 (+1), 1078 ms (seed cap hit) |
| 1ATP + ATP, exact | 1/20, 517 ms | 12/20 (+0), 173 ms |
| 1ATP + ATP, `--group` | 1/20, 18.9 s | 13/20 (+1), 1032 ms |

The "before" behaviour is still there as `--coverage 1`, and the tables above run it on today's index (4/20 and 1/20).

**How the two constants were chosen, and the caveat.** Both were picked on this corpus, so the kinase rows are a fit, not a held-out test.

- Coverage 0.3 is 9 residues of the 28 or 29. Among structures that are not kinases, the best exact match reaches 6 residues and the best `--group` match 9 or 10 (the "residues matched" tables above), while the weakest kinases match only 5 to 8. No threshold separates the two completely; 0.3 keeps exact matching free of other structures and gives up the kinases below it. The ranking (`--coverage 0.1` rows) shows what is lost to the threshold and what to the method: by rank, 19 or 20 of the first 20 structures are kinases for exact matching.
- Alignments grown per structure: 6 was faster (exact STI 120 ms, ATP 68 ms) but dropped the `--group` ATP ranking to 12 kinases in the first 20; 64 found nothing more and took about twice as long (394 ms exact, 1.46 s `--group`); 24 was kept.
- Tried and removed: offering passed-over residues a second time after the alignment settled. It matched no more residues and took the exact pocket search from 213 to 589 ms.

**Still weak.** Recall with exact residue types is 70% (STI) and 55% (ATP). `--group` helps the imatinib pocket (19/20) and hurts the ATP pocket (10/20, with 3 other structures): with only seven residue classes, many unrelated structures offer nine residues that fit.

### 2. The default distance window went from 14 Å to 12 Å (changed)

**Problem.** At 2 MiB per structure the index was large for what it held, and building it took 2.8 GiB of memory. The triplet count grows with about the sixth power of the window's upper end.

**Change.** `DEFAULT_MAX_DIST` 14.0 to 12.0 (`--max-dist` chooses another value when indexing, up to 15.5).

| | before (14 Å) | after (12 Å) |
| --- | --- | --- |
| triplets | 24,427,772 | 11,590,763 |
| index size | 508.8 MiB (1.99 MiB / structure) | 249.5 MiB (0.97) |
| build time, peak RSS | 9.94 s, 2791.8 MiB | 4.17 s, 1531.3 MiB |
| `--groups` index | 831.3 MiB, 21.99 s, 5091.8 MiB | 406.7 MiB, 9.42 s, 2630.2 MiB |
| serine triad | 25/25 (+6) | 25/25 (+6) |
| zinc finger, 4 and 3 residues | 25/25 (+0), 25/25 (+1) | 25/25 (+0), 25/25 (+1) |
| 1IEP + STI: exact; `--group` | 14/20 (+0), 168 ms; 20/20 (+1), 1078 ms | 14/20 (+0), 139 ms; 19/20 (+1), 612 ms |
| 1ATP + ATP: exact; `--group` | 12/20 (+0), 173 ms; 13/20 (+1), 1032 ms | 11/20 (+0), 146 ms; 10/20 (+3), 577 ms |
| ranking, kinases in the first 20: STI exact, `--group`; ATP exact, `--group` | 19, 19; 19, 15 | 19, 19; 20, 12 |

The serine-triad row counts the hit on the control 1LPB as a false positive (finding 8); under the accounting this change was first reported with, both cells read "+5".

**What it cost.** One kinase for the exact ATP pocket, one for the `--group` imatinib pocket, and the `--group` ATP pocket became clearly worse (three kinases fewer, two more other structures). The three-residue and four-residue motifs lost nothing. A motif of three residues with a pair more than 12 Å apart is refused by a default index and needs one built with a larger `--max-dist`. 10 Å was not an option: it halves the index again but refuses the triad and both zinc-finger queries outright (table "Distance window against index size").

### 3. No bin-edge misses, so three-bin probing was not added

The case that would have called for probing `bin-1, bin, bin+1` in three-residue queries did not occur: the triad query finds 12 of 12 subtilisins and 13 of 13 PA-clan structures with the existing probing (own bin and the nearer neighbour: 128 probes), and the three-residue zinc-finger query finds 25 of 25. Wider probing would only have added candidates.

### 4. The triad's false positives sit among and just above the true ones

At the default `--max-rmsd 1.5` the triad query reports six structures that are not serine peptidases of the two clans: precision 81% (25 of 31), F1 0.89, and 24 of the 25 true structures ranked ahead of the first false one (ROC1 0.96).

- One false positive is inside the true range. The α/β-hydrolase control 1LPB has a His/Asp/Ser triple (B:HIS75, B:ASP105, B:SER110) at 0.849 Å that is not its catalytic triad (Ser152, Asp176, His263). It ranks ahead of the worst true positive, the subtilisin 1SBT at 0.886 Å, so no RMSD cut-off separates the two on this corpus.
- Five decoys (1RK6, 4EXJ, 2GTI, 3NZT, 4U5U) have a His/Asp/Ser triple at 1.07 to 1.27 Å, above every true positive.

`--max-rmsd 1.0` removes the five decoys and keeps 1LPB: 25/25 with one false positive, precision 96%, F1 0.98, ROC1 still 0.96. The default was left at 1.5: the gap between the last true positive and the first decoy is 0.18 Å wide and was seen on one query, which is not enough to move a default that also serves larger motifs. For a three-residue motif, sort by RMSD and treat everything above about 1 Å with suspicion, and do not read a hit below 1 Å as proof of a catalytic site. The z-score does not help here: it is computed over the alignments scored for one query (35), which are mostly true hits.

Counted per match (35 hits at the default): 28 are on true structures, three of them second chains of 1TRN, 3RP2 and 4CHA; 2 are on 1LPB (0.849 and 1.094 Å); 5 are on the decoys; precision 80%. None of the 28 is away from the catalytic triad the independent check finds.

`--group` is too loose for three residues: 79 false-positive structures (72 unrelated ones, 6 of the 8 controls, and one true structure whose best match is not its triad) against 24 true ones, precision 23%, ROC1 0.48. The nearest, 2GLI (His/Asp/Cys), is at 0.534 Å, closer than every subtilisin.

### 5. The handedness bit does not do what the control was meant to show

The α/β-hydrolase set was included to see whether the key's handedness bit separates mirror-handed triads from the trypsin and subtilisin ones. It does not, and the independent check in `run_benchmark.py` shows why:

- **The bit is not in play for this query.** The query's handedness volume is -59.7 Å³, and at the default tolerance a query looks up both signs unless the volume is more than 129.5 Å³ from zero. So both hands are probed.
- **By the key's own definition, subtilisin is the other hand, not the α/β-hydrolases.** The volume is negative for all 12 PA-clan triads, positive for all 12 subtilisin triads (+44.8 to +76.0 Å³), and negative for 7 of the 8 α/β-hydrolase triads. The subtilisins are found only because both signs are probed; a strict handedness filter would lose exactly the convergent hits this tool exists to find. The sign is taken from three CA atoms and one CB, and it says little about the arrangement of the functional groups.
- **The α/β-hydrolase triads are mirror-like, and they are kept out by distances.** For all 8, the mirrored triad superposes better on trypsin's than the triad itself (median 1.00 against 1.20 Å over CA and CB). 3dgrep reports none of the eight catalytic triads, with exact or grouped types. What excludes them is that their His–acid CA-CA distance is 1.5 to 2.1 Å shorter than the query's in seven of them (in 1LPB it is the acid–Ser distance, 4.7 Å shorter), which is outside the neighbouring hash bin; raising `--tolerance` to 1.75 or 2.25 does not bring them in, since probing reaches only one bin to each side. Their RMSD alone would not: seven of them superpose at 1.16 to 1.25 Å, under the default `--max-rmsd 1.5`.
- The only control structure with any hit at the default settings is 1LPB, with two His/Asp/Ser triples that are not its catalytic triad (0.849 and 1.094 Å). Both are false positives and are counted as such (findings 4 and 8).

So: none of the eight control triads is reported, and that separation comes from the distance bins; nothing here tests the handedness bit. The control set is not free of hits, though: one of the eight structures is a false positive on other residues. Where 3dgrep and the independent superposition picked the same triad (24 structures), the two RMSDs agree to 0.0000 Å.

### 6. Scaling limits found and left as they are

- **The index build is serial where it counts.** Parsing and hashing run in parallel, but encoding (one sort of all postings, then the tables) is one thread and dominates: at the 14 Å window, `BLOOD_THREADS=1` took 10.49 s against 10.03 s with all 12 cores.
- **Peak memory while indexing is about six times the file** (1531 MiB for 249.5 MiB): the triplets are held, copied into the postings, sorted and copied again into the file image. A corpus much beyond a few thousand structures would need a build that writes in pieces.
- **Decoys do not accumulate noise in three- and four-residue queries**: the triad query votes for 34 of 256 structures and scores 35 alignments; the four-residue zinc finger votes for 32. Pocket queries do touch every structure (255 or 256 voted), which is what the per-structure alignment budget in finding 1 bounds.
- **First-run times are not cold starts.** The file cache could not be emptied, so the "first" columns are lower bounds.

### 7. Not done

- No external baseline in this file: the runs against the real Folddisco and Foldseek binaries are in `bench/FOLDDISCO_COMPARISON.md`.
- Truth is fold annotation plus, for the triad, the hydrogen-bonded triad an independent check finds in each structure. A "false positive" is a structure outside the two clans with a hit, or a hit away from the known triad; whether the three residues of the five decoy hits form a catalytic site of some other kind was not examined one by one.
- One corpus, one machine, ten warm runs per timed query.

### 8. Hits on control structures were not counted as false positives (fixed in Milestone 8)

**Problem.** The eight α/β-hydrolases were labelled `control`, and the evaluator counted false positives among `decoy` structures only. The hit on 1LPB at 0.849 Å (rank 28 of the hit list, on B:HIS75, B:ASP105, B:SER110, which is not the catalytic triad Ser152/Asp176/His263) was therefore listed in the control table but left out of precision, and the report said the triad query ranked every true structure above every false one. It did not.

**Change** (`bench/scoring.py`, used by `run_benchmark.py` and `run_folddisco_comparison.py`; no change to 3dgrep itself).

- A hit on a control structure is a false positive unless it is exactly on that structure's known catalytic site; a hit on a true structure away from its known site is a false positive too ("off-site"). Known sites come from the independent triad check, one per chain.
- Precision, F1, precision@K and ROC1 (the share of true structures ranked ahead of the first false positive) are computed per structure: the best hit of each PDB entry stands for it, so the two chains of 1TRN, 3RP2 and 4CHA count once. The per-match counts are reported next to them.

| serine triad, default settings | as reported before | fixed accounting |
| --- | --- | --- |
| true structures found | 25/25 | 25/25 |
| false-positive structures | 5 | 6 (1LPB added) |
| precision, F1 | 83%, 0.91 | 81%, 0.89 |
| true structures ahead of the first false positive | 25/25 (claimed) | 24/25 (ROC1 0.96) |
| the same with `--max-rmsd 1.0` | 25/25, no false positive | 25/25, one false positive (1LPB), precision 96% |

No threshold or default was changed in response: the numbers above are what the unchanged search returns.

### 9. The tables above were re-timed on battery; the timings quoted in findings 1 to 6 were not

The tables in this file were measured again for Milestone 8 with the laptop on battery, where its setting is macOS Low Power Mode. The index build reads 6.24 s there; it read 4.17 s when findings 1 to 6 were written (earlier binary, power state not recorded), and the other times quoted in those findings (build times in finding 2 and 6, alignment-budget timings in finding 1) are from that earlier measurement too. Whether the difference is the power mode or the binary was not separated. Sizes, peak memory, counts and every accuracy figure are unaffected and agree between the two.

<!-- findings:end -->
