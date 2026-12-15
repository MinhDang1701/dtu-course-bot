"""Remind the Telegram chat before the two GitHub tokens expire."""

import os
import re
from datetime import date, datetime, timedelta, timezone

from common import telegram_send_message

TOKENS = (
    ("DTU_CRON_TOKEN_EXPIRES_ON", "dtu-keycron", "cron-job.org"),
    ("DTU_DATA_TOKEN_EXPIRES_ON", "DTU_DATA_TOKEN", "GitHub Actions Secrets"),
)
VN_TZ = timezone(timedelta(hours=7))


def build_reminders(today, settings):
    messages, invalid = [], []
    for key, name, destination in TOKENS:
        value = settings.get(key, "").strip()
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            expires = date.fromisoformat(value)
        except ValueError:
            invalid.append(key)
            continue
        days = (expires - today).days
        if days in (4, 1):
            messages.append(
                f"⏰ {name} còn {days} ngày nữa hết hạn ({expires:%d/%m/%Y}). "
                f"Hãy thay token tại {destination} và cập nhật biến {key}."
            )
    return messages, invalid


def main():
    messages, invalid = build_reminders(datetime.now(VN_TZ).date(), os.environ)
    if messages:
        try:
            telegram_send_message("\n\n".join(messages))
        except Exception as exc:
            raise SystemExit(f"Không gửi được lời nhắc Telegram ({type(exc).__name__}).") from None
    if invalid:
        raise SystemExit("Thiếu hoặc sai ngày YYYY-MM-DD: " + ", ".join(invalid))


if __name__ == "__main__":
    main()
