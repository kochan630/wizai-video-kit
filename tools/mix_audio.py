# 音楽と効果音を、cues.json の秒どおりに並べて audio/mix.wav（48kHz・ステレオ）にする。
# 使い方: python3 tools/mix_audio.py projects/<作品名>
#   長さは edl.json の cuts の dur の合計。無い音のファイルは飛ばして名前を出す。
#   最後に 0.5秒ごとの音量を出し、急に静かになる所を知らせる。
# cues.json: {"master": 0, "cues": [{"file": "music.wav", "at": 0.3, "gain": -6, "in": 0, "dur": 2.0, "fi": 0.02, "fo": 0.3, "loop": false}]}
#   file=audio/ からの相対 / at=本編の秒 / gain=dB / in,dur=素材の使う所 / fi,fo=フェードの秒 / loop=足りない長さをくり返す
#   fo は、dur が無ければ素材の終わりに合わせる（loop のときは dur を書く）
#   master=全体の音量(dB)。場面の強弱を残すため loudnorm は使わない
#   af=切り出す前にかける ffmpeg の音のフィルタ（例: areverse で逆再生、lowpass=f=500 でこもらせる）。ファイルを読み書きするフィルタは使えない
import os, re, sys

import _common as C

SR = 48000


def checked(c, path):
    """数字の欄を数字にそろえ、af を音を変えるだけのフィルタに限る。fo だけ書かれた音は、素材の長さから dur を決める"""
    try:
        c = {**c, **{k: float(c[k]) for k in ('at', 'gain', 'in', 'dur', 'fi', 'fo') if c.get(k) is not None}}
        c['at']
    except (KeyError, TypeError, ValueError):
        C.die(f"cues.json の {c.get('file')}: at（秒）は必ず要ります。at・gain・in・dur・fi・fo は数字で書いてください")
    af = c.get('af')
    if af and (not re.fullmatch(r'[A-Za-z0-9_=:.,\- ]+', af) or re.search(r'file|movie', af)):
        C.die(f"cues.json の {c['file']}: af に使えない書き方があります: {af}")
    if c.get('fo') and not c.get('dur') and not c.get('loop'):
        c['dur'] = C.dur(path) - c.get('in', 0)
    return c


def cue_filter(c, i):
    d = c.get('dur')
    f = ([c['af']] if c.get('af') else []) + ([f"atrim={c.get('in', 0)}:{c.get('in', 0) + d}" if d else f"atrim=start={c.get('in', 0)}",
         'asetpts=PTS-STARTPTS', 'aresample=48000', 'aformat=channel_layouts=stereo', f"volume={c.get('gain', 0)}dB"])
    if c.get('fi'):
        f.append(f"afade=t=in:st=0:d={c['fi']}")
    if c.get('fo') and d:
        f.append(f"afade=t=out:st={d - c['fo']}:d={c['fo']}")
    f.append(f"adelay={int(c['at'] * 1000)}:all=1")
    return f"[{i}:a]{','.join(f)}[a{i}]"


def report(out, missing):
    db = C.loudness(out)
    print('0.5秒ごとの音量(dB):')
    for k in range(0, len(db), 20):
        print(f'  {k / 2:5.1f}秒 ', ' '.join(f'{v:4.0f}' for v in db[k:k + 20]))
    quiet, drops = C.sound_marks(db)
    print('ほぼ無音（-50dBより小さい）の秒（終わりの1秒は除く）:', quiet or 'なし')
    print('前の0.5秒より18dB以上小さくなった秒:', drops or 'なし')
    print('無かった素材:', missing or 'なし')
    print(out)


def main():
    root = C.project(sys.argv)
    total = sum(c['dur'] for c in C.load_edl(root)['cuts'])
    sheet = C.load_json(root, 'cues.json')
    master = sheet.get('master', 0)
    ins, fc, tags, missing = [], [], [], []
    for c in sheet.get('cues', []):
        p = os.path.join(root, 'audio', c['file'])
        if not os.path.exists(p):
            missing.append(c['file'])
            continue
        ins += (['-stream_loop', '-1'] if c.get('loop') else []) + ['-i', p]
        fc.append(cue_filter(checked(c, p), len(tags)))
        tags.append(f'[a{len(tags)}]')
    if not tags:
        C.die('音の素材が1つも無い: ' + ' '.join(missing))
    fc.append(f"{''.join(tags)}amix=inputs={len(tags)}:normalize=0:duration=longest,apad,atrim=0:{total},"
              f"volume={master}dB,alimiter=limit=0.89:attack=5:release=80:level=disabled[m]")
    out = os.path.join(root, 'audio', 'mix.wav')
    C.run(ins + ['-filter_complex', ';'.join(fc), '-map', '[m]', '-ar', str(SR), '-ac', '2', '-c:a', 'pcm_s16le', out])
    report(out, missing)


if __name__ == '__main__':
    main()
