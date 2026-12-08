# 作品フォルダの edl.json（カット表）から本編の動画を組み立てる。
# 使い方: python3 tools/build_film.py projects/<作品名> [--final]
#   clips/ に s<カット名>_<モデル名>_v<番号>.mp4 があるカットは動画（番号が最大のもの）を、
#   無いカットは「仮」の札つきの暗い画面を入れる。--final を付けると、仮が1つでも残っていれば止まる。
#   audio/mix.wav があれば音として入れる。無ければ無音。文字は titles/ の PNG を overlays の秒で重ねる。
# edl.json: {"out", "size": [幅,高さ], "fps", "cuts": [{"name","dur","in","src","zoom","push","black","still"}], "overlays": [{"png","start","end","fade"}]}
#   in=使い始めの秒 / src=作品フォルダからの別の素材 / black=黒い画面（題字用）/ still=止まった絵のつもり（check.py が動きを見ない）
#   zoom=[倍率,中心x,中心y]（0〜1）/ push=[始めの倍率,終わりの倍率,中心x,中心y]（ゆっくりした寄り）
import glob, json, os, re, sys

from PIL import Image, ImageDraw, ImageFont

import _common as C


def enc(fps):
    return ['-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', '-r', str(fps), '-an']


def clip_for(root, name):
    """clips/ 直下の s<名前>_*_v<番号>.mp4 のうち、番号がいちばん大きいもの（不採用フォルダは見ない）"""
    c = [p for p in glob.glob(os.path.join(root, 'clips', f's{name}_*.mp4')) if re.search(r'_v(\d+)\.mp4$', p)]
    return max(c, key=lambda p: int(re.search(r'_v(\d+)\.mp4$', p).group(1))) if c else None


