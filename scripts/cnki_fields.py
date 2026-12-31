"""Shared normalization for local records, merge reports and exports."""
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


ALIASES = {
    "journal": ("jour", "journal article", "期刊", "期刊论文", "学术期刊"),
    "thesis": ("thes", "dissertation/thesis", "学位", "学位论文"),
    "master": ("硕士", "硕士论文", "硕士学位论文"),
    "doctor": ("phd", "博士", "博士论文", "博士学位论文"),
    "conference": ("cpaper", "conference paper", "会议论文"),
    "newspaper": ("news", "报纸"),
    "book": ("图书",),
}
TYPES = {name: key for key, aliases in ALIASES.items() for name in (key, *aliases)}


def document_type(value):
    original = str(value or "").strip()
    return TYPES.get(unicodedata.normalize("NFKC", original).casefold(), original)


def public_url(value):
    """Keep public paths and stable CNKI bibliographic keys only."""
    if not isinstance(value, str) or re.search(r"[\s\x00-\x1f\\]", value):
        return ""
    try:
        url = urlsplit(value)
        if url.scheme not in ("https", "http") or not url.hostname or url.username is not None:
            return ""
        if url.port is not None and not 0 < url.port <= 65535:
            return ""
        params = []
        if url.hostname == "cnki.net" or url.hostname.endswith(".cnki.net"):
            for name, code in parse_qsl(url.query, max_num_fields=64):
                if (name.lower() in {"dbcode", "dbname", "filename"}
                        and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", code)):
                    params.append((name, code))
            # Query-only abstract URLs otherwise point to a generic page.
            if (url.query and "abstract" in url.path.lower()
                    and not any(k.lower() == "filename" for k, _ in params)):
                return ""
        return urlunsplit((url.scheme, url.netloc, url.path, urlencode(params), ""))
    except ValueError:
        return ""


PRIVATE = {"authorization", "cookie", "cookies", "setcookie", "password", "passwd", "secret",
           "session", "sessionid", "headers", "apikey", "token", "accesstoken", "refreshtoken",
           "ticket", "auth", "credential", "credentials", "bearer", "jwt", "captcha"}
LINK = re.compile(r"""https?://[^\s<>"'，。；、）]+""", re.I)


def sanitize(value, field=""):
    """Return a fresh value. Do not write credentials or URL tickets to derivative files."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            name = re.sub(r"[-_\s]", "", str(key).casefold())
            if name not in PRIVATE:
                result[key] = sanitize(item, name)
        return result
    if isinstance(value, list):
        return [sanitize(v, field) for v in value]
    if field.endswith(("url", "uri", "href", "link")):
        return public_url(value)
    if isinstance(value, str):
        return LINK.sub(lambda m: public_url(m.group()), value)
    return value
