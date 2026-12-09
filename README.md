# Learn

一个用于 AI agent 的学习 skill：根据考纲、教材、课件等材料建立知识清单，把知识点划成单元逐个讲透，再依据真实作答整理错题并调整后续单元内容

## 能做什么

- 制作一份知识清单，同时承担单元划分职责：每个知识模块一个单元（U01、U02……），写明覆盖的知识点、前置单元和掌握标准；每个知识点标注**类型**（概念／方法／证明／程序／语言／案例）和**目标层级**（L1 了解—L5 创造），类型决定用什么题型讲与考，层级决定学到什么程度算够；不制定按日期的备考计划
- 统一用入门级详细讲解生成自成体系的单元讲义：单元内知识点逐个讲透；**题型按知识点类型挑**，方法型用填步题降难度，概念型用正例反例与辨析，不把概念点硬塞进四段式填空
- 批改后逐点判定掌握状态（未学／未验证／未掌握／已掌握）；只要还有知识点未掌握，就出补漏讲义 `U07-补漏-01`、`U07-补漏-02`……一轮轮补到该单元全部掌握，不看日期
- 作答只有一种格式：**题号 + 答案**，一行一条。**每单元只标 3—4 道「必答」题**（覆盖全部知识点，是判定唯一依据），其余为自检题不交；直接说、语音说、写纸上拍照都行，不抄题干、不打印整份、不改文件名、不建目录。只有画图或写公式的题才拍照。套卷例外——整卷做完整卷拍，才看得出时间分配与取舍
- 全部单元掌握后进入综合阶段：用脚本从知识清单推导覆盖矩阵（并集覆盖全部知识点，题型由「类型 × 层级」交叉决定），再出若干套综合卷；做完统一汇总跨套表现，只对未充分掌握的知识点出一份跨单元的总补漏，并配验证小卷
- 概念类知识点不靠选择题判定：选择题只测再认，简答要求自己提取与表述；两者分开判定，“选择对、简答错”记为识别型掌握
- 根据用户的实际作答制作错题本；演示错误会标为模拟，不计入真实掌握状态
- 用户主动要求时，为某个单元绘制 SVG 总结导图，可选生成 PNG 预览
- 通过 XeLaTeX 或 LuaLaTeX 编译知识清单、单元讲义和错题本 PDF；知识清单首页带概览图（节点数按实际单元数决定，不固定六个）；单元讲义按 `单元/U01-单元名` 独立成夹；各文件夹顶层只放最终 PDF，Markdown、`.tex` 和其他源文件放在对应的 `源文件` 子目录

## 适用科目与已知边界

**覆盖机制与科目无关**：知识点编号、逐点核对、状态四档、覆盖矩阵并集校验、补漏闭环，换一门课照用。会随科目变的是两处判定口径——**知识点类型**（决定练什么）和**目标层级**（决定考到什么程度），都在知识清单里显式标出，见 [知识点类型与题型选择](references/knowledge-types.md)。

排版层只认**题型词**（证明、作图、计算、简答、名词解释……），不认题号和科目——题号叫 `A1`、`T1` 还是 `①②③` 都不影响留白。

已在经管类真实产物（9 单元、47 知识点）和数学、编程样例上验证过：公式、分式、上下标、代码块、表格、圆圈数字都能正常编译。

已知边界：

- **插图**：脚本不处理 `![](...)`，需要配图的讲义请直接写 `.tex` 或用文字描述。生物、地理、机械制图这类强依赖插图的科目要先扩展转换器。
- **嵌套列表**会被压平成一层。
- **总结导图**：`render_summary_map.py` 固定接收 4—6 个 `branches`，只画一层；分支更多的科目要改脚本或直接写 SVG。
- **圆圈数字**优先用 Segoe UI Symbol（Windows）；其他系统自动退回主字体，不报错但字形可能略小。
- 单元划分默认“一章一单元”；课纲若按专题或题型组织，就按实际模块划，规则不变。

## 输出目录

```text
科目或比赛/
├── 知识清单.pdf
├── 源文件/          知识清单的 Markdown、LaTeX 与参考材料
├── 单元/
│   └── U01-运营管理概述/
│       ├── U01-运营管理概述-紧凑排版型.pdf
│       ├── U01-运营管理概述-宽松排版型.pdf    打印后在题目下方手写
│       ├── 作答-U01.md                      默认不生成，仅电脑作答时按需
│       ├── U01-补漏-01-紧凑排版型.pdf      有未掌握知识点时才出
│       ├── U01-补漏-01-宽松排版型.pdf
│       └── 源文件/  讲义与补漏文本、LaTeX、学习记录.md
└── 综合测试/
    ├── 综合卷-01/
    │   ├── 综合卷-01-紧凑排版型.pdf
    │   ├── 综合卷-01-宽松排版型.pdf
    │   └── 源文件/
    ├── 综合-补漏-01/                       汇总后只出一份，跨单元
    └── 源文件/  覆盖矩阵.md、掌握汇总.md
```

