# NOTES_BLOOD — cheat sheet for this project

Verified against Blood 0.0.23 (`blood guide`, `skills/blood/SKILL.md`, `apps/bgrep`, `apps/bjq`,
`pkg/{mcp,tui,verify,bsqlite,math}`, `std/cli`) and by compiling probes. Not from memory.

## Files and names

- No imports. Every file starts with `namespace grep3d`; subfolders keep the package namespace.
- Dot paths only (`std.sys.Fs.read`), never `::`. Comments are `//` and `///`. No `;`.
- Every item and field is `pub` or `priv`. A `priv fn T.method` is visible only in its file;
  a `priv fn helper` is visible to sibling files of the namespace.
- Tests live in sibling `*_tests.blood` files.

## Structs, enums, methods

```blood
@derive(Copy, Eq, Show)
pub struct Vec3 { pub x: f64, pub y: f64, pub z: f64 }

pub fn Vec3.new(x: f64, y: f64, z: f64) -> Vec3 { Vec3 { x, y, z } }
pub fn Vec3.dot(a: Vec3, b: Vec3) -> f64 { a.x * b.x + a.y * b.y + a.z * b.z }

pub enum Source { Cif, Pdb { strict: bool } }      // .Cif, .Pdb { strict: true }
pub type Radius = f64 where self > 0.0 && self < 100.0   // Radius.check(x) -> Option
```

- Derives: `Copy, Eq, Ord, Hash, Show, Default, std.Json, cli.Command`. Never derive `Clone`
  (`.clone()` is built in).
- `match` is exhaustive; `if x is .Some(v) { }`; `let .Some(v) = x else { return }`.
- No `as`: `.to_u64() .to_i64() .to_f64() .to_u8() .to_u32()`. Float to int saturates.
- Integer overflow traps; `@overflow(wrap)` on a fn for hashing.
- f64 math: `x.sqrt() x.abs() x.floor()`, `std.f64.sin/cos/acos/atan2`, `std.f64.from_bits`,
  `x.to_bits()`.

## Slices, strings, collections

- `Vec<T>`: `[]`, `.push`, `.len()`, `v[i]` (traps), `.view_of()` gives `[T]`, `.sort_by { a, b => a.cmp(b) }`,
  `Vec.with_capacity<T>(n)`, comprehension `[f(x) for x in xs if ok(x)]`.
- `Map<K, V>`: `Map.new()`, `.insert(k, v)`, `.lookup(k) -> Option<V>`, `.get_view(k)`.
- `str`: `"$name ${expr}"`, `s.push(t)` (no `+`), `s.len`, `s.byte(i)`, `s[a..b]` is a `view str`,
  `.trim() .split("\n") .split_whitespace() .starts_with() .clone()`.
- Bytes: `std.bytes.Bytes.new()`, `push_str push_byte push_u32_le push_u64_le`, `.into_vec()`;
  `std.bytes.Reader.new(view)` with `take(n) u8() u32_le() u64_le()` all returning `Option`.
- `std.num.parse_f64(s)` / `parse_u64` / `parse_i64` fail `Malformed`.

## Ownership

- `let x = 0` is already mutable; there is no `let mut`.
- Parameters are read borrows. Write `mut x: T` or `move x: T` in the signature and repeat it
  at the call: `fill(mut buf)`, `consume(move buf)`. A dot receiver takes `mut` automatically.
- `for x in xs`, `for x in mut xs`, `for x in move xs`, `for i in 0..n`, `1..=n`.
- `loop (i: u64 = 0) { if done { break v }; continue(i + 1) }`.

## needs / provide / fails

```blood
pub fn load(path: str) -> Index needs { std.sys.Fs } fails { std.sys.IoError, ParseError } {
    let data: Vec<u8> = std.sys.Fs.read(path)?
    ...
}
```

- `fail ParseError { line, why: "..." }`; `?` propagates; `x ?? default`;
  `try { f()? } catch { ParseError { .. } => v, _ => w }`.
- `let r = try f()` gives a `Result` only when `f` has exactly one failure; with several, write
  `let r: Option<T> = try f()`.
- Services: `std.sys.Fs`, `std.sys.Stdio`, `std.sys.Env`, `std.sys.Clock`, `std.tasks.Tasks`.
  `main` auto-wires the defaults named in its `needs`.
- Fs: `read(p) -> Vec<u8>`, `read_text(p)`, `write(p, Vec<u8>)`, `std.sys.write_text(p, s)`,
  `list(dir)`, `exists(p)?`, `make_dir_all(p)`.
- Stdio: `write_out(bytes_or_str)?`, `eprintln(s)`, `read_in(mut bytes)`.
- Tests inject fakes: `provide { std.sys.MemFs, std.sys.Clock.Test } { ... }`;
  `std.sys.Clock.Test.advance(std.time.nanos(5))`; `std.sys.Stdio.Capture`;
  `std.tasks.Tasks = std.tasks.PoolTasks`.
- Package `caps` in `package.blood` (`.Fs .Stdio .Env .Clock .Tty .Scheduler ...`) is the second
  lock: this project never lists `.Net`, and never uses `std.Unsafe`.

## Concurrency

- `std.tasks.par_map(items) { x => f(x) }` -> `Vec<U>` (needs `std.tasks.Tasks`).
- `let (a, b) = all { f(), g() }`; `scope { let t = fork { f() }; Task.join(move t) }`.

## CLI

```blood
@derive(cli.Command)
pub enum Cmd {
    @cli.Command(help: "Build an index")
    Index { @cli.Command(positional: true, help: "Structure dir") dir: str,
            @cli.Command(short: "o", default: "index.g3d") out: str },
    @cli.Command(help: "Serve MCP")
    Mcp,
}
// cli.parse<Cmd>(std.os.args())? ; catch { u => cli.report(u) }
```

## Tests and property generators

```blood
test "plain" { assert f(2) == 4 }

test "property" (seed: u64, mut t: std.Tape) {   // seeds 0..7, shrinks, prints --replay token
    let n = t.uint_span(3, 8)                    // inclusive
    let x = t.pick(1_000_001).to_f64() / 1000.0 - 500.0   // pick(n) is 0..n-1
    let flip = t.bool()
    t.assume(n > 0)
}
```

- `blood test -k TEXT`, `--seeds START:COUNT`, `--fuzz N`, `--replay TOKEN`.
- `pkg/verify`: `verify.property(seed: 1, trials: 200) { mut t => ... bool }`.
- `?` inside a test fails the test with that error; no `fails` row needed.

## Packages used

- `mcp` + `mcp.stdio`: `mcp.Schema.parse`, `mcp.Tool.new`, `mcp.Catalog.new`, `mcp.Session.new`,
  `mcp.stdio.Runner.new()`, `runner.next(mut session)?`, `call.decode<Args>()`,
  `session.reply_tool(call.id, move out)`.
- `tui`: `tui.Runtime.new<Msg>`, `tui.run(...)`, `v.row/v.col/v.rich/v.text/v.span`,
  `tui.TestApp` for headless tests.

## Workflow

`blood check` after every edit, `blood test` at each milestone, `blood lint` and `blood build`
at the end.

## Learned while building (each one cost a rejected check or a failed test)

- `provide { Layer }` is only legal in `main` and in `test` bodies. A helper that needs a
  service says so in `needs { ... }`; it can never wire a layer itself. `provide` is an
  expression: `let bytes = provide { std.sys.SystemFs } { read_it()? }`.
- `try f()` wraps exactly one failure type. With two or more, use
  `try { f()? } catch { A { .. } => .., B { .. } => .. }` or `let x: Option<T> = try f()`.
- `str.push_byte(b)` has `requires b < 128` and **traps** on anything else. Never build text
  byte by byte from a path, a file or an argument: cut with
  `std.bytes.Bytes.push_str_range(s, from, count)` + `into_str_lossy()` (`text_range` in
  `src/core/types.blood`). `blood lint` reports every unproven call as `unsafe_text_push_byte`.
- A parameter the callee keeps is `move`: pass `move x` or `x.clone()` (`convention_mismatch`).
  A `str` bound out of a borrowed value cannot be stored (`view_escapes`): `.clone()` it, or
  take the owner by `move` and `match move` it.
- `test "name" (seed: u64, mut t: std.Tape)` runs only in the VM under a 64 MiB byte cap; a
  heavy property goes in `test "name" (seed: u64) { let t = std.tape.fresh(seed) ... }`, which
  runs natively. `t.assume`/`t.reject()` do not stop the test: `if !ok { t.reject(); return }`.
- `priv` items are visible to every file of the namespace, test files included: helper names
  must be unique across the whole package.
