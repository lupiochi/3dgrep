# Hidden 3D pocket leakage in holo protein-ligand splits, and what it does to a predictor

_Written by `bench/run_holo_leakage_study.py` on 2026-12-27; raw numbers in `bench/holo_leakage.json` (not tracked). The summary between the two markers is written by hand and kept across runs; every table below it is generated._

<!-- hand:summary:begin (written by hand; run_holo_leakage_study.py keeps this block) -->

## Summary

**A sequence-disjoint split still leaks binding pockets; a fold-disjoint split, in this benchmark, does not.** On 1,102 holo complexes in 19 ligand classes, split 80/20 five times each way, a test complex counts as leaked when a training complex of the same ligand class holds its pocket: at least six residues and at least half of the pocket, same amino acids, within 1.0 Å.

| split | test complexes leaked | `audit-split` passes |
| --- | --- | --- |
| random | 50.5 ± 1.2 % | 0 of 5 |
| sequence-disjoint (< 30 % identity) | 4.2 ± 1.9 % (about 9 of 220) | 0 of 5 |
| fold-disjoint (Foldseek TM < 0.5 and E > 1e-3) | 0.0 % | 3 of 5 |
| `3dgrep audit-split` de-leaked | 0.0 % | 5 of 5 |

- **Where the hidden pockets are.** Of the 3,115 pairs of complexes that share a pocket, 767 (24.6 %) are below 30 % sequence identity, so a sequence split is free to put them on opposite sides. All but one of those are related by fold. The leak is concentrated in a few cofactor classes: pyridoxal phosphate (25 % of its test complexes), FAD (11 %), thiamine diphosphate (8 %), NAD, GTP/GDP and glutathione (6 % each). Ten such pairs are listed under "Concrete pairs", among them apoptosis-inducing factor against a ferredoxin reductase (24 % identity, 22 pocket residues at 0.58 Å) and haspin against CDK2 (12 residues at 0.56 Å).
- **What was not found.** Pocket sharing that hides from a fold split too. One pair in 3,115 qualifies, eIF5B·GTP against Ran·GDP, and it sits on the thresholds (TM-score 0.498 against 0.5, E-value 1.1e-3 against 1e-3; TM-align gives 0.66). At six residues and 1.0 Å, Foldseek already separates what 3dgrep would separate. Two things qualify that: the fold ties chain 738 of the 1,102 complexes into one group that never reaches a test set, so a fold-disjoint split tests on the other third only; and two of the five fold-disjoint splits still fail the audit, both on the same site, which is not a binding pocket in any useful sense: four residues around a crown ether from the crystallization mix (18-crown-6 in 5ZW7), matched whole in an unrelated training structure. The command audits sites of four and five residues and asks them to match whole; that rule produced 13 of the 881 leaked verdicts, all on sugars, polyethylene glycols and this crown ether, none on a designated ligand.
- **The command agrees with the search behind the tables** on all 5,996 pockets it audited across the 20 splits, at about 23 s for 220 test against 882 training complexes. Its buffer filter audited no glycerol, sulfate, ion or other listed additive, although 45 of them occur in the files.
- **The de-leaked split is not a substitute for a sequence split.** It removes every shared pocket and nothing else: 17.6 % of its test complexes keep a training homolog at 30 % identity or more, and the predictor scores higher under it (34.6 % Top-1) than under the sequence-disjoint split (27.4 %). It is a check to run on top of a sequence or fold split.
- **Predictor inflation: large when pooled, not shown inside a class.** Trained on the sequence-disjoint training set, the logistic-regression predictor names the ligand class of 52.2 % of the pocket-leaked test complexes and 26.1 % of the pocket-disjoint ones, +26.1 points Top-1 and +34.5 points Macro-F1 (chance is 5.3 %). But only 46 leaked test complexes exist over the five seeds, 22 of them pyridoxal phosphate, and inside the three classes that have at least five of each kind the difference is +7.6, 0.0 and −6.0 points, +0.5 on average. Most of the pooled gap is which classes leak, not the leak. In a random split, where half the test set is leaked, the gap is +43.4 points pooled and +24.0 inside classes, but most of those test complexes have a sequence relative in training as well, so that figure measures an unaudited split and not the pocket alone.

**Limits.** The predictor is deliberately simple (amino-acid composition of pocket and chain) and weak; a model that reads 3D coordinates could use a shared pocket more than this one does, and that was not tested. Ten of the 1,112 downloaded complexes are left out because 3dgrep's reader does not see a ligand modelled only as a second alternate conformation. The sulfonamide class has 32 complexes instead of 60, and the three drug classes hold one protein family each, so they fall whole on one side of a split (the type-II kinase class is never tested under the sequence-disjoint split). Sharing a pocket here means the same residue types in the same places; pockets that bind the same ligand with different residues are not counted.

