# -*- coding: utf-8 -*-
"""对抗性安全检查：路径穿越 ZIP + 伪造声明大小的解压炸弹。

运行：python tests/_adversarial_check.py
预期：无文件逃逸出解压目录；炸弹不落盘、不导致内存失控。
"""
import io
import os
import os as _os
import struct
import sys as _sys
import tempfile
import zipfile

_sys.path.insert(0, _os.path.join(
    _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "src"))

import archive

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_adv_out")
os.makedirs(OUT, exist_ok=True)

# 1) 路径穿越：文件名带 ../
trav = os.path.join(OUT, "traversal.zip")
with zipfile.ZipFile(trav, "w") as z:
    z.writestr("../evil.png", b"not an image")
dest = tempfile.mkdtemp(prefix="adv_trav_")
try:
    got = archive.extract_archive(trav, dest, None)
    escaped = os.path.exists(os.path.join(os.path.dirname(dest), "evil.png"))
    assert not escaped, "路径穿越未被拦截"
    print("1) 路径穿越 ZIP -> 已拦截（无文件逃逸）OK")
finally:
    import shutil
    shutil.rmtree(dest, ignore_errors=True)

# 2) 解压炸弹：实际解压 300MB，central directory 谎称 uncompressed=99MB
payload = b"A" * (300 * 1024 * 1024)
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("bomb.png", payload)
raw = bytearray(buf.getvalue())
fake = struct.pack("<I", 100 * 1024 * 1024 - 1)
i = raw.find(b"PK\x01\x02")          # central directory 的 uncompressed size
raw[i + 24:i + 28] = fake
j = raw.find(b"PK\x03\x04")          # local header 的 uncompressed size
raw[j + 22:j + 26] = fake
bomb = os.path.join(OUT, "bomb_lied.zip")
with open(bomb, "wb") as f:
    f.write(raw)

import shutil
import tracemalloc
dest = tempfile.mkdtemp(prefix="adv_bomb_")
tracemalloc.start()
try:
    try:
        got = archive.extract_archive(bomb, dest, None, limit_bytes=1024 ** 3)
        sizes = [os.path.getsize(p) for p in got]
        assert all(s <= 100 * 1024 * 1024 for s in sizes), "落盘体积超限"
        print(f"2) 炸弹 ZIP -> 已拦截（落盘 {[f'{s//1024//1024}MB' for s in sizes]}）OK")
    except archive.ArchiveError:
        pass  # CRC 校验失败被拒绝同样算拦截成功
finally:
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    shutil.rmtree(dest, ignore_errors=True)
    assert peak < 200 * 1024 * 1024, f"内存峰值失控: {peak/1024/1024:.0f} MB"
print(f"   内存峰值 = {peak/1024/1024:.1f} MB，未失控")

print("\n>>> 对抗性检查全部通过")
