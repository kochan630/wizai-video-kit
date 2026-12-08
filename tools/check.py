# 渡す前の機械検査を1回で出す。印が1つでもあれば終了コード1。
# 使い方: python3 tools/check.py projects/<作品名>
#   edl.json の out（無ければ「_仮入り」の付いた名前。両方あれば新しいほう）を調べる。
#   (a) 長さが cuts の合計と合うか (b) 同じ絵のくり返しコマ数と動き（still / black のカットは除く。3割超で印）
#   (c) 音が入っているか・音量・ほぼ無音の秒・18dB以上の急な落ち（終わりの1秒の無音は、消えていく音として印にしない） (d) 文字を読む時間 (e) 仮のカットが残っていないか
#   (d) は 字数÷4 ＋0.3秒 が、文字の出ている秒（end−start）以内かを見る。かな・漢字は1字、英数字は0.5字、記号と空白は数えない。
import json, os, subprocess, sys

import _common as C
from build_film import clip_for

W, H = 160, 90
DUP, DUP_LIMIT = 0.12, 0.3


def find_out(root, edl):
    names = [edl['out'], edl['out'].replace('.mp4', '_仮入り.mp4')]
    found = [os.path.join(root, n) for n in names if os.path.exists(os.path.join(root, n))]
    if not found:
        C.die(f'検査する動画が見つかりません: {names[0]}（先に build_film.py を実行してください）')
    return max(found, key=os.path.getmtime)