Running the study also found a fault in the command, now fixed: its automatic mode took any ligand with an amino-acid end for a modified residue and skipped S-adenosylmethionine, the folates and peptide-like protease inhibitors, 112 of the 1,102 designated ligands.

<!-- hand:summary:end -->

## The benchmark

1102 crystal structures of a protein with a bound ligand, in 19 ligand classes, chosen by `bench/fetch_holo.py` through the RCSB search API (and KLIFS for the two kinase classes) and pinned with their SHA-256 in `bench/holo_manifest.json`. All are X-ray structures of proteins only, at 2.5 Å or better, of at most 1500 residues, released by 2023-12-31. A class is filled round by round: one entry per 50 %-identity sequence cluster of the longest protein chain per round, at most 8 rounds, 60 entries a class; a class whose ligand varies takes a different ligand each time it returns to a cluster. An entry belongs to one class. Each complex has one designated ligand, and its pocket is the residues within 5 Å of the first copy of that ligand in the file. 10 of the 1112 downloaded complexes are left out (2W3B, 3GJU, 5FEW, 5M3Z, 5RC4, 5SAO, 6XBT, 7L7X, 7V1G, 8SA9): their ligand is modelled only as a second alternate conformation, and 3dgrep's reader keeps the atoms without an alternate-conformation letter and those of conformation A, so it does not see the ligand.

| class | what | complexes | 50 % clusters | 30 % clusters | designated ligands | median pocket (residues) |
| --- | --- | --- | --- | --- | --- | --- |
| kinase_type2 | protein kinase, type-II inhibitor (DFG-out, back pocket) | 60 | 43 | 39 | 53 different ligands | 28 |
| kinase_type1 | protein kinase, type-I inhibitor (DFG-in, front cleft) | 60 | 60 | 56 | 58 different ligands | 21 |
| ca_sulfonamide | carbonic anhydrase, sulfonamide inhibitor | 32 | 6 | 3 | 31 different ligands | 18 |
| protease_inhibitor | aspartic protease, inhibitor | 58 | 14 | 12 | 49 different ligands | 28 |
| folate | folate and antifolates | 59 | 42 | 31 | C2F, D16, DHF, FFO, FOL, LYA, MTX, THG, TOP | 20 |
| steroid | steroid hormones and bile acids | 60 | 60 | 52 | 14 different ligands | 17 |
| nucleoside | nucleosides and nucleoside analogs | 60 | 60 | 59 | 13 different ligands | 18 |
| tpp | thiamine diphosphate | 60 | 33 | 25 | TPP | 21 |
| glutathione | glutathione | 60 | 60 | 45 | GSH, GTX | 15 |
| coa | coenzyme A and acetyl-CoA | 59 | 59 | 54 | ACO, COA | 24 |
| plp | pyridoxal phosphate | 56 | 56 | 44 | PLP, PMP | 19 |
| sam_sah | S-adenosylmethionine and S-adenosylhomocysteine | 59 | 59 | 57 | SAH, SAM | 25 |
| fmn | flavin mononucleotide | 60 | 60 | 44 | FMN | 25 |
| heme | heme | 60 | 60 | 53 | HEM | 28 |
| gtp_gdp | GTP, GDP and analogs | 59 | 59 | 56 | GDP, GNP, GSP, GTP | 25 |
| nadp | NADP(H) | 60 | 60 | 57 | NAP, NDP | 32 |
| fad | flavin adenine dinucleotide | 60 | 60 | 58 | FAD | 42 |
| nad | NAD(H) | 60 | 60 | 52 | NAD, NAI | 33 |
| atp_adp | ATP, ADP and analogs | 60 | 60 | 56 | ACP, ADP, AGS, ANP, ATP | 21 |

The 50 % and 30 % columns count the sequence clusters of the RCSB for the longest protein chain of each entry: how many different proteins and how many different protein families a class spans. The classes that follow a drug family (the kinase inhibitors, the sulfonamides, the protease inhibitors) hold one protein family each by construction; the cofactor classes span many.

## What was compared

- **Sequence.** MMseqs2 `easy-search -s 7.5 -e 0.001`, every chain against every chain (1541 distinct chains). Two complexes are tied when any two of their chains align at 30 % identity or more: 4810 tied pairs.
- **Fold.** Foldseek `easy-search --exhaustive-search 1`, every chain against every chain. Two complexes are tied when any two of their chains reach TM-score 0.5 (normalised by either chain) or an E-value of 0.001 or less, or when they are tied by sequence: 20860 tied pairs.
- **Pocket.** `3dgrep`: the pocket of every complex searched in an index of all 1102 with the settings of `3dgrep audit-split --min-matched 6 --max-rmsd 1.0`. A pocket is shared when another complex matches at least half of its residues and at least 6 of them, with the same amino acids, within 1.0 Å over CA, CB and the functional tip of the side chains. 652 of the 1102 designated pockets are found in at least one other complex, in 3115 pairs of complexes. For the de-leaked split the pockets of the other ligands that `audit-split` audits by itself are searched too (405 more pockets), and two complexes are tied when either holds any audited pocket of the other: 3213 tied pairs.

