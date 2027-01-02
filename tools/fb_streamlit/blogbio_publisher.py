"""Native BlogBio publishing with separate, non-redirecting API and storage sessions."""

import io
import re
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import requests
from PIL import Image

import blogbio_sites as sites
import formats
import steps
import stories
import workspace_country as country
import web_publisher as wp


COVER_NOT_SENT = "Không tải được ảnh bìa. Chưa gửi bài lên BlogBio."
SERIES_SITE = "https://seriesnewdaily.danhngon.pro"
MAX_TITLE_CHARS = 1_000
MAX_HTML_CHARS = 250_000


def _suffix(value):
    value = value.strip().lower().removeprefix("-")
    if value and not re.fullmatch(r"[a-z0-9]{1,24}", value):
        raise ValueError("Dùng tối đa 24 chữ cái a–z hoặc chữ số.")
    return value


def blog_suffix(root):
    path = Path(root) / "blog_suffix.txt"
    if path.is_symlink():
        raise ValueError("Không đọc hậu tố qua liên kết tệp.")
    return _suffix(path.read_text(encoding="utf-8-sig")) if path.exists() else ""


@stories.serialized
def save_suffix(root, value):
    path = Path(root) / "blog_suffix.txt"
    if path.is_symlink() or path.with_suffix(".txt.tmp").is_symlink():
        raise ValueError("Không ghi hậu tố qua liên kết tệp.")
    stories._write_text(path, _suffix(value))


