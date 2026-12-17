import json
from datetime import date, datetime, timedelta
from pathlib import Path

STEP_DAYS = 5       # every 5 days of streak...
STEP_MINUTES = 5    # ...adds 5 minutes to the session
CAP_MINUTES = 180


def completed_days(history_path: Path) -> set:
    """The calendar days (local time) on which at least one session was completed."""
    days = set()
    try:
        with open(history_path) as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("outcome") == "completed" and "ended" in entry:
                    days.add(datetime.fromtimestamp(entry["ended"]).date())
    except OSError:
        pass
    return days


def current_streak(days: set, today: date) -> int:
    """Consecutive days with a completed session. It stays alive through today until midnight:
    if today has none yet, we count back from yesterday."""
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def bonus_minutes(streak: int) -> int:
    return (streak // STEP_DAYS) * STEP_MINUTES


def session_minutes(base: int, streak: int, offset: int = 0) -> int:
    """The user's own length plus streak step-ups, never above the cap.
    `offset` is the streak the user had when they last changed their length; step-ups restart from there."""
    counted = streak - offset if streak >= offset else streak
    return min(CAP_MINUTES, base + bonus_minutes(counted))