# TrafficLaw Library v1.1.0 — Thư viện Đọc & Tra cứu Luật Giao thông

TrafficLaw Library là ứng dụng desktop gọn nhẹ chạy hoàn toàn bằng **Python chuẩn** (`tkinter`, `json`, `re`, `unicodedata`, `dataclasses`). Ứng dụng **không cần cài thư viện ngoài**, **không cần `.venv`** và **không sử dụng cơ sở dữ liệu (SQLite/SQL)**.

## Cấu trúc dự án

- `main.py`: điểm khởi chạy ứng dụng.
- `config.py`: cấu hình đường dẫn và hàm `ensure_directories()`.
- `run.bat`: tệp chạy nhanh chỉ bằng một lần nhấp đúp trên Windows.
- `core/`:
  - `models.py`: kiểu dữ liệu `UnitType`, `DocumentRecord`, `LegalUnitRecord`.
  - `algorithms.py`: thuật toán tìm kiếm nhị phân (`binary_search_by_id`) và chỉ mục đảo (`build_inverted_index`, `query_inverted_index`).
  - `document_parser.py`: đọc tệp văn bản `.txt` theo từng trang và tách cấu trúc `Chương → Điều → Khoản → Điểm`.
  - `topic_classifier.py`: phân loại chủ đề và vai trò pháp lý theo từ khóa.
  - `simple_query.py`: ánh xạ tình huống thường gặp và chuẩn hóa tiếng Việt không dấu.
  - `library_store.py`: lớp `LibraryStore` lưu trữ danh sách văn bản, trang, đơn vị pháp lý, lịch sử tra cứu và kết quả đã lưu bằng JSON (`data/library.json`).
- `gui/`: giao diện `Tkinter` (`app.py` với `TrafficLawApp`, `main_window.py` với `MainWindow`).
- `data/documents/`: chứa các văn bản luật/nghị định dạng `.txt` (`55-vbhn-vpqh.txt`, `168-nd-cp.txt`, `238-ndcp.txt`).

## Yêu cầu & Cách chạy

1. Cài **Python 3.10 trở lên** (giữ tùy chọn **Tkinter** và **Add python.exe to PATH**).
2. Nhấp đúp **`run.bat`** hoặc chạy lệnh:

```powershell
python main.py
```

Ở lần chạy đầu tiên (nếu chưa có `data/library.json`), chương trình tự động nạp toàn bộ tệp `.txt` trong `data/documents/`.

## Các chức năng chính

- **Trang tra cứu**: tìm nhanh bằng từ khóa hoặc chọn tình huống thường gặp.
- **Chủ đề thường gặp**: xem các quy định được nhóm theo 9 chủ đề giao thông phổ biến.
- **Tìm theo từ khóa**: tìm tiếng Việt có dấu/không dấu, khớp *Tất cả từ* / *Bất kỳ từ nào* / *Cụm từ chính xác*, nhận diện trích dẫn `Điều X khoản Y điểm Z`, lọc theo văn bản/chủ đề/loại đơn vị/vai trò pháp lý, tô sáng từ khóa và chỉnh cỡ chữ `A−`/`A+`.
- **Kết quả đã lưu**: lưu trích dẫn để xem lại hoặc sao chép nhanh.
- **Văn bản pháp luật**: quản lý văn bản, nhập thêm tệp `.txt` hoặc quét lại thư mục `data/documents/`.
- **Cấu trúc Điều – Khoản – Điểm**: duyệt cây mục lục và đọc nội dung kèm ngữ cảnh.
- **Trình đọc văn bản theo trang**: đọc từng trang văn bản ngay trong ứng dụng.