A split of each kind keeps tied complexes on one side: the groups are the connected components of the ties, and whole groups are dealt to the test set, in an order drawn from the seed, until it holds 20 % of the complexes. Five seeds for each kind. Because a tie is never cut, no test complex of a sequence-disjoint split has a training complex at 30 % identity or more, and likewise for the other kinds.

Ties chain: the fold ties join 738 of the 1102 complexes (67.0 %) into one group (Rossmann-like and other nucleotide-binding folds, joined through intermediates), which is larger than a test set and so always stays in training. The test sets of the fold-disjoint splits are drawn from the other 364 complexes only, and are not a random sample of the benchmark.

| split | groups | largest groups (complexes) | groups of one | test complexes |
| --- | --- | --- | --- | --- |
| random | 1102 | 1, 1, 1, 1, 1 | 1102 | 220 |
| sequence-disjoint (< 30 % identity) | 457 | 129, 104, 38, 33, 32 | 329 | 220 |
| fold-disjoint (TM-score < 0.5, E-value > 1e-3) | 133 | 738, 33, 31, 22, 12 | 79 | 220 |
| `3dgrep audit-split` de-leaked | 500 | 130, 66, 36, 35, 33 | 382 | 220 |

A test pocket is **leaked** when a training complex of the **same ligand class** shares it. That is the kind of leak a ligand-class predictor can use. Shared with a training complex of any class is reported beside it.

## Table 1. Hidden 3D pocket leakage rate

Share of the test complexes of each split that still have, in the training set: a sequence relative, a fold relative, their pocket in any complex, their pocket in a complex of the same ligand class. Mean ± standard deviation over the 5 seeds; the last column is the mean number of leaked test complexes over the mean size of the test set.

| split | ≥ 30 % identity in training | fold relative in training | pocket in training, any class | pocket in training, same class (leaked) | leaked / test |
| --- | --- | --- | --- | --- | --- |
| random | 67.7 ± 2.7 % | 90.9 ± 2.0 % | 57.5 ± 1.1 % | **50.5 ± 1.2 %** | 111.2 / 220 |
| sequence-disjoint (< 30 % identity) | 0.0 ± 0.0 % | 72.5 ± 9.3 % | 4.6 ± 2.2 % | **4.2 ± 1.9 %** | 9.2 / 220 |
| fold-disjoint (TM-score < 0.5, E-value > 1e-3) | 0.0 ± 0.0 % | 0.0 ± 0.0 % | 0.0 ± 0.0 % | **0.0 ± 0.0 %** | 0.0 / 220 |
| `3dgrep audit-split` de-leaked | 17.6 ± 3.5 % | 83.6 ± 4.3 % | 0.0 ± 0.0 % | **0.0 ± 0.0 %** | 0.0 / 220 |

### Where the shared pockets are

The same question without a split: every pair of complexes of which one holds the designated pocket of the other, by what the sequence search and the fold search say about the pair.

| pairs of complexes that share a pocket | pairs | share | of one ligand class | share |
| --- | --- | --- | --- | --- |
| 30 % identity or more: both splits keep them together | 2348 | 75.4 % | 1903 | 77.1 % |
| below 30 % identity, fold-related: **hidden from a sequence-disjoint split** | 766 | 24.6 % | 564 | 22.9 % |
| below 30 % identity and not fold-related: **hidden from both** | 1 | 0.0 % | 1 | 0.0 % |
| all | 3115 |  | 2468 |  |

### Checked with the real command

Every one of the 20 splits was written to a training folder and a test folder, the training folder indexed, and the test folder audited with `3dgrep audit-split --train train.3dg --test test/ --json --min-matched 6 --max-rmsd 1.0` in its automatic mode, which finds the ligands itself and audits the pocket of each: the designated ligand and any other organic ligand of six heavy atoms or more in the file.

| split | pockets audited a split | leaked, mean | leaked, range | audits that pass (exit status 0) |
| --- | --- | --- | --- | --- |
| random | 301 | 163.0 | 156–167 | 0 of 5 |
| sequence-disjoint (< 30 % identity) | 305 | 12.8 | 7–20 | 0 of 5 |
| fold-disjoint (TM-score < 0.5, E-value > 1e-3) | 294 | 0.4 | 0–1 | 3 of 5 |
| `3dgrep audit-split` de-leaked | 299 | 0.0 | 0–0 | 5 of 5 |

Over all 5996 audited pockets the command's verdict and the all-against-all search behind the tables agree in 5996 and differ in none. 0 of those searches stopped at the seed limit. One audit of 220 test complexes against 882 training complexes took 23.1 s on average (18.5–27.0 s), single-threaded search.

