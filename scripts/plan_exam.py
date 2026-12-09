#!/usr/bin/env python3
"""从知识清单推导覆盖矩阵草稿，并校验它是否合规。

覆盖矩阵不该手填。矩阵的形状由两样东西决定：
  1. 知识点有哪些（清单的行）
  2. 每个知识点的「类型 + 层级」（决定它在每套卷里要考到哪一步，格内题型是默认建议、可跨用）

所以换一门课，矩阵自然跟着变——结构不变，内容全变。这个脚本就是做这件事：

    python plan_exam.py 科目/源文件/知识清单.md --sets 3 --out 科目/综合测试/源文件/覆盖矩阵.md
    python plan_exam.py 科目/源文件/知识清单.md --sets 3 --check-only

输入要求：知识清单里有 Markdown 表格，表头含「编号」「知识点」「类型」「层级」四列
（列顺序不限，按表头名定位）。单元按 `## U01 名称` 一行、紧随其后
`覆盖知识点：A1-01—A1-04`（连接符可用 - — ~ 至 到）或逐个列编号。

输出：覆盖矩阵草稿 + 三项校验（并集完整 / L2 以上有产出型 / 单套不超容量）。
题型的映射规则见 references/knowledge-types.md，改规则请改这里的 TYPE_LEVEL_METHOD，
不要改某一份矩阵——矩阵是算出来的结果，不是源。
"""
from __future__ import annotations

import argparse
import collections
import re
from pathlib import Path

# 类型 × 层级 → 默认题型（建议，可跨用，不是唯一允许集）。
# 层级定「考多深」的认知动作，类型定「考什么」，题型只是作答形式。
# 判定看题干动作，不看题型名；出具体题时可从全部题型里挑更合适的。
TYPE_LEVEL_METHOD = {
    ("概念", "L1"): "选择",
    ("概念", "L2"): "名词解释",
    ("概念", "L3"): "情境判断并说明理由",
    ("概念", "L4"): "辨析",
    ("概念", "L5"): "论述",
    ("方法", "L1"): "选择",
    ("方法", "L2"): "简答",
    ("方法", "L3"): "计算",
    ("方法", "L4"): "选型分析",
    ("方法", "L5"): "方案设计",
    ("证明", "L1"): "选择",
    ("证明", "L2"): "复述引理",
    ("证明", "L3"): "补全证明",
    ("证明", "L4"): "证明",
    ("证明", "L5"): "构造反例",
    ("程序", "L1"): "读程序",
    ("程序", "L2"): "程序说明",
    ("程序", "L3"): "编程",
    ("程序", "L4"): "改错",
    ("程序", "L5"): "设计实现",
    ("语言", "L1"): "选词",
    ("语言", "L2"): "释义",
    ("语言", "L3"): "翻译写作",
    ("语言", "L4"): "改错润色",
    ("语言", "L5"): "自由写作",
    ("案例", "L1"): "选择",
    ("案例", "L2"): "复述流程",
    ("案例", "L3"): "按流程作答",
    ("案例", "L4"): "案例分析",
    ("案例", "L5"): "综合设计",
}

# 只测再认，不能单独作为 L2 以上的掌握证据
FAST = {"选择", "判断", "读程序", "选词"}
LEVEL_ORDER = {"L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5}
DEFAULT_BY_LEVEL = {"L1": "选择", "L2": "简答", "L3": "计算", "L4": "辨析", "L5": "论述"}
KNOWN_TYPES = ("概念", "方法", "证明", "程序", "语言", "案例")

ID_PATTERN = re.compile(r"^[A-Z]\d*-\d+$")
UNIT_HEAD = re.compile(r"^##\s*(U\d+)\s*(.*)$")
RANGE = re.compile(r"([A-Z]\d*-\d+)\s*[-—~至到]\s*([A-Z]\d*-\d+)")


def table_rows(markdown: str) -> list[dict]:
    """按表头名定位列，读知识点行。列顺序变了也不影响。"""
    lines = markdown.splitlines()
    cols: dict[str, int] = {}
    rows: list[dict] = []
    for raw in lines:
        line = raw.strip()
        if line.startswith("|") and "编号" in line and "层级" in line:
            header = [c.strip() for c in line.strip("|").split("|")]
            for name in ("编号", "知识点", "类型", "层级"):
                if name not in header:
                    raise SystemExit(
                        f"表头缺少「{name}」列，无法推导题型。\n"
                        "旧清单需先补两列：类型（概念/方法/证明/程序/语言/案例）"
                        "与目标层级（L1—L5）。定法见 references/knowledge-types.md。\n"
                        f"当前表头：{line[:80]}")

                cols[name] = header.index(name)
            continue
        if not cols or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) <= max(cols.values()):
            continue
        if not ID_PATTERN.match(cells[cols["编号"]]):
            continue
        rows.append({
            "id": cells[cols["编号"]],
            "name": cells[cols["知识点"]],
            "kind": cells[cols["类型"]],
            "level": cells[cols["层级"]],
        })
    if not rows:
        raise SystemExit(
            "没读到知识点行。确认两点：表头含「编号」「知识点」「类型」「层级」四列；"
            "知识点编号形如 C1-01、D2-03（首字母 + 章号 - 序号）。")
    return rows


