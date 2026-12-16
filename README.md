# Course Watcher Bot

Theo dõi chỗ trống lớp tín chỉ và gửi cảnh báo qua Telegram. Bot chạy trên GitHub Actions, không cần bật máy cá nhân hay thuê VPS. Mã nguồn và workflow ở repo public; danh sách theo dõi, trạng thái lớp và tiến độ đọc tin nhắn ở repo private.

## Dùng bot trên Telegram

1. Mở trang môn học ở **đúng đợt đăng ký** trên website của trường và sao chép link trên thanh địa chỉ. Không cần F12 hay `/hocky` nếu bot xác minh được kỳ từ link.
2. Gửi `/track` kèm URL thuần, không bọc trong cú pháp Markdown. Có thể thêm tên hiển thị sau URL hoặc để bot lấy tên từ danh sách lớp:

   Ví dụ: `/track <URL trang môn>`

3. Khi bot trả danh sách, dùng `/select` để chọn lớp, ví dụ `/select 615 LIS`. Nếu mã lớp ngắn bị trùng, dùng mã đăng ký đầy đủ mà bot hiển thị. **Thêm môn chưa có nghĩa là đã chọn lớp theo dõi.**

Bot lấy mã môn và đợt từ URL, rồi tìm kỳ từ liên kết lớp hoặc dùng cặp kỳ–đợt đã xác minh cho **đúng đợt đó**. Bot chỉ lưu khi đọc được danh sách lớp. Nếu kỳ mới chưa xác minh được, bot báo lỗi thay vì dùng nhầm kỳ cũ. Link `CourseClassResult.aspx` chứa đủ `courseid`, `semesterid` và `timespan` cũng được hỗ trợ.

### Danh sách lệnh

| Lệnh | Công dụng |
|---|---|
| `/help` | Xem hướng dẫn ngay trong chat. |
| `/track <link trang môn> [tên môn]` | Thêm môn từ link và xem danh sách lớp. |
| `/track <mã môn> <tên môn>` | Thêm môn theo kỳ mặc định, ví dụ `/track 1860 HIS362`. |
| `/hocky [mã kỳ mã đợt]` | Xem mặc định hiện tại hoặc đặt mặc định cho cách nhập mã môn, ví dụ `/hocky 96 96`. Không đổi kỳ của môn đã thêm. |
| `/classes <mã môn>` | Xem danh sách lớp hiện tại của môn đã thêm. |
| `/select <mã môn> <mã lớp...>` | Thay toàn bộ danh sách lớp cần theo dõi của môn. |
| `/list` | Xem các môn và lớp đang theo dõi. |
| `/untrack <mã môn>` | Ngừng theo dõi môn và các lớp của môn đó. |
| `/check` | Tra số chỗ hiện tại của các lớp đã chọn bằng `/select`; bỏ qua môn chưa chọn lớp. |
| `/status` | Xem kỳ mặc định, lần kiểm tra gần nhất và lần thành công gần nhất. |

Lần kiểm tra hợp lệ đầu tiên của một lớp chỉ ghi số chỗ làm mốc; bot báo khi số chỗ tăng ở lần sau. Môn đã thêm không tự chuyển kỳ: nếu cần theo dõi lại **cùng mã môn** ở kỳ khác, dùng `/untrack` rồi thêm bằng link mới.

`/check` tra dữ liệu khi workflow đọc lệnh xử lý tin nhắn. Lệnh chỉ xem, không đổi danh sách theo dõi, mốc so sánh hay lịch cảnh báo 5 phút.

## Vận hành

| Workflow | Khi nào chạy? |
|---|---|
| **Telegram Commands Handler** | Qua `workflow_dispatch` trên `main`. Dùng nút **Run workflow** hoặc để cron-job.org gọi GitHub API. |
| **workflow kiểm tra chỗ trống** | cron-job.org gọi `workflow_dispatch` mỗi 5 phút trên `main`. Vẫn có thể chạy thủ công; không có lịch GitHub riêng. |
| **Telegram token expiry reminders** | Hằng ngày theo lịch 09:17 giờ Việt Nam, độc lập với cron-job.org và kho private. |
| **Offline tests** | Khi có PR, hoặc chạy thủ công; không cần secrets Telegram cho bộ test ngoại tuyến. |

