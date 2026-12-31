"""Group literature records locally, retaining provenance and all conflicting rows."""
import argparse
import json
from pathlib import Path
import re
import unicodedata
from collections import Counter, defaultdict

if __package__:
    from .cnki_fields import COMPLETE_STATUSES, check_source_statuses, interrupted, sanitize
else:
    from cnki_fields import COMPLETE_STATUSES, check_source_statuses, interrupted, sanitize


EXTERNAL_STATUSES = COMPLETE_STATUSES | {"tool_output", "exported_json", "warning"}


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
    if not isinstance(data, dict):
        raise ValueError("请提供成功的题录数组或 fields/rows 数据")
    if data.get("status") == "external_unverified":
        if "verified" in data and data["verified"] is not False:
            raise ValueError("外部工具输出不能直接标记为本项目已核验")
        if not isinstance(data.get("source_tool"), str) or not data["source_tool"].strip():
            raise ValueError("外部工具批次缺少 source_tool")
        if (not isinstance(data.get("source_status"), str)
                or clean(data["source_status"]) not in EXTERNAL_STATUSES or interrupted(data)):
            raise ValueError("外部工具批次状态未完成或无法识别")
        check_source_statuses(data.get("source_statuses"))
        if "rows" in data or "fields" in data or not isinstance(data.get("records"), list):
            raise ValueError("外部工具批次 records 应为单独的题录数组")
        return data["records"]
    if "status" in data and clean(data["status"]) not in COMPLETE_STATUSES:
        raise ValueError("批次状态未完成或无法识别，请保存进度后续查")
    if (interrupted(data) or ("verified" in data and data["verified"] is not True)
            or (isinstance(data.get("retrieval"), dict) and data["retrieval"].get("verified") is False)):
        raise ValueError("批次受阻、未完成或条件未核实，请保存进度后续查")
    if "records" in data:
        if "rows" in data or "fields" in data or not isinstance(data["records"], list):
            raise ValueError("records 应为单独的题录数组")
        if data.get("verified") is not True:
            raise ValueError("浏览器整页记录须核实后标记 verified=true")
        return data["records"]
    fields, rows = data.get("fields"), data.get("rows")
    if not isinstance(fields, list) or not isinstance(rows, list) or "title" not in fields:
        raise ValueError("无法识别数据结构，请先规范为题录数组")
    if (not all(isinstance(f, str) and f.strip() for f in fields) or len(set(fields)) != len(fields)
            or any(not isinstance(r, list) or len(r) != len(fields) for r in rows)):
        raise ValueError("列名重复或列数不一致")
    return [dict(zip(fields, r)) for r in rows]