- `@derive(std.Json)` + `@std.Json(deny_unknown_fields)`; an `Option<T> = .None` field may be
  absent from the input. `std.json.Value.parse_bytes`, `.get(key)?`, `.at(i)?`, `.as_f64()`.
- CLI: `@derive(cli.Command)` on an enum of subcommands; field attributes
  `@cli.Command(positional: true | short: "o" | default: "3.0" | help: "..")`; `Option<str>` is
  an optional option, `bool` a flag; `cli.parse_versioned<Cmd>(name, version, std.os.args())`.
- MCP without a transport, for tests: `session.feed(message)` returns the next `mcp.Event`,
  `session.take_outbound()` the queued replies (`out[0].bytes.view_of()`).
- `blood build` names the binary after the package (`grep3d`): build with `-o 3dgrep`.

## Milestone 6: `std.sys.Fs` and symbolic links

Read in `blood/std/sys/fs.blood` and `blood/std/test/memfs.blood`, then exercised on `MemFs`
and on the real file system (`src/mcp/confine_tests.blood`).

- `std.sys.Fs.stat(path)` does **not** follow a final link: a link answers
  `kind = std.sys.FileKind.Symlink` on every layer. `std.sys.Fs.lstat(path)` is the same call
  under the name that says so. `FileKind` is `File | Dir | Symlink | Other` (FIFOs, sockets
  and devices are `Other`).
- `Stat { kind, len, modified, inode, inode_hi, mode, dev, changed, nlink }`;
  `st.file_id() -> Option<std.sys.FileId>` (`FileId { dev, low, high }`, `Eq`) is the identity
  to compare two looks at one file.
- `std.sys.Fs.resolve(path) -> str` is `realpath`: expands links, folds `.` and `..`. It
  **succeeds on a path whose tail does not exist** (the missing part stays folded onto the
  resolved prefix), so it proves nothing about existence: `lstat` the result.
- `std.sys.Fs.read_link(path)`, `std.sys.Fs.symlink(target, link)`. `MemFs` and `SimFs`
  implement links, so a link test needs no real disk and no FFI.
- `std.sys.Fs.open(path, std.sys.OpenHow.ReadNonBlockNoFollow)` is
  `O_RDONLY | O_NONBLOCK | O_NOFOLLOW`. `O_NOFOLLOW` covers the **last component only**: a
  link in a parent folder is still followed by the OS. There is no `openat`,
  `O_RESOLVE_BENEATH` or other descriptor-relative open in `std.sys.Fs`, so containment has to
  be: `lstat` every component, open no-follow, then `std.sys.Fs.stat_fd(fd)` and compare
  `file_id()` with what `lstat` saw.
- `std.sys.Fs.read_regular_bounded_fd(fd, max)` reads through the descriptor and refuses a
  folder (`IsDir`), anything else that is not a regular file (`Invalid`) and anything longer
  than `max`. By path: `read_regular_bounded(path, max)` follows links,
  `read_regular_bounded_nofollow(path, max)` does not. `O_NONBLOCK` is what keeps a FIFO from
  hanging the open.
- `std.sys.Fs.close_quiet(move fd)` in a `defer` right after `open`; `fd` stays usable below.
- Errors: `std.sys.IoError { kind, path }`; build one with `std.sys.io_of(code: i32, path)` or
  `std.sys.io(kind, path)`.
- `std.r#test.TempDir.with_prefix(p)` needs `std.sys.Env` as well as `std.sys.Fs`:
  `provide { std.sys.SystemFs, std.sys.SystemEnv } { ... }`. `TempDir.path(t)`,
  `defer std.r#test.TempDir.close_quiet(move t)`.
- A layer that watches one service and forwards the rest:

  ```blood
  priv layer TripwireFs: std.sys.Fs needs { std.sys.Fs } {
      fn read(path: str) -> Vec<u8> fails { std.sys.IoError } {
          if guarded(path) { fail std.sys.io_of(4242, path) }
          std.sys.Fs.read(path)?
      }
      ..                       // every other op goes to the layer outside
  }
  // provide { std.sys.MemFs } { provide { TripwireFs } { ... } }
  ```

  A layer op must not repeat the service's `from { }` clause (syntax error).

How `3dgrep mcp --root DIR` uses them (`read_file_inside` in `src/io/store.blood`):

1. `resolve(DIR)` once, and `lstat` of the result must be a `Dir`. The root's own spelling may
   pass through links (`/tmp` on macOS); nothing below it may.
2. Text checks (`steps_inside`): not empty, no NUL, no `..` step with either separator, an
   absolute path must start with the root as given or as resolved, and must name something
   below it.
3. `lstat` each component below the root: a `Symlink` is refused wherever it points, a middle
   component must be a `Dir`, the last must be a `File`.
4. `resolve(path)` must give the walked path back unchanged.
5. `open(.., ReadNonBlockNoFollow)`, then `stat_fd(fd).file_id()` must equal the `lstat`
   identity of step 3, else the descriptor is closed unread.
6. The bytes come from that descriptor: `read_regular_bounded_fd(fd, 1 GiB)`.

Not covered, by nature: a **hard link** inside the root to a file outside it is the same inode
as a file in the root. The CLI (`3dgrep query FILE`) follows links: the path was typed by the
operator. MCP without `--root` follows links but reads regular files only.

## Milestone 6: hash probing

- Before: 0.5 Å bins and a query probed every bin within the tolerance on all six axes:
  8,192 keys per triangle at 0.75 Å, 93,312 at 1.25 Å.
- Now the bucket is coarse and the geometry is checked exactly afterwards. CA-CA bins are
  1.5 Å wide starting at 2.0 Å (`CA_BIN_ORIGIN`), CB-CB bins 1.25 Å wide starting at 0. A query
  probes its own bin plus the one neighbour whose shared edge is nearer, and only when that
  edge is within the tolerance: at most 2 bins on 6 axes = 64 keys, twice that when the
  handedness is within its margin (`MAX_PROBES_PER_ORDER = 128`). Tolerance 0 is one key.
- One vertex order per triangle when the three residue types differ; two types alike give 2
  orders, three alike 6 (`canonical_order`), each with its own ≤ 128 keys.
- What the bucket guarantees: a stored distance within `min(tolerance, half a bin)` of the
  query's (0.75 Å for CA, 0.625 Å for CB) is always met. Further than that it is met when the
  two fall in the same or the probed neighbouring bin, which depends on where the bin edges
  lie. 1SGT and 1CSE differ by 1.08 Å on His-Asp (6.57 and 7.65 Å) and meet in bin
  `[6.5, 8.0)`.
- After the bucket: every CA-CA pair of the mapping within `--tolerance` (default 1.25 Å),
  then CA+CB Kabsch within `--max-rmsd` (1.5 Å).
- The index stores triplets over `[min - 1.0, max + 1.5]` = `[2.0, 15.5]` Å
  (`envelope_min/max`); a query takes its triangles from `[3.0, 14.0]` only. The file magic is
  `3DGIDX02`; an `01` index is refused with a message to rebuild.
- Hit order is total: RMSD rounded to 1e-6, then structure number, then the sorted matched
  residue rows (`draft_order`). The same hits in the same order for any residue order of the
  query.

## Milestone 6: language and lint

- `for ... else` is an expression: `let found = for x in xs { if ok(x) { break .Some(x) } } else { .None }`.
  `blood lint` asks for it (`manual_for_else`) where a flag and a `break` did the job.
- `sort_by { a, b => ... }` returns `Ordering` (`a.cmp(b)`); the closure may read locals.
- A comprehension over a borrowed collection yields borrows: `[l.clone() for l in vp.labels if ..]`.
- Fixed arrays `let xs: [i64; 4] = [0, -1, 1, 0]`; struct constants
  `pub const BLANK: Cell = Cell { .. }`; a field default may name a constant
  (`pub min_dist: f64 = DEFAULT_MIN_DIST`).
- `@derive(Copy)` on a struct over 64 bytes is `large_copy_struct`. Dropping `Copy` costs
  little: parameters borrow anyway, and a value used twice after that is either moved once or
  `.clone()`d.
- `unwired_export`: a `pub` item that only tests call. A helper only tests need goes in a
  `*_tests.blood` file as `priv fn` (visible to every test file); one that mirrors production
  is wired into production instead (`Raster.ball` draws through `Raster.plot`).
- `swappable_str_params`: four `str` parameters in a row become one struct with named fields.
- `needless_clone`: `.clone()` on an argument to a borrowing parameter.
- `blood lint --dead` also lists definitions with no caller and ones only tests reach.
- `tui.TestApp`: `app.contains(text)`, `app.row(i)`, and `app.ansi_str()` for what is sent to
  the terminal, where bold is SGR `1`, dim SGR `2` and a colour `38;2;R;G;B`.

