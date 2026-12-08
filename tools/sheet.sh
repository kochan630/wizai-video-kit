#!/bin/bash
# 動画のある区間のコマを並べた一覧の画像を作る（目で見て確かめる用）。
# 使い方: bash tools/sheet.sh <動画> <開始秒> <終了秒> [1秒あたりのコマ数=8] [出力.jpg]
#   列は6。出力の既定は、動画と同じ場所の <動画名>_<開始>-<終了>.jpg
set -e
[ $# -ge 3 ] || { echo "使い方: bash tools/sheet.sh <動画> <開始秒> <終了秒> [1秒あたりのコマ数=8] [出力.jpg]"; exit 1; }
v="$1"; s="$2"; e="$3"; r="${4:-8}"
[ -f "$v" ] || { echo "動画が見つかりません: $v"; exit 1; }
out="${5:-$(dirname "$v")/$(basename "${v%.*}")_${s}-${e}.jpg}"
rows=$(awk -v s="$s" -v e="$e" -v r="$r" 'BEGIN{n=int((e-s)*r+0.999); print int((n+5)/6)}')
ffmpeg -v error -y -ss "$s" -to "$e" -i "$v" -vf "fps=$r,scale=320:-1,tile=6x$rows" -frames:v 1 -q:v 3 "$out"
echo "$out"
