#!/bin/sh
# Copies the pure core of 3dgrep into this package, each file under a header that names where it
# came from. Nothing in ../src is changed or linked: the browser module is a separate Blood
# package (`web/package.blood`) and the copies are its own files. Run it again whenever the core
# changes, from anywhere:  sh web/sync_core.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
dest="$here/src/core"
mkdir -p "$dest"
# The multiplication dot (U+00B7), spelled in octal so that this file does not hold one.
dot=$(printf '\302\267')
for name in types cif select bonds kabsch geom_hash index search report; do
    from="$root/src/core/$name.blood"
    {
        printf '// COPY of 3dgrep src/core/%s.blood below this header, the same but for one character: the\n' "$name"
        printf '// multiplication dot in comment lines is written as an asterisk. Do not edit it here: change\n'
        printf '// the original and run web/sync_core.sh.\n'
        sed "/^[[:space:]]*\/\//s/$dot/*/g" "$from"
    } > "$dest/$name.blood"
done
echo "copied 9 files into $dest"
