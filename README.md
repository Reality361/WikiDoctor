# WikiDoctor

**An offline CLI for auditing Markdown knowledge bases maintained by people and AI agents.**

当笔记、手册和维护规则分散在多个目录，链接有效只是第一步。读者还需要能从索引找到相关页面，维护者需要知道各目录适用哪份规则，团队也需要在提交前识别可能误入版本库的资料。

WikiDoctor 把这些检查集中到一次扫描里。它在本地运行，用确定性的规则检查 Markdown、索引、AGENTS.md 和 Git 跟踪状态，并在报告中列出问题位置和修复建议。扫描只读取源文件，修复由维护者确认后执行。

**运行要求** · Python 3.11+ · 无第三方运行依赖 · Git 跟踪检查需要安装 Git

## 两条命令生成第一份报告

在项目根目录运行。项目自带一个可以公开使用的[示例知识库](examples/demo/)。

~~~console
python -m wikidoctor scan examples/demo
python -m wikidoctor report examples/demo --format html
~~~

在浏览器打开 **wikidoctor-report.html**。检查自己的知识库时，把 **examples/demo** 换成目标目录，含空格的路径用引号括起来。也可以从源码安装独立命令。

~~~console
python -m pip install .
wikidoctor --version
~~~

## 检查内容

| 检查项 | 报告中的发现 |
| --- | --- |
| **链接与页面** | 失效或越界的相对链接、缺失的标题锚点、孤立页面和空白 Markdown 文件。 |
| **索引覆盖** | 从索引出发，沿有效链接逐层检查哪些页面可以到达。能区分完全没有入链的孤立页，以及互相链接却未接入索引的页面。 |
| **Agent 规则覆盖** | 检查规则页中的相对链接，并标记缺少本级或上级非空 **AGENTS.md** 的目录。 |
| **内容一致性与时效** | 标记规范化后相同的段落、取值不同的同名事实字段，以及已过期或超过复核期限的日期字段。 |
| **凭据和 Git 跟踪** | 在常见文本文件中提示疑似凭据，并检查当前仍被 Git 跟踪的忽略项和策略禁止项。凭据检查只报告类别、路径和行号。 |

## 命令与报告

| 命令 | 用途 |
| --- | --- |
| **wikidoctor scan [目录]** | 在终端运行全部检查。 |
| **wikidoctor check-links [目录]** | 单独检查相对链接和标题锚点。 |
| **wikidoctor duplicates [目录]** | 单独检查重复段落。 |
| **wikidoctor report [目录] --format html** | 生成 HTML 报告，列出检查项、文件位置和修复建议。 |

省略目录时扫描当前目录。**report** 默认为 Markdown，也可显式指定 **--format markdown**。默认报告名为 **wikidoctor-report.md** 或 **wikidoctor-report.html**，写入当前目录。用 **--output** 指定新文件，或用 **--output -** 输出到终端。若目标文件已存在，请换一个路径。

默认在发现错误时返回退出码 **1**。用 **--fail-on warning** 可让提醒也导致失败，用 **--fail-on none** 可在发现问题时照常生成报告并返回 **0**。配置、参数或输出错误返回 **2**。

## 配置检查规则

按需在目标知识库根目录创建 **.wikidoctor.toml**。以下均为可选项。

~~~toml
index = ["知识索引.md"]
exclude = ["archive", "imports/drafts"]
require_agents = true
duplicate_min_chars = 40
stale_after_days = 365

# 自定义列表会替换内置的 Git 跟踪限制。
git_blocked = [".env", ".env.*", "*.pem", "*.key", "*.pdf", "private/*", "raw/*"]
git_allowed = [".env.example", ".env.sample"]
~~~

- 省略 **index** 时，依次尝试根目录下的 **知识索引.md**、**index.md**、**README.md**、**目录.md** 和 **首页.md**，采用第一个可读的入口。设为 **[]** 可关闭索引覆盖检查。
- **exclude** 作用于整个扫描。无斜杠的模式按文件或目录名匹配，含斜杠的模式按库内相对路径匹配。模式区分大小写，路径使用正斜杠。
- 重复段落默认至少 **40** 个字符。**stale_after_days** 默认是 **0**，设为正数即可检查距离上次确认或更新的天数。

时间和事实检查使用可读的 Markdown 字段。例如，两页分别记录 **事实.手册状态：已审核** 和 **事实.手册状态：待审核** 时，报告会指出两处记录。**有效至：2026-06-30** 用于判断是否过期，**最后确认：2026-01-15** 可与 **stale_after_days** 配合使用。

## 检查范围

链接检查支持常见的 Markdown 内联链接、引用式链接、图片链接、百分号编码路径和标题锚点。带索引、README 或概览页的目录可以作为导航入口。外部网址、绝对路径、Obsidian 双括号链接和 HTML 链接超出扫描范围。

内容检查比较显式字段与规范化文本。事实值有差异时，请结合记录日期和适用范围判断。凭据规则覆盖部分常见格式的 UTF-8 文本，Git 检查覆盖当前索引和忽略规则。

## 开发与持续集成

[GitHub Actions](.github/workflows/ci.yml) 在 Windows 和 Linux 上安装项目、运行单元测试，并扫描示例知识库。可在本地运行同一套测试。

~~~console
python -m unittest discover -s tests -v
wikidoctor scan examples/demo --fail-on warning
~~~