**Small sites.** 13 of the 881 leaked verdicts are matches of fewer than 6 residues. The command audits a site of 4 or 5 residues too, and because such a site cannot match 6 it has to match whole. None is a designated pocket (the smallest of those has 8 residues), so the tables above do not count them; all are sites of a second molecule in the file, and they are what is left of the leaked pockets under the fold-disjoint split: XYS of 1PPL (4 residues; random, sequence-disjoint (< 30 % identity)); HSQ of 3K1W (4 residues; random); 1PG of 4D5E (5 residues; random); PE3 of 4UOV (5 residues; random); O4B of 5ZW7 (4 residues; fold-disjoint (TM-score < 0.5, E-value > 1e-3), sequence-disjoint (< 30 % identity)).

**Buffer filter.** Run on the whole benchmark, the automatic mode audits 1518 pockets of 503 different ligands in 1109 complexes of the 1112 downloaded, the designated ligand of each of the 1102 complexes of the study among them. None of them is on the exclusion list of buffers, salts, ions, cryoprotectants and detergents. The files do hold such molecules: 45 ids of the list occur, the commonest being GOL (in 220 complexes), MG (in 200 complexes), SO4 (in 158 complexes), EDO (in 145 complexes), CL (in 132 complexes), NA (in 91 complexes), ZN (in 69 complexes), ACT (in 60 complexes), PO4 (in 54 complexes), CA (in 52 complexes). The ligands audited most often: FAD (91), HEM (68), FMN (63), GSH (60), TPP (60), NAD (57), NAP (53), PLP (50), COA (48), SAH (41), ADP (36), NDP (31), GDP (30), ADN (24).

### Which classes leak

Test complexes of the sequence-disjoint and of the fold-disjoint splits, pooled over the five seeds (a complex counts once for every seed in which it is a test complex), by ligand class.

| class | test, sequence-disjoint | leaked | rate | test, fold-disjoint | leaked | rate |
| --- | --- | --- | --- | --- | --- | --- |
| kinase_type2 | 0 | 0 | - | 0 | 0 | - |
| kinase_type1 | 4 | 2 | 50.0 % | 0 | 0 | - |
| ca_sulfonamide | 64 | 0 | 0.0 % | 64 | 0 | 0.0 % |
| protease_inhibitor | 116 | 0 | 0.0 % | 0 | 0 | - |
| folate | 97 | 0 | 0.0 % | 11 | 0 | 0.0 % |
| steroid | 53 | 0 | 0.0 % | 149 | 0 | 0.0 % |
| nucleoside | 60 | 1 | 1.7 % | 112 | 0 | 0.0 % |
| tpp | 38 | 3 | 7.9 % | 14 | 0 | 0.0 % |
| glutathione | 16 | 1 | 6.2 % | 42 | 0 | 0.0 % |
| coa | 71 | 2 | 2.8 % | 166 | 0 | 0.0 % |
| plp | 88 | 22 | 25.0 % | 12 | 0 | 0.0 % |
| sam_sah | 71 | 0 | 0.0 % | 44 | 0 | 0.0 % |
| fmn | 53 | 0 | 0.0 % | 82 | 0 | 0.0 % |
| heme | 74 | 0 | 0.0 % | 188 | 0 | 0.0 % |
| gtp_gdp | 80 | 5 | 6.2 % | 38 | 0 | 0.0 % |
| nadp | 41 | 0 | 0.0 % | 22 | 0 | 0.0 % |
| fad | 62 | 7 | 11.3 % | 32 | 0 | 0.0 % |
| nad | 47 | 3 | 6.4 % | 24 | 0 | 0.0 % |
| atp_adp | 65 | 0 | 0.0 % | 100 | 0 | 0.0 % |

### Concrete pairs

565 pairs of complexes of one ligand class share a pocket below 30 % sequence identity (the two lower rows of the table above); 68 of them were on opposite sides of at least one of the five sequence-disjoint splits. Shown: every pair that the fold search does not relate either; then, of the pairs a sequence-disjoint split did separate, the one with the most matched residues of every ligand class, then the best of the rest; each complex once. The complex whose pocket was searched is the test one. Sequence identity is given twice: what MMseqs2 found between any two chains of the pair, and an exact Smith-Waterman alignment (BLOSUM62, gap 11 + 1) of the two chains that line the pockets, as identical positions over aligned columns (a local alignment: a short one can be high by chance). TM-score likewise: the Foldseek search behind the split (3Di + amino-acid alignment, with its E-value), and a TM-align superposition of the pair (`foldseek --alignment-type 1`), the higher of the two normalisations, best chain pair.

