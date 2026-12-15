# DTU Course Watcher Bot

Bot theo dõi chỗ trống lớp tín chỉ , chạy hoàn toàn miễn phí
trên GitHub Actions (không cần bật máy tính, không cần VPS).

## 1. Setup ban đầu

1. Tạo bot Telegram qua **@BotFather** trên Telegram → lấy `TELEGRAM_BOT_TOKEN`.
2. Nhắn bot từ chat riêng hoặc nhóm cần dùng, rồi gọi `getUpdates` của Telegram
   từ môi trường riêng để lấy `message.chat.id` và, nếu dùng nhóm, `message.from.id`.
   Không chia sẻ URL chứa token hoặc ghi token vào repo.
3. Tạo 1 repo GitHub mới (public để không tốn phút chạy, hoặc private nếu
   muốn giấu code — private thì nên tăng chu kỳ cron lên 20-30 phút để
   không vượt 2.000 phút/tháng free).
4. Upload toàn bộ nội dung thư mục này lên repo đó.
5. Vào repo → **Settings → Secrets and variables → Actions → New repository
   secret**, thêm 2 secret:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `TELEGRAM_ALLOWED_USER_IDS` (chỉ cần cho nhóm): các ID người được phép
     gửi lệnh, phân cách bằng dấu phẩy. Không cấu hình thì bot bỏ qua lệnh từ nhóm.
6. Vào tab **Actions** của repo, bấm **Enable workflows** nếu bị tắt mặc định.
7. Chạy thử **Telegram Commands Handler** hoặc **DTU Course Watcher** bằng
   **Run workflow** trên nhánh mặc định. Hai workflow cần quyền ghi nội dung
   (`contents: write`); quy tắc bảo vệ nhánh phải cho phép cơ chế lưu trạng thái
   bằng commit. Không cần cấp quyền ghi hoặc secrets cho workflow chạy test PR.

Bot chỉ nhận lệnh từ `TELEGRAM_CHAT_ID`. Nếu đó là nhóm, người gửi còn phải
nằm trong `TELEGRAM_ALLOWED_USER_IDS`. Tin nhắn đã chỉnh sửa không được chạy lại.

## 2. Cách dùng qua Telegram

Gửi `/help` để xem danh sách lệnh ngay trong Telegram.

**Cách nhanh: dán link trang chi tiết môn trên thanh địa chỉ**, không cần mở
DevTools hay đặt `/hocky`. Dán URL thuần, không dùng cú pháp link Markdown:

```text
/track https://courses.duytan.edu.vn/Sites/Home_ChuongTrinhDaoTao.aspx?p=home_listcoursedetail&courseid=615&timespan=96&t=s
```

Bot lấy mã môn và đợt từ link, rồi tìm học kỳ trong liên kết lớp trên trang DTU.
Có thể thêm tên hiển thị sau URL; nếu bỏ qua, bot dùng tên rút ra từ danh sách
lớp. Link `CourseClassResult.aspx` có đủ ba ID cũng được hỗ trợ. Bot không lưu
môn nếu không xác định được một kỳ duy nhất hoặc không đọc được danh sách lớp.
Nếu HTML trang môn không có liên kết lớp, bot có thể dùng kỳ đã xác minh cho
**đúng đợt đó** (chẳng hạn đợt `96` dùng kỳ `96`) rồi kiểm tra lại danh sách lớp.
Một link có kỳ xác định và danh sách lớp hợp lệ giúp bot ghi nhớ cặp đó cho
các môn cùng đợt. Bot không tự dùng kỳ cũ hoặc đoán ID cho đợt chưa xác minh.
Nhớ chọn đúng kỳ trên trang DTU trước khi sao chép link.

**Cách nhập mã môn:** dùng `/hocky 95 95` để đặt mặc định, rồi gửi
`/track 1860 HIS362`. Gửi `/hocky` không có tham số để xem mặc định hiện tại.
Thêm bằng link không thay đổi các giá trị mặc định này.

```
/classes <course_id>
```
Yêu cầu bot lấy và gửi danh sách lớp hiện tại của 1 môn đã track khi workflow xử lý lệnh chạy.