## Milestone 7: side chains in the viewer, recursive indexing, the benchmark

Where a number below differs from an earlier section (the window, the file magic), this
section is the current one.

### Index and CLI

- File magic `3DGIDX03`; `01` and `02` are refused with a message to rebuild. A structure row
  is 24 bytes and carries a third string id: the path the structure was read from, as typed
  (relative stays relative). `MotifHit.source` is that path; `--json` prints it as `source`.
  No side-chain atom went into the index.
- `3dgrep index DIR` walks the folders below `DIR` (`walk_structure_files`, depth ≤ 64). A
  name starting with `.` is skipped, file or folder. A symbolic link is neither followed nor
  read: an entry whose kind the listing gave as `Other` is asked with `Fs.lstat`.
- z-score: none when fewer than `MIN_Z_SAMPLE = 10` alignments were scored. Text table `n/a`,
  JSON `null` (CLI and MCP share `report.blood`).
- Hit table columns: `rmsd maxdev match aa_id votes z`. `aa_id` (was `ident`) is the share of
  matched residues with the same amino acid, `3/3` in the CLI and `100%` in the viewer;
  `match` is residues matched of residues asked.
- The index is memory-mapped by a query (`Fs.mmap_ro_os`), so a query process costs the
  search plus about 4 ms, and the first run after a build pays for the pages it touches.

### Heavy atoms in `--tui`

- `heavy_atoms_around(structure, labels, FLANK_RESIDUES = 3)` in `cif.blood` is pure: the
  motif residues plus three to each side on the same chain, with `N CA C O` and the standard
  side-chain heavy atoms (`is_drawn_atom`: no hydrogens, no `OXT`), each once per residue.
- `bonds.blood` holds the bond table as text per amino acid (`side_chain_bonds(aa)`, e.g.
  `"CA-CB CB-CG CG-ND1 ..."`), `BACKBONE_BONDS`, and `TRACE_BONDS` for flanking residues. A
  bond is drawn only when both atoms are there and under `MAX_BOND_LENGTH = 2.1` Å; a peptide
  bond `C(i)-N(i+1)` only under `MAX_PEPTIDE_LENGTH = 1.8` Å, so a chain break stays open.
- The viewer reads a hit's source file the first time the hit is opened
  (`ViewerState.load_open`), through the same guarded reader as everything else (regular
  file, bounded size). No file, or no usable atoms: the hit is drawn from the indexed CA–CB
  stubs and the legend says `[stubs: no file]`.
- Frame: `MotifHit.transform` takes query coordinates into the hit's frame, so the scene is
  the hit's frame and the query's atoms are the ones moved. Same superposition as moving the
  hit onto the query, with the hit's own coordinates left as in its file.
- Keys: `b` atoms / stubs, `c` flanking backbone on / off (on at start, dim). Legend tags
  `[atoms+context]`, `[atoms]`, `[stubs]`, `[stubs: no file]`. Query bold cyan, hit bold
  amber, three depth bands.
- The cursor starts on the first hit that is not the query finding itself (same structure
  name and RMSD under `SELF_HIT_RMSD = 1e-3`), when there are two hits or more.

### Partial matching (`--coverage`)

- `SearchOptions.coverage` in `(0, 1]`; `residues_needed(n, coverage)` rounds the share up
  and never goes below 3. At 1.0 the search is the one from Milestone 6, path for path.
- Below 1.0: seeds of a structure are ranked by pair support (`seeds_by_support`), the best
  `SEEDS_GROWN_PER_STRUCTURE = 24` are grown, a query residue with no partner in tolerance is
  passed over, `trim_mapping` drops the worst-fitting residue until the rest is within
  `--max-rmsd`, and two drafts that share `SAME_PLACEMENT_PAIRS = 3` pairs are one site.
- Order: residues matched, descending, then RMSD. The z-score is over
  `rmsd − max_rmsd × (matched − needed)`, so one more residue outweighs any RMSD difference.
- Defaults: 1.0 for `--residues` / `search_3d_motif`, `POCKET_COVERAGE = 0.3` for `--ligand`
  / `search_ligand_pocket`.

### Benchmark (`bench/`, numbers in `bench/RESULTS.md`)

256 RCSB structures: 13 PA-clan and 12 SB-clan serine peptidases, 8 α/β-hydrolases as a
control, 25 Cys2His2 zinc fingers, 20 kinases, 178 decoys from 207 CATH superfamilies.
Apple M4 Pro, release build.

| | before | after |
| --- | --- | --- |
| pocket matching: 1IEP + STI, exact | 4/20 kinases, 566 ms | 14/20, no other structure, 168 ms |
| 1IEP + STI, `--group` | 4/20, 22.2 s, seed cap hit | 20/20 + 1 other, 1078 ms |
| 1ATP + ATP, exact | 1/20, 517 ms | 12/20, no other structure, 173 ms |
| 1ATP + ATP, `--group` | 1/20, 18.9 s | 13/20 + 1 other, 1032 ms |
| default window 14 → 12 Å: index | 508.8 MiB, 9.94 s, 2.79 GiB peak | 249.5 MiB, 4.17 s, 1.53 GiB peak |
| `--groups` index | 831.3 MiB, 21.99 s, 5.09 GiB | 406.7 MiB, 9.42 s, 2.63 GiB |
| triad 1SGT; zinc finger 4 / 3 residues | 25/25 + 5; 25/25 + 0; 25/25 + 1 | the same |
| STI exact; `--group` | 14/20 + 0; 20/20 + 1 | 14/20 + 0, 139 ms; 19/20 + 1, 612 ms |
| ATP exact; `--group` | 12/20 + 0; 13/20 + 1 | 11/20 + 0, 146 ms; 10/20 + 3, 577 ms |

- The first four rows are the partial-matching change, measured on the 14 Å index; the rest
  is the window change with partial matching in place.
- `DEFAULT_MAX_DIST = 12.0`: the index stores `[2.0, 13.5]` Å, a query takes triangles from
  `[3.0, 12.0]`. Triplets grow with about the sixth power of the upper end. 10 Å halves the
  index again and refuses the triad and both zinc-finger queries.
- Coverage 0.3 and the budget of 24 were chosen on this corpus. Budget 6: faster, `--group`
  ATP ranking worse. Budget 64: nothing more found, twice the time. Offering passed-over
  residues a second time: no more residues matched, 213 → 589 ms; removed.
- Triad at defaults: PA 13/13, SB 12/12, five decoys at 1.07–1.27 Å against a worst true hit
  of 0.886 Å; `--max-rmsd 1.0` leaves none. Search p50 0.95 ms. Three-bin probing for
  three-residue queries was not needed and not added.
- Handedness: the bit did not decide anything in this benchmark. The triad query's volume
  (−59.7 Å³) is inside the margin (129.5 Å³ at tolerance 1.25), so both signs are probed. By
  the key's definition the 12 subtilisin triads have the opposite sign to trypsin's and the
  α/β-hydrolase triads mostly the same sign; a strict bit would lose the subtilisins. The
  α/β-hydrolase triads fit trypsin's better mirrored than not (8 of 8) and are kept out by
  the His–acid CA-CA distance, 1.5–2.1 Å shorter, which is beyond the neighbouring bin.
- Build (as it was in Milestones 7 and 8; replaced in Milestone 9, see below): parsing and
  hashing went through `std.tasks.par_map` in batches of 64, but writing the index (copy, one
  sort of all postings, tables, file image) was one thread and dominated: 10.49 s with one
  thread against 10.03 s with twelve at 14 Å. Peak memory was about six times the file.
- Folddisco and Foldseek were not installed. The runner's code for them ran only against
  stand-in scripts.

### Language and lint

- `priv` methods are visible in their own file only; `priv` free functions in every file of
  the package, so their names must be unique across it.
- No `std.f64.nan()` (`0.0 / 0.0`), no `ceil` (round up by hand).
- An empty list needs its element type where it is bound: `let xs: Vec<f64> = []`.
- Lint rules met this milestone: `unmarked_copy` (a small struct or enum whose fields are all
  `Copy` and that lacks `@derive(Copy)`; adding it changes ownership, so there is no autofix),
  `clone_in_loop` (copy once outside the loop, or drop the copy where the parameter borrows),
  `unsafe_text_push_byte`.
- A test that needs files provides `std.sys.MemFs` and writes them there; one that needs a
  pool provides `std.tasks.Tasks = std.tasks.PoolTasks`.
- The seeded search tests return early for a random pocket with no triple inside the default
  window. That guard is written against `DEFAULT_MIN_DIST` / `DEFAULT_MAX_DIST`: with literal
  14 Å bounds, six of them failed in `blood test --seeds 0:200` after the window became 12 Å,
  while the plain `blood test` run (one seed each) passed. Run the seed sweep after any change
  to a default.

