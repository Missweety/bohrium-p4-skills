"""svgcore — 仅依赖标准库 + Pillow 的 SVG 子集解析、序列化与确定性栅格化。

为什么自带栅格化：运行环境不保证有 cairosvg / rsvg / inkscape / matplotlib。
本模块只覆盖本 Skill 自己生成与编辑的 SVG 子集
（rect / circle / ellipse / line / polyline / polygon / path / text / g），
超出子集的元素会被跳过并记入 warnings，绝不假装渲染成功。

已知限制（写进 SKILL.md，不隐瞒）：
1. fill-opacity / opacity < 1 时按"与背景色混合"近似，不做逐元素 alpha 合成；
2. 文本只按左/中/右锚点 + 基线定位，不做双向排版、不做字距微调；
3. path 的椭圆弧命令 A 按直线近似（生成端不使用 A，仅用于读外部图）。
"""
from __future__ import annotations

import math
import re
from typing import Iterable, List, Optional, Sequence, Tuple

import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

SHAPE_TAGS = frozenset({"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"})
TEXT_TAGS = frozenset({"text"})
KNOWN_TAGS = SHAPE_TAGS | TEXT_TAGS | {"svg", "g", "tspan", "title", "desc", "defs", "style", "metadata", "marker"}

Matrix = Tuple[float, float, float, float, float, float]


# --------------------------------------------------------------------------- #
# 命名空间
# --------------------------------------------------------------------------- #
def local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def q(name: str) -> str:
    return "{%s}%s" % (NS, name)


def _normalize_ns(node: ET.Element) -> None:
    if not node.tag.startswith("{"):
        node.tag = q(local(node.tag))
    for child in list(node):
        _normalize_ns(child)


def load(path: str) -> ET.ElementTree:
    tree = ET.parse(path)
    _normalize_ns(tree.getroot())
    return tree


def new_document(width: float, height: float, extra: Optional[dict] = None) -> ET.ElementTree:
    root = ET.Element(q("svg"), {
        "width": _num(width),
        "height": _num(height),
        "viewBox": "0 0 %s %s" % (_num(width), _num(height)),
    })
    for key, value in (extra or {}).items():
        root.set(key, str(value))
    return ET.ElementTree(root)


