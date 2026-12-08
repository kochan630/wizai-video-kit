# 各ツールが共通で使う小さな道具（作品フォルダの読み込み、ffmpeg の実行、音量の計測、書体さがし）。
# 単独では動かさない。build_film.py などから import される。
import array, json, math, os, shutil, subprocess, sys

try:
    from PIL import ImageFont
except ImportError:
    sys.exit('Pillow が入っていません。pip install Pillow を実行してから、もう一度お試しください。')

for _t in ('ffmpeg', 'ffprobe'):
    if not shutil.which(_t):
        sys.exit(f'{_t} が見つかりません。ffmpeg を入れてから、もう一度お試しください。')

FONTS = {
    'mincho': ['/System/Library/Fonts/ヒラギノ明朝 ProN.ttc', 'C:/Windows/Fonts/yumin.ttf',
               '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc', '/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc',
               '/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc'],
    'gothic': ['/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc', 'C:/Windows/Fonts/YuGothB.ttc', 'C:/Windows/Fonts/meiryo.ttc',
               '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
               '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc'],
}


def die(msg):
    sys.exit(msg)


def project(argv):
    """第1引数の作品フォルダを絶対パスで返す。無ければ日本語で止まる"""
    if len(argv) < 2 or argv[1].startswith('--'):
        die('使い方: python3 tools/<ツール名>.py projects/<作品名>')
    p = os.path.abspath(argv[1])
    if not os.path.isdir(p):
        die(f'作品フォルダが見つかりません: {argv[1]}')
    return p


def load_json(root, rel):
    p = os.path.join(root, rel)
    if not os.path.exists(p):
        die(f'{rel} が見つかりません: {p}')
    try:
        return json.load(open(p, encoding='utf-8-sig'))     # Windows のメモ帳が付ける BOM があっても読む
    except ValueError as e:
        die(f'{rel} の書き方が壊れています: {e}')


def load_edl(root):
    """edl.json を読み、size と fps の省略を既定値（1920x1080・24）で埋める"""
    edl = load_json(root, 'edl.json')
    cuts = edl.get('cuts') if isinstance(edl, dict) else None
    if not isinstance(cuts, list) or not cuts:
        die('edl.json に cuts（カットの並び）がありません')
    for c in cuts:
        if not isinstance(c, dict) or 'name' not in c or not isinstance(c.get('dur'), (int, float)):
            die(f'edl.json のカットには name と dur（秒の数字）が必要です: {c}')
        plain(c['name'], 'edl.json のカットの name')
    names = [c['name'] for c in cuts]
    if len(set(names)) != len(names):
        die('edl.json のカットの name が重なっています: ' + ' '.join(sorted({n for n in names if names.count(n) > 1})))
    edl.setdefault('size', [1920, 1080])
    edl.setdefault('fps', 24)
    edl.setdefault('overlays', [])
    if 'out' not in edl:
        die('edl.json に out（出力のファイル名）がありません')
    plain(edl['out'], 'edl.json の out')
    if not edl['out'].endswith('.mp4'):
        die('edl.json の out は .mp4 で終わる名前にしてください')
    for o in edl['overlays']:
        if not isinstance(o, dict) or 'png' not in o or not all(isinstance(o.get(k), (int, float)) for k in ('start', 'end')):
            die(f'edl.json の overlays には png と start・end（秒の数字）が必要です: {o}')
    return edl


def plain(name, what):
    """書き出す名前に、フォルダの区切りを入れさせない（作品フォルダの外へ書き出さないため）"""
    if not isinstance(name, str) or not name or name != os.path.basename(name) or '\\' in name or name.startswith('.'):
        die(f'{what} は、フォルダの区切り（/ や \\）を含まない名前にしてください: {name}')


def run(args):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y'] + args, capture_output=True, encoding='utf-8', errors='replace')
    if r.returncode:
        die('ffmpeg が失敗: ' + ' '.join(args[-6:]) + '\n' + r.stderr[-800:])


def dur(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, encoding='utf-8', errors='replace')
    return float(r.stdout.strip() or 0)


def vdur(path):
    """絵だけの長さ。生成した動画は、音のほうが絵より長いことがあるので、絵の長さはこちらで測る"""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', path],
                       capture_output=True, encoding='utf-8', errors='replace')
    try:
        return float(r.stdout.strip().split('\n')[0].strip(','))
    except ValueError:
        return dur(path)


def has_audio(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def loudness(path):
    """0.5秒ごとの音量(dB)の並び"""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                         capture_output=True).stdout
    x = array.array('h')
    x.frombytes(raw[:len(raw) // 2 * 2])
    out = []
    for k in range(0, len(x) - 3999, 4000):
        seg = x[k:k + 4000]
        out.append(20 * math.log10(max(1.0, math.sqrt(sum(v * v for v in seg) / len(seg))) / 32768))
    return out


def sound_marks(db):
    """ほぼ無音（-50dBより小さい）の秒（終わりの1秒は除く）と、前の0.5秒より18dB以上小さくなった秒"""
    quiet = [k / 2 for k, v in enumerate(db) if v < -50 and k / 2 < len(db) / 2 - 1.0]     # 終わりの1秒は、消えていく音なので数えない
    drops = [k / 2 for k in range(1, len(db)) if db[k] < db[k - 1] - 18]
    return quiet, drops


def _load(path, size):
    """ttc の中に W6 があればそれを、無ければ先頭の書体を使う"""
    first = None
    for i in range(12):
        try:
            f = ImageFont.truetype(path, size, index=i)
        except OSError:
            break
        first = first or f
        if 'w6' in ' '.join(f.getname()).lower():
            return f
    return first


def find_font(spec, size, required=True):
    """mincho / gothic は OS ごとの候補から最初に見つかったもの。それ以外は書体ファイルのパス"""
    paths = FONTS.get(spec) or [os.path.expanduser(spec)]
    for p in paths:
        f = os.path.exists(p) and _load(p, size)
        if f:
            return f
    if required:
        die('font に書体ファイルのパスを書いてください（この PC では "%s" の書体が見つかりません）' % spec)
    return None