def read_batch(data):
    """Validate the batch and separate external metadata from operator readback."""
    rows = sanitize(unpack(data))
    if not all(isinstance(r, dict) for r in rows):
        raise ValueError("每条记录应为对象")
    if isinstance(data, dict) and data.get("status") == "external_unverified":
        source_fetched = data.get("source_fetched")
        source_total = data.get("source_total_hits")
        if source_fetched is not None and (type(source_fetched) is not int or source_fetched != len(rows)):
            raise ValueError("外部工具 source_fetched 与 records 条数不一致")
        if source_total is not None and (type(source_total) is not int or source_total < 0):
            raise ValueError("外部工具 source_total_hits 应为非负整数")
        if source_total is not None and (source_total < len(rows) or (source_total and not rows)):
            raise ValueError("外部工具 source_total_hits 与 records 条数矛盾")
        if clean(data["source_status"]) == "warning" and (data.get("source_code") != "NO_RESULTS" or rows):
            raise ValueError("外部工具 warning 状态须明确为无结果")
        query = data.get("query", "")
        if not isinstance(query, str):
            raise ValueError("外部工具 query 应为文本")
        trace_fields = ("source_status", "source_code", "source_total_hits", "source_fetched",
                        "source_conditions", "source_statuses")
        info = sanitize({key: data[key] for key in (*trace_fields, "source_tool") if key in data})
        info.update(status="external_unverified", query=sanitize(query))
        for index, row in enumerate(rows, 1):
            if not isinstance(row.get("title"), str) or not row["title"].strip():
                raise ValueError(f"第 {index} 条外部记录缺少有效题名")
            claim = row.pop("evidence_level", None) or row.get("evidence")
            if claim and claim != "题录":
                row.setdefault("source_evidence_claim", claim)
            row["evidence"] = "题录"
            row.setdefault("tool", info["source_tool"])
            if info["query"] and not row.get("query"):
                row["query"] = info["query"]
            for key in trace_fields:
                if info.get(key) is not None:
                    row[key] = info[key]
        return rows, info
    if not isinstance(data, dict) or "verified" not in data:
        if not rows and isinstance(data, dict) and data.get("total"):
            raise ValueError("结果总数非零却未取得记录")
        return rows, {"status": "unverified" if rows else "unverified_empty"}

    info = sanitize({k: data[k] for k in ("query", "expected_query", "total", "page", "page_size", "first_title",
                     "last_title", "expected_source", "year_from", "year_to", "searched_at") if k in data})
    if not isinstance(info.get("query"), str) or not info["query"].strip():
        raise ValueError("缺少结果页回显的 query")
    if "expected_query" in info and clean(info["expected_query"]) != clean(info["query"]):
        raise ValueError("实际回显与预期检索式不符")
    start, end = info.get("year_from", 1000), info.get("year_to", 9999)
    if type(start) is not int or type(end) is not int or not 1000 <= start <= end <= 9999:
        raise ValueError("年份范围无效")
    total = info.get("total")
    if type(total) is not int or total < 0:
        raise ValueError("total 应为非负整数")
    if total == 0:
        if rows or info.get("first_title") or info.get("last_title") or info.get("page", 1) != 1:
            raise ValueError("零命中与结果行矛盾")
        return rows, dict(info, status="verified_zero")
    page, size = info.get("page"), info.get("page_size")
    if type(page) is not int or type(size) is not int or min(page, size) <= 0:
        raise ValueError("page 和 page_size 应为正整数")
    if len(rows) != min(size, total - (page - 1) * size) or not rows:
        raise ValueError("本页条数与回显总数、页码或每页条数不符")
    for key, row in (("first_title", rows[0]), ("last_title", rows[-1])):
        if not clean(info.get(key)) or clean(row.get("title")) != clean(info[key]):
            raise ValueError(f"{key} 与本页题名不符")
    for i, row in enumerate(rows, 1):
        if row.get("query") and clean(row["query"]) != clean(info["query"]):
            raise ValueError(f"第 {i} 条检索条件与回显不符")
        if "expected_source" in info and (not clean(info["expected_source"])
                or clean(row.get("source") or row.get("journal")) != clean(info["expected_source"])):
            raise ValueError(f"第 {i} 条来源与限定不符")
        year = clean(row.get("year"))
        if ("year_from" in info or "year_to" in info) and (
                not re.fullmatch(r"[0-9]{4}", year) or not start <= int(year) <= end):
            raise ValueError(f"第 {i} 条年份与限定不符")
        row["query"] = info["query"]
        if info.get("searched_at"):
            row.setdefault("searched_at", info["searched_at"])
    return rows, dict(info, status="verified_page", pages=(total + size - 1) // size)


def merge(batches):
    records, known, titles = [], defaultdict(set), defaultdict(set)
    counts, info, coverage = {}, {}, {}
    page_keys, zeros = defaultdict(set), set()
    for label, data in batches:
        label = sanitize(label)
        if not label or label in counts:
            raise ValueError("每批须有不同的非空名称")
        try:
            rows, meta = read_batch(data)
        except ValueError as exc:
            raise ValueError(f"{label} 批次无法合并，{exc}") from exc
        info[label] = meta
        counts[label] = len(rows)
        query = meta.get("query")
        if meta["status"] == "verified_zero":
            if query in coverage:
                raise ValueError(f"{label} 同一检索的零命中与已有页面矛盾")
            zeros.add(query)
        if meta["status"] == "verified_page":
            if query in zeros:
                raise ValueError(f"{label} 同一检索的页面与零命中矛盾")
            seen = coverage.setdefault(query, {"total": meta["total"], "page_size": meta["page_size"],
                                       "pages": meta["pages"], "observed": []})
            if (seen["total"], seen["page_size"]) != (meta["total"], meta["page_size"]):
                raise ValueError(f"{label} 同一检索的总数或分页变化，请重新回读")
            if meta["page"] in seen["observed"]:
                raise ValueError(f"{label} 同一检索重复提交同一页")
            seen["observed"].append(meta["page"])
        keys = tuple(identity(row) for row in rows)
        if meta["status"] == "verified_page":
            if keys in page_keys[query]:
                raise ValueError(f"{label} 不同页的整页题录重复，请重新回读结果表")
            page_keys[query].add(keys)
        for index, (row, (title, doi, key)) in enumerate(zip(rows, keys), 1):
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
    result, unique, new = [], dict.fromkeys(counts, 0), dict.fromkeys(counts, 0)
    for group, items in groups.items():
        new[items[0][1]["batch"]] += 1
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
    for seen in coverage.values():
        seen["observed"].sort()
        seen["all_pages"] = len(seen["observed"]) == seen["pages"]
    return {"input": counts, "batch_info": info, "coverage": coverage,
            "groups": len(result), "exclusive_groups": unique, "new_groups": new,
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
    summary = {k: v for k, v in report.items() if k not in ("items", "batch_info", "coverage")}
    summary["batch_status"] = {name: b["status"] for name, b in report["batch_info"].items()}
    summary["queries_with_missing_pages"] = sum(not c["all_pages"] for c in report["coverage"].values())
    print(json.dumps(summary, ensure_ascii=False))
