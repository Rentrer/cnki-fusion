# 记录与去重

使用当前研究项目内的新目录，保留题录来源和检索批次。示例命令从技能目录执行，实际请将各输入输出路径换为项目内绝对路径。Python 3.9+，无网络请求，不覆盖输出。不把未核实的站点文字拼进 shell。可以直接从第 2 步开始。

## 1. 导入批量题录

检索量大且知网页面提供本地导出时，在同一已登录的 Chrome 中使用可见的导出控件。只选本次目标文献，避免更改已有收藏。优先使用本地 RefWorks 纯文本或 RIS。若入口会向其他服务发送题录，先核对授权，取不到文件就按可见记录写 JSON。不要把网页 HTML、CAJ、二进制文档或付费正文直接传给脚本。

```bash
python3 scripts/records.py initial.txt --query "主题 鲁迅" -o initial.json
python3 scripts/records.py more.ris --query "篇名 鲁迅 AND 主题 乡土" -o more.json
```

默认 CNKI 和 UTF-8，可用 --database 更正数据库，--encoding gb18030 或 --encoding utf-16 切换编码。脚本识别常见 RT 开头的 RefWorks 和 TY 至 ER 的 RIS 字段。页码优先用 SP、EP，RefWorks 缺 SP 时尝试 OP。不同模板含义可能不同，须对照原件。核对条数、首尾题名、作者和缺失字段，保留原始导出。导入默认标记为“题录”，读过摘要后再修改阅读层级。避免写入含会话票据的链接。

### 已有工具的 JSON 输出

ExquisiteCore CNKI-search 的 `SearchResult` 对象可用 `--format cnki-search-json` 导入。HumLit 的搜索 JSON 或题录导出数组可用 `--format humlit-json`。优先保留含各来源状态和检索条件的搜索输出。HumLit 导出数组可能没有这些信息，可用 `--query` 补记检索词。适配器只处理已有本地文件。

```bash
python3 scripts/records.py cnki-search.json --format cnki-search-json -o cnki.json
python3 scripts/records.py humlit-search.json --format humlit-json -o humlit.json
python3 scripts/merge.py cnki.json humlit.json -o merged.json
```

输出标记为 `external_unverified`，保留上游工具、成功状态、检索条件及抓取数量。HumLit 的 `NO_RESULTS` 会保留为空的未核验批次。失败、部分成功和计数矛盾会中止导入。外部批次不计入分页覆盖或已核验零命中，已有记录的证据等级为题录。实际阅读后按[阅读补充](export.md)另存核验记录。

## 2. 浏览器记录和阅读补充

**整页记录。** 每页独立保存 UTF-8 JSON，文件名区分刊名、字段与页码。确认结果页已更新后，先从页面回显记录条件、排序、总数、页码、每页条数与首尾题名，再录入整页。不要从已录入的条目反推这些校验值。`verified` 由操作者确认，脚本只做一致性检查。以下示例均为虚构。

```json
{
  "status": "completed", "verified": true,
  "query": "期刊库，摘要 深度访谈，精确刊名 示例刊，2024–2026，扩展关闭，发表时间降序",
  "total": 1, "page": 1, "page_size": 20,
  "first_title": "示例论文", "last_title": "示例论文",
  "expected_source": "示例刊", "year_from": 2024, "year_to": 2026,
  "records": [
    {"title":"示例论文","authors":["甲"],"source":"示例刊","year":2025,"doc_type":"journal","database":"CNKI","tool":"Chrome","evidence":"题录"}
  ]
}
```

同一检索各页保持完全相同的 `query`，不要在其中写页码。不同数据库、检索字段、扩展、排序或时间范围要写清差异。可把预期回显另填 `expected_query`，脚本只比对规范化后的文字。限定单一刊名时提供 `expected_source`，有年份限制时填 `year_from` 或 `year_to`，脚本逐行核对。可另填 `searched_at`。论文页码写 `pages`，引文位置另按[阅读证据](export.md)记录。追引文用 `seed_title` 和 `relation`。

**零命中与中断。** 仅在条件核实且页面明确显示零条时采用下例。若出现验证、等待或失败，把状态、上次成功的文件名、实际条件、续查位置和原因写进工作目录的 `progress.json`，不要把它作为检索结果。含 `partial`、`awaiting_user`、未知状态、`verified=false` 或错误标记的批次会中止本次合并，保留原输入，不生成结果。先合并成功批次，另列缺口。

```json
{"status":"completed","verified":true,"query":"篇名 示例题名，精确","total":0,"records":[]}
```

**已有材料或节选。** 可直接传题录数组或单层 `fields/rows` 对象。未附回读信息时只表示已取得的记录，记为 `unverified`，空数组和空表记为 `unverified_empty`，都不能证明知网命中总数。只取部分行时记清取数范围，切勿填成已核实的整页。若提供 `verified=true`，须同时具备整页或零命中的回读信息。

## 3. 合并

```bash
python3 scripts/merge.py initial.json more.json -o merged.json
```

先按规范化 DOI 和题名分组。缺 DOI 时比较题名、完整作者序列、年份和出处。只有唯一匹配时才并入有 DOI 的组。字段缺失时倾向保留。`items[].records` 保留来源记录、批次与原始行号。`review` 提示核实版本、卷期和作者。

- `batch_info` 给出各批次状态和回读信息。`coverage` 按非零整页检索列出已见页码 `observed` 与总页数 `pages`。同一检索出现总数变化、零与非零冲突、重复页码或不同页整页题录相同时，先回查再合并。
- 终端的 `queries_with_missing_pages` 仅统计传入的整页记录里有缺页的检索。另查 `progress.json` 核对尚未传入的轮次。`all_pages` 只核对页码是否齐全，不能证明所有相关文献都已找到。
- `new_groups` 按输入顺序把每个去重组计入首次出现的批次。`exclusive_groups` 只计仅在一批出现的组。两者都属于候选统计，需另算入选数。
- 合并时会清理链接和常见凭据字段。保留受限原件在本地，筛选后按[证据表与 RIS](export.md)导出。
