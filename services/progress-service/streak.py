from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def get_local_date(timezone_name):

    current_time = datetime.now(timezone.utc)

    local_time = current_time.astimezone(
        ZoneInfo(timezone_name)
    )

    return local_time.date()

def calculate_streak(last_completed_date, current_streak, today):

    if last_completed_date is None:
        return 1

    if last_completed_date == today:
        return current_streak

    difference = (today - last_completed_date).days

    if difference == 1:
        return current_streak + 1

    return 1