```
/select <course_id> <ma_lop_1> <ma_lop_2> ...
```
Ví dụ: `/select 1860 A AE`
→ Chỉ theo dõi 2 lớp A và AE của môn 1860. Nếu mã ngắn bị trùng, dùng mã
đăng ký đầy đủ hiển thị trong `/classes`. Bot kiểm tra mã trước khi lưu.
Lượt kiểm tra đầu tiên của một lớp chỉ ghi nhận số chỗ làm mốc, không gửi cảnh báo.

```
/list
```
Xem tất cả môn + lớp đang theo dõi.

```
/untrack <course_id>
```
Ngừng theo dõi 1 môn (dùng khi sang học kỳ mới, đổi mã môn).

```
/status
```
Kiểm tra bot còn hoạt động, xem lần check gần nhất.

**Độ trễ lệnh:** Workflow xử lý Telegram trong repo chỉ chạy theo
`workflow_dispatch`. Sau khi nhắn lệnh, bấm **Run workflow** hoặc cấu hình
bộ lập lịch bên ngoài gọi API `workflow_dispatch` của GitHub cho workflow này
trên nhánh mặc định. Repo không cung cấp bộ lập lịch đó hoặc cam kết độ trễ
1–2 phút. Workflow kiểm tra chỗ chạy theo cron danh nghĩa 15 phút/lần.
Hai workflow dùng chung nhóm `concurrency`; GitHub có thể thay thế một lượt
đang chờ bằng lượt mới hơn, nên đây không phải hàng đợi FIFO.

## 3. Cách lấy `course_id`, `semester_id`, `timespan_id`

Mở trang môn học trên `courses.duytan.edu.vn`, mở DevTools (F12) → tab
Network → tìm request tới `CourseClassResult.aspx` → xem các tham số
`courseid`, `semesterid`, `timespan` trong URL.

## 4. Xử lý khi kiểm tra thất bại

`parse_class_list()` trong `scripts/common.py` đọc bảng `tb-calendar` và
các dòng `tr.lop`. Nếu trang thay cấu trúc hoặc số chỗ không đọc được, bot
không ghi đè số chỗ hợp lệ trước đó. Xem log workflow và `/status` để phân biệt
lần thử gần nhất và lần kiểm tra thành công gần nhất. Khi cần cập nhật parser,
chụp một mẫu HTML đã bỏ dữ liệu cá nhân và bổ sung vào bộ test.

Cảnh báo được lưu vào trạng thái trước khi gửi. Nếu gửi thất bại, lượt chạy
sau sẽ thử lại; vẫn có thể có tin trùng nếu chỉ một phần tin được gửi hoặc
GitHub không lưu được xác nhận sau khi gửi. Phản hồi lệnh chỉ được gửi sau
khi cấu hình và offset đã được đẩy lên Git; nếu gửi phản hồi thất bại, kiểm tra
log và dùng `/list` hoặc `/status` thay vì giả định thay đổi chưa được lưu.
Sau khi nâng cấp khóa trạng thái, số chỗ của các lớp đang theo dõi được lấy làm
mốc mới ở lần đọc hợp lệ đầu tiên. `/hocky` chỉ đổi mặc định cho lượt `/track`
tiếp theo; dùng `/untrack` rồi `/track` và `/select` để chuyển lớp cũ sang kỳ mới.

## 5. Cấu trúc project

```
.
├── .github/workflows/telegram-commands.yml   # xử lý lệnh Telegram (workflow_dispatch)
├── .github/workflows/check-courses.yml       # check lớp học định kỳ (mỗi 15 phút)
├── scripts/
│   ├── common.py                 # hàm dùng chung (đọc/ghi config, gọi Telegram API, fetch/parse)
│   ├── telegram_commands.py      # JOB 1
│   └── check_courses.py          # JOB 2
├── examples/data/                # JSON mẫu, không chứa dữ liệu theo dõi thật
└── requirements.txt
```

