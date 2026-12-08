"""枠タブ・グラフタブの内容を画像（Canvas）に描く。

html2canvas 等の画面キャプチャは文字のグラデーション（レートの虹色）や iOS Safari で
崩れやすいため、枠タブと同じレイアウトを Canvas に直接描画する。
色は index.html / main.py の Tailwind クラスと同じ値を使っている。
"""
import asyncio

from pyscript import document, window

SCORE_GROW_MAX = 1.4  # スコアの文字をクリアランクより大きくする上限（main.py と同じ）
SCORE_SQUEEZE = 0.9  # スコアの文字の横幅の倍率（高さはそのまま、横だけ細くする。parts.py と同じ）
W = 400          # 論理幅。SCALE 倍して出力する
SCALE = 3
PAD = 10
COLS = 5
GAP = 4
HEADER_H = 64
FOOTER_H = 22

BG = "#080b11"
HEADER_BG = "#121824"
BOX_BG = "#0f172a"

# 難易度: (ジャケットの枠線, 札の背景, 札の文字)
DIFF_COLORS = {
    "BAS": ("#34d399", "#10b981", "#ffffff"),
    "ADV": ("#fbbf24", "#f59e0b", "#ffffff"),
    "EXP": ("#ef4444", "#ef4444", "#ffffff"),
    "MAS": ("#d946ef", "#c026d3", "#ffffff"),
    "LUN": ("#f1f5f9", "#e2e8f0", "#0f172a"),
}
RANK_COLORS = {"SSS+": "#4ade80", "SSS": "#fcd34d", "SS": "#c084fc", "S": "#22d3ee", "AAA": "#34d399", "-": "#64748b"}
MEDAL_SIZE = 2.3  # ランプのメダル画像の幅（ランプの文字サイズに対する倍率。画面の parts.lamp_badge と同じ）
MEDAL_ASPECT = 108 / 96  # メダル画像の 高さ/幅
NEW_BG, NEW_FG = ("#ec4899", "#fb923c"), "#ffffff"  # NEW 札の左→右のグラデーションと文字（画面の page_frames.NEW_STYLE と同じ）
NEW_FS = 0.75 * 1.6  # NEW 札の文字サイズ（画面の page_frames.NEW_FS と同じ）
MEDAL_OVERLAP = 0.15  # 2つ目以降のメダルを重ねる割合（画面の parts.MEDAL_OVERLAP と同じ）

# レートの色区分ごとのグラデーション: (向き, [(位置, 色)])。位置は数字の上端0〜下端1
TIER_GRADIENTS = {
    "aqua": ("v", [(0, "#bff4ff"), (1, "#38c8f0")]),
    "green": ("v", [(0, "#c6f8a8"), (1, "#3fc45a")]),
    "orange": ("v", [(0, "#ffe0a8"), (1, "#ff8a1f")]),
    "red": ("v", [(0, "#ffb3b3"), (1, "#f0323c")]),
    "purple": ("v", [(0, "#ecc8ff"), (1, "#a64cf0")]),
    "bronze": ("v", [(0, "#ffd9b0"), (0.55, "#c57a3e"), (1, "#8a4f22")]),
    "silver": ("v", [(0, "#ffffff"), (0.55, "#b8c2cc"), (1, "#7d8894")]),
    "gold": ("v", [(0, "#fff8c4"), (0.55, "#f2c230"), (1, "#b8860b")]),
    "platinum": ("v", [(0, "#ffffff"), (0.45, "#dfe7f5"), (0.7, "#b9c6e0"), (1, "#f3e6ff")]),
    "rainbow": ("v", [(0, "#d4ec5c"), (0.18, "#f4f09a"), (0.42, "#78d8f0"), (0.6, "#7c82f2"),
                      (0.8, "#a850e2"), (1, "#ea8ad2")]),
    "rainbow-kiwami": ("v", [(0, "#4aa8ff"), (0.18, "#9fe0ff"), (0.36, "#d8f59a"), (0.52, "#fff07a"),
                             (0.7, "#ffc0a0"), (0.88, "#ff9ac0"), (1, "#ffd08a")]),
    "rainbow-shin": ("d", [(0, "#b46cff"), (0.16, "#ff8ad6"), (0.3, "#8ff0ff"), (0.44, "#fff3a0"),
                           (0.52, "#ffffff"), (0.64, "#c78bff"), (0.78, "#ff9ad0"), (0.9, "#8fe6ff"),
                           (1, "#f4f0ff")]),
}

