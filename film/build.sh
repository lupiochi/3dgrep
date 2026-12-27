#!/bin/sh
# Build the trailer film binary. Run from anywhere:
#
#   film/build.sh            build film/target/bloodshot/target/grep3d_trailer
#   film/build.sh verify     build, then run Bloodshot's verifier on the film
#
# The film is a Bloodshot example: its source (film/src/trailer.blood plus the generated
# film/src/trailer_data.blood) is copied into a Bloodshot source checkout under film/target/ and
# compiled there with that checkout's own launcher and pinned toolchain. Nothing is built in the
# 3dgrep root and nothing is written outside film/target/. See film/README.md for how to get
# the checkout.
set -eu
FILM=$(cd "$(dirname "$0")" && pwd)
SHOT="$FILM/target/bloodshot"
[ -x "$SHOT/scripts/bloodshot" ] || { echo "no Bloodshot checkout at $SHOT (see film/README.md)" >&2; exit 1; }
[ -f "$FILM/src/trailer_data.blood" ] || { echo "run: python3 -I film/extract_coords.py" >&2; exit 1; }
mkdir -p "$FILM/target/tmp"
export TMPDIR="$FILM/target/tmp"
export PATH="$HOME/.blood/bin:$PATH"
cat "$FILM/src/trailer.blood" "$FILM/src/trailer_data.blood" > "$SHOT/src/examples/flagship/grep3d_trailer.blood"
cd "$SHOT"
./scripts/bloodshot build grep3d_trailer
if [ "${1:-}" = "verify" ]; then
    ./scripts/bloodshot verify grep3d_trailer
fi