## 6. Phát triển và kiểm thử cục bộ

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
PYTHONPATH=scripts python -m unittest discover -s tests -v
```

Bộ test dùng HTML mẫu và mô phỏng Telegram, không cần thông tin xác thực.
`requirements.txt` khóa cả phụ thuộc bắc cầu. Khi thử script thật, đặt
`DTU_DATA_ROOT` thành đường dẫn tuyệt đối tới thư mục tạm để không ghi đè dữ
liệu trong repo. Các đường dẫn `config/courses.json`, `state/state.json` và
`state/telegram_offset.json` được tính từ thư mục đó. Ví dụ chạy thử không
cần secrets và không gọi mạng (chưa cấu hình môn):

```sh
DTU_DATA_ROOT="$(mktemp -d)" python scripts/check_courses.py --stage-only
```

## 7. Kho dữ liệu riêng, giữ code và Actions public

Hai workflow bot chạy ở repo code nhưng đọc/ghi JSON qua `DTU_DATA_ROOT` trong
repo private `MinhDang1701/dtu-course-bot-data`. Repo code chỉ chứa dữ liệu mẫu
ở `examples/data/`. Repo dữ liệu không cần bật Actions hay chứa workflow.

### Chuyển dữ liệu lần đầu

1. Xác nhận repo dữ liệu **Private** và đã có nhánh `main` (khởi tạo bằng một
   README không chứa dữ liệu). Tạo fine-grained PAT chỉ chọn repo dữ liệu,
   với **Contents: Read and write**; lưu vào Actions secret `DTU_DATA_TOKEN`
   của repo code. Không thêm token vào URL, cron-job.org, commit hay chat.
2. Tạm dừng các job cron và tắt hai workflow bot trên GitHub để dừng cả lịch
   nội bộ. Chờ các lượt đang chạy kết thúc. Ghi lại **SHA đầy đủ của commit
   cuối trên `main` còn chứa dữ liệu bot**, ngay trước khi merge bản chuyển đổi.
3. Sau khi merge, chạy workflow **Migrate bot data to private storage** trên
   `main`, nhập SHA đó vào `snapshot`. Workflow chỉ copy ba file dữ liệu từ
   commit đó, kiểm tra đích là private, xác thực JSON, rồi push vào kho riêng.
   Nếu kho riêng đã có bất kỳ file dữ liệu nào, workflow dừng và không ghi đè.
4. Khi migration thành công, bật lại hai workflow. Thử gửi `/status`, chạy
   **Telegram Commands Handler** và **DTU Course Watcher** trên `main`, kiểm
   tra quyền ghi vào kho riêng, rồi bật lại lịch cron bên ngoài như cũ.
   Không có cảnh báo nếu số chỗ không tăng là bình thường.

Nếu thiếu token, repo đích không private hoặc dữ liệu chưa sẵn sàng, bot dừng
thay vì đọc/ghi vào repo public. Khi đổi token, cập nhật `DTU_DATA_TOKEN` trước
khi token cũ hết hạn. Việc chuyển chỉ ngăn các cập nhật dữ liệu mới lên repo
public và bỏ file thật khỏi bản mới nhất; các commit public cũ vẫn còn trong
lịch sử. Không tự viết lại lịch sử hoặc chép đè dữ liệu private khi rollback.

## 8. Nhắc hạn hai token GitHub qua Telegram

Tại repo code → **Settings → Secrets and variables → Actions → Variables**,
đặt `DTU_CRON_TOKEN_EXPIRES_ON` và `DTU_DATA_TOKEN_EXPIRES_ON` theo định dạng
`YYYY-MM-DD`. Đây là ngày hết hạn, không phải giá trị token.

Workflow **Telegram token expiry reminders** chạy hàng ngày lúc 09:17 theo
lịch Việt Nam (GitHub có thể chạy trễ) và chỉ nhắc khi còn **4 ngày** hoặc
**1 ngày**. Tin nhắc gửi vào cùng chat Telegram đang nhận cảnh báo chỗ trống.
Workflow không cần token cron hoặc quyền vào kho dữ liệu private. Khi thay
một token, cập nhật cả ngày hết hạn tương ứng; workflow không tự đọc ngày
mới từ GitHub. Chạy thủ công cũng chỉ gửi nếu đúng mốc nhắc.
