"""Defense in depth against credential leaks in logs.
1) httpx/httpcore log full request URLs (which contain the MAP_KEY in the path) at INFO -> force WARNING.
2) A global LogRecord factory redacts any registered secret from every record, whatever its logger."""
from __future__ import annotations

import logging

_SECRETS: set[str] = set()
_INSTALLED = False


def install_redaction(*secrets: str) -> None:
    global _INSTALLED
    _SECRETS.update(s for s in secrets if s)
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    if _INSTALLED:
        return
    old = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        rec = old(*args, **kwargs)
        if _SECRETS:
            try:
                msg = rec.getMessage()
            except Exception:
                return rec
            if any(s in msg for s in _SECRETS):
                for s in _SECRETS:
                    msg = msg.replace(s, "***")
                rec.msg, rec.args = msg, ()
        return rec

    logging.setLogRecordFactory(factory)
    _INSTALLED = True