MONO = "ui-monospace, SFMono-Regular, Menlo, monospace"
SANS = "-apple-system, 'Hiragino Sans', 'Noto Sans JP', sans-serif"


def font(weight, size, family=SANS):
    return f"{weight} {size:.2f}px {family}"


def round_rect(ctx, x, y, w, h, r):
    ctx.beginPath()
    ctx.moveTo(x + r, y)
    ctx.arcTo(x + w, y, x + w, y + h, r)
    ctx.arcTo(x + w, y + h, x, y + h, r)
    ctx.arcTo(x, y + h, x, y, r)
    ctx.arcTo(x, y, x + w, y, r)
    ctx.closePath()


def fit_text(ctx, text, max_w):
    """幅に収まらなければ末尾を「…」にする"""
    if ctx.measureText(text).width <= max_w:
        return text
    while text and ctx.measureText(text + "…").width > max_w:
        text = text[:-1]
    return text + "…"


def badge(ctx, x, y, text, size, bg, fg):
    """角丸の札（難易度・定数）"""
    ctx.font = font(900, size)
    w = ctx.measureText(text).width + size * 0.6
    h = size * 1.3
    ctx.fillStyle = bg
    round_rect(ctx, x, y, w, h, size * 0.25)
    ctx.fill()
    ctx.fillStyle = fg
    ctx.textBaseline = "middle"
    ctx.fillText(text, x + size * 0.3, y + h / 2 + size * 0.05)
    ctx.textBaseline = "alphabetic"


async def load_image(url):
    if not url:
        return None
    img = window.Image.new()
    if url.startswith("data:"):
        # 手動追加の曲のジャケット（端末内の画像）はそのまま使える
        img.src = url
    else:
        img.crossOrigin = "anonymous"
        # 画面表示用に CORS なしで読み込んだキャッシュを避けるため、URL を変えて取り直す
        img.src = url + "?cors=1"
    try:
        await img.decode()
        return img
    except Exception:
        return None


def draw_rating(ctx, text, tier, x, baseline, size):
    ctx.font = font(900, size, MONO)
    width = ctx.measureText(text).width
    top = baseline - size * 0.74
    kind, stops = TIER_GRADIENTS.get(tier, TIER_GRADIENTS["silver"])
    if kind == "v":
        grad = ctx.createLinearGradient(0, top, 0, baseline)
    else:
        grad = ctx.createLinearGradient(x, top, x + width, baseline)
    for pos, color in stops:
        grad.addColorStop(pos, color)
    ctx.fillStyle = grad
    ctx.fillText(text, x, baseline)


