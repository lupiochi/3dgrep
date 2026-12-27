# The 3dgrep films

Two pieces live here: the 26-second product trailer, and a 15-second silent loop that shows an
agent using `3dgrep mcp` (see "The agent loop" at the end).

## The trailer

A 26-second product trailer, 1920x1080 at 60 frames a second, written in Blood with
[Bloodshot](https://github.com/anomalyco/bloodshot) 0.1.1.

| File | What it is |
| --- | --- |
| `out/3dgrep_trailer.mp4` | The rendered trailer (H.264 and AAC) |
| `out/hero_convergent.png` | Frame at 8.5 s: the two catalytic triads superposed |
| `out/hero_kinome.png` | Frame at 14.5 s: the human proteome scan |
| `out/hero_hud.png` | Frame at 19.0 s: the terminal viewer and the feature cards |
| `out/hero_endcard.png` | Frame at 24.0 s: the end card with its three badges |
| `src/trailer.blood` | The film: five scenes, the camera, the type and the soundtrack |
| `src/trailer_data.blood` | Generated: atomic coordinates and the terminal frame as Blood source |
| `extract_coords.py`, `capture_tui.py` | Write the two data files from the real structures and the real viewer |
| `data/triad.json`, `data/tui_frame.json` | The same data, for inspection |
| `build.sh` | Builds the film binary |

### Storyboard

| Scene | Time | On screen |
| --- | --- | --- |
| 1. What it is | 0.0 to 3.8 s | "grep searches text." then "3dgrep searches protein shapes." over a blurred trypsin ribbon |
| 2. Same site, different proteins | 3.8 to 10.8 s | Two proteins apart: "Two very different proteins." They glide together and the sites lock at 7.0 s: "Identical 3D active site.", "0.85 Å MATCH" |
| 3. One drug pocket, every human protein | 10.8 to 16.8 s | 20,550 nodes, one per human protein. "Take one leukemia drug pocket." / "Scan all 20,550 human proteins." The scan wave runs from 12.0 s to 13.4 s, then "280 human kinases found in 15s." with ABL1, ABL2, DDR1 |
| 4. Built for agents | 16.8 to 21.8 s | "Built for AI Agents & Bio-ML." over three cards beside the terminal viewer: "Clean answers" ("Hundreds of real hits, not 19,000 rows of noise"), "155 ms motif search" ("One index file. Nothing else to open."), "Safe to hand to an agent" ("The compiler proves it has no network access") |
| 5. End card | 21.8 to 26.0 s | Wordmark, "Instant local 3D protein motif & pocket search.", three badges |

The film is written for someone who sees it once with no background. It carries three ideas:
the same 3D site in proteins that look nothing alike, one drug pocket checked against every human
protein in seconds, and a tool that can be handed to an AI agent. Every line stays on screen at
full strength for about 1.5 seconds plus a quarter second per word, and no two lines arrive in
the same instant. The exception is the two question lines of scene 3: they arrive at 10.85 s and
11.25 s and fade from 13.15 s, so they are at full strength for 2.0 s and 1.6 s, short of the
2.75 s the rule asks for, because the answer needs the rest of the scene.

The score is in D minor at 120 BPM: a low two-note pulse on D2 and D1, a low pad (filter cutoff
440 Hz) through Dm, B flat, Gm and C, and low lock sounds on the text reveals, the snap at 7.0 s,
the scan at 12.0 s and the title at 21.8 s. It is mastered to -16.5 LUFS, and the mastered mix
fades out smoothly over the last 1.2 seconds, from 24.8 s to silence at 26.0 s.

### Where the pictures and figures come from

- The two proteins of scene 2 are trypsin 1SGT (chain A) and subtilisin Carlsberg 1CSE (chain E),
  drawn from the deposited coordinates in `testdata/serine_proteases/`; the film does not name
  them on screen. The superposition is the rotation and translation that `./3dgrep query --json`
  reports for the triad A:57, A:102, A:195; nothing is refitted for the film.
- 0.85 Å is the RMSD of that hit as 3dgrep reports it by default: 0.849 Å, weighted over CA, CB
  and the functional tip, rounded. It is the figure the terminal viewer shows in scene 4 (the
  CA+CB RMSD of the same hit is 0.842 Å).
- The terminal pane in scene 4 is a capture of the real `3dgrep query --tui` screen for the same
  query, typeset cell by cell.
- 20,550 proteins and the two timings are from `bench/HUMAN_PROTEOME.md`. 155 ms is the median
  motif query latency over the 12 catalytic-motif queries (the "155 ms Motif Search" badge).
  15.3 s, shown as "15s" in scene 3, is the 28-residue imatinib pocket screen that returns 280
  kinases with ABL1, ABL2 and DDR1 first.
- 2.4 MiB is the size of the `3dgrep` binary the film was made with: 2,492,835 bytes, which is
  2.38 MiB. The v0.1.0 release binary, a clean build of the same source, is 2,388,851 bytes (2.28 MiB).
- The scene 4 cards. "Hundreds of real hits, not 19,000 rows of noise" is the imatinib pocket
  screen in `bench/HUMAN_PROTEOME.md`: 3dgrep returns 280 proteins, all of them kinases, where the
  other motif search tool measured in that report returns 19,326 proteins for the same pocket.
  "155 ms motif search" is the median motif query latency, as on the end card. "One index file.
  Nothing else to open." is the index format: one `.3dg` file holds the coordinates, so a query
  does not open the structure files again. "The compiler proves it has no network access" is the
  capability row of the MCP server's entry point, `serve_mcp` in `src/mcp/server.blood`, which
  is declared `needs { std.sys.Fs, std.sys.Stdio }`. No function in `src/` asks for a network
  capability. The interactive terminal viewer, which an agent does not use, also asks for
  terminal capabilities and `std.os.Libc`.
- The node field of scene 3 is a schematic layout with the exact counts: 20,550 nodes, 280 lit.

### Build and render

The film is compiled inside a Bloodshot source checkout, with the toolchain that checkout pins,
so nothing is built in the 3dgrep root.

```sh
# once: unpack the Bloodshot v0.1.1 source into film/target/bloodshot, then install its toolchain
film/target/bloodshot/scripts/bloodshot setup

# regenerate the data (needs the built ./3dgrep), from the 3dgrep root
python3 -I film/capture_tui.py
python3 -I film/extract_coords.py

# build; "verify" also runs Bloodshot's verifier
film/build.sh
film/build.sh verify

# from film/target/bloodshot: check, take a still, render
cd film/target/bloodshot
./target/grep3d_trailer --lint
./target/grep3d_trailer --still /path/to/frame.png --at 8500ms
./target/grep3d_trailer -o /path/to/3dgrep_trailer.mp4 --backend ffmpeg
```

`film/target/` is ignored by version control. Rendering needs `ffmpeg` on the path.

## The agent loop

A 15-second silent loop, 2400x1360 at 60 frames a second (900 frames, no audio track), showing an
agent answering one drug-discovery question with two `3dgrep mcp` tool calls. The last frames are
the same picture as the first, so it repeats without a visible seam.

| File | What it is |
| --- | --- |
| `out/agent_loop.mp4` | The loop: H.264, yuv420p, no audio stream, faststart |
| `out/agent_loop_poster.jpg` | The frame at 13.0 s, 1800x1020 |
| `out/agent_loop.gif` | The same loop for a README: 960x544, 12.5 frames a second, one 128-colour palette, repeats forever |
| `agent_loop/index.html` | The animation: one page in which every pixel depends only on the time `t` |
| `agent_loop/capture.mjs` | Steps the page through its frames in headless Chrome and saves each as a PNG |
| `agent_loop/build.sh` | Captures the 900 frames and encodes the three files above |
| `extract_agent_loop.py` | Runs the real query and writes the atoms the page draws |
| `data/agent_loop.json`, `data/agent_loop.js` | That data: the pocket, the ligand and the three hits, already superposed |

The site and the root README use copies of the three output files in `site/media/`.

### What it shows

| Beat | Time | On screen |
| --- | --- | --- |
| 1. The question | 0.0 to 3.5 s | A prompt bar types: > "Which human proteins share the 3D binding pocket of imatinib (1IEP), and do any leak into our <30% seq-id test set?" |
| 2. The tool loop | 3.5 to 10.5 s | The prompt docks at the top. Header: "3dgrep mcp \| needs { std.sys.Fs } \| 0 network \| mmap". Left pane, "Tool call trace": at 3.8 s `1. search_ligand_pocket("1IEP.cif", "STI")`, tag "index: human.3dg", a sweep over "20,550 human proteins", then "280 human kinases, 0 non-kinases (15.3 s)" at 5.7 s; at 7.2 s `2. audit_dataset_split(test_dir: "test/")`, tag "index: train.3dg", a sweep over "309 test pockets", then "7 leaked <1.0 Å pockets hiding below 30% seq-id" at 8.6 s. Right pane, "3D pocket superposition": the 1IEP imatinib pocket in cyan, rotating, and in amber the matched residues of ABL1 (0.66 Å, 6.4 s), ABL2 (0.69 Å, 8.0 s) and DDR1 (0.75 Å, 9.4 s) snapping onto it |
| 3. The answer | 10.5 to 15.0 s | The split shrinks, "2 tool calls \| compact JSON \| zero context flood" appears, then the answer card: "Found 280 human kinases matching the 3D imatinib pocket (#1 ABL1 0.66 Å, #2 ABL2 0.69 Å, #3 DDR1 0.75 Å — 0 non-kinases) and flagged 7 leaked 3D pockets in test/ before training." It holds until 14.5 s, then everything returns to the first frame by 14.86 s |

The colours and fonts are the ones in `site/style.css`: background `#07080b`, 1 px borders
`#1c2230`, cyan `#22d3ee` for the query pocket, amber `#f59e0b` for the hits, crimson `#e11d48`
for the capability and status accents. The page asks for the site's monospace stack (JetBrains
Mono, SF Mono, ui-monospace, Menlo). On the machine that made the shipped files neither JetBrains
Mono nor SF Mono is installed, so the monospace face is Menlo; the answer card is San Francisco.
`capture.mjs` prints the faces Chrome actually used.