后续单元按真实学习进度逐个建立，用户提交作答或错题后更新对应单元的 `学习记录.md`，逐点判定掌握状态；仍有未掌握的知识点就继续出下一轮补漏讲义。全部单元掌握后才出综合卷，做完统一汇总再出总补漏。

## 仓库内容

仓库只有三层：入口指令、按阶段按需加载的细则、可执行脚本。不含教材、试卷、作答或生成的成品。

```text
learn/
├── SKILL.md                      唯一入口指令，agent 只读这一份就能起步
├── README.md                     给人看的说明（本文件）
├── LICENSE                       MIT
├── requirements.txt              可选依赖：仅 PNG 输出需要 Pillow
├── .gitignore                    白名单：只让指令、细则、脚本进仓库
├── .gitattributes                统一 LF 换行
├── references/                   细则，由 SKILL.md 在对应阶段链接过去
│   ├── source-search.md          资料检索与书目核对
│   ├── prepare-and-plan.md       知识清单、单元划分、层级推导
│   ├── knowledge-types.md        类型 × 层级 → 题型与掌握标准
│   ├── unit-study.md             归纳式讲解、单元讲义、必答制、作答回收
│   ├── question-check.md         出题四维合理性检验：出前自检 + 出后复核
│   ├── mock-exam.md              覆盖矩阵、套卷、跨套汇总
│   ├── latex-export.md           Markdown → LaTeX → PDF
│   └── visual-map-design.md      总结导图的设计约束
├── scripts/                      除可选 PNG 外只用 Python 标准库
│   ├── render_study_pdf.py       Markdown → 可重编译 .tex（四类文档）
│   ├── compile_study_pdf.py      .tex → PDF，调用 xelatex/lualatex
│   ├── plan_exam.py              知识清单 → 覆盖矩阵草稿 + 三项校验
│   ├── check_questions.py        题目机械核对：题号/答案/必答覆盖/题型禁用词
│   ├── make_answer_sheet.py      按需生成作答文件，默认流程不触发
│   ├── check_answer_images.py    图片作答的题号核对，仅在分不清时兜底
│   └── render_summary_map.py     JSON → SVG，可选 PNG
└── examples/
    ├── mini-lesson.md            两页讲义示例，用于自检渲染链路
    └── summary-map.json          总结图的输入示例
```

只有 `SKILL.md` 是必读的；`references/` 里的七份细则按阶段加载，最小流程（建清单 → 讲一个单元 → 判一次）不会读到全部。`scripts/` 都可以单独跑，不依赖 agent 上下文，改脚本不必动指令。

## 安装

### 用户级：所有项目可用

把仓库克隆或复制到当前 agent 的 skills 目录，目录名保持 `learn`（必须与 frontmatter 的 `name` 一致），然后重启或重新加载 skills。

```bash
git clone https://github.com/rewedy/learn.git ~/.workbuddy/skills/learn
```

```text
Codex           ~/.codex/skills/learn/SKILL.md
Claude Code     ~/.claude/skills/learn/SKILL.md
WorkBuddy       ~/.workbuddy/skills/learn/SKILL.md
```

### 项目级：只在该项目里生效

WorkBuddy 把 skill 放进项目根目录的 `.workbuddy/skills/learn`，随项目走，团队成员共享同一份规则：

```bash
# 在项目根目录执行
mkdir -p .workbuddy/skills
git clone https://github.com/rewedy/learn.git .workbuddy/skills/learn
```

目录名同样必须是 `learn`（与 frontmatter 的 `name` 一致）。项目级与用户级可以并存，项目级只在这个工作区可用；重启或重新加载 skills 后生效。

校验：目录里应有 `SKILL.md`，且首行 frontmatter 的 `name` 为 `learn`；新建对话说「我准备复习××，课件在这里」，能先出知识清单而不是直接讲课，即加载成功。

示例请求：

```text
我准备复习运营管理，课件在桌面，请先建立知识清单和单元划分
开始 U01
A1 输出是家具，A3 面包厂能库存、面包店不行，M1 运营不等于生产实物
A4 见图                                  ← 只有需要作图或写公式的题才拍照
U01 还有三个知识点没掌握，出补漏讲义
九个单元都学完了，出三套综合卷
综合卷做完了，汇总一下出总补漏
根据 U01 的知识和错题绘制总结思维导图
```

## 运行环境

