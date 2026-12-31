"""Read RefWorks, RIS, CNKI-search, or HumLit exports into JSON for merge.py."""
import argparse
import json
from pathlib import Path
import re
from collections import defaultdict

if __package__:
    from .cnki_fields import COMPLETE_STATUSES, check_source_statuses, document_type, interrupted, sanitize
else:
    from cnki_fields import COMPLETE_STATUSES, check_source_statuses, document_type, interrupted, sanitize


EXTERNAL_TOOLS = {"cnki-search": "ExquisiteCore/CNKI-search", "humlit": "HumLit"}
COMMA_SEPARATED_AUTHORS = {"arxiv", "base", "crossref", "dblp", "openalex", "semantic scholar"}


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


def _query_text(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("q", "query", "keyword", "expression"):
            query = value.get(key)
            if isinstance(query, str) and query.strip():
                return query.strip()
    return ""


def _external_row(item, number, source, query, conditions=None,
                  source_total_hits=None, source_fetched=None, source_statuses=None):
    if not isinstance(item, dict):
        raise ValueError(f"第 {number} 条外部记录应为 JSON 对象")
    title = item.get("title") or item.get("TI")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"第 {number} 条外部记录缺少题名")

    journal = (item.get("journal") or item.get("journal_title") or item.get("venue")
               or item.get("publication") or item.get("publication_title"))
    upstream_source = item.get("source")
    upstream_source = upstream_source.strip() if isinstance(upstream_source, str) else ""
    source_name = upstream_source.casefold()
    if source == "cnki-search":
        journal = journal or upstream_source
        database = "CNKI"
    else:
        database = "CNKI" if source_name in {"cnki", "cnki-export"} else upstream_source or "HumLit"

    year = (item.get("year") or item.get("pub_year") or item.get("publication_year")
            or item.get("date") or "")
    year = str(year).strip()
    match = re.match(r"^([0-9]{4})(?![0-9])", year)
    if match:
        year = match.group(1)

    row = {
        "title": title.strip(),
        "authors": _external_names(item.get("authors") or item.get("author") or [],
                                  comma_separated=source == "humlit" and source_name in COMMA_SEPARATED_AUTHORS),
        "year": year,
        "source": journal or "",
        "doi": item.get("doi") or "",
        "url": item.get("url") or item.get("link") or "",
        "doc_type": document_type(item.get("doc_type") or item.get("type") or ""),
        "volume": item.get("volume") or "",
        "issue": item.get("issue") or item.get("number") or "",
        "pages": item.get("pages") or item.get("page_range") or "",
        "abstract": item.get("abstract") or "",
        "institutions": item.get("institutions") or [],
        "citation": item.get("citation") or item.get("citation_preview") or "",
        "citation_error": item.get("citation_error") or "",
        "cited": item.get("cited", item.get("cited_by")),
        "downloads": item.get("downloads"),
        "fund": item.get("fund") or "",
        "keywords": _external_names(item.get("keywords") or item.get("keyword") or []),
        "database": item.get("database") or database,
        "tool": EXTERNAL_TOOLS[source],
        "query": query,
        "evidence": "题录",
        "record_id": (item.get("record_id") or item.get("source_id") or item.get("id")
                      or item.get("filename") or item.get("seq") or number),
    }
    if conditions is not None:
        row["source_conditions"] = conditions
    if source_total_hits is not None:
        row["source_total_hits"] = source_total_hits
    if source_fetched is not None:
        row["source_fetched"] = source_fetched
    if source_statuses is not None:
        row["source_statuses"] = source_statuses
    # Keep the upstream reading claim visible without treating it as locally reviewed evidence.
    if item.get("evidence_level") or item.get("evidence"):
        row["source_evidence_claim"] = item.get("evidence_level") or item.get("evidence")
    return sanitize({key: value for key, value in row.items() if value is not None})


def _external_names(value, comma_separated=False):
    if isinstance(value, str):
        separators = r"[,，;；、]" if comma_separated else r"[;；、]"
        return [name.strip() for name in re.split(separators, value) if name.strip()]
    if isinstance(value, dict):
        name = value.get("name") or " ".join(
            str(value.get(key) or "").strip() for key in ("given", "family") if value.get(key))
        return [name] if name else []
    if not isinstance(value, list):
        return value
    names = []
    for item in value:
        if isinstance(item, dict):
            name = item.get("name") or " ".join(
                str(item.get(key) or "").strip() for key in ("given", "family")
                if item.get(key))
            if name:
                names.append(name)
        elif item:
            names.append(item)
    return names


def _require_count(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} 应为非负整数")
    return value


def _reject_json_constant(value):
    raise ValueError(f"输入不是有效 JSON，包含 {value}")


