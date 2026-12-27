"""从 merge.py 的 JSON 结果离线生成 CSV 证据表和 RIS 题录。"""

import argparse
import csv
import json
import re
import unicodedata
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit


FIELDS = ("title", "authors", "year", "source", "doi", "doc_type", "volume", "issue", "pages")
EXTRA = ("url", "database", "tool", "round", "tiers", "keywords", "cited", "evidence", "reason")
TRACE = ("doi", "evidence_level", "trial", "complete_article", "review", "query", "searched_at",
         "seed", "seed_title", "seed_url", "relation", "record_id", "note", "relevance_reason")
HEADERS = ("group", *FIELDS, *EXTRA, "basis", "batches", "review", "ris_eligible", "provenance")
TYPES = {
    "journal": "JOUR", "期刊": "JOUR", "期刊论文": "JOUR", "journal article": "JOUR",
    "thesis": "THES", "master": "THES", "doctor": "THES", "phd": "THES",
    "学位论文": "THES", "硕士": "THES", "博士": "THES", "硕士论文": "THES", "博士论文": "THES",
    "conference": "CPAPER", "会议论文": "CPAPER", "newspaper": "NEWS", "报纸": "NEWS",
    "book": "BOOK", "图书": "BOOK",
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def text(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(filter(None, map(text, value)))
    if isinstance(value, dict):
        return compact(value)
    # A field cannot create another RIS tag or a new spreadsheet row.
    return " ".join(str(value).replace("\0", "").split())


def safe_cell(value):
    probe = unicodedata.normalize("NFKC", value)
    if re.match(r"^[\s\x00-\x1f\ufeff\u200b]*[=+@-]", probe):
        return "'" + value
    return value


def names(value):
    # Preserve commas inside names such as "Smith, Jane".
    return [s.strip() for s in re.split(r"[;；、]", text(value)) if s.strip()]


def evidence(row):
    level = text(row.get("evidence_level") or row.get("evidence"))
    if row.get("trial") is True or row.get("complete_article") is False:
        return level if level in ("题录", "摘要") else "试读"
    return level or ("摘要" if text(row.get("abstract")) else "题录")


def summarize(group, number):
    if not isinstance(group, dict) or not isinstance(group.get("records"), list) or not group["records"]:
        raise ValueError(f"第 {number} 组缺少有效 records")
    values = {key: {} for key in (*FIELDS, *EXTRA, "batches")}
    flags = [text(group.get("review"))]
    origins = []
    for record in group["records"]:
        if (not isinstance(record, dict) or not isinstance(record.get("row"), dict)
                or not text(record.get("batch")) or not isinstance(record.get("index"), int)):
            raise ValueError(f"第 {number} 组缺少 batch、index 或 row")
        row = record["row"]
        if not isinstance(row.get("title"), str) or not text(row["title"]):
            raise ValueError(f"第 {number} 组缺少题名")
        if row.get("review"):
            flags.append(text(row["review"]))
        fields = dict(row, batches=record["batch"], evidence=evidence(row),
                      authors=names(row.get("authors") or row.get("author")),
                      source=row.get("source") or row.get("journal"),
                      reason=row.get("reason") or row.get("relevance_reason"),
                      doc_type=row.get("doc_type") or row.get("type"))
        for key, bucket in values.items():
            value = text(fields.get(key))
            if not value:
                continue
            if key == "doi":
                value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
                if not re.fullmatch(r"10\.[0-9]{4,9}/\S+", value):
                    flags.append("DOI 格式待核")
            if key == "year" and not re.fullmatch(r"[0-9]{4}", value):
                flags.append("年份待核")
            norm = unicodedata.normalize("NFKC", value).casefold() if key in FIELDS else value
            bucket.setdefault(norm.replace(" ", "") if key == "title" else norm, value)
        origin = {"batch": record["batch"], "index": record["index"], "level": fields["evidence"]}
        for key in (*EXTRA, *TRACE):
            if key in row:
                origin[key] = row[key]
        origins.append(origin)

    flags.extend(f"{key} 冲突" for key in FIELDS if len(values[key]) > 1)
    review = "; ".join(dict.fromkeys(filter(None, flags)))
    result = {key: " | ".join(bucket.values()) for key, bucket in values.items()}
    result.update(group=str(number), basis=text(group.get("basis")), review=review,
                  ris_eligible="否" if review else "是", provenance=compact(origins))
    return result


def ris(row):
    kind = TYPES.get(row["doc_type"].casefold(), "GEN")
    tags = [("TY", kind), ("TI", row["title"])]
    tags.extend(("AU", author) for author in names(row["authors"]))
    tags.extend([("PY", row["year"]), ("DO", row["doi"]), ("VL", row["volume"]),
                 ("IS", row["issue"]), ({"JOUR": "JO", "THES": "PB"}.get(kind, "T2"), row["source"])])
    if row["pages"]:
        pages = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", row["pages"])
        if pages:
            tags.extend([("SP", pages[1]), ("EP", pages[2])])
        else:
            tags.append(("SP", row["pages"]))
    origins = json.loads(row["provenance"])
    keywords = {}
    for origin in origins:
        keywords.update(dict.fromkeys(names(origin.get("keywords"))))
        url = text(origin.get("url"))
        if not re.fullmatch(r"https?://\S+", url, flags=re.I):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.hostname and parsed.username is None and not any(tag == "UR" for tag, _ in tags):
                tags.append(("UR", url))
        except ValueError:
            continue
    tags.extend(("KW", word) for word in keywords)
    tags.append(("N1", f"组 {row['group']} · {row['provenance']}"))
    return "".join(f"{key}  - {text(value)}\n" for key, value in tags if value) + "ER  - \n\n"


def export(report, csv_path=None, ris_path=None):
    if not isinstance(report, dict) or not isinstance(report.get("items"), list):
        raise ValueError("请输入 merge.py 输出的 JSON")
    rows = [summarize(g, n) for n, g in enumerate(report["items"], 1)]
    if report.get("groups") != len(rows):
        raise ValueError("groups 与 items 数量不一致")
    paths = [p for p in (csv_path, ris_path) if p is not None]
    if not paths or len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("请指定 --csv 或 --ris，两者路径不能相同")
    for path in paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"拒绝覆盖 {path}")
        if not path.parent.is_dir():
            raise NotADirectoryError(f"输出目录不存在 {path.parent}")
    with ExitStack() as stack:
        table = stack.enter_context(csv_path.open("x", encoding="utf-8-sig", newline="")) if csv_path else None
        library = stack.enter_context(ris_path.open("x", encoding="utf-8", newline="")) if ris_path else None
        if table:
            writer = csv.DictWriter(table, fieldnames=HEADERS, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: safe_cell(value) for key, value in row.items()})
        if library:
            for row in rows:
                if not row["review"]:
                    library.write(ris(row))
    pending = sum(bool(row["review"]) for row in rows)
    return {"groups": len(rows), "review_groups": pending, "csv_rows": len(rows) if csv_path else 0,
            "ris_records": len(rows) - pending if ris_path else 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--csv", type=Path, help="新建 UTF-8 CSV 证据表")
    parser.add_argument("--ris", type=Path, help="新建 RIS，跳过待复核组")
    args = parser.parse_args()
    try:
        report = json.loads(args.input.read_text(encoding="utf-8-sig"))
        print(compact(export(report, args.csv, args.ris)))
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
