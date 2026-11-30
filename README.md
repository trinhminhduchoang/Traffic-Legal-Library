# TrafficLaw Library v1.1.0 — Phân tích PDF có lớp văn bản

TrafficLaw Library là ứng dụng desktop chạy cục bộ bằng Python, Tkinter và SQLite. Ứng dụng hỗ trợ lưu trữ văn bản pháp luật, phân tích cấu trúc Điều/Khoản/Điểm và tra cứu toàn văn. Màn hình xác minh đang tạm ẩn trong phiên bản này; dữ liệu xác minh hiện có vẫn được giữ nguyên trong database.

**Ứng dụng không phải chatbot AI, không gửi dữ liệu lên dịch vụ đám mây và không tự đưa ra kết luận pháp lý.** Nội dung nguồn cần được đối chiếu với văn bản PDF và nguồn pháp luật có thẩm quyền.

## Cấu trúc thư mục

- `core/`: trích xuất văn bản PDF và phân loại nội dung.
- `database/`: schema SQLite, tìm kiếm, migration và sao lưu.
- `gui/`: cửa sổ và các màn hình của ứng dụng.
- `tests/`: kiểm thử tự động.
- `docs/`: changelog, báo cáo và checklist phát hành.
- `scripts/windows/`: script PowerShell và batch để cài đặt, chạy và test.
- `data/`: database và thư mục PDF; cần sao lưu riêng dữ liệu ở đây.
- `.venv/`: môi trường Python tạo bởi script setup; không chỉnh sửa thủ công.

## 1. Yêu cầu hệ thống

- Windows 10 hoặc Windows 11.
- Python 3.10 trở lên; có thể dùng Python Launcher (`py`) hoặc lệnh `python`/`python3` trong PATH. Trình cài đặt sẽ thử từng lệnh và tự chuyển sang lệnh khả dụng nếu `py.exe` bị lỗi.
- Tkinter được cài cùng bản Python.
- Có kết nối Internet khi cài thư viện lần đầu.
- PDF phải có lớp văn bản chọn/copy được. PDF scan chỉ chứa hình ảnh không được hỗ trợ.

## 2. Cài đặt mới

1. Giải nén toàn bộ thư mục `TrafficLaw_Library_v1.1` vào thư mục mà tài khoản Windows có quyền ghi, chẳng hạn Documents.
2. Mở Terminal hoặc CMD tại thư mục có `main.py`.
3. Trong PowerShell, ưu tiên chạy `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\setup_windows.ps1`. Có thể chạy `.\scripts\windows\setup_windows.bat` trong CMD hoặc PowerShell nếu muốn dùng batch.
4. Chạy `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run_windows.ps1` để mở ứng dụng. Có thể thay bằng `.\scripts\windows\run_windows.bat`.

Có thể cài thủ công bằng các lệnh sau trong PowerShell nếu lệnh `python` đã hoạt động:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Không bắt buộc phải có lệnh `py`. Nếu máy có alias `py.exe` nhưng alias đó không chạy được, `scripts\windows\setup_windows.ps1` sẽ thử tiếp `python` hoặc `python3`.

Gói cần cài là **PyMuPDF**; chương trình dùng API Python `pymupdf` để tránh cảnh báo deprecation từ tên tương thích cũ `fitz`.

## 3. PDF được hỗ trợ

Ứng dụng trích xuất trực tiếp lớp văn bản có sẵn trong PDF. Khi tổng lượng văn bản trích xuất quá ít so với số trang, ứng dụng từ chối nhập và báo rằng PDF scan/ảnh không được hỗ trợ. Hãy dùng bản PDF có thể chọn hoặc sao chép chữ; OCR không được thực hiện trong ứng dụng.

## 4. Các chức năng

### Hướng dẫn nhanh cho người mới

1. Nếu thư viện chưa có văn bản, vào **Văn bản pháp luật** → **Nhập PDF**. Chọn PDF có thể bôi đen hoặc sao chép chữ; PDF scan dạng ảnh chưa được hỗ trợ.
2. Vào **Tìm theo từ khóa** hoặc **Chủ đề thường gặp**. Hãy nhập hành vi/câu hỏi bằng lời thường ngày; không cần nhớ số Điều. Có thể thử “đi ngược chiều” hoặc “nồng độ cồn”.
3. Đọc phần **Nội dung trong văn bản gốc** trên thẻ kết quả. Tóm tắt dễ hiểu chỉ xuất hiện nếu đã có bản được rà soát.
4. Chọn **Mở vị trí trong PDF** để đối chiếu nguyên văn tại trang tương ứng. Dùng **Sao chép trích dẫn** hoặc **Lưu kết quả** nếu muốn xem lại.

