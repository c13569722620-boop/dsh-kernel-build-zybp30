#!/usr/bin/env python3
"""把原厂 DTB 里的 sgm41510 节点转成可直接 include 的 DTS 片段。

原厂节点在 /i2c5@11016000/sgm41510@6B，phandle 已解析：
  charger          = <0x3a>         -> 自引用，换成 &sgm41510 会循环，直接给 phandle
  sgm,irq-gpio     = <0x20 0x1a 0>  -> &pio 26 GPIO_ACTIVE_HIGH
  sgm,chg-en-gpio  = <0x20 0xa6 0>  -> &pio 166 GPIO_ACTIVE_HIGH
  io-channels      = <0x2a 0x4>     -> &auxadc 4

另外补 bc12_sel = <2>，让 mtk_chg_type_det.c 走 MTK_CTD_BY_EXTCHG 分支，
去 power_supply_get_by_name("sgm4154x-charger")，而不是默认的主 PMIC。
（枚举见 mtk_chg_type_det.c:53-57：SUBPMIC=0, MAINPMIC=1, EXTCHG=2）

用法: gen_sgm_dtsi.py [输出路径] [原厂 boot.img 路径]

原厂 boot.img 默认用仓库根目录的 boot_a.img（与设备上的原厂镜像
 sha256 一致：32b3a00f...），CI 上直接就能跑。
"""
import os
import struct
import sys

# 默认用仓库里的 boot_a.img，CI 和本地都能用
# scripts/ 的上一级就是仓库根目录（kbuild510/），boot_a.img 在那里
_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_STOCK = os.path.normpath(os.path.join(_HERE, "..", "boot_a.img"))

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "zpd1203-sgm41510.dtsi")
STOCK = sys.argv[2] if len(sys.argv) > 2 else _DEFAULT_STOCK

def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]