def frame_diffs(path, fps):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-an', '-vf', f'fps={fps},scale={W}:{H},format=gray', '-f', 'rawvideo', '-'],
                         capture_output=True).stdout
    fr = [raw[i * W * H:(i + 1) * W * H] for i in range(len(raw) // (W * H))]
    return [0.0] + [sum(abs(a - b) for a, b in zip(fr[i], fr[i - 1])) / (W * H) for i in range(1, len(fr))]


def kari_names(root, edl):
    """本編を組んだ時点で、仮の画面だったカットの名前"""
    p = os.path.join(root, '_tmp', 'kari.json')
    if os.path.exists(p):
        return set(json.load(open(p, encoding='utf-8')))
    return {c['name'] for c in edl['cuts'] if not (c.get('black') or c.get('src') or clip_for(root, c['name']))}


def newer_clips(root, edl, path):
    """本編を組んだあとに入れた（差し替えた）動画のカット名"""
    out = []
    for c in edl['cuts']:
        p = os.path.join(root, c['src']) if c.get('src') else clip_for(root, c['name'])
        if p and os.path.exists(p) and os.path.getmtime(p) > os.path.getmtime(path):
            out.append(c['name'])
    return out


def check_motion(root, edl, diffs):
    marks, t, kari = [], 0.0, kari_names(root, edl)
    print('(b) カットごとの動き')
    for c in edl['cuts']:
        a, b = round(t * edl['fps']), round((t + c['dur']) * edl['fps'])
        t += c['dur']
        if c.get('still') or c.get('black'):
            continue
        if c['name'] in kari:     # 仮の画面は止め絵なので、動きは数えない（仮は (e) で印が付く）
            print(f"  カット {c['name']}: 仮（組んだ時点で動画がありませんでした）")
            continue
        d = diffs[a + 1:b]
        dup = sum(1 for v in d if v < DUP)
        avg = sum(d) / max(1, len(d))
        flag = bool(d) and dup / len(d) > DUP_LIMIT
        print(f"  カット {c['name']}（{t - c['dur']:.1f}〜{t:.1f}秒）: 同じ絵のくり返し {dup}/{len(d)}コマ・動きの平均 {avg:.2f}" + ('  【印】止まって見えます' if flag else ''))
        if flag:
            marks.append(f"カット {c['name']} が止まって見えます")
    return marks


def check_sound(root, path):
    print('(c) 音')
    mix = os.path.join(root, 'audio', 'mix.wav')
    if not os.path.exists(mix) or not C.has_audio(path):
        print('  音は入っていません（無音）')
        return ['音が入っていません（cues.json を書いて mix_audio.py、そのあと build_film.py を実行してください）']
    if os.path.getmtime(mix) > os.path.getmtime(path):
        print('  音を混ぜたあとに、本編を組み直していません')
        return ['audio/mix.wav が本編より新しいです。build_film.py をもう一度実行してから検査してください']
    db = C.loudness(path)
    for k in range(0, len(db), 20):
        print(f'  {k / 2:5.1f}秒 ', ' '.join(f'{v:4.0f}' for v in db[k:k + 20]))
    quiet, drops = C.sound_marks(db)
    marks = []
    if quiet:
        marks.append(f'ほぼ無音の秒があります: {quiet}')
    if drops:
        marks.append(f'前の0.5秒より18dB以上急に小さくなる秒があります: {drops}')
    print('  ほぼ無音の秒:', quiet or 'なし', ' 急な落ち:', drops or 'なし')
    return marks


def weight(ch):
    o = ord(ch)
    if ch == '・':
        return 0.0
    if 0x3040 <= o <= 0x30FF or 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xFF66 <= o <= 0xFF9F or ch == '々':
        return 1.0
    return 0.5 if ch.isalnum() else 0.0


def check_reading(root, edl):
    print('(d) 文字を読む時間')
    texts = {t['name']: t['text'] for t in C.load_json(root, 'titles.json')}
    marks = []
    for o in edl['overlays']:
        name = os.path.splitext(o['png'])[0]
        if name not in texts:
            marks.append(f"{o['png']} に対応する文字が titles.json にありません")
            continue
        need = sum(weight(ch) for ch in texts[name]) / 4 + 0.3
        have = o['end'] - o['start']
        bad = have < need
        print(f"  {name}（{o['start']}〜{o['end']}秒）: 読むのに {need:.1f}秒、出ているのは {have:.1f}秒" + ('  【印】短すぎます' if bad else ''))
        if bad:
            marks.append(f'文字 {name}（{o["start"]}〜{o["end"]}秒）は出ている時間が短く、読み切れません（必要 {need:.1f}秒・実際 {have:.1f}秒）')
    return marks


def main():
    root = C.project(sys.argv)
    edl = C.load_edl(root)
    path = find_out(root, edl)
    print('検査する動画:', path)
    want, got = sum(c['dur'] for c in edl['cuts']), C.vdur(path)     # 絵の長さで比べる（音だけ長い動画を見逃さない）
    marks = []
    print(f'(a) 長さ: カット表の合計 {want:.2f}秒、動画 {got:.2f}秒')
    if abs(want - got) > 0.2:
        marks.append(f'動画の長さ（{got:.2f}秒）がカット表の合計（{want:.2f}秒）と合いません')
    new = newer_clips(root, edl, path)
    if new:
        print('(b) カットごとの動き\n  動画を入れたあとに、本編を組み直していません')
        marks.append(f'カット {" ".join(new)} の動画が本編より新しいです。build_film.py をもう一度実行してから検査してください')
    else:
        marks += check_motion(root, edl, frame_diffs(path, edl['fps']))
    marks += check_sound(root, path)
    marks += check_reading(root, edl)
    print('(e) 仮のカット')
    if '_仮入り' in os.path.basename(path):
        marks.append('仮のカットが残っています（clips/ に動画を入れて build_film.py をやり直してください）')
    print('  ' + ('仮が残っています' if '_仮入り' in os.path.basename(path) else '仮は残っていません'))
    print('\n--- 結果 ---')
    for m in marks:
        print('【印】' + m)
    print('機械検査の印はありません。次は docs/02_見るポイント.md の点検表「渡す前」を確かめてください。' if not marks else f'印が {len(marks)} 件あります。直してからもう一度実行してください。')
    sys.exit(1 if marks else 0)


if __name__ == '__main__':
    main()