Kết quả là công cụ hỗ trợ tìm kiếm, không phải kết luận pháp lý. Tình trạng hiệu lực có thể chưa được cập nhật hoặc xác minh; hãy kiểm tra PDF và nguồn pháp luật có thẩm quyền trước khi áp dụng.

### Thư viện và cấu trúc văn bản

- Nhập PDF và lưu thông tin văn bản cùng nội dung trích xuất theo trang.
- Trong màn hình **Thư viện văn bản**, chọn **Nhập PDF** để thêm; chọn một văn bản rồi dùng **Gỡ khỏi thư viện** để xóa bản ghi và nội dung trích xuất. Tệp PDF gốc được giữ nguyên trên ổ đĩa.
- Chỉ nhập PDF có đủ lớp văn bản chọn/copy được; PDF scan/ảnh bị từ chối rõ ràng.
- Duyệt cấu trúc Chương → Điều → Khoản → Điểm.
- Giữ nguyên nội dung trích xuất để người dùng đối chiếu với PDF nguồn.
- Nếu parser không nhận diện được cấu trúc, văn bản có lớp chữ vẫn có thể được tra cứu ở cấp trang.
- Mở PDF tại trang nguồn tương ứng.

### Tra cứu pháp luật

- Giao diện công dân cho phép nhập câu hỏi hoặc chọn tình huống thường gặp.
- Trả về nội dung gốc, trích dẫn Điều – Khoản – Điểm, trang PDF, tình trạng hiệu lực và nguồn xác minh.
- Tóm tắt dễ hiểu chỉ hiển thị sau khi có người rà soát, ghi nguồn và người xác minh.
- Lưu lịch sử truy vấn gần đây và lưu kết quả/trích dẫn để xem lại trong ứng dụng.
- Hỗ trợ Ctrl+F để mở tra cứu, Ctrl+Plus/Minus để điều chỉnh tỷ lệ giao diện.
- Dùng nút A−/A+ trên kết quả để thay đổi cỡ chữ nội dung; các từ khóa trùng với văn bản được tô sáng.
- Chỉ mục toàn văn SQLite FTS5 tại chỗ, xếp hạng kết quả BM25.
- Các chế độ: tất cả từ, bất kỳ từ nào và cụm từ chính xác.
- Hỗ trợ truy vấn có dấu/không dấu tiếng Việt.
- Nhận diện tham chiếu như `Điều 11 khoản 4 điểm c` và `Điều 11(4)(c)`.
- Bộ lọc theo văn bản, chủ đề, loại đơn vị và vai trò pháp lý.
- Bộ lọc nâng cao được thu gọn mặc định để màn hình tra cứu gọn hơn; người dùng có thể mở khi cần.
- Kết quả chủ đề mặc định chỉ sử dụng liên kết đã xác minh; có thể chủ động bật liên kết đang chờ rà soát.
- Ưu tiên kết quả ở cấp đơn vị pháp lý; sử dụng kết quả trang PDF khi phù hợp.

### Kiểm tra độ chính xác

- Màn hình và thao tác xác minh tạm thời không có trong điều hướng phiên bản này để đơn giản hóa giao diện.
- Dữ liệu rà soát đã có, cấu trúc database và cơ chế xác minh vẫn được giữ lại; không có dữ liệu nào bị xóa.
- Liên kết hoặc ghi chú tự động vẫn chỉ là đề xuất, không tự xác nhận và không tự thay đổi tình trạng hiệu lực.
- Tóm tắt đã rà soát hoặc tình trạng văn bản cũ (nếu có) vẫn có thể được hiển thị cùng nguồn tương ứng.

### Bảo trì và sao lưu

- Màn hình bảo trì được giữ trong mã nguồn nhưng tạm ẩn khỏi thanh điều hướng chính.
- Kiểm tra `PRAGMA integrity_check` và khóa ngoại SQLite.
- Thống kê văn bản, trang, đơn vị pháp lý, chủ đề và ghi chú sửa đổi.
- Phát hiện đường dẫn PDF nguồn không còn tồn tại.
- Kiểm tra và tái tạo chỉ mục FTS5 khi cần.
- Tạo bản sao lưu nhất quán bằng SQLite Backup API và xác minh bản sao trước khi báo thành công.