| train_pdb (ligand) | test_pdb (ligand) | ligand class | sequence identity | Foldseek TM-score | pocket residues matched | 3dgrep functional RMSD | hidden from |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4TMX (GTP) | 3GJ0 (GDP) | gtp_gdp | none found; SW 28 % over 61 | 0.498 (E 1.1e-03); TM-align 0.663 | 10 of 19 | 0.34 Å | sequence and fold; apart in 2 of 5 sequence-disjoint splits |
| 5FS8 (FAD) | 2GQW (FAD) | fad | 24 %; SW 25 % over 358 | 0.840 (E 7.1e-33); TM-align 0.887 | 22 of 42 | 0.58 Å | sequence; apart in 2 of 5 sequence-disjoint splits |
| 6WFN (ACO) | 5HGZ (ACO) | coa | 25 %; SW 25 % over 157 | 0.871 (E 3.3e-11); TM-align 0.915 | 15 of 27 | 0.56 Å | sequence; apart in 1 of 5 sequence-disjoint splits |
| 3O9Z (NAD) | 6O15 (NAD) | nad | none found; SW 24 % over 129 | 0.711 (E 1.9e-15); TM-align 0.818 | 15 of 30 | 0.56 Å | sequence; apart in 2 of 5 sequence-disjoint splits |
| 4QTC (38Z) | 7QHL (D5P) | kinase_type1 | none found; SW 35 % over 69 | 0.486 (E 1.4e-06); TM-align 0.666 | 12 of 20 | 0.56 Å | sequence; apart in 1 of 5 sequence-disjoint splits |
| 3A9Z (PLP) | 6UY5 (PLP) | plp | 28 %; SW 27 % over 306 | 0.777 (E 1.2e-24); TM-align 0.850 | 12 of 18 | 0.93 Å | sequence; apart in 1 of 5 sequence-disjoint splits |
| 4TXJ (THM) | 3UAW (ADN) | nucleoside | none found; SW 25 % over 210 | 0.732 (E 1.1e-13); TM-align 0.853 | 10 of 15 | 0.43 Å | sequence; apart in 2 of 5 sequence-disjoint splits |
| 4KXV (TPP) | 3AHC (TPP) | tpp | none found; SW 30 % over 90 | 0.770 (E 6.8e-26); TM-align 0.908 | 10 of 20 | 0.49 Å | sequence; apart in 1 of 5 sequence-disjoint splits |
| 5Y9Z (GSH) | 5J41 (GSH) | glutathione | 27 %; SW 27 % over 202 | 0.835 (E 4.3e-11); TM-align 0.907 | 10 of 14 | 0.64 Å | sequence; apart in 1 of 5 sequence-disjoint splits |
| 5G3Y (ADP) | 4EDH (ADP) | atp_adp | none found; SW 50 % over 18 | 0.497 (E 2.6e-06); TM-align 0.655 | 9 of 17 | 0.43 Å | sequence; apart in 1 of 5 sequence-disjoint splits |

- **4TMX / 3GJ0**: eIF5B (Translation initiation factor eIF5B (517-858) mutant D533N from C. thermophilum, bound to GTP and sodium) and GTP-binding nuclear protein Ran (Crystal structure of human RanGDP).
- **5FS8 / 2GQW**: APOPTOSIS-INDUCING FACTOR 1, MITOCHONDRIAL (Crystal structure of the G308E mutant of human apoptosis inducing factor) and ferredoxin reductase (Crystal structure of Ferredoxin reductase, BphA4 (oxidized form)).
- **6WFN / 5HGZ**: N-alpha-acetyltransferase 50 (Crystal structure of human Naa50 in complex with AcCoA and an inhibitor (compound 4a) identified using DNA encoded library technology) and N-alpha-acetyltransferase 60 (Crystal structure of human Naa60 in complex with acetyl-CoA).
- **3O9Z / 6O15**: Lipopolysaccharide biosynthesis protein wbpB (Crystal structure of the WlbA (WbpB) dehydrogenase from Thermus thermophilus in complex with NAD and alpha-ketoglutarate at 1.45 angstrom resolution) and Uncharacterized oxidoreductase YjhC (Crystal structure of a putative oxidoreductase YjhC from Escherichia coli in complex with NAD(H)).
- **4QTC / 7QHL**: Serine/threonine-protein kinase haspin (Structure of human haspin (GSG2) in complex with SCH772984 revealing the first type-I binding mode) and Cyclin-dependent kinase 2 (Crystal structure of Cyclin-dependent kinase 2/cyclin A in complex with 3,5,7-Substituted pyrazolo[4,3-d]pyrimidine inhibitor 24).
- **3A9Z / 6UY5**: Selenocysteine lyase (Crystal structure of ras selenocysteine lyase in complex with selenopropionate) and Cysteine desulfurase (E. coli cysteine desulfurase SufS with a spontaneously rotated beta-hairpin).
- **4TXJ / 3UAW**: Uridine phosphorylase (Crystal structure of uridine phosphorylase from Schistosoma mansoni in complex with thymidine) and Purine nucleoside phosphorylase deoD-type (Crystal structure of adenosine phosphorylase from Bacillus cereus complexed with adenosine).
- **4KXV / 3AHC**: Transketolase (Human transketolase in covalent complex with donor ketose D-xylulose-5-phosphate, crystal 1) and Xylulose 5-phosphate/fructose 6-phosphate phosphoketolase (Resting form of Phosphoketolase from Bifidobacterium Breve).
- **5Y9Z / 5J41**: Hematopoietic prostaglandin D synthase (Crystal structure of rat hematopoietic prostaglandin D synthase) and Glutathione S-transferase P (Glutathione S-transferase bound with hydrolyzed Piperlongumine).
- **5G3Y / 4EDH**: ADENYLATE KINSE (Crystal structure of adenylate kinase ancestor 1 with Zn and ADP bound) and Thymidylate kinase (The crystal structure of thymidylate kinase from Pseudomonas aeruginosa PAO1 in complex with ADP,TMP and Mg.).