## Milestone 8: the specificity score, Folddisco and Foldseek

Numbers, command lines and the analysis are in `bench/FOLDDISCO_COMPARISON.md`; the corrected
Tier 1 accounting is in `bench/RESULTS.md`. The last line of Milestone 7's benchmark notes is
out of date: both tools are now installed under `bench/bin/` and were run for real.

### Score and `--sort`

- `MotifHit` carries `idf`, `target_residues` and `score` (all three in `--json` and in the
  MCP result; the text table has a `score` column after `z`).
- `specificity(N, df) = ln((N + 1) / (df + 1))`. `df` of a query triplet is the number of
  distinct structures in which the probes met it (`trio_frequencies`, counted from the sorted
  seeds; a triplet probed in several vertex orders is one triplet). The raw posting count was
  not used: it can exceed `N`, and a structure with a hundred copies of a triangle is still
  one structure.
- `idf` of a hit: the sum of `specificity` over the in-window query triplets whose three
  residues the hit matched (`mapping_specificity`). `hit_score = idf / (√L · (1 + rmsd))`,
  `L` the residues the structure has in the index.
- `--sort rmsd` (default; residues matched, then RMSD) or `--sort score`; `sort` on both MCP
  search tools. The score never changes which alignments are reported. With every residue
  matched all hits of a query have the same `idf`, so the score order is then RMSD and size.
- The score did not earn the default: see the ablation in the comparison report.

### Language and tools

- `x.ln()` is `std.f64.ln`. A float-literal expression has no type to call it on:
  `(12.0 / 11.0).ln()` is refused (`untyped_literal`); pass the numbers through a typed
  function (`fn ln_ratio(a: f64, b: f64) -> f64 { (a / b).ln() }`).
- A struct field may have a default (`pub idf: f64 = 0.0`), so adding fields does not touch
  the literals that build the struct elsewhere.
- Changing elements in place: `for draft in mut drafts { draft.score = … }`. Writing through
  an index (`drafts[i].score = …`) compiles and lint flags it (`indexed_for_mut`).
- A `Vec` moved into a struct literal is gone (`use_after_move`); `.clone()` it where it is
  needed again.
- `match try f(x) { .Ok(v) => v, .Err(e) => return … }` turns a `fails` call into a value at
  the place where the error becomes an exit code.
- `blood check` refuses the whole package when any symbolic link lies under the package
  folder ("a load reads only a package's own regular files"). Foldseek leaves a `latest`
  link in its scratch folder: the runner removes each `bench/tmp/foldseek_*` folder after
  the query, and `blood check` must not run while a Foldseek query does.

## Milestone 9: sharded index `3DGIDX04`, functional tips, calibrated partial matching

Numbers and discussion are in `bench/FOLDDISCO_COMPARISON.md`. Where this section differs from
an earlier one (file magic, build, what is aligned, the RMSD a hit carries), this one is current.

### Index format (`src/core/index.blood`, layout table in its header comment)

- Magic `3DGIDX04`; `01`, `02` and `03` are refused with a message to rebuild.
- Part A, the residue table: 24 bytes per residue. CA, CB and the functional tip as nine `i16`
  steps from the centre of the structure's bounding box; amino acid (bit 6 virtual CB, bit 7
  odd residue name); confidence byte (bits 0..6 pLDDT or B-factor clamped to 0..100, bit 7
  `has_tip`); insertion code; residue number as `i24`. Chain ids are stored once per run of
  residues, odd residue names (`MSE` ...) once per residue that has one.
- The step is per structure: largest extent / 65534, never finer than `QUANT_STEP` = 1/4096 Å.
  A 50 Å protein gets 0.0008 Å, a 256 Å complex 0.004 Å, and nothing can overflow. Keys are
  computed from the stored (quantized) coordinates, so a search verifies exactly what was
  hashed; that is what makes the equivalence test exact.
- Part B: a 40-bit key (`TripletKey`, bit table in `geom_hash.blood`). The top 8 bits (the low
  8 bits of the type-triple rank) are the shard; the low 32 bits are the key inside the shard.
  A shard is a sorted directory of 8-byte rows (`u32` local key, `u32` byte offset) followed by
  posting lists: ascending structure numbers, first as a varint, the rest as varint
  differences. A posting says which structure, never where.
- A structure's repeated keys are merged before they leave the worker, so each
  (key, structure) pair is stored once.
- Why two structures of 560 residues gave 120,737 triplets in Milestone 7: not duplicate
  emission. `enumerate_triplets` already emitted one key per unordered triangle (vertices in
  ascending type order, equal types in residue order; the query probes the tied orders). The
  count is every triangle whose three CA-CA sides lie in the stored envelope `[2.0, 13.5]` Å:
  156 triangles per residue on the 256-structure corpus. What the new format drops is the
  12-byte posting per triangle (three residue numbers) and the 64-bit key.
- Where the bytes go on the 256 structures: residue table 1.7 MiB, key directory 55.9 MiB,
  postings 12.9 MiB, 70.5 MiB in all (249.5 MiB before). The directory dominates because
  most keys occur in one structure (7.3 M distinct keys for 10.1 M postings), and 8 bytes per
  distinct key is what the task's layout asks for. A posting itself is 1.3 bytes.
- Build (`src/io/indexer.blood`): phase 1 parses and hashes files with
  `std.tasks.par_map_dynamic(jobs, 1)` (one file per worker as it comes free, batches of 256
  files read ahead); phase 2 runs `encode_shard` for the 256 shards the same way, each shard
  reading every structure's keys and writing only its own buffers, no lock; phase 3 assembles
  and writes. The bytes do not depend on thread count (`sort_parts` orders structures first).
  `3dgrep index` prints the three phase times.
- Build, measured (mains power, Low Power Mode off, median of 3; section 6 of the comparison):
  256 structures 1.08 s on one thread, 0.19 s on twelve (5.6x), 0.5 GiB peak RSS; 1,000
  structures 4.37 s and 0.67 s (6.5x), 1.3 GiB, 211.4 MiB on disk. The Milestone 8 binary in
  the same session: 21.5 s and 20.4 s, 4.4 GiB, 821.8 MiB. On twelve threads the 1,000-structure
  build is 0.38 s parse and hash, 0.16 s shards, 0.13 s write; the write is the one serial
  phase left. Peak memory is still every structure's keys at once (about 1.3 MiB per
  structure); nothing is flushed before phase 3.
- What the smaller file costs at query time: a posting no longer names residues, so stage 2
  below re-triangulates each voted structure. The twelve family queries on 1,000 structures
  take 3.7 ms of search at the median against 1.7 ms on the old format (slowest 12.0 against
  4.1 ms); the 13-residue pocket query 133 against 94 ms, with `--group` 1.31 against 0.59 s.
  On CA and CB the pocket query returns the old format's 429 hits (same mappings, RMSD within
  0.0006 Å, the quantization) and one more.
- Search (`search.blood`): stage 1 votes with part B (flat `Vec`s, one entry per structure and
  probe); stage 2 decodes a voted structure's residues from part A and finds its triangles
  with a looked-up key in memory (`find_seeds`: residues bucketed by type, an x-sweep for
  neighbours inside the envelope, per-type neighbour runs with their distance bins). No
  structure file is opened. `find_seeds` finds exactly the triangles `enumerate_triplets`
  would have hashed to one of the probed keys; `sharded_tests.blood` proves it against a
  direct triangle index kept in the test, for triads and for partial pockets, hit for hit and
  RMSD for RMSD under `--atoms cacb`.

### Functional tips (`cif.blood` `functional_tip`, `kabsch.blood` `superpose_weighted`)

- One point per residue from the side chain's end, as a centroid of atoms that a 180° flip
  only relabels (ASP `CG OD1 OD2`, HIS the five ring atoms, PHE the six, ...); GLY has none,
  ALA's is CB. A residue with an end atom missing keeps its place and has `has_tip = false`.
  The fallbacks: ASP without `CG` uses `(OD1, OD2)`, ARG without `NH1`/`NH2` uses `CZ`, HIS
  uses the ring atoms present when there are at least three, and `SE` stands in for the sulfur
  of selenocysteine and selenomethionine.
- `--atoms func` (default) superposes CA, CB and tip of each matched pair; a pair in which
  either residue has no tip is aligned on CA and CB. Each pair has total weight 1: the tip
  takes `--tip-weight` (default `DEFAULT_TIP_WEIGHT = 0.2`), CA and CB split the rest.
  `--atoms cacb` is the search of Milestone 8.
- A hit carries `rmsd` (weighted, over what was aligned), `cacb_rmsd` (from a separate
  CA+CB-optimal fit of the same pairs, equal to `rmsd` under `--atoms cacb`) and `eff_rmsd`.
  The table has both RMSD columns; JSON and MCP have all three.
