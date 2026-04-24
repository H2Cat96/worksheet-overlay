#!/usr/bin/env python3
"""
worksheet_overlay.py  —  三步流程：detect / erase / export

用法：
  python3 worksheet_overlay.py detect <image_path>
  python3 worksheet_overlay.py erase  <image_path>
  python3 worksheet_overlay.py export <image_path>
"""

import sys, json, base64, subprocess
from pathlib import Path

def _importable(module: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(module) is not None

def ensure_deps(cmd: str = "all"):
    """按需安装依赖，detect 才需要 paddle；export 只需 PIL/pptx"""
    if cmd == "detect":
        deps = [
            ("paddle",    "paddlepaddle"),
            ("paddleocr", "paddleocr"),
            ("PIL",       "pillow"),
        ]
    elif cmd == "erase":
        deps = [
            ("PIL",      "pillow"),
            ("requests", "requests"),
        ]
    else:  # export
        deps = [
            ("PIL",  "pillow"),
            ("pptx", "python-pptx"),
        ]
    missing = [pkg for mod, pkg in deps if not _importable(mod)]
    if missing:
        print(f"[setup] 安装依赖: {' '.join(missing)}")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--break-system-packages", "--quiet"] + missing
        )
        print("[setup] 依赖安装完成 ✓")

from PIL import Image, ImageDraw

# ── ① 配置：图像编辑 API ────────────────────────────────────────
# 请在此处填写您自己的 API 配置
ERASE_API_URL   = "https://your-api-endpoint/v1/images/edits"
ERASE_API_KEY   = "FILL_IN"   # 格式示例: "appId:apiKey"
ERASE_API_MODEL = "gpt-image-2"
ERASE_PROMPT    = (
    "This is a children's educational worksheet. "
    "Remove ALL Chinese and pinyin text, page numbers, and labels from the image. "
    "Preserve every illustration, animal drawing, plant image, speech bubble outline, "
    "label box outline, decorative border, and background color exactly as they are. "
    "Leave the speech bubbles and label boxes completely empty (white interior). "
    "Do not add, move, or alter any non-text element."
)

# ── ② 字体目录配置 ───────────────────────────────────────────────
import os
# macOS 用户字体目录；Windows 可改为 Path(r"C:\Windows\Fonts")
_USER_FONTS = Path(os.path.expanduser("~/Library/Fonts"))

def _uf(filename: str, idx: int = 0, display: str = "") -> tuple:
    """构造用户字体目录下的候选元组"""
    return (str(_USER_FONTS / filename), idx, display or Path(filename).stem)

# ── 路径推导 ─────────────────────────────────────────────────────
def paths(image_path: str):
    src  = Path(image_path).expanduser().resolve()
    stem = src.parent / src.stem
    return {
        "src":   src,
        "ocr":   Path(str(stem) + "_ocr.json"),
        "mask":  Path(str(stem) + "_mask.png"),
        "blank": Path(str(stem) + "_blank.png"),
        "svg":   Path(str(stem) + "_output.svg"),
        "pptx":  Path(str(stem) + "_output.pptx"),
    }

