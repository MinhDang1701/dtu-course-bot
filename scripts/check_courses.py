"""
check_courses.py
JOB 2 — đọc config đã được job 1 cập nhật, gọi website Duy Tân,
so sánh trạng thái chỗ trống, gửi Telegram nếu có thay đổi.

parse_class_list() đã được viết lại dựa trên HTML thật của
CourseClassResult.aspx (bảng class="tb-calendar", mỗi lớp là 1 <tr class="lop">
đi sau 1 <tr class="nhom-lop"> phân nhóm). Đã test với mẫu môn EVR 205.
"""

import json
from datetime import datetime, timezone, timedelta

from common import (
    load_config,
    load_state,
    save_state,
    telegram_send_message,
    fetch_class_list_html,
    parse_class_list,
    resolve_class,
)

VN_TZ = timezone(timedelta(hours=7))


def now_str():
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def check_watched_classes(cfg, state, errors=None):
    """So sánh trạng thái lớp đang theo dõi với lần trước, trả về list thay đổi."""
    changes = []
    errors = errors if errors is not None else []

    for course in cfg["courses"]:
        watch = course.get("watch_classes") or []
        if not watch:
            continue

        try:
            html = fetch_class_list_html(
                course["course_id"], course["semester_id"], course["timespan_id"]
            )
            classes = parse_class_list(html)
        except Exception as e:
            errors.append({"course_id": str(course["course_id"]),
                           "reason": "parse" if isinstance(e, ValueError) else "fetch"})
            continue

        seen = set()
        for code in watch:
            current = resolve_class(classes, code)
            if not current or current["slots"] is None:
                errors.append({"course_id": str(course["course_id"]), "reason": "section"})
                continue
            key = json.dumps([str(course[k]) for k in ("course_id", "semester_id", "timespan_id")] + [current["reg_code"]])
            if key in seen:
                continue
            seen.add(key)

            prev = state.get(key)
            prev_slots = prev["slots"] if prev else None

            if prev_slots is None:
                # lần đầu tiên thấy lớp này — chỉ lưu, không báo (tránh báo giả lúc mới track)
                pass
            elif current["slots"] > prev_slots:
                changes.append({
                    "course_name": course["course_name"],
                    "class_code": code,
                    "prev_slots": prev_slots,
                    "new_slots": current["slots"],
                    "status": current["status"],
                })

            state[key] = {"slots": current["slots"], "status": current["status"]}

    return changes


def send_change_summary(changes):
    if not changes:
        return
    lines = ["📢 DTU Course Alert\n", f"{now_str()}\n", f"Có {len(changes)} thay đổi:\n"]
    for ch in changes:
        lines.append(
            f"✅ {ch['course_name']} {ch['class_code']}\n"
            f"{ch['prev_slots']} → {ch['new_slots']} chỗ"
        )
    telegram_send_message("\n\n".join(lines))


def main():
    cfg = load_config()
    state = load_state()

    errors = []
    changes = check_watched_classes(cfg, state, errors)
    state["_last_attempt_time"] = now_str()
    state["_pending_alerts"] = state.get("_pending_alerts", []) + changes
    state["_check_errors"] = errors
    if not errors and any(c.get("watch_classes") for c in cfg["courses"]):
        state["_last_success_time"] = now_str()
    save_state(state)


def deliver_pending():
    state = load_state()
    try:
        send_change_summary(state.get("_pending_alerts", []))
    except Exception as exc:
        raise SystemExit(f"Gửi cảnh báo thất bại ({type(exc).__name__})") from None
    state.pop("_pending_alerts", None)
    save_state(state)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stage-only", action="store_true")
    mode.add_argument("--deliver-only", action="store_true")
    mode.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    if not (args.deliver_only or args.report_only):
        main()
    if not (args.stage_only or args.report_only):
        deliver_pending()
    if not (args.stage_only or args.deliver_only):
        errors = load_state().get("_check_errors", [])
        if errors:
            print(f"Kiểm tra dữ liệu lớp có {len(errors)} lỗi. Xem /status trong Telegram.")
            raise SystemExit(1)