def article_slug(title, attempt, suffix):
    normalized = unicodedata.normalize("NFKD", title.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    base = re.sub("[^a-z0-9]+", "-", normalized).strip("-")
    tail = "-" + suffix if suffix else ""
    if tail:
        base = base.removesuffix(tail)
    base = base[:100 - len(tail)].rstrip("-") or "story"
    return base + "-" + attempt[:12] + tail


class SiteError(wp.PublishError):
    """Stop dispatch for this website until access is verified."""


class Rejected(wp.PublishError):
    """The server positively rejected the request."""


def public_url(site, url):
    parsed = urlsplit(wp.validate_public_url(url))
    host = urlsplit(site).hostname
    allowed = {host}
    if host and host.endswith(".blogbio.app"):
        prefix = host.removesuffix(".blogbio.app")
        # BlogBio assigns public domains per site. The API origin can redirect
        # to any of these first-party mirrors; keep the derived hostname exact
        # instead of accepting an arbitrary external host.
        allowed.update(prefix + suffix for suffix in (".popnexa.com", ".oedn.net", ".gigglelo.com", ".flazora.com"))
    if (
        parsed.netloc not in allowed
        or parsed.query
        or parsed.fragment
        or not parsed.path.strip("/")
        or re.search(r"[\s\\\x00-\x1f]", url)
    ):
        raise wp.PublishError("Link không khớp website. Cần đối soát.")
    return url


def _materials(root, sid, image_source):
    item = wp.materials(root, sid, image_source=image_source)
    if steps.is_refusal(item.title) or steps.is_refusal(item.article):
        raise wp.PublishError("Kiểm tra nội dung B1 và B3.")
    title = " ".join(item.title.split())
    if len(title) > MAX_TITLE_CHARS:
        heading = re.search(r"^#\s+(.+)$", item.article, re.MULTILINE)
        title = formats.to_plain(heading[1]).strip() if heading else item.title.splitlines()[0].strip()
    if not 0 < len(title) <= MAX_TITLE_CHARS:
        raise wp.PublishError("Rút gọn tiêu đề B1 hoặc thêm tiêu đề H1 vào B3 (tối đa 1.000 ký tự).")
    html = formats.to_html(item.article).strip()
    if not 0 < len(html) <= MAX_HTML_CHARS:
        raise wp.PublishError("Nội dung B3 phải có từ 1 đến 250.000 ký tự HTML.")
    if not 0 < item.image.stat().st_size <= 10 * 1024 * 1024:
        raise wp.PublishError("Ảnh bìa trống hoặc lớn hơn 10 MB.")
    return title, html, item.image


@stories.serialized
def _reserve(root, sid, record, kind, ticket):
    story = stories.load_story(root, sid)
    country.check_story(root, story)
    old = story.get("web_publish") or {}
    if not story.get("queued") or story.get("link") or story.get("status") == "posted":
        raise wp.PublishError("Bài đã đăng hoặc đã rời hàng đợi.")
    if kind == "retry":
        if (
            old.get("state") != "error"
            or old.get("site") != record["site"]
            or old.get("method") != "blogbio"
        ):
            raise wp.PublishError("Chỉ thử lại lỗi BlogBio trên đúng website.")
    elif kind != "publish" or old:
        raise wp.PublishError("Đã có lượt đăng. Kiểm tra lịch sử trước.")
    if ticket:
        why = ticket.check(root, sid, story)
        if why:
            raise wp.PublishError(why)
    stories.update_story(root, sid, web_publish=record)


def _finish(root, sid, record, url, article_id):
    url = public_url(record["site"], url)
    with_result = dict(
        record, state="done", url=url, article_id=str(article_id or "")[:200], at=time.time()
    )
    with_result.pop("reason", None)
    stories.update_story(root, sid, link=url, web_publish=with_result)
    return url


def _image(file):
    raw = file.read_bytes()
    try:
        with Image.open(io.BytesIO(raw)) as picture:
            if picture.width * picture.height > 25_000_000 or picture.format not in (
                "JPEG",
                "PNG",
                "WEBP",
                "GIF",
            ):
                raise ValueError
            fmt = picture.format.lower()
            picture.verify()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        raise wp.PublishError("Ảnh B2 không hợp lệ hoặc vượt 25 triệu pixel.") from None
    return raw, {"contentType": "image/" + fmt, "size": len(raw), "fileName": "cover." + fmt}


def _check(response, expected, step):
    code = response.status_code
    if response.headers.get("cf-mitigated") == "challenge":
        raise SiteError(f"{step} · Cloudflare yêu cầu xác minh quyền truy cập.")
    if code in (401, 403, 429):
        reason = "Kiểm tra quyền website và token" if code != 429 else "Đã chạm giới hạn yêu cầu"
        raise SiteError(f"{step} · HTTP {code} · {reason}.")
    if code in (400, 413, 415, 422):
        raise Rejected(f"{step} · HTTP {code} · Kiểm tra nội dung và ảnh.")
    if code not in expected:
        raise ValueError
    return response


def _payload(data, as_json):
    return {"json": data} if as_json else {"data": data}


def _uses_json_api(site):
    return site.endswith(".blogbio.app") or site in (
        "https://dailyneweveryday.danhngon.pro", SERIES_SITE
    )


def _upload(api, storage, site, headers, cover, on_stage, secret):
    raw, meta = cover
    on_stage("BlogBio · Chuẩn bị ảnh", 20)
    response = api.post(
        site + "/api/uploads/presigned-image-url",
        headers=headers,
        **_payload(meta, _uses_json_api(site)),
        timeout=(5, 45),
        allow_redirects=False,
    )
    data = _check(response, (200, 201), "Xin URL ảnh").json()["data"]
    target, url = data["upload"]["url"], data["fileUrl"]
    for link in (target, url):
        parsed = urlsplit(link)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.fragment
            or re.search(r"[\s\\\x00-\x1f]", link)
            or secret in link
        ):
            raise ValueError
    if not urlsplit(target).hostname.endswith(".r2.cloudflarestorage.com"):
        raise ValueError
    on_stage("BlogBio · Tải ảnh bìa", 40)
    response = storage.put(
        target,
        data=raw,
        headers={"Content-Type": meta["contentType"]},
        timeout=(5, 90),
        allow_redirects=False,
    )
    _check(response, (200, 201, 204), "Tải ảnh")
    return url


class _PostHead(HTMLParser):
    canonical = ""
    title = ""

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "link" and values.get("rel") == "canonical":
            self.canonical = values.get("href", "")
        if tag == "meta" and values.get("property") == "og:title":
            self.title = values.get("content", "")


def verify_published(site, slug, title):
    """Read only the unique permalink we submitted. Never forward the API token."""
    if sites.origin(site) != site or not re.fullmatch(r"[a-z0-9-]+-[a-f0-9]{12}(?:-[a-z0-9]{1,24})?", slug):
        raise ValueError
    path = "/blog/" + slug
    url = site + path
    with requests.Session() as public:
        public.trust_env = False
        for _ in range(3):
            if urlsplit(public_url(site, url)).path.rstrip("/") != path:
                raise ValueError
            page = public.get(url, allow_redirects=False, timeout=(5, 12))
            if page.is_redirect:
                url = urljoin(url, page.headers["Location"])
                continue
            if page.status_code != 200 or page.headers.get("cf-mitigated") == "challenge":
                break
            head = _PostHead()
            head.feed(page.content[:512_000].decode("utf-8", "replace").split("</head>", 1)[0])
            if head.canonical == url and head.title == title:
                return url
            break
    raise wp.PublishError("Chưa xác minh được liên kết và tiêu đề công khai.")


