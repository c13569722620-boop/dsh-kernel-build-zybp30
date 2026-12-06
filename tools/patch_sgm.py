#!/usr/bin/env python3
"""给 sgm415xx.c 补 Charger_Detect_Init / Charger_Detect_Release 的处理。

历史坑（构建 #22 / #23 两次踩到）：

  sgm415xx.c 第 40-41 行无条件声明：
      extern void Charger_Detect_Init(void);
      extern void Charger_Detect_Release(void);
  第 968、1060、1694、1742 行无条件调用。

  #22 时的判断是"drivers/power/supply/ 下搜不到定义 -> 必须补桩"，
  于是在 sgm415xx.c 里塞了两个空实现。结果 #23 在 vmlinux 链接阶段挂掉：

      ld.lld: error: duplicate symbol: Charger_Detect_Init
      >>> defined at musb_core.c:3126 (drivers/misc/mediatek/usb20/musb_core.c)
      >>> defined at sgm415xx.c:47 (drivers/power/supply/sgm415xx.c)

  说明驱动树里**本来就有**实现，只是在 drivers/misc/mediatek/usb20/
  而不是 drivers/power/supply/。它们是真实实现，不是可替代的空桩：

      drivers/misc/mediatek/usb20/musb_core.c:3125
      void Charger_Detect_Init(void)
      {
          usb_prepare_enable_clock(true);
          udelay(50);
          phy_set_mode_ext(glue->phy, PHY_MODE_USB_DEVICE, PHY_MODE_BC11_SW_SET);
          usb_prepare_enable_clock(false);
      }
      EXPORT_SYMBOL(Charger_Detect_Init);      <- 已导出，用到的就是它

所以正确做法是：**先全树搜实现，有就不动**。真的没有时才补桩。

用法:
  patch_sgm.py <sgm415xx.c> [<srctree>]
"""
import os
import re
import sys

STUB = r'''
/*
 * ZPD1203 5.10 兼容桩
 *
 * 这两个函数在 4.19 的 MTK charger 目录里由 AP 侧提供，负责让 AP
 * 接管 / 释放 BC1.2 检测引脚。只有在整棵驱动树里确实找不到实现时
 * 才补这个空桩，避免和 musb_core.c 里的真实实现重复定义
 * （ld.lld: duplicate symbol）。
 *
 * 5.10 的 BC1.2 由 mtk_chg_type_det.c 走 power_supply_set_property
 * 自己管理，空实现在语义上是正确的。
 */
void Charger_Detect_Init(void)
{
	pr_info("%s: 5.10 framework handles BC1.2 detection, no-op\n", __func__);
}
EXPORT_SYMBOL_GPL(Charger_Detect_Init);

void Charger_Detect_Release(void)
{
	pr_info("%s: 5.10 framework handles BC1.2 detection, no-op\n", __func__);
}
EXPORT_SYMBOL_GPL(Charger_Detect_Release);
'''

DEF_RE = re.compile(r"^\s*(?:(?:void|int|static)\s+)*Charger_Detect_(?:Init|Release)\s*\([^)]*\)\s*\{", re.M)


def find_definitions(srctree):
    """全树查找 Charger_Detect_Init/Release 的实现（带函数体的定义）。"""
    hits = []
    skip_dirs = {'.git', 'Documentation', 'tools', 'scripts', 'usr'}
    for root, dirs, files in os.walk(srctree):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            if not fn.endswith('.c'):
                continue
            p = os.path.join(root, fn)
            # sgm415xx.c 自己只有 extern 声明，不会命中 DEF_RE
            try:
                src = open(p, encoding='utf-8', errors='replace').read()
            except Exception:
                continue
            for m in DEF_RE.finditer(src):
                line = src.count('\n', 0, m.start()) + 1
                hits.append('%s:%d' % (os.path.relpath(p, srctree), line))
    return hits


MARK = "ZPD1203 5.10 兼容桩"


def remove_stub(src):
    """把本脚本此前注入的桩整块删掉，返回 (新内容, 是否删了)。"""
    i = src.find("/*")
    while i != -1:
        j = src.find("*/", i)
        if j == -1:
            break
        if MARK in src[i:j]:
            start = i
            # 注入时前面多腾了一个空行，清理时一并收掉，
            # 这样清理后和原文件逐字节一致（可反复运行）。
            if start >= 2 and src[start - 1] == '\n' and src[start - 2] == '\n':
                start -= 1
            # 块注释后面紧跟的就是那两段函数 + EXPORT_SYMBOL_GPL
            end = j + 2
            for _ in range(2):
                k = src.find("}", end)
                if k == -1:
                    break
                # 吞掉 } 之后可能的 EXPORT_SYMBOL_GPL(...);
                e = k + 1
                tail = src[e:e + 200]
                m = re.match(r"\s*\nEXPORT_SYMBOL_GPL\(Charger_Detect_\w+\);\s*\n", tail)
                end = e + (m.end() if m else 0)
            return src[:start] + src[end:], True
        i = src.find("/*", j)
    return src, False


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: patch_sgm.py <sgm415xx.c> [<srctree>]", file=sys.stderr)
        return 2

    path = sys.argv[1]
    srctree = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    # 先看整棵树里有没有真实现（排除本文件）
    hits = [h for h in find_definitions(srctree) if os.path.normpath(h.split(':')[0]) != os.path.normpath(path)]
    if hits:
        print("[ok] 驱动树里已有 Charger_Detect_Init/Release 实现，不需要补桩：")
        for h in hits[:6]:
            print("     " + h)
        if MARK in src:
            src, removed = remove_stub(src)
            if removed:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(src)
                print("[+] 已清理 %s 里的旧桩（否则和真实现重复定义）" % path)
            else:
                print("[!] %s 里有桩标记但删不掉，请手工检查" % path)
                return 1
        return 0

    print("[!] 整树没找到实现，补空桩")
    if 'ZPD1203 5.10 兼容桩' in src:
        print("[i] %s 已打过补丁，跳过" % path)
        return 0

    anchors = [
        "/**********************************************************\n *\n *   [I2C Slave Setting]",
        "static struct",
        "static int",
    ]
    pos = -1
    for a in anchors:
        p = src.find(a)
        if p > 0:
            pos = p
            break

    if pos < 0:
        print("[x] 找不到插入点", file=sys.stderr)
        return 1

    new = src[:pos] + STUB + "\n" + src[pos:]

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)

    print("[ok] 已给 %s 注入桩，注入点偏移 %d" % (path, pos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
