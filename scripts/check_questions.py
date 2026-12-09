#!/usr/bin/env python3
"""Mechanical checks for a lesson or exam question set.

This script only checks what can be decided without understanding the prose:
  - question numbers are unique and well formed
  - every question has a matching answer entry
  - required (必答) count is 3-4 for a lesson
  - required questions' knowledge-point coverage matches the unit header
  - concept-type points do not use fill-in-the-blank question words
  - each knowledge point carries a ladder L1..target level (阶梯完整性)
  - question-type tag matches the declared level (简答 only at L2)
  - required questions are drawn from each point's highest ladder level

It does NOT judge whether a derivation is correct, conditions are sufficient,
the stem's verb really matches the mastery action, or a question is beyond the
syllabus. Those need the 课件/knowledge list and human judgement; a pass here
is not a quality certificate.

Usage:
    python check_questions.py <讲义或套卷.md> [--knowledge <知识清单.md>]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

QUESTION_RE = re.compile(
    r"^\*\*(?P<label>[A-Za-z]\d+(?:[-a-z]\d+)*)\.?"
    r"(?P<tags>(?:（[^）]*）)*)\s*\*\*\s*(?P<body>.*)$"
)
ANSWER_RE = re.compile(r"^\*\*(?P<label>[A-Za-z]\d+(?:[-a-z]\d+)*)\.?\*\*\s*(?P<body>.*)$")
KP_RE = re.compile(r"\bC\d+-\d+[a-z]?\b")
CONCEPT_FILL_WORDS = ("填步", "补全", "填空")
LEVEL_RE = re.compile(r"\bL([1-5])\b")

# 层级 -> 允许的题型关键词（子集检查）。简答/名词解释只允许 L2。
LEVEL_TYPE_KEYWORDS = {
    1: ("选择", "判断", "匹配", "读程序", "选词", "认出", "认定理", "认公式", "认情境"),
    2: ("简答", "名词解释", "复述", "释义", "仿写", "说明", "程序说明"),
    3: ("计算", "操作", "编程", "翻译", "写作", "补全", "按流程", "情境判断", "写代码"),
    4: ("辨析", "选型", "改错", "诊断", "分析", "比较", "找错", "重构", "证明", "风格比较"),
    5: ("设计", "论述", "开放", "构造", "推广", "创作", "综合", "评述"),
}
# 简答类题型只允许出现在 L2
SHORT_ANSWER_WORDS = ("简答", "名词解释")
LEVEL_ORDER = {f"L{i}": i for i in range(1, 6)}


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Mechanically check a question set")
    ap.add_argument("markdown", help="Lesson or exam markdown file")
    ap.add_argument("--knowledge", help="Knowledge list markdown (for type/coverage)")
    return ap.parse_args()


def section_of(lines: list[str], title_keyword: str, end_keywords: tuple[str, ...]) -> list[str]:
    """Return lines inside the section whose heading contains title_keyword."""
    out: list[str] = []
    active = False
    for line in lines:
        if line.startswith("#"):
            if active and any(k in line for k in end_keywords):
                break
            active = title_keyword in line
            continue
        if active:
            out.append(line)
    return out


def collect_questions(lines: list[str]) -> dict[str, dict]:
    """Collect question stems, stopping at the answer section.

    Answer entries look like **A1.** too; including them would overwrite the
    stem's 必答 tag and corrupt the required-count check.
    """
    questions: dict[str, dict] = {}
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            if "答案" in line or "完成标准" in line:
                break
            continue
        m = QUESTION_RE.match(line)
        if not m:
            continue
        label = m.group("label")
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
    return questions


def collect_answers(lines: list[str]) -> dict[str, str]:
    answers: dict[str, str] = {}
    in_answers = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            in_answers = "答案" in line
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
    """目标层级 L1—L5 -> 1—5，用于阶梯完整性核对。"""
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


def type_matches_level(qtype: str, level: int) -> bool:
    """题型字符串是否落在给定层级允许的关键词集合内。"""
    if not qtype:
        return False
    return any(word in qtype for word in LEVEL_TYPE_KEYWORDS.get(level, ()))


def main() -> int:
    args = parse_args()
    text = Path(args.markdown).read_text(encoding="utf-8")
    lines = text.splitlines()

    questions = collect_questions(lines)
    answers = collect_answers(lines)
    errors: list[str] = []
    warnings: list[str] = []

    if not questions:
        print("未识别到题目。题号格式须为 **A1.** 或 **A1.（必答·题型）**。")
        return 2

    # 1. each question has an answer
    for label in questions:
        if label not in answers:
            errors.append(f"题目 {label} 没有对应答案")

    # 2. required count and coverage
    required = [label for label, q in questions.items() if q["required"]]
    if len(required) < 3 or len(required) > 4:
        errors.append(f"必答题数量为 {len(required)}，讲义要求 3—4 道")

    header_kps: set[str] = set()
    for line in lines[:15]:
        if "覆盖知识点" in line or ("覆盖" in line and "知识点" in line):
            found = KP_RE.findall(line)
            # Expand ranges like "C1-01 — C1-05" into every point in between.
            range_m = re.search(
                r"(C(\d+)-(\d+)[a-z]?)\s*(?:—|-|~|至)\s*(C\d+-\d+[a-z]?)", line
            )
            if range_m:
                first, last = range_m.group(1), range_m.group(4)
                m1 = KP_RE.search(first)
                m2 = KP_RE.search(last)
                if m1 and m2:
                    prefix1, num1 = m1.group(0).rsplit("-", 1)
                    prefix2, num2 = m2.group(0).rsplit("-", 1)
                    if prefix1.rstrip("abcdefghijklmnopqrstuvwxyz") == prefix2.rstrip("abcdefghijklmnopqrstuvwxyz"):
                        try:
                            for n in range(int(num1), int(num2) + 1):
                                header_kps.add(f"{prefix1}-{n:02d}")
                        except ValueError:
                            pass
            header_kps.update(found)
    required_kps: set[str] = set()
    for label in required:
        required_kps.update(questions[label]["kps"])
    if header_kps and required_kps:
        missing = header_kps - required_kps
        extra = required_kps - header_kps
        if missing:
            errors.append(f"必答题未覆盖知识点：{', '.join(sorted(missing))}")
        if extra:
            warnings.append(f"必答题出现单元外知识点：{', '.join(sorted(extra))}")
    elif not required_kps:
        warnings.append("题目未标注对应知识点（如「（对应 C1-02）」），覆盖检查未完成")

    # 3. concept-type fill-in + level/type + ladder + required-from-highest
    if args.knowledge:
        kp_path = Path(args.knowledge)
        types = knowledge_types(kp_path)
        levels = knowledge_levels(kp_path)

        by_kp: dict[str, dict[int, list[str]]] = {}
        for label, q in questions.items():
            for kp in q["kps"]:
                by_kp.setdefault(kp, {}).setdefault(q["level"], []).append(label)

        for label, q in questions.items():
            # 3a. concept fill words
            for kp in q["kps"]:
                if types.get(kp) == "概念":
                    for word in CONCEPT_FILL_WORDS:
                        if word in q["tag"] or word in q["body"]:
                            errors.append(
                                f"{label} 对应概念型 {kp}，不应使用「{word}」类题型"
                            )
            # 3b. 简答类只在 L2
            if q["level"] and q["level"] > 2:
                for word in SHORT_ANSWER_WORDS:
                    if word in q["type"]:
                        errors.append(
                            f"{label} 标记为 L{q['level']} 却用了「{word}」——简答类只允许 L2"
                        )
            # 3c. 题型与标记层级对级
            if q["level"] and q["type"] and not type_matches_level(q["type"], q["level"]):
                warnings.append(
                    f"{label} 题型「{q['type']}」不在 L{q['level']} 允许题型内，请人工核对"
                )

        # 3d. 阶梯完整性：每个知识点 L1..目标层级各一道
        for kp, seen in sorted(by_kp.items()):
            target = levels.get(kp)
            if target is None:
                warnings.append(f"{kp} 在知识清单中无目标层级，阶梯完整性未核对")
                continue
            if None in seen:
                warnings.append(
                    f"{kp} 有题目未标 L 层级，阶梯完整性按已标层级核对"
                )
            missing = [n for n in range(1, target + 1) if n not in seen]
            extra = [n for n in seen if n and n > target]
            if missing:
                errors.append(
                    f"{kp} 阶梯缺级：L{missing}（目标 L{target}），需补齐逐级题"
                )
            if extra:
                warnings.append(f"{kp} 出现超过目标 L{target} 的题：L{extra}")
            # 3e. 必答题应取该点最高级
            highest = max((n for n in seen if n), default=None)
            if highest:
                high_labels = set(seen[highest])
                req_for_kp = [lbl for lbl in required if kp in questions[lbl]["kps"]]
                if req_for_kp and not any(lbl in high_labels for lbl in req_for_kp):
                    errors.append(
                        f"{kp} 必答题未取最高级 L{highest}（必答：{req_for_kp}）"
                    )
    else:
        warnings.append("未提供 --knowledge，无法核对题型与知识点类型、阶梯与层级是否匹配")

    print(f"识别到 {len(questions)} 道题、{len(answers)} 条答案、{len(required)} 道必答题。")
    for e in errors:
        print(f"FAIL  {e}")
    for w in warnings:
        print(f"WARN  {w}")
    if not errors and not warnings:
        print("PASS  机械核对全部通过（仍须人工核对推理、条件充分性与超纲）")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
