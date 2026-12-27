#!/bin/sh
# Render the agent-workflow loop and encode its three files. Run from anywhere:
#
#   film/agent_loop/build.sh
#
# It steps film/agent_loop/index.html through its 900 frames in headless Chrome (capture.mjs,
# 2400 by 1360 PNGs under film/target/agent_loop/frames), then encodes with ffmpeg:
#
#   film/out/agent_loop.mp4          H.264, yuv420p, 60 fps, 15 s, no audio stream, faststart
#   film/out/agent_loop_poster.jpg   the frame at 13.0 s
#   film/out/agent_loop.gif          960 pixels wide, 12.5 fps, one fixed palette, loops forever
#
# The picture is back at frame 0 from frame 892 on. A key frame is forced there so the last
# frames are coded as freshly as the first one and the loop point does not show.
#
# The site and the README use copies of the three files in site/media/. Needs node (22 or later),
# Google Chrome and ffmpeg. Nothing is fetched. film/data/agent_loop.js must exist
# (python3 -I film/extract_agent_loop.py).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
FILM=$(dirname "$HERE")
WORK="$FILM/target/agent_loop"
FRAMES="$WORK/frames"
OUT="$FILM/out"
[ -f "$FILM/data/agent_loop.js" ] || { echo "run: python3 -I film/extract_agent_loop.py" >&2; exit 1; }
mkdir -p "$OUT"
if [ "${SKIP_CAPTURE:-}" != "1" ]; then      # SKIP_CAPTURE=1 re-encodes the frames already there
    rm -rf "$FRAMES"
    mkdir -p "$FRAMES"
    node "$HERE/capture.mjs" "$FRAMES" all 2
fi

ffmpeg -v error -y -framerate 60 -i "$FRAMES/f%05d.png" -frames:v 900 -an \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" \
  -c:v libx264 -preset veryslow -crf "${CRF:-20}" -profile:v high -g 120 \
  -force_key_frames "expr:eq(n,892)" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -movflags +faststart "$OUT/agent_loop.mp4"

ffmpeg -v error -y -i "$FRAMES/f00780.png" -vf "scale=1800:-2:flags=lanczos" -q:v 3 -pix_fmt yuvj420p \
  "$OUT/agent_loop_poster.jpg"

ffmpeg -v error -y -framerate 60 -i "$FRAMES/f%05d.png" \
  -vf "fps=25/2,scale=960:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=${GIF_COLORS:-128}:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" \
  -loop 0 "$OUT/agent_loop.gif"

ls -l "$OUT/agent_loop.mp4" "$OUT/agent_loop_poster.jpg" "$OUT/agent_loop.gif"
echo "frames kept in $FRAMES (delete when done)"
