#!/usr/bin/env python3
""" Mechanical checks for a lesson or exam question set.

This script only checks what can be decided without understanding the prose:
  - question numbers are unique and well formed
  - every question has a matching answer entry
  - required (必答) count is 3-4 for a lesson
  - required questions' knowledge-point coverage matches the unit header
  - concept-type points do not use fill-in-the-blank question words

It does NOT judge whether a derivation is correct, conditions are sufficient,
or a question is beyond the syllabus. Those need the课件/knowledge list and
human judgement; a pass here is not a quality certificate.

Usage:
    python check_questions.py <讲义或套卷.md> [--knowledge <知识清单.md>]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

QUESTION_RE = re.compile(
    r"^\*\*(?P<label>[A-Za-z]\d+(?:[-a-z]\d+)*)\."
    r"(?P<tags>(?:（[^）]*）)*)\s*\*\*\s*(?P<body>.*)$"
)
ANSWER_RE = re.compile(r"^\*\*(?P<label>[A-Za-z]\d+(?:[-a-z]\d+)*)\.\*\*\s*(?P<body>.*)$")
KP_RE = re.compile(r"\bC\d+-\d+[a-z]?\b")
CONCEPT_FILL_WORDS = ("填步", "补全", "填空")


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
        questions[label] = {
            "tag": tags,
            "required": "必答" in tags,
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

    # 3. concept-type questions must not be fill-in-the-blank
    if args.knowledge:
        types = knowledge_types(Path(args.knowledge))
        for label, q in questions.items():
            for kp in q["kps"]:
                if types.get(kp) == "概念":
                    for word in CONCEPT_FILL_WORDS:
                        if word in q["tag"] or word in q["body"]:
                            errors.append(
                                f"{label} 对应概念型 {kp}，不应使用「{word}」类题型"
                            )
    else:
        warnings.append("未提供 --knowledge，无法核对题型与知识点类型是否匹配")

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
