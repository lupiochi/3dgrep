#!/usr/bin/env python3
"""Fetches MMseqs2 (sequence clustering) into bench/bin/mmseqs/ for the split-leakage study.

    python3 -I bench/fetch_mmseqs.py

The only network access of the study: one HTTPS download of the release archive from mmseqs.com,
the same place Folddisco and Foldseek were installed from. Nothing is installed outside
bench/bin/ (not tracked), and nothing in the archive is run here: its members are checked (plain
files and folders under `mmseqs/`, no links) and unpacked, and the binary's SHA-256 is printed.
`bench/run_split_leakage.py` runs the binary; it never touches the network.
"""

import hashlib
import io
import os
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://mmseqs.com/latest/mmseqs-osx-universal.tar.gz"
DEST = os.path.join(HERE, "bin", "mmseqs")
KEPT = os.path.join(HERE, "bin", "dl_mmseqs", "mmseqs.tar.gz")
USER_AGENT = "3dgrep-bench/1.0 (python-urllib)"
LIMIT = 400 * 1000 * 1000


def main():
    binary = os.path.join(DEST, "bin", "mmseqs")
    if os.path.exists(binary):
        print(f"already there: {os.path.relpath(binary, HERE)}")
        return
    if sys.platform != "darwin":
        sys.exit("this script fetches the macOS build; on another system install MMseqs2 into bench/bin/mmseqs/bin/")
    request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    print(f"downloading {URL}")
    with urllib.request.urlopen(request, timeout=120) as response:
        blob = response.read(LIMIT + 1)
    if len(blob) > LIMIT:
        sys.exit("abort: the archive is larger than expected")
    print(f"  {len(blob):,} bytes, SHA-256 {hashlib.sha256(blob).hexdigest()}")
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    with open(KEPT, "wb") as handle:
        handle.write(blob)
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        members = archive.getmembers()
        for member in members:
            parts = member.name.split("/")
            if not (member.isfile() or member.isdir()) or parts[0] != "mmseqs" or ".." in parts or member.name.startswith("/"):
                sys.exit(f"abort: unexpected archive member {member.name!r}")
        os.makedirs(DEST, exist_ok=True)
        for member in members:
            rest = member.name.split("/")[1:]
            if not rest or not rest[0]:
                continue
            target = os.path.join(DEST, *rest)
            if member.isdir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.extractfile(member) as source, open(target, "wb") as out:
                out.write(source.read())
            os.chmod(target, 0o755 if rest[0] == "bin" else 0o644)
    with open(binary, "rb") as handle:
        print(f"installed {os.path.relpath(binary, HERE)}, SHA-256 {hashlib.sha256(handle.read()).hexdigest()}")


if __name__ == "__main__":
    main()
