"""从讲义或套卷的 Markdown 生成与题号严格对应的作答文件。

作答文件是给学习者填写、由 agent 读回的纯 Markdown，不编译 PDF。
**只在需要电脑作答时才生成**——默认方式是打印宽松版直接在题目下方写、
整份拍照交回，纸上印着题号，不需要额外文件。

题号从源文档提取，避免手抄题号导致错位；每题带一句题干摘要，
填写时不必来回翻 PDF 对号。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


QUESTION = re.compile(
    r"^\*\*((?:[A-Z]\d+(?:-\d+)?|题\s*\d+|练习\s*\d+|\d+))\s*[.．:：]?\s*(（[^）]*）)?\s*\*\*\s*(.*)$"
)
HEADING = re.compile(r"^(#{1,3})\s+(.*)$")
OPTION = re.compile(r"^[A-DＡ-Ｄ][.．、)）]\s*\S")
CLEAN = re.compile(r"\*\*([^*]+)\*\*|\[([^\]]+)\]\([^)]*\)|\$([^$]+)\$")
ESCAPED = re.compile(r"\\([\\*_\[\]()#$%&{}])")
MATH_WORD = {
    r"\sqrt": "√", r"\times": "×", r"\div": "÷", r"\approx": "≈",
    r"\le": "≤", r"\ge": "≥", r"\cdot": "·", r"\pm": "±",
}


def plain(text: str) -> str:
    text = CLEAN.sub(lambda m: m.group(1) or m.group(2) or m.group(3) or "", text)
    text = ESCAPED.sub(r"\1", text)
    text = text.replace("^*", "*")
    for tex, symbol in MATH_WORD.items():
        text = text.replace(tex, symbol)
    text = text.replace("{", "").replace("}", "").replace("\\", "")
    return re.sub(r"\s+", " ", text).strip()


def excerpt(text: str, limit: int = 58) -> str:
    text = plain(text)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def question_kind(prompt: str, has_option: bool, tag: str) -> str:
    """只标出影响填写方式的题型：讲义自带的括号标签、选择题、判断题。

    计算/简答不改变填写动作，标出来只是噪音，故不推断。
    """
    if tag:
        inner = tag.strip("（）() ")
        for word in ("填步", "变式", "名词解释", "简答", "计算", "选择", "判断"):
            if word in inner:
                return word
        return inner
    if has_option:
        return "选择"
    if "判断" in prompt:
        return "判断"
    return ""


def collect(markdown: str) -> list[dict]:
    lines = markdown.lstrip("\ufeff").splitlines()
    items: list[dict] = []
    for index, raw in enumerate(lines):
        line = raw.strip()
        heading = HEADING.match(line)
        if heading and "答案" in heading.group(2):
            break
        match = QUESTION.match(line)
        if not match:
            continue
        label, tag, prompt = match.groups()
        has_option = False
        for later in lines[index + 1 :]:
            current = later.strip()
            if not current:
                continue
            has_option = bool(OPTION.match(current))
            break
        items.append({"label": label, "prompt": prompt, "kind": question_kind(prompt, has_option, tag or "")})
    return items


def build(title: str, submit_word: str, items: list[dict]) -> str:
    if not items:
        raise SystemExit("没有从源文档里找到题号（形如 **A1.** 或 **C1-01.**），无法生成作答文件")
    labels = [item["label"] for item in items]
    duplicates = sorted({label for label in labels if labels.count(label) > 1})
    if duplicates:
        raise SystemExit("题号重复：" + "、".join(duplicates))

    out = [f"# 作答 · {title}", ""]
    out.append("题号与讲义一致，题干只给摘要，具体题目看 PDF。答案写在每题「答：」后面，不用抄题干、不用排版。")
    out.append("")
    out.append("选择题只写字母，判断题写「对」或「错」。不会的写「不会」，不要留空；拿不准的在答案后面加「？」，这类单独按「不稳定」核。")
    out.append("")
    out.append(f"公式、作图等打不出来就写「答：见图」，图片文件名带题号（如 A2.jpg）放在同目录即可。也可以干脆打印宽松版手写，整份拍照发回，不必填这个文件。")
    out.append("")
    out.append(f"共 {len(items)} 题。写完保存，说一句「交 {submit_word}」就行。")
    out.append("")
    for item in items:
        tag = f"（{item['kind']}）" if item["kind"] else ""
        out.append(f"**{item['label']}**{tag}　{excerpt(item['prompt'])}")
        out.append("答：")
        out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="讲义或套卷的 Markdown")
    parser.add_argument("output", type=Path, help="作答文件路径，如 单元/U01-xxx/作答-U01.md")
    parser.add_argument("--title", help="作答文件标题，默认取源文档一级标题")
    parser.add_argument("--submit-word", help="提示用语中的简称，默认取输出文件名去掉「作答-」")
    args = parser.parse_args()

    markdown = args.source.read_text(encoding="utf-8")
    title = args.title
    if not title:
        for raw in markdown.lstrip("\ufeff").splitlines():
            heading = HEADING.match(raw.strip())
            if heading and len(heading.group(1)) == 1:
                title = plain(heading.group(2))
                break
        else:
            title = args.source.stem
    submit_word = args.submit_word or args.output.stem.replace("作答-", "")

    text = build(title, submit_word, collect(markdown))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"{args.output}  共 {text.count(chr(10) + '答：')} 题")


if __name__ == "__main__":
    main()
