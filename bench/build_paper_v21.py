"""Assemble bench/PAPER_BENCHMARK.md from a prose template and the tables the report scripts print.

    python3 -I bench/build_paper_v21.py            # writes bench/PAPER_BENCHMARK.md
    python3 -I bench/build_paper_v21.py --check    # says whether the file on disk is what it would write

The prose is bench/paper_v21_template.md. The tables come from the `report` step of
run_v21_mcsa.py, run_v21_human.py and run_v21_holo.py, which read result files and run no tool.

A line `{{table SOURCE | TITLE PREFIX | options}}` is replaced by the table that follows the first
line of SOURCE starting with the prefix (asterisks ignored). Options: `nodup` drops the delta copies
of rows this laptop measured again, `mark` labels the rows of the two builds of v2.0, `merge` takes
a stray row after the table into it, `relabel` spells out the index names, `drop=REGEX` and
`only=REGEX` filter rows by their first cell. `{{line SOURCE | PREFIX}}` copies one line and
`{{archive A:B}}` copies lines A..B of the archived v2.0 report.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "bench/paper_v21_template.md"
TARGET = ROOT / "bench/PAPER_BENCHMARK.md"


def report(name):
    """What `bench/run_v21_NAME.py report` prints."""
    done = subprocess.run([sys.executable, "-I", f"bench/run_v21_{name}.py", "report"], cwd=ROOT,
                          capture_output=True, text=True)
    if done.returncode != 0 or done.stderr.strip():
        raise SystemExit(f"run_v21_{name}.py report failed: {done.stderr.strip()[:400]}")
    return done.stdout.split("\n")


SOURCES = {name: report(name) for name in ("mcsa", "human", "holo")}
ARCHIVE = (ROOT / "bench/archive_v20/PAPER_BENCHMARK.md").read_text().split("\n")
NAMES = {
    "v21": "3dgrep v2.1 (`3DGIDX06`)",
    "v2": "3dgrep v2.0 (`3DGIDX05`)",
    "v01": "3dgrep v0.1 (`3DGIDX04`)",
    "folddisco": "Folddisco",
    "foldseek": "Foldseek database",
}
LAPTOP = " [laptop build of v2.0]"


def find(lines, prefix):
    for at, line in enumerate(lines):
        if line.lstrip("*").startswith(prefix):
            return at
    raise SystemExit(f"no line starts with {prefix!r}")


def table(source, prefix, options):
    lines = SOURCES[source]
    if prefix.startswith("@"):
        # the n-th table of the source
        starts = [i for i, line in enumerate(lines) if line.startswith("|") and (i == 0 or not lines[i - 1].startswith("|"))]
        at, prefix = starts[int(prefix[1:]) - 1], ""
    else:
        at = find(lines, prefix) if prefix else 0
    if prefix and not lines[at].startswith("|"):
        at += 1
    while not lines[at].startswith("|"):
        at += 1
    rows = []
    while at < len(lines) and lines[at].startswith("|"):
        rows.append(lines[at])
        at += 1
    if "merge" in options:
        while at < len(lines) and not lines[at].strip():
            at += 1
        while at < len(lines) and lines[at].startswith("|"):
            rows.append(lines[at])
            at += 1
    head, body = rows[:2], rows[2:]
    out = []
    for row in body:
        cells = row.split("|")
        label = cells[1].strip()
        if "nodup" in options and "[delta run]" in label and not label.startswith("3dgrep v2.0"):
            continue
        skip = False
        for option in options:
            if option.startswith("drop=") and re.search(option[5:], label):
                skip = True
            if option.startswith("only=") and not re.search(option[5:], label):
                skip = True
        if skip:
            continue
        if "mark" in options and re.match(r"(3dgrep )?v2\.0", label):
            if "[delta run]" in label:
                label = label.replace("[delta run]", "[as released, delta run]")
            elif "laptop build" not in label and "as released" not in label:
                label += LAPTOP
        if "relabel" in options:
            label = NAMES.get(label, label)
        cells[1] = f" {label} "
        out.append("|".join(cells))
    if not out:
        raise SystemExit(f"table {prefix!r}: no rows left")
    return head + out


def main():
    out = []
    for line in TEMPLATE.read_text().split("\n"):
        hit = re.fullmatch(r"\{\{(\w+) (.*)\}\}", line.strip())
        if not hit:
            out.append(line)
            continue
        kind, rest = hit.group(1), [part.strip() for part in hit.group(2).split("|", 2)]
        if kind == "table":
            out.extend(table(rest[0], rest[1], rest[2].split() if len(rest) > 2 else []))
        elif kind == "line":
            out.append(SOURCES[rest[0]][find(SOURCES[rest[0]], rest[1])])
        elif kind == "archive":
            first, last = (int(v) for v in rest[0].split(":"))
            out.extend(ARCHIVE[first - 1:last])
        else:
            raise SystemExit(f"unknown directive {kind}")
    text = "\n".join(out)
    if "{{" in text:
        raise SystemExit("a directive was left in the text")
    text = text if text.endswith("\n") else text + "\n"
    if "--check" in sys.argv[1:]:
        same = TARGET.exists() and TARGET.read_text() == text
        print(f"{TARGET.relative_to(ROOT)}: {'up to date' if same else 'differs from what would be written'}")
        raise SystemExit(0 if same else 1)
    TARGET.write_text(text)
    print(f"{TARGET.relative_to(ROOT)}: {text.count(chr(10))} lines")


main()
