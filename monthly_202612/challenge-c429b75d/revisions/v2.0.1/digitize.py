#!/usr/bin/env python3
"""题面入口的顶层转发：digitize.py <图片> <meta.json> <输出目录>

实现放在 scripts/digitize.py；此文件只保证包根也能按题面写法直接调用。
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "scripts", "digitize.py")

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(TARGET, run_name="__main__")
