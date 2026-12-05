#!/usr/bin/env python3
"""给 sgm415xx.c 打补丁，让它在 5.10 内核上能编译链接通过。

问题（静态分析发现，不是猜的）：

  sgm415xx.c 第 40-41 行无条件声明：
      extern void Charger_Detect_Init(void);
      extern void Charger_Detect_Release(void);

  第 968、1060、1694、1742 行无条件调用它们。

  这两个函数是 4.19 MTK 内核 drivers/power/supply/mediatek/charger/
  里提供的（原厂 4.19 内核镜像里能搜到这两个符号），但开源 5.10 仓库
  的 drivers/power/supply/ 下**没有任何文件定义它们**。
  GitHub 代码搜索确认 total_count=0。

  5.10 的等价实现是 mtk_chg_type_det.c 里的 BC1.2 检测流程
  （通过 power_supply_set_property 走 "primary_chg" / "sgm4154x-charger"），
  不需要单独的 Init/Release 引脚控制。

所以补一个空实现即可：4.19 里它们是让 AP 接管/释放 BC1.2 检测引脚，
5.10 由 mtk_chg_type_det 自己管，这里什么都不做是正确的。

用法:
  patch_sgm.py <sgm415xx.c>
"""
import re
import sys

STUB = '''
/*
 * ZPD1203 5.10 兼容桩
 *
 * 下面两个函数在 4.19 的 MTK charger 目录里由 AP 侧提供，负责让 AP
 * 接管 / 释放 BC1.2 检测引脚。开源 5.10 仓库里没有它们的定义
 * （drivers/power/supply/ 全目录搜索为 0），取而代之的是
 * mtk_chg_type_det.c 走 power_supply_set_property 自己管理 BC1.2。
 *
 * 不补这两个符号，sgm415xx.o 链接时会报 undefined reference。
 * 空实现在语义上是正确的：5.10 不需要 AP 手动抢引脚。
 */
void Charger_Detect_Init(void)
{
	pr_info("%s: 5.10 framework handles BC1.2 detection, no-op\\n", __func__);
}
EXPORT_SYMBOL_GPL(Charger_Detect_Init);

void Charger_Detect_Release(void)
{
	pr_info("%s: 5.10 framework handles BC1.2 detection, no-op\\n", __func__);
}
EXPORT_SYMBOL_GPL(Charger_Detect_Release);
'''


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: patch_sgm.py <sgm415xx.c>", file=sys.stderr)
        return 2

    path = sys.argv[1]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    # 已经打过就跳过
    if "ZPD1203 5.10 兼容桩" in src:
        print(f"[i] {path} 已打过补丁，跳过")
        return 0

    # 把 extern 声明从无条件改成有条件下（保留原声明位置不动，
    # 只是把桩放在文件末尾，避免影响其它代码）
    # 找插入点：最后一个函数之后、module_init 之前比较安全，
    # 但更稳妥是放在第一个 #include 块之后。
    m = re.search(r"^#include[^\n]*\n(?:(?!^#include)[\s\S])*?\n(?=\S)", src, re.MULTILINE)
    # 简化：插在 "sgm415xx.c" 第一个函数定义之前，找 "static " 或 "/****"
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

    print(f"[ok] 已给 {path} 注入 Charger_Detect_Init/Release 桩")
    print(f"     注入点偏移 {pos}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
