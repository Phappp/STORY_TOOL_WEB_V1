"""BlogBio profiles, protected per Windows user using DPAPI."""

import base64
import ctypes
import json
import os
import re
import sqlite3
import threading
import zipfile
from uuid import uuid4

import paths

_LOCK = threading.RLock()
_DOMAINS = (
    "blogbio.app",
    "blogbio.io",
    "danhngon.pro",
    "popnexa.com",
    "cfx.bz",
    "seemorevideo.gigglelo.com",
)

# Nhãn hiển thị trong B5. URL vẫn là giá trị kỹ thuật dùng cho API.
_SITE_META = {
    "ctwesterneu.blogbio.app": {
        "label": "Tây Bắc Âu (Anh, Đức, Pháp, Thụy Sĩ, Na Uy, Hà Lan, Thụy Điển) · Chính trị",
        "description": "Tây Bắc Âu · nội dung chính trị",
    },
    "glbnewnotct.blogbio.app": {
        "label": "Tây Bắc Âu (Anh, Đức, Pháp, Thụy Sĩ, Na Uy, Hà Lan, Thụy Điển) · Không chính trị",
        "description": "Tây Bắc Âu · nội dung không chính trị",
    },
    "ctsoutheu.blogbio.app": {
        "label": "Nam Âu (Tây Ban Nha, Ý, Bồ Đào Nha, Hy Lạp) · Chính trị",
        "description": "Nam Âu · nội dung chính trị",
    },
    "glbnewdaily.blogbio.app": {
        "label": "Nam Âu (Tây Ban Nha, Ý, Bồ Đào Nha, Hy Lạp) · Không chính trị",
        "description": "Nam Âu · nội dung không chính trị",
    },
    "seriesnewdaily.danhngon.pro": {
        "label": "Đông Âu (Ba Lan, Séc, Hungary, Slovakia, Baltic, Romania, Bulgaria, Ukraine, Serbia, Croatia) · Chính trị",
        "description": "Đông Âu · nội dung chính trị",
    },
    "glbnewnotcteast.blogbio.app": {
        "label": "Đông Âu (Ba Lan, Séc, Hungary, Slovakia, Baltic, Romania, Bulgaria, Ukraine, Serbia, Croatia) · Không chính trị",
        "description": "Đông Âu · nội dung không chính trị",
    },
    "dailyneweveryday.danhngon.pro": {
        "label": "US · Chính trị",
        "description": "US · nội dung chính trị",
    },
    "notctucsnew.blogbio.app": {
        "label": "US · Không chính trị",
        "description": "US · nội dung không chính trị",
    },
    "ytalytest.blogbio.app": {
        "label": "Ý test RPM",
        "description": "Website kiểm thử RPM",
    },
    "seemorevideo.blogbio.app": {
        "label": "AI VA",
        "description": "Website AI VA",
    },
}


def origin(value):
    host = value.strip().lower().rstrip("/").removesuffix("/api/posts").removeprefix("https://")
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host) or not any(
        host == suffix or host.endswith("." + suffix) for suffix in _DOMAINS
    ):
        raise ValueError("Tên miền BlogBio không hợp lệ.")
    return "https://" + host


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("ptr", ctypes.c_void_p)]


def _crypt(value, encrypt):
    if os.name != "nt":
        raise ValueError("Kho token BlogBio yêu cầu tài khoản Windows.")
    buf = ctypes.create_string_buffer(value)
    src = _Blob(len(value), ctypes.addressof(buf))
    dst = _Blob()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    try:
        if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
            raise ValueError("Không mở được kho token bằng tài khoản Windows này.")
        return ctypes.string_at(dst.ptr, dst.size)
    finally:
        ctypes.memset(src.ptr, 0, src.size)
        if dst.ptr:
            ctypes.memset(dst.ptr, 0, dst.size)
            ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))


def _path():
    return paths.data_dir() / "blogbio_profiles.json"


def _load():
    try:
        data = json.loads(_path().read_text("utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise TypeError("Dữ liệu website không hợp lệ.")
    return data


def _save(data):
    dest = _path()
    tmp = dest.with_suffix("." + uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)


def catalog():
    try:
        result = []
        for url, row in _load().items():
            if origin(url) != url:
                continue
            host = url.removeprefix("https://")
            meta = _SITE_META.get(host, {})
            result.append({
                "value": url,
                "label": meta.get("label", host),
                "description": meta.get("description", "Website BlogBio"),
                "title": meta.get("description", "Website BlogBio") + " · " + host,
                "id": row["id"],
                "hold": row.get("hold", ""),
            })
        return result
    except (AttributeError, ValueError, OSError, TypeError, KeyError):
        return []


def unavailable(site, site_id):
    row = next((s for s in catalog() if s["value"] == site and s["id"] == site_id), None)
    return row["hold"] if row else "Website hoặc token đã đổi. Chọn lại website."


def token_for(site, site_id):
    row = _load().get(site, {})
    if not site_id or row.get("id") != site_id or origin(site) != site:
        raise ValueError("Website đã đổi.")
    url, key, secret = json.loads(_crypt(base64.b64decode(row["protected"]), False))
    if url != site or key != site_id:
        raise ValueError("Token không khớp website.")
    return secret


def save_many(pairs, *, replace=False):
    with _LOCK:
        data = _load()
        count = 0
        for raw, secret in pairs:
            if not secret:
                continue
            site = origin(raw)
            if site in data and not replace:
                continue
            if not re.fullmatch(r"[!-~]{1,4096}", secret):
                raise ValueError("Token không hợp lệ.")
            key = uuid4().hex
            blob = _crypt(json.dumps([site, key, secret]).encode(), True)
            data[site] = {"id": key, "protected": base64.b64encode(blob).decode("ascii")}
            count += 1
        if count:
            _save(data)
        return count


def hold(site, site_id, reason):
    with _LOCK:
        data = _load()
        if data.get(site, {}).get("id") == site_id:
            data[site]["hold"] = reason
            _save(data)


def remove(site, site_id):
    with _LOCK:
        data = _load()
        if data.get(site, {}).get("id") == site_id:
            del data[site]
            _save(data)


def import_zip(path):
    """One-time migration. No scripts run, no plaintext SQLite file is extracted."""
    with zipfile.ZipFile(path) as archive:
        entry = archive.getinfo("Data/blogbio.sqlite3")
        if entry.file_size > 32 * 1024 * 1024:
            raise ValueError("Cơ sở dữ liệu quá lớn.")
        db = sqlite3.connect(":memory:")
        try:
            db.deserialize(archive.read(entry))
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA query_only=ON")
            return save_many(db.execute("SELECT url, token FROM sites"))
        finally:
            db.close()