def _result(site, response, secret):
    result = _check(response, (201,), "Đăng blog").json()
    data = result.get("data")
    data = data if isinstance(data, dict) else {}
    link = (
        data.get("link")
        or data.get("url")
        or result.get("link")
        or result.get("url")
        or result.get("article_url")
    )
    slug = data.get("slug") or result.get("slug")
    if not link and isinstance(slug, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,250}", slug):
        link = site + "/blog/" + slug
    post_id = data.get("postId") or data.get("id") or result.get("postId") or result.get("id") or ""
    if (
        not isinstance(link, str)
        or secret in link
        or not isinstance(post_id, (int, str))
        or secret in str(post_id)
    ):
        raise ValueError
    return public_url(site, link), post_id


def publish(root, sid, site, site_id, kind, on_stage, image_source, ticket=None):
    on_stage("Kiểm tra website BlogBio", 5)
    reason = sites.unavailable(site, site_id)
    if reason:
        raise SiteError(reason)
    try:
        secret = sites.token_for(site, site_id)
    except (OSError, ValueError, TypeError, KeyError):
        reason = "Không mở được token. Hãy kiểm tra Cấu hình → Website."
        sites.hold(site, site_id, reason)
        raise SiteError(reason) from None
    title, content, image = _materials(root, sid, image_source)
    cover = _image(image)
    attempt = uuid4().hex
    slug = article_slug(title, attempt, blog_suffix(root))
    record = {
        "method": "blogbio",
        "site": site,
        "site_id": site_id,
        "slug": slug,
        "state": "saving",
        "at": time.time(),
        "attempt": attempt,
    }
    headers = {"Authorization": "Bearer " + secret}
    reserved = False
    try:
        with requests.Session() as api, requests.Session() as storage:
            api.trust_env = storage.trust_env = False
            url = _upload(api, storage, site, headers, cover, on_stage, secret)
            body = {"title": title, "content": content, "feature_image": url, "permalink": slug}
            if sites.unavailable(site, site_id):
                raise SiteError("Website đã thay đổi. Kiểm tra lại cấu hình B5.")
            if (
                _materials(root, sid, image_source)[:2] != (title, content)
                or image.read_bytes() != cover[0]
            ):
                raise wp.PublishError("Nội dung thay đổi khi tải ảnh. Hãy kiểm tra lại bài.")
            _reserve(root, sid, record, kind, ticket)
            reserved = True
            on_stage("BlogBio · Đăng bài", 75)
            response = api.post(
                site + "/api/posts",
                headers=headers,
                **_payload(body, _uses_json_api(site)),
                timeout=(5, 60),
                allow_redirects=False,
            )
            on_stage("Xác minh liên kết", 95)
            try:
                link, post_id = _result(site, response, secret)
            except (ValueError, TypeError, AttributeError, wp.PublishError) as exc:
                if isinstance(exc, (SiteError, Rejected)) or not 200 <= response.status_code < 300:
                    raise
                on_stage("Đối soát đường dẫn công khai", 97)
                link, post_id = verify_published(site, slug, title), ""
            return _finish(root, sid, record, link, post_id)
    except Exception as exc:
        if isinstance(exc, SiteError):
            sites.hold(site, site_id, str(exc))
        if not reserved:
            if isinstance(exc, wp.PublishError):
                raise
            raise wp.PublishError(COVER_NOT_SENT) from None
        rejected = isinstance(exc, (SiteError, Rejected))
        reason = (
            str(exc) if rejected else "Chưa xác nhận được kết quả. Kiểm tra bài theo đường dẫn " + slug
        )
        stories.update_story(
            root,
            sid,
            web_publish=dict(
                record, state="error" if rejected else "needs_review", reason=reason, at=time.time()
            ),
        )
        if rejected:
            raise
        raise wp.PublishError(reason) from None