- `--plddt-weight`: a pair's weight times `(clamp(pLDDT, 50, 95) - 35) / 60` of the
  structure's residue. Off by default and not benchmarked: the corpus is crystal structures,
  whose B-factors are not pLDDT.
- `superpose_weighted` is the quaternion method with weighted centroids and a weighted
  covariance, so the rotation is proper by construction; all-zero, negative or non-finite
  weights are a typed error.

### Calibrated partial matching (`--partial auto|strict`)

- `--partial` and `--coverage` exclude each other. Neither given: `--residues` is strict,
  `--ligand` is coverage 0.3 (`PARTIAL_AUTO_BY_DEFAULT = false`).
- `auto`: three residues must all match. Four or more may match with one missing, never two,
  never fewer than three, under `partial_rmsd_limit = max_rmsd * sqrt((m - 2) / (k - 2))`.
  Hits are ordered by `eff_rmsd = rmsd + miss_penalty * (k - m)`, `--miss-penalty` default
  `DEFAULT_MISS_PENALTY = 0.35`.

### How the three constants were chosen (frozen before any held-out run)

- Data: Tier 1 (256) plus the members of the six development families (carboxypeptidase A,
  enolase, RNase A, thermolysin, triosephosphate isomerase, tyrosine phosphatase), 312
  structures, nine queries (`run_folddisco_comparison.py --only tune`). Rule fixed first:
  highest mean sensitivity to the first false positive, then average precision, then fewer
  false positives.
- Tip weight over 0, 0.2, 1/3, 0.5, 2/3: 0.2 and 1/3 tie on recall and remove most false
  positives (strict: 7 at weight 0, 2 at 0.2, 1 at 1/3); from 1/3 up family members start to
  drop under `auto`, from 0.5 up under strict. 0.2 is the smallest weight that did the work.
- Miss penalty over 0.25, 0.35, 0.5: no difference in any arm. The middle value was kept; the
  flag exists, the choice is not supported by data either way.
- `auto` raised recall on the development data (116 to 120 of 132) at 3 more false positives
  (2 to 5), and added false positives on the four-residue zinc finger. Recommended for family
  queries, not made the default.
- Not implemented: an inter-tip distance filter, and a tighter limit for three-residue
  sub-matches. Neither was needed to remove the decoys the tips already remove, and adding
  one after seeing held-out results would have broken the split.

### Language and tools

- A closure that captures cannot be bound with `let`; pass it where it is used, or write a
  function.
- A float literal is not a method receiver (`untyped_literal`): bind it to a typed `let` first.
- `break .Some(x)` inside `for ... else` needs an expected type for the dot (`dot_call`):
  give the `let` that takes the loop's value a type.
- Struct update from an element of a borrowed slice needs the copy spelled out,
  `Frame { aa, ..r.clone() }`, in a comprehension as in a loop.
- `std.tasks.par_map_dynamic(items, 1) { x => f(x) }` hands out one item at a time, which is
  what uneven work (files of very different size, shards of very different size) wants;
  `par_map` splits into equal ranges up front.
- zsh does not split an unquoted variable into words: `folddisco query $args` passes one
  argument. Use `${=args}` or an array. (A set of hand-run Folddisco probes was invalid for
  this reason and was redone from Python.)

## Milestone 10: the human proteome, `--min-plddt`, `audit-split`

Numbers: `bench/HUMAN_PROTEOME.md` (20,550 AlphaFold models) and `bench/SPLIT_LEAKAGE.md`.
The Milestone 9 reports are frozen in `bench/archive_m9/` (read-only).

### Index build with bounded memory (`src/io/indexer.blood`, `src/core/index.blood`)

- The Milestone 9 build held every hashed key in memory: 11.5 GiB peak on the proteome. Keys
  now spill to temporary files next to the index once `--key-memory` MiB of them are held
  (default 512), and are merged shard by shard. Default: 3.7 GiB peak, same wall time, and the
  index is byte for byte the one the in-memory build writes (`--key-memory 128`: 2.1 GiB).
- A shard too large to encode at once is cut into slices at key boundaries (`cut_slices`,
  `encode_in_slices`); medium shards too, so that twelve workers encoding at once stay bounded.
- With `--groups` the group keys crowd into shards 0..83 (few distinct residue-type triples),
  which is what made slicing necessary; exact keys spread evenly.
- The bytes of an index depend on how the input folder was spelled (relative or absolute):
  the source path of every structure is stored. Compare builds made with the same spelling.
- Temporary files are `*.tmp` next to the index and are removed on success and on failure.

### pLDDT (`cif.blood`, `search.blood`)

- AlphaFold mmCIF keeps pLDDT in `B_iso_or_equiv`; `cif.blood` already read it, and a test on
  a real AFDB snippet pins that (CA B-factor equals `_ma_qa_metric_local` on every sampled
  residue of the proteome).
- `--plddt-weight` (Milestone 9) did not help on real models: over 15 queries it found one
  positive fewer and nine false positives more than no weighting. It stays opt-in.
- `--min-plddt N` (new, default 0 = off; MCP `min_plddt`): residues of the indexed structures
  below N are never matched. Both places that give a query residue a partner check it: the
  seed's three residues in `grow_seeds` and the candidates in `complete_mapping`. A partial
  match can therefore leave a low-confidence residue out instead of being dropped.
- `SearchOptions` is `@derive(Copy)`, and one more `f64` took it past the 64 bytes
  `blood lint` allows for a Copy struct (`large_copy_struct`). The floor is a whole number
  anyway, so it is stored as `u8` (`plddt_floor(u64) -> u8` checks 0..100) and fits in the
  padding next to the enums and flags.
- The floor was chosen after reading results (the filter was first applied after the fact at
  the two floors named beforehand, 50 and 70). The frozen constants were not touched.

### `3dgrep audit-split` (`src/core/audit.blood`, `src/io/auditor.blood`, MCP `audit_dataset_split`)

- The task text for this part was cut off after the usage line
  (`3dgrep audit-split --train <TRAIN_INDEX_OR_DIR> --test <TEST_DIR> [OPTIONS]`). The options,
  the thresholds and the study are this implementation's own design.
- A site is the pocket around each ligand of a test structure (HETATM groups of 6 atoms or
  more, not ions or crystallization additives; `--ligand` names one) or a list given with
  `--sites FILE` (`STRUCTURE RESIDUES [NAME]` per line). Each site is searched in the training
  index with partial matching; it is leaked when a training structure matches `--coverage` of
  its residues (default 0.5) and at least `--min-matched` (default 4) within `--max-rmsd`.
- Exit status 0 no leak, 1 leak, 2 error, so it works as a check in a pipeline. `--json` for
  everything, one row per site.
- `--train` takes an index or a folder; a folder is indexed into `--index-out` or
  `<folder>.audit.3dg`.
- A search that stops at the seed limit and finds nothing is reported as `incomplete`, not as
  clean.
- The MCP tool reads test folders only inside `--root`, by the same rules as the other tools
  (no `..`, no symbolic links, a folder and not a file), serially, with caps on files and
  sites. No new capability: `package.blood` is unchanged.
- What the study measured (`bench/SPLIT_LEAKAGE.md`, 1,000 structures, 286 pockets): a random
  split leaks 31.8% of pockets at the defaults and every catalytic site; a 30% identity split
  still leaks remote homologues (1.5% of pockets at six residues or more, 9 of 42 catalytic
  sites); a fold-disjoint split leaves only matches of four or five residues between
  unrelated structures (15.4% of pockets), which is the audit's background. `--min-matched 6`
  takes that under 1%. Three-residue sites match by chance at about 1 Å in unrelated folds and
  cannot be audited this way. (Milestone 10B made 6 the default and replaced this first pass;
  see below.)

### Language and tools

- Names are package-global even when `priv`: a `priv fn sites_of` in one file and a test
  helper of the same name in another is `duplicate_definition`.
- `@cli.Command(long: "test")` on a field named `test_dir` gives `--test <TEST_DIR>`.
- `Vec.pop()` raises `std.NotFound`; it has to be handled even when the vector is known to be
  non-empty.
- `[v[0], v[1], v[2]]` of non-Copy elements is refused (`view_escapes`); clone or build the
  elements in place.
- `try f()` wraps exactly one failure into a `Result`. For a call that can fail in two ways,
  `let x: Option<T> = try f()` drops them.
- `@derive(Copy)` on a struct over 64 bytes is a lint finding (`large_copy_struct`).
- MMseqs2 and Foldseek leave a `latest` symbolic link in their temporary folder, and
  `blood check` refuses a package that holds a symbolic link anywhere. The study keeps those
  folders outside the package (`tempfile.mkdtemp`).