GitHub có thể chạy trễ. Hai workflow bot dùng chung nhóm `concurrency` để tránh ghi dữ liệu đồng thời; GitHub có thể thay lượt đang chờ bằng lượt mới hơn. Nếu bot không phản hồi, kiểm tra **Actions → Telegram Commands Handler** trước. Nếu không thấy tin báo chỗ trống, xem `/status`: có thể số chỗ không tăng, hoặc lượt kiểm tra chưa đọc được trang môn. Khi website trả dữ liệu không hợp lệ, bot giữ số chỗ hợp lệ gần nhất.

## Secrets và kho dữ liệu

| Tên | Nơi lưu / mục đích |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Actions secret của repo public; token từ BotFather. |
| `TELEGRAM_CHAT_ID` | Actions secret của repo public; chat nhận tin và được phép gửi lệnh. |
| `TELEGRAM_ALLOWED_USER_IDS` | Actions secret tùy chọn cho nhóm; các ID người dùng được phép, phân cách bằng dấu phẩy. Không khai báo thì bỏ qua lệnh từ nhóm. |
| Token kho private | Actions secret của repo public; fine-grained GitHub token chỉ chọn repo dữ liệu private, quyền **Contents: Read and write**. |
| Token cron | Lưu trong header `Authorization` của job trên cron-job.org, không đặt trong URL. Nếu dùng fine-grained token để dispatch, giới hạn vào repo code với quyền **Actions: Read and write**. |

Hai workflow bot đọc và ghi `config/courses.json`, `state/state.json` và `state/telegram_offset.json` **chỉ trong kho dữ liệu private**. Repo public chỉ chứa JSON mẫu ở [`examples/data/`](examples/data/). Nếu kho đích không private hoặc dữ liệu chưa sẵn sàng, bot dừng thay vì quay về lưu công khai. Không đưa token, cookie hay dữ liệu theo dõi thật vào Git hoặc log công khai.

Runner chuẩn vẫn chạy ở repo public; repo private chỉ lưu JSON và không cần chạy Actions. Việc tách dữ liệu không phát sinh phút Actions private, nhưng không phải cam kết toàn bộ dịch vụ miễn phí mãi mãi. Các bản dữ liệu từng công khai **vẫn có thể nằm trong lịch sử Git**.

### Chuyển dữ liệu cũ (chỉ khi cần migration)

1. Khởi tạo repo dữ liệu private với nhánh `main` và cấu hình secret cấp quyền kho private như trên.
2. Tạm dừng các job cron ngoài và hai workflow bot. Đợi lượt đang chạy kết thúc. Ghi lại SHA đầy đủ của commit `main` cuối cùng còn chứa dữ liệu thật.
3. Chạy **Migrate bot data to private storage** trên `main` và nhập SHA đó vào `snapshot`. Workflow kiểm tra đích là private, xác thực JSON và không ghi đè nếu kho đích đã có file dữ liệu.
4. Sau khi migration đạt, bật lại workflow, thử `/status`, chạy watcher một lần, rồi bật lại cron ngoài nếu đang dùng.

Không chạy lại migration chỉ để thay token hoặc khởi động lại bot.

## Nhắc hạn token

Trong **repo public → Settings → Secrets and variables → Actions → Variables → Repository variables**, tạo hoặc chỉnh hai biến sau:

| Biến | Nhập gì? | Khi thay token |
|---|---|---|
| Biến ngày hết hạn token cron | Ngày hết hạn của token cron, dạng `YYYY-MM-DD`. | Thay token ở cron-job.org, rồi sửa ngày trong biến này. |
| Biến ngày hết hạn token kho private | Ngày hết hạn của token kho private, dạng `YYYY-MM-DD`. | Thay secret cấp quyền kho private, rồi sửa ngày trong biến này. |

**Variables chỉ chứa ngày, không chứa token.** Workflow đọc ngày mới ở lần chạy kế tiếp, không cần reset và không tự đồng bộ hạn từ GitHub. Tin nhắc gửi vào cùng chat Telegram khi còn **4 ngày** hoặc **1 ngày**. Chạy thủ công ngoài hai mốc sẽ không gửi tin. Workflow không sử dụng hai token GitHub đang được nhắc hạn.

## Phát triển cục bộ

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
PYTHONPATH=scripts python -m unittest discover -s tests -v
```

Bộ test dùng HTML mẫu, thư mục tạm và mô phỏng Telegram; không cần thông tin xác thực.

Mã bot ở [`scripts/`](scripts/), workflow ở [`.github/workflows/`](.github/workflows/), test và HTML mẫu ở [`tests/`](tests/).
