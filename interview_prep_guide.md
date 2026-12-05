# Cẩm nang Ôn tập Interview 3 Ngày — TrafficLaw Library (`COS10009`)

Mục tiêu của buổi interview **COS10009 (Custom Program D/HD)** không phải là thuộc lòng từng dòng code, mà là chứng minh **chương trình này do bạn hiểu rõ thiết kế**: vì sao chia module như vậy, dữ liệu đi từ file `.txt` → `LibraryStore` → Tkinter UI ra sao, các thuật toán (`binary_search_by_id`, `build_inverted_index`, `query_inverted_index`) chạy thế nào, và bạn tự tin chỉ ra đúng chỗ cần sửa nếu giảng viên yêu cầu thay đổi logic trực tiếp.

---

## 1. Bức tranh tổng thể trong 60 giây

Chương trình **TrafficLaw Library** là ứng dụng desktop thuần **Python Standard Library + Tkinter** (không cài thêm thư viện ngoài, không dùng SQLite) dùng để lưu, tách cấu trúc `Điều – Khoản – Điểm`, phân loại chủ đề và tra cứu 3 văn bản Luật Giao thông Việt Nam (`168/2024/NĐ-CP`, `55-VBHN-VPQH`, `238/2026/NĐ-CP`).

```mermaid
flowchart LR
    U["Người dùng (Tkinter UI)"] --> MW["gui/main_window.py (MainWindow)"]
    APP["main.py -> gui/app.py (TrafficLawApp)"] -->|Dependency Injection| MW
    MW -->|"Truy vấn & Lưu trữ"| LS["core/library_store.py (LibraryStore)"]
    MW -->|"Tình huống đời thường"| SQ["core/simple_query.py (SCENARIOS, normalize_text)"]
    LS -->|"Tìm ID O(log n) & Inverted Index"| ALG["core/algorithms.py"]
    LS -->|"Tách Chương-Điều-Khoản-Điểm"| DP["core/document_parser.py"]
    LS -->|"Gán 9 chủ đề & 6 vai trò"| TC["core/topic_classifier.py"]
    LS <-->|"Đọc/Ghi nguyên tử"| JSON["data/library.json + data/documents/*.txt"]
    M["core/models.py (UnitType, DocumentRecord, LegalUnitRecord)"] -.->|"Định nghĩa Record & Enum"| MW
```

