# 导出证据表与 RIS

先按[记录与去重](merge.md)生成 `merged.json`。在技能目录运行下例，把文件名换成项目中的绝对路径。Python 3.9+ 标准库即可。可省略其中一个输出，目录须已存在，文件须为新文件。

```bash
python3 scripts/export.py merged.json --csv evidence.csv --ris library.ris
```

## 证据表

CSV 使用带 BOM 的 UTF-8，每组一行，包含待核组。保留原始 JSON，按 `group` 回查 `items` 中从 1 开始的组号。脚本沿用合并结果，不自行筛选相关性。若仅导出入选文献，另存选中组的 `items` 并把 `groups` 更新为入选组数，原始 `records` 和 `review` 也要保留。

- 题录优先使用 `title`、`authors`、`year`、`source`、`doi`、`doc_type`、`volume`、`issue`、`pages`。作者建议用字符串数组，英文姓名内的逗号会保留。文献类型未知时 RIS 用通用类型。
- `evidence_level` 或 `evidence` 填实际依据，如题录、摘要、试读、全文。未填时，有摘要文本记为摘要，其余记为题录。若 `trial=true` 或 `complete_article=false`，最高标为试读。仅下载文件不算读过全文。`reason` 填相关或排除理由。
- `tiers`、`keywords`、`cited` 保留输入的收录信息、关键词和被引数。多值用竖线分隔，计数不相加。收录信息须另行核实适用年份。
- `provenance` 按记录保存批次、原始行号、证据层级及已提供的数据库、工具、轮次、查询、详情链接、种子文献、引文方向等。原始值与汇总冲突时查回原记录。CSV 对可能被表格软件当成公式的单元格加前导单引号。

## 导入 Zotero 前

筛查 `review` 和 `ris_eligible`。合并时标记的待核组、行内有复核提示的组，以及题录字段冲突、年份或 DOI 格式异常的组都跳过 RIS。修正原始记录后重新合并并导出到新文件。缺项留空，未标记也不代表全部字段已核验。

核对终端返回的 `csv_rows`、`review_groups` 和 `ris_records`。若全部待核，RIS 文件为空。RIS 的 N1 备注包含来源信息，分享前检查是否有私人检索词和敏感链接。脚本离线生成文件，不写入 Zotero。确认需导入时，在 Zotero 的“文件 → 导入”中选择 RIS，并核对作者、类型、卷期页及重复条目。