## Milestone 10B: audit defaults, ligand filter, rarity-ordered seeding, the holo study

Task text: `bench/TASK_10B.md`. Numbers: `bench/SPLIT_LEAKAGE.md` (the holo study; the first
pass of Milestone 10 now writes to `bench/tmp/`). `bench/HUMAN_PROTEOME.md` is frozen, so the
`--group` check below is recorded here only.

### `audit-split` defaults and the ligand filter (`src/core/audit.blood`, `cif.blood`, `types.blood`)

- `--min-matched` defaults to 6 (`AUDIT_MIN_MATCHED`). A site of fewer than six residues must
  match whole (`site_coverage`).
- Automatic ligand detection (`ligand_ids`): a `HETATM` group is a ligand when it has six
  heavy atoms or more, at least one carbon, is not on `AUDIT_ADDITIVES` (the task's list plus
  a few more cryoprotectants, detergents and glycosylation sugars) and is not a residue bonded
  into a chain. `--ligand ID` audits a named ligand whatever it is.
- Heavy atoms and carbons are told by the element column (`AtomRecord.element: AtomKind`, from
  mmCIF `type_symbol` or PDB columns 77-78) and by atom name when a file has none: the first
  letter after digits, except when the atom is named like its residue, as lone ions are.
- First version of the residue rule: "a group with `N`, `CA` and `C` atoms is a modified amino
  acid". The holo study showed what that costs: SAM, SAH, methotrexate, the folates and the
  peptide-like protease inhibitors all have an amino-acid end with exactly those atom names,
  and the audit skipped all of them (112 of 1,102 designated ligands). The rule is now
  geometric (`is_chain_link`): such a group is a residue only when its `N` is within 1.8 Å of
  another group's `C`, or its `C` of another group's `N`. `MSE`, `SEP`, `LLP` stay residues.
- Known limit, not changed: the reader keeps atoms with no alternate-conformation letter and
  those of conformation `A`. A ligand modelled only as conformation `B` (10 of the 1,112 holo
  complexes) is not read at all, and `--ligand` says it "is not in" the structure.

### Rarity-ordered seeding (`src/core/search.blood`)

- Before: seeds were grown query triplet by query triplet in slot order until `max_seeds`
  (4,000,000) and the search stopped there. A large `--group` pocket spent the whole budget on
  its first, commonest triplets and returned nothing.
- Now: when the seeds of all query triplets exceed the limit, the triplets are ordered by how
  many index entries they match (fewest first, slot order among equals) and the rarest that
  fit are searched (`trios_by_rarity`, `rarest_trios`). The report is `truncated` and says how
  many triplets were left out (`skipped_triplets`, also in `--json` and the MCP tool). A query
  under the limit runs exactly as before.
- `1IEP --ligand STI` (28 residues) on the 20,550-model human proteome, measured by
  `bench/check_group_seeding.py` (old binary `bench/bin/3dgrep_m10`):

  | | before | after |
  | --- | --- | --- |
  | exact types | 281 hits, 280 kinases, 10/10 imatinib targets, 16.0 s | identical, hit for hit |
  | `--group` | 0 hits, truncated, 7.2 s | 384 proteins, 375 kinases, 10/10 targets, truncated with 243 triplets left out, 64.8 s, 594 MiB |

  With `--group` the first non-kinase is at rank 344 (NPR2, a kinase-homology domain); DDR1,
  ABL1, ABL2, PDGFRB, PDGFRA are ranks 1-5, KIT 13, CSF1R 26, LCK 97, SRC 106. The price is
  time: 65 s against 7 s for the empty answer, because the rarest triplets together still
  carry 4,000,000 seeds and each is grown and verified.
- `for x in mut vec { x = 0 }` is the form `blood lint` wants for resetting a vector in place
  (`indexed_for_mut` otherwise).

### The holo study (`bench/fetch_holo.py`, `bench/run_holo_leakage_study.py`)

- `fetch_holo.py` picks the benchmark through the RCSB search API (KLIFS for the two kinase
  classes), one entry per 50 %-identity cluster a round, and pins it in
  `bench/holo_manifest.json` (1,112 files, SHA-256 each); files go to `bench/data_holo/`
  (ignored). It is the only script of the study that touches the network.
- `run_holo_leakage_study.py` has six steps (`--only cluster,pockets,splits,predict,pairs,report`),
  each caching into `bench/holo_leakage.json` (ignored), and writes `bench/SPLIT_LEAKAGE.md`.
  The summary at the top of that file is written by hand between two HTML comment markers and
  the script keeps it. `bench/run_split_leakage.py` (the first pass) now reports to
  `bench/tmp/`.
- A de-leaked split has to be built from every pocket the command audits, not only from the
  ligand a complex was chosen for: tying complexes by designated pockets alone left 3-5 leaked
  pockets of second ligands in every split and the audit exited 1. Tied by any audited pocket,
  5 of 5 pass.
- Ties chain. The fold ties (TM-score 0.5 or E-value 1e-3) join 738 of 1,102 complexes into
  one group, so a fold-disjoint test set is drawn from the remaining third. Say so whenever a
  fold-disjoint number is quoted.
- Sites of four and five residues are still audited at `--min-matched 6` and must match
  whole (`site_coverage`). In the study that rule gave 13 of 881 leaked verdicts, all on
  sugars, polyethylene glycols and one crown ether that the additive list does not name, and
  it is the only reason two fold-disjoint splits fail the audit. Left as it is (named
  catalytic sites of that size need it); `--min-residues 6` turns it off.
- Result in one line: 4.2 % of sequence-disjoint test complexes keep their pocket in a
  same-class training complex, 0.0 % of fold-disjoint ones; the predictor gap between leaked
  and disjoint test complexes is +26 points pooled and about zero inside a class (46 leaked
  test complexes in all).

## v2 (`3DGIDX05`): pair keys, Elias-Fano postings, hinges, E-values, metals, long chains

Task text: `../dev_notes/TASK_V2_PAPER.md`. Numbers: `bench/PAPER_BENCHMARK.md`. The v0.1
reports (`bench/HUMAN_PROTEOME.md`, `bench/SPLIT_LEAKAGE.md`, `bench/FOLDDISCO_COMPARISON.md`,
this file as it stood) are frozen in `bench/archive_v01/`. The v0.1 engine is not in `src/`
any more (`geom_hash.blood` and the `3DGIDX04` reader are gone); the benchmark compares against
its frozen binary, `bench/bin/3dgrep_m10`. A v2 binary does not read a `3DGIDX04` file and
says so.

### Pair keys (`src/core/pair_key.blood`)

- A residue is two points, its CA and its functional tip F (CB where there is no tip, the ion
  itself for a metal). Every unordered pair with tips within 15 Å or CA atoms within 16 Å
  (`PairWindow`, `--max-tip-dist`, `--max-dist`) gets one 26-bit key: 8 bits pair id (the
  shard), 5 bits d(F,F) in 32 uneven bins, 3 bits d(CA,CA) in 2 Å bins, 3 + 3 bits for the two
  cone cosines, 4 bits for the dihedral CA_u, F_u, F_v, CA_v. The layout table is the file's
  header comment.
- No N, C or O enters a key. That is the point: v0.1 triangles carried backbone direction,
  and two convergent sites on unrelated folds disagree on exactly that.
- Pair ids: 0..209 two amino acids, 210..251 an amino acid beside a metal (six metals times
  seven partner classes, `metal_partner`: histidine and cysteine each their own class, the
  other amino acids by physicochemical group), 252 two metals, 253..255 pairs with a residue
  of unknown type.
- Order inside a pair: lower type code first; two residues of one type by cone cosine. A
  query pair of one type whose cosines are within the lookup slack is looked up in both
  orders (`pair_lookups`, `tied`).
- The dihedral reads the same from either end and flips sign in a mirror image. It is the one
  field that tells a site from its reflection, and what makes mirror-image queries usable as
  decoys. Where either CA lies within 10.4° of the F-F axis (`TAU_MIN_SIN = 0.18`), and for
  any pair with a metal, the field holds `TAU_GUARD`, the bin that starts at τ = 0. A query
  pair near the guard is looked up under the guard bin and under its measured bins.
- Property tests (`pair_key_tests.blood`, 200 seeds): τ_uv = τ_vu, keys unchanged by a random
  rigid motion, τ negated by a reflection, every stored pair found again by the probe of its
  own key, and the probe of a pair moved by less than the slack still admits the stored key.