### Luồng chạy chính khi mở app và tìm kiếm `"vượt đèn đỏ"`
1. **Khởi động ([main.py](file:///d:/COS10009/Traffic-Legal-Library/main.py#L21-L27) → [gui/app.py](file:///d:/COS10009/Traffic-Legal-Library/gui/app.py#L14-L23)):** `TrafficLawApp` tạo 1 instance `self.library = LibraryStore(auto_load_docs=True)`, nạp `data/library.json` (gồm `3` văn bản, `199` trang, `2,349` đơn vị pháp lý, `9` chủ đề), sắp xếp tăng dần theo `id`, dựng sẵn token cache + Inverted Index, rồi truyền `self.library` vào `MainWindow`.
2. **Tìm kiếm ([gui/main_window.py](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L993-L1065)):**
   - Người dùng gõ `"vượt đèn đỏ"` và bấm Tìm → `perform_search()` gọi `_resolve_search_scenario()`.
   - `resolve_simple_query()` trong [core/simple_query.py](file:///d:/COS10009/Traffic-Legal-Library/core/simple_query.py#L57-L65) bỏ dấu (`"vuot den do"`), khớp từ khóa `"vượt đèn đỏ"` trong `SCENARIOS` → đổi từ khóa tìm sang `"tín hiệu đèn đỏ"`, hiện khung gợi ý tình huống và chọn sẵn Chủ đề tương ứng.
   - `self.library.search_advanced()` ([core/library_store.py](file:///d:/COS10009/Traffic-Legal-Library/core/library_store.py#L570-L598)) tách tọa độ luật nếu có (`_extract_reference` bắt `"Điều 6"`, `"Khoản 2"`, `"Điểm a"`), lấy danh sách ID ứng viên bằng `query_inverted_index()`, truy xuất từng record bằng `binary_search_by_id()`, chấm điểm/xếp hạng bằng `sorted(...)` và trả về tối đa `100` kết quả cho `MainWindow` vẽ từng thẻ `tk.Text` có tô sáng từ khóa.

---

## 2. Lộ trình ôn tập 3 ngày

### Ngày 1 (Hôm nay): Kiến trúc, Dữ liệu & Rubric D/HD (~90 phút)
Mục tiêu: Trả lời mượt các câu hỏi nền tảng theo [Custom Code Proposal D_HD.pdf](file:///d:/COS10009/Traffic-Legal-Library/Custom%20Code%20Proposal%20D_HD.pdf).
- [ ] Đọc qua 4 file ngắn: [config.py](file:///d:/COS10009/Traffic-Legal-Library/config.py), [main.py](file:///d:/COS10009/Traffic-Legal-Library/main.py), [core/models.py](file:///d:/COS10009/Traffic-Legal-Library/core/models.py), [gui/app.py](file:///d:/COS10009/Traffic-Legal-Library/gui/app.py).
- [ ] Tự giải thích được 5 tiêu chí bắt buộc của **COS10009** ngay trên code thật:
  1. **Functional Decomposition & Modularity:** Tách rõ UI (`gui/`), lưu trữ (`LibraryStore`), thuật toán (`algorithms.py`), tách văn bản (`document_parser.py`), phân loại (`topic_classifier.py`).
  2. **Arrays, Records & Enumerations:** `UnitType(str, Enum)` (`article`, `clause`, `point`); `DocumentRecord` & `LegalUnitRecord` (`@dataclass`); các list quản lý thực thể trong `LibraryStore` (`documents_list`, `pages_list`, `units_list`, `topics_list`, `unit_topics_list`, `search_history_list`, `saved_results_list`).
  3. **Sequence – Selection – Repetition:** Có mặt xuyên suốt (ví dụ: `import_text_file` chạy tuần tự đọc → tách → phân loại → lưu; `query_inverted_index` rẽ nhánh `any` vs `all`/`phrase`; `parse_legal_units` lặp từng trang và từng dòng).
  4. **Không biến toàn cục (`global`) / không `goto`:** Mọi trạng thái chia sẻ được đóng gói trong đối tượng `self.library` (`LibraryStore`) và truyền qua tham số `TrafficLawApp` → `MainWindow(self, self.library)` (chỉ có hằng số viết HOA ở đầu module như `APP_NAME`, `SCENARIOS`, `KEYWORDS`).
  5. **Ghi file an toàn:** Giải thích `_atomic_write_json()` ([core/library_store.py](file:///d:/COS10009/Traffic-Legal-Library/core/library_store.py#L97-L109)) ghi ra file tạm rồi `os.replace()` để tránh hỏng `library.json` nếu mất điện giữa chừng.

### Ngày 2: Làm chủ 3 "Trái tim" Logic của chương trình (~2 giờ)
Mục tiêu: Giải thích được **từng bước** thuật toán tìm kiếm, tách văn bản và phân loại.
- [ ] **Phần 1 — Thuật toán ([core/algorithms.py](file:///d:/COS10009/Traffic-Legal-Library/core/algorithms.py)):**
  - `binary_search_by_id(sorted_records, target_id)` (dòng 4–20): Vì sao chạy `O(log n)`? Vì `LibraryStore._sort_primary_lists()` luôn giữ `documents_list`, `pages_list`, `units_list` tăng dần theo `id`. Dùng ở `get_document()`, `get_page()`, `get_unit()`.
  - `build_inverted_index()` (dòng 23–30): Tạo từ điển `{token: set(record_ids)}`.
  - `query_inverted_index()` (dòng 33–54): Với chế độ `'any'` thì **hợp (`|=`)** các tập posting; với `'all'` hoặc `'phrase'` thì **sắp xếp posting ngắn nhất lên trước** rồi **giao (`&=`)** dần và dừng sớm (`break`) nếu tập rỗng.
- [ ] **Phần 2 — Chuẩn hóa tiếng Việt & Ánh xạ tình huống ([core/simple_query.py](file:///d:/COS10009/Traffic-Legal-Library/core/simple_query.py)):**
  - `normalize_text()` (dòng 51–54): Dùng `unicodedata.normalize("NFKD", ...)` tách dấu thanh ra khỏi chữ cái rồi lọc bỏ các `unicodedata.combining(char)`, đồng thời đổi riêng `đ/Đ -> d` (vì chữ `đ` trong Unicode không tách từ `d` qua `NFKD`!).
  - `resolve_simple_query()` (dòng 57–65): So khớp ngôn ngữ đời thường (`SCENARIOS`, 6 tình huống) sang cụm từ chính xác trong luật (`search_query`).
- [ ] **Phần 3 — Tách luật & Phân loại chủ đề ([core/document_parser.py](file:///d:/COS10009/Traffic-Legal-Library/core/document_parser.py) & [core/topic_classifier.py](file:///d:/COS10009/Traffic-Legal-Library/core/topic_classifier.py)):**
  - `parse_legal_units()` (dòng 183–209): Đọc từng dòng trang văn bản qua `_process_line()`, dùng Regex nhận diện `CHƯƠNG` → `Điều` → `Khoản` → `Điểm`, bỏ qua chú thích sửa đổi (`_is_amendment_footnote`) và gom dòng vào `buffer` trước khi `_flush_unit()`.
  - `classify_units()` (dòng 31–74): Khi phân loại một `point` hoặc `clause`, hệ thống **kế thừa ngữ cảnh của `article`/`clause` cha** (`article_context`, `clause_context`) vì nhiều điểm con chỉ ghi mức phạt mà không lặp lại tên hành vi!

### Ngày 3: Giao diện Tkinter, HD Deliverables & Tập phản biện (~2 giờ)
Mục tiêu: Mở chạy app demo trôi chảy + trả lời tự tin phần **HD Band 2 (90–100)**.
- [ ] Chạy thử app bằng `python main.py` hoặc `run.bat`, thực hành bấm qua toàn bộ 6 màn hình chính (`Trang tra cứu`, `Chủ đề thường gặp`, `Tìm theo từ khóa`, `Kết quả đã lưu`, `Văn bản pháp luật`, `Cấu trúc Điều – Khoản – Điểm`) cùng mục `Hướng dẫn sử dụng` và trình đọc từng trang (`open_reader`).
- [ ] Nắm vững **3 kỹ thuật Tkinter quan trọng** trong [gui/main_window.py](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py):
  - **Scrollable Frame ([L231-L240](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L231-L240)):** `tk.Frame` không tự cuộn được nên phải đặt trong `tk.Canvas` + bind `<Configure>` để cập nhật `scrollregion=canvas.bbox("all")`.
  - **Cấu trúc phân cấp bằng `ttk.Treeview` ([L804-L825](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L804-L825)):** Hiển thị cây `Chương → Điều → Khoản → Điểm`, click chọn là đổ toàn văn sang khung phải qua `_set_text_widget()` (chuyển `normal` → ghi chữ → khóa `disabled` để người dùng không sửa nhầm văn bản luật).
  - **Tô sáng từ khóa trên `tk.Text` ([L976-L991](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L976-L991)):** Dùng `widget.search(...)` + `tag_add("search_match", ...)` để tô vàng đúng vị trí khớp.
- [ ] Ôn lại 2 tài liệu HD để trả lời phần nâng cao (Band 2: 90–100):
  - **Tutorial Tkinter ([HD_90_Tkinter_Library_Tutorial.docx](file:///d:/COS10009/Traffic-Legal-Library/HD_90_Tkinter_Library_Tutorial.docx)):** Giải thích mô hình MVC + Repository (`Parnas 1972`, `Krasner & Pope 1988`, `Fowler 2002`) giúp giao diện Tkinter không phụ thuộc vào cách lưu trữ JSON.
  - **Research Report ([HD_95_Research_Report (Updated).docx](file:///d:/COS10009/Traffic-Legal-Library/HD_95_Research_Report%20%28Updated%29.docx)):** Trình bày ngắn gọn câu hỏi nghiên cứu (khoảng cách ngôn ngữ giữa người dân và văn bản luật), phương pháp đo `24` truy vấn trên `2,349` đơn vị pháp lý, phát hiện thực nghiệm (`Raw Exact` thất bại `93.8%` với câu hỏi đời thường; `Scenario + ALL` nâng `Precision@5` lên `62.5%` và đạt `80%–100%` ở 5 chủ đề đã ánh xạ) và hướng cải thiện ngay cho app (`tốc độ tối đa` → `quá tốc độ`, thêm tình huống điện thoại & bằng lái xe).

---

## 3. Bộ 15 Câu Hỏi Interview Thường Gặp & Gợi Ý Trả Lời

### Nhóm A — Kiến trúc & Nguyên lý COS10009
1. **"Chương trình của bạn giải quyết bài toán gì? Có dùng thư viện ngoài hay AI không?"**
   - *Trả lời:* Ứng dụng giúp tra cứu nhanh Luật Trật tự, an toàn giao thông đường bộ (`55-VBHN-VPQH`) và hai nghị định xử phạt (`168/2024/NĐ-CP`, `238/2026/NĐ-CP`) hoàn toàn offline chỉ bằng **Python Standard Library + Tkinter**. Phân loại chủ đề (`topic_classifier.py`) và gợi ý tình huống (`simple_query.py`) dùng luật từ khóa minh bạch, có thể giải thích từng dòng — **không dùng LLM hay CSDL ngoài**.
2. **"Bạn tách module như thế nào và làm sao chứng minh không dùng biến toàn cục?"**
   - *Trả lời:* Tách `core/` (dữ liệu & nghiệp vụ) khỏi `gui/` (giao diện). Mọi dữ liệu thư viện nằm trong thuộc tính của đối tượng `LibraryStore` (`self.library`), được tạo một lần ở `TrafficLawApp` và truyền xuống `MainWindow` qua tham số `__init__(self, master, library)`. Không có từ khóa `global` nào; module chỉ có hằng số cấu hình và bảng từ khóa tĩnh.
3. **"Records, Arrays và Enumerations được dùng ở đâu?"**
   - *Trả lời:* [core/models.py](file:///d:/COS10009/Traffic-Legal-Library/core/models.py) khai báo `UnitType(str, Enum)` và hai dataclass `DocumentRecord`, `LegalUnitRecord`. Trong `LibraryStore`, dữ liệu quản lý qua các list có thứ tự như `documents_list`, `pages_list`, `units_list`, `topics_list`.
4. **"Vì sao dùng JSON + thuật toán tự viết thay vì SQLite?"**
   - *Trả lời:* Dữ liệu gồm 3 văn bản (~2,349 điều khoản) nạp vào RAM rất nhẹ (~vài chục MB), giúp triển khai 100% bằng Python thuần không phụ thuộc schema database ngoài, đồng thời cho phép tự cài đặt và kiểm soát trực tiếp thuật toán tìm kiếm (`Binary Search` + `Inverted Index`) để đáp ứng mục tiêu học thuật của môn học.

### Nhóm B — Thuật toán & Xử lý tiếng Việt
5. **"Giải thích `binary_search_by_id()` và điều kiện để nó chạy đúng?"**
   - *Trả lời:* Chia đôi khoảng `[low, high]` liên tục tại `mid = (low + high) // 2` để tìm record có `"id" == target_id` trong `O(log n)`. **Điều kiện bắt buộc:** mảng `sorted_records` phải được sắp xếp tăng dần theo `"id"`. Trong `LibraryStore`, hàm `_sort_primary_lists()` luôn sắp xếp lại `documents_list`, `pages_list`, `units_list` mỗi khi nạp từ JSON.
6. **"Inverted Index trong `core/algorithms.py` hoạt động thế nào?"**
   - *Trả lời:* `build_inverted_index()` ánh xạ mỗi từ đã bỏ dấu thành một `set` chứa ID các điều khoản có từ đó. Khi tìm `'all'`, `query_inverted_index()` sắp xếp danh sách posting của các từ theo độ dài tăng dần rồi lấy giao (`&=`) từ tập nhỏ nhất trước để thu hẹp ứng viên cực nhanh; với `'any'` thì lấy hợp (`|=`).
7. **"`phrase` khác gì `'all'` trong `query_inverted_index()`?"**
   - *Trả lời:* `query_inverted_index()` dùng chung bước giao posting như `'all'` để lọc ra các điều khoản chứa đủ mọi từ khóa, sau đó `_score_tokens()` trong `LibraryStore` mới kiểm tra cụm từ liền mạch trên chuỗi văn bản đã chuẩn hóa.
8. **"Tại sao `normalize_text()` phải có `.replace('đ', 'd')` ngoài `unicodedata.normalize('NFKD', ...)`?"**
   - *Trả lời:* Trong Unicode, các nguyên âm tiếng Việt như `á, ồ, ử` phân rã được qua `NFKD` thành chữ cái gốc + dấu tổ hợp (`combining character`), nhưng chữ **`đ / Đ` là ký tự riêng biệt**, `NFKD` không tách thành `d`, nên bắt buộc xử lý thêm `.replace("đ", "d")`.
9. **"Tại sao khi gõ `'vượt đèn đỏ'` lại tự động chuyển thành `'tín hiệu đèn đỏ'`?"**
   - *Trả lời:* Trong văn bản luật không có cụm từ `"vượt đèn đỏ"`, mà viết thành `"không chấp hành hiệu lệnh của đèn tín hiệu giao thông"` hoặc `"tín hiệu đèn màu đỏ"`. `resolve_simple_query()` ánh xạ cụm từ đời thường sang từ khóa sát văn bản luật hơn, đồng thời giữ minh bạch bằng cách hiển thị banner *"Tình huống gợi ý"* cho người dùng biết.
10. **"Tại sao `classify_units()` phải lưu `article_context` và `clause_context`?"**
    - *Trả lời:* Trong nghị định xử phạt, `Điều` và `Khoản` nêu hành vi (ví dụ: *"Điều 7. Xử phạt người điều khiển xe mô tô..."*), còn các `Điểm a, b, c` bên dưới đôi khi chỉ ghi chi tiết tình tiết hoặc mức phạt. Kế thừa ngữ cảnh cha giúp Điểm con không bị mất nhãn chủ đề và vai trò pháp lý.

### Nhóm C — Giao diện Tkinter, Parsing & Bài Research HD
11. **"`document_parser.py` tách `Chương – Điều – Khoản – Điểm` bằng cách nào?"**
    - *Trả lời:* Dùng máy trạng thái (biến `state` gồm `chapter`, `article`, `clause`, `point`, `buffer`) quét từng dòng theo Regex (`CHAPTER_RE`, `ARTICLE_RE`, `CLAUSE_RE`, `POINT_RE`). Khi gặp mốc cấu trúc mới, `_flush_unit()` đóng gói `buffer` cũ thành một unit record hoàn chỉnh rồi `_begin_unit()` mở unit mới. Có bộ lọc `_is_amendment_footnote()` để tránh nhầm chú thích cuối trang thành Khoản/Điểm mới.
12. **"Làm sao Tkinter cuộn được danh sách thẻ kết quả trong `MainWindow`?"**
    - *Trả lời:* Tkinter `Frame` không có thanh cuộn trực tiếp. `_create_scrollable_frame()` tạo `tk.Canvas` nối với `ttk.Scrollbar`, đặt một `tk.Frame` bên trong qua `canvas.create_window()`, và gắn sự kiện `<Configure>` để tự cập nhật `scrollregion=canvas.bbox("all")` mỗi khi thêm/xóa thẻ kết quả.
13. **"Nếu giảng viên bảo 'Tôi muốn không cắt ngắn thẻ kết quả ở 800 ký tự' hoặc 'Tôi muốn giữ tối đa 25 kết quả thay vì 100', sửa ở đâu?"**
    - *Trả lời:*
      - Giới hạn số kết quả tìm kiếm: ở [gui/main_window.py:1047](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L1047) (`limit=100` trong `self.library.search_advanced(...)`, cùng dòng nhãn ở `L1053`).
      - Giới hạn 800 ký tự preview: ở `_render_result_text_box()` ([gui/main_window.py:1126-1154](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L1126-L1154)).
14. **"Nếu gặp trang văn bản không khớp cấu trúc Điều–Khoản, hàm tìm kiếm có trả về rỗng luôn không?"**
    - *Trả lời:* Không. Trong `search_advanced()` ([core/library_store.py:590-598](file:///d:/COS10009/Traffic-Legal-Library/core/library_store.py#L590-L598)), nếu `_search_units()` ra rỗng và không có bộ lọc nâng cao (`topic_id`, `unit_type`, `legal_role`, `refs`), hệ thống tự fallback sang `_search_pages()` để tìm trực tiếp trên từng trang gốc.
15. **"Từ bài Research Report (HD 95+), bạn rút ra phát hiện thực tế gì về chính chương trình này?"**
    - *Trả lời:* Khi đo 24 truy vấn (16 câu đời thường + 8 thuật ngữ luật) trên 2,349 điều luật thật, tìm kiếm thô không dấu thất bại `100%`, còn `Scenario + ALL` nâng độ chính xác Top-5 lên `62.5%` (riêng 5 chủ đề đã ánh xạ đạt `80%–100%`). Tuy nhiên thí nghiệm cũng tự phát hiện 2 điểm cần nâng cấp ở bản sau: ánh xạ `"chạy quá tốc độ"` → `"tốc độ tối đa"` hơi hẹp (nên đổi thành `"quá tốc độ"`), và cần thêm tình huống cho `"điện thoại"` và `"bằng lái xe"`.

---

## 4. Ba bài tập tự kiểm tra trước giờ Interview (Live Coding Drill)

Hãy tự thử mở code và trả lời **mà không nhìn đáp án**:
1. **Drill 1 (Thêm tình huống mới):** Nếu giảng viên nói *"Thêm tình huống mới: dùng điện thoại khi lái xe → tìm theo từ khóa 'điện thoại' thuộc topic 'Mobile phone use'"*, bạn mở file nào, sửa biến nào? *(Đáp án: thêm 1 dict vào `SCENARIOS` trong [core/simple_query.py:5-48](file:///d:/COS10009/Traffic-Legal-Library/core/simple_query.py#L5-L48)).*
2. **Drill 2 (Sửa thuật toán tra ID):** Chỉ chính xác 2 dòng `low = mid + 1` và `high = mid - 1` trong [core/algorithms.py:16-19](file:///d:/COS10009/Traffic-Legal-Library/core/algorithms.py#L16-L19) và giải thích điều gì xảy ra nếu viết `low = mid` khi `current_id < target_id`? *(Đáp án: khi còn 2 phần tử `low = 0, high = 1`, `mid = 0`, gán `low = mid` giữ nguyên `low = 0` gây vòng lặp vô hạn `while low <= high`).*
3. **Drill 3 (Truy dấu một tính năng UI):** Giải thích từ nút bấm *"Mở tệp văn bản (.txt)"* ở [gui/main_window.py](file:///d:/COS10009/Traffic-Legal-Library/gui/main_window.py#L537) đi qua những hàm nào cho tới khi lưu xuống `library.json`? *(Đáp án: `import_document()` → `self.library.import_text_file()` → `extract_text_file()` → `parse_legal_units()` → `classify_units()` → `add_document()` + `insert_units()` → `_rebuild_indexes()` + `_save()` → `_atomic_write_json()`).*