**Quan trọng về sao lưu:** tệp backup chỉ chứa database `trafficlaw.db`, không chứa PDF gốc. Bạn cần sao lưu riêng các PDF và giữ chúng ở đường dẫn ổn định. Không di chuyển hoặc xóa PDF sau khi nhập nếu chưa cập nhật đường dẫn tương ứng.

## 5. Vị trí dữ liệu và nhật ký

- Database: `data\trafficlaw.db`
- PDF được nhập: mặc định giữ ở đường dẫn mà bạn đã chọn; ứng dụng không tự sao chép PDF vào thư viện.
- Nhật ký lỗi: `logs\trafficlaw.log`

Nên đặt thư mục ứng dụng ở nơi có quyền ghi. Trước khi nâng cấp hoặc sửa chữa dữ liệu, hãy tạo backup database và sao lưu PDF nguồn.

## 6. Nâng cấp từ v1.0

1. Đóng phiên bản cũ.
2. Tạo bản sao `data\trafficlaw.db` từ phiên bản cũ.
3. Giải nén v1.1 vào thư mục mới; không giải nén đè lên thư mục đang sử dụng.
4. Chép bản sao database vào thư mục `data` của v1.1.
5. Đảm bảo các PDF nguồn vẫn còn tại đúng đường dẫn được lưu trong database.
6. Chạy `scripts\windows\setup_windows.ps1`, sau đó `scripts\windows\run_windows.ps1` (hoặc hai file `.bat` tương ứng).
7. Chạy cài đặt và mở v1.1. Các cột metadata OCR cũ được giữ để tương thích dữ liệu; chức năng nhập mới chỉ lưu văn bản PDF chọn/copy được. Mở **Bảo trì & sao lưu**, chọn **Làm mới kiểm tra**. Kiểm tra số lượng dữ liệu, đường dẫn PDF và trạng thái chỉ mục. Nếu cần, chọn **Tái tạo chỉ mục tìm kiếm**.
8. Chỉ xóa hoặc lưu trữ bản cũ sau khi đã xác nhận dữ liệu mới đầy đủ và mở được các PDF.

Migration của ứng dụng được thiết kế theo hướng bổ sung cột/bảng và giữ dữ liệu hiện có. Tuy vậy, luôn giữ backup gốc cho đến khi hoàn tất kiểm tra trên máy của bạn.

## 7. Kiểm thử

Trong thư mục dự án, chạy:

```bat
python -m compileall -q .
python -m unittest discover -s tests -v
```

Trên Windows có thể chạy `scripts\windows\test_windows.bat`. Để chạy kiểm thử tích hợp với PDF mẫu, đặt biến môi trường trước khi chạy test:

```powershell
$env:TRAFFICLAW_TEST_PDF = 'C:\duong-dan\55-vbhn-vpqh.pdf'
python -m unittest discover -s tests -v
```

Báo cáo kiểm thử của bản phát hành nằm trong [`docs/TEST_REPORT_v1.1.md`](docs/TEST_REPORT_v1.1.md); checklist kiểm thử người dùng nằm trong [`docs/RELEASE_CHECKLIST_v1.1.md`](docs/RELEASE_CHECKLIST_v1.1.md).

## 8. Giới hạn và cách sử dụng có trách nhiệm

- Parser cấu trúc là heuristic; có thể bỏ sót hoặc nhận diện sai Điều/Khoản/Điểm ở một số PDF.
- Phân loại chủ đề và vai trò pháp lý hỗ trợ tìm kiếm/rà soát, không phải kết luận pháp lý đã xác minh.
- Tìm kiếm từ khóa không phải tìm kiếm ngữ nghĩa và không tự suy luận ngoại lệ hoặc quan hệ giữa nhiều văn bản.
- Tình trạng hiệu lực và tác động sửa đổi phải được xác minh bằng nguồn pháp luật đáng tin cậy; cần ghi nguồn và ngày kiểm tra.
- PDF scan/ảnh và PDF có lớp văn bản quá thưa không thể nhập; cần có bản PDF với văn bản chọn/copy được.
- Database không bao gồm file PDF gốc trong backup.
- Ứng dụng chưa được kiểm thử tương tác trực tiếp trên mọi cấu hình Windows; người dùng cần thực hiện checklist trên máy của mình.

TrafficLaw Library là công cụ tổ chức và tra cứu tài liệu, không thay thế văn bản pháp luật chính thức hoặc tư vấn pháp lý chuyên môn.

## 9. Phiên bản

**v1.1.0 — Text-layer PDF analysis.** Nhập và phân tích PDF có lớp văn bản; không hỗ trợ OCR hoặc PDF scan. Không có chức năng chatbot AI trong bản phát hành này.
