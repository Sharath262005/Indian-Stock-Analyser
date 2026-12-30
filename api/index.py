import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import Handler as _AppHandler


def normalize_vercel_path(raw_path):
    """Restore original path/query when rewritten to /api/index?__vercel_path=..."""
    parsed = urlparse(raw_path or "/")
    if parsed.path.rstrip("/") != "/api/index":
        return raw_path or "/"
    qs = parse_qs(parsed.query, keep_blank_values=True)
    orig = qs.pop("__vercel_path", None)
    if orig is None:
        return raw_path or "/"
    target = orig[0] or "/"
    if not target.startswith("/"):
        target = "/" + target
    rest = urlencode(qs, doseq=True)
    return f"{target}?{rest}" if rest else target


class handler(_AppHandler):
    def _handle(self):
        self.path = normalize_vercel_path(self.path)
        super()._handle()
