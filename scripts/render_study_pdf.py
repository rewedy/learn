"""Turn the learning skill's Markdown into a XeLaTeX-ready document.

The PDF is compiled separately with xelatex.  A single Markdown lesson can be
rendered in compact or print-writing layout without changing its content.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


TOKEN = re.compile(
    r"(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$|\*\*(?:[^*]|\\\*)+?\*\*|\[[^\]]+\]\([^)]*\))"
)
# Markdown 里 \* 是转义的星号（如 Q\*）：先换成占位符再分词，否则它会被当成
# 加粗符号的边界，把 "**求最优批量 Q\***" 拆错，印成字面的 "Q\"
STAR = "\x00"
# 题号允许带括号说明，如 **A1.（填步题）**、**C1-01.**；括号内的字作为题型标签保留
QUESTION = re.compile(
    r"^\*\*((?:[A-Z]\d+(?:-\d+)?(?:\*\d+)?|题\s*\d+|练习\s*\d+|\d+))\s*[.．:：]?\s*(（[^）]*）)?\s*\*\*\s*(.*)$"
)
# 知识点讲解之后的自检题块，用一行加粗标记开头；渲染器据此给独立题留作答空白
SELFCHECK = re.compile(r"^\*\*自检")
# 综合题小问：**Q2*1**，母题本身只交代情境，不占作答空白
SUBPART_LINE = re.compile(r"^\*\*(?P<label>[A-Z]\d+)\*(?P<idx>\d+)\.?\*\*")
HEADING = re.compile(r"^(#{1,3})\s+(.*)$")
ORDERED = re.compile(r"^\d+\.\s+(.*)$")
OPTION = re.compile(r"^[A-DＡ-Ｄ][.．、)）]\s*\S")


def escape_tex(text: str) -> str:
    text = text.replace(STAR, "*")
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "①": r"{\circledfont ①}",
        "②": r"{\circledfont ②}",
        "③": r"{\circledfont ③}",
        "④": r"{\circledfont ④}",
        "⑤": r"{\circledfont ⑤}",
    }
    return "".join(replacements.get(char, char) for char in text)


def inline(text: str) -> str:
    text = text.replace("\\*", STAR)
    result: list[str] = []
    end = 0
    for match in TOKEN.finditer(text):
        result.append(escape_tex(text[end : match.start()]))
        token = match.group()
        if token.startswith("$$"):
            result.append(r"\[" + token[2:-2].strip() + r"\]")
        elif token.startswith("$"):
            result.append(token)
        elif token.startswith("**"):
            result.append(r"\textbf{" + inline(token[2:-2]) + "}")
        else:
            link = re.fullmatch(r"\[([^\]]+)\]\(([^)]*)\)", token)
            assert link
            result.append(r"\href{" + link.group(2) + "}{" + inline(link.group(1)) + "}")
        end = match.end()
    result.append(escape_tex(text[end:]))
    return "".join(result)


def _display_width(text: str) -> int:
    """粗略估算排版宽度：中文与全角字符算 2，其余算 1。"""
    clean = re.sub(r"\*\*|`|\$|\\[a-zA-Z]+", "", text)
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in clean)


def auto_widths(headers: list[str], data: list[list[str]], total: float = 0.94) -> list[float]:
    """按每列实际内容分配列宽，列数多时也不把窄列挤成三行。

    取各列宽度的 85 分位（个别超长单元格不独占整列），开方压缩差距，
    再夹到 [0.06, 0.32] 防止某列吃掉全部宽度。
    """
    count = len(headers)
    scores: list[float] = []
    for index in range(count):
        values = [_display_width(row[index]) for row in data if index < len(row)]
        values.append(_display_width(headers[index]))
        values.sort()
        scores.append(max(float(values[min(len(values) - 1, int(len(values) * 0.85))]), 4.0))
    weights = [score ** 0.7 for score in scores]
    widths = [total * weight / sum(weights) for weight in weights]
    for _ in range(3):
        widths = [min(max(width, 0.06), 0.32) for width in widths]
        scale = total / sum(widths)
        widths = [width * scale for width in widths]
    return widths


def table_tex(lines: list[str], kind: str) -> str:
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    if len(rows) < 2 or not all(re.fullmatch(r":?-+:?", cell) for cell in rows[1]):
        raise ValueError("Malformed Markdown table")
    headers, data = rows[0], rows[2:]
    count = len(headers)
    if count == 4 and kind == "knowledge":
        widths = [.08, .40, .29, .16]
    elif count == 4:
        widths = [.14, .17, .31, .31]
    elif count == 3:
        widths = [.17, .48, .28]
    elif count == 2:
        widths = [.12, .82]
    elif count >= 5:
        # 列多时按内容分配，避免等宽把知识点、掌握标准挤成多行
        widths = auto_widths(headers, data)
    else:
        widths = [0.94 / count] * count
    columns = "".join(f"P{{{width:.3f}\\linewidth}}" for width in widths)
    def row(cells: list[str]) -> str:
        if len(cells) != count:
            raise ValueError(f"Expected {count} table cells, got {len(cells)}: {cells}")
        return " & ".join(inline(cell) for cell in cells) + r" \\"
    stretch = "1.22" if kind == "knowledge" else "1.38"
    row_gap = ".15em" if kind == "knowledge" else ".35em"
    out = [rf"{{\small\renewcommand{{\arraystretch}}{{{stretch}}}\setlength{{\tabcolsep}}{{3.5pt}}",
           r"\begin{longtable}{" + columns + "}",
           r"\toprule", r"\bfseries " + row(headers).replace(" & ", r" & \bfseries "),
           r"\midrule", r"\endfirsthead", r"\toprule",
           r"\bfseries " + row(headers).replace(" & ", r" & \bfseries "),
           r"\midrule", r"\endhead"]
    for cells in data:
        out.extend([row(cells), rf"\addlinespace[{row_gap}]"])
    out.extend([r"\bottomrule", r"\end{longtable}", "}"])
    return "\n".join(out)


def exam_space_for(title: str) -> int:
    """套卷按节标题的题型给作答空白。

    只认题型词，不认题号或科目——换一门课题号体系会变（A1/T1/C1-01/一、（1）），
    题型词（证明、作图、计算、简答）则各科通用。
    """
    for pattern, mm in (
        (r"作文|写作|论述|申论|文书", 90),
        (r"证明|推导|论证|求证", 85),
        (r"编程|代码|伪代码|程序|算法", 85),
        (r"作图|绘图|画图|画出|图示|示意图|制图", 72),
        (r"简答|问答|辨析|评述", 70),
        (r"计算|分析|综合|案例|应用|设计|实验|材料", 65),
        (r"名词解释|概念|术语|定义", 45),
        (r"填空|默写|听写", 15),
        (r"选择|判断|单选|多选|正误", 12),
    ):
        if re.search(pattern, title):
            return mm
    return 50


def question_space(tag: str = "", prompt: str = "") -> int:
    """讲义里的独立练习题按题型给作答空白。

    判断依据是题型词而不是题号：题号命名因课而异（A1、T1、C1-01、①②③），
    按题号查表换一门课就全部失效；题型词是跨科目通用的。
    先看“填步/填空”，因为这类题只需补关键步骤，即使题干里有“证明”也只需一小块。
    """
    text = f"{tag} {prompt}"
    if re.search(r"填步|填空|补全|默写", tag):
        return 26
    # 选择题、判断题只写字母，先按题型标签定空白；否则题干里的“计算机”“求解”
    # 一类词会把留白误判成大题
    if re.search(r"选择|判断|单选|多选|正误", tag):
        return 14
    # 概念型的辨析题要写依据、对比与理由，比一般简答占地方
    if re.search(r"辨析", tag):
        return 58
    for pattern, mm in (
        (r"证明|推导|论证|求证", 75),
        (r"编程|代码|伪代码|程序|算法", 75),
        (r"作图|绘图|画图|画出|图示|示意图|制图", 65),
        (r"作文|写作|论述|申论|翻译", 80),
        (r"计算|求解|(^|[，。；：\s])求|求.{0,6}(值|量|期|成本|库存|根|解)", 50),
        (r"简答|问答|辨析|说明理由|说明为什么|分析|案例|综合|应用|列举", 50),
        (r"名词解释|概念|术语", 40),
        (r"选择|判断|单选|多选|正误", 14),
    ):
        if re.search(pattern, text):
            return mm
    if re.search(r"变式", tag):
        return 45
    if re.search(r"混合|回顾", tag):
        return 45
    return 40


def body_tex(markdown: str, kind: str, layout: str) -> str:
    lines = markdown.lstrip("\ufeff").splitlines()
    out: list[str] = []
    paragraph: list[str] = []
    list_kind: str | None = None
    in_exercises = kind == "exam"
    in_answers = False
    error_seen = False
    unit_seen = False
    exam_space = 40
    # 补漏讲义按点组织，每个单元通常很短；逐单元强制另起页会留下半页空白，改用“空间不足才换页”
    remedial = any(l.strip().startswith("# ") and "补漏" in l for l in lines[:12])
    break_unit = r"\Needspace{14\baselineskip}" if remedial else r"\clearpage"

    def flush_paragraph() -> None:
        if paragraph:
            out.append(inline(" ".join(paragraph)) + "\n")
            paragraph.clear()

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            out.append(r"\end{" + list_kind + "}")
            list_kind = None

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            flush_paragraph()
            i += 1
            continue
        if line.startswith("|"):
            flush_paragraph()
            close_list()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            out.append(table_tex(rows, kind))
            continue
        if re.fullmatch(r"-{3,}|\*{3,}|_{3,}", line):
            flush_paragraph()
            close_list()
            out.append(r"\par\noindent\rule{\linewidth}{.4pt}\par")
            i += 1
            continue
        if line.startswith(">"):
            flush_paragraph()
            close_list()
            quoted: list[str] = []
            while i < len(lines):
                current = lines[i].strip()
                if current.startswith(">"):
                    quoted.append(current.lstrip(">").strip())
                    i += 1
                elif not current and i + 1 < len(lines) and lines[i + 1].strip().startswith(">"):
                    quoted.append("")
                    i += 1
                else:
                    break
            paras: list[str] = []
            buffer: list[str] = []
            for item in quoted:
                if item:
                    buffer.append(item)
                elif buffer:
                    paras.append(" ".join(buffer))
                    buffer = []
            if buffer:
                paras.append(" ".join(buffer))
            if paras:
                body = r"\par ".join(inline(p) for p in paras)
                out.append("\\begin{noteblock}" + body + "\\end{noteblock}")
            continue
        if line.startswith("```"):
            # 代码块原样保留缩进与换行；编程、算法、统计软件类课程会用到
            flush_paragraph()
            close_list()
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip("\r"))
                i += 1
            i += 1
            out.append("\\begin{verbatim}\n" + "\n".join(code) + "\n\\end{verbatim}")
            continue
        if line.startswith("$$"):
            flush_paragraph()
            close_list()
            math = [line]
            while len(math) == 1 and math[0].count("$$") == 1 or (len(math) > 1 and not math[-1].endswith("$$")):
                i += 1
                if i >= len(lines):
                    raise ValueError("Unclosed display math")
                math.append(lines[i].strip())
            expr = "\n".join(math).removeprefix("$$").removesuffix("$$").strip()
            out.append(r"\[" + expr + r"\]")
            i += 1
            continue
        heading = HEADING.match(line)
        if heading:
            flush_paragraph()
            close_list()
            level, title = len(heading.group(1)), heading.group(2)
            if kind == "exam" and level == 2:
                # 套卷：除“答案”外每一节都是作答区，空白高度按题型定
                if "答案" in title:
                    in_exercises = False
                    out.append(r"\clearpage")
                else:
                    in_exercises = True
                    exam_space = exam_space_for(title)
            if kind in ("lesson", "errors"):
                if level == 2 and re.match(r"单元\s*\d", title):
                    if unit_seen:
                        out.append(break_unit)
                    unit_seen = True
                    in_answers = False
                    in_exercises = False
                elif kind == "errors" and level == 2 and re.match(r"错题\s*\d", title):
                    if error_seen:
                        out.append(r"\clearpage")
                    error_seen = True
                    in_exercises = False
                elif level == 2 and "答案" in title:
                    in_answers = True
                    in_exercises = False
                    out.append(r"\clearpage")
                elif level == 2 and re.search(r"必答|独立练习|练习题|自主练习|巩固练习", title):
                    in_answers = False
                    out.append(break_unit)
                    in_exercises = True
                elif level == 2:
                    in_answers = False
                    in_exercises = False
                elif level == 3 and "混合题答案" in title:
                    in_exercises = False
                    out.append(r"\clearpage")
                elif level == 3 and not in_answers and "举一反三" in title:
                    in_exercises = True
                elif kind == "errors" and level == 3 and "再做一题" in title:
                    in_exercises = True
                else:
                    # 答案区里的小标题仍是解析，不是作答区；其他三级标题回到讲解
                    in_exercises = False
            command = {1: "chaptertitle", 2: "section", 3: "subsection"}[level]
            if level == 2:
                # 二级标题（完成标准、答案、练习）至少带 5 行内容同页，
                # 否则标题和首条要点会被切在页底，下一页只剩两三行
                out.append(r"\needspace{5\baselineskip}")
            if level == 3:
                # 小节标题至少带 3 行内容同页，避免“举一反三”孤零零留在页底
                out.append(r"\needspace{3\baselineskip}")
            out.append("\\" + command + "{" + inline(title) + "}")
            i += 1
            continue
        # 知识点讲解后的自检题块：一行加粗标记开区，遇到下一个标题自动结束
        if kind in ("lesson", "errors") and not in_answers and SELFCHECK.match(line):
            in_exercises = True
        if in_exercises and kind in ("lesson", "errors", "exam"):
            question = QUESTION.match(line)
            if question:
                flush_paragraph()
                close_list()
                label, tag, prompt = question.groups()
                display = label + (tag or "")
                # 题干的续行（填空行、条件说明、选项）与题干同属一个题块，一起进 minipage，
                # 否则作答空白会插在题干和续行之间
                extra: list[str] = []
                opts: list[str] = []
                j = i + 1
                while j < len(lines):
                    nxt = lines[j].strip()
                    if not nxt:
                        # 选项常与题干隔一个空行：空行之后若仍是选项就继续收，
                        # 否则视为题目结束（讲义的续行必须紧邻题干）
                        k = j
                        while k < len(lines) and not lines[k].strip():
                            k += 1
                        if k < len(lines) and OPTION.match(lines[k].strip()):
                            j = k
                            continue
                        break
                    if QUESTION.match(nxt) or HEADING.match(nxt):
                        break
                    if kind == "exam" and OPTION.match(nxt):
                        opts.append(nxt)
                        j += 1
                        continue
                    if nxt.startswith(("|", "- ", ">", "$$")) or re.fullmatch(r"-{3,}", nxt):
                        break
                    extra.append(nxt)
                    j += 1
                prompt_tex = r"\par ".join(inline(t) for t in [prompt, *extra])
                if kind == "exam":
                    # 题干与紧随的选项放进同一块，作答空白落在选项之后
                    opt_tex = r"\par".join(r"\noindent\hspace*{1.4em}" + inline(o) for o in opts)
                    if opt_tex:
                        opt_tex += r"\par"
                    out.append(r"\ExamQuestion{" + inline(display) + "}{" + prompt_tex + "}{" + opt_tex + "}{" + str(exam_space if layout == "loose" else 0) + "}")
                    i = j
                    continue
                suffix = "Colon" if kind == "errors" else ""
                space = question_space(tag or "", prompt)
                # 母题后面紧跟自己的小问时，作答落在小问上，母题不留空白
                k = j
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k < len(lines):
                    sub = SUBPART_LINE.match(lines[k].strip())
                    if sub and sub.group("label") == label:
                        space = 0
                if layout == "loose":
                    out.append(r"\PracticeQuestion" + suffix + "{" + inline(display) + "}{" + prompt_tex + "}{" + str(space) + "}")
                else:
                    out.append(r"\CompactQuestion" + suffix + "{" + inline(display) + "}{" + prompt_tex + "}")
                i = j
                continue
            plain_question = ORDERED.match(line)
            if plain_question:
                flush_paragraph()
                close_list()
                label = line.split(".", 1)[0]
                prompt = plain_question.group(1)
                if layout == "loose":
                    out.append(r"\PracticeQuestion{" + label + "}{" + inline(prompt) + "}{" + str(exam_space if kind == "exam" else 35) + "}")
                else:
                    out.append(r"\CompactQuestion{" + label + "}{" + inline(prompt) + "}")
                i += 1
                continue
            if kind == "exam" and OPTION.match(line):
                flush_paragraph()
                close_list()
                out.append(r"\noindent\hspace*{1.4em}" + inline(line) + r"\par")
                i += 1
                continue
        bullet = line.startswith("- ")
        numbered = ORDERED.match(line)
        if bullet or numbered:
            flush_paragraph()
            target = "itemize" if bullet else "enumerate"
            if list_kind != target:
                close_list()
                out.append(r"\begin{" + target + "}")
                list_kind = target
            item = line[2:] if bullet else numbered.group(1)
            out.append(r"\item " + inline(item))
            i += 1
            continue
        close_list()
        paragraph.append(line)
        i += 1
    flush_paragraph()
    close_list()
    return "\n".join(out)


PREAMBLE = r"""\documentclass[UTF8,a4paper,11pt]{ctexart}
\usepackage[margin=22mm,headheight=14pt,footskip=12mm]{geometry}
\usepackage{amsmath,amssymb,array,longtable,booktabs,tikz,needspace,enumitem,fancyhdr,hyperref}
\usepackage{microtype}
\hypersetup{colorlinks=false,pdfborder={0 0 0},pdfauthor={Learn},bookmarks=false}
% 圆圈数字需要专门字体补字形；该字体只在 Windows 上有，缺了就退回主字体，
% 不因换操作系统而整份 PDF 编译失败
\IfFontExistsTF{Segoe UI Symbol}{\newfontfamily\circledfont{Segoe UI Symbol}}{\newcommand{\circledfont}{}}
\newcolumntype{P}[1]{>{\raggedright\arraybackslash}p{#1}}
\setlength{\LTleft}{0pt}\setlength{\LTright}{0pt}
\setlength{\parindent}{0pt}\setlength{\parskip}{.65em}
\linespread{1.18}
\raggedbottom
\setcounter{secnumdepth}{0}
\setlist{leftmargin=2.2em,itemsep=.4em,topsep=.5em}
\ctexset{section={format=\Large\bfseries\sffamily,beforeskip=1.35em,afterskip=.65em},
subsection={format=\large\bfseries\sffamily,beforeskip=1em,afterskip=.45em}}
\newcommand{\chaptertitle}[1]{\Needspace{8\baselineskip}\noindent{\LARGE\bfseries\sffamily #1}\par\vspace{4mm}\hrule\vspace{6mm}}
\newcommand{\CompactQuestion}[2]{\par\noindent\textbf{#1.}\ #2\par\vspace{.8em}}
\newcommand{\PracticeQuestion}[3]{\par\Needspace{4\baselineskip}\noindent\begin{minipage}{\linewidth}\textbf{#1.}\ #2\par\noindent\rule{0pt}{#3mm}\par\end{minipage}\par}
\newcommand{\ExamQuestion}[4]{\par\Needspace{6\baselineskip}\noindent\begin{minipage}{\linewidth}\textbf{#1.}\ #2\par#3\noindent\rule{0pt}{#4mm}\par\end{minipage}\par}
\newcommand{\CompactQuestionColon}[2]{\par\noindent\textbf{#1：}\ #2\par\vspace{.8em}}
\newcommand{\PracticeQuestionColon}[3]{\par\Needspace{4\baselineskip}\noindent\begin{minipage}{\linewidth}\textbf{#1：}\ #2\par\noindent\rule{0pt}{#3mm}\par\end{minipage}\par}
\newenvironment{noteblock}{\par\vspace{.25em}\begin{list}{}{\leftmargin=1.4em\rightmargin=0pt\topsep=0pt\parsep=.35em\partopsep=0pt}\item[]\small}{\end{list}\vspace{.15em}}
\pagestyle{fancy}\fancyhf{}\fancyfoot[C]{\small @@DOCNAME@@\hspace{1.2em}第\,\thepage\,页}\renewcommand{\headrulewidth}{0pt}
\begin{document}
"""


def map_tex(info: dict) -> str:
    nodes = [n for n in info.get("nodes", []) if n.get("title")]
    if not nodes:
        return ""
    title = info.get("title") or "知识清单"
    subtitle = info.get("subtitle", "")
    cols = 2 if len(nodes) <= 4 else 3
    width = (1 - 0.04 * (cols - 1)) / cols
    out = [r"\thispagestyle{empty}"]
    out.append(r"\noindent{\sffamily\fontsize{23}{27}\selectfont\bfseries " + inline(title) + r"}\par")
    if subtitle:
        out.append(r"\vspace{2mm}\noindent{\sffamily\small " + inline(subtitle) + r"}\par")
    out.append(r"\vspace{3mm}\noindent\rule{\linewidth}{.8pt}\par\vspace{8mm}")
    for i, node in enumerate(nodes):
        if i % cols == 0:
            if i:
                out.append(r"\par\vspace{6mm}")
            out.append(r"\noindent")
        else:
            out.append(r"\hfill")
        lines = [t for t in node.get("lines", []) if t][:2]
        body = r"\\[.35em]".join(inline(t) for t in lines)
        # 标题已自带 U01 一类单元编号时，不再重复输出左上角序号
        numbered = not re.match(r"^U\d", node["title"])
        head = (r"{\sffamily\footnotesize\color{black!45}" + f"{i + 1:02d}" + r"}\par\vspace{1.2mm}") if numbered else ""
        out.append(
            r"\begin{minipage}[t]{" + f"{width:.3f}" + r"\linewidth}\vspace{0pt}"
            + head
            + r"{\sffamily\bfseries " + inline(node["title"]) + r"}\par"
            + (r"\vspace{1.2mm}{\footnotesize " + body + r"}\par" if body else "")
            + r"\end{minipage}"
        )
    out.extend([r"\par\vfill", r"\clearpage"])
    return "\n".join(out)


def split_row(text: str) -> list[str]:
    return [c.strip() for c in text.strip().strip("|").split("|")]


def is_rule_row(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-+:?", c) for c in cells)


def auto_map(markdown: str) -> dict:
    lines = markdown.lstrip("\ufeff").splitlines()
    title = next((HEADING.match(l.strip()).group(2) for l in lines if HEADING.match(l.strip()) and l.strip().startswith("# ")), "")
    skip = ("使用说明", "缺口", "待核", "记录与调整", "调整规则", "起点与依据", "阶段划分")
    header_cells = {"编号", "题号", "日期", "知识点", "时间", "阶段", "任务"}
    nodes = []
    current: dict | None = None
    for raw in lines:
        text = raw.strip()
        heading = HEADING.match(text)
        if not heading:
            if current is None:
                continue
            if text.startswith("|"):
                cells = split_row(text)
                if cells and not is_rule_row(cells) and cells[0] not in header_cells:
                    current["rows"] += 1
            elif text and len(text) <= 40 and len(current["lines"]) < 2:
                current["lines"].append(text)
            continue
        level, name = len(heading.group(1)), heading.group(2)
        if level == 2:
            if any(word in name for word in skip):
                current = None
                continue
            current = {"title": name, "lines": [], "rows": 0}
            nodes.append(current)
        elif level == 3 and current is not None and len(current["lines"]) < 2:
            current["lines"].append(name)
    for node in nodes:
        rows = node.pop("rows", 0)
        if rows and not node["lines"]:
            node["lines"].append(f"{rows} 个知识点")
        elif rows:
            node["lines"].append(f"共 {rows} 条")
    return {"title": title, "subtitle": f"{len(nodes)} 个单元", "nodes": nodes}


def doc_title(markdown: str) -> str:
    """取文档一级标题，用作页脚的文档名，便于对照照片属于哪一份。"""
    for raw in markdown.lstrip("\ufeff").splitlines():
        heading = HEADING.match(raw.strip())
        if heading and heading.group(1) == "#":
            text = re.sub(r"\*\*|`|\$", "", heading.group(2)).strip()
            return text[:28]
    return ""


def required_labels(markdown: str) -> list[str]:
    """提取题号里带「必答」标记的题，用于在首页直接列出要交哪几题。"""
    labels: list[str] = []
    for raw in markdown.splitlines():
        match = QUESTION.match(raw.strip())
        if match and "必答" in (match.group(2) or ""):
            if match.group(1) not in labels:
                labels.append(match.group(1))
    # 讲义里题号顺序不连续（A1、A2、M1、A3…），列出时按 A1→A6→M1 排，读者好对
    return sorted(labels, key=lambda s: (re.sub(r"\d+", "", s), int(re.sub(r"\D", "", s) or 0)))


SUBMIT_NOTE = (
    r"\noindent{\small 交法：@@NEED@@写「题号 + 答案」就行，不用抄题干、不用排版。"
    r"直接说给我、或写纸上拍照都行，需要画图、写公式的题才拍照。其余是自检题，不用交。}\par\vspace{2.5mm}"
)
# 套卷是整卷模拟，交法与讲义不同：整卷做完整卷拍，才看得出时间分配与取舍
EXAM_NOTE = (
    r"\noindent{\small 交法：整卷做完按页拍照发回，或按「题号 + 答案」一条条报；"
    r"页脚印卷名与页码，缺页直接说。\par\vspace{2.5mm}"
)


def render(source: Path, output: Path, kind: str, layout: str, map_mode: str, config: dict) -> None:
    markdown = source.read_text(encoding="utf-8")
    list_style = r"\setlist[enumerate]{label=\arabic*）}" if kind == "errors" else ""
    cover = ""
    # 只有知识清单首页放导图；单元讲义、补漏讲义、综合套卷、错题本一律直接从正文开始
    if kind == "knowledge" and map_mode != "none":
        info = config.get(kind) if isinstance(config, dict) else None
        if not info:
            info = auto_map(markdown)
        cover = map_tex(info) + "\n"
    body = body_tex(markdown, kind, layout)
    # 宽松版是拿来手写作答的：在第一页标题下写明交回方式，省得回头翻对话
    if layout == "loose" and kind in ("lesson", "exam"):
        note = SUBMIT_NOTE if kind == "lesson" else EXAM_NOTE
        if kind == "lesson":
            need = required_labels(markdown)
            lead = "本单元只交 %d 题（%s）。" % (len(need), "、".join(need)) if need else ""
            note = note.replace("@@NEED@@", lead)
        lines = body.split("\n")
        for index, line in enumerate(lines):
            if line.startswith("\\chaptertitle{"):
                lines.insert(index + 1, note)
                break
        body = "\n".join(lines)
    preamble = PREAMBLE.replace("@@DOCNAME@@", escape_tex(doc_title(markdown)))
    tex = preamble + list_style + "\n" + cover + body + "\n\\end{document}\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(tex, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--kind", choices=["knowledge", "lesson", "errors", "exam"], required=True,
                        help="knowledge：知识清单；lesson：单元讲义；errors：错题本")
    parser.add_argument("--layout", choices=["compact", "loose"], default="compact")
    parser.add_argument("--map", choices=["auto", "none"], default="auto",
                        help="auto：知识清单按文档结构自动生成首页导图（节点数由内容决定）；none：不生成。仅对 knowledge 生效")
    parser.add_argument("--map-config", type=Path, help="可选：手动指定知识清单导图节点（节点数任意），覆盖自动提取")
    args = parser.parse_args()
    config = {}
    if args.map_config:
        if args.map_config.exists():
            config = json.loads(args.map_config.read_text(encoding="utf-8"))
        else:
            raise SystemExit(f"--map-config 指向的文件不存在：{args.map_config}")
    render(args.source, args.output, args.kind, args.layout, args.map, config)


if __name__ == "__main__":
    main()