def get_fdt(p):
    d = open(p, "rb").read()
    pg = u32(d, 36); ks = u32(d, 8); rs = u32(d, 16); ds = u32(d, 1648)
    al = lambda n: ((n + pg - 1) // pg) * pg if n else 0
    off = pg + al(ks) + al(rs)
    raw = d[off:off + ds]
    if struct.unpack(">I", raw[:4])[0] == 0xd7b7ab1e:
        dsz, doff = struct.unpack(">II", raw[32:40])
        return raw[doff:doff + dsz]
    return raw

def walk(fdt):
    off_struct = struct.unpack(">I", fdt[8:12])[0]
    off_strings = struct.unpack(">I", fdt[12:16])[0]
    size_strings = struct.unpack(">I", fdt[32:36])[0]
    strings = fdt[off_strings:off_strings + size_strings]

    def sn(o):
        e = strings.find(b"\x00", o)
        return strings[o:e].decode("ascii", "replace")

    pos = off_struct
    path = []
    out = []
    while pos < len(fdt) - 4:
        tok = struct.unpack(">I", fdt[pos:pos + 4])[0]
        pos += 4
        if tok == 1:
            e = fdt.find(b"\x00", pos)
            path.append(fdt[pos:e].decode("ascii", "replace"))
            pos = (e + 4) & ~3
        elif tok == 2:
            if path:
                path.pop()
        elif tok == 3:
            ln, no = struct.unpack(">II", fdt[pos:pos + 8])
            pos += 8
            pn = sn(no)
            val = fdt[pos:pos + ln]
            pos = (pos + ln + 3) & ~3
            out.append(("/" + "/".join(p for p in path if p), pn, val))
        elif tok == 4:
            pass
        elif tok == 9:
            break
    return out


fdt = get_fdt(STOCK)
props = walk(fdt)
node = "/i2c5@11016000/sgm41510@6B"

# 收集，按需要的格式输出
want = [
    ("status", None),
    ("compatible", None),
    ("reg", None),
    ("charger_name", None),
    ("bootmode", None),
    ("sgm,irq-gpio", "&pio"),
    ("sgm,chg-en-gpio", "&pio"),
    ("io-channels", "&auxadc"),
    ("io-channel-names", None),
    ("sgm,charge-current", None),
    ("sgm,battery-regulation-voltage", None),
    ("sgm,termination-current", None),
    ("sgm,precharge-current", None),
    ("sgm,minimum-sys-voltage", None),
    ("sgm,boost-voltage", None),
    ("sgm,boost-max-current", None),
    ("sgm,thermal-regulation-threshold", None),
    ("sgm,en-ilim", None),
    ("sgm,boost-low-freq", None),
]

vals = {}
for p, pn, val in props:
    if p == node:
        vals[pn] = val

lines = []
lines.append("// SPDX-License-Identifier: GPL-2.0")
lines.append("/*")
lines.append(" * ZPD1203 sgm41510 充电 IC 节点")
lines.append(" *")
lines.append(" * 全部数值从原厂 boot_a.img 的 DTB (/i2c5@11016000/sgm41510@6B)")
lines.append(" * 原样提取，未做任何改动。phandle 已解析成 label 引用：")
lines.append(" *   sgm,irq-gpio    <0x20 0x1a 0x0> -> &pio 26  GPIO_ACTIVE_HIGH")
lines.append(" *   sgm,chg-en-gpio <0x20 0xa6 0x0> -> &pio 166 GPIO_ACTIVE_HIGH")
lines.append(" *   io-channels     <0x2a 0x4>      -> &auxadc 4")
lines.append(" *")
lines.append(" * bc12_sel = <2> 让 mtk_chg_type_det.c 走 MTK_CTD_BY_EXTCHG 分支，")
lines.append(" * 去 power_supply_get_by_name(\"sgm4154x-charger\")，")
lines.append(" * 而不是默认的 MTK_CTD_BY_MAINPMIC -> \"primary_chg\"。")
lines.append(" * 枚举顺序见 mtk_chg_type_det.c:53-57: SUBPMIC=0, MAINPMIC=1, EXTCHG=2")
lines.append(" */")
lines.append("")
lines.append("&i2c5 {")
lines.append("\t/*")
lines.append("\t * 原厂 boot_a.img 的 i2c5 是 400kHz（clock-frequency = 0x61a80），")
lines.append("\t * 但 mt6370.dtsi 把这条总线改成了 1MHz。SGM41510 的 i2c 上限就是")
lines.append("\t * 400kHz，跑 1MHz 会通信失败，所以这里显式改回来。")
lines.append("\t * clock-div 也按原厂设成 5。")
lines.append("\t */")
lines.append("\tclock-frequency = <400000>;")
lines.append("\tclock-div = <5>;")
lines.append("\tstatus = \"okay\";")
lines.append("")
lines.append("\tsgm41510: sgm41510@6b {")

def emit(name, val, prefix=None):
    """把 FDT 属性值转成 DTS 语法。

    !! FDT 里的 cell 是大端序 !!
    struct 段存的是 big-endian u32，用 <I 解出来会是 0x6b000000 这种错的。
    上面那版就是栽在这里：reg 变成 <0x6b000000>，
    sgm,irq-gpio 变成 &pio 436207616。全部用 >I 才对。
    """
    if name == "compatible":
        items = [x.decode() for x in val.split(b"\x00") if x]
        return '"' + '", "'.join(items) + '"'
    if name in ("status", "charger_name", "io-channel-names"):
        return '"%s"' % val.split(b"\x00")[0].decode()
    if name in ("sgm,irq-gpio", "sgm,chg-en-gpio"):
        arr = [struct.unpack(">I", val[i:i + 4])[0] for i in range(0, len(val), 4)]
        # arr = [phandle, gpio_number, flag]
        gpio = arr[1]
        flag = arr[2]
        fl = "GPIO_ACTIVE_HIGH" if flag == 0 else (
            "GPIO_ACTIVE_LOW" if flag == 1 else "GPIO_ACTIVE_HIGH")
        # 必须用尖括号包起来：phandle + cell 数组属于 < > 语法，
        # 写成 "= &pio 26 GPIO_ACTIVE_HIGH" 会报
        #   syntax error at 34.23-25  (dtc 在第 23 列那个 & 上卡住)
        return "<%s %d %s>" % (prefix, gpio, fl)
    if name == "io-channels":
        arr = [struct.unpack(">I", val[i:i + 4])[0] for i in range(0, len(val), 4)]
        return "<%s %d>" % (prefix, arr[1])
    # 普通 cell
    if len(val) == 4:
        return "<0x%x>" % struct.unpack(">I", val)[0]
    if len(val) == 8:
        a, b = struct.unpack(">II", val)
        return "<0x%x 0x%x>" % (a, b)
    if len(val) % 4 == 0 and len(val) <= 32:
        arr = [struct.unpack(">I", val[i:i + 4])[0] for i in range(0, len(val), 4)]
        return "<" + " ".join("0x%x" % x for x in arr) + ">"
    try:
        s = val.split(b"\x00")[0].decode("ascii")
        if s and all(32 <= ord(c) < 127 for c in s):
            return '"%s"' % s
    except Exception:
        pass
    return "<" + " ".join("0x%02x" % b for b in val) + ">"

for name, prefix in want:
    if name not in vals:
        continue
    v = emit(name, vals[name], prefix)
    lines.append("\t\t%-36s = %s;" % (name, v))

# bc12_sel 原厂节点里没有，是 5.10 CTD 驱动新增的
lines.append("")
lines.append("\t\t/* 5.10 CTD 驱动新增：走外部充电 IC 分支 */")
lines.append("\t\t%-36s = <2>;" % "bc12_sel")

lines.append("\t};")
lines.append("};")

txt = "\n".join(lines) + "\n"

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)

print(f"[ok] 写入 {OUT}")
print(f"     {len(txt)} 字节, {len(lines)} 行")
