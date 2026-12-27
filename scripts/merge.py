"""Group literature records locally, retaining provenance and all conflicting rows."""
import argparse
import json
from pathlib import Path
import re
import unicodedata
from collections import Counter, defaultdict


def clean(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip().casefold()


def identity(row):
    title = "".join(clean(row.get("title")).split())
    if not title or not isinstance(row["title"], str):
        raise ValueError("缺少有效 title")
    authors = row.get("authors") or row.get("author") or ""
    if isinstance(authors, list):
        authors = ";".join(map(str, authors))
    authors = re.sub(r"\s*[,、;]\s*", ";", clean(authors)).strip(";")
    year = clean(row.get("year"))
    source = clean(row.get("source") or row.get("journal"))
    key = (title, authors, year, source)
    if not authors or not source or not re.fullmatch(r"[0-9]{4}", year):
        key = None
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", clean(row.get("doi")))
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        doi = ""
    return title, doi, key


def unpack(data):
    if isinstance(data, list):
        return data
    if not isinstance(data, dict) or data.get("error") or data.get("isError"):
        raise ValueError("请提供成功的题录数组或 fields/rows 数据")
    fields, rows = data.get("fields"), data.get("rows")
    if not isinstance(fields, list) or not isinstance(rows, list) or "title" not in fields:
        raise ValueError("无法识别数据结构，请先规范为题录数组")
    if len(set(fields)) != len(fields) or any(not isinstance(r, list) or len(r) != len(fields) for r in rows):
        raise ValueError("列名重复或列数不一致")
    return [dict(zip(fields, r)) for r in rows]


def merge(batches):
    records, known, titles = [], defaultdict(set), defaultdict(set)
    counts = {}
    for label, data in batches:
        if not label or label in counts:
            raise ValueError("每批须有不同的非空名称")
        rows = unpack(data)
        counts[label] = len(rows)
        for index, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ValueError("每条记录应为对象")
            title, doi, key = identity(row)
            if doi:
                titles[doi].add(title)
                if key:
                    known[key].add(doi)
            records.append((title, doi, key, {"batch": label, "index": index, "row": row}))

    groups = defaultdict(list)
    for title, doi, key, item in records:
        if not doi and key and len(known[key]) == 1:
            doi = next(iter(known[key]))
        if doi:
            group = ("doi", doi, title)
        elif key and not known[key]:
            group = ("metadata", key)
        else:
            group = ("single", item["batch"], item["index"])
        groups[group].append((title, item))

    repeated = Counter(items[0][0] for items in groups.values())
    result, unique = [], dict.fromkeys(counts, 0)
    for group, items in groups.items():
        title = items[0][0]
        batches_seen = sorted({item["batch"] for _, item in items})
        if len(batches_seen) == 1:
            unique[batches_seen[0]] += 1
        flags = []
        if repeated[title] > 1:
            flags.append("同题多组，检查版本或标识")
        if group[0] == "doi" and len(titles[group[1]]) > 1:
            flags.append("同 DOI 异题，核实后再合并")
        result.append({"title": items[0][1]["row"]["title"], "basis": group[0],
                       "batches": batches_seen, "review": flags,
                       "records": [item for _, item in items]})
    return {"input": counts, "groups": len(result), "exclusive_groups": unique,
            "review_groups": sum(bool(g["review"]) for g in result), "items": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = merge((f.stem, json.loads(f.read_text(encoding="utf-8-sig"))) for f in args.files)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: v for k, v in report.items() if k != "items"}, ensure_ascii=False))
