#!/usr/bin/env python3
"""Patch the Chatterfly IME binary so its light-mode candidate bar mimics
the native macOS pinyin candidate bar.

Only supports Chatterfly 1.0.17 (build 13685), arm64 slice. Every patched
location is checked against the expected original bytes first; on any
mismatch nothing is written.

Usage: python3 patch.py <path to Contents/MacOS/Chatterfly> [key=value ...]
"""
import struct
import sys

# arm64 slice: __TEXT vmaddr
TEXT_BASE = 0x100000000
CPU_TYPE_ARM64 = 0x0100000C

DEFAULTS = dict(
    bg=0.90625,       # light background gray, 0.90625 ≈ 231 (original 1.0 = white); must be fmov-encodable
    border=0.28125,   # border black alpha (original 0.2)
    numalpha=0.59375, # candidate number color alpha (original 0.4)
    numscale=0.53,    # number font size = body font size * numscale (original about 0.8)
    barpad=5.0,       # bar height = selection height + barpad (original 8)
    inset=2.5,        # background inset = gap between selection and border (original 4)
    space=14.0,       # spacing between candidates (original 23); must be fmov-encodable
    numw=0.0,         # extra number column width
)

# Size preset tables, 7 levels each (YuanbaoProductProfile.yuanbaoCandidateSizePresets)
TABLES = dict(
    bar=0x101C6D1C8, sel=0x101C6D200, body=0x101C6D238, num=0x101C6D270,
    numw=0x101C6D2A8, focus=0x101C6D2E0, outer=0x101C6D318,
)
ORIGINAL_TABLES = dict(
    bar=[30, 32, 35, 38, 41, 44, 46],
    sel=[22, 24, 27, 30, 33, 36, 38],
    body=[14, 16, 18, 20, 22, 24, 26],
    num=[12, 13, 14, 15, 16, 17, 18],
    numw=[8, 8, 10, 10, 10, 10, 10],
    focus=[6, 6, 8, 8, 8, 10, 10],
    outer=[10, 10, 12, 12, 12, 14, 14],
)


def fail(msg):
    sys.exit(f"错误: {msg}")


def vfp_expand(imm8):
    a, b, c, frac = imm8 >> 7, (imm8 >> 6) & 1, (imm8 >> 4) & 3, imm8 & 15
    exp = ((1 - b) << 10) | ((0xFF if b else 0) << 2) | c
    bits = (a << 63) | (exp << 52) | (frac << 48)
    return struct.unpack("<d", struct.pack("<Q", bits))[0]


def fmov(rd, value):
    """FMOV Dd, #imm"""
    for imm8 in range(256):
        if vfp_expand(imm8) == value:
            return 0x1E601000 | (imm8 << 13) | rd
    fail(f"{value} 无法编码为 fmov 立即数（可用值如 0.90625、0.9375、14.0）")


def movz_double(rd, value):
    """MOVZ Xd, #hi16, LSL #48 holding a double"""
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    if bits & 0xFFFFFFFFFFFF:
        fail(f"{value} 无法用单条 movz 表示")
    return 0xD2E00000 | ((bits >> 48) << 5) | rd


def arm64_slice_offset(f):
    f.seek(0)
    magic, nfat = struct.unpack(">II", f.read(8))
    if magic != 0xCAFEBABE:
        fail("不是 universal 二进制")
    for _ in range(nfat):
        cputype, _sub, offset, _size, _align = struct.unpack(">iiIII", f.read(20))
        if cputype == CPU_TYPE_ARM64:
            return offset
    fail("找不到 arm64 架构")


def main():
    if len(sys.argv) < 2:
        fail(__doc__)
    cfg = dict(DEFAULTS)
    for arg in sys.argv[2:]:
        key, _, val = arg.partition("=")
        if key not in cfg:
            fail(f"未知参数 {key}，可用: {', '.join(cfg)}")
        cfg[key] = float(val)

    f = open(sys.argv[1], "r+b")
    slice_off = arm64_slice_offset(f)

    def off(va):
        return slice_off + va - TEXT_BASE

    # Collect all writes first, verify everything, then write.
    writes = []

    def word(va, old, new):
        f.seek(off(va))
        cur = struct.unpack("<I", f.read(4))[0]
        if cur != old:
            fail(f"{va:#x} 处是 {cur:#010x}，预期 {old:#010x}：版本不符或已打过补丁")
        writes.append((off(va), struct.pack("<I", new)))

    # 1. Light theme bar background: colorWithSRGBRed:1 green:1 blue:1
    for reg, va in enumerate((0x1004429C4, 0x1004429C8, 0x1004429CC)):
        word(va, fmov(reg, 1.0), fmov(reg, cfg["bg"]))
    # 2. Light theme border alpha: ldr d3, [x8, #0x9a8] -> fmov d3, #border
    word(0x1004429EC, 0xFD44D503, fmov(3, cfg["border"]))
    # 3. Number color alpha (default skin, light): ldr d3, [x8, #0x9a0] -> fmov d3, #numalpha
    word(0x10025837C, 0xFD44D103, fmov(3, cfg["numalpha"]))
    # 4. Background insets (x22) and candidate spacing (d3) in the size preset builder
    word(0x10044287C, movz_double(22, 4.0), movz_double(22, cfg["inset"]))
    word(0x100442910, fmov(3, 23.0), fmov(3, cfg["space"]))

    # 5. Size preset tables
    for key, expected in ORIGINAL_TABLES.items():
        f.seek(off(TABLES[key]))
        cur = list(struct.unpack("<7d", f.read(56)))
        if cur != [float(x) for x in expected]:
            fail(f"尺寸表 {key} 为 {cur}，与预期不符：版本不符或已打过补丁")
    sel = ORIGINAL_TABLES["sel"]
    bar = [s + cfg["barpad"] for s in sel]
    new_tables = dict(
        bar=bar,
        outer=[b / 2 for b in bar],           # capsule shape
        focus=[s / 2 for s in sel],           # capsule selection
        num=[round(b * cfg["numscale"] * 2) / 2 for b in ORIGINAL_TABLES["body"]],
        numw=[w + cfg["numw"] for w in ORIGINAL_TABLES["numw"]],
    )
    for key, values in new_tables.items():
        writes.append((off(TABLES[key]), struct.pack("<7d", *values)))

    for pos, data in writes:
        f.seek(pos)
        f.write(data)
    f.close()
    print("补丁参数:", ", ".join(f"{k}={v:g}" for k, v in cfg.items()))


if __name__ == "__main__":
    main()
