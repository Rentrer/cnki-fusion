# CNKI Fusion for Codex

在 Codex 里用中文查知网文献。沿用你已经登录的 Chrome，按研究问题分轮检索，保留每篇文献的出处、入选理由和阅读进度。需要整理文献库时，可以导出 CSV 证据表和 Zotero 可导入的 RIS 文件。

[快速安装](#快速安装) · [使用示例](#使用示例) · [离线处理](#离线处理) · [常见问题](#常见问题) · [致谢与参考项目](#致谢与参考项目)

> 帮我查 2020 至 2025 年关于鲁迅小说乡土叙事的中文期刊论文。先选 5 篇，给出知网链接，逐篇说明为什么相关。标明哪些读了摘要，哪些只看到了题录。先别下载。

这个请求会引导 Codex 核对检索条件，按题名和摘要筛选，再列出可核查的文献。要继续做综述，可以追问“从前两篇的参考文献和引证文献补查一轮，标出新增文献及不同观点”。

## 快速安装

准备好可以访问本机 Chrome 的 Codex、已登录知网的 Chrome 个人资料，以及 Python 3.9 或更新版本。安装器和本地脚本只使用 Python 标准库。日常查询无需额外安装知网 MCP。

1. **连接 Chrome。** 在桌面客户端的“设置 → Computer Use → Google Chrome”中启用官方扩展。确认它安装在你已登录知网的那份 Chrome 个人资料中。可用性取决于客户端和工作区设置。参见 [OpenAI 浏览器扩展说明](https://developers.openai.com/codex/app/chrome-extension/)。
2. **获取项目。** 在 GitHub 选择 **Code → Download ZIP** 并解压，或运行下方的 Git 命令。进入包含 `install.py` 的目录。
3. **安装并检查。** 选用对应系统的命令，或把解压目录交给本机 Codex，使用下面的安装提示词。
4. **新开本机对话。** 直接说“帮我查几篇相关文献”，并给出研究主题。首次使用时按客户端提示允许访问相关站点。

```bash
git clone https://github.com/Rentrer/cnki-fusion.git
cd cnki-fusion
```

| 操作 | Windows | macOS / Linux |
| --- | --- | --- |
| 安装或升级 | `py -3 install.py --install` | `python3 install.py --install` |
| 检查文件与规则 | `py -3 install.py --check` | `python3 install.py --check` |
| 停用并备份 | `py -3 install.py --disable` | `python3 install.py --disable` |

<details>
<summary>交给本机 Codex 安装的提示词</summary>

> 请检查当前目录中的 install.py，用 Python 3.9 或更高版本运行 install.py --install，然后运行 install.py --check。允许安装 cnki-fusion 用户级技能、添加文献检索规则并备份旧版。保留其他配置，不安装第三方 MCP，不更改浏览器设置。结束后告诉我检查结果。

</details>

<details>
<summary>安装器会写入哪些文件？</summary>

- `~/.agents/skills/cnki-fusion/` 存放技能、参考文档和本地脚本。
- 在 `CODEX_HOME`（默认 `~/.codex`）中，安装器向生效的 `AGENTS.md` 或非空的 `AGENTS.override.md` 添加带标记的[文献检索规则](agents/route.md)。其他指令保留。相同版本重复安装不会重复追加规则。
- `~/.agents/cnki-fusion-backups/` 按需备份旧技能和原指令文件。停用会移走所安装的技能并移除本项目的规则段。请保留原安装包，备份目录可能包含个人配置，请勿上传。
- 安装器不联网，不改 Chrome 设置，也不负责连接账号。只想手动安装时，可将项目复制到上述技能目录，并将检索规则追加到生效的个人指令文件。

参见 [Codex 技能发现机制](https://developers.openai.com/codex/skills/) 和 [AGENTS.md 作用范围](https://developers.openai.com/codex/guides/agents-md/)。

</details>

## 使用示例

| 任务 | 可以直接对 Codex 说 |
| --- | --- |
| 核实引文 | “核实下面 8 条参考文献的作者、卷期和页码。找不到的保留原条目并标疑。” |
| 高级检索 | “查 2021 至 2025 年 CSSCI 期刊中的数字乡村治理研究。把期刊当前收录与发表年份收录分开。” |
| 方法与原页 | “查 2024 至 2026 年《新闻大学》的深度访谈研究，主题和摘要各查一轮，比较重合与新增。给出能在成刊核到两处独立受访者引文的样本，注明刊页和 PDF 页。” |
| 扩展关键词 | “先查乡土叙事，再从重点论文摘要提取新词补检，列出每一轮新增且相关的篇目。” |
| 追踪引文 | “从这篇论文出发，分开列出它引用的论文和后来引用它的论文，保留方向和链接。” |
| 整理证据 | “按观点整理研究现状，区分题录、摘要、试读、部分正文和全文。做成 CSV，另外导出 RIS，暂不写入 Zotero。” |
| 归档全文 | “只下载入选且机构已授权的论文，按年份、第一作者和题名归档，同一文件不要重复保存。” |

### 如何理解结果

[检索流程](references/research.md) 由 Codex 按当前页面执行。它先按研究对象拆分概念，再核对实际检索条件。需要补检时，从摘要、关键词和引文里找新线索。检索中断时保留批次、页码和末条题名，恢复前重新核对。

- **相关性**由 Codex 根据实际可见内容判断。期刊等级和被引量仅作辅助。没有覆盖全部结果时应说明已查看的范围。
- **方法类检索**默认分开查主题和摘要，固定其他筛选后取并集。保留各轮回显和页码。检索字段、页面命中数、去重候选数和最终入选数分别记录。
- **证据层级**取决于读到了什么。默认题录，实际读过再标摘要、试读、部分正文或全文。含摘要文本、下载状态另列。核实引语和页码时需要查看原文。
- **权限**由知网和机构订阅决定。出现登录、验证码或限流时暂停相应操作。验证拦截与真实零命中分开报告。详见 [Chrome 与权限](references/chrome.md)。

## 离线处理

手里已经有题录时，可以不打开浏览器，直接调用脚本。以下命令假设两轮检索结果已分别导出为 RefWorks 纯文本和 RIS。请使用独立的工作目录保存研究数据，每次指定新的输出文件名。

```bash
python3 scripts/records.py initial.txt --query "主题 鲁迅" -o initial.json
python3 scripts/records.py more.ris --query "篇名 鲁迅 AND 主题 乡土" -o more.json
python3 scripts/merge.py initial.json more.json -o merged.json
python3 scripts/export.py merged.json --csv evidence.csv --ris library.ris
```

也可离线导入已有的 ExquisiteCore CNKI-search 或 HumLit JSON。以下命令使用分别保存的上游输出。

```bash
python3 scripts/records.py cnki-search.json --format cnki-search-json -o cnki.json
python3 scripts/records.py humlit-search.json --format humlit-json -o humlit.json
python3 scripts/merge.py cnki.json humlit.json -o external-merged.json
python3 scripts/export.py external-merged.json --csv external-evidence.csv --ris external-library.ris
```

外部批次标记为 `external_unverified`，保留工具名、检索条件和可用的抓取数量，证据等级为题录。受阻、部分失败或计数矛盾的批次会被拒绝。详见[导入格式](references/merge.md#已有工具的-json-输出)和[能力合同](evals/capability-contract.json)。

Windows 可将 `python3` 替换为 `py -3`。只有一批数据时，给 `merge.py` 传一个 JSON 文件即可。浏览器取数可直接使用[整页 JSON 示例](references/merge.md)。未完成批次另存进度，脚本会拒绝带中断状态的输入。旧数组仍可使用，空数组无法证明网站零命中。

| 文件 | 用途 |
| --- | --- |
| [merged.json](references/merge.md) | 按 DOI 与题名分组。缺 DOI 时比较题名、作者、年份和出处。保留来源行、分页覆盖、各批新增和独有组数。 |
| [evidence.csv](references/export.md) | 每组一行，分别记录可用材料、实际阅读、原页定位、入选理由、证据和题录待核项。 |
| [library.ris](references/export.md) | 跳过缺作者、年份、来源或存在题录冲突的组。在 Zotero 中选择“文件 → 导入”。直接写库另需可用集成和用户授权。 |
| [已下载的 PDF](references/archive.md) | 用 `scripts/archive.py` 进行格式初筛、散列查重和规范命名。保留原件，不覆盖已有文件。 |

脚本只处理本机文件。请在分享导出结果前检查检索词、笔记、链接和个人信息。不要上传登录凭据、带访问票据的链接、机构受限全文或未脱敏的研究材料。

## 常见问题

**为什么说“查文献”时没触发？**
检查 `install.py --check` 和客户端技能列表，重新开一个本机会话。可用 `$cnki-fusion` 显式指定。模型选择、项目指令与同名旧版都可能影响自动调用。只润色、只读现有材料或明确指定其他数据库时会跳过知网。

**Chrome 已登录，为什么仍然提示登录？**
检查当前对话能否访问个人电脑，再用 `@Chrome` 指定已登录的知网页签。云端浏览器、内置浏览器和不同的 Chrome 个人资料各有自己的会话。请在知网页面完成验证，不要向聊天发送密码或 Cookie。

**如何验证安装？**
在项目根目录运行 `python3 -B -m unittest discover -s tests -v`。离线测试覆盖安装、备份、题录解析、上游 JSON 适配、能力合同、去重、导出和归档。真实的知网检索、权限、下载和 Zotero 导入需要在使用者的环境中验证。反馈问题时请说明系统、Python 版本、操作步骤及脱敏后的错误信息。

## 致谢与参考项目

这项工作的起点是 [cookjohn/cnki-skills](https://github.com/cookjohn/cnki-skills)。它把知网检索、期刊核验、下载和 Zotero 导出拆成了可复用的浏览器操作。CNKI Fusion 沿用这条思路，针对 Codex 的本机 Chrome 会话重新组织了检索流程，并加入可离线运行的题录处理脚本。

感谢下列作者和贡献者公开分享设计、使用说明和验证经验。两个同名的 DeepSearch 项目分别启发了引文追踪和关键词补检。

| 项目 | 对 CNKI Fusion 的启发 |
| --- | --- |
| [ChengDSYJ-Studio/CNKI-Enhanced-MCP](https://github.com/ChengDSYJ-Studio/CNKI-Enhanced-MCP) | 多字段检索、概念分组、反馈补检，以及记录检索覆盖范围与恢复进度。 |
| [lottshin/scholar-kit](https://github.com/lottshin/scholar-kit) | 回读实际检索条件，区分来源筛选和期刊核验，按不同方向追踪引文。 |
| [ExquisiteCore/CNKI-search](https://github.com/ExquisiteCore/CNKI-search) | 结构化题录、字段检索，以及区分验证拦截和真实零命中。 |
| [weileyao2005/cnki-deepsearch](https://github.com/weileyao2005/cnki-deepsearch) | 从种子论文出发，分别检查参考文献、引证文献和共引关系。 |
| [randomartlab/cnki-deepsearch](https://github.com/randomartlab/cnki-deepsearch) | 渐进式发现新关键词，逐篇判断相关性并记录阅读依据。 |
| [ZhuXingcai/HumLit-Skills](https://github.com/ZhuXingcai/HumLit-Skills) | 人文社科多源补检、证据分级和可追溯的研究记录。 |

上述项目各自独立维护，具体功能和授权条款见原仓库。本项目未捆绑这些项目的软件。已有相关工具的用户可参阅[可选接入说明](references/tools.md)。

CNKI Fusion 是独立社区项目，与中国知网、OpenAI、Zotero 及上述项目的维护者没有官方隶属或背书关系。请遵守数据库服务条款、机构授权范围和文献版权要求。
