# 音のファイルの形を数字で見る（耳の代わりの検品）。使い方: python3 tools/audio_profile.py <file>...
# 出すもの: 1秒ごとの音量(dB)、低い音(150Hz以下)と高い音(3kHz以上)の音量、1秒あたりの音の立ち上がりの数
import array, math, shutil, subprocess, sys

SR = 8000


def pcm(path: str, af: str) -> array.array:
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-af', af, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    return array.array('h', raw)


def db(xs) -> int:
    if not len(xs):
        return -99
    r = math.sqrt(sum(x * x for x in xs) / len(xs)) / 32768
    return round(20 * math.log10(r)) if r > 1e-5 else -99


def per_sec(a: array.array) -> list:
    return [db(a[i:i + SR]) for i in range(0, len(a), SR)]


def onsets(a: array.array) -> list:
    hop = SR // 20                                  # 50ms
    env = [math.sqrt(sum(x * x for x in a[i:i + hop]) / hop) for i in range(0, len(a) - hop, hop)]
    out = [0] * (len(a) // SR + 1)
    for k in range(1, len(env)):
        if env[k] > env[k - 1] * 1.5 and env[k] > 300:   # 前の50msより1.5倍大きい＝音の立ち上がり
            out[k // 20] += 1
    return out


if len(sys.argv) < 2:
    sys.exit('使い方: python3 tools/audio_profile.py 音か動画のファイル...')
if not shutil.which('ffmpeg'):
    sys.exit('ffmpeg が見つかりません。ffmpeg を入れてから、もう一度お試しください。')

for p in sys.argv[1:]:
    full = pcm(p, 'anull')
    print(f'== {p.split("/")[-1]}  {len(full) / SR:.1f}秒')
    print('  全体 ', ' '.join(f'{v:4d}' for v in per_sec(full)))
    print('  低音 ', ' '.join(f'{v:4d}' for v in per_sec(pcm(p, 'lowpass=f=150'))))
    print('  高音 ', ' '.join(f'{v:4d}' for v in per_sec(pcm(p, 'highpass=f=3000'))))
    print('  立上 ', ' '.join(f'{v:4d}' for v in onsets(full)))
