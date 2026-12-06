#!/usr/bin/env python3
"""删除 sgm415xx.h 里重复定义的 enum attach_type。

背景（构建 #22 的真实报错）：

  drivers/power/supply/sgm415xx.h:70:6: error: redefinition of 'attach_type'
  drivers/power/supply/sgm415xx.h:71:2: error: redefinition of enumerator 'ATTACH_TYPE_NONE'
  ...
  make[3]: *** [scripts/Makefile.build:273: drivers/power/supply/mtk_charger_intf.o] Error 1

原因是两边各定义了一份同名 enum：

  drivers/power/supply/mtk_charger.h:663   enum attach_type { ... ATTACH_TYPE_MAX };
  drivers/power/supply/sgm415xx.h:70       enum attach_type { ... };   <-- 重复

mtk_charger_intf.c 的 include 顺序是 "mtk_charger.h" -> "sgm415xx.h"，
第二份直接把第一份覆盖掉，clang 21 判为 redefinition（C 里 enum tag
重定义是硬错误，不是 warning，所以 -Wno-error 也压不住）。

sgm415xx.h 那份只是 mtk_charger.h 的子集（少了 ATTACH_TYPE_MAX），
而 sgm415xx.c 里实际只用到 ATTACH_TYPE_NONE 和 ATTACH_TYPE_TYPEC
（第 1689、1890 行），两个都在 mtk_charger.h 里有。sgm415xx.c 自己
也是先 include "mtk_charger.h"（第 31 行）再用，所以删掉这份完全安全。

用法:
  patch_attach_type.py <sgm415xx.h>
"""
import sys

MARK = "/* ZPD1203: enum attach_type removed (provided by mtk_charger.h) */"


def find_block(lines):
    """返回 (start, end) 行号区间，含 enum 及其前置注释块。"""
    start = None
    for i, line in enumerate(lines):
        if "enum attach_type" in line and "{" in line:
            start = i
            break
    if start is None:
        return None

    # 往前吃掉紧邻的注释行（连续以 * 或 /* 开头、以 */ 结尾的行）
    j = start - 1
    while j >= 0:
        s = lines[j].strip()
        if s.endswith("*/"):
            # 找到这块注释的开头
            k = j
            while k >= 0 and "/*" not in lines[k]:
                k -= 1
            if k < 0:
                break
            j = k - 1
            continue
        break
    begin = j + 1

    end = start
    while end < len(lines) and "};" not in lines[end]:
        end += 1
    if end >= len(lines):
        return None
    return begin, end


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: patch_attach_type.py <sgm415xx.h>", file=sys.stderr)
        return 2

    path = sys.argv[1]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()

    if any(MARK in l for l in lines):
        print("[i] %s 已打过补丁，跳过" % path)
        return 0

    block = find_block(lines)
    if block is None:
        print("[i] %s 里没有 enum attach_type，无需修改" % path)
        return 0

    begin, end = block
    removed = end - begin + 1
    new = lines[:begin] + [MARK] + lines[end + 1:]

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(new) + "\n")

    print("[ok] %s: 删掉第 %d-%d 行（%d 行）重复的 enum attach_type"
          % (path, begin + 1, end + 1, removed))
    print("     attach_type 由 mtk_charger.h 提供（含 ATTACH_TYPE_MAX）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