- Python 3.10 或更新版本
- PDF：XeLaTeX 或 LuaLaTeX，以及 `ctex`、`amsmath`、`tikz` 等常用 LaTeX 宏包
- 总结图 PNG：Pillow，使用 `pip install -r requirements.txt` 安装
- 总结图 SVG：只需 Python 标准库
- 生成 PNG 时需提供中文字体；脚本可自动查找常见字体，也可用 `--font` 和 `--bold-font` 指定

## 脚本

```text
scripts/render_study_pdf.py      常用 Markdown → LaTeX
scripts/compile_study_pdf.py     LaTeX → PDF
scripts/make_answer_sheet.py     讲义或套卷 Markdown → 作答文件（按需，默认流程不用）
scripts/check_answer_images.py   核对图片作答的题号与漏交
scripts/check_questions.py       题目机械核对（答案/必答覆盖/概念型禁用题型），需人工复核推理与超纲
scripts/plan_exam.py             知识清单 → 覆盖矩阵草稿（题型由类型×层级推导）+ 三项校验
scripts/render_summary_map.py    JSON → SVG，可选 PNG
```

只有知识清单默认用 `--map auto` 生成首页概览图：节点由文档标题自动提取，数量随内容决定，不固定为六个。需要人工指定节点时用 `--map-config` 传入 JSON（节点数任意）；`--map none` 可关闭概览图。单元讲义与错题本不生成概览图。

`--kind` 取 `knowledge`（知识清单）、`lesson`（单元讲义与补漏讲义）、`exam`（综合套卷）、`errors`（错题本）四者之一。作答空白按题型词自动给，不认题号和科目：套卷为选择 12mm、填空 15mm、名词解释 45mm、计算 65mm、简答 70mm、作图 72mm、证明／编程 85mm、论述 90mm；讲义练习为填步 26mm、计算／简答 50mm、作图 65mm、证明／编程 75mm。答案另起页。

覆盖矩阵由 `plan_exam.py` 从知识清单推导，不手填；改层级或加知识点后重跑，矩阵是结果、知识清单才是源：

```text
python scripts/plan_exam.py 科目/源文件/知识清单.md --out 科目/综合测试/源文件/覆盖矩阵.md
```

脚本按「类型 × 层级」给每个知识点定题型，按知识点数量与高层级占比定套数，并校验三件事：并集是否覆盖全部知识点、L2 及以上每点是否至少有一次产出型、单套容量是否过量。知识清单缺「类型」或「层级」列时直接报错，并指出该补在哪。

作答文件默认不生成，只在学习者明确要求电脑打字作答时用 `make_answer_sheet.py` 生成，题号从讲义 Markdown 提取，与 PDF 一致：

```text
python scripts/make_answer_sheet.py 科目/单元/U01-单元名/源文件/U01-单元名.md 科目/单元/U01-单元名/作答-U01.md
```

脚本遇到“答案”标题即停，答案区不会被当成题目；每题输出“题号＋题型标签＋题干摘要”和一行 `答：`。讲义改了题号就重新生成。

总结图输入为 JSON，包含 `eyebrow`、`title`、`subtitle`、`status`、`description`、`core_label`、`core_title`、`core_subtitle`、`core_foot`、`workload`、`error_count`、`legend`、`note_legend`、`footer`，以及 4—6 个 `branches`；每个分支填写 `side`、`category`、`title`、`rule`、`detail`，如有错题再填写 `error.number`、`error.label`、`error.mistake`、`error.fix`；无错题时填写 `check` 与 `check_fix`

```text
python scripts/render_summary_map.py examples/summary-map.json summary.svg --png summary.png
```

具体工作流程见 [SKILL.md](SKILL.md)，设计与资料检索规则见 [references](references)

## 自检

克隆后不需要任何教材，用自带示例就能跑通整条渲染链路：

```text
python scripts/render_study_pdf.py examples/mini-lesson.md /tmp/mini.tex --kind lesson --layout loose
python scripts/compile_study_pdf.py /tmp/mini.tex /tmp/mini.pdf
```

`mini-lesson.md` 只有两页，却覆盖了最容易出问题的几处：表格列宽、行内与独立公式、代码块、题号带「必答·题型」标签、按题型给留白、页脚印单元名与页码。转换不报错、PDF 里中文与公式正常，说明本机环境可用；反之先按「运行环境」一节排查。


## 内容边界

仓库只包含 skill 指令和生成脚本，不包含教材、历年试卷、用户作答或生成的个人学习文件；使用资料时请核对来源与授权

## 许可证

本项目基于 [yoli-mi/good-learning](https://github.com/yoli-mi/good-learning) 修改，原项目同以 MIT 许可发布。原版权声明保留在 [LICENSE](LICENSE) 中，修改部分版权归 rewedy。

[MIT](LICENSE)
