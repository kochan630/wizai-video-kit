#!/bin/bash
# 素材なしで、キットが最後まで動くかを試す見本。ffmpeg だけで動画と音を作って、通しで回す。
# 使い方: bash tools/make_demo.sh
#   projects/_template を projects/demo に写し、clips/ に3カット分の動画、audio/ に音楽と効果音を作る。
#   make_titles、mix_audio、build_film --final、check の順に回し、最後に出来た動画のパスを出す。
#   projects/demo は消して作り直す（.gitignore 済み）。
set -e
cd "$(dirname "$0")/.."
P=projects/demo
rm -rf "$P"
cp -R projects/_template "$P"
mkdir -p "$P/clips" "$P/audio"
mk() { ffmpeg -v error -y -f lavfi -i "$2" -t 4 -r 24 -c:v libx264 -pix_fmt yuv420p "$P/clips/$1"; }
mk s1_testsrc2_v1.mp4 "testsrc2=s=1280x720:r=24"
mk s2_mandelbrot_v1.mp4 "mandelbrot=s=1280x720:r=24"
mk s3_testsrc2_v1.mp4 "testsrc2=s=1280x720:r=24:d=4,hue=h=120"
ffmpeg -v error -y -f lavfi -i "sine=f=220:d=12" -f lavfi -i "sine=f=330:d=12" -filter_complex "amix=inputs=2,tremolo=f=2:d=0.4" "$P/audio/music.wav"
ffmpeg -v error -y -f lavfi -i "sine=f=880:d=0.4" -af "afade=t=out:st=0.1:d=0.3" "$P/audio/click.wav"
python3 tools/make_titles.py "$P"
python3 tools/mix_audio.py "$P"
python3 tools/build_film.py "$P" --final
python3 tools/check.py "$P"
echo "できあがり: $(cd "$P" && pwd)/本編_v1.mp4"