def parse_external_json(data, source, fallback_query=""):
    """Normalize supported external tool JSON without upgrading its verification level."""
    try:
        value = json.loads(data, parse_constant=_reject_json_constant)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("输入不是有效 JSON") from exc

    if isinstance(value, dict) and interrupted(value):
        raise ValueError("上游批次受阻或尚未完成")

    if source == "cnki-search":
        if not isinstance(value, dict):
            raise ValueError("CNKI-search JSON 须为 SearchResult 对象")
        if "status" in value and str(value["status"]).strip().casefold() not in COMPLETE_STATUSES:
            raise ValueError("CNKI-search 上游批次受阻或尚未完成")
        query_data = value.get("query")
        results = value.get("results")
        if not isinstance(query_data, dict) or not isinstance(results, list):
            raise ValueError("CNKI-search JSON 缺少 query 对象或 results 数组")
        total = _require_count(value.get("total_hits"), "total_hits")
        fetched = _require_count(value.get("fetched"), "fetched")
        if fetched != len(results) or total < fetched:
            raise ValueError("CNKI-search 的 total_hits、fetched 与 results 条数不一致")
        if total and not fetched:
            raise ValueError("CNKI-search total_hits 非零但没有抓取到记录")
        query = _query_text(query_data)
        if not query:
            raise ValueError("CNKI-search query 缺少检索词")
        rows = [_external_row(item, i, source, query, query_data, total, fetched)
                for i, item in enumerate(results, 1)]
        return sanitize({"status": "external_unverified", "source_tool": EXTERNAL_TOOLS[source],
                         "source_status": "tool_output", "query": query,
                         "source_conditions": query_data, "source_total_hits": total,
                         "source_fetched": fetched, "records": rows})

    if source != "humlit":
        raise ValueError("不支持的 JSON 来源")

    conditions = None
    source_statuses = None
    source_status = "exported_json"
    source_code = None
    query = ""
    if isinstance(value, dict):
        status = str(value.get("status", "")).strip().casefold()
        results = value.get("results")
        if status == "warning":
            if value.get("code") != "NO_RESULTS":
                raise ValueError("HumLit warning 状态不是已知的无结果状态")
            results = value.get("results", [])
            if results != [] or _require_count(value.get("count", 0), "count") != 0:
                raise ValueError("HumLit NO_RESULTS 状态与返回记录矛盾")
            source_code = "NO_RESULTS"
        elif "status" in value and status not in COMPLETE_STATUSES:
            raise ValueError(f"HumLit 上游状态为 {status}，拒绝导入")
        if value.get("cnki_error"):
            raise ValueError("HumLit 批次含未完成的知网检索")
        if not isinstance(results, list):
            raise ValueError("HumLit JSON 缺少 results 数组")
        if "count" in value and _require_count(value["count"], "count") != len(results):
            raise ValueError("HumLit count 与 results 条数不一致")
        source_statuses = value.get("source_statuses")
        check_source_statuses(source_statuses)
        conditions = value.get("retrieval")
        query = _query_text(value.get("query"))
        if not query and isinstance(conditions, dict):
            query = _query_text(conditions.get("requested")) or _query_text(conditions)
        source_status = status or "exported_json"
    elif isinstance(value, list):
        results = value
    else:
        raise ValueError("HumLit JSON 须为题录数组或 search 输出对象")

    query = query or _query_text(fallback_query)
    rows = [_external_row(item, i, source, query,
                          conditions=conditions, source_fetched=len(results),
                          source_statuses=source_statuses)
            for i, item in enumerate(results, 1)]
    return sanitize({"status": "external_unverified", "source_tool": EXTERNAL_TOOLS[source],
                     "source_status": source_status, "query": query,
                     **({"source_code": source_code} if source_code else {}),
                     "source_conditions": conditions, "source_statuses": source_statuses,
                     "source_fetched": len(rows),
                     "records": rows})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", required=True, type=Path)
    p.add_argument("--format", choices=("text", "cnki-search-json", "humlit-json"), default="text",
                   help="输入格式。JSON 来源须显式选择")
    p.add_argument("--query", default="", help="记录文本题录或补充 HumLit JSON 缺失的检索词")
    p.add_argument("--database", default="CNKI", help="文本题录的数据库")
    p.add_argument("--encoding", choices=("utf-8-sig","gb18030","utf-16"), default="utf-8-sig")
    a = p.parse_args()
    try:
        content = a.input.read_text(encoding=a.encoding)
        if a.format == "text":
            data = parse(content, a.database, a.query)
            summary = {"records": len(data)}
        else:
            data = parse_external_json(content, a.format.rsplit("-", 1)[0], fallback_query=a.query)
            summary = {"records": len(data["records"]), "status": data["status"]}
        encoded = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        with a.output.open("xb") as out:
            out.write(encoded)
        print(json.dumps(summary))
    except (ValueError, OSError) as exc:
        p.error(str(exc))