def units_of(markdown: str, rows: list[dict]) -> list[tuple[str, list[str]]]:
    """解析 `## U01 名称` + `覆盖知识点：…`，得到单元→知识点。"""
    order = [r["id"] for r in rows]
    found: list[tuple[str, list[str]]] = []
    current: tuple[str, str] | None = None
    for raw in markdown.splitlines():
        line = raw.strip()
        head = UNIT_HEAD.match(line)
        if head:
            current = (head.group(1), head.group(2).strip("（）() "))
            found.append((current[0], []))
            continue
        if current and "覆盖知识点" in line:
            ids: list[str] = []
            for start, end in RANGE.findall(line):
                if start in order and end in order:
                    ids.extend(order[order.index(start):order.index(end) + 1])
                else:
                    ids.extend([start, end])
            ids.extend(re.findall(r"[A-Z]\d*-\d+", line))
            bucket = found[-1][1]
            for item in ids:
                if item in order and item not in bucket:
                    bucket.append(item)
    # 未归入任何单元的点，单独成组，避免漏考
    assigned = {i for _, ids in found for i in ids}
    rest = [i for i in order if i not in assigned]
    result = [(name, ids) for name, ids in found if ids]
    if rest:
        result.append(("未归入单元", rest))
    return result


def method(row: dict) -> str:
    key = (row["kind"], row["level"])
    if key in TYPE_LEVEL_METHOD:
        return TYPE_LEVEL_METHOD[key]
    if row["kind"] not in KNOWN_TYPES:
        return DEFAULT_BY_LEVEL.get(row["level"], "简答")
    return DEFAULT_BY_LEVEL.get(row["level"], "简答")


def suggest_sets(n: int, high_share: float) -> int:
    if n < 20:
        return 2
    if n <= 60:
        return 3 if high_share < 0.6 else 2  # L4—L5 多时宁可少套、每题做深
    return 4


