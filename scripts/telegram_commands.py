"""
telegram_commands.py
JOB 1 — xử lý lệnh Telegram và tra cứu lớp DTU khi cần.
Nếu phần này lỗi (Telegram API sập, sai cú pháp lệnh...) sẽ không ảnh hưởng
tới job check lớp học ở job 2.

Lệnh hỗ trợ:
  /hocky <semester_id> <timespan_id>
  /track <course_id hoặc URL môn học> <ten_mon>
  /untrack <course_id>
  /list
  /classes <course_id>      -> gửi ngay danh sách lớp qua Telegram
  /select <course_id> <ma_lop_1> <ma_lop_2> ...
  /status
"""

import argparse
import os
from pathlib import Path
import time
from common import (
    load_config,
    save_config,
    load_offset,
    save_offset,
    load_state,
    telegram_get_updates,
    telegram_send_message,
    find_course,
    parse_track_target,
    discover_semester,
    SemesterNotFound,
    VERIFIED_SEMESTERS,
    fetch_class_list_html,
    parse_class_list,
    resolve_class,
    save_json,
    load_json,
    TELEGRAM_CHAT_ID,
)


def cmd_hocky(cfg, args):
    if not args:
        return (f"Học kỳ mặc định: {cfg.get('semester_id') or 'chưa đặt'}\n"
                f"Đợt mặc định: {cfg.get('timespan_id') or 'chưa đặt'}")
    if len(args) != 2 or not all(arg.isascii() and arg.isdecimal() for arg in args):
        return "❌ Cú pháp: /hocky (semester_id) (timespan_id)"
    cfg["semester_id"] = args[0]
    cfg["timespan_id"] = args[1]
    return (f"✅ Đã lưu semester_id = {args[0]} và timespan_id = {args[1]}.\n"
            f"Từ giờ lệnh /track chỉ cần course_id hoặc URL môn học và tên môn.")


def cmd_track(cfg, args):
    if not args:
        return "❌ Cú pháp: /track <link trang môn DTU> [tên] hoặc /track <mã môn> <tên>"
    try:
        course_id, semester_id, timespan_id = parse_track_target(args[0])
        from_link = timespan_id is not None
        if find_course(cfg, course_id):
            return f"⚠️ Môn {course_id} đã có. Dùng /classes {course_id} để xem hoặc /untrack {course_id} trước khi đổi kỳ."
        if timespan_id is None:
            semester_id, timespan_id = cfg.get("semester_id"), cfg.get("timespan_id")
            if semester_id is None or timespan_id is None:
                return "❌ Nhập mã môn cần /hocky trước; hoặc dán link trang môn DTU để tự lấy kỳ."
            if len(args) < 2:
                return "❌ Cú pháp: /track <mã môn> <tên môn>"
        elif semester_id is None:
            try:
                semester_id = discover_semester(course_id, timespan_id)
            except SemesterNotFound:
                semester_id = cfg.get("verified_semesters", {}).get(timespan_id) or VERIFIED_SEMESTERS.get(timespan_id)
                if not semester_id:
                    return f"⚠️ Chưa xác minh được học kỳ cho đợt {timespan_id} từ DTU. Chưa thêm môn."
        classes = parse_class_list(fetch_class_list_html(course_id, semester_id, timespan_id))
    except ValueError as exc:
        return f"❌ {exc} Chưa thêm môn."
    except Exception:
        return "❌ Không đọc được dữ liệu DTU. Chưa thêm môn; hãy thử lại sau."
    if not classes:
        return "⚠️ DTU chưa trả về lớp cho kỳ và đợt này. Chưa thêm môn."

    course_name = " ".join(args[1:]) or classes[0]["full_name"].rpartition(" ")[0] or f"Môn {course_id}"
    cfg["courses"].append({
        "course_id": course_id,
        "semester_id": semester_id,
        "timespan_id": timespan_id,
        "course_name": course_name,
        "watch_classes": [],
    })
    if from_link:
        cfg.setdefault("verified_semesters", {})[timespan_id] = semester_id
    msg_added = f"✅ Đã thêm môn {course_name} (id {course_id}) — kỳ {semester_id}, đợt {timespan_id}.\n\n"
    lines = [msg_added + f"📚 Danh sách lớp — {course_name} (id {course_id}):\n"]
    for c in classes:
        lines.append(
            f"• {c['code']} ({c['reg_code']}) — {c['status']} — {c['teacher']}\n"
            f"  {c['schedule']}"
        )
    lines.append(f"\nDùng /select {course_id} (mã lớp...) để chọn lớp theo dõi.")
    lines.append("Ví dụ: /select " + str(course_id) + " "
                 + " ".join(c["code"] for c in classes[:2]))
    return "\n".join(lines)


def cmd_untrack(cfg, args):
    if len(args) < 1:
        return "❌ Cú pháp: /untrack (course_id)"
    course_id = args[0]
    before = len(cfg["courses"])
    cfg["courses"] = [c for c in cfg["courses"] if str(c["course_id"]) != str(course_id)]
    if len(cfg["courses"]) == before:
        return f"⚠️ Không tìm thấy môn {course_id} trong danh sách theo dõi."
    return f"✅ Đã xóa môn {course_id} khỏi danh sách theo dõi."


