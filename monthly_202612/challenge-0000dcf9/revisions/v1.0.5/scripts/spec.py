"""spec — 局部修改用例解析（版本链 + 多轮局部编辑）。

字段别名宽容；缺关键字段立刻报错码。区域一律归一化成 [x, y, w, h]，
并在加载时校验是否落在图幅内（越界不裁剪，直接拒绝——裁剪会悄悄改错对象）。
"""
from __future__ import annotations

import json
import math
import unicodedata
import os
from typing import Any, Dict, List, Optional, Tuple


class LocalEditError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


CHANGE_TYPES = ("fill_color", "replace_color", "hatch", "shape", "asset_replace")


def first(mapping: Any, keys, default=None):
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        if key in mapping and mapping[key] not in (None, "", [], {}):
            return mapping[key]
    return default


def _resolve(base: str, value: str) -> str:
    return value if os.path.isabs(value) else os.path.normpath(os.path.join(base, value))


def _region(raw, field):
    try:
        result=_read_region(raw,field)
    except LocalEditError:
        raise
    except (TypeError,ValueError,OverflowError):
        raise LocalEditError("region_invalid",field+" 区域坐标格式错误")
    if result is not None and not all(math.isfinite(x) for x in result):
        raise LocalEditError("region_invalid",field+" 区域坐标非有限")
    return result

def _coordinate(v):
    if isinstance(v,bool):
        raise ValueError
    return float(v)

def _read_region(raw: Any, field: str) -> Optional[Tuple[float, float, float, float]]:
    if raw is None:
        return None
    if isinstance(raw, dict):
        keys = ("region", "bbox", "box", "rect", "area")
        for key in keys:
            if key in raw:
                return _region(raw[key], field)
        x = first(raw, ["x", "left"], None)
        y = first(raw, ["y", "top"], None)
        w = first(raw, ["w", "width"], None)
        h = first(raw, ["h", "height"], None)
        if None in (x, y, w, h):
            raise LocalEditError("region_invalid", "%s 的区域缺少 x/y/w/h: %r" % (field, raw))
        return (_coordinate(x), _coordinate(y), _coordinate(w), _coordinate(h))
    if isinstance(raw, (list, tuple)):
        if len(raw) == 4:
            values = [_coordinate(v) for v in raw]
            # 兼容 [x1,y1,x2,y2] 写法：宽高比下界小说明是按角点给的
            return tuple(values)  # type: ignore[return-value]
        if len(raw) == 2 and isinstance(raw[0], (list, tuple)):
            (x0, y0), (x1, y1) = raw
            return (_coordinate(x0), _coordinate(y0), _coordinate(x1) - _coordinate(x0), _coordinate(y1) - _coordinate(y0))
    raise LocalEditError("region_invalid", "%s 的区域格式无法识别: %r" % (field, raw))


