# 「チッ」という短い雑音を探す。
# 使い方: python3 tools/ticks.py 音か動画のファイル...
# 考え方: 「チッ」は、高い音だけが数ミリ秒だけ飛び出す。楽器の出だしは10ミリ秒より長く続く。
#   5kHz より上だけを取り出し、1ミリ秒ごとの大きさを見る。前後50ミリ秒のふつうの大きさの RATIO 倍を超え、
#   かつ 40ミリ秒以内に元に戻るものを「チッ」の候補として数える。
import array, shutil, subprocess, sys

SR, RATIO, FLOOR = 48000, 9.0, 160.0


def ticks(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-af', 'highpass=f=5000', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True).stdout
    x = array.array('h'); x.frombytes(raw)
    w = SR // 1000
    e = [max(abs(v) for v in x[i:i + w]) for i in range(0, len(x) - w, w)]      # 1ミリ秒ごとの最大
    out, i = [], 3
    while i < len(e) - 150:
        around = sorted(e[max(0, i - 150):max(0, i - 3)] + e[i + 45:i + 150])
        base = around[len(around) // 2] + 12
        if e[i] > RATIO * base and e[i] > FLOOR:
            width = 1
            while i + width < len(e) and e[i + width] > 3 * base:
                width += 1
            if width <= 40:
                out.append((round(i / 1000, 3), e[i], round(e[i] / base, 1)))
            i += max(width, 40)
        else:
            i += 1
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('使い方: python3 tools/ticks.py 音か動画のファイル...')
    if not shutil.which('ffmpeg'):
        sys.exit('ffmpeg が見つかりません。ffmpeg を入れてから、もう一度お試しください。')
    total = 0
    for f in sys.argv[1:]:
        t = ticks(f)
        total += len(t)
        print(f'{f}: {len(t)} 件', [(a, b) for a, b, c in t][:30])
    sys.exit(1 if total else 0)