### Where the picture and the figures come from

- The atoms are real. `extract_agent_loop.py` runs
  `BLOOD_THREADS=12 ./3dgrep query bench/human_afdb/index/human.3dg --structure bench/data_1k/structures/kinase/1IEP.cif --ligand STI --max-hits 3 --json`
  and stops unless it gets the 28-residue pocket and ABL1 0.659 Å (24 residues matched),
  ABL2 0.695 Å (22) and DDR1 0.748 Å (18). The loop shows these rounded to two decimals.
- The cyan side chains are the CA and side-chain heavy atoms of those 28 residues of 1IEP chain A;
  the grey skeleton is imatinib (STI) from the same file. The amber side chains are the matched
  residues of the AlphaFold models of ABL1 (P00519), ABL2 (P42684) and DDR1 (Q08345).
- Nothing is refitted. 3dgrep reports the rotation and translation that carry the query onto the
  hit, so each hit is brought onto the query with the inverse. The extractor checks that this
  reproduces the per-residue CA deviations 3dgrep reports, to within 0.01 Å.
- Only what the page draws is stored (about 14 kB): no structure file is copied into `film/` or
  `site/`.
- 20,550 proteins, 280 kinases, 0 non-kinases and 15.3 s are the imatinib pocket screen in
  `bench/HUMAN_PROTEOME.md`.
- The audit figures are real `audit_dataset_split` output from one sequence-disjoint split: 7
  leaked pockets among 309 test pockets, 220 test complexes against 882 training complexes.
- The sweep bars and the timing of the animation are illustrative: the 15.3 s search is shown in
  about two seconds.

### Regenerate

Needs the built `./3dgrep`, `python3`, `node` 22 or later, Google Chrome and `ffmpeg`. Nothing is
fetched. From the 3dgrep root:

```sh
# the atoms (writes film/data/agent_loop.json and .js)
python3 -I film/extract_agent_loop.py

# 900 frames into film/target/agent_loop/frames, then the mp4, the poster and the gif in film/out
film/agent_loop/build.sh

# the copies the site and the README use
cp film/out/agent_loop.mp4 film/out/agent_loop_poster.jpg film/out/agent_loop.gif site/media/
```

`SKIP_CAPTURE=1 film/agent_loop/build.sh` re-encodes frames that are already captured. `CRF`
(default 20) and `GIF_COLORS` (default 128) trade size for quality. The frames take about
340 MB and can be deleted afterwards. To look at the page itself, open `film/agent_loop/index.html` in a
browser: it plays in real time, `?t=7.5` holds one moment.
