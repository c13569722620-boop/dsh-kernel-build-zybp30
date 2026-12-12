import os
import re
import sys

STUB_MARK = "ZPD1203: aee RT monitor stub"

# C 源码里的换行转义用占位符拼出来，避免任何一层转义把它变成真实换行。
_NL = chr(92) + "n"

STUB = """
/*
 * ZPD1203: aee RT monitor stub
 *
 * mtk_charger.c:4938 在 mmi.factory_mode && event == SYS_POWER_OFF 时调用
 * aee_kernel_RT_Monitor_api_factory()，声明在 mtk_charger.h:661。
 *
 * 这个符号属于 MTK 闭源 aee 模块，整个开源 5.10 树里搜不到任何实现
 * （GitHub code search total_count=0），也没有对应的 Kconfig 开关。
 * 不补就会在 vmlinux 链接阶段报 undefined symbol。
 *
 * 空实现是安全的：该调用点只在工厂模式关机时触发，用于让 aee 记录
 * 掉电原因，普通用户场景永远走不到。
 */
void aee_kernel_RT_Monitor_api_factory(void)
{
\tpr_info("%s: aee RT monitor not available in this tree, no-op@NL@",
\t\t__func__);
}
EXPORT_SYMBOL_GPL(aee_kernel_RT_Monitor_api_factory);
"""

STUB = STUB.replace("@NL@", _NL)


def find_aee_definitions(srctree):
    """全树查找 aee_kernel_RT_Monitor_api_factory 的带函数体定义。"""
    hits = []
    pat = re.compile(
        r"^\s*(?:(?:void|int|static)\s+)*aee_kernel_RT_Monitor_api_factory\s*"
        r"\([^)]*\)\s*\{", re.M)
    for root, dirs, files in os.walk(srctree):
        dirs[:] = [d for d in dirs if d not in {'.git', 'Documentation', 'tools', 'scripts', 'monitor_hang'}]
        for fn in files:
            if not fn.endswith('.c'):
                continue
            p = os.path.join(root, fn)
            try:
                src = open(p, encoding='utf-8', errors='replace').read()
            except Exception:
                continue
            for m in pat.finditer(src):
                hits.append('%s:%d' % (os.path.relpath(p, srctree),
                                       src.count(chr(10), 0, m.start()) + 1))
    return hits


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: patch_charger_link.py <srctree>", file=sys.stderr)
        return 2

    srctree = sys.argv[1]
    target = os.path.join(srctree, 'drivers/power/supply/mtk_charger_intf.c')
    if not os.path.exists(target):
        print("[x] 找不到 %s" % target, file=sys.stderr)
        return 1

    src = open(target, encoding='utf-8', errors='replace').read()
    rel = os.path.relpath(target, srctree)
    # 只认"真实现"，排除本脚本自己注入的桩
    hits = [h for h in find_aee_definitions(srctree)
            if os.path.normpath(h.split(':')[0]) != os.path.normpath(rel)]

    if hits:
        print("[ok] aee_kernel_RT_Monitor_api_factory 已有实现，不补桩：")
        for h in hits[:5]:
            print("     " + h)
        if STUB_MARK in src:
            print("[!] mtk_charger_intf.c 里残留旧桩，需手工清理")
            return 1
        return 0

    if STUB_MARK in src:
        print("[i] 已打过 aee 桩，跳过")
        return 0

    # 桩放在文件末尾（module_init/module_exit 之前）
    anchor = 'static int __init mtk_charger_intf_init(void)'
    pos = src.find(anchor)
    if pos < 0:
        pos = src.find('module_init')
    if pos < 0:
        pos = len(src)

    new = src[:pos] + STUB + chr(10) + src[pos:]
    with open(target, 'w', encoding='utf-8', newline=chr(10)) as f:
        f.write(new)

    print("[ok] 已给 %s 注入 aee RT monitor 空桩（偏移 %d）" % (target, pos))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
