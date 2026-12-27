# 3D active-site leakage across train/test splits

Tables written by `python3 -I bench/run_split_leakage.py`; the summary is written by hand and kept by the script. Raw numbers: `bench/split_leakage.json` (not tracked).

<!-- hand:summary:begin (written by hand; run_split_leakage.py keeps this block) -->

## Summary

**Read this first.** The task text for this study was cut off right after the usage line of `3dgrep audit-split`. The command's options, its thresholds and the design of this study are therefore this implementation's own, not a specification that was followed. Everything below can be re-run with other choices in about ten minutes.

**What the study found.** 1,000 experimental structures were split into training and test sets three ways (random, no pair above 30 % sequence identity across the split, no pair above TM-score 0.5 across the split), five folds each, three deals each, and every test-set ligand pocket (286) and catalytic site (14) was looked for in the training set.

- **A random split leaks.** 31.8 % of test pockets have at least half their residues, in the same arrangement, in a training structure; 18.8 % when at least six residues must match; 8.7 % at nine-tenths of the pocket. All 14 catalytic sites are in the training set in every deal (42 of 42). Of the 91 leaked pockets of the first deal, 54 are matched by a structure of the same Pfam family, and 45 over ten residues or more.
- **A 30 % sequence-identity split removes most of it, but not all.** With six residues or more, 1.5 % of pockets still leak, and 9 of 42 catalytic sites. These are real: the trypsin triad and a trypsin ligand pocket are found in alpha-lytic protease and Achromobacter protease (same fold, under 20 % identity); papain's catalytic site and the pockets of two papain-family structures in a procathepsin B (26 % identical to the papain reference); carboxypeptidase A's site and a carboxypeptidase pocket in carboxypeptidase N (24 %). They are remote homologues that an identity cutoff lets through.
- **A fold-disjoint split removes those.** With six residues or more, 0.7 % of pockets leak (two pockets of four residues each, matched whole at 1.2 to 1.4 Å). No catalytic site of four or five residues is found in the training set in any deal.
- **What remains is the audit's background, and it is large at the default threshold.** With the default of four matched residues, 15.4 % of pockets are still reported as leaked under the fold-disjoint split (16.0 % under the sequence split). Every one of those matches has four or five residues, 43 of 44 share no Pfam, CATH or EC annotation with the test structure, none holds the same ligand, and the median RMSD is 1.11 Å against 0.63 Å for the random split. Many are around detergents, lipids and buffer components (octyl glucoside `BOG`, oleic acid `OLA`, hexanediol `HEZ`, tartrate `TLA`), which sit on greasy surface patches that recur everywhere. These are best read as chance matches, not leakage.
- **Three-residue sites cannot be audited this way.** The Ser-His-Asp triad of trypsin is "found" under the fold-disjoint split in an RNA-binding domain at 0.94 to 0.99 Å (6 of 42); inside its own family it matches at 0.1 Å. That is the same background, and the reason the tool refuses sites under four residues unless told otherwise.

**What follows for using the tool.** The default (`--min-matched 4`) is permissive: on a clean split it reports about 15 % of pockets and exits with status 1. For a yes-or-no audit of a split, `--min-matched 6` brings the background under 1 % while keeping what a random split leaks at 18.8 %. The default was left at 4 because the specification is missing; the help text of the option and the MCP tool now say this. Changing the default to 6 is a one-line change if wanted.

**Limits.**

- The corpus was assembled for catalytic-site retrieval (12 enzyme families plus 817 decoys of distinct CATH superfamilies), not for ligand binding: only 247 of the 1,000 structures have a pocket to audit, and many of the ligands are additives. A binding-affinity dataset would give more pockets and a sharper picture; the decoys also make this corpus less redundant than a typical training set, so the random-split figure is likely lower than a real dataset's.
- There is no separate chance model. The fold-disjoint column serves as the background, on the argument above; it could still contain a real convergent site.
- Only the best training match of each site is described (most residues matched, then lowest RMSD).
- Groups are single-linkage, which merges families through chains of neighbours (the largest fold group has 149 structures). That makes the disjoint splits stricter than the thresholds alone, never looser: the check in section 2 shows no pair across either split.
- The six-residue column was added after the first run was read. The first run and the second gave identical results for every audit they share (180 of 180).