def cmd_list(cfg, args):
    if not cfg["courses"]:
        return "📭 Chưa theo dõi môn nào. Dùng /track để thêm."
    lines = ["📋 Danh sách môn đang theo dõi:\n"]
    for c in cfg["courses"]:
        watch = c.get("watch_classes") or []
        watch_str = ", ".join(watch) if watch else "(chưa chọn lớp — dùng /classes rồi /select)"
        lines.append(f"• {c['course_name']} (id {c['course_id']}) — lớp: {watch_str}")
    return "\n".join(lines)


def cmd_classes(cfg, args):
    if len(args) < 1:
        return "❌ Cú pháp: /classes (course_id)"
    course_id = args[0]
    course = find_course(cfg, course_id)
    if not course:
        return f"⚠️ Chưa theo dõi môn {course_id}. Dùng /track trước."
    
    try:
        html = fetch_class_list_html(
            course["course_id"], course["semester_id"], course["timespan_id"]
        )
        classes = parse_class_list(html)
    except Exception as e:
        return f"❌ Lỗi khi lấy danh sách lớp cho {course['course_name']}: {e}"

    if not classes:
        return (
            f"⚠️ Không parse được danh sách lớp cho {course['course_name']}.\n"
            f"Có thể cấu trúc HTML khác dự đoán — cần gửi mẫu HTML thật để chỉnh lại."
        )

    lines = [f"📚 Danh sách lớp — {course['course_name']} (id {course['course_id']}):\n"]
    for c in classes:
        lines.append(
            f"• {c['code']} ({c['reg_code']}) — {c['status']} — {c['teacher']}\n"
            f"  {c['schedule']}"
        )
    lines.append(f"\nDùng /select {course['course_id']} (mã lớp...) để chọn lớp theo dõi.")
    lines.append("Ví dụ: /select " + str(course["course_id"]) + " "
                 + " ".join(c["code"] for c in classes[:2]))
    return "\n".join(lines)


def cmd_select(cfg, args):
    if len(args) < 2:
        return "❌ Cú pháp: /select (course_id) (ma_lop_1) (ma_lop_2) ..."
    course_id = args[0]
    class_codes = args[1:]
    course = find_course(cfg, course_id)
    if not course:
        return f"⚠️ Chưa theo dõi môn {course_id}. Dùng /track trước."
    try:
        classes = parse_class_list(fetch_class_list_html(
            course["course_id"], course["semester_id"], course["timespan_id"]
        ))
    except Exception:
        return "❌ Không đọc được danh sách lớp DTU; chưa thay đổi lựa chọn."
    resolved = [resolve_class(classes, code) for code in class_codes]
    if any(c is None for c in resolved):
        return "❌ Có mã lớp không tồn tại hoặc bị trùng. Hãy dùng mã đăng ký đầy đủ từ /classes."
    course["watch_classes"] = list(dict.fromkeys(c["reg_code"] for c in resolved))
    return f"✅ {course['course_name']}: chỉ theo dõi lớp {', '.join(class_codes)}."


def cmd_check(cfg, args):
    if args:
        return "❌ Cú pháp: /check (không cần tham số)."
    watched = [course for course in cfg["courses"] if course.get("watch_classes")]
    if not watched:
        return "📭 Chưa chọn lớp theo dõi. Dùng /select để chọn lớp trước."

    lines = ["📋 Số chỗ hiện tại của các lớp đang theo dõi"]
    for course in watched:
        lines.append(f"\n{course['course_name']} (mã môn {course['course_id']})")
        try:
            classes = parse_class_list(fetch_class_list_html(
                course["course_id"], course["semester_id"], course["timespan_id"]
            ))
        except Exception:
            lines.append("⚠️ Không đọc được danh sách lớp lúc này.")
            continue
        seen = set()
        for code in dict.fromkeys(course["watch_classes"]):
            section = resolve_class(classes, code)
            if section is None:
                lines.append(f"• {code}: không tìm thấy lớp hoặc mã bị trùng")
                continue
            reg_code = section["reg_code"]
            if reg_code in seen:
                continue
            seen.add(reg_code)
            slots = section["slots"]
            availability = "chưa rõ số chỗ" if slots is None else "hết chỗ" if slots == 0 else f"còn {slots} chỗ"
            lines.append(f"• {section['code']} ({reg_code}): {availability}")
    return "\n".join(lines)