def load_case(target: str):
    path = target
    if os.path.isdir(target):
        for name in ("case.json", "task.json", "input.json"):
            candidate = os.path.join(target, name)
            if os.path.isfile(candidate):
                path = candidate
                break
        else:
            raise LocalEditError("case_file_missing", "目录 %s 下找不到 case.json" % target)
    if not os.path.isfile(path):
        raise LocalEditError("case_file_missing", "找不到输入用例: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise LocalEditError("case_json_invalid", "%s 不是合法 JSON: %s" % (path, exc))
    base_dir = os.path.dirname(os.path.abspath(path))
    return normalize(raw, base_dir), path, base_dir


def normalize(raw: Dict[str, Any], base_dir: str) -> Dict[str, Any]:
    versions_raw = first(raw, ["versions", "version_chain", "history"], None)
    versions: List[Dict[str, Any]] = []
    if versions_raw:
        if isinstance(versions_raw, dict):
            versions_raw = [dict({"id": key}, **(val if isinstance(val, dict) else {"file": val}))
                            for key, val in versions_raw.items()]
        for index, item in enumerate(versions_raw):
            if isinstance(item, str):
                item = {"id": item, "file": item}
            if not isinstance(item, dict):
                raise LocalEditError("versions_invalid", "第 %d 个版本条目不是对象" % index)
            version_id = first(item, ["id", "version", "name"])
            if not version_id:
                raise LocalEditError("versions_invalid", "第 %d 个版本条目缺少 id" % index)
            file_value = first(item, ["file", "path", "image", "src"])
            versions.append({
                "id": str(version_id),
                "path": _resolve(base_dir, str(file_value)) if file_value else None,
                "parent": str(first(item, ["parent", "based_on", "from"], "")) or None,
                "confirmed": bool(first(item, ["confirmed", "approved", "final"], True)),
            })

    rounds_raw = first(raw, ["rounds", "edits", "steps", "ops"], None)
    if not rounds_raw:
        raise LocalEditError("rounds_missing", "case.json 没有给出修改轮次（rounds）")
    rounds: List[Dict[str, Any]] = []
    for index, item in enumerate(rounds_raw):
        if not isinstance(item, dict):
            raise LocalEditError("rounds_invalid", "第 %d 轮不是对象" % index)
        number = first(item, ["round", "index", "step", "n"], index + 1)
        change = first(item, ["change", "modification", "edit", "action"], None)
        if not isinstance(change, dict):
            raise LocalEditError("rounds_invalid", "第 %d 轮缺少 change 描述" % index)
        change_type = str(first(change, ["type", "kind", "op"], "")).lower()
        if not change_type:
            raise LocalEditError("rounds_invalid", "第 %d 轮的 change 缺少 type" % index)
        if change_type not in CHANGE_TYPES:
            raise LocalEditError(
                "unsupported_change",
                "第 %d 轮的修改类型 %r 不在支持范围 %s 内（不猜测实现）"
                % (index, change_type, "/".join(CHANGE_TYPES)))
        target_raw = first(item, ["target", "object", "region", "area"], None)
        region = _region(first(target_raw, ["region", "bbox", "box", "rect", "area"], target_raw)
                         if isinstance(target_raw, dict) else target_raw, "round %s target" % number)
        if region is None:
            raise LocalEditError("region_invalid", "第 %s 轮没有给出修改区域" % number)
        protect_raw=first(item,["protect","protected","keep","preserve"],[])
        if isinstance(protect_raw,dict):
            if any(k in protect_raw for k in ("region","bbox","box","rect","area","x","left")):
                protect_raw=[protect_raw]
            else:
                protect_raw=[{"name":k,**(v if isinstance(v,dict) else {"region":v})} for k,v in protect_raw.items()]
        elif isinstance(protect_raw,(tuple,list)):
            if (len(protect_raw)==4 and all(not isinstance(x,(dict,list,tuple)) for x in protect_raw)) or (
                len(protect_raw)==2 and all(isinstance(x,(tuple,list)) and len(x)==2 for x in protect_raw)):
                protect_raw=[protect_raw]
        else:
            raise LocalEditError("region_invalid","保护区格式错误")
        protect: List[Dict[str, Any]] = []
        for entry in protect_raw:
            if isinstance(entry, (list, tuple)):
                entry = {"region": entry}
            if not isinstance(entry, dict):
                raise LocalEditError("region_invalid","保护区条目格式错误")
            reg = _region(first(entry, ["region", "bbox", "box", "rect", "area"], entry), "protect")
            if reg is None:
                raise LocalEditError("region_invalid","保护区无坐标")
            protect.append({"name": str(first(entry, ["name", "id", "label"], "protect")),
                            "region": reg})
        value=first(change, ["tolerance","tol"],36)
        try:
            if isinstance(value,bool):
                raise ValueError
            tolerance=float(value)
            if not math.isfinite(tolerance) or tolerance<0:
                raise ValueError
        except (TypeError,ValueError,OverflowError):
            raise LocalEditError("invalid_tolerance","颜色容差须为有限非负数")
        rounds.append({
            "index": index,
            "number": str(number),
            "base": str(first(item, ["base", "base_version", "from", "based_on"], "")),
            "mode": str(first(item, ["mode", "inherit", "accumulate"], "accumulate")).lower(),
            "target": {
                "region": region,
                "role": str(first(target_raw, ["role", "object", "name", "label"], "")
                            if isinstance(target_raw, dict) else ""),
            },
            "change": {
                "type": change_type,
                "value": first(change, ["value", "color", "to", "fill"], None),
                "from_color": first(change, ["from", "from_color", "source_color", "old"], None),
                "tolerance": tolerance,
                "shape": str(first(change, ["shape", "primitive"], "ellipse")),
                "period": int(first(change, ["period", "spacing"], 8) or 8),
                "line_width": int(first(change, ["line_width", "stroke"], 3) or 3),
                "asset": first(change, ["asset", "file", "image"], None),
            },
            "protect": protect,
            "output_id": str(first(item, ["output_id", "result_id", "out"], "r%s" % number)),
            "note": str(first(item, ["note", "description", "reason"], "")),
        })

    # Check the entire chain before producing any version files.
    def key(name):
        return unicodedata.normalize("NFC", name.strip()).casefold()
    used = {key(v["id"]) for v in versions}
    if len(used) != len(versions) or "" in used:
        raise LocalEditError("versions_invalid", "底图编号为空或重复")
    seen_rounds = set()
    for step in rounds:
        name = step["output_id"]
        if key(name) in used or key(name) in ("", ".", "..") or any(c in name for c in ("/", chr(92), chr(0))):
            raise LocalEditError("version_conflict", "结果编号重复或不是有效文件名: " + repr(name))
        if step["number"] in seen_rounds:
            raise LocalEditError("rounds_invalid", "修改轮次编号重复")
        seen_rounds.add(step["number"])
        used.add(key(name))

    base_version = first(raw, ["base_version", "current_version", "start_from"], None)
    if base_version is None:
        if not versions:
            raise LocalEditError("base_version_missing",
                                 "既没有 versions 也没有 base_version，无法确定底图")
        base_version = versions[0]["id"]

    return {
        "case_id": str(first(raw, ["case_id", "id", "task_id"], "")) or None,
        "base_dir": base_dir,
        "versions": versions,
        "base_version": str(base_version),
        "rounds": rounds,
        "canvas": first(raw, ["canvas", "size", "output_size"], None),
        "require_protect": bool(first(raw, ["require_protect", "strict_protect"], True)),
    }


def validate_region(region, size, label: str) -> Tuple[int, int, int, int]:
    width, height = size
    x, y, w, h = [float(v) for v in region]
    if not all(math.isfinite(v) for v in (x,y,w,h)):
        raise LocalEditError("region_invalid", label + " 区域必须为有限数值")
    if w <= 0 or h <= 0:
        raise LocalEditError("region_invalid", "%s 的宽高必须为正: %r" % (label, region))
    if x < 0 or y < 0 or x + w > width + 0.5 or y + h > height + 0.5:
        raise LocalEditError(
            "region_invalid",
            "%s 落在图幅外: region=%s, 图幅=%dx%d（不裁剪、不外扩，避免改错对象）"
            % (label, [round(v, 1) for v in region], width, height))
    px, py, pw, ph = (int(round(v)) for v in (x,y,w,h))
    if min(pw,ph)<1 or px+pw>width or py+ph>height:
        raise LocalEditError("region_invalid", label + " 取整后区域为空或超出图幅")
    return px, py, pw, ph
