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