- A key is a bucket, not the test. `pair_probe` lists every bucket a stored pair could fall in
  when atoms sit up to a slack from the query's: the CA-CA slack is `--tolerance` (1.25 Å),
  the tip-tip slack 0.6 of it, the slack behind the angles 0.4 of it (`FF_SLACK_SHARE`,
  `ANGLE_SLACK_SHARE`; tips move less than backbones). Both shares were set on the 1SGT/1CSE
  pair and the Tier 2 development templates and not touched afterwards.

### Index image (`src/core/index.blood`, `src/core/elias_fano.blood`, `src/io/indexer.blood`)

- One file, read through `mmap_ro_os`: header (192 bytes), structure rows, chain runs, odd
  residue names, coordinate blocks, residue rows, strings, background, 257 shard offsets, 256
  shards. The layout table is the header comment of `index.blood`.
- A posting list is the ascending structure ids that hold a key at least once. The count of
  pairs per structure is not stored: stage 1 needs "is it there", and stage 2 recomputes the
  keys of a candidate from its stored coordinates. That is the main saving against
  `3DGIDX04`, which stored one entry per triangle.
- Elias-Fano (`elias_fano.blood`): `l = floor(log2(universe / count))` low bits packed, the
  high parts as a unary bit vector. `EfCursor.next_geq` skips by whole words of the upper
  vector. Round-trip (in exactly the bytes the count and universe give) and `next_geq` are
  property-tested against the plain sorted list over 200 seeds, next to one hand-worked list.
- A shard's directory is a sorted list of its local keys when few are used and a bitmap with
  a rank sample every 512 bits when many are; offsets are sampled every 64 keys and the
  posting lengths are varints in between.
- Residue rows hold CA, CB and F as `i16` steps of 0.002 Å from the origin of their block. A
  block is at most 128 consecutive residues, all within 64 Å of its `f32` origin; a residue
  further away starts a new block. So precision does not depend on how large the structure
  is, and the row is 20 bytes (9 coordinates, type, pLDDT). Residue offsets and counts are
  `u32`, sequence numbers `i32`.
- Pairing is linear in chain length: residues go into a 5.5 Å voxel grid (`grid.blood`) and
  each residue looks at the cells its window reaches. The 40,000-residue stress test
  (`index_tests.blood`) builds, reads back and queries one such chain.
- The background block is what E-values need: counts of the 27 type codes, mean pairs per
  structure, mean residues per structure, mean partners per residue (`rho0`).
- `--key-memory` (MiB of keys held before spilling) is unchanged in meaning from Milestone
  10. A shard is one pair of residue types and very uneven in size, so a large shard is cut
  by the top 12 bits of its local key and the slices sorted side by side (`plan_slices`).
  The image is byte-identical whichever way it was built (tested).

### Search (`src/core/search.blood`)

- Stage 1 (`stage_one`): query pairs are taken rarest first. A structure that is to hold
  `need_pairs` of them holds one of the first `pairs - need_pairs + 1`, so only those lists
  are decoded whole; the others are stepped through with `next_geq` for the structures still
  alive. A structure passes when enough different query residues and enough query pairs
  (`--pair-share`, default half) were met. When more pass than `--max-candidates`, those with
  the most query residues met and then the rarest pairs (sum of `ln(N / df)`) are kept and
  the report says `truncated`.
- Stage 2: a candidate's residues are decoded from the image, the pairs with a looked-up key
  are the seeds, a seed is superposed and grown residue by residue, the whole correspondence
  is refitted on (CA, CB, F). No structure file is opened until hits are printed.
- Hits are sorted by E-value by default (`--sort evalue|rmsd|score`).

### Hinges (`--flexible`; `second_lobe`, `tether`, `bend_seeds`)

- Tried only on a structure that gave no rigid match, so `--flexible` never changes or
  removes a rigid hit; it adds hits.
- Two pieces: each of two residues or more, each fitted within 0.90 Å, the second turned by
  at most 45° against the first and the midpoint between the pieces moved by at most 12 Å.
- Core plus one residue: the core (all but one residue) within 0.70 Å and matching the query
  pair by pair on all six key measures; the swung residue on a core residue's chain, no
  further from where the core puts it than 3.8 Å per residue of chain between them and never
  more than 12 Å, its side chain pointing to the core's side.
- A hit reports `match_mode` (`rigid`, `two_lobe`, `tethered`), `hinge_shift_A` and
  `hinge_deg` in the text output, `--json`, the TUI and the MCP tool. Its E-value has 6 or 3
  degrees of freedom fewer.
- The limits (0.90, 0.70, 45°, 12 Å, 3.8 Å) are the task's. None was fitted.

### E-values (`src/core/stats.blood`, `search.blood` `ln_trials`, `fit_sigma`)

- `incgamma_p(a, x)`: series below `x < a + 1`, continued fraction above, `ln_gamma` by
  Lanczos (g = 7). Tested against closed forms (`P(1, x) = 1 - e^-x`, `P(2, x) = 1 - (1 + x)
  e^-x`), chi-square table points, the recurrence in `a`, a numerical integral, and for range
  and monotonicity over 200 seeds.
- Model: under chance the weighted squared deviation of a fit of `m` points is a scaled
  chi-square, `P(RMSD <= r) = P(nu / 2, m r² / (2 σ²))` with `nu = max(1, 3 m - 6 - hinge)`.
  The number of tries is `(pairs of the structure / mean pairs) * mean length * C(n, m) *
  prod(type share of each matched residue) * rho0^(m - 1)`; with `--group` a residue's type
  share is the sum over its group. E = structures × tries × that probability.
- σ is fitted per query. The query's mirror image is searched the same way (same options,
  same index); every hit of it is a chance match by construction. σ is the value at which
  the tenth-best decoy (the last, with fewer) is expected exactly as often as its rank
  (`CALIBRATION_RANK`). With no decoy at all, σ is at least `DEFAULT_SIGMA0`. `--calibrate
  fixed` skips the mirror search (half the time), `even` / `odd` fit on the mirror hits of
  every other structure so that the other half can check the fit.
- `--mirror` searches the mirror image itself: the benchmark's decoy arm.
- Two constants were set on the mirror images of the M-CSA development split (189 sites; no
  held-out site, no human query). The table is in `bench/PAPER_BENCHMARK.md`.
  - `POINT_SHARE = 0.72`. CA, CB and tip of one residue are not three independent points:
    they hang together. Counted as three (with the fit weights, 2.78 a residue) the E-values
    of decoys were about ten times too small at the low end (0.107 matches a search at
    E <= 0.01, on unrelated structures, σ fitted on the other half of the corpus). At 0.72 a
    residue counts for two points, the six degrees of freedom of a rigid body, and the same
    column reads 0 / 0.14 / 0.83 at E <= 0.01 / 0.1 / 1. At 0.54 and 0.40 it is too cautious
    (0.02 at E <= 0.1).
  - `DEFAULT_SIGMA0 = 2.5` (was 2.0), the scale used when there is no decoy to fit to and
    under `--calibrate fixed`. Of 2.0, 2.5 and 3.0 it is the one at which decoys came as
    often as said: 0.12 a search at E <= 0.1 and 1.05 at E <= 1, against 0 and 0.10 at 2.0,
    and 0.83 and 3.4 at 3.0.
  - Neither changes which structures are found or their RMSD, only the E-values and with
    them the default order: on the development split the rigid search gave 393 true and 719
    false positives before and after.
- What the calibration cannot show: at the default `--max-rmsd 1.5` only three-residue
  sites have mirror-image matches at all in 2,527 structures. For four residues and more
  the table has zeros on both sides, which is consistent and proves nothing.
- A mirror-image match is not always chance. Three residues nearly in a plane, or a site on
  a symmetry axis, are close to their own mirror image and are found in their homologues
  (1XA8: 13 such hits at 0.61 Å). The table therefore also counts unrelated structures only.
- `audit-split` runs with `--calibrate fixed` (it prints no E-value).

### Pockets, metals and the two Milestone 10B edge cases (`src/core/cif.blood`, `audit.blood`)

- A pocket is cut to its first shell: at most `--max-pocket-residues` (16) residues, those
  with a polar or aromatic atom within 3.8 Å of a ligand heavy atom first, then by nearest
  heavy atom. Kept residues stay in file order. This changes the pockets of Milestone 10B
  (which took every residue within the radius), so v2 audit numbers are not the v0.1 numbers
  re-measured; both are in the report.
- A `ZN`, `MG`, `MN`, `FE`, `CU` or `CA` ion with side-chain donor atoms (His ND1/NE2, Cys
  SG, Asp OD1/OD2, Glu OE1/OE2) of two residues or more within 3.0 Å becomes a residue of
  its own with type code 20..25, CA = CB = F = the ion. A query names it like any residue
  (`A:301`). An ion held by one side chain or none is not indexed.
