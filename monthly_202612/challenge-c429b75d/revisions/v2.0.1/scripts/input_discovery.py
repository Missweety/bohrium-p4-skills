"""输入发现：容忍平台把 case 以目录形式挂载。

支持三种调用形态：
  1) digitize.py <图片> <meta.json> <输出目录>      —— 题面写法
  2) digitize.py <case目录> <输出目录>              —— 目录内自发现
  3) digitize.py --input <目录> --out <目录>        —— 目录式参数

发现顺序：显式路径 > case.json 里的提示键 > 目录内 meta*.json > 目录内唯一图片。
候选不唯一时报错并列出候选名，不猜。
"""
from __future__ import annotations

import json
import os

from figure_frame import Blocked

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
META_HINT_KEYS = ("meta", "meta_path", "meta_file", "metadata", "coord", "coordinates")
IMAGE_HINT_KEYS = ("image", "image_path", "img", "picture", "figure_png", "source_image")


def _scan(root, max_depth=2):
    metas, images = [], []
    root = os.path.abspath(root)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath[len(root):].count(os.sep)
        if depth >= max_depth:
            dirnames[:] = []
        for fn in filenames:
            low = fn.lower()
            full = os.path.join(dirpath, fn)
            if low.endswith(".json") and ("meta" in low or low == "case.json"):
                metas.append(full)
            elif low.endswith(IMAGE_EXT):
                images.append(full)
    return metas, images


def _hinted(case_json):
    if not os.path.exists(case_json):
        return None, None
    try:
        with open(case_json, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    base = os.path.dirname(case_json)

    def pick(keys):
        for k in keys:
            v = data.get(k)
            if isinstance(v, str) and v:
                cand = v if os.path.isabs(v) else os.path.join(base, v)
                if os.path.exists(cand):
                    return cand
        return None

    return pick(META_HINT_KEYS), pick(IMAGE_HINT_KEYS)


def resolve(image_arg=None, meta_arg=None):
    """返回 (image_path, meta_path, notes)。"""
    notes = []
    if image_arg and meta_arg:
        return image_arg, meta_arg, ["显式指定图片与 meta"]

    root = image_arg or meta_arg
    if not root:
        raise Blocked("input_missing", "未提供图片或输入目录")
    if not os.path.exists(root):
        raise Blocked("input_missing", f"输入路径不存在: {root}")
    if not os.path.isdir(root):
        raise Blocked("input_ambiguous",
                      f"只给了一个文件路径 {root}，无法同时确定图片与 meta.json；"
                      f"请用 digitize.py <图片> <meta.json> <输出目录> 或传目录")

    case_json = os.path.join(root, "case.json")
    h_meta, h_img = _hinted(case_json)
    metas, images = _scan(root)
    if h_meta and h_meta not in metas:
        metas.insert(0, h_meta)
    if h_img and h_img not in images:
        images.insert(0, h_img)

    meta = meta_arg
    if not meta:
        named = [m for m in metas if os.path.basename(m).lower() == "meta.json"]
        pool = named or [m for m in metas if os.path.basename(m).lower() != "case.json"] or metas
        if len(pool) == 1:
            meta = pool[0]
        elif not pool:
            raise Blocked("meta_missing", f"在 {root} 下未找到 meta.json 或含 meta 的 JSON")
        else:
            raise Blocked("input_ambiguous",
                          f"找到多个候选 meta：{[os.path.basename(m) for m in pool]}；"
                          f"请显式指定 meta.json 路径")
        if len(metas) > 1:
            notes.append(f"目录内有 {len(metas)} 个 JSON，取 {os.path.basename(meta)}")

    image = image_arg if (image_arg and not os.path.isdir(image_arg)) else None
    if not image:
        stem = os.path.splitext(os.path.basename(meta))[0].replace("_meta", "").replace("meta", "")
        matched = [i for i in images if stem and stem.lower() in os.path.basename(i).lower()]
        if len(matched) == 1:
            image = matched[0]
        elif len(images) == 1:
            image = images[0]
        elif not images:
            raise Blocked("image_missing", f"在 {root} 下未找到图片（支持 {', '.join(IMAGE_EXT)}）")
        else:
            raise Blocked("input_ambiguous",
                          f"找到多张图片：{[os.path.basename(i) for i in images]}；"
                          f"无法判断哪张与 meta 对应，请显式指定")

    notes.append(f"目录发现：image={os.path.basename(image)}, meta={os.path.basename(meta)}")
    return image, meta, notes
