"""Windows user-local Facebook credentials. Keep secrets out of workspace exports."""
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from blogbio_sites import _crypt


def _identity(target):
    values = [str(target[key]) for key in ("workspace_id", "uid", "profile")]
    if not values[0] or not all(x.isascii() and x.isdigit() for x in values[1:]):
        raise ValueError("Thiếu thông tin tài khoản Facebook.")
    return values


def _path(target):
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        raise ValueError("Cần tài khoản Windows để lưu mật khẩu.")
    key = hashlib.sha256(json.dumps(_identity(target)).encode()).hexdigest()
    return Path(os.environ["LOCALAPPDATA"]) / "StoryToolFB" / "facebook-auth" / (key + ".dpapi")


def exists(target):
    return _path(target).is_file()


def save(target, secret):
    if not isinstance(secret, str) or not secret or len(secret) > 1024:
        raise ValueError("Mật khẩu trống hoặc quá dài.")
    path = _path(target)
    encrypted = _crypt(json.dumps([_identity(target), secret]).encode(), True)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(encrypted)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def load(target):
    identity, secret = json.loads(_crypt(_path(target).read_bytes(), False))
    if identity != _identity(target) or not isinstance(secret, str) or not secret:
        raise ValueError("Không khớp tài khoản Facebook.")
    return secret


def forget(target):
    _path(target).unlink(missing_ok=True)
