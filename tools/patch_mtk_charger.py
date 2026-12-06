#!/usr/bin/env python3
"""修 mtk_charger.c 里 Motorola 移植代码的编译错误。

已确认的错误（来自 CI 构建 #22 的编译器输出）：

  drivers/power/supply/mtk_charger.c:3483:8:
      error: type specifier missing, defaults to 'int' [-Werror,-Wimplicit-int]

  源码第 3483 行写的是：
      static mmi_get_battery_age(void)
  缺了返回类型。clang 21 在 -Werror 下把 implicit-int 当硬错误。
  函数体最后 return 的是 int（100、age 之类），所以补 static int 是对的。

顺带扫一遍同文件里其它"static 后面直接跟函数名"的写法，
但只改确认有问题的，避免误伤 DEVICE_ATTR_* 这类宏。

用法: patch_mtk_charger.py <mtk_charger.c>
"""
import re
import sys

# 缺返回类型的具体行（函数名 -> 正确返回类型）
KNOWN = {
    "mmi_get_battery_age": "int",
}

# 合法返回类型（出现这些就不用改）
VALID_TYPES = {
    "int", "void", "bool", "char", "long", "short", "unsigned", "signed",
    "struct", "const", "ssize_t", "size_t", "u8", "u16", "u32", "u64",
    "s8", "s16", "s32", "s64", "enum", "union", "inline", "static",
    "register", "extern", "volatile", "__init", "__exit",
}


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: patch_mtk_charger.py <mtk_charger.c>", file=sys.stderr)
        return 2

    path = sys.argv[1]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    changed = []
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)static\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", line)
        if not m:
            continue
        indent, name = m.group(1), m.group(2)

        # 是宏（全大写）就跳过
        if name.isupper():
            continue
        # 名字里没有下划线且很短，可能是宏
        if name.startswith("DEVICE_ATTR") or name.startswith("MODULE_"):
            continue

        rtype = KNOWN.get(name)
        if rtype is None:
            # 未知情况，只报告不改
            print(f"[?] {path}:{i+1}  static {name}(...) 可能缺返回类型，未自动修改")
            continue

        lines[i] = "%sstatic %s %s(" % (indent, rtype, name) + line[m.end():]
        changed.append((i + 1, name, rtype))

    if not changed:
        print(f"[i] {path} 无需修改")
        return 0

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)

    for lineno, name, rtype in changed:
        print(f"[ok] {path}:{lineno}  static {name}( -> static {rtype} {name}(")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