## Table 2. Downstream ML metric inflation

A ligand-class predictor is trained on the training set of a sequence-disjoint split and asked for the class of every test complex (19 classes; one guess in 19 is 5.3 %). It never sees 3dgrep's output. Its inputs are 21 pocket numbers (the share of each amino acid among the pocket's residues, and their number) and 70 sequence numbers of the chain that lines the pocket (the share of each amino acid, of each pair of neighbouring residues in a seven-class alphabet, and the length), scaled on the training set. Two learners: multinomial logistic regression (L2 0.01, 2000 steps of plain gradient descent from zero, nothing tuned) and 1-nearest neighbour. The test complexes are then divided by what the table above found: **leaked** (their pocket is in a training complex of the same class) and **disjoint** (it is not). A test complex whose class has fewer than 5 training complexes is not scored, because no predictor could name its class.

Cells are Top-1 accuracy / Macro-F1, mean ± standard deviation over the five seeds. Macro-F1 is averaged over the classes that occur in the subset. The last two columns pool the test complexes of all seeds.

| predictor | all scored test complexes (207 a seed) | pocket-leaked (9 a seed) | pocket-disjoint (198 a seed) | Top-1 pooled over seeds, leaked vs disjoint | inflation, points (Top-1 / Macro-F1, pooled) |
| --- | --- | --- | --- | --- | --- |
| logistic regression, pocket + sequence | 27.4 ± 3.3 % / 27.1 ± 3.1 % | 51.5 ± 13.6 % / 58.2 ± 16.8 % | 26.3 ± 3.4 % / 25.2 ± 2.7 % | 52.2 % vs 26.1 % | **+26.1** / +34.5 |
| logistic regression, pocket composition | 28.8 ± 3.6 % / 26.4 ± 3.8 % | 38.5 ± 14.2 % / 43.1 ± 12.8 % | 28.5 ± 4.0 % / 26.4 ± 4.0 % | 37.0 % vs 28.3 % | **+8.7** / +15.9 |
| logistic regression, sequence k-mers | 12.4 ± 3.7 % / 11.2 ± 2.1 % | 22.0 ± 7.3 % / 25.7 ± 14.7 % | 11.9 ± 3.6 % / 11.0 ± 1.9 % | 21.7 % vs 11.7 % | **+10.0** / +7.7 |
| 1-nearest neighbour, pocket + sequence | 12.8 ± 3.5 % / 11.4 ± 2.2 % | 20.1 ± 17.0 % / 23.9 ± 23.3 % | 12.2 ± 3.2 % / 11.0 ± 1.8 % | 26.1 % vs 12.0 % | **+14.1** / +18.9 |

Not scored for want of training complexes of their class: 13 test complexes a seed on average (0–32).

### The same comparison inside each class

Leaked and disjoint test complexes are not spread evenly over the classes (see "Which classes leak"), so part of the gap above could be that leaky classes are simply easier. Below, the comparison is made inside each class that has at least five leaked and five disjoint scored test complexes when the seeds are pooled, for the first predictor of the table; the last rows average the per-class differences.

Sequence-disjoint split:

| class | leaked, scored | Top-1 | disjoint, scored | Top-1 | difference, points |
| --- | --- | --- | --- | --- | --- |
| kinase_type1 | 2 | 100.0 % | 2 | 0.0 % | - |
| protease_inhibitor | 0 | - | 116 | 0.0 % | - |
| folate | 0 | - | 97 | 5.2 % | - |
| steroid | 0 | - | 53 | 41.5 % | - |
| nucleoside | 1 | 100.0 % | 59 | 11.9 % | - |
| tpp | 3 | 66.7 % | 35 | 68.6 % | - |
| glutathione | 1 | 100.0 % | 15 | 33.3 % | - |
| coa | 2 | 50.0 % | 69 | 18.8 % | - |
| plp | 22 | 50.0 % | 66 | 42.4 % | +7.6 |
| sam_sah | 0 | - | 71 | 57.7 % | - |
| fmn | 0 | - | 53 | 13.2 % | - |
| heme | 0 | - | 74 | 48.6 % | - |
| gtp_gdp | 5 | 20.0 % | 75 | 20.0 % | +0.0 |
| nadp | 0 | - | 41 | 31.7 % | - |
| fad | 7 | 28.6 % | 55 | 34.5 % | -6.0 |
| nad | 3 | 100.0 % | 44 | 29.5 % | - |
| atp_adp | 0 | - | 65 | 15.4 % | - |
| **mean over the 3 classes with both** |  |  |  |  | **+0.5** |
| **the same, each class weighted by its leaked complexes** |  |  |  |  | **+3.7** |