- Alternate conformers: an atom keeps altloc blank, `.`, `?` or `A`; where an atom name of a
  residue has none of those, the first conformer in the file is kept
  (`drop_spare_conformers`). The ten holo complexes whose ligand exists only as conformer
  `B` are read now.
- Automatic `audit-split` leaves out a pocket of fewer residues than `--min-matched` and
  lists it (`left_out`); a named `--ligand` is audited whatever its size.

### Long proteins (`src/core/fragments.blood`, `bench/fetch_human_proteome.py --fragments`)

- AlphaFold models a protein longer than 2,700 residues as windows of 1,400 residues every
  200, each file numbered from 1. Indexing every window whole would store most residues
  seven times. Each window is cut to its core (window n: residues `200 (n - 1) + 601` to
  `200 (n - 1) + 800` of the protein; the first from 1, the last to its end) plus every
  residue with a CA within 18 Å of a core residue, and renumbered to the protein's own
  numbering. A hit on a window is in UniProt numbering, and the same site found in two
  neighbouring windows is reported once.
- A motif wider than 18 Å that straddles a core boundary can be cut in both windows that
  hold it. The pad is the task's value.

### Benchmarks of v2 (`bench/PAPER_BENCHMARK.md`)

The report has every table; this is what to remember from it.

- Harness, all Python standard library, run with `python3 -I`: `fetch_mcsa_full.py` (corpus
  and truth from M-CSA and RCSB, no tool involved), `run_paper_benchmark.py` (M-CSA: index,
  search, mirror, report), `run_paper_human.py` (index, latency, templates, kinase, giants,
  report), `run_paper_holo.py` (the audit study; it has no steps, every call runs the whole
  study), `run_swissprot_542k.py` (fetch, index, query, report, clean). Results are JSON
  files in `bench/`; the report tables are printed from them and never typed.
- Counts and timings are separate passes. Counts were taken while a download ran; timings
  come from a pass that starts each step only at a load average below 1.0.
- M-CSA, 743 sites, 2,527 structures (sensitivity to the first false positive / false
  positives): v2 65.9% / 2,432; `--partial auto` 79.0% / 5,309; `--flexible` 73.0% / 29,645;
  v0.1 54.1% / 2,575 (it cannot search 147 of the sites); Folddisco 81.3% / 335,485;
  Folddisco `--confident` 75.4% / 468; Foldseek 98.8%.
- What v2 did not win:
  - On the 596 sites v0.1 can search, v0.1's default is 1.3 points ahead of v2's (68.2%
    against 66.9%), with more false positives (2,575 against 1,696). v2's default lead on
    the whole set is reach: the pair index has no three-residue window.
  - Folddisco `--confident` beats v2's default on both axes; v2 passes it on sensitivity only
    with `--partial auto`.
  - `--flexible` costs twelve times the false positives. The tethered mode (a rigid core plus
    one hinged residue) gives 93 true and 26,473 false positives; on a three-residue query
    its core is a pair. The two-lobe mode is cheap (36 / 108). No gain on the 37 human
    tyrosine phosphatases.
  - `--group`, metal ions in the query, `--atoms cacb`: negative. `--plddt-weight`, ranking
    by E-value instead of RMSD: neutral.
  - Convergent sites in other folds: 0 on-site hits by default, 8 with `--partial auto`, the
    same as v0.1.
  - Fold-disjoint splits of the holo set pass 3 of 5 (a Walker-A loop shared by two P-loop
    families, 7 residues at 0.21 Å), pocket-disjoint 5 of 5; 1,112 of 1,112 complexes read.
- What v2 did win: the index (107 MiB against 745 MiB on M-CSA; 24.5 KiB a model against
  118.5 on the human proteome, with the coordinates inside), reach (three-residue sites that
  are wide apart, giant proteins by window), and an E-value that is calibrated in its fixed
  mode (0.008 / 0.040 / 0.164 / 0.637 chance matches a search at E <= 0.01 / 0.1 / 1 / 10
  over 743 mirror-image queries).
- The fitted scale (`--calibrate mirror`, the default) is optimistic for three-residue
  queries on held-out sites: ten times too many chance matches at E <= 0.01, four times at
  E <= 0.1. It did not show on the development sites. Not retuned, because the only data
  that shows it is the held-out data. Quote E-values from `--calibrate fixed`.
- 2,378 of v2's 2,432 false positives on M-CSA are on three-residue sites.
- Query time (idle machine, 12 threads, whole command): on the M-CSA development split the
  median is 227 ms for v2, 29 ms for v0.1, 571 ms for Folddisco; on the human proteome
  558 ms, 91 ms, 841 ms. v2 is six to eight times slower than v0.1. Half of that is the
  second search, of the mirror image, that fits the E-value scale (`--calibrate fixed`
  skips it: 112 ms and 283 ms). The other half was not profiled; the likely cause is that a
  pair key lets more candidates through to verification than a triangle key did.
  `--flexible` is three to six times the default; `--group` is twelve to twenty times.
- Human proteome, 15 templates, 20,288 reviewed proteins (positives / false positives):
  v2 1,786 / 591; v0.1 1,777 / 501; Folddisco `--confident` 1,707 / 102. With
  `--max-evalue 0.01` v2 has 1,742 / 86, the one place there where its hit list is ahead,
  and the lead comes from one template (the four-residue zinc finger). The 86 are far
  below chance (0.15 expected) and were not examined: other zinc sites and other
  proteases, most likely, which a benchmark that judges by family counts as false.
- Imatinib pocket of 1IEP against the human proteome: 356 kinases among 364 proteins hit,
  323 ahead of the first other protein, all ten targets; 317 kinases and nothing else at
  E <= 0.1. `--flexible` gives the same list in six times the time. The TTN kinase domain
  is found only with `--group --flexible` on the all-windows index (rank 172, E 1.2e-07,
  window F158); OBSCN's kinase domains are not found.
- AlphaFold Swiss-Prot, 550,122 models (`swissprot_cif_v6.tar`): the v2 index is 9.86 GiB
  (18.8 KiB a model), built in 37.7 min with a peak of 10.27 GiB; Folddisco's is 22.27 GiB,
  112.7 min, 59.67 GiB. Query, median of the 15 templates: v2 6.5 s and 3.8 GiB, Folddisco
  7.6 s and 0.8 GiB. Every human positive found in the human proteome alone is found again
  (1,777 of 1,786; the nine others have no model in the archive).
- Not met at that scale: the build's 4 GiB memory target. `--key-memory` bounds the keys;
  something else grows with the corpus and was not traced. A first place to look is what
  the build keeps for every structure until the header is written.
- Also seen there and not followed up: the query process was on one core both times it was
  looked at, with `BLOOD_THREADS=12`.
- Gates on the tree the benchmark binary was built from: `blood check` ok, `blood lint`
  0 findings, `blood test` 182 of 182, `blood test --seeds 0:200` 42 of 42, no `.Net`,
  `.Process` or `std.Unsafe` in `package.blood` or `src/`.

### Lessons from running the benchmarks

- Building on a Linux host without a system compiler: a conda clang works as `BLOOD_CC`
  through a one-line wrapper, `exec .../clang --sysroot=/ "$@"`. Blood passes the target
  itself, and the sysroot makes clang link against the machine's own libc and not conda's.
- A test that hard-codes the text of a constant (`2.000 Å` in `evalue_tests.blood`) fails
  when the constant is recalibrated. Run `blood test` after every change of a constant, not
  only `blood check`.
- `--flexible` loosens the stage-1 gate as well as allowing hinges, so part of what it adds
  (77 of 206 positives on M-CSA) are plain rigid fits. An ablation of "hinges" has to
  separate the two; the fit-mode column of the JSON does.
- The harness once read a metal's label wrongly, and the figures of the metal arm were wrong
  until it was fixed. Check a new arm by printing three of its queries before believing its
  table.
- EBI and RCSB refuse connections now and then under a long fetch. Retry with a pause
  (`patient_open`), keep the fetch resumable, and send a generic User-Agent.
- A script whose name ends in a step word is not thereby a script with steps:
  `run_paper_holo.py report` re-ran the ten-minute study. Read `--help` first. (The second
  run gave the same counts as the first.)
- 550,000 small files on a hard disk: the index build waits for the disk, and its wall
  time says little about the indexer. Time a build on the disk the users will have, or say
  which disk it was.
- An E-value grows with the database. The same match is significant among 20,000 proteins
  and may not be among 550,000; compare counts at a cut-off only within one database.
- Comparing two trees by a hash of hashes needs the same sort order on both machines
  (`LC_ALL=C sort`); macOS and a French-locale Linux order file names differently.
- Unpacked, the Swiss-Prot models are 183 GB for a 40 GB archive. Read the archive as a
  stream and check free space before, not after.
