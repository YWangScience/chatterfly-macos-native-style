#!/usr/bin/env python3
"""Patch Chatterfly's light candidate bar to resemble native macOS input."""
import struct
import sys

TEXT_BASE = 0x100000000
CPU_TYPE_ARM64 = 0x0100000C

DEFAULTS = dict(
    bg=0.90625,
    border=0.28125,
    numalpha=0.59375,
    numscale=0.53,
    barpad=5.0,
    inset=2.5,
    space=14.0,
    numw=0.0,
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

# The two supported builds use the same code, with the functions and tables
# moved by the compiler between releases.
VARIANTS = {
    "13685": dict(
        background=(0x1004429C4, 0x1004429C8, 0x1004429CC),
        border=0x1004429EC,
        border_old=0xFD44D503,
        numalpha=0x10025837C,
        inset=0x10044287C,
        spacing=0x100442910,
        tables=dict(
            bar=0x101C6D1C8, sel=0x101C6D200, body=0x101C6D238,
            num=0x101C6D270, numw=0x101C6D2A8, focus=0x101C6D2E0,
            outer=0x101C6D318,
        ),
    ),
    "13699": dict(
        background=(0x10044CA68, 0x10044CA6C, 0x10044CA70),
        border=0x10044CA90,
        border_old=0xFD46D503,
        numalpha=0x100262334,
        inset=0x10044C920,
        spacing=0x10044C9B4,
        tables=dict(
            bar=0x101C79638, sel=0x101C79670, body=0x101C796A8,
            num=0x101C796E0, numw=0x101C79718, focus=0x101C79750,
            outer=0x101C79788,
        ),
    ),
}


def fail(message):
    raise SystemExit(f"错误: {message}")


def vfp_expand(imm8):
    a, b, c, frac = imm8 >> 7, (imm8 >> 6) & 1, (imm8 >> 4) & 3, imm8 & 15
    exp = ((1 - b) << 10) | ((0xFF if b else 0) << 2) | c
    bits = (a << 63) | (exp << 52) | (frac << 48)
    return struct.unpack("<d", struct.pack("<Q", bits))[0]


def fmov(register, value):
    for imm8 in range(256):
        if vfp_expand(imm8) == value:
            return 0x1E601000 | (imm8 << 13) | register
    fail(f"{value} 无法编码为 fmov 立即数")


def movz_double(register, value):
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    if bits & 0xFFFFFFFFFFFF:
        fail(f"{value} 无法用单条 movz 表示")
    return 0xD2E00000 | ((bits >> 48) << 5) | register


def arm64_slice_offset(file_obj):
    file_obj.seek(0)
    magic, count = struct.unpack(">II", file_obj.read(8))
    if magic != 0xCAFEBABE:
        fail("不是 universal 二进制")
    for _ in range(count):
        cputype, _subtype, offset, _size, _align = struct.unpack(">iiIII", file_obj.read(20))
        if cputype == CPU_TYPE_ARM64:
            return offset
    fail("找不到 arm64 架构")


def detect_variant(file_obj, slice_offset):
    for build, variant in VARIANTS.items():
        file_obj.seek(slice_offset + variant["tables"]["bar"] - TEXT_BASE)
        values = struct.unpack("<7d", file_obj.read(56))
        if list(values) == [float(x) for x in ORIGINAL_TABLES["bar"]]:
            return build, variant
    fail("找不到受支持的 Chatterfly 版本（支持 build 13685 和 13699）")


def main():
    if len(sys.argv) < 2:
        fail("用法: patch.py <Chatterfly 二进制> [key=value ...]")
    cfg = dict(DEFAULTS)
    for argument in sys.argv[2:]:
        key, separator, value = argument.partition("=")
        if not separator or key not in cfg:
            fail(f"参数无效 {argument}，可用参数: {', '.join(cfg)}")
        cfg[key] = float(value)

    with open(sys.argv[1], "r+b") as file_obj:
        slice_offset = arm64_slice_offset(file_obj)
        build, variant = detect_variant(file_obj, slice_offset)

        def offset(virtual_address):
            return slice_offset + virtual_address - TEXT_BASE

        writes = []

        def word(virtual_address, expected, replacement):
            file_obj.seek(offset(virtual_address))
            current = struct.unpack("<I", file_obj.read(4))[0]
            if current != expected:
                fail(f"{virtual_address:#x} 处是 {current:#010x}，版本不符或已经打过补丁")
            writes.append((offset(virtual_address), struct.pack("<I", replacement)))

        for register, virtual_address in enumerate(variant["background"]):
            word(virtual_address, fmov(register, 1.0), fmov(register, cfg["bg"]))
        word(variant["border"], variant["border_old"], fmov(3, cfg["border"]))
        word(variant["numalpha"], 0xFD44D103, fmov(3, cfg["numalpha"]))
        word(variant["inset"], movz_double(22, 4.0), movz_double(22, cfg["inset"]))
        word(variant["spacing"], fmov(3, 23.0), fmov(3, cfg["space"]))

        for key, expected in ORIGINAL_TABLES.items():
            file_obj.seek(offset(variant["tables"][key]))
            current = list(struct.unpack("<7d", file_obj.read(56)))
            if current != [float(x) for x in expected]:
                fail(f"尺寸表 {key} 为 {current}，版本不符或已经打过补丁")

        selection = ORIGINAL_TABLES["sel"]
        new_tables = dict(
            bar=[size + cfg["barpad"] for size in selection],
            outer=[(size + cfg["barpad"]) / 2 for size in selection],
            focus=[size / 2 for size in selection],
            num=[round(size * cfg["numscale"] * 2) / 2 for size in ORIGINAL_TABLES["body"]],
            numw=[size + cfg["numw"] for size in ORIGINAL_TABLES["numw"]],
        )
        for key, values in new_tables.items():
            writes.append((offset(variant["tables"][key]), struct.pack("<7d", *values)))

        for position, data in writes:
            file_obj.seek(position)
            file_obj.write(data)

    print(f"已应用 build {build} 补丁: " + ", ".join(f"{key}={value:g}" for key, value in cfg.items()))


if __name__ == "__main__":
    main()