**Cost.** Indexing 800 training structures takes 0.6 s and auditing 200 test structures about 3 s, on 12 threads; MMseqs2 and Foldseek together take 15 s for the whole corpus.

<!-- hand:summary:end -->

## 1. What was done

- **Corpus.** The 1000 experimental structures of `bench/mcsa_manifest.json` (the Tier-2 set of the Folddisco comparison: 1657 protein chains, 285,843 residues): 12 M-CSA enzyme families, serine peptidases of two clans, kinases, zinc fingers, and 817 structures chosen as decoys, at most one per CATH superfamily.
- **Sequence-disjoint.** MMseqs2 (`79655858e784fa74dbf2ceea97910208720dbdee`), every chain against every chain. Two structures are tied when any two of their chains align at 30% identity or more (E-value ≤ 0.001, no coverage asked). Tied structures form groups (single linkage) that a split keeps on one side.
- **Fold-disjoint.** Foldseek (`da3e12287c66`), every chain aligned to every chain (`--exhaustive-search`). Two structures are tied when any two of their chains reach TM-score 0.5 normalized by either chain, or are tied by sequence. Groups as above.
- **Splits.** For each of the three ways (random, sequence-disjoint, fold-disjoint) the groups are dealt into 5 folds of nearly equal size; each fold is the test set once and the other four the training set, so every structure is audited exactly once per split. Repeated with 3 different deals.
- **Audit.** `3dgrep index` on the training structures, then `3dgrep audit-split --train train.3dg --test test/`. A *site* is the pocket within 5 Å of a ligand of 6 atoms or more that is not an ion or a crystallization additive, and has at least 4 residues. A site is **leaked** when one training structure holds at least the stated share of its residues (and at least 4) as the same amino acids in the same arrangement, within 1.5 Å RMSD over CA, CB and functional tip. These are the tool's defaults; nothing was tuned for this study.
- **Catalytic sites.** The catalytic residues of the 12 M-CSA reference structures, the 1SGT triad and the 1G2F zinc finger, given with `--sites`; every residue must match (`--coverage 1.0 --min-residues 3 --min-matched 3`).

## 2. The groups a split keeps together

| split | groups | groups of one structure | largest groups (structures) |
| --- | --- | --- | --- |
| sequence-disjoint (< 30 % identity) | 834 | 817 | 28, 28, 13, 11, 11, 11 |
| fold-disjoint (TM-score < 0.5 and < 30 % identity) | 634 | 580 | 149, 34, 28, 19, 16, 13 |

Pairs of structures tied by sequence: 972; pairs at TM-score ≥ 0.5: 1516. MMseqs2 took 1 s, Foldseek 14 s.

Test-set sizes of the five folds (first deal), and how many test–training pairs of structures cross each threshold (mean per deal, summed over the five folds):

| split | test structures per fold | pairs at ≥ 30% identity across the split | pairs at TM ≥ 0.5 across the split |
| --- | --- | --- | --- |
| random | 200 / 200 / 200 / 200 / 200 | 1554 | 2426 |
| sequence-disjoint (< 30 % identity) | 200 / 200 / 200 / 200 / 200 | 0 | 595 |
| fold-disjoint (TM-score < 0.5 and < 30 % identity) | 200 / 200 / 200 / 200 / 200 | 0 | 0 |

## 3. Ligand pockets of the test set found in the training set

Percent of audited pockets that are leaked; mean over the 3 deals with the range in brackets. Each deal audits every structure once.

| split | pockets audited | leaked at 50% of the pocket | leaked at 70% of the pocket | leaked at 90% of the pocket | leaked at 50% and 6 residues or more | every residue matched | test structures with a leaked pocket (at 50%) | searches cut short that found nothing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| random | 286 | 31.8 % (31.5–32.2) | 14.7 % (14.3–15.4) | 8.7 % (8.4–9.1) | 18.8 % (18.5–18.9) | 7.3 % (7.0–7.7) | 33.6 % (33.2–34.0) | 0 |
| sequence-disjoint (< 30 % identity) | 286 | 16.0 % (15.7–16.4) | 2.1 % | 0.7 % | 1.5 % (1.0–2.1) | 0.7 % | 16.9 % (16.6–17.4) | 0 |
| fold-disjoint (TM-score < 0.5 and < 30 % identity) | 286 | 15.4 % | 2.1 % | 0.7 % | 0.7 % | 0.7 % | 16.2 % | 0 |

