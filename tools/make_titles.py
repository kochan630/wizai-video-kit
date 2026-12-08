# 本編に重ねる文字を、本物の書体で透明な PNG（画面と同じ大きさ）にする。
# 使い方: python3 tools/make_titles.py projects/<作品名>   （titles/<name>.png に書き出す）
# titles.json: [{"name": "t1", "text": "出す文字", "font": "mincho|gothic|書体ファイルのパス", "size": 104, "x": 960, "y": 975,
#                "color": "#FFFAF0", "spacing": 14, "shadow": {"radius": 14, "color": "#281608", "strength": 1.6}}]
#   x,y=文字の中心 / spacing=字間(px) / shadow=ぼかした影や光（省略できる）
#   画面の大きさは edl.json の size（省略時 1920x1080）。文字の位置は、カットの絵を見てから合わせる。
import os, re, sys

from PIL import Image, ImageDraw, ImageFilter

import _common as C


def rgb(code):
    h = code.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if not re.fullmatch(r'[0-9A-Fa-f]{6}', h):
        C.die(f'titles.json の色は #FFFAF0 のように書いてください: {code}')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def spaced(text, font, gap, fill, pad=60):
    """字間を空けた1行を、透明の絵にして返す"""
    ws = [font.getlength(c) for c in text]
    a, d = font.getmetrics()
    im = Image.new('RGBA', (int(sum(ws) + gap * (len(text) - 1)) + pad * 2, a + d + pad * 2), (0, 0, 0, 0))
    x, dr = pad, ImageDraw.Draw(im)
    for c, w in zip(text, ws):
        dr.text((x, pad), c, font=font, fill=fill)
        x += w + gap
    return im


def glow(layer, radius, color, strength=1.0):
    """文字の下に、ぼかした影や光を敷く"""
    pad = int(radius * 3)                      # ぼかしが端で切れて四角く見えないように、先に余白を足す
    big = Image.new('RGBA', (layer.width + pad * 2, layer.height + pad * 2), (0, 0, 0, 0))
    big.alpha_composite(layer, (pad, pad))
    a = big.getchannel('A').filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * strength)))
    g = Image.new('RGBA', big.size, color + (0,))
    g.putalpha(a)
    return Image.alpha_composite(g, big)


def place(layer, cx, cy, size):
    im = Image.new('RGBA', tuple(size), (0, 0, 0, 0))
    im.alpha_composite(layer, (int(cx - layer.width // 2), int(cy - layer.height // 2)))
    return im


def one(t, size, out):
    for k in ('name', 'text', 'x', 'y'):
        if k not in t:
            C.die(f'titles.json の項目に {k} がありません: {t}')
    C.plain(t['name'], 'titles.json の name')
    font = C.find_font(t.get('font', 'mincho'), t.get('size', 100))
    layer = spaced(t['text'], font, t.get('spacing', 0), rgb(t.get('color', '#FFFFFF')) + (255,))
    s = t.get('shadow')
    if s:
        layer = glow(layer, s.get('radius', 12), rgb(s.get('color', '#000000')), s.get('strength', 1.0))
    p = os.path.join(out, t['name'] + '.png')
    place(layer, t['x'], t['y'], size).save(p)
    return p


def main():
    root = C.project(sys.argv)
    items = C.load_json(root, 'titles.json')
    if not isinstance(items, list):
        C.die('titles.json は [ ] で囲んだ一覧にしてください')
    size = C.load_edl(root)['size']
    out = os.path.join(root, 'titles')
    os.makedirs(out, exist_ok=True)
    for t in items:
        print(one(t, size, out))


if __name__ == '__main__':
    main()
