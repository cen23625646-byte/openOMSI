#!/usr/bin/env python3
"""把 openOMSI 的 Apple 端最低系统版本从 iOS 18 降到 iOS 17。

在仓库根目录运行：
    python3 scripts/patch-ios17.py            # 直接改
    python3 scripts/patch-ios17.py --check    # 只检查，不写盘
    python3 scripts/patch-ios17.py --root ../openOMSI

改四处：
  1. apple/project.yml            deploymentTarget iOS 18.0 -> 17.0
  2. scripts/build-apple.sh       两个 IPHONEOS_DEPLOYMENT_TARGET=18.0
  3. 三处 .onGeometryChange(....)  (iOS 18 API) -> GeometryReader + task(id:)
  4. 一处 .presentationSizing(.page) (iOS 18 API) -> .presentationDetents([.large])

脚本是幂等的：已经改过的文件会被跳过。
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

GEOMETRY_OLD = ".onGeometryChange(for: CGFloat.self) { $0.size.width } action: { width = $0 }"
GEOMETRY_RE = re.compile(r"^([ \t]*)" + re.escape(GEOMETRY_OLD) + r"[ \t]*$", re.M)


def geometry_new(indent: str) -> str:
    pad = indent
    return (
        f"{pad}.background {{\n"
        f"{pad}    GeometryReader {{ proxy in\n"
        f"{pad}        Color.clear.task(id: proxy.size.width) {{ width = proxy.size.width }}\n"
        f"{pad}    }}\n"
        f"{pad}}}"
    )


# (文件, 原文, 新文, 期望出现次数)
SIMPLE = [
    ("apple/project.yml", 'iOS: "18.0"', 'iOS: "17.0"', 1),
    (
        "scripts/build-apple.sh",
        "IPHONEOS_DEPLOYMENT_TARGET=18.0",
        "IPHONEOS_DEPLOYMENT_TARGET=17.0",
        2,
    ),
    (
        "apple/Shared/Views/LauncherRoot.swift",
        ".presentationSizing(.page)",
        ".presentationDetents([.large])",
        1,
    ),
]

SWIFT_FILES = [
    "apple/Shared/Pages/OtherPages.swift",
    "apple/Shared/Pages/SettingsPage.swift",
    "apple/Shared/Pages/TimetablePage.swift",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".", help="仓库根目录")
    ap.add_argument("--check", action="store_true", help="只检查，不写盘")
    args = ap.parse_args()

    root = pathlib.Path(args.root).resolve()
    if not (root / "apple" / "project.yml").is_file():
        print(f"找不到 {root}/apple/project.yml，这不是 openOMSI 的仓库根目录", file=sys.stderr)
        return 2

    problems: list[str] = []
    changed = 0
    skipped = 0

    def read(path: pathlib.Path) -> str:
        return path.read_text(encoding="utf-8")

    for rel, old, new, expect in SIMPLE:
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: 文件不存在")
            continue
        text = read(path)
        n = text.count(old)
        if n == 0 and new in text:
            print(f"  已改过，跳过：{rel}")
            skipped += 1
            continue
        if n != expect:
            problems.append(f"{rel}: 期望找到 {expect} 处 {old!r}，实际 {n} 处")
            continue
        if not args.check:
            path.write_text(text.replace(old, new), encoding="utf-8")
        print(f"  {rel}: 替换 {n} 处")
        changed += 1

    for rel in SWIFT_FILES:
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: 文件不存在")
            continue
        text = read(path)

        def repl(m: re.Match) -> str:
            return geometry_new(m.group(1))

        new_text, n = GEOMETRY_RE.subn(repl, text)
        if n == 0:
            if ".background {\n" in text and "task(id: proxy.size.width)" in text:
                print(f"  已改过，跳过：{rel}")
                skipped += 1
            else:
                problems.append(f"{rel}: 没找到 .onGeometryChange(... width = $0)")
            continue
        if not args.check:
            path.write_text(new_text, encoding="utf-8")
        print(f"  {rel}: 替换 {n} 处 onGeometryChange")
        changed += 1

    print()
    if problems:
        print("失败，以下地方和预期不符：", file=sys.stderr)
        for p in problems:
            print("  - " + p, file=sys.stderr)
        print(
            "\n多半是上游改了代码。把这段输出发回给帮你写脚本的人，"
            "让它对照最新的 apple/ 目录重新出一版替换。",
            file=sys.stderr,
        )
        return 1

    mode = "检查通过（未写盘）" if args.check else "已写入"
    print(f"{mode}：改了 {changed} 个文件，跳过 {skipped} 个。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