Of the 1000 structures, 247 have at least one pocket to audit; 8 ligand pockets were left out for having fewer than 4 residues or no residue in reach, and 0 files could not be read.

The column *6 residues or more* is the same audit run with `--min-matched 6` (default 4). It was added after the first run of this study was read: every match that survived the fold-disjoint split had four or five residues. Pockets of four or five residues stay in the count and must then be matched whole (15 of the pockets audited).

### What the matching training structure is (first deal, 50% of the pocket)

For every leaked pocket, the training structure the audit names (the one that matched most of the pocket) against the test structure: the closest annotation they share, whether the training structure holds the same ligand, and how the two compare by sequence and fold.

| split | leaked pockets | same Pfam family | same CATH superfamily | same CATH topology | same EC sub-subclass | none of these | training structure holds the same ligand | pair at ≥ 30% identity | pair at TM ≥ 0.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| random | 91 | 54 | 0 | 2 | 0 | 35 | 8.8 % | 54 | 54 |
| sequence-disjoint (< 30 % identity) | 45 | 2 | 0 | 1 | 0 | 42 | 2.2 % | 0 | 2 |
| fold-disjoint (TM-score < 0.5 and < 30 % identity) | 44 | 0 | 0 | 1 | 0 | 43 | 0.0 % | 0 | 0 |

### How much of the pocket matched (first deal, 50% threshold)

Leaked pockets by the number of residues the training structure matched. A match of four or five residues is the weakest evidence the audit accepts; ten or more residues in the same arrangement is not a chance event.

| split | leaked pockets | 4–5 residues matched (of which no shared annotation) | 6–9 residues matched (of which no shared annotation) | 10–14 residues matched (of which no shared annotation) | 15 or more residues matched (of which no shared annotation) | median RMSD Å |
| --- | --- | --- | --- | --- | --- | --- |
| random | 91 | 41 (35) | 5 (0) | 15 (0) | 30 (0) | 0.63 |
| sequence-disjoint (< 30 % identity) | 45 | 43 (42) | 1 (0) | 1 (0) | 0 (0) | 0.99 |
| fold-disjoint (TM-score < 0.5 and < 30 % identity) | 44 | 44 (43) | 0 (0) | 0 (0) | 0 (0) | 1.11 |

### Which ligands (fold-disjoint split, first deal)

The ten ligands with the most leaked pockets, with the number of pockets of that ligand audited.

| ligand (HET id) | pockets audited | leaked | training match holds the same ligand |
| --- | --- | --- | --- |
| 5CM | 3 | 3 | 0 |
| BOG | 6 | 3 | 0 |
| TLA | 7 | 3 | 0 |
| DTU | 2 | 2 | 0 |
| HEZ | 2 | 2 | 0 |
| OLA | 2 | 2 | 0 |
| TBU | 2 | 2 | 0 |
| 3D2 | 1 | 1 | 0 |
| 5AD | 1 | 1 | 0 |
| AFO | 1 | 1 | 0 |

### The largest leaks that survive the fold-disjoint split (first deal)

Leaked pockets of the fold-disjoint split, most residues matched first. Sequence identity and TM-score are those of the test structure against the training structure named.