def cmd_status(cfg, args):
    state = load_state()
    total_courses = len(cfg["courses"])
    total_classes = sum(len(c.get("watch_classes") or []) for c in cfg["courses"])
    last_check = state.get("_last_success_time", "chưa có lần thành công")
    
    sem_str = cfg.get("semester_id") if cfg.get("semester_id") is not None else "(chưa khai báo)"
    time_str = cfg.get("timespan_id") if cfg.get("timespan_id") is not None else "(chưa khai báo)"

    errors = state.get("_check_errors", [])
    labels = {
        "parse": "Không đọc được cấu trúc danh sách lớp",
        "fetch": "Không tải được danh sách lớp",
        "section": "Không tìm thấy lớp hoặc chưa rõ số chỗ",
    }
    lines = [
        "🤖 Bot đang hoạt động.",
        f"Semester ID: {sem_str}",
        f"Timespan ID: {time_str}",
        f"Số môn theo dõi: {total_courses}",
        f"Số lớp đang theo dõi: {total_classes}",
        f"Lần thành công gần nhất: {last_check}",
        f"Lần thử gần nhất: {state.get('_last_attempt_time', 'chưa kiểm tra')}",
        f"Số lỗi lần gần nhất: {len(errors)}",
    ]
    for error in errors[:5]:
        if not isinstance(error, dict):
            lines.append("• Lỗi từ bản cũ; xem lại sau lượt kiểm tra tiếp theo.")
            continue
        course_id = str(error.get("course_id", ""))
        course = f"Môn {course_id}" if course_id.isascii() and course_id.isdecimal() else "Môn chưa rõ"
        lines.append(f"• {course}: {labels.get(error.get('reason'), 'Lỗi kiểm tra lớp')}")
    if len(errors) > 5:
        lines.append(f"… và {len(errors) - 5} lỗi khác.")
    return "\n".join(lines)


def cmd_help(cfg, args):
    return (
        "📋 Các lệnh DTU Course Watcher\n\n"
        "/track <link trang môn> [tên môn] — Thêm môn và tự lấy kỳ từ link.\n"
        "/track <mã môn> <tên môn> — Thêm theo kỳ mặc định. Ví dụ: /track 615 CMU-CS 445.\n\n"
        "/hocky [mã kỳ mã đợt] — Xem hoặc đặt kỳ mặc định cho cách nhập mã môn. Ví dụ: /hocky 96 96.\n\n"
        "/classes <mã môn> — Xem danh sách lớp. Ví dụ: /classes 615.\n\n"
        "/select <mã môn> <mã lớp...> — Thay danh sách lớp cần theo dõi. Ví dụ: /select 615 LIS.\n\n"
        "/list — Xem các môn và lớp đang theo dõi.\n\n"
        "/untrack <mã môn> — Ngừng theo dõi môn. Ví dụ: /untrack 615.\n\n"
        "/check — Tra số chỗ hiện tại của các lớp đã chọn bằng /select.\n\n"
        "/status — Xem kỳ mặc định và tình trạng kiểm tra.\n\n"
        "/help — Hiện bảng lệnh này.\n\n"
        "Bắt đầu: dán link trang môn DTU với /track → chọn lớp bằng /select."
    )


COMMANDS = {
    "/help": cmd_help,
    "/hocky": cmd_hocky,
    "/track": cmd_track,
    "/untrack": cmd_untrack,
    "/list": cmd_list,
    "/classes": cmd_classes,
    "/select": cmd_select,
    "/status": cmd_status,
    "/check": cmd_check,
}


def process_message(cfg, text):
    parts = text.strip().split()
    if not parts:
        return None
    cmd = parts[0].lower()
    args = parts[1:]
    handler = COMMANDS.get(cmd)
    if not handler:
        return None  # bỏ qua tin nhắn không phải lệnh hợp lệ
    return handler(cfg, args)


def authorized(message):
    chat = message.get("chat", {})
    if not TELEGRAM_CHAT_ID or str(chat.get("id")) != TELEGRAM_CHAT_ID:
        return False
    if chat.get("type") == "private":
        return True
    allowed = {item.strip() for item in os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").split(",") if item.strip()}
    return str(message.get("from", {}).get("id")) in allowed


def collect_replies():
    cfg = load_config()
    offset = load_offset()
    updates = telegram_get_updates(offset)
    replies = []
    for update in sorted(updates, key=lambda u: u["update_id"]):
        offset = max(offset, update["update_id"] + 1)
        message = update.get("message")
        if not message or not authorized(message):
            continue
        text = message.get("text", "")
        if text.startswith("/"):
            reply = process_message(cfg, text)
            if reply:
                replies.append(reply)
    if updates:
        save_config(cfg)
        save_offset(offset)
    return replies


def deliver_replies(replies):
    failed = False
    for reply in replies:
        try:
            telegram_send_message(reply)
            time.sleep(0.5)
        except Exception as exc:
            # Do not print request exceptions: Telegram URLs contain the bot token.
            print(f"Gửi phản hồi Telegram thất bại ({type(exc).__name__})")
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stage-replies", type=Path)
    mode.add_argument("--deliver-replies", type=Path)
    args = parser.parse_args()
    if args.deliver_replies:
        deliver_replies(load_json(args.deliver_replies, []))
    else:
        try:
            replies = collect_replies()
        except Exception as exc:
            raise SystemExit(f"Xử lý lệnh thất bại ({type(exc).__name__})") from None
        if args.stage_replies:
            save_json(args.stage_replies, replies)
        else:
            deliver_replies(replies)
