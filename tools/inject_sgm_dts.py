#!/usr/bin/env python3
"""把 sgm41510 节点注入 mt6768-zpd1203-minimal.dts，并处理 i2c5 总线。

要做三件事：

1. 在 minimal.dts 的 include 列表后面加一行 #include "zpd1203-sgm41510.dtsi"
   （该文件由 gen_sgm_dtsi.py 生成，内容来自原厂 DTB）

2. 确认 i2c5 控制器是 enabled。原厂 boot_0.dts 里 i2c5 是 okay 的，
   但 minimal.dts 没显式打开。没有 status="okay" 的话子设备不会 probe。

3. 原厂节点有 `charger = <&sgm41510>` 自引用和 `interrupt-parent`，
   驱动 probe 会去找 interrupt。如果 irq-gpio 配了但 interrupts 没配，
   驱动会走 gpio_to_irq 回退，一般没问题。

用法: inject_sgm_dts.py <minimal.dts> <dtsi 源文件>
"""
import os
import shutil
import sys

INCLUDE_LINE = '#include "zpd1203-sgm41510.dtsi"'
I2C5_ENABLE = """
/*
 * i2c5 是 sgm41510 所在的总线（原厂 boot_0.dts 里 status = "okay"）。
 * minimal.dts 没有显式打开它，不打开的话子设备不会被 probe。
 */
&i2c5 {
	status = "okay";
};
"""


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: inject_sgm_dts.py <minimal.dts> <dtsi>", file=sys.stderr)
        return 2

    dts_path = sys.argv[1]
    dtsi_src = sys.argv[2]

    with open(dts_path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    if INCLUDE_LINE in src:
        print(f"[i] {dts_path} 已注入过，跳过")
        return 0

    if not os.path.exists(dtsi_src):
        print(f"[x] dtsi 不存在: {dtsi_src}", file=sys.stderr)
        return 1

    # 1. 找到最后一个 #include，在它后面插入
    lines = src.splitlines()
    last_inc = -1
    for i, l in enumerate(lines):
        if l.lstrip().startswith("#include"):
            last_inc = i

    if last_inc < 0:
        print("[x] 找不到 #include 行", file=sys.stderr)
        return 1

    lines.insert(last_inc + 1, INCLUDE_LINE)

    # 2. 追加 i2c5 enable（放在文件末尾，作为 override）
    body = "\n".join(lines)
    body = body.rstrip() + "\n" + I2C5_ENABLE

    with open(dts_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)

    print(f"[ok] {dts_path}")
    print(f"     在 include 第 {last_inc + 1} 行后插入 {INCLUDE_LINE}")
    print(f"     文件末尾追加 &i2c5 {{ status = \"okay\"; }}")

    # 3. 把 dtsi 复制到 dts 同目录，让 #include 能找到
    dst = os.path.join(os.path.dirname(dts_path), os.path.basename(dtsi_src))
    if os.path.abspath(dtsi_src) != os.path.abspath(dst):
        shutil.copyfile(dtsi_src, dst)
        print(f"     复制 {dtsi_src} -> {dst}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
