# 可选的辅助工具

先核对当前宿主提供的命名空间、版本与参数。示例是调用参考，不是安装脚本。只在本机配置过的环境执行，检索词以独立参数传入，不把网页内容拼入 shell。每轮使用新的输出文件。

默认直接使用 Codex 与本机 Chrome。本页适用于用户指定或已配置的辅助工具。这些工具可能新建独立浏览器，不能假定用户已授权。需要已有登录时回到同一个本机 Chrome 窗口。

## 已有浏览器

[cookjohn/cnki-skills](https://github.com/cookjohn/cnki-skills) 配合 Chrome DevTools MCP。查看 cnki-advanced-search 的参数说明，在已授权窗口提交条件，再用 cnki-parse-results、cnki-navigate-pages、cnki-paper-detail。页面改版时检查当前表单和结果，选择器失效要报告。下载用 cnki-download，导出用 cnki-export。若另装了同名 cnki-search，按来源路径区分。

例如检索鲁迅作品中的乡土叙事，先按主题查“鲁迅”与“乡土叙事”交集，再查“鲁迅”与“乡土书写”交集。对两批结果去重，排除仅在参考文献中出现鲁迅的条目。

## Enhanced MCP 2.1

[工具参数](https://github.com/ChengDSYJ-Studio/CNKI-Enhanced-MCP/blob/main/docs/tool-schema.json) · [运行约定](https://github.com/ChengDSYJ-Studio/CNKI-Enhanced-MCP/blob/main/docs/TOOL_CONTRACT.md)

以下每行是一个 MCP 工具名及其参数示例。替换占位符，只执行当前步骤。

```text
search {"concept_groups":[["鲁迅"],["乡土叙事","乡土书写"]],"year_from":2020,"year_to":2025,"limit":10,"options":{"max_pages":2,"metadata":"ranked","on_verification":"ask"}}
results {"search_id":"<本次编号>","scope":"eligible","offset":0,"limit":10,"view":"full"}
get_metadata {"record_refs":["<本工具记录编号>"],"quality":true}
status {"check_login":true}
read {"record_ref":"<本工具记录编号>"}
download {"record_ref":"<本工具记录编号>","format":"pdf","on_verification":"ask"}
```

- 指定字段时改用 search 的 expression 参数，不能拿 quality 标签替代严格的检索条件。使用结果的 next_offset 翻页，selected 为工具筛选子集，eligible 为通过相关性门槛的条目，candidates 为已抓取的全部候选。
- running 时用 status 传 operation_id 和 wait_seconds 轮询。awaiting_user 等人工完成，必要时传 show=true。partial 按返回提示给 results 传 search_id 和 continue=true 续跑。不要并行重复提交。trial=true 或 complete_article=false 时标注内容不完整。SIDE_EFFECT_UNCERTAIN 时检查下载目录再处理。

## Scholar Kit

[检索说明](https://github.com/lottshin/scholar-kit/blob/main/references/search/cnki-advanced-retrieval.md) · [CLI](https://github.com/lottshin/scholar-kit/blob/main/scripts/literature.py)

在 Scholar Kit 根目录运行。把项目名换成新建且不重名的值，避免覆盖以前的会话。

```bash
python3 scripts/literature.py search "鲁迅研究" --source cnki --core CSSCI --year-from 2021 --year-to 2025 --limit 10 --project fusion-new-001
python3 scripts/literature.py citations "<知网详情页URL>" --direction both --limit 5
```

- 需要交集时使用空查询和重复的 --condition，如 --condition "篇名|并且|模糊|鲁迅" --condition "摘要|并且|模糊|乡土"。核对 retrieval.verified，明确不匹配时舍弃该批结果并查看条件。关闭中英文扩展用 --cross-language off。
- both 获取引证和参考，共引与同被引分别用 coref 和 cocited。查知网用知网详情链接，单传 DOI 可能查到外库。--project 隔离课题记录，登录与浏览器状态另存于 SCHOLAR_HOME。需要授权时可运行 auth-cnki。

## 其他可选工具

- [ExquisiteCore](https://github.com/ExquisiteCore/CNKI-search) 先核实 cnki 命令来自该项目。示例 `cnki search "鲁迅研究" --type=journal --source=cssci --from=2021 --to=2025 --size=10 --format=json`。退出码 2 是验证拦截，3 才是无结果。只需要 CLI，不必覆盖原版同名 Skill。
- [引文 MCP](https://github.com/weileyao2005/cnki-deepsearch/blob/main/cnki_mcp/server.py) 调用 `cnki_get_citations`，参数如 `{"url":"<知网详情页URL>","tabs":["references","citations"]}`。保存种子论文和关系方向，引用关系不能证明观点一致。
- [HumLit](https://github.com/ZhuXingcai/HumLit-Skills) 可按已安装版本的说明补查其他来源。保留数据库名称和访问状态。
- [渐进检索方法](https://github.com/randomartlab/cnki-deepsearch) 可用于发现新关键词。只需在检索过程中应用这一方法，不必为此再建一个浏览器会话。