async def render(cards, header, footer):
    """
    cards:  [{"no", "title", "diff", "const", "value", "score", "rank", "medals"(ランプのメダル画像のURL),
              "stars"(None|int), "jacket"}]  （stars が None でなければ P枠の表示）
    header: {"rating", "tier", "stats": [(表示名, 件数表記, 値, 強調するか)]}
    footer: 画像下部の文字
    戻り値: 描画済みの canvas
    """
    rows = max(1, -(-len(cards) // COLS))
    cell_w = (W - PAD * 2 - GAP * (COLS - 1)) / COLS
    f = cell_w * 0.08
    info_w = f * 3.7
    jacket = cell_w - info_w - 2
    title_h = f * 1.8
    cell_h = jacket + title_h + 6
    height = HEADER_H + PAD + rows * cell_h + FOOTER_H

    canvas, ctx = new_canvas(height)

    images = await asyncio.gather(*(load_image(c["jacket"]) for c in cards))
    medal_urls = sorted({url for c in cards for url in c["medals"]})
    medals = dict(zip(medal_urls, await asyncio.gather(*(load_image(url) for url in medal_urls))))

    draw_header(ctx, header)


    # 黒帯の文字。スコアは、最も幅を取るカードでもクリアランクとぎりぎり重ならない大きさまで広げる
    bar_fs = min(jacket / 9.6, f * 1.2)
    score_fs = bar_fs
    ratios = []
    for c in cards:
        if c["stars"] is None and c["score"]:
            ctx.font = font(700, bar_fs, MONO)
            ctx.letterSpacing = f"{-0.04 * bar_fs:.2f}px"
            score_w = ctx.measureText(f"{c['score']:,}").width
            ctx.font = font(900, bar_fs)
            ctx.letterSpacing = f"{-0.03 * bar_fs:.2f}px"
            rank_w = ctx.measureText(c["rank"]).width
            ratios.append((jacket - 3 - rank_w - bar_fs * 0.15) / score_w)
    ctx.letterSpacing = "0px"
    if ratios:
        score_fs = bar_fs * min(max(min(ratios) * 0.98, 1.0), SCORE_GROW_MAX)
    bar_h = score_fs * 1.4

    # 曲のカード
    for i, (c, img) in enumerate(zip(cards, images)):
        x = PAD + (i % COLS) * (cell_w + GAP)
        y = HEADER_H + PAD + (i // COLS) * cell_h
        ring, badge_bg, badge_fg = DIFF_COLORS[c["diff"]]
        jx = x + cell_w - jacket

        # 左の列：順位・定数・単曲値
        ctx.fillStyle = "#e2e8f0"
        ctx.font = font(900, f * 1.05, MONO)
        ctx.fillText(f"#{c['no']}", x, y + f * 1.1)
        ctx.fillStyle = "#94a3b8"
        ctx.font = font(500, f * 0.7)
        ctx.fillText("CONST", x, y + jacket * 0.47)
        badge(ctx, x, y + jacket * 0.5, f"{c['const']:.1f}", f, badge_bg, badge_fg)
        ctx.fillStyle = "#94a3b8"
        ctx.font = font(500, f * 0.7)
        ctx.fillText("P-RATE" if c["stars"] is not None else "RATING", x, y + jacket * 0.84)
        ctx.fillStyle = "#ffffff"
        ctx.font = font(700, f, MONO)
        ctx.fillText(c["value"], x, y + jacket - 1)

        # ジャケット
        ctx.save()
        round_rect(ctx, jx, y, jacket, jacket, 2)
        ctx.clip()
        ctx.fillStyle = "#1e293b"
        ctx.fillRect(jx, y, jacket, jacket)
        if img is not None:
            ctx.drawImage(img, jx, y, jacket, jacket)

        # 左上：難易度、黒帯のすぐ上の右（クリアランクの上）：ランプのメダル（黒帯と接しないよう少し浮かせる）
        badge(ctx, jx, y, c["diff"], f * 0.75, badge_bg, badge_fg)
        if c.get("new"):
            # 右上：NEW
            size = f * NEW_FS
            ctx.font = font(900, size)
            nw = ctx.measureText("NEW").width + size * 0.6
            nx = jx + jacket - nw
            grad = ctx.createLinearGradient(nx, 0, nx + nw, 0)
            grad.addColorStop(0, NEW_BG[0])
            grad.addColorStop(1, NEW_BG[1])
            badge(ctx, nx, y, "NEW", size, grad, NEW_FG)
        mw = max(6.0, bar_fs * 0.9) * MEDAL_SIZE  # 画面の parts.lamp_fs と同じ最小サイズ
        mh = mw * MEDAL_ASPECT
        step = mw * (1 - MEDAL_OVERLAP)
        mx = jx + jacket - mw - step * (len(c["medals"]) - 1)
        for url in c["medals"]:
            if medals.get(url) is not None:
                ctx.drawImage(medals[url], mx, y + jacket - bar_h - mh - 1.5, mw, mh)
            mx += step

        # 下部の黒帯：スコア（P枠は★）を左、クリアランクを右に寄せる
        ctx.fillStyle = "#000000"
        ctx.fillRect(jx, y + jacket - bar_h, jacket, bar_h)
        by = y + jacket - bar_h * 0.28
        if c["stars"] is not None:
            ctx.font = font(700, bar_fs)
            text = "★" * min(c["stars"], 5)
            ctx.fillStyle = "#fde047"
            ctx.fillText(text, jx + 1.5, by)
            if c["stars"] == 6:
                ctx.fillStyle = "#ffffff"
                ctx.fillText(" 虹", jx + 1.5 + ctx.measureText(text).width, by)
        elif c["score"]:
            # 字間は画面表示（main.py の Tailwind クラス）と同じだけ詰める
            ctx.font = font(700, score_fs, MONO)
            ctx.letterSpacing = f"{-0.04 * score_fs:.2f}px"
            ctx.fillStyle = "#f1f5f9"
            ctx.save()
            ctx.translate(jx + 1.5, by)
            ctx.scale(SCORE_SQUEEZE, 1)
            ctx.fillText(f"{c['score']:,}", 0, 0)
            ctx.restore()
            ctx.font = font(900, bar_fs)
            ctx.letterSpacing = f"{-0.03 * bar_fs:.2f}px"
            ctx.fillStyle = RANK_COLORS.get(c["rank"], "#64748b")
            ctx.textAlign = "right"
            ctx.fillText(c["rank"], jx + jacket - 1.5, by)
            ctx.textAlign = "left"
            ctx.letterSpacing = "0px"
        ctx.restore()

        round_rect(ctx, jx, y, jacket, jacket, 2)
        ctx.strokeStyle = ring
        ctx.lineWidth = 0.8
        ctx.stroke()

        # 曲名
        ctx.fillStyle = "#e2e8f0"
        ctx.font = font(500, f * 1.15)
        ctx.fillText(fit_text(ctx, c["title"], jacket), jx, y + jacket + f * 1.45)

    draw_footer(ctx, footer, height)
    return canvas


def new_canvas(height):
    """背景を塗った canvas と、論理座標（幅 W）で描ける context"""
    canvas = document.createElement("canvas")
    canvas.width = int(W * SCALE)
    canvas.height = int(height * SCALE)
    ctx = canvas.getContext("2d")
    ctx.scale(SCALE, SCALE)
    ctx.fillStyle = BG
    ctx.fillRect(0, 0, W, height)
    return canvas, ctx


def draw_header(ctx, header):
    """上部のレートと各枠の値（画面のヘッダーと同じ並び）"""
    ctx.fillStyle = HEADER_BG
    ctx.fillRect(0, 0, W, HEADER_H)
    ctx.fillStyle = "#1e293b"
    ctx.fillRect(0, HEADER_H - 1, W, 1)

    ctx.fillStyle = "#94a3b8"
    ctx.font = font(700, 9)
    ctx.fillText("RATING", PAD + 2, 18)
    draw_rating(ctx, header["rating"], header["tier"], PAD, 50, 34)

    box_w, box_h, box_gap = 74, 36, 5
    bx = W - PAD - box_w * 3 - box_gap * 2
    for label, count, value, current in header["stats"]:
        round_rect(ctx, bx, 16, box_w, box_h, 6)
        ctx.fillStyle = BOX_BG
        ctx.fill()
        if current:
            ctx.strokeStyle = "#94a3b8"
            ctx.lineWidth = 1
            ctx.stroke()
        ctx.textAlign = "center"
        ctx.fillStyle = "#94a3b8"
        ctx.font = font(500, 9)
        ctx.fillText(f"{label} {count}", bx + box_w / 2, 30)
        # 値は白で、見出しより一回り大きく太く
        ctx.fillStyle = "#ffffff"
        ctx.font = font(800, 13, MONO)
        ctx.fillText(value, bx + box_w / 2, 46)
        ctx.textAlign = "left"
        bx += box_w + box_gap


def draw_footer(ctx, footer, height):
    ctx.fillStyle = "#64748b"
    ctx.font = font(500, 8)
    ctx.textAlign = "right"
    ctx.fillText(footer, W - PAD, height - 8)
    ctx.textAlign = "left"


async def render_chart(svg, svg_w, svg_h, header, title, summary, footer):
    """
    グラフタブの画像。svg: 画面のグラフの SVG 文字列（viewBox は 0 0 svg_w svg_h）
    title: 見出し（「レートの推移（日）」など）、summary: その下の期間と増減の文字
    """
    title_h = 34
    chart_w = W - PAD * 2
    chart_h = chart_w * svg_h / svg_w
    height = HEADER_H + title_h + chart_h + PAD * 2 + FOOTER_H
    canvas, ctx = new_canvas(height)
    draw_header(ctx, header)

    y = HEADER_H + PAD
    ctx.fillStyle = "#e2e8f0"
    ctx.font = font(700, 12)
    ctx.fillText(title, PAD + 2, y + 10)
    ctx.fillStyle = "#94a3b8"
    ctx.font = font(500, 9)
    ctx.fillText(fit_text(ctx, summary, chart_w - 4), PAD + 2, y + 25)
    y += title_h

    # 画面と同じカード風の背景の上に、SVG を画像として載せる（解像度を保つため SCALE 倍で描かせる）
    round_rect(ctx, PAD, y, chart_w, chart_h + PAD, 10)
    ctx.fillStyle = HEADER_BG
    ctx.fill()
    sized = svg.replace("<svg ", f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w * SCALE}" '
                                 f'height="{svg_h * SCALE}" ', 1)
    img = await load_image("data:image/svg+xml;charset=utf-8," + window.encodeURIComponent(sized))
    if img is None:
        raise RuntimeError("グラフを読み込めませんでした")
    ctx.drawImage(img, PAD, y + PAD / 2, chart_w, chart_h)

    draw_footer(ctx, footer, height)
    return canvas
