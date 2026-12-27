# 记录与去重

使用当前研究项目内的新目录，保留题录来源和检索批次。示例命令从技能目录执行，实际请将各输入输出路径换为项目内绝对路径。Python 3.9+，无网络请求，不覆盖输出。不把未核实的站点文字拼进 shell。可以直接从第 2 步开始。

## 1. 导入批量题录

检索量大且知网页面提供导出时，在同一已登录的 Chrome 中使用可见的导出控件。只选本次目标文献，避免更改已有收藏。优先导出 RefWorks 纯文本或 RIS。取不到文件就按可见记录写 JSON。不要把网页 HTML、CAJ、二进制文档或付费正文直接传给脚本。示例分别是两种可选格式。

```bash
python3 scripts/records.py initial.txt --query "主题 鲁迅" -o initial.json
python3 scripts/records.py more.ris --query "篇名 鲁迅 AND 主题 乡土" -o more.json
```

默认 CNKI 和 UTF-8，可用 --database 更正数据库，--encoding gb18030 或 --encoding utf-16 切换编码。脚本识别常见 RT 开头的 RefWorks 和 TY 至 ER 的 RIS 字段，不能兼容所有导出模板。核对条数、首尾题名、作者和缺失字段，保留原始导出。导入默认标记为“题录”，读过摘要后再修改证据级别。避免写入含会话票据的链接。

## 2. 浏览器记录和阅读补充

每轮已验证数据存成单独的 UTF-8 JSON 数组，文件名表示轮次。可直接输入 Enhanced 的单层 fields/rows 对象。作者推荐数组，source 为刊名或出处。按实际情况补充卷期页、DOI、公开链接、来源筛选、证据层级、阅读笔记。引文关系用 seed_title 和 relation。以下仅为格式示例，内容虚构。

```json
[{"title":"演示文献甲","authors":["示例作者"],"source":"示例刊","year":2024,"doc_type":"journal","database":"示例库","tool":"Chrome","round":1,"query":"实际回显条件","evidence":"摘要","reason":"摘要直接讨论研究对象","url":"","doi":""}]
```

## 3. 合并

```bash
python3 scripts/merge.py initial.json more.json -o merged.json
```

先按规范化 DOI 和题名分组。缺 DOI 时比较题名、完整作者序列、年份和出处。只有唯一匹配时才并入有 DOI 的组。字段缺失时倾向保留。保留 items[].records、批次与原始行号。review 是复核提示，仍需检查不同版本、卷期和作者。exclusive_groups 表示只在某一批出现的组数，不代表新增相关。失败的批次单列，不能写成空数组。核实筛选后按 [证据表与 RIS](export.md) 导出。