Random split, where leaked test complexes are many (most of them also have a sequence relative in training, so this is the inflation of an unaudited split, not of the pocket alone):

| class | leaked, scored | Top-1 | disjoint, scored | Top-1 | difference, points |
| --- | --- | --- | --- | --- | --- |
| kinase_type2 | 55 | 89.1 % | 11 | 45.5 % | +43.6 |
| kinase_type1 | 30 | 73.3 % | 10 | 70.0 % | +3.3 |
| ca_sulfonamide | 40 | 100.0 % | 0 | - | - |
| protease_inhibitor | 65 | 100.0 % | 0 | - | - |
| folate | 38 | 60.5 % | 17 | 23.5 % | +37.0 |
| steroid | 12 | 100.0 % | 37 | 35.1 % | +64.9 |
| nucleoside | 7 | 28.6 % | 61 | 18.0 % | +10.5 |
| tpp | 65 | 87.7 % | 7 | 42.9 % | +44.8 |
| glutathione | 39 | 82.1 % | 31 | 38.7 % | +43.3 |
| coa | 9 | 22.2 % | 44 | 40.9 % | -18.7 |
| plp | 43 | 74.4 % | 14 | 64.3 % | +10.1 |
| sam_sah | 9 | 55.6 % | 44 | 34.1 % | +21.5 |
| fmn | 16 | 37.5 % | 41 | 14.6 % | +22.9 |
| heme | 18 | 83.3 % | 40 | 62.5 % | +20.8 |
| gtp_gdp | 43 | 74.4 % | 24 | 8.3 % | +66.1 |
| nadp | 25 | 20.0 % | 42 | 19.0 % | +1.0 |
| fad | 8 | 50.0 % | 48 | 43.8 % | +6.2 |
| nad | 26 | 69.2 % | 32 | 31.2 % | +38.0 |
| atp_adp | 8 | 12.5 % | 41 | 19.5 % | -7.0 |
| **mean over the 17 classes with both** |  |  |  |  | **+24.0** |
| **the same, each class weighted by its leaked complexes** |  |  |  |  | **+32.0** |

### The same predictor under the other splits

Top-1 accuracy / Macro-F1 over all scored test complexes of each kind of split (mean ± standard deviation over the seeds), and the same leaked-against-disjoint comparison where a split has leaked test complexes.

| split | logistic regression, pocket + sequence | logistic regression, pocket composition | logistic regression, sequence k-mers | 1-nearest neighbour, pocket + sequence |
| --- | --- | --- | --- | --- |
| random | 54.5 ± 1.1 % / 53.5 ± 1.7 % | 51.8 ± 1.1 % / 49.9 ± 2.4 % | 35.8 ± 2.5 % / 34.2 ± 1.9 % | 43.9 ± 3.1 % / 41.9 ± 2.3 % |
| sequence-disjoint (< 30 % identity) | 27.4 ± 3.3 % / 27.1 ± 3.1 % | 28.8 ± 3.6 % / 26.4 ± 3.8 % | 12.4 ± 3.7 % / 11.2 ± 2.1 % | 12.8 ± 3.5 % / 11.4 ± 2.2 % |
| fold-disjoint (TM-score < 0.5, E-value > 1e-3) | 19.0 ± 2.5 % / 17.2 ± 3.0 % | 17.6 ± 2.7 % / 15.6 ± 3.4 % | 7.9 ± 1.6 % / 7.0 ± 1.0 % | 9.4 ± 2.0 % / 9.5 ± 1.2 % |
| `3dgrep audit-split` de-leaked | 34.6 ± 5.5 % / 32.4 ± 3.8 % | 34.0 ± 2.7 % / 32.1 ± 3.2 % | 16.5 ± 3.3 % / 15.5 ± 2.4 % | 18.6 ± 2.3 % / 17.5 ± 0.7 % |

Random split, leaked against disjoint:

| predictor | all scored test complexes (220 a seed) | pocket-leaked (111 a seed) | pocket-disjoint (109 a seed) | Top-1 pooled over seeds, leaked vs disjoint | inflation, points (Top-1 / Macro-F1, pooled) |
| --- | --- | --- | --- | --- | --- |
| logistic regression, pocket + sequence | 54.5 ± 1.1 % / 53.5 ± 1.7 % | 75.9 ± 2.5 % / 63.6 ± 6.3 % | 32.5 ± 1.9 % / 32.9 ± 1.9 % | 75.9 % vs 32.5 % | **+43.4** / +28.5 |
| logistic regression, pocket composition | 51.8 ± 1.1 % / 49.9 ± 2.4 % | 70.3 ± 1.4 % / 58.2 ± 3.2 % | 32.9 ± 2.9 % / 31.6 ± 2.7 % | 70.3 % vs 32.9 % | **+37.4** / +26.0 |
| logistic regression, sequence k-mers | 35.8 ± 2.5 % / 34.2 ± 1.9 % | 56.7 ± 3.5 % / 42.8 ± 3.2 % | 14.5 ± 2.9 % / 13.9 ± 2.7 % | 56.7 % vs 14.5 % | **+42.1** / +28.8 |
| 1-nearest neighbour, pocket + sequence | 43.9 ± 3.1 % / 41.9 ± 2.3 % | 69.7 ± 4.7 % / 58.3 ± 5.5 % | 17.6 ± 3.2 % / 17.9 ± 1.9 % | 69.6 % vs 17.6 % | **+52.0** / +40.3 |

Fold-disjoint (TM-score < 0.5, E-value > 1e-3) split: no scored test complex is pocket-leaked, so there is nothing to compare.

`3dgrep audit-split` de-leaked split: no scored test complex is pocket-leaked, so there is nothing to compare.

## How to reproduce

```
python3 -I bench/fetch_holo.py                 # downloads the complexes bench/holo_manifest.json pins
python3 -I bench/fetch_mmseqs.py               # MMseqs2 into bench/bin/ (Foldseek is there from the comparison)
blood build --release -o 3dgrep
python3 -I bench/run_holo_leakage_study.py
```

- Machine: Apple M4 Pro, 12 CPUs, 24 GiB. Python 3.12.2, numpy 1.26.4.
- Versions: 3dgrep 0.1.0; MMseqs2 79655858e784fa74dbf2ceea97910208720dbdee; Foldseek da3e12287c662f91caa07313f83f6731b7ced430.
- `bench/bin/mmseqs/bin/mmseqs easy-search $TMP/chains.fasta $TMP/chains.fasta $TMP/seq.m8 $TMP/tmp_mmseqs -s 7.5 -e 0.001 --max-seqs 100000 --threads 12 -v 1 --format-output query,target,fident,alnlen,qcov,tcov,evalue` (2 s)
- `bench/bin/foldseek/bin/foldseek easy-search bench/data_holo/structures bench/data_holo/structures $TMP/fold.m8 $TMP/tmp_foldseek --exhaustive-search 1 -e 10 --max-seqs 100000 --threads 12 -v 1 --format-output query,target,fident,alntmscore,qtmscore,ttmscore,evalue` (73 s)
- `3dgrep audit-split --train bench/index/holo.3dg --test bench/data_holo/structures --json --min-matched 6 --max-rmsd 1.0` (158 s), for the list of ligands the command audits by itself
- `3dgrep index`: indexed 1112 structures (521741 residues, 92033960 triplets) into bench/index/holo.3dg: 309.0 MiB in 1500.32 ms (1.5 s)
- `3dgrep query bench/index/holo.3dg -s bench/data_holo/structures/1A28.cif --ligand STR --radius 5.0 --coverage 0.5 --max-rmsd 1.0 --max-hits 1000000 --json` and the like, one per complex, 10 at a time: 150 s for 1528 pockets; a pocket of fewer than 12 residues is searched with the coverage that asks for 6 of them, as `audit-split` does.
- `3dgrep audit-split --train train.3dg --test test/ --json --min-matched 6 --max-rmsd 1.0`, once per split.
- `bench/bin/foldseek/bin/foldseek easy-search $TMP/pairs $TMP/pairs $TMP/pairs.m8 $TMP/tmp_pairs --alignment-type 1 --exhaustive-search 1 -e 10 --tmscore-threshold 0.0 --threads 12 -v 1 --format-output query,target,qtmscore,ttmscore`

## The first pass

The first version of this report audited the 247 structures of the catalytic-site corpus that hold a ligand (286 pockets, crystallization buffers among them) with a floor of four matched residues. Under that looser rule 31.8 % of the test pockets of a random split, 16.0 % of a sequence-disjoint one and 15.4 % of a fold-disjoint one had a match in training; asking for six residues cut those to 18.8 %, 1.5 % and 0.7 %. This study replaces it: a corpus built for the question, buffers filtered out, six residues and 1.0 Å throughout, and ligand classes, which the first pass did not have. `bench/run_split_leakage.py` still runs the first pass; its report now goes to `bench/tmp/`.