| test structure | ligand | residues matched | RMSD Å | training structure | shared annotation | same ligand there | sequence identity | TM-score | test structure is | training structure is |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4XTL | LFA | 5 / 9 | 0.77 | 4P53 | none of these | no | < 20% or none | < 0.3 | membrane protein | lyase |
| 4AL0 | BOG | 5 / 8 | 1.12 | 6TD0 | none of these | no | < 20% or none | < 0.3 | isomerase | antimicrobial protein |
| 4IKV | OLA | 5 / 9 | 1.12 | 2PTZ | none of these | no | < 20% or none | < 0.3 | transport protein | lyase |
| 1RUV | TBU | 5 / 9 | 1.16 | 2G2C | none of these | no | < 20% or none | < 0.3 | endoribonuclease | structural genomics, unknown funct |
| 3FID | CXE | 5 / 9 | 1.38 | 2AEU | none of these | no | < 20% or none | < 0.3 | membrane protein | unknown function |
| 4M5B | HEZ | 5 / 10 | 1.39 | 3VK5 | none of these | no | < 20% or none | < 0.3 | membrane protein | transferase |
| 1LPB | BOG | 5 / 10 | 1.41 | 5GV0 | none of these | no | < 20% or none | < 0.3 | hydrolase(carboxylic esterase) | membrane protein |
| 4X5M | OLA | 5 / 8 | 1.44 | 3HBG | none of these | no | < 20% or none | < 0.3 | transport protein | oxidoreductase |
| 3WUR | TLA | 4 / 8 | 0.17 | 1WDY | none of these | no | < 20% or none | < 0.3 | gene regulation | hydrolase |
| 4KDD | DMU | 4 / 5 | 0.20 | 3TG8 | none of these | no | < 20% or none | < 0.3 | translation | ribosomal protein |
| 4IKV | OLB | 4 / 6 | 0.39 | 3A1K | none of these | no | < 20% or none | < 0.3 | transport protein | hydrolase |
| 3B9W | BOG | 4 / 6 | 0.45 | 4MKS | none of these | no | < 20% or none | < 0.3 | transport protein | lyase |
| 3G36 | HEZ | 4 / 8 | 0.50 | 3Q1C | none of these | no | < 20% or none | < 0.3 | nuclear protein | signaling protein |
| 4C81 | CDP | 4 / 6 | 0.51 | 2YJ3 | none of these | no | < 20% or none | < 0.3 | lyase | hydrolase |
| 5QS9 | O0J | 4 / 8 | 0.52 | 1CRL | none of these | no | < 20% or none | < 0.3 | transcription | hydrolase(carboxylic esterase) |
| 1THG | NDG | 4 / 8 | 0.62 | 7BM4 | none of these | no | < 20% or none | < 0.3 | hydrolase(carboxylic esterase) | lyase |
| 4FUV | C8E | 4 / 6 | 0.68 | 2FGQ | same CATH topology | no | < 20% or none | < 0.3 | transport protein | membrane protein |
| 3OBL | CXS | 4 / 7 | 0.68 | 6W2O | none of these | no | < 20% or none | < 0.3 | sugar binding protein | lyase |
| 1HNE | MSU | 4 / 6 | 0.69 | 6FHP | none of these | no | < 20% or none | < 0.3 | hydrolase/hydrolase inhibitor | antimicrobial protein |
| 3G36 | DTV | 4 / 8 | 0.76 | 2QGM | none of these | no | < 20% or none | < 0.3 | nuclear protein | biosynthetic protein |

## 4. Catalytic sites

Each site is audited once per split and deal, in the fold its structure falls into. The cell says in how many of the 3 deals the site was leaked, and names the training match of the first deal with its relation to the test structure (sequence identity, TM-score).

