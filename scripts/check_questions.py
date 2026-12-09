#!/usr/bin/env python3
"""Mechanical checks for a lesson or exam question set.

This script only checks what can be decided without understanding the prose:
  - question numbers are unique and well formed
  - every question (including each sub-part of a required comprehensive question)
    has a matching answer entry
  - required (必答) comprehensive count is 3-4 for a lesson
  - required comprehensive questions' knowledge-point coverage matches the unit
  - concept-type points do not use fill-in-the-blank question words
  - each knowledge point carries a ladder L1..target level (阶梯完整性)
    among SELF-CHECK questions (required comprehensives carry no L and are excluded)
  - each required comprehensive declares sub-parts with point+level annotations

It deliberately does NOT check "题型是否对级": 题型 is only a 作答形式 and the
类型×层级 table is a default suggestion, not a hard mapping. It does NOT check
whether the stem's verb really matches the mastery action, whether a derivation
is correct, conditions are sufficient, or a question is beyond the syllabus.
Those need the 课件/knowledge list and human judgement; a pass here is not a
quality certificate.

Usage:
    python check_questions.py <讲义或套卷.md> [--knowledge <知识清单.md>]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# 题号：A1 / A1*1 / A1-2，可带任意（…）标签
QUESTION_RE = re.compile(
    r"^\*\*(?P<label>[A-Za-z]\d+(?:[-*]\d+)*)\.?"
    r"(?P<tags>(?:（[^）]*）)*)\s*\*\*\s*(?P<body>.*)$"
)
ANSWER_RE = re.compile(r"^\*\*(?P<label>[A-Za-z]\d+(?:[-*]\d+)*)\.?\*\*\s*(?P<body>.*)$")
KP_RE = re.compile(r"\bC\d+-\d+[a-z]?\b")
CONCEPT_FILL_WORDS = ("填步", "补全", "填空")
LEVEL_RE = re.compile(r"\bL([1-5])\b")
SUBPART_RE = re.compile(r"^\*\*(?P<label>[A-Za-z]\d+)\*(?P<idx>\d+)\.?\*\*")
LEVEL_ORDER = {f"L{i}": i for i in range(1, 6)}


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Mechanically check a question set")
    ap.add_argument("markdown", help="Lesson or exam markdown file")
    ap.add_argument("--knowledge", help="Knowledge list markdown (for type/coverage)")
    return ap.parse_args()


def collect_questions(lines: list[str]) -> tuple[dict[str, dict], dict[str, list[dict]], list[str]]:
    """Collect question stems and comprehensive sub-parts, stopping at answers.

    Answer entries look like **A1.** too; including them would overwrite the
    stem's 必答 tag and corrupt the required-count check.
    """
    questions: dict[str, dict] = {}
    subparts: dict[str, list[dict]] = {}
    duplicates: list[str] = []
    current_sub: str | None = None
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            # 只有标题本身就是「答案…」才进入答案区；标题里顺带提到答案不算。
            if title.startswith("答案") or title.startswith("完成标准"):
                break
            continue
        sm = SUBPART_RE.match(line)
        if sm:
            parent, idx = sm.group("label"), sm.group("idx")
            subparts.setdefault(parent, []).append({
                "label": f"{parent}*{idx}",
                "body": sm.group("body") if "body" in sm.groupdict() else line[sm.end():].strip(),
                "kps": set(KP_RE.findall(line)),
                "levels": {int(n) for n in LEVEL_RE.findall(line)},
            })
            current_sub = f"{parent}*{idx}"
            questions[current_sub] = {
                "tag": "（小问）", "required": False, "level": None, "type": "小问",
                "body": line[sm.end():].strip(), "kps": set(KP_RE.findall(line)),
            }
            continue
        # 小问下一行的（对应 Cx-xx·Ly）归到该小问
        if current_sub and line.startswith("（对应"):
            q = questions[current_sub]
            q["kps"].update(KP_RE.findall(line))
            q["levels"] = {int(n) for n in LEVEL_RE.findall(line)}
            if subparts.get(current_sub.split("*")[0]):
                sp = subparts[current_sub.split("*")[0]][-1]
                sp["kps"].update(KP_RE.findall(line))
                sp["levels"].update(int(n) for n in LEVEL_RE.findall(line))
            continue
        m = QUESTION_RE.match(line)
        if not m:
            continue
        label = m.group("label")
        if label in questions:
            duplicates.append(label)
        tags = m.group("tags") or ""
        level_m = LEVEL_RE.search(tags)
        questions[label] = {
            "tag": tags,
            "required": "必答" in tags,
            "level": int(level_m.group(1)) if level_m else None,
            "type": tags.replace("必答", "").strip("（）· "),
            "body": m.group("body"),
            "kps": set(KP_RE.findall(line)),
        }
        current_sub = None
    return questions, subparts, duplicates


def collect_answers(lines: list[str]) -> dict[str, str]:
    answers: dict[str, str] = {}
    in_answers = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            if title.startswith("完成标准"):
                break
            # 「答案」「阶梯自检题答案」「必答综合题答案」都算进入答案区
            if "答案" in title:
                in_answers = True
            continue
        if not in_answers:
            continue
        m = ANSWER_RE.match(line)
        if m:
            answers[m.group("label")] = m.group("body")
        elif answers and line and not line.startswith((">", "-", "|")):
            last = next(reversed(answers))
            answers[last] += " " + line
    return answers


def knowledge_types(path: Path) -> dict[str, str]:
    types: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip().startswith("|"):
            continue
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        m = KP_RE.search(cells[0])
        if m and cells[2] in ("概念", "方法", "证明", "程序", "语言", "案例"):
            types[m.group(0)] = cells[2]
    return types


def knowledge_levels(path: Path) -> dict[str, int]:
    """目标层级 L1—L5 -> 1—5，用于阶梯完整性与综合题小问层级核对。"""
    levels: dict[str, int] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip().startswith("|"):
            continue
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        m = KP_RE.search(cells[0])
        lm = LEVEL_RE.search(cells[3])
        if m and lm:
            levels[m.group(0)] = int(lm.group(1))
    return levels


def expand_header_kps(lines: list[str]) -> set[str]:
    header_kps: set[str] = set()
    for line in lines[:15]:
        if "覆盖知识点" in line or ("覆盖" in line and "知识点" in line):
            header_kps.update(KP_RE.findall(line))
            range_m = re.search(
                r"(C(\d+)-(\d+)[a-z]?)\s*(?:—|-|~|至)\s*(C\d+-\d+[a-z]?)", line
            )
            if range_m:
                first, last = range_m.group(1), range_m.group(4)
                m1, m2 = KP_RE.search(first), KP_RE.search(last)
                if m1 and m2:
                    prefix1, num1 = m1.group(0).rsplit("-", 1)
                    prefix2, num2 = m2.group(0).rsplit("-", 1)
                    if prefix1.rstrip("abcdefghijklmnopqrstuvwxyz") == prefix2.rstrip("abcdefghijklmnopqrstuvwxyz"):
                        try:
                            for n in range(int(num1), int(num2) + 1):
                                header_kps.add(f"{prefix1}-{n:02d}")
                        except ValueError:
                            pass
    return header_kps


def main() -> int:
    args = parse_args()
    text = Path(args.markdown).read_text(encoding="utf-8")
    lines = text.splitlines()

    questions, subparts, duplicates = collect_questions(lines)
    answers = collect_answers(lines)
    errors: list[str] = []
    warnings: list[str] = []

    for label in sorted(set(duplicates)):
        errors.append(f"题号 {label} 重复出现（自检阶梯题与必答综合题不得同号）")

    if not questions:
        print("未识别到题目。题号格式须为 **A1.**、**A1（L1·选择题）** 或 **A1（必答·综合题）**。")
        return 2

    # 1. 每题（含综合题小问）有答案；母题若有小问，答案落在小问上
    for label in questions:
        if label in answers:
            continue
        parent = label.split("*")[0]
        if label in subparts or (parent in subparts and any(
            sp["label"] in answers for sp in subparts[parent]
        )):
            continue
        errors.append(f"题目 {label} 没有对应答案")

    # 2. 必答综合题数量
    required = [label for label, q in questions.items() if q["required"]]
    if len(required) < 3 or len(required) > 4:
        errors.append(f"必答综合题数量为 {len(required)}，讲义要求 3—4 道")
    for label in required:
        if questions[label]["level"] is not None:
            warnings.append(
                f"必答综合题 {label} 带了 L 标记；综合题跨多层级，层级应写在各小问上"
            )

    # 3. 必答综合题覆盖 + 小问标注
    header_kps = expand_header_kps(lines)
    required_kps: set[str] = set()
    for label in required:
        subs = subparts.get(label, [])
        if not subs:
            errors.append(f"必答综合题 {label} 没有小问（应写成 {label}*1、{label}*2 …）")
        for sp in subs:
            if not sp["kps"]:
                errors.append(f"{sp['label']} 未标注对应知识点（如「（对应 C1-02·L2）」）")
            if not sp["levels"]:
                errors.append(f"{sp['label']} 未标注该知识点目标层级（如 L2）")
            required_kps.update(sp["kps"])
        if not subs:  # 无小问时退回题号本身标注，避免覆盖检查完全落空
            required_kps.update(questions[label]["kps"])

    if header_kps and required_kps:
        missing = header_kps - required_kps
        extra = required_kps - header_kps
        if missing:
            errors.append(f"必答综合题未覆盖知识点：{', '.join(sorted(missing))}")
        if extra:
            warnings.append(f"必答综合题出现单元外知识点：{', '.join(sorted(extra))}")
    elif not required_kps:
        warnings.append("必答综合题未标注对应知识点，覆盖检查未完成")

    # 4. 维度二：概念型禁填步；层级/题型仅提示不强判
    if args.knowledge:
        kp_path = Path(args.knowledge)
        types = knowledge_types(kp_path)
        levels = knowledge_levels(kp_path)

        for label, q in questions.items():
            if "*" in label:  # 小问随母题核对，不重复报
                continue
            if q["required"]:
                continue  # 必答综合题层级写在小问上
            for kp in q["kps"]:
                if types.get(kp) == "概念":
                    for word in CONCEPT_FILL_WORDS:
                        if word in q["tag"] or word in q["body"]:
                            errors.append(
                                f"{label} 对应概念型 {kp}，不应使用「{word}」类题型"
                            )

        # 阶梯完整性：只统计自检题（必答综合题不带 L，天然排除）
        by_kp: dict[str, dict[int, list[str]]] = {}
        for label, q in questions.items():
            if q["required"] or "*" in label:
                continue
            if q["level"] is None:
                continue
            for kp in q["kps"]:
                by_kp.setdefault(kp, {}).setdefault(q["level"], []).append(label)

        for kp in sorted(header_kps or by_kp):
            target = levels.get(kp)
            if target is None:
                warnings.append(f"{kp} 在知识清单中无目标层级，阶梯完整性未核对")
                continue
            seen = by_kp.get(kp, {})
            missing = [n for n in range(1, target + 1) if n not in seen]
            extra = [n for n in seen if n > target]
            if missing:
                errors.append(f"{kp} 阶梯自检题缺级：L{missing}（目标 L{target}），需补齐逐级题")
            if extra:
                warnings.append(f"{kp} 出现超过目标 L{target} 的自检题：L{extra}")

        # 综合题小问层级与清单是否一致
        for label in required:
            for sp in subparts.get(label, []):
                for kp in sp["kps"]:
                    target = levels.get(kp)
                    if target is None:
                        warnings.append(f"{sp['label']} 的 {kp} 在清单中无目标层级，无法核对设问层级")
                    elif target not in sp["levels"]:
                        errors.append(
                            f"{sp['label']} 挂 {kp}（目标 L{target}）却标注层级 {sorted(sp['levels'])}——小问须按该点目标层级设问"
                        )
    else:
        warnings.append("未提供 --knowledge，无法核对题型与知识点类型、阶梯与层级是否匹配")

    print(f"识别到 {len(questions)} 道题（含 {sum(len(v) for v in subparts.values())} 道综合题小问）、"
          f"{len(answers)} 条答案、{len(required)} 道必答综合题。")
    for e in errors:
        print(f"FAIL  {e}")
    for w in warnings:
        print(f"WARN  {w}")
    if not errors and not warnings:
        print("PASS  机械核对全部通过（仍须人工核对推理、条件充分性、超纲与动作对级）")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
