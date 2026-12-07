"""核对图片作答与作答文件是否对得上。

图片按题号命名（`A2.jpg`、`A2-A4.jpg`、`IMG_20261207_A2.jpg` 均可），
放在作答文件同层的图片目录里。本脚本扫描该目录、从文件名提取题号，
再与作答文件里的题号比对，报出四类问题：

1. 认不出题号的图（不知道该算哪一题）
2. 题号在作答文件里不存在的图（多半是写错号）
3. 同一题号有两张以上图片（不知道以哪张为准）
4. 既没有文字答案、也没有图片的题（漏交）

用法：
    python scripts/check_answer_images.py 单元/U01-xxx/作答-U01.md 单元/U01-xxx/作答-U01-图片
不给目录时，默认取作答文件同层的 `作答-U01-图片`。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

IMAGE_SUFFIX = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".pdf"}
# 作答文件里的题号行，如 **A1**（填步）… 或 **C1-01.**
LABEL = re.compile(r"^\*\*([A-Z]\d+(?:-\d+)?)\*\*")
# 区间必须两端都带字母，否则 C1-01 会被误当成 C1 到 C01 的区间
RANGE = re.compile(r"([A-Z])(\d+)\s*[-~_～至到]\s*([A-Z])(\d+)")
SINGLE = re.compile(r"([A-Z])(\d+(?:-\d+)?)")


def expand(name: str) -> list[str]:
    """从文件名里取出题号，区间展开成逐个题号。"""
    labels: list[str] = []
    rest = name
    for match in RANGE.finditer(name):
        first, low, second, high = match.group(1), int(match.group(2)), match.group(3), int(match.group(4))
        if first != second or not 0 <= high - low <= 30:
            continue
        labels.extend(f"{first}{n}" for n in range(low, high + 1))
        rest = rest.replace(match.group(0), " ")
    for match in SINGLE.finditer(rest):
        labels.append(match.group(1) + match.group(2))
    return labels


def parse_answers(text: str) -> dict[str, str]:
    """题号 → 「答：」后面的内容。"""
    answers: dict[str, str] = {}
    current: str | None = None
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        match = LABEL.match(line)
        if match:
            current = match.group(1)
            answers.setdefault(current, "")
            continue
        if current and line.startswith("答："):
            # 同一题若出现多行「答：」，取第一条非空的，不让空行覆盖已有答案
            value = line[2:].strip()
            if value and not answers.get(current):
                answers[current] = value
    return answers


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("sheet", type=Path, help="作答文件，如 单元/U01-xxx/作答-U01.md")
    parser.add_argument("images", type=Path, nargs="?", help="图片目录，默认取作答文件同层的「作答-XX-图片」")
    args = parser.parse_args()

    sheet = args.sheet
    folder = args.images or sheet.with_name(sheet.stem + "-图片")
    answers = parse_answers(sheet.read_text(encoding="utf-8"))
    if not answers:
        raise SystemExit(f"{sheet} 里没有读到题号，确认它是由 make_answer_sheet.py 生成的")

    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIX) if folder.is_dir() else []

    mapping: dict[str, list[str]] = {}
    unknown: list[str] = []
    for path in files:
        labels = expand(path.stem)
        if not labels:
            unknown.append(path.name)
            continue
        for label in labels:
            mapping.setdefault(label, []).append(path.name)

    stray = {label: names for label, names in mapping.items() if label not in answers}
    repeated = {label: names for label, names in mapping.items() if len(names) > 1}
    # 写了「见图」却没找到图，与完全没答分开报：前者是图没传上来
    missing_image = [label for label, text in answers.items() if "见图" in text and label not in mapping]
    blank = [label for label, text in answers.items() if not text and label not in mapping]

    print(f"作答文件 {sheet.name}：{len(answers)} 题")
    print(f"图片目录 {folder.name}：{len(files)} 张" if files else "图片目录：没有图片")
    print()

    if files:
        for label in answers:
            if label in mapping:
                print(f"  {label}  ← {', '.join(mapping[label])}")
    if unknown:
        print("\n认不出题号的图（文件名里要带题号）：")
        for name in unknown:
            print(f"  {name}")
    if stray:
        print("\n题号在作答文件里不存在（多半是写错号）：")
        for label, names in sorted(stray.items()):
            print(f"  {label}  ← {', '.join(names)}")
    if repeated:
        print("\n同一题号有多张图（说明以哪张为准）：")
        for label, names in sorted(repeated.items()):
            print(f"  {label}  ← {', '.join(names)}")
    if missing_image:
        print("\n写了「见图」但目录里没有对应的图（图没传上来）：")
        print("  " + "、".join(missing_image))
    if blank:
        print(f"\n既无文字答案也无图（{len(blank)} 题）：")
        print("  " + "、".join(blank))

    if not (unknown or stray or repeated or missing_image or blank):
        print("对得上：每张图的题号都在作答文件里，也没有漏交的题。")


if __name__ == "__main__":
    main()