def kari_png(tmp, name, W, H):
    """動画が無いカットの代わりの絵。暗い灰色に、赤い「仮」の札とカット名"""
    im = Image.new('RGB', (W, H), (38, 38, 42))
    d = ImageDraw.Draw(im)
    font = C.find_font('gothic', H // 12, required=False)
    mark = '仮' if font else 'KARI'
    font = font or ImageFont.load_default(H // 12)
    d.rectangle((H // 27, H // 27, H // 27 + H // 5, H // 27 + H // 10), fill=(200, 30, 30))
    d.text((H // 27 + H // 40, H // 27 + H // 120), mark, font=font, fill=(255, 255, 255))
    d.text((W // 2, H // 2), f'cut {name}', font=font, fill=(200, 200, 205), anchor='mm')
    p = os.path.join(tmp, f"kari_{name}.png")
    im.save(p)
    return p


def vf_for(c, W, H, fps, n):
    vf = f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if c.get('zoom'):
        z, cx, cy = map(float, c['zoom'])
        vf += f",crop={int(W / z)}:{int(H / z)}:{int((W - W / z) * cx)}:{int((H - H / z) * cy)},scale={W}:{H}:flags=lanczos"
    if c.get('push'):
        z0, z1, cx, cy = map(float, c['push'])
        vf += (f",scale={W * 2}:{H * 2}:flags=lanczos,zoompan=z='{z0}+({z1}-{z0})*on/{max(1, n - 1)}'"
               f":x='(iw-iw/zoom)*{cx}':y='(ih-ih/zoom)*{cy}':d=1:s={W}x{H}:fps={fps}")
    return vf


def make_seg(c, kind, src, out, tmp, W, H, fps):
    n = round(c['dur'] * fps)
    if kind == 'black':
        C.run(['-f', 'lavfi', '-i', f'color=black:s={W}x{H}:r={fps}', '-frames:v', str(n)] + enc(fps) + [out])
    elif kind == 'video':
        start, have = float(c.get('in', 0)), C.vdur(src)
        if start + c['dur'] > have + 0.02:
            C.die(f"{c['name']}: 動画の絵が足りません（in {start} + {c['dur']} 秒 > 絵の長さ {have:.2f} 秒）。dur を短くするか、in を前にずらしてください")
        C.run(['-ss', str(start), '-i', src, '-vf', vf_for(c, W, H, fps, n), '-frames:v', str(n)] + enc(fps) + [out])
    else:
        png = kari_png(tmp, c['name'], W, H)
        C.run(['-loop', '1', '-framerate', str(fps), '-i', png, '-frames:v', str(n)] + enc(fps) + [out])


def plan(c, root):
    if c.get('black'):
        return 'black', None
    if c.get('src'):
        src = os.path.join(root, c['src'])
        if not os.path.exists(src):
            C.die(f"{c['name']}: src の動画が見つかりません: {c['src']}")
        return 'video', src
    src = clip_for(root, c['name'])
    return ('video', src) if src else ('kari', None)


def build_segs(edl, root, tmp):
    W, H = edl['size']
    fps = edl['fps']
    t, segs, temp = 0.0, [], []
    for c in edl['cuts']:
        kind, src = plan(c, root)
        out = os.path.join(tmp, f"seg_{c['name']}.mp4")
        key = json.dumps([c, kind, src, src and os.path.getmtime(src), t, W, H, fps], ensure_ascii=False)
        if kind == 'kari':
            temp.append(c['name'])
        if not (os.path.exists(out) and os.path.exists(out + '.key') and open(out + '.key', encoding='utf-8').read() == key):
            make_seg(c, kind, src, out, tmp, W, H, fps)       # 前と同じ条件のカットは作り直さない
            open(out + '.key', 'w', encoding='utf-8').write(key)
        segs.append(out)
        t += c['dur']
    return segs, temp, t


def compose(edl, root, tmp, segs, t, temp):
    lst = os.path.join(tmp, 'list.txt')
    open(lst, 'w', encoding='utf-8').write(''.join("file '%s'\n" % s.replace("'", "'\\''") for s in segs))
    base = os.path.join(tmp, 'base.mp4')
    C.run(['-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', base])
    ins, fc, last = ['-i', base], [], '0:v'
    for i, o in enumerate(edl['overlays'], 1):
        png = os.path.join(root, 'titles', o['png'])
        if not os.path.exists(png):
            C.die(f"titles/{o['png']} がありません。先に python3 tools/make_titles.py を実行してください")
        a, b, f = float(o['start']), float(o['end']), float(o.get('fade', 0.25))
        ins += ['-loop', '1', '-t', str(t), '-i', png]
        fade = f"fade=t=in:st={a}:d={f}:alpha=1,fade=t=out:st={b - f}:d={f}:alpha=1," if f else ''
        fc.append(f"[{i}:v]format=rgba,{fade}setpts=PTS[o{i}];[{last}][o{i}]overlay=0:0:enable='between(t,{a},{b})'[v{i}]")
        last = f'v{i}'
    name = edl['out'] if not temp else edl['out'].replace('.mp4', '_仮入り.mp4')
    outp = os.path.join(root, name)
    mix = os.path.join(root, 'audio', 'mix.wav')
    a_in = ['-i', mix] if os.path.exists(mix) else ['-f', 'lavfi', '-t', str(t), '-i', 'anullsrc=r=48000:cl=stereo']
    vmap = ['-filter_complex', ';'.join(fc), '-map', f'[{last}]'] if fc else ['-map', '0:v']
    C.run(ins + a_in + vmap + ['-map', f'{len(edl["overlays"]) + 1}:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
                              '-pix_fmt', 'yuv420p', '-r', str(edl['fps']), '-c:a', 'aac', '-b:a', '256k', '-t', str(t),
                              '-movflags', '+faststart', outp])
    json.dump(temp, open(os.path.join(tmp, 'kari.json'), 'w', encoding='utf-8'), ensure_ascii=False)     # check.py が、仮で組んだカットを知るため
    print(f'{outp}  {C.dur(outp):.2f}秒  仮のカット: {" ".join(temp) or "なし"}  音: {"あり" if os.path.exists(mix) else "無音"}')


def main():
    root = C.project(sys.argv)
    edl = C.load_edl(root)
    tmp = os.path.join(root, '_tmp')
    os.makedirs(tmp, exist_ok=True)
    segs, temp, t = build_segs(edl, root, tmp)
    if '--final' in sys.argv and temp:
        C.die('仮のカットが残っている: ' + ' '.join(temp))
    compose(edl, root, tmp, segs, t, temp)


if __name__ == '__main__':
    main()
