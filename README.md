# 3dgrep

![The catalytic triads of trypsin (1SGT) and subtilisin (1CSE) superposed by 3dgrep](film/out/hero_convergent.png)

**grep searches text. 3dgrep searches 3D protein geometry.**

Give it a few residues, or the pocket around a ligand, and it finds every structure in an index
that holds the same amino acids in the same arrangement in space, in any sequence order, on any
fold, across chains. Trypsin and subtilisin share no sequence and no fold; their catalytic triads
superpose at 0.85 Å, and 3dgrep finds one from the other.

It is one offline binary written in [Blood](https://github.com/anomalyco/blood): an indexer, a
search, an interactive 3D viewer for the terminal, a train/test split auditor, and an MCP server
for AI agents that the compiler guarantees cannot open a network connection.

- Trailer (26 s): [`film/out/3dgrep_trailer.mp4`](film/out/3dgrep_trailer.mp4)
- Browser demo (the search engine compiled to WebAssembly): <https://luizpiochi.com/3dgrep/> (source in [`site/`](site/index.html))
- Repository: <https://github.com/lupiochi/3dgrep>

## Built for AI Scientists & Coding Agents

![An agent asks which human proteins share the imatinib pocket of 1IEP and whether any leak into a test set; 3dgrep mcp answers in two tool calls: 280 human kinases with ABL1, ABL2 and DDR1 on top, and 7 leaked pockets flagged](site/media/agent_loop.gif)

3dgrep is made to be called by a model as much as by a person. `3dgrep mcp` gives an agent four
tools over a local index: answers small enough to read, fast enough to loop on, and a sandbox the
compiler checks. Setup is under [MCP server for AI agents](#mcp-server-for-ai-agents).

### A two-step agent workflow

Real output of `3dgrep mcp`, abridged: fields dropped and numbers rounded to three decimals,
nothing else changed.

**1. Screen one inhibitor pocket across 20,550 human proteins.** The agent names a structure and a
ligand; 3dgrep takes the 28 residues around imatinib as the query.

```text
agent  -> search_ligand_pocket
          {"structure": "kinase/1IEP.cif", "ligand": "STI", "max_hits": 3}

3dgrep <- {"query": "1IEP", "total_hits": 281, "truncated": false,
           "hits": [
             {"structure": "AF-P00519-F1-model_v6", "matched": 24, "rmsd": 0.659, "cacb_rmsd": 0.544},
             {"structure": "AF-P42684-F1-model_v6", "matched": 22, "rmsd": 0.695, "cacb_rmsd": 0.568},
             {"structure": "AF-Q08345-F1-model_v6", "matched": 18, "rmsd": 0.748, "cacb_rmsd": 0.575}
           ]}
```

The three hits are ABL1, ABL2 and DDR1, all known imatinib targets. `rmsd` is over CA, CB and the
functional tip of every matched residue; each hit also carries the residue-to-residue mapping and
the rigid transform. Of the 281 hits, the benchmark judges the 280 that are reviewed UniProt
entries, and all 280 are protein kinases.

**2. Audit a train/test split before training on it.** The index is the training set (882
complexes); the test folder holds 220 complexes, none above 30 % sequence identity to any
training chain.

```text
agent  -> audit_dataset_split
          {"test_dir": "test", "max_rmsd": 1.0, "max_sites": 3}

3dgrep <- {"summary": {"test_structures": 220, "sites": 309, "leaked_sites": 7,
                       "leaked_structures": 7, "train_structures": 882},
           "min_matched": 6, "max_rmsd": 1.0,
           "sites": [
             {"structure": "1KY3", "site": "GDP", "leaked": true, "train": "4TMX", "matched": 10, "rmsd": 0.279},
             {"structure": "1PPL", "site": "XYS", "leaked": true, "train": "4RS2", "matched": 4, "rmsd": 0.524},
             {"structure": "3GJ0", "site": "GDP", "leaked": true, "train": "4TMX", "matched": 10, "rmsd": 0.345}
           ]}
```

Seven test complexes have a ligand pocket that recurs in a training structure within 1.0 Å,
although the split is sequence-disjoint. A sequence filter cannot see that; this call can. A match
needs at least six residues; a site of four or five, like the xylose site of 1PPL, must match
whole. The split is one of the five sequence-disjoint splits of
[`bench/SPLIT_LEAKAGE.md`](bench/SPLIT_LEAKAGE.md).

### Four guarantees

- **Context-window precision.** Matches are aligned on three points per residue: CA, CB and the
  side chain's functional tip (CA, CB, F). On the human-proteome benchmark that leaves 38 times
  fewer false positives than the alternative measured under [Benchmarks](#benchmarks) (501
  against 19,019). The agent reads compact JSON with a few hundred true hits; its context window
  is not flooded with nearly twenty thousand spurious rows.
- **Sub-second single-file `mmap` loops.** Quantized 3D coordinates live inside the one `.3dg`
  index file, which a query memory-maps. The median motif query over the 20,550-protein human
  proteome takes 155 ms (12 catalytic-motif queries, 592 ms at the 95th percentile), and no
  target `.cif` file is opened again.
- **Compile-time capability sandbox.** 3dgrep is written in Blood and depends only on packages
  that ship with it. The MCP entry point is declared `needs { std.sys.Fs, std.sys.Stdio }` and
  every tool handler `needs { std.sys.Fs }`, so the compiler proves that a tool call cannot reach
  the network, start a subprocess, call foreign code or use `std.Unsafe`. `--root` confines the
  structure files a call may read to one folder.
- **Human-in-the-loop verification.** `--tui` draws any hit superposed on the query with all
  heavy atoms, in Braille cells, in any terminal, including over SSH. The browser demo runs the
  same search core as WebAssembly inside the page, so no structure is uploaded anywhere.

## Features

| Command | What it does |
| --- | --- |
| `3dgrep index` | Indexes a folder of mmCIF or PDB files, recursively, into one file. 20,550 human AlphaFold models in 37.4 s. |
| `3dgrep query -r` | Finds a residue motif (for example a catalytic triad) in the index and reports every hit as a residue-to-residue mapping with its RMSD. |
| `3dgrep query --ligand` | Uses the residues around a bound ligand as the query, to find the same binding pocket in other proteins. |
| `3dgrep query --tui` | Opens the hits in an interactive 3D viewer in the terminal: side chains and bonds of the query and the hit, superposed, drawn in Braille cells. Works over SSH. |
| `3dgrep audit-split` | Checks a machine-learning train/test split for binding pockets of the test set that recur in 3D in the training set. |
| `3dgrep mcp` | Serves the index to AI agents over MCP on stdio. No network access, file reads confined to one folder. |
| Browser demo | The same search core as a WebAssembly module, running locally in the page: <https://luizpiochi.com/3dgrep/>. |

![Frame from the trailer. Left: the terminal viewer of 3dgrep query --tui showing trypsin against subtilisin](film/out/hero_hud.png)

## Quickstart

**Prebuilt binary (macOS Apple Silicon)**, macOS 15 or later, no compiler needed:

```sh
curl -fsSL https://github.com/lupiochi/3dgrep/releases/download/v0.1.0/3dgrep-v0.1.0-macos-arm64.tar.gz | tar xz
cd 3dgrep-v0.1.0-macos-arm64 && ./3dgrep index -o demo.3dg testdata/serine_proteases
```

The archive holds trypsin (1SGT) and subtilisin (1CSE), so
`./3dgrep query -s testdata/serine_proteases/1SGT.cif -r A:57,A:102,A:195 --tui demo.3dg` finds one
from the other right away.

**From source (Linux, macOS)**, with [Blood](https://github.com/anomalyco/blood) 0.0.23 or later.
Linux is untested so far:

```sh
blood build --release -o 3dgrep
```

Index a folder of structures, then search it:

```sh
# index every .cif / .pdb file under structures/
./3dgrep index -o index.3dg structures/

# the catalytic triad of trypsin 1SGT, shown in the 3D terminal viewer
./3dgrep query --structure 1SGT.cif -r A:57,A:102,A:195 --tui index.3dg

# the imatinib pocket of ABL1 (ligand STI in 1IEP) against the index
./3dgrep query --structure 1IEP.cif --ligand STI index.3dg

# does any binding pocket of the test set recur in the training set?
./3dgrep audit-split --train train/ --test test/ --min-matched 6 --max-rmsd 1.0
```

Useful options of `query`: `--partial auto` (a motif of four or more residues may miss one),
`--group` (match by physicochemical class instead of exact amino acid; index with `--groups`),
`--min-plddt 50` (skip low-confidence residues of predicted models), `--json`.

## MCP server for AI agents

`3dgrep mcp` speaks MCP over stdio and offers four tools: `search_3d_motif`,
`search_ligand_pocket`, `superimpose_motifs` and `audit_dataset_split`. With `--root` it reads
structure files inside that folder only.

Claude Code, `.mcp.json` (checked with Claude Code 2.1.358):

```json
{
  "mcpServers": {
    "3dgrep": {
      "command": "/absolute/path/to/3dgrep",
      "args": ["mcp", "--root", "/absolute/path/to/structures", "/absolute/path/to/index.3dg"]
    }
  }
}
```

OpenCode, `opencode.json` (checked with OpenCode 1.18.27):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "3dgrep": {
        "type": "local",
        "command": ["/absolute/path/to/3dgrep", "mcp", "--root", "/absolute/path/to/structures", "/absolute/path/to/index.3dg"]
      }
    }
  }
}
```

Or let OpenCode write its own config:

```sh
opencode mcp add 3dgrep -- /absolute/path/to/3dgrep mcp --root /absolute/path/to/structures /absolute/path/to/index.3dg
```

`opencode mcp list` should then show `3dgrep` as connected. OpenCode also still accepts the same
entry directly under `"mcp"`, a layout its schema marks as deprecated.

## Benchmarks

Measured on one laptop: Apple M4 Pro, 12 logical CPUs, 24 GiB of memory, 12 threads. Folddisco and
Foldseek are the official binaries. Bold marks the leader of a row. Full tables, commands and
methods: [`bench/HUMAN_PROTEOME.md`](bench/HUMAN_PROTEOME.md),
[`bench/archive_m9/FOLDDISCO_COMPARISON_M9.md`](bench/archive_m9/FOLDDISCO_COMPARISON_M9.md),
[`bench/SPLIT_LEAKAGE.md`](bench/SPLIT_LEAKAGE.md).

### 20,550 Human Proteome (AlphaFold)

Every first model of the human AlphaFold proteome, 10.9 million residues. 3dgrep against Folddisco.

| | 3dgrep | Folddisco | |
| --- | --- | --- | --- |
| Index build (12 threads) | **37.4 s, 3.72 GiB RAM** | 86.2 s, 13.08 GiB RAM | 2.3x faster, 3.5x less RAM |
| Motif query latency, median / 95th percentile over the 12 catalytic-motif queries | **155 / 592 ms** | 1,121 / 4,014 ms | 7.2x faster |
| Query peak memory | **207 MiB** | 1,171 MiB | 5.7x lower |
| Precision over 15 motif queries (TP / FP) | **78.0 %** (1,777 TP, **501 FP**) | 8.7 % (1,813 TP, 19,019 FP) | 38x fewer false positives |
| Mean sensitivity to 1st FP | 0.484 (0.548 with `--partial auto`) | **0.524** (default) | |
| Imatinib leukemia pocket screen (1IEP + STI, 28 residues) | **280 hits, 280/280 kinases, 10/10 known targets, 15.3 s.** ABL1, ABL2, DDR1, PDGFRB, PDGFRA are #1 to #5. With `--group`: 375 kinases in 384 hits, 10/10 targets, 64.8 s | 19,326 proteins returned in 17.4 s, 10/10 targets, all 491 human kinases among 18,835 other proteins | |
| Index size on disk | 2,379 MiB (119 KiB/protein). Embeds 3D coordinates, so a query maps the index and reads no structure file | **1,139 MiB** (57 KiB/protein). Position-less index | 2.1x smaller |

Query latency is the median and 95th percentile over 12 M-CSA catalytic-site queries. The 15
motif queries are those 12, the serine-protease triad and two zinc-finger queries, judged against
UniProt annotations.

### 1,000 Crystal Structures (M-CSA & Convergent Evolution)

1,000 PDB entries: twelve M-CSA enzyme families, the convergent serine proteases, zinc fingers,
kinases in both DFG states, and decoys. 3dgrep against Folddisco as 3D motif indexers.

| | 3dgrep | Folddisco | |
| --- | --- | --- | --- |
| Index build (12 threads) | **0.67 s**, 1.3 GiB RAM | 6.36 s, 8.4 GiB RAM | 9.5x faster |
| Motif query latency (p50 / p95) | **7.86 / 16.35 ms** | 50.00 / 111.9 ms | 6.4x faster |
| Query peak memory | **10 MiB** | 147 MiB | 14.7x lower |
| Index size on disk | 211 MiB (216 KiB/structure), embedded coordinates | **111 MiB** (114 KiB/structure), position-less | 1.9x smaller |
| Total false positives across 12 M-CSA queries | **8** default / **12** `--partial auto` | 583 default / **1** `--confident` | |
| Mean sensitivity to 1st FP (12 M-CSA families) | 0.783 default / 0.898 `--partial auto` | **0.949** default / 0.832 `--confident` | |

#### Task Paradigm Differences

Foldseek is a global fold aligner. Its `createdb` (0.33 s, 2.5 MiB) stores each chain as a 1D 3Di
sequence, not a 3D motif index, and a search works through those sequences at query time: 651 ms
at the median and 876 MiB per query on this corpus. It answers a different question, so it is
compared by task.

| Task | 3dgrep | Folddisco | Foldseek (global 3Di fold aligner) |
| --- | --- | --- | --- |
| Cross-fold convergent subtilisins (1SGT trypsin triad as the query) | **13 / 13** | 0 / 13 | 2 / 13 |
| Kinase conformational state (DFG-out / DFG-in kinases found) | **11/12 and 8/13, 0 wrong-state, 0 non-kinase** (`--partial auto`) | 10/12 and 10/13 with 9 and 6 wrong-state kinases and 178 and 124 non-kinases (default). 9/12 and 7/13 with none (`--confident`) | Does not separate the states: returns all 25 kinases for either query, with 108 and 98 non-kinases |
| Same-fold homologs (12 M-CSA families, mean sensitivity to 1st FP) | 0.783 default / 0.898 `--partial auto` | 0.949 default | **1.00**: matches the global fold scaffold that family members share |

### 1,102 Holo Complexes: Train/Test Split Audit

1,102 protein-ligand crystal structures in 19 ligand classes, split 80/20 five times each way. A
test complex is leaked when a training complex of the same ligand class holds its pocket: at
least six residues and at least half of the pocket, same amino acids, within 1.0 Å.

| Split | Test complexes leaked | `audit-split` passes |
| --- | --- | --- |
| Random | 50.5 ± 1.2 % | 0 of 5 |
| Sequence-disjoint (< 30 % identity) | 4.2 ± 1.9 % (about 9 of 220) | 0 of 5 |
| Fold-disjoint (Foldseek TM < 0.5 and E > 1e-3) | 0.0 % | 3 of 5 |
| `3dgrep audit-split` de-leaked | 0.0 % | 5 of 5 |

Of the 3,115 pairs of complexes that share a pocket, 767 (24.6 %) are below 30 % sequence
identity. All but one of those pairs are related by fold. One audit of 220 test complexes against
882 training complexes takes about 23 s.

### When to Use Which Tool

- **Use 3dgrep** for cross-fold convergent motifs, selective drug-pocket off-target screening,
  fast local proteome triage (median motif query 155 ms), ML dataset de-leaking (`audit-split`), interactive 3D
  inspection over SSH (`--tui`), and offline capability-sandboxed AI agents (`mcp`).
- **Use Folddisco** when querying the pre-built indexes of the 53-million-structure AFDB50 set
  hosted by the Steinegger Lab, when minimizing index footprint with a position-less index
  (57 KiB/protein), or when matching active sites whose residues move between conformations,
  such as the protein tyrosine phosphatases (37 of 37 human members found, 3dgrep finds 3).
- **Use Foldseek** when searching for whole-chain structural homologs that share a global fold
  rather than a local 3D functional site.

## Building 8,300 Lines of Scientific Blood

3dgrep is 8,310 lines of Blood in 17 source files, with another 7,106 lines of tests in 18 files.
It depends only on packages that ship with Blood (`mcp`, `mcp.stdio`, `tui`) and builds to a
single executable of about 2.4 MiB.

- **A sandbox the compiler checks.** `package.blood` grants `.Fs`, `.Stdio`, `.Env`, `.Clock`,
  `.Tty` and `.Scheduler`. It grants no `.Net` and no `.Process`, and the source uses no
  `std.Unsafe`. Functions that touch files say so in their signature, for example
  `pub fn read_file_inside(root: str, asked: str) -> Vec<u8> needs { std.sys.Fs } fails { StoreError }`,
  so the claim that a query or an MCP call cannot reach the network can be read from the code.
- **Geometric hashing on residue triangles.** A key holds three residue types and their binned
  distances, nothing about sequence order, backbone direction or fold. That is why a site rebuilt
  on another backbone is still found.
- **One mapped index file.** Postings are delta-coded and split over 256 shards by residue-type
  triple. The file also carries a 24-byte record per residue (CA, CB and functional-tip
  coordinates, type, chain, number, confidence), so candidates are superposed straight from the
  memory-mapped file.
- **Parallel, memory-bounded build.** Parsing, hashing and shard encoding run on all cores (6.5x
  on 12 threads for 1,000 structures). Keys beyond `--key-memory` spill to sorted runs that are
  merged, which keeps the human proteome build at 3.72 GiB.
- **Functional-tip superposition.** Hits are aligned on CA, CB and one functional-tip point per
  side chain with a weighted Kabsch fit, and reported with a CA+CB RMSD beside it.

What was learned about the language along the way is in [`NOTES_BLOOD.md`](NOTES_BLOOD.md).

## Licence and data

3dgrep is released under the MIT licence, see [`LICENSE`](LICENSE).

Structures used in the benchmarks, the trailer and the demo come from the
[RCSB Protein Data Bank](https://www.rcsb.org) (CC0 1.0) and the
[AlphaFold Protein Structure Database](https://alphafold.ebi.ac.uk) (CC BY 4.0). Annotations come
from [UniProt](https://www.uniprot.org) (CC BY 4.0), the
[Mechanism and Catalytic Site Atlas](https://www.ebi.ac.uk/thornton-srv/m-csa/) and
[KLIFS](https://klifs.net). The comparisons use [Folddisco](https://github.com/steineggerlab/folddisco)
and [Foldseek](https://github.com/steineggerlab/foldseek).
