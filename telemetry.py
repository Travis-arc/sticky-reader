from pathlib import Path

import sentry_sdk

SENTRY_DSN = "https://d34643ac008a3153711fea87f98c39bb@o4512633379422208.ingest.us.sentry.io/4512633389449216"
APP_VERSION = "1.0.0"

_enabled = False
_started = False


def _scrub(obj, home):
    """Replace the user's home folder in any text with ~ so no usernames leak."""
    if isinstance(obj, str):
        return obj.replace(home, "~")
    if isinstance(obj, dict):
        return {k: _scrub(v, home) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v, home) for v in obj]
    return obj


def _before_send(event, hint):
    if not _enabled:  # the user switched reporting off: drop the event
        return None
    event.pop("user", None)
    event.pop("server_name", None)
    # Never ship variable contents (could hold book names or text)
    for exc in (event.get("exception") or {}).get("values", []):
        for frame in (exc.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)
    return _scrub(event, str(Path.home()))


def start_crash_reports():
    global _enabled, _started
    if not SENTRY_DSN.startswith("https://"):
        return
    _enabled = True
    if _started:
        return
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        release=f"sticky-reader@{APP_VERSION}",
        before_send=_before_send,
    )
    _started = True


def stop_crash_reports():
    global _enabled
    _enabled = False