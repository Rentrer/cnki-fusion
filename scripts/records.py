"""Read local CNKI RefWorks text or RIS exports into normalized JSON for merge.py."""
import argparse
import json
from pathlib import Path
import re
from collections import defaultdict

if __package__:
    from .cnki_fields import document_type, sanitize
else:
    from cnki_fields import document_type, sanitize


def parse(data, database="CNKI", query=""):
    lines = data.lstrip("\ufeff").strip().splitlines()
    if not lines:
        raise ValueError("导出文件为空")
    ris = bool(re.match(r"^TY\s+-", lines[0]))
    tag_pattern = r"^([A-Z][A-Z0-9])\s+-\s?(.*)$" if ris else r"^([A-Z][A-Z0-9])(?:\s+(.*))?$"
    first = "TY" if ris else "RT"
    records, tags, last = [], defaultdict(list), None
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        m = re.match(tag_pattern, line)
        if not m:
            if last is None:
                raise ValueError(f"第 {number} 行未识别，请使用标准 RIS 或 RefWorks 纯文本")
            tags[last][-1] += " " + line.strip()
            continue
        key, value = m[1], (m[2] or "").strip()
        if key == first and tags:
            if ris:
                raise ValueError(f"第 {number} 行前缺少 RIS 结束标记")
            records.append(tags)
            tags = defaultdict(list)
        if not tags and key != first:
            raise ValueError(f"第 {number} 行缺少 {first} 起始标记")
        if ris and key == "ER":
            records.append(tags)
            tags, last = defaultdict(list), None
        else:
            tags[key].append(value)
            last = key
    if tags:
        if ris:
            raise ValueError("RIS 末条记录不完整")
        records.append(tags)

    rows = []
    for i, tags in enumerate(records, 1):
        def pick(*keys):
            return next((v for k in keys for v in tags.get(k, []) if v), "")
        def many(key):
            return [s.strip() for v in tags.get(key, []) for s in re.split(r"[;；]", v) if s.strip()]
        title = pick("TI", "T1")
        if not title:
            raise ValueError(f"第 {i} 条缺少题名，请核对原件")
        kind = document_type(pick(first))
        year = pick("PY", "YR", "Y1")
        pages = pick("SP")
        if pages and pick("EP") and pages != pick("EP"):
            pages += "-" + pick("EP")
        if not pages and not ris:
            pages = pick("OP")
        row = dict(title=title, authors=many("AU") or many("A1"), year=year.split("/")[0],
                   source=pick("JF", "JO", "T2", "J2") or (
                       pick("PB") if kind in ("thesis", "master", "doctor") else ""),
                   doi=pick("DO"), url=pick("UR", "LK", "UL"), doc_type=kind,
                   volume=pick("VL", "VO"), issue=pick("IS"), pages=pages,
                   keywords=many("KW") or many("K1"), abstract=pick("AB", "N2"),
                   database=database, tool="RIS" if ris else "RefWorks", query=query,
                   evidence="题录", record_id=i)
        rows.append({k: v for k, v in sanitize(row).items() if v})
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", required=True, type=Path)
    p.add_argument("--query", default="")
    p.add_argument("--database", default="CNKI")
    p.add_argument("--encoding", choices=("utf-8-sig","gb18030","utf-16"), default="utf-8-sig")
    a = p.parse_args()
    try:
        rows = parse(a.input.read_text(encoding=a.encoding), a.database, a.query)
        with a.output.open("x", encoding="utf-8") as out:
            json.dump(rows, out, ensure_ascii=False, indent=2)
        print(json.dumps({"records":len(rows)}))
    except (ValueError, OSError) as exc:
        p.error(str(exc))