| site | structure | residues | random | sequence-disjoint (< 30 % identity) | fold-disjoint (TM-score < 0.5 and < 30 % identity) |
| --- | --- | --- | --- | --- | --- |
| trypsin | 1PQ5 | 3 | 3 / 3: 3RP2 at 0.09 Å, same Pfam family (< 20% or none; TM 0.87); 31 training structures match | 3 / 3: 2ALP at 0.11 Å, same Pfam family (< 20% or none; TM 0.57); 23 training structures match | 3 / 3: 3MD1 at 0.99 Å, none of these (< 20% or none; TM < 0.3); 8 training structures match |
| subtilisin | 1S01 | 4 | 3 / 3: 1SVN at 0.10 Å, same Pfam family (60%; TM 0.98); 8 training structures match | 0 / 3 | 0 / 3 |
| papain | 1KHQ | 4 | 3 / 3: 2XU3 at 0.20 Å, same Pfam family (40%; TM 0.93); 3 training structures match | 1 / 3: 4HWY at 0.31 Å, same Pfam family (26%; TM 0.79); 1 training structures match | 0 / 3 |
| carbonic_anhydrase | 1CA2 | 5 | 3 / 3: 3K34 at 0.13 Å, same Pfam family (100%; TM 1.00); 11 training structures match | 0 / 3 | 0 / 3 |
| thermolysin | 1KEI | 5 | 3 / 3: 4GER at 0.14 Å, same Pfam family (57%; TM 0.99); 8 training structures match | 0 / 3 | 0 / 3 |
| carboxypeptidase_a | 1M4L | 5 | 3 / 3: 3FJU at 0.33 Å, same Pfam family (81%; TM 0.99); 4 training structures match | 2 / 3: 2NSM at 0.44 Å, same Pfam family (24%; TM 0.76); 1 training structures match | 0 / 3 |
| lysozyme_c | 1DPX | 4 | 3 / 3: 1LMQ at 0.45 Å, same Pfam family (61%; TM 0.99); 4 training structures match | 0 / 3 | 0 / 3 |
| rnase_a | 1RUV | 4 | 3 / 3: 6ETK at 0.33 Å, same Pfam family (100%; TM 1.00); 3 training structures match | 0 / 3 | 0 / 3 |
| enolase | 7ENL | 5 | 3 / 3: 4MKS at 0.20 Å, same Pfam family (49%; TM 0.95); 16 training structures match | 0 / 3 | 0 / 3 |
| beta_lactamase_a | 1BTL | 5 | 3 / 3: 1M40 at 0.24 Å, same Pfam family (99%; TM 0.99); 5 training structures match | 0 / 3 | 0 / 3 |
| triosephosphate_isomerase | 1TPH | 5 | 3 / 3: 4OBT at 0.74 Å, same Pfam family (62%; TM 0.97); 8 training structures match | 0 / 3 | 0 / 3 |
| tyrosine_phosphatase | 1BZC | 5 | 3 / 3: 1WCH at 1.00 Å, same Pfam family (37%; TM 0.84); 1 training structures match | 0 / 3 | 0 / 3 |
| serine_triad_1SGT | 1SGT | 3 | 3 / 3: 1ARB at 0.11 Å, same CATH superfamily (< 20% or none; TM 0.52); 30 training structures match | 3 / 3: 1ARB at 0.11 Å, same CATH superfamily (< 20% or none; TM 0.52); 24 training structures match | 3 / 3: 3MD1 at 0.94 Å, none of these (< 20% or none; TM < 0.3); 8 training structures match |
| zinc_finger_1G2F | 1G2F | 4 | 3 / 3: 1G2D at 0.11 Å, same Pfam family (94%; TM 1.00); 64 training structures match | 0 / 3 | 0 / 3 |

Leaked over all sites and deals: random 42 / 42; sequence-disjoint (< 30 % identity) 9 / 42; fold-disjoint (TM-score < 0.5 and < 30 % identity) 6 / 42.

## 5. Cost

Apple M4 Pro, 12 CPUs, 24 GiB, 12 threads. Indexing the ~800 training structures of a fold: median 0.6 s. Auditing the ligand pockets of the ~200 test structures against that index at 50%: median 3.1 s, longest 4.5 s.

## 6. Commands

    python3 -I bench/fetch_mmseqs.py
    python3 -I bench/run_split_leakage.py

What the runner runs:

    bench/bin/mmseqs/bin/mmseqs easy-search $TMP/chains.fasta $TMP/chains.fasta $TMP/seq.m8 $TMP/tmp_mmseqs -s 7.5 -e 0.001 --max-seqs 10000 --threads 12 -v 1 --format-output query,target,fident,alnlen,qcov,tcov,evalue
    bench/bin/foldseek/bin/foldseek easy-search $TMP/all $TMP/all $TMP/fold.m8 $TMP/tmp_foldseek --exhaustive-search 1 -e 10 --max-seqs 10000 --threads 12 -v 1 --format-output query,target,fident,alntmscore,qtmscore,ttmscore,evalue
    3dgrep index train/ -o train.3dg
    3dgrep audit-split --train train.3dg --test test/ --coverage 0.5 --json
    3dgrep audit-split --train train.3dg --test test/ --coverage 0.5 --min-matched 6 --json
    3dgrep audit-split --train train.3dg --test test/ --sites sites.txt --coverage 1.0 --min-residues 3 --min-matched 3 --json

Versions: 3dgrep `0.1.0`, MMseqs2 `79655858e784fa74dbf2ceea97910208720dbdee`, Foldseek `da3e12287c662f91caa07313f83f6731b7ced430`; Python 3.12.2; 2026-12-27.