# ════════════════════════════════════════════════════════════
# STEP 1 — detect
# ════════════════════════════════════════════════════════════
def cmd_detect(image_path: str):
    from paddleocr import PaddleOCR
    p = paths(image_path)

    print(f"[detect] 读取图片: {p['src']}")
    ocr = PaddleOCR(use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False)
    result = ocr.predict(str(p["src"]))

    blocks = []
    for res in result:
        polys  = res.get("dt_polys",  res.get("boxes",  []))
        texts  = res.get("rec_texts", res.get("texts",  []))
        scores = res.get("rec_scores",res.get("scores", []))
        for poly, text, score in zip(polys, texts, scores):
            poly = [list(map(float, pt)) for pt in poly]
            blocks.append({"text": text, "bbox": poly, "score": float(score)})

    p["ocr"].write_text(json.dumps(blocks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[detect] 共检测到 {len(blocks)} 个文字块 → {p['ocr']}")

    low = [b for b in blocks if b["score"] < 0.8]
    if low:
        print(f"[detect] ⚠️  低置信度({len(low)}条):")
        for b in low:
            print(f"    '{b['text']}'  score={b['score']:.2f}  bbox={b['bbox'][0]}")

# ════════════════════════════════════════════════════════════
# STEP 2 — erase（调用图像编辑 API）
# ════════════════════════════════════════════════════════════
def cmd_erase(image_path: str):
    import requests
    p = paths(image_path)

    if not p["ocr"].exists():
        sys.exit(f"[erase] 未找到 OCR 结果，请先运行 detect: {p['ocr']}")

    blocks = json.loads(p["ocr"].read_text(encoding="utf-8"))
    img    = Image.open(p["src"]).convert("RGBA")
    W, H   = img.size

    # ── 生成 mask（文字区域白色，背景黑色） ──────────────────
    mask = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(mask)
    PAD  = 6
    for b in blocks:
        xs = [pt[0] for pt in b["bbox"]]
        ys = [pt[1] for pt in b["bbox"]]
        draw.rectangle([
            max(0, min(xs)-PAD), max(0, min(ys)-PAD),
            min(W, max(xs)+PAD), min(H, max(ys)+PAD)
        ], fill=255)

    mask_rgba = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mask_rgba.putalpha(mask)
    mask_rgba.save(str(p["mask"]))
    print(f"[erase] mask 已保存 → {p['mask']}")

    if ERASE_API_KEY == "FILL_IN":
        print("[erase] ⚠️  API Key 未配置，跳过网络请求。")
        print("        请在脚本顶部填写 ERASE_API_URL / ERASE_API_KEY / ERASE_API_MODEL。")
        return

    import io
    print(f"[erase] 调用 API: {ERASE_API_URL}")

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    buf.seek(0)

    resp = requests.post(
        ERASE_API_URL,
        headers={"api-key": ERASE_API_KEY},
        files={"image": ("image.png", buf, "image/png")},
        data={
            "model":  ERASE_API_MODEL,
            "prompt": ERASE_PROMPT,
        },
        timeout=600,
    )

    if not resp.ok:
        sys.exit(f"[erase] API 错误 {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    item = data["data"][0]
    if "url" in item:
        import urllib.request
        urllib.request.urlretrieve(item["url"], str(p["blank"]))
    elif "b64_json" in item:
        p["blank"].write_bytes(base64.b64decode(item["b64_json"]))
    else:
        sys.exit(f"[erase] 未知 API 返回格式: {list(item.keys())}")

    print(f"[erase] 干净底图已保存 → {p['blank']}")

# ════════════════════════════════════════════════════════════
# 字体工具
# ════════════════════════════════════════════════════════════

# 按字体类别组织的候选列表。
# - _uf(...) 从用户字体目录（~/Library/Fonts）查找，不存在会自动跳过。
# - 系统字体用绝对路径，macOS 通用。
# - 如需添加自定义字体，在对应类别开头插入 _uf("字体文件名.ttf") 即可。
_FONT_CANDIDATES = {
    'hei': [  # 黑体 / Gothic
        _uf("方正兰亭黑Pro_GB18030_Bold.otf",      display="FZLanTingHei-Bold"),
        _uf("方正兰亭黑Pro_GB18030_DemiBold.otf",  display="FZLanTingHei-DemiBold"),
        _uf("方正兰亭黑Pro_GB18030_ExtraLight.otf",display="FZLanTingHei-Light"),
        _uf("方正兰亭黑简体.TTF",                   display="FZLanTingHei"),
        _uf("华康黑体W7.TTF",                       display="HuaKangHei"),
        ("/System/Library/Fonts/Lantinghei.ttc",    0, "Lantinghei"),
        ("/System/Library/Fonts/STHeiti Medium.ttc",0, "STHeiti-Medium"),
        ("/System/Library/Fonts/STHeiti Light.ttc", 0, "STHeiti-Light"),
        ("/System/Library/Fonts/Hiragino Sans GB.ttc",0,"HiraginoSansGB"),
    ],
    'song': [  # 宋体 / Serif
        _uf("AdobeSongStd-Light.otf",  display="AdobeSongStd"),
        _uf("STSONG.TTF",              display="STSong"),
        _uf("HYZhongSongJ.ttf",        display="HYZhongSong"),
        _uf("汉仪大宋简.TTF",           display="HYDaSong"),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0, "Songti SC"),
    ],
    'kai': [  # 楷体
        _uf("AdobeKaitiStd-Regular.otf", display="AdobeKaitiStd"),
        _uf("STKAITI.TTF",               display="STKaiti"),
        _uf("FZKTJW.TTF",                display="FZKaiti"),
        _uf("simkai.ttf",                display="SimKai"),
        _uf("kaiu.ttf",                  display="KaiU"),
        ("/System/Library/Fonts/Supplemental/Kaiti.ttc", 0, "Kaiti SC"),
    ],
    'fangsong': [  # 仿宋
        _uf("AdobeFangsongStd-Regular.otf", display="AdobeFangsong"),
        _uf("STFANGSO.TTF",                 display="STFangsong"),
        _uf("FZFSFW.TTF",                   display="FZFangsong"),
        _uf("simfang.ttf",                  display="SimFang"),
    ],
    'yuan': [  # 圆体 / Rounded
        _uf("DFFangYuanGB-W7.otf",   display="DFFangYuan"),
        _uf("方正兰亭圆简体.TTF",     display="FZLanTingYuan"),
        _uf("方正准圆_GBK.TTF",      display="FZZhunYuan"),
        _uf("zhunyuanfanti.TTF",     display="ZhunYuanFanTi"),
        _uf("xiyuanjian.TTF",        display="XiYuanJian"),
    ],
}


def detect_font_category(image_path: str, blocks: list) -> str:
    """
    从原图文字区域分析笔画特征，自动推断字体类别。

    原理：
    - 行扫描连续黑像素 → h_runs（反映水平笔画长度 & 竖笔宽度）
    - 列扫描连续黑像素 → v_runs（反映垂直笔画长度 & 横笔高度）
    - CV（变异系数）低 → 笔画均匀 → 黑体或圆体
      └ 边缘柔和度高（圆润端点 → 更多灰度过渡像素）→ 圆体，否则 → 黑体
    - 列短游程（1-2px）占比高 → 横笔极细 → 宋体
    - 整体笔画细 → 仿宋
    - 其余 → 楷体

    返回: 'hei' | 'yuan' | 'song' | 'kai' | 'fangsong'
    """
    from PIL import Image
    import statistics

    img = Image.open(image_path).convert('L')
    W, H = img.size

    # 取置信度 ≥ 0.8、字号最大的块作为分析样本
    samples = sorted(
        [b for b in blocks if b['score'] >= 0.8],
        key=lambda b: (max(p[1] for p in b['bbox']) - min(p[1] for p in b['bbox'])),
        reverse=True
    )[:6]

    if not samples:
        print("[font-detect] 无足够样本，默认黑体")
        return 'hei'

    h_runs  = []  # 行扫描游程长度
    v_runs  = []  # 列扫描游程长度
    gray_px = 0   # 边缘灰度像素（thresh*0.5 ~ thresh），圆体端点圆润故更多
    dark_px = 0   # 明确墨迹像素（< thresh*0.5）

    for block in samples:
        xs = [p[0] for p in block['bbox']]
        ys = [p[1] for p in block['bbox']]
        x1 = max(0, int(min(xs)) - 2)
        y1 = max(0, int(min(ys)) - 2)
        x2 = min(W, int(max(xs)) + 2)
        y2 = min(H, int(max(ys)) + 2)
        crop = img.crop((x1, y1, x2, y2))
        cw, ch = crop.size
        if cw < 8 or ch < 8:
            continue

        pixels = list(crop.getdata())
        thresh = sum(pixels) / len(pixels)

        # 统计灰度柔和度（圆体笔画端点圆润 → 灰度过渡像素占比更高）
        for pv in pixels:
            if pv < thresh * 0.5:
                dark_px += 1
            elif pv < thresh:
                gray_px += 1

        for y in range(ch):
            run = 0
            for x in range(cw):
                if pixels[y * cw + x] < thresh:
                    run += 1
                else:
                    if run > 1:
                        h_runs.append(run)
                    run = 0
            if run > 1:
                h_runs.append(run)

        for x in range(cw):
            run = 0
            for y in range(ch):
                if pixels[y * cw + x] < thresh:
                    run += 1
                else:
                    if run > 1:
                        v_runs.append(run)
                    run = 0
            if run > 1:
                v_runs.append(run)

    if not h_runs or not v_runs:
        return 'hei'

    all_runs = h_runs + v_runs
    mean_all = statistics.mean(all_runs)
    stdev_all = statistics.stdev(all_runs) if len(all_runs) > 1 else 0
    cv = stdev_all / (mean_all + 1e-6)
    v_short_ratio = sum(1 for r in v_runs if r <= 2) / len(v_runs)
    softness = gray_px / (dark_px + 1e-6)

    print(f"[font-detect] CV={cv:.2f}  均值={mean_all:.1f}px  列短游程={v_short_ratio:.2f}  柔和度={softness:.2f}")

    if cv < 0.55:
        category = 'yuan' if softness > 0.38 else 'hei'
    elif v_short_ratio > 0.30:
        category = 'song'
    elif mean_all < 4.0:
        category = 'fangsong'
    else:
        category = 'kai'

    label = {'hei': '黑体', 'yuan': '圆体', 'song': '宋体', 'kai': '楷体', 'fangsong': '仿宋'}[category]
    print(f"[font-detect] 推断字体类别: {category}（{label}）")
    return category


def find_local_font(category: str = 'hei', prefer_bold: bool = False):
    """返回 (pil_font_path, ttc_index, name_for_svg)"""
    from PIL import ImageFont
    cands = list(_FONT_CANDIDATES.get(category, _FONT_CANDIDATES['hei']))
    # 黑体且偏好加粗：将 Bold/DemiBold 变体提至最前
    if prefer_bold and category == 'hei':
        bold = [c for c in cands if 'Bold' in c[2] or 'DemiBold' in c[2]]
        rest  = [c for c in cands if c not in bold]
        cands = bold + rest
    for path, idx, svg_name in cands:
        try:
            ImageFont.truetype(path, 20, index=idx)
            return path, idx, svg_name
        except Exception:
            continue
    # 跨类回退
    for fallback_cat in _FONT_CANDIDATES:
        if fallback_cat == category:
            continue
        for path, idx, svg_name in _FONT_CANDIDATES[fallback_cat]:
            try:
                ImageFont.truetype(path, 20, index=idx)
                return path, idx, svg_name
            except Exception:
                continue
    return None, 0, "STHeiti, 'Microsoft YaHei', sans-serif"


def classify_blocks(blocks):
    """
    将 OCR 块按视觉区域分组，同组使用统一字号。
    策略：按 bbox 高度聚类（k-means 简化版：排序后合并相近值）。
    返回 blocks，每个 block 多了 'norm_fsize' 字段。
    """
    import statistics
    if not blocks:
        return blocks

    for b in blocks:
        ys = [pt[1] for pt in b["bbox"]]
        b["_bh"] = max(ys) - min(ys)

    raw_sizes = [b["_bh"] for b in blocks]
    sorted_sizes = sorted(set(raw_sizes))
    groups = []
    cur_group = [sorted_sizes[0]]
    for s in sorted_sizes[1:]:
        if s - cur_group[-1] <= 5:
            cur_group.append(s)
        else:
            groups.append(cur_group)
            cur_group = [s]
    groups.append(cur_group)

    group_median = {}
    for g in groups:
        med = statistics.median(g)
        for v in g:
            group_median[v] = med

    for b in blocks:
        norm_h = group_median[b["_bh"]]
        b["norm_fsize"] = max(8, int(norm_h * 0.82))

    return blocks

# ════════════════════════════════════════════════════════════
# STEP 3 — export（SVG + PPTX）
# ════════════════════════════════════════════════════════════
def cmd_export(image_path: str):
    p = paths(image_path)

    bg_path = p["blank"] if p["blank"].exists() else p["src"]
    print(f"[export] 底图: {bg_path}")

    if not p["ocr"].exists():
        sys.exit(f"[export] 未找到 OCR 结果: {p['ocr']}")

    blocks = json.loads(p["ocr"].read_text(encoding="utf-8"))
    img    = Image.open(bg_path).convert("RGB")
    W, H   = img.size

    # ── 字体选择（自动匹配原图字体风格）────────────────────
    font_category = detect_font_category(str(p["src"]), blocks)
    font_path, font_idx, svg_font_name = find_local_font(category=font_category, prefer_bold=False)
    font_path_bold, _, svg_font_bold   = find_local_font(category=font_category, prefer_bold=True)
    print(f"[export] 字体类别={font_category}  字体={svg_font_name}  (加粗: {svg_font_bold})")

    FONT_STACK = f"'{svg_font_name}', 'STHeiti Medium', 'Microsoft YaHei', 'PingFang SC', sans-serif"

    blocks = classify_blocks(blocks)

    # ── SVG ─────────────────────────────────────────────────
    bg_b64 = base64.b64encode(bg_path.read_bytes()).decode()

    def svg_text(block):
        xs    = [pt[0] for pt in block["bbox"]]
        ys    = [pt[1] for pt in block["bbox"]]
        cx    = (min(xs) + max(xs)) / 2
        cy    = (min(ys) + max(ys)) / 2
        fsize = block["norm_fsize"]
        text  = block["text"].replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        return (f'<text x="{cx:.1f}" y="{cy + fsize*0.35:.1f}" '
                f'font-family={FONT_STACK!r} font-size="{fsize}" '
                f'fill="#1a1a1a" text-anchor="middle">{text}</text>')

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<image xlink:href="data:image/png;base64,{bg_b64}" '
        f'x="0" y="0" width="{W}" height="{H}"/>',
        '<!-- 所有文字均为可编辑文本层 -->',
    ]
    for b in blocks:
        svg_lines.append(svg_text(b))
    svg_lines.append("</svg>")

    p["svg"].write_text("\n".join(svg_lines), encoding="utf-8")
    print(f"[export] SVG → {p['svg']}")

    # ── PPTX ────────────────────────────────────────────────
    from pptx import Presentation
    from pptx.util import Emu, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    def px(n): return Emu(int(n * 9525))

    pptx_font = svg_font_name.split(",")[0].strip().strip("'")

    prs = Presentation()
    prs.slide_width  = px(W)
    prs.slide_height = px(H)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    pic = slide.shapes.add_picture(str(bg_path), px(0), px(0), px(W), px(H))
    slide.shapes._spTree.remove(pic._element)
    slide.shapes._spTree.insert(2, pic._element)

    for b in blocks:
        xs   = [pt[0] for pt in b["bbox"]]
        ys   = [pt[1] for pt in b["bbox"]]
        bx, by = min(xs), min(ys)
        bw   = max(xs) - min(xs)
        bh_  = max(ys) - min(ys)
        fsize = b["norm_fsize"]

        txb = slide.shapes.add_textbox(px(bx), px(by), px(max(bw, 40)), px(max(bh_, 16)))
        tf  = txb.text_frame; tf.word_wrap = False
        p_  = tf.paragraphs[0]; p_.alignment = PP_ALIGN.CENTER
        run = p_.add_run()
        run.text = b["text"]
        run.font.size = Pt(fsize)
        run.font.color.rgb = RGBColor(26, 26, 26)
        run.font.name = pptx_font

    prs.save(str(p["pptx"]))
    print(f"[export] PPTX → {p['pptx']}")

# ════════════════════════════════════════════════════════════
# 入口
# ════════════════════════════════════════════════════════════
if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    cmd, img = sys.argv[1], sys.argv[2]
    ensure_deps(cmd)
    if   cmd == "detect": cmd_detect(img)
    elif cmd == "erase":  cmd_erase(img)
    elif cmd == "export": cmd_export(img)
    else:
        sys.exit(f"未知命令: {cmd}。可用: detect / erase / export")