def _num(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return ("%.2f" % value).rstrip("0").rstrip(".")


def serialize(tree: ET.ElementTree) -> str:
    body = ET.tostring(tree.getroot(), encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"


def save(tree: ET.ElementTree, path: str) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(serialize(tree))


# --------------------------------------------------------------------------- #
# 颜色
# --------------------------------------------------------------------------- #
NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "navy": (0, 0, 128),
    "orange": (255, 165, 0), "purple": (128, 0, 128), "yellow": (255, 255, 0),
}


def parse_color(value: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if not value:
        return None
    text = value.strip().lower()
    if text in ("none", "transparent", ""):
        return None
    if text in NAMED:
        return NAMED[text]
    if text.startswith("#"):
        hexpart = text[1:]
        if len(hexpart) == 3:
            hexpart = "".join(ch * 2 for ch in hexpart)
        if len(hexpart) == 6:
            return (int(hexpart[0:2], 16), int(hexpart[2:4], 16), int(hexpart[4:6], 16))
        return None
    match = re.match(r"rgba?\(([^)]*)\)", text)
    if match:
        parts = [p.strip() for p in re.split(r"[,\s/]+", match.group(1)) if p.strip()]
        try:
            rgb = [int(round(float(p) * 255)) if p.endswith("%") else int(float(p)) for p in parts[:3]]
        except ValueError:
            return None
        if len(rgb) == 3:
            return tuple(max(0, min(255, c)) for c in rgb)  # type: ignore[return-value]
    return None


def hex_color(rgb: Sequence[int]) -> str:
    return "#%02X%02X%02X" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def mix(color: Sequence[int], background: Sequence[int], alpha: float) -> Tuple[int, int, int]:
    alpha = max(0.0, min(1.0, alpha))
    return tuple(int(round(c * alpha + b * (1 - alpha))) for c, b in zip(color, background))  # type: ignore[return-value]


# --------------------------------------------------------------------------- #
# 字体
# --------------------------------------------------------------------------- #
LATIN_CANDIDATES = (
    "DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
CJK_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)

_FONT_CACHE: dict = {}
_FONT_REPORT = {"latin": None, "cjk": None, "cjk_available": False}


def _has_cjk(text: str) -> bool:
    return any(
        0x2E80 <= ord(ch) <= 0x9FFF or 0xF900 <= ord(ch) <= 0xFAFF or 0xFF00 <= ord(ch) <= 0xFFEF
        for ch in text
    )


def _load_font(candidates: Iterable[str], size: int, bold: bool):
    for name in candidates:
        try:
            font = ImageFont.truetype(name, size)
        except Exception:
            continue
        return font, name
    return None, None


def get_font(size: float, bold: bool = False, cjk: bool = False):
    size_i = max(1, int(round(size)))
    key = (size_i, bool(bold), bool(cjk))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    font = None
    used = None
    if cjk:
        font, used = _load_font(CJK_CANDIDATES, size_i, bold)
        if font is not None:
            _FONT_REPORT["cjk"] = used
            _FONT_REPORT["cjk_available"] = True
    if font is None:
        font, used = _load_font(LATIN_CANDIDATES, size_i, bold)
        if used and _FONT_REPORT["latin"] is None:
            _FONT_REPORT["latin"] = used
    if font is None:
        try:
            font = ImageFont.load_default(size=size_i)
            used = "pillow-default"
        except Exception:
            font = ImageFont.load_default()
            used = "pillow-default"
        if _FONT_REPORT["latin"] is None:
            _FONT_REPORT["latin"] = used
    _FONT_CACHE[key] = font
    return font


def font_report() -> dict:
    get_font(12, False, False)
    get_font(12, False, True)
    return dict(_FONT_REPORT)


def text_runs(text: str) -> List[Tuple[str, bool]]:
    """按 CJK / 拉丁切段。中文字体常缺 µ ° ² ± 等符号，必须分段取字体。"""
    runs: List[Tuple[str, bool]] = []
    current = ""
    current_is_cjk: Optional[bool] = None
    for ch in text:
        is_cjk = bool(_CJK_RE.match(ch))
        if current_is_cjk is None or is_cjk == current_is_cjk:
            current += ch
            current_is_cjk = is_cjk
        else:
            runs.append((current, bool(current_is_cjk)))
            current = ch
            current_is_cjk = is_cjk
    if current:
        runs.append((current, bool(current_is_cjk)))
    return runs


def text_width(text: str, size: float, bold: bool = False) -> float:
    if not text:
        return 0.0
    total = 0.0
    for chunk, is_cjk in text_runs(text):
        font = get_font(size, bold, is_cjk)
        try:
            total += float(font.getlength(chunk))
        except Exception:
            total += len(chunk) * size * 0.55
    return total


def text_ascent(size: float, bold: bool = False) -> float:
    font = get_font(size, bold, False)
    try:
        ascent, _ = font.getmetrics()
        return float(ascent) * (size / max(1.0, float(getattr(font, "size", size))))
    except Exception:
        return size * 0.8


# --------------------------------------------------------------------------- #
# 换行
# --------------------------------------------------------------------------- #
_CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]")


def _units(text: str) -> List[str]:
    units: List[str] = []
    buffer = ""
    for ch in text:
        if _CJK_RE.match(ch):
            if buffer:
                units.append(buffer)
                buffer = ""
            units.append(ch)
        elif ch == " ":
            buffer += ch
            units.append(buffer)
            buffer = ""
        elif ch in "-/·":
            buffer += ch
            units.append(buffer)
            buffer = ""
        else:
            buffer += ch
    if buffer:
        units.append(buffer)
    return units or [""]


def wrap_text(text: str, max_width: float, size: float, bold: bool = False,
              max_lines: int = 6) -> Tuple[List[str], bool]:
    """贪心换行。返回 (行列表, 是否因 max_lines 截断)。"""
    text = text or ""
    if not text.strip():
        return [text], False
    if max_width <= 0:
        return [text], False
    if text_width(text, size, bold) <= max_width:
        return [text], False
    lines: List[str] = []
    current = ""
    for unit in _units(text):
        candidate = current + unit
        if current and text_width(candidate.rstrip(), size, bold) > max_width:
            lines.append(current.rstrip())
            current = unit.lstrip() if unit.strip() else ""
            while current and text_width(current, size, bold) > max_width and len(current) > 1:
                cut = max(1, int(len(current) * max_width / max(1.0, text_width(current, size, bold))))
                lines.append(current[:cut])
                current = current[cut:]
        else:
            current = candidate
    if current.strip():
        lines.append(current.rstrip())
    truncated = len(lines) > max_lines
    return lines[:max_lines], truncated


# --------------------------------------------------------------------------- #
# 属性取值
# --------------------------------------------------------------------------- #
def float_attr(node: ET.Element, name: str, default: float = 0.0) -> float:
    raw = node.get(name)
    if raw is None:
        return default
    match = re.match(r"^\s*(-?\d*\.?\d+)", raw)
    return float(match.group(1)) if match else default


def style_value(node: ET.Element, name: str) -> Optional[str]:
    if node.get(name) is not None:
        return node.get(name)
    style = node.get("style") or ""
    for part in style.split(";"):
        if ":" in part:
            key, value = part.split(":", 1)
            if key.strip() == name:
                return value.strip()
    return None


def collect_texts(root: ET.Element) -> List[ET.Element]:
    return [node for node in root.iter() if local(node.tag) in TEXT_TAGS]


def collect_shapes(root: ET.Element) -> List[ET.Element]:
    return [node for node in root.iter() if local(node.tag) in SHAPE_TAGS]


def node_text(node: ET.Element) -> str:
    return "".join(node.itertext()).strip()


# --------------------------------------------------------------------------- #
# 变换
# --------------------------------------------------------------------------- #
def mat_identity() -> Matrix:
    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat_mul(m1: Matrix, m2: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def apply_mat(matrix: Matrix, x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f = matrix
    return (a * x + c * y + e, b * x + d * y + f)


def parse_transform(value: Optional[str]) -> Matrix:
    matrix = mat_identity()
    if not value:
        return matrix
    for name, args in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", value):
        nums = [float(n) for n in re.findall(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?", args)]
        if name == "translate" and nums:
            step = (1.0, 0.0, 0.0, 1.0, nums[0], nums[1] if len(nums) > 1 else 0.0)
        elif name == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) > 1 else sx
            step = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif name == "matrix" and len(nums) >= 6:
            step = tuple(nums[:6])  # type: ignore[assignment]
        elif name == "rotate" and nums:
            angle = math.radians(nums[0])
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            step = (cos_a, sin_a, -sin_a, cos_a, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                step = mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), mat_mul(step, (1.0, 0.0, 0.0, 1.0, -cx, -cy)))
        else:
            continue
        matrix = mat_mul(matrix, step)
    return matrix


# --------------------------------------------------------------------------- #
# 几何展开：把元素变成多边形/线段
# --------------------------------------------------------------------------- #
def _points_attr(node: ET.Element) -> List[Tuple[float, float]]:
    raw = node.get("points") or ""
    nums = [float(n) for n in re.findall(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?", raw)]
    return [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]


def _rounded_rect(x: float, y: float, w: float, h: float, rx: float, ry: float) -> List[Tuple[float, float]]:
    rx = max(0.0, min(rx, w / 2.0))
    ry = max(0.0, min(ry, h / 2.0))
    if rx <= 0 or ry <= 0:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    pts: List[Tuple[float, float]] = []
    corners = (
        (x + w - rx, y + ry, -90, 0), (x + w - rx, y + h - ry, 0, 90),
        (x + rx, y + h - ry, 90, 180), (x + rx, y + ry, 180, 270),
    )
    for cx, cy, a0, a1 in corners:
        for step in range(0, 9):
            angle = math.radians(a0 + (a1 - a0) * step / 8.0)
            pts.append((cx + rx * math.cos(angle), cy + ry * math.sin(angle)))
    return pts


def _arc_points(cx: float, cy: float, rx: float, ry: float, start: float = 0.0,
                end: float = 360.0, segments: int = 72) -> List[Tuple[float, float]]:
    pts = []
    for step in range(segments + 1):
        angle = math.radians(start + (end - start) * step / segments)
        pts.append((cx + rx * math.cos(angle), cy + ry * math.sin(angle)))
    return pts


_PATH_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _path_subpaths(d: str) -> List[Tuple[List[Tuple[float, float]], bool]]:
    tokens = _PATH_TOKEN.findall(d or "")
    subpaths: List[Tuple[List[Tuple[float, float]], bool]] = []
    current: List[Tuple[float, float]] = []
    closed = False
    pos = (0.0, 0.0)
    start = (0.0, 0.0)
    cmd = ""
    idx = 0

    def flush():
        nonlocal current, closed
        if len(current) >= 2:
            subpaths.append((list(current), closed))
        current = []
        closed = False

    def take(count: int) -> List[float]:
        nonlocal idx
        vals = []
        for _ in range(count):
            if idx < len(tokens) and not re.match(r"^[A-Za-z]$", tokens[idx]):
                vals.append(float(tokens[idx]))
                idx += 1
            else:
                return []
        return vals

    while idx < len(tokens):
        token = tokens[idx]
        if re.match(r"^[A-Za-z]$", token):
            cmd = token
            idx += 1
            if cmd in "Zz":
                closed = True
                flush()
                pos = start
                continue
        absolute = cmd.isupper()
        letter = cmd.upper()
        if letter == "M":
            vals = take(2)
            if not vals:
                break
            x, y = (vals[0], vals[1]) if absolute else (pos[0] + vals[0], pos[1] + vals[1])
            flush()
            current = [(x, y)]
            pos = (x, y)
            start = (x, y)
            cmd = "L" if absolute else "l"
        elif letter == "L":
            vals = take(2)
            if not vals:
                break
            x, y = (vals[0], vals[1]) if absolute else (pos[0] + vals[0], pos[1] + vals[1])
            current.append((x, y))
            pos = (x, y)
        elif letter == "H":
            vals = take(1)
            if not vals:
                break
            x = vals[0] if absolute else pos[0] + vals[0]
            current.append((x, pos[1]))
            pos = (x, pos[1])
        elif letter == "V":
            vals = take(1)
            if not vals:
                break
            y = vals[0] if absolute else pos[1] + vals[0]
            current.append((pos[0], y))
            pos = (pos[0], y)
        elif letter in ("C", "Q"):
            need = 6 if letter == "C" else 4
            vals = take(need)
            if not vals:
                break
            if not absolute:
                vals = [pos[0] + vals[0], pos[1] + vals[1], pos[0] + vals[2], pos[1] + vals[3]] + (
                    [pos[0] + vals[4], pos[1] + vals[5]] if need == 6 else []
                )
            steps = 16
            for step in range(1, steps + 1):
                t = step / steps
                if letter == "C":
                    x0, y0 = pos
                    x1, y1, x2, y2, x3, y3 = vals
                    mt = 1 - t
                    px = mt ** 3 * x0 + 3 * mt ** 2 * t * x1 + 3 * mt * t ** 2 * x2 + t ** 3 * x3
                    py = mt ** 3 * y0 + 3 * mt ** 2 * t * y1 + 3 * mt * t ** 2 * y2 + t ** 3 * y3
                else:
                    x0, y0 = pos
                    x1, y1, x2, y2 = vals
                    mt = 1 - t
                    px = mt ** 2 * x0 + 2 * mt * t * x1 + t ** 2 * x2
                    py = mt ** 2 * y0 + 2 * mt * t * y1 + t ** 2 * y2
                current.append((px, py))
            pos = (current[-1] if current else pos)
            if letter == "C":
                pos = (vals[4], vals[5])
            else:
                pos = (vals[2], vals[3])
        elif letter == "A":
            vals = take(7)
            if not vals:
                break
            x, y = (vals[5], vals[6]) if absolute else (pos[0] + vals[5], pos[1] + vals[6])
            current.append((x, y))
            pos = (x, y)
        else:
            idx += 1
            continue
    flush()
    return subpaths


# --------------------------------------------------------------------------- #
# 栅格化
# --------------------------------------------------------------------------- #
def _canvas_size(root: ET.Element) -> Tuple[float, float]:
    width = float_attr(root, "width", 0.0)
    height = float_attr(root, "height", 0.0)
    viewbox = root.get("viewBox")
    if viewbox:
        nums = [float(n) for n in re.findall(r"-?\d*\.?\d+", viewbox)]
        if len(nums) == 4:
            if width <= 0:
                width = nums[2]
            if height <= 0:
                height = nums[3]
    return (width or 800.0, height or 600.0)


def _paint(node: ET.Element, name: str, default: Optional[str] = None) -> Optional[str]:
    value = style_value(node, name)
    return value if value is not None else default


def rasterize(tree: ET.ElementTree, width: Optional[float] = None,
              height: Optional[float] = None, supersample: int = 3,
              background: str = "#FFFFFF") -> Tuple[Image.Image, List[str]]:
    """把 SVG 子集画成 PIL 图像。返回 (image, warnings)。"""
    root = tree.getroot()
    canvas_w, canvas_h = _canvas_size(root)
    canvas_w = float(width or canvas_w)
    canvas_h = float(height or canvas_h)
    ss = max(1, int(supersample))
    bg = parse_color(background) or (255, 255, 255)
    image = Image.new("RGB", (int(round(canvas_w * ss)), int(round(canvas_h * ss))), bg)
    draw = ImageDraw.Draw(image)
    warnings: List[str] = []

    def paint_polygon(pts, fill, stroke, stroke_width):
        if len(pts) < 2:
            return
        scaled = [(x * ss, y * ss) for x, y in pts]
        if fill is not None:
            draw.polygon(scaled, fill=fill)
        if stroke is not None and stroke_width > 0:
            outline = scaled + [scaled[0]] if len(scaled) > 2 else scaled
            draw.line(outline, fill=stroke, width=max(1, int(round(stroke_width * ss))), joint="curve")

    def paint_line(pts, stroke, stroke_width):
        if stroke is None or stroke_width <= 0 or len(pts) < 2:
            return
        scaled = [(x * ss, y * ss) for x, y in pts]
        draw.line(scaled, fill=stroke, width=max(1, int(round(stroke_width * ss))), joint="curve")

    def paint_text(node, matrix):
        content = node_text(node)
        if not content:
            return
        size = float_attr(node, "font-size", 12.0)
        a, b, c, d, _, _ = matrix
        scale = math.sqrt(abs(a * d - b * c)) or 1.0
        size = size * scale
        x, y = apply_mat(matrix, float_attr(node, "x", 0.0), float_attr(node, "y", 0.0))
        anchor = (_paint(node, "text-anchor") or "start").strip().lower()
        bold = (_paint(node, "font-weight") or "").strip() in ("bold", "600", "700", "800", "900")
        fill = parse_color(_paint(node, "fill", "#000000")) or (0, 0, 0)
        alpha = 1.0
        for key in ("opacity", "fill-opacity"):
            raw = _paint(node, key)
            if raw:
                try:
                    alpha *= float(raw)
                except ValueError:
                    pass
        fill = mix(fill, bg, alpha)
        px_size = size * ss
        widths = []
        for chunk, is_cjk in text_runs(content):
            font = get_font(px_size, bold, is_cjk)
            widths.append(font.getlength(chunk))
        total_w = sum(widths)
        left = x * ss - (total_w / 2.0 if anchor == "middle" else (total_w if anchor == "end" else 0.0))
        base_font = get_font(px_size, bold, False)
        try:
            ascent, _ = base_font.getmetrics()
        except Exception:
            ascent = px_size * 0.8
        top = y * ss - ascent
        cursor = left
        for (chunk, is_cjk), run_w in zip(text_runs(content), widths):
            draw.text((cursor, top), chunk, font=get_font(px_size, bold, is_cjk), fill=fill)
            cursor += run_w

    def walk(node: ET.Element, matrix: Matrix):
        tag = local(node.tag)
        matrix = mat_mul(matrix, parse_transform(node.get("transform")))
        if tag in ("defs", "style", "metadata", "marker", "title", "desc"):
            return
        if tag in TEXT_TAGS:
            paint_text(node, matrix)
            return
        if tag in SHAPE_TAGS:
            fill = parse_color(_paint(node, "fill", "#000000"))
            stroke = parse_color(_paint(node, "stroke", "none"))
            sw = float_attr(node, "stroke-width", 1.0)
            alpha = 1.0
            for key in ("opacity", "fill-opacity"):
                raw = _paint(node, key)
                if raw:
                    try:
                        alpha *= float(raw)
                    except ValueError:
                        pass
            if fill is not None:
                fill = mix(fill, bg, alpha)
            stroke_alpha = 1.0
            raw = _paint(node, "stroke-opacity")
            if raw:
                try:
                    stroke_alpha = float(raw)
                except ValueError:
                    pass
            if stroke is not None:
                stroke = mix(stroke, bg, stroke_alpha * alpha)
            if tag == "rect":
                pts = _rounded_rect(float_attr(node, "x"), float_attr(node, "y"),
                                    float_attr(node, "width"), float_attr(node, "height"),
                                    float_attr(node, "rx"), float_attr(node, "ry"))
                paint_polygon([apply_mat(matrix, x, y) for x, y in pts], fill, stroke, sw)
            elif tag in ("circle", "ellipse"):
                cx, cy = float_attr(node, "cx"), float_attr(node, "cy")
                rx = float_attr(node, "r") or float_attr(node, "rx")
                ry = float_attr(node, "r") or float_attr(node, "ry")
                pts = _arc_points(cx, cy, rx, ry)
                paint_polygon([apply_mat(matrix, x, y) for x, y in pts], fill, stroke, sw)
            elif tag == "line":
                pts = [(float_attr(node, "x1"), float_attr(node, "y1")),
                       (float_attr(node, "x2"), float_attr(node, "y2"))]
                paint_line([apply_mat(matrix, x, y) for x, y in pts], stroke, sw)
            elif tag in ("polyline", "polygon"):
                pts = [apply_mat(matrix, x, y) for x, y in _points_attr(node)]
                if tag == "polygon":
                    paint_polygon(pts, fill, stroke, sw)
                else:
                    if fill is not None:
                        paint_polygon(pts, fill, None, 0)
                    paint_line(pts, stroke, sw)
            elif tag == "path":
                for pts, closed in _path_subpaths(node.get("d") or ""):
                    mapped = [apply_mat(matrix, x, y) for x, y in pts]
                    if closed:
                        paint_polygon(mapped, fill, stroke, sw)
                    else:
                        if fill is not None:
                            paint_polygon(mapped, fill, None, 0)
                        paint_line(mapped, stroke, sw)
            return
        if tag not in KNOWN_TAGS:
            warnings.append("unsupported-element:%s" % tag)
        for child in list(node):
            walk(child, matrix)

    walk(root, mat_identity())
    if ss > 1:
        image = image.resize((int(round(canvas_w)), int(round(canvas_h))), Image.LANCZOS)
    return image, warnings


def render_png(tree: ET.ElementTree, path: str, width: Optional[float] = None,
               height: Optional[float] = None, background: str = "#FFFFFF") -> List[str]:
    image, warnings = rasterize(tree, width=width, height=height, background=background)
    image.save(path, "PNG", optimize=True)
    return warnings
