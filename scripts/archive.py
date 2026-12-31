"""离线归档一篇已下载且题录已核对的 PDF，保留原件，不覆盖现有文件。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata


def component(value, max_bytes):
    value = unicodedata.normalize("NFKC", value)
    value = "".join("_" if c in '<>:"/\\|?*' or unicodedata.category(c) in
                    ("Cc", "Cf", "Cs") else c for c in value)
    value = " ".join(value.split()).encode("utf-8")[:max_bytes].decode("utf-8", "ignore")
    value = value.strip(" ._")
    if not value:
        raise ValueError("作者和题名须含有效字符")
    return value


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# 部分知网期刊成刊在 PDF 结束行后附有短小的 WebFastLoad 题录。
# 只接受已观察到的完整结构。检查时识别后缀，复制与计算散列时保留所有字节。
_CNKI_JOURNAL_END = re.compile(
    rb"(?:^|[\r\n])%%EOF[ \t]*\r?\nWebFastLoad(?:\xef\xbb\xbf)?"
    rb"<FileProperty>(?:<Doi ?/>|<Doi>10\.[0-9]{4,9}/[^<>\x00-\x20]{1,256}</Doi>)"
    rb"<FileName>[A-Za-z0-9_-]{1,64}</FileName>"
    rb"<TableName>CJFDTotal</TableName><Type>JOURNAL</Type></FileProperty>\Z"
)


def inspect_pdf(path):
    if not path.is_file():
        raise ValueError("请输入已下载完成的本地文件")
    with path.open("rb") as stream:
        head = stream.read(4096)
        if not re.match(rb"%PDF-[0-9]\.[0-9][\r\n]", head) or re.match(
            rb"%PDF-[^\r\n]+\s*<(?:!doctype\s+html|html|head|body|form)\b", head, re.I
        ):
            raise ValueError("缺少 PDF 文件头或疑似 HTML 登录页，请检查原件")
        size = stream.seek(0, 2)
        stream.seek(max(0, size - 4096))
        end = stream.read().rstrip()
        if not end.endswith(b"%%EOF") and not _CNKI_JOURNAL_END.search(end):
            raise ValueError("缺少 PDF 结束标记，文件可能未下载完整")
    return size, sha256(path)


def archive(pdf, dest, year, author, title, expected=None):
    if not str(dest).strip():
        raise ValueError("请指定归档目录")
    if not re.fullmatch(r"[1-9][0-9]{3}", str(year)):
        raise ValueError("年份须为四位数字")
    stem = f"{year}-{component(author, 48)}-{component(title, 165)}"
    pdf = Path(pdf).expanduser()
    size, digest = inspect_pdf(pdf)
    if expected is not None and expected.lower() != digest:
        raise ValueError("原件 SHA-256 与预期值不符，未归档")
    result = {"sha256": digest, "bytes": size}
    folder = Path(dest).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    for entry in folder.iterdir():
        if entry.suffix.lower() != ".pdf" or entry.is_symlink() or not entry.is_file():
            continue
        if entry.stat().st_size == size and sha256(entry) == digest:
            return dict(result, status="duplicate", path=str(entry))

    # 独占创建，避免先检查再覆盖；同名异内容保留两份。
    target = folder / f"{stem}.pdf"
    number = 0
    while True:
        try:
            output = target.open("xb")
            break
        except FileExistsError:
            number += 1
            suffix = "" if number == 1 else f"-{number}"
            target = folder / f"{stem}-{digest[:12]}{suffix}.pdf"
    try:
        with output, pdf.open("rb") as source:
            shutil.copyfileobj(source, output)
        if sha256(target) != digest:
            raise ValueError("复制后 SHA-256 不一致，请确认下载已完成")
    except (OSError, ValueError):
        target.unlink(missing_ok=True)
        raise
    return dict(result, status="saved", path=str(target))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "dest", "year", "author", "title"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--sha256", dest="expected", help="下载工具返回的原件 SHA-256")
    try:
        report = archive(**vars(parser.parse_args()))
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