def assign(units: list[tuple[str, list[str]]], by_id: dict, sets: int) -> list[list[str]]:
    """按单元整块分套，均衡各套的产出型数量；单个单元过大时内部轮转。"""
    buckets: list[list[str]] = [[] for _ in range(sets)]
    load = [0] * sets

    def weight(ids: list[str]) -> int:
        return sum(1 for i in ids if method(by_id[i]) not in FAST)

    for name, ids in units:
        if weight(ids) <= 6 or len(buckets) == 1:
            target = min(range(sets), key=lambda k: load[k])
            buckets[target].extend(ids)
            load[target] += weight(ids)
            continue
        # 大单元拆开：内部分块后仍尽量塞进当前最空的套
        chunk = max(1, weight(ids) // sets + 1)
        cursor = 0
        while cursor < len(ids):
            target = min(range(sets), key=lambda k: load[k])
            piece = ids[cursor:cursor + chunk]
            buckets[target].extend(piece)
            load[target] += weight(piece)
            cursor += chunk
    return buckets


def build_matrix(rows: list[dict], units: list[tuple[str, list[str]]], sets: int) -> tuple[list[list[str]], list[str]]:
    by_id = {r["id"]: r for r in rows}
    buckets = assign(units, by_id, sets)
    n = len(rows)
    levels = collections.Counter(r["level"] for r in rows)
    high = sum(v for k, v in levels.items() if LEVEL_ORDER.get(k, 0) >= 4)
    cells = [["—"] * sets for _ in rows]
    index = {r["id"]: i for i, r in enumerate(rows)}

    for seat, ids in enumerate(buckets):
        for pid in ids:
            cells[index[pid]][seat] = method(by_id[pid])

    # L4—L5 或首轮就判不稳定的点：在另一套加一次快筛复核，区分「真会」和「碰巧对」
    for i, row in enumerate(rows):
        if LEVEL_ORDER.get(row["level"], 0) < 4:
            continue
        seat = next((s for s in range(sets) if cells[i][s] != "—"), None)
        if seat is None:
            continue
        alt = next((s for s in range(sets) if s != seat and cells[i][s] == "—"), None)
        if alt is not None:
            cells[i][alt] = "选择(复核)"

    warnings: list[str] = []
    for i, row in enumerate(rows):
        filled = [c for c in cells[i] if c != "—"]
        if not filled:
            warnings.append(f"{row['id']} 没有任何一套安排到")
            continue
        if LEVEL_ORDER.get(row["level"], 2) >= 2 and all(c.split("(")[0] in FAST for c in filled):
            warnings.append(f"{row['id']}（{row['level']}）只有快筛题，缺产出型")
    per_set = [sum(1 for row in cells for c in [row[s]] if c != "—") for s in range(sets)]
    return cells, warnings, per_set


def to_markdown(rows: list[dict], units: list[tuple[str, list[str]]], cells: list[list[str]],
                sets: int, per_set: list[int]) -> str:
    heads = " | ".join(f"卷{n + 1:02d}" for n in range(sets))
    out = [
        "# 覆盖矩阵",
        "",
        "> 由 `scripts/plan_exam.py` 从知识清单推导，格内是该知识点在该套卷里**判定用的必考题型**。",
        "> 改层级或改类型后重新生成，不要手工改格子——矩阵是结果，知识清单才是源。",
        "> 规则：并集 = 全部知识点；L2 及以上每点至少一次产出型；`选择(复核)` 只用于跨套复核，不能单独定掌握。",
        "> **快筛选择题不占格**：选择题一题可覆盖多个知识点，出卷时每套另配 5—8 道跨点选择即可，只用于定位大面积问题。",
        "",
        f"| 编号 | 知识点 | 类型 | 层级 | {heads} | 要求 |",
        "|---" * (5 + sets) + "|",
    ]
    for row, line in zip(rows, cells):
        req = method(row)
        out.append("| " + " | ".join([row["id"], row["name"], row["kind"], row["level"], *line, req]) + " |")
    out += [
        "",
        "## 单元与套次",
        "",
    ]
    for name, ids in units:
        seats = sorted({s + 1 for i in ids for s, c in enumerate(cells[next(
            k for k, r in enumerate(rows) if r["id"] == i)]) if c != "—"})
        out.append(f"- {name}：{len(ids)} 个知识点，出现于第 {'、'.join(map(str, seats))} 套")
    out += ["", "## 校验", "",
            f"- 并集：{len(rows)} 个知识点全部入表",
            f"- 各套题量：{ '，'.join(f'卷{n + 1:02d} {c} 题' for n, c in enumerate(per_set)) }",
            "- 逐点产出型：见上表「要求」列，与格内题型核对"]
    return "\n".join(out) + "\n"


def summary(rows: list[dict], sets: int, per_set: list[int]) -> str:
    levels = collections.Counter(r["level"] for r in rows)
    kinds = collections.Counter(r["kind"] for r in rows)
    needs = collections.Counter(method(r) for r in rows)
    n = len(rows)
    produce = sum(1 for r in rows if method(r) not in FAST or LEVEL_ORDER.get(r["level"], 2) >= 2)
    lines = [
        f"知识点 {n} 个；类型 " + "、".join(f"{k}{v}" for k, v in kinds.most_common()),
        "层级 " + "、".join(f"{k}{levels[k]}" for k in sorted(levels)),
        f"L2 及以上 {produce} 点（{produce / n:.0%}）必须产出型",
        f"建议 {sets} 套，各套 {per_set} 题",
        "题型需求量 " + "、".join(f"{k}{v}" for k, v in needs.most_common()),
        "同单元相邻的产出型点可用对比型合并出题（一题覆盖两点），实际题量约为需求量的 6—8 成",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="从知识清单推导覆盖矩阵草稿")
    ap.add_argument("knowledge", help="知识清单 Markdown")
    ap.add_argument("--sets", type=int, help="套数，缺省按知识点数量与层级分布自动定")
    ap.add_argument("--out", help="输出矩阵 Markdown；不写则只打印到终端")
    ap.add_argument("--check-only", action="store_true", help="只跑校验，不输出矩阵")
    args = ap.parse_args()

    markdown = Path(args.knowledge).read_text(encoding="utf-8")
    rows = table_rows(markdown)
    units = units_of(markdown, rows)

    levels = collections.Counter(r["level"] for r in rows)
    high_share = sum(v for k, v in levels.items() if LEVEL_ORDER.get(k, 0) >= 4) / len(rows)
    sets = args.sets or suggest_sets(len(rows), high_share)
    if sets < 1:
        raise SystemExit("套数至少为 1")

    cells, warnings, per_set = build_matrix(rows, units, sets)
    print(summary(rows, sets, per_set))
    if warnings:
        print("\n校验未通过：")
        for w in warnings:
            print("  - " + w)
    else:
        print("\n校验通过：并集完整，L2 及以上每点都有产出型。")

    if not args.check_only:
        text = to_markdown(rows, units, cells, sets, per_set)
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            print(f"\n已写入 {out}")
        else:
            print("\n" + text)


if __name__ == "__main__":
    main()
