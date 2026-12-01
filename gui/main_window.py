"""Main Tkinter presentation layer for reading and searching Vietnamese traffic law documents."""
import logging
import os
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from config import APP_VERSION, BASE_DIR, DOCS_DIR
from core.document_parser import extract_text_file
from core.models import DocumentRecord, LegalUnitRecord
from core.simple_query import SCENARIOS, resolve_simple_query

NAVY = "#172B4D"
NAVY2 = "#203A63"
BG = "#F4F6FA"
TEXT = "#172B4D"
MUTED = "#718096"
BLUE = "#2864DC"

TOPIC_LABELS_VI = {
    "Red-light violations": "Chấp hành tín hiệu đèn giao thông",
    "Wrong-way driving": "Đi ngược chiều",
    "Speed limits": "Tốc độ và khoảng cách an toàn",
    "Alcohol limits": "Nồng độ cồn",
    "Helmet requirements": "Đội mũ bảo hiểm",
    "Mobile phone use": "Sử dụng điện thoại khi lái xe",
    "Stopping and parking": "Dừng xe, đỗ xe",
    "Driving licences": "Giấy phép lái xe",
    "Traffic signals and signs": "Tín hiệu, biển báo và vạch kẻ đường",
}

TOPIC_DESCRIPTIONS_VI = {
    "Red-light violations": "Quy định về việc chấp hành tín hiệu đèn giao thông.",
    "Wrong-way driving": "Quy định về chiều lưu thông và đường một chiều.",
    "Speed limits": "Quy định về tốc độ và khoảng cách an toàn.",
    "Alcohol limits": "Quy định về nồng độ cồn đối với người điều khiển phương tiện.",
    "Helmet requirements": "Quy định về đội mũ bảo hiểm khi tham gia giao thông.",
    "Mobile phone use": "Quy định về sử dụng điện thoại và thiết bị điện tử khi điều khiển xe.",
    "Stopping and parking": "Quy định về dừng xe và đỗ xe.",
    "Driving licences": "Quy định về giấy phép lái xe và điều kiện điều khiển phương tiện.",
    "Traffic signals and signs": "Quy định về tín hiệu, biển báo và vạch kẻ đường.",
}

ROLE_LABELS_VI = {
    "Prohibition": "Quy định cấm",
    "Obligation": "Nghĩa vụ",
    "Exception / permission": "Ngoại lệ / cho phép",
    "Procedure": "Trình tự / thủ tục",
    "Definition / scope": "Định nghĩa / phạm vi",
    "General rule / review": "Quy định chung",
}

ROLE_DESCRIPTIONS_VI = {
    "Prohibition": "Nội dung này cho biết hành vi nào không được thực hiện.",
    "Obligation": "Nội dung này cho biết người tham gia giao thông cần làm gì.",
    "Exception / permission": "Nội dung này mô tả trường hợp được phép hoặc ngoại lệ.",
    "Procedure": "Nội dung này mô tả các bước hoặc điều kiện thực hiện thủ tục.",
    "Definition / scope": "Nội dung này giải thích phạm vi hoặc khái niệm.",
    "General rule / review": "Nội dung này là quy định chung; đọc nguyên văn để nắm đầy đủ.",
}


class MainWindow(ttk.Frame):
    """Modular Tkinter UI frame delegating data and search operations to LibraryStore."""

    def __init__(self, master, library):
        super().__init__(master)
        self.master = master
        self.library = library
        self.reader_pages = []
        self.reader_path = None
        self.reader_page = 0
        self.reader_font_size = 11
        self.font_scale = 1.0
        self.reading_font_size = 10
        self.reading_text_widgets = []
        self.selected_structure_unit = None
        self.reading_size_label = None
        self.page_label = None
        self.reader_text = None
        self.search_entry = None
        self.simple_situation = None
        self.results = None
        self.search_doc_options = {}
        self.search_topic_options = {}
        self.search_combo_vars = {}
        self._search_role_map = {}
        self._result_highlight_query = ""
        self.pack_propagate(False)

        self._build_layout()
        self._bind_shortcuts()
        self._build_sidebar()
        self.show_dashboard()

    # ------------------------------------------------------------------
    # Window layout, scrolling, and navigation
    # ------------------------------------------------------------------

    def _build_layout(self):
        self.sidebar = tk.Frame(self, bg=NAVY, width=232)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.content_host = tk.Frame(self, bg=BG)
        self.content_host.pack(side="left", fill="both", expand=True)
        self.content_canvas = tk.Canvas(self.content_host, bg=BG, highlightthickness=0)
        self.content_scrollbar = ttk.Scrollbar(
            self.content_host, orient="vertical", command=self.content_canvas.yview
        )
        self.content_canvas.configure(yscrollcommand=self.content_scrollbar.set)
        self.content_scrollbar.pack(side="right", fill="y")
        self.content_canvas.pack(side="left", fill="both", expand=True)

        self.main = tk.Frame(self.content_canvas, bg=BG)
        self.content_window = self.content_canvas.create_window((0, 0), window=self.main, anchor="nw")
        self.main.bind("<Configure>", lambda e: self.content_canvas.configure(scrollregion=self.content_canvas.bbox("all")))
        self.content_canvas.bind("<Configure>", lambda e: self.content_canvas.itemconfigure(self.content_window, width=e.width))

    def _bind_shortcuts(self):
        self.master.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.master.bind_all("<Button-4>", self._on_mousewheel, add="+")
        self.master.bind_all("<Button-5>", self._on_mousewheel, add="+")
        self.master.bind_all("<Control-f>", lambda event: self.show_search())
        self.master.bind_all("<Control-plus>", lambda event: self._change_font_scale(1.1))
        self.master.bind_all("<Control-equal>", lambda event: self._change_font_scale(1.1))
        self.master.bind_all("<Control-minus>", lambda event: self._change_font_scale(0.9))

    def _change_font_scale(self, scale):
        self.font_scale = max(0.9, min(1.3, self.font_scale * scale))
        try:
            self.master.tk.call("tk", "scaling", 1.333333 * self.font_scale)
        except tk.TclError:
            pass
        messagebox.showinfo("Chế độ chữ", f"Kích thước giao diện: {int(self.font_scale * 100)}%.", parent=self)

    def _on_mousewheel(self, event):
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
            target = None
            while widget is not None:
                if isinstance(widget, tk.Canvas):
                    target = widget
                    break
                widget = getattr(widget, "master", None)
            if target is None:
                return
            direction = self._wheel_direction(event)
            if direction:
                target.yview_scroll(direction * 3, "units")
                return "break"
        except (tk.TclError, AttributeError):
            return

    @staticmethod
    def _wheel_direction(event):
        if getattr(event, "num", None) == 4:
            return -1
        if getattr(event, "num", None) == 5:
            return 1
        delta = getattr(event, "delta", 0)
        return (-1 if delta > 0 else 1) if delta else 0

    def _add_nav_button(self, icon, label, command, pady=2, btn_pady=13):
        tk.Button(
            self.sidebar,
            text=f"  {icon}    {label}",
            command=command,
            anchor="w",
            bg=NAVY,
            fg="#E6EDF7",
            activebackground=NAVY2,
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 10),
            padx=15,
            pady=btn_pady,
            cursor="hand2",
        ).pack(fill="x", padx=10, pady=pady)

    def _build_sidebar(self):
        tk.Label(self.sidebar, text="◈  TRAFFICLAW", bg=NAVY, fg="white", font=("Segoe UI", 17, "bold")).pack(
            anchor="w", padx=22, pady=(26, 2)
        )
        tk.Label(self.sidebar, text="TRA CỨU LUẬT DỄ HIỂU", bg=NAVY, fg="#AFC4E5", font=("Segoe UI", 8, "bold")).pack(
            anchor="w", padx=24, pady=(0, 30)
        )
        nav_items = [
            ("⌂", "Trang tra cứu", self.show_dashboard),
            ("▣", "Chủ đề thường gặp", self.show_wiki),
            ("⌕", "Tìm theo từ khóa", self.show_search),
            ("★", "Kết quả đã lưu", self.show_saved_results),
            ("▤", "Văn bản pháp luật", self.show_library),
            ("☷", "Cấu trúc Điều – Khoản – Điểm", self.show_structure),
        ]
        for icon, label, cmd in nav_items:
            self._add_nav_button(icon, label, cmd)

        tk.Frame(self.sidebar, bg="#385071", height=1).pack(fill="x", padx=18, pady=18)
        tk.Label(self.sidebar, text="TRỢ GIÚP", bg=NAVY, fg="#91A8C8", font=("Segoe UI", 8, "bold")).pack(
            anchor="w", padx=23, pady=(0, 8)
        )
        self._add_nav_button("?", "Hướng dẫn sử dụng", self.show_help, pady=0, btn_pady=12)
        tk.Frame(self.sidebar, bg=NAVY).pack(fill="both", expand=True)
        tk.Label(
            self.sidebar, text=f"TRAFFICLAW LIBRARY  •  v{APP_VERSION}", bg=NAVY, fg="#91A8C8", font=("Segoe UI", 8)
        ).pack(anchor="w", padx=20, pady=18)

    def clear(self):
        for widget in self.main.winfo_children():
            widget.destroy()

    def topbar(self, title, subtitle=""):
        bar = tk.Frame(self.main, bg=BG)
        bar.pack(fill="x", padx=30, pady=(24, 18))
        left = tk.Frame(bar, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=BG, fg=TEXT, font=("Segoe UI", 22, "bold")).pack(anchor="w")
        if subtitle:
            tk.Label(left, text=subtitle, bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 0))
        tk.Label(bar, text="●  THƯ VIỆN CỤC BỘ", bg=BG, fg="#27845C", font=("Segoe UI", 9, "bold")).pack(
            side="right", anchor="n", pady=8
        )

    def panel(self, parent=None):
        return tk.Frame(parent or self.main, bg="white", highlightbackground="#E4EAF2", highlightthickness=1)

    @staticmethod
    def _create_scrollable_frame(box, padx=12):
        canvas = tk.Canvas(box, bg="white", highlightthickness=0)
        scrollbar = ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="white")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=padx, pady=12)
        scrollbar.pack(side="right", fill="y")
        return inner

    # ------------------------------------------------------------------
    # Dashboard & Saved Results
    # ------------------------------------------------------------------

    def show_dashboard(self):
        self.clear()
        self.topbar("Tra cứu luật giao thông", "Đọc văn bản pháp luật, tìm nhanh quy định và xem đúng trang nguồn.")
        wrap = tk.Frame(self.main, bg=BG)
        wrap.pack(fill="both", expand=True, padx=30, pady=(0, 28))

        self._build_dashboard_hero(wrap)
        self._build_dashboard_stats(wrap)

        lower = tk.Frame(wrap, bg=BG)
        lower.pack(fill="both", expand=True)
        self._build_dashboard_topics(lower)
        self._build_dashboard_actions(lower)

    def _build_dashboard_hero(self, wrap):
        hero = tk.Frame(wrap, bg=NAVY2)
        hero.pack(fill="x", pady=(0, 18))
        tk.Label(
            hero, text="NHẬP TỪ KHÓA HOẶC CHỌN TÌNH HUỐNG THƯỜNG GẶP", bg=NAVY2, fg="#BBD2F4", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=25, pady=(20, 5))
        tk.Label(hero, text="Bạn đang muốn tra cứu hành vi nào?", bg=NAVY2, fg="white", font=("Segoe UI", 20, "bold")).pack(
            anchor="w", padx=25
        )

        searchrow = tk.Frame(hero, bg=NAVY2)
        searchrow.pack(fill="x", padx=25, pady=18)
        ent = ttk.Entry(searchrow, font=("Segoe UI", 11))
        ent.pack(side="left", fill="x", expand=True, ipady=4)
        placeholder = "Ví dụ: đi ngược chiều, nồng độ cồn, đội mũ bảo hiểm"
        ent.insert(0, placeholder)
        ent.bind("<FocusIn>", lambda e: ent.delete(0, "end") if ent.get().startswith("Ví dụ:") else None)
        ent.bind("<FocusOut>", lambda e: ent.insert(0, placeholder) if not ent.get() else None)
        submit = lambda e=None: self.run_search("" if ent.get().startswith("Ví dụ:") else ent.get())
        ttk.Button(searchrow, text="Tìm kiếm", command=submit).pack(side="left", padx=(10, 0))
        ent.bind("<Return>", submit)

        situations = tk.Frame(hero, bg=NAVY2)
        situations.pack(fill="x", padx=25, pady=(0, 18))
        tk.Label(situations, text="Tình huống thường gặp:", bg=NAVY2, fg="#BBD2F4", font=("Segoe UI", 9, "bold")).pack(
            anchor="w", pady=(0, 7)
        )
        quick = tk.Frame(situations, bg=NAVY2)
        quick.pack(fill="x")
        for index, scenario in enumerate(SCENARIOS[:6]):
            tk.Button(
                quick,
                text=scenario["label"],
                anchor="w",
                command=lambda item=scenario: self.run_situation(item),
                bg="#294A73",
                fg="white",
                activebackground="#365D8A",
                relief="flat",
                bd=0,
                font=("Segoe UI", 9),
                padx=10,
                pady=7,
                cursor="hand2",
            ).grid(row=index // 3, column=index % 3, sticky="ew", padx=(0, 7), pady=(0, 7))
        for column in range(3):
            quick.columnconfigure(column, weight=1)

    def _build_dashboard_stats(self, wrap):
        counts = self.library.counts()
        stats = tk.Frame(wrap, bg=BG)
        stats.pack(fill="x", pady=(0, 20))
        items = [
            ("Văn bản pháp luật", "documents", "Văn bản đã nạp"),
            ("Trang nội dung", "pages", "Tổng số trang văn bản"),
            ("Đơn vị pháp lý", "units", "Điều, khoản, điểm đã nhận diện"),
            ("Chủ đề", "topics", "Chủ đề tra cứu"),
        ]
        for label, key, sub in items:
            card = self.panel(stats)
            card.pack(side="left", fill="both", expand=True, padx=(0, 12))
            tk.Label(card, text=label, bg="white", fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=17, pady=(14, 2))
            tk.Label(card, text=str(counts[key]), bg="white", fg=TEXT, font=("Segoe UI", 23, "bold")).pack(anchor="w", padx=17)
            tk.Label(card, text=sub, bg="white", fg="#9AA7B8", font=("Segoe UI", 8)).pack(anchor="w", padx=17, pady=(0, 13))

    def _build_dashboard_topics(self, parent):
        left = self.panel(parent)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        tk.Label(left, text="Tra cứu theo chủ đề", bg="white", fg=TEXT, font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=18, pady=(16, 10)
        )
        grid = tk.Frame(left, bg="white")
        grid.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        for i, topic in enumerate(self.library.topics()[:6]):
            tk.Button(
                grid,
                text=f"{self.topic_vi(topic['name'])}   ›",
                anchor="w",
                command=lambda tid=topic["id"], name=topic["name"]: self.show_topic(tid, name),
                bg="#F5F8FD",
                fg="#28466E",
                activebackground="#E8F0FC",
                relief="flat",
                bd=0,
                font=("Segoe UI", 10),
                padx=12,
                pady=11,
                cursor="hand2",
            ).grid(row=i // 2, column=i % 2, sticky="ew", padx=5, pady=5)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _build_dashboard_actions(self, parent):
        right = self.panel(parent)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="Đọc và nạp văn bản", bg="white", fg=TEXT, font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=18, pady=(16, 8)
        )
        tk.Label(
            right,
            text="Thêm tệp văn bản (.txt) vào thư viện hoặc mở ngay văn bản hiện có để đọc từng trang.",
            bg="white",
            fg=MUTED,
            wraplength=330,
            justify="left",
            font=("Segoe UI", 10),
        ).pack(anchor="w", padx=18, pady=5)
        btn_row = tk.Frame(right, bg="white")
        btn_row.pack(anchor="w", padx=18, pady=12)
        ttk.Button(btn_row, text="＋  Nhập văn bản (.txt)", command=self.import_document).pack(side="left")
        ttk.Button(btn_row, text="Mở danh sách văn bản", command=self.show_library).pack(side="left", padx=(8, 0))

        tk.Label(right, text="Tra cứu gần đây", bg="white", fg=TEXT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", padx=18, pady=(8, 4)
        )
        recent = self.library.recent_searches(4)
        if not recent:
            tk.Label(right, text="Chưa có tra cứu gần đây.", bg="white", fg=MUTED, font=("Segoe UI", 9)).pack(
                anchor="w", padx=18, pady=(0, 10)
            )
            return
        for item in recent:
            ttk.Button(right, text=item["query"], command=lambda query=item["query"]: self.run_search(query)).pack(
                anchor="w", fill="x", padx=18, pady=2
            )

    def show_saved_results(self):
        self.clear()
        self.topbar("Kết quả đã lưu", "Các trích dẫn và điều khoản bạn đã lưu để xem lại.")
        toolbar = tk.Frame(self.main, bg=BG)
        toolbar.pack(fill="x", padx=30, pady=(0, 10))
        ttk.Button(toolbar, text="Làm mới", command=self.show_saved_results).pack(side="left")

        box = self.panel()
        box.pack(fill="both", expand=True, padx=30, pady=(0, 25))
        rows = self.library.saved_search_results()
        if not rows:
            tk.Label(box, text="Chưa có kết quả nào được lưu.", bg="white", fg=MUTED, font=("Segoe UI", 11)).pack(
                anchor="w", padx=20, pady=25
            )
            return
        inner = self._create_scrollable_frame(box, padx=12)
        for item in rows:
            self._render_saved_result_card(inner, item)

    def _render_saved_result_card(self, parent, item):
        card = tk.Frame(parent, bg="#F7F9FC", highlightbackground="#E7EDF5", highlightthickness=1)
        card.pack(fill="x", pady=6, padx=5)
        tk.Label(
            card, text=item["citation"], bg="#F7F9FC", fg=BLUE, font=("Segoe UI", 10, "bold"), wraplength=850, justify="left"
        ).pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(
            card, text=item["excerpt"] or "", bg="#F7F9FC", fg="#536277", wraplength=850, justify="left", font=("Segoe UI", 9)
        ).pack(anchor="w", padx=14, pady=(0, 8))
        bottom = tk.Frame(card, bg="#F7F9FC")
        bottom.pack(fill="x", padx=14, pady=(0, 12))

        def copy_item(text=item["citation"] + "\n" + (item["excerpt"] or "")):
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("Đã sao chép", "Đã sao chép kết quả và trích dẫn.", parent=self)

        def remove_item(saved_id=item["id"]):
            self.library.remove_saved_search_result(saved_id)
            self.show_saved_results()

        ttk.Button(bottom, text="Sao chép", command=copy_item).pack(side="right", padx=(8, 0))
        ttk.Button(
            bottom,
            text="Xem trang",
            command=lambda p=item["source_path"], pg=item["page_number"], t=item["title"], did=item["document_id"]: self.open_reader(
                p, t, pg, document_id=did
            ),
        ).pack(side="right", padx=(8, 0))
        ttk.Button(bottom, text="Xóa", command=remove_item).pack(side="right")

    # ------------------------------------------------------------------
    # Document Library & Import
    # ------------------------------------------------------------------

    def show_library(self):
        self.clear()
        self.topbar("Thư viện văn bản", "Quản lý và mở đọc các văn bản pháp luật dạng văn bản (.txt).")
        toolbar = tk.Frame(self.main, bg=BG)
        toolbar.pack(fill="x", padx=30, pady=(0, 6))
        ttk.Button(toolbar, text="＋  Nhập văn bản (.txt)", command=self.import_document).pack(side="left")
        ttk.Button(toolbar, text="⟳  Quét thư mục data/documents", command=self.sync_library_folder).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(toolbar, text="Làm mới", command=self.show_library).pack(side="left", padx=8)

        tk.Label(
            self.main,
            text="Chương trình chạy bằng Python chuẩn (không cần cài thư viện ngoài hay database). Nhấp đúp vào văn bản để đọc theo từng trang.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=30, pady=(0, 10))

        box = self.panel()
        box.pack(fill="both", expand=True, padx=30, pady=(0, 25))
        docs = self.library.documents()
        tree = self._build_library_table(box, docs)

        ttk.Button(toolbar, text="−  Gỡ khỏi thư viện", command=lambda: self._remove_selected_document(tree, docs)).pack(
            side="left", padx=8
        )
        ttk.Button(toolbar, text="Đọc văn bản", command=lambda: self._open_selected_document(tree, docs)).pack(side="left")
        tree.bind("<Double-1>", lambda e: self._open_selected_document(tree, docs))
        tk.Label(
            box,
            text="Nhấp đúp để đọc văn bản theo từng trang. Gỡ khỏi thư viện không xóa tệp nguồn trên máy.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=15, pady=(0, 10))

    @staticmethod
    def _build_library_table(box, docs):
        cols = ("title", "number", "pages", "effective", "imported")
        tree = ttk.Treeview(box, columns=cols, show="headings")
        for col, label, width in [
            ("title", "Tên văn bản", 340),
            ("number", "Số hiệu", 145),
            ("pages", "Trang", 65),
            ("effective", "Hiệu lực", 120),
            ("imported", "Ngày nhập", 135),
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True, padx=12, pady=12)
        for doc in docs:
            tree.insert(
                "",
                "end",
                iid=str(doc["id"]),
                values=(doc["title"], doc["document_number"], doc["page_count"], doc["effective_date"], doc["imported_at"]),
            )
        return tree

    def _remove_selected_document(self, tree, docs):
        selection = tree.selection()
        if not selection:
            messagebox.showwarning("Chưa chọn văn bản", "Hãy chọn một văn bản cần gỡ khỏi thư viện.", parent=self)
            return
        did = int(selection[0])
        doc = next((item for item in docs if item["id"] == did), None)
        if not doc:
            return
        doc_rec = DocumentRecord.from_row(doc)
        confirmed = messagebox.askyesno(
            "Gỡ văn bản khỏi thư viện",
            f"Bạn muốn gỡ “{doc_rec.title}” khỏi thư viện?\n\nThao tác này chỉ xóa dữ liệu trong thư viện, KHÔNG xóa tệp .txt trên máy.",
            parent=self,
        )
        if confirmed and self.library.delete_document(did):
            self.show_library()

    def _open_selected_document(self, tree, docs):
        selection = tree.selection()
        if not selection:
            return
        did = int(selection[0])
        doc = next((item for item in docs if item["id"] == did), None)
        if doc:
            self.open_reader(doc["source_path"], doc["title"], 1, document_id=doc["id"])

    def sync_library_folder(self):
        try:
            added = self.library.sync_documents_folder(DOCS_DIR)
            msg = f"Đã nạp thêm {added} văn bản mới từ:\n{DOCS_DIR}" if added else f"Tất cả tệp .txt đã có trong thư viện:\n{DOCS_DIR}"
            messagebox.showinfo("Đồng bộ thư mục", msg, parent=self)
            self.show_library()
        except Exception as exc:
            logging.exception("Folder sync failed")
            messagebox.showerror("Không thể đồng bộ thư mục", str(exc), parent=self)

    def import_document(self):
        path = filedialog.askopenfilename(
            title="Chọn tệp văn bản (.txt)",
            filetypes=[("Tệp văn bản (.txt)", "*.txt"), ("Tất cả tệp", "*.*")],
        )
        if not path:
            return
        try:
            existing = self.library.find_document_by_path(path)
            if existing and not messagebox.askyesno(
                "Văn bản đã có trong thư viện",
                f"Tệp này đã được nhập với tên '{existing['title']}'.\nBạn có muốn nhập thêm một bản ghi mới không?",
                parent=self,
            ):
                return
            result = self.library.import_text_file(path)
            report = result["report"]
            note = "\nKhông nhận diện được cấu trúc Điều/Khoản/Điểm; nội dung vẫn tìm được theo cấp trang." if result["units"] == 0 else ""
            messagebox.showinfo(
                "Nhập văn bản thành công",
                f"Đã đọc {result['pages']} trang và nhận diện {result['units']} đơn vị pháp lý "
                f"({report['articles']} điều, {report['clauses']} khoản, {report['points']} điểm).{note}",
                parent=self,
            )
            self.show_library()
        except Exception as exc:
            logging.exception("Document import failed")
            messagebox.showerror("Không thể nhập văn bản", str(exc), parent=self)

    # ------------------------------------------------------------------
    # Topics
    # ------------------------------------------------------------------

    def show_wiki(self):
        self.clear()
        self.topbar("Chủ đề thường gặp", "Chọn một chủ đề để xem nhanh các điều khoản liên quan.")
        wrap = tk.Frame(self.main, bg=BG)
        wrap.pack(fill="both", expand=True, padx=30, pady=(0, 25))
        searchbar = tk.Frame(wrap, bg=BG)
        searchbar.pack(fill="x", pady=(0, 14))
        ent = ttk.Entry(searchbar)
        ent.pack(side="left", fill="x", expand=True)
        ent.insert(0, "Nhập tên chủ đề...")
        ent.bind("<FocusIn>", lambda e: ent.delete(0, "end") if ent.get() == "Nhập tên chủ đề..." else None)
        holder = tk.Frame(wrap, bg=BG)
        ttk.Button(searchbar, text="Tìm", command=lambda: self.filter_topics(ent.get(), holder)).pack(side="left", padx=8)
        holder.pack(fill="both", expand=True)
        self.populate_topics(holder, self.library.topics())
        ent.bind("<Return>", lambda e: self.filter_topics(ent.get(), holder))

    def filter_topics(self, query, holder):
        for widget in holder.winfo_children():
            widget.destroy()
        q = query.strip().lower()
        topics = self.library.topics()
        if q and q != "nhập tên chủ đề...":
            topics = [t for t in topics if q in self.topic_vi(t["name"]).lower() or q in t["name"].lower()]
        self.populate_topics(holder, topics)

    def populate_topics(self, holder, topics):
        if not topics:
            tk.Label(holder, text="Không tìm thấy chủ đề phù hợp.", bg=BG, fg=MUTED).pack(pady=30)
            return
        for topic in topics:
            card = self.panel(holder)
            card.pack(fill="x", pady=5)
            top = tk.Frame(card, bg="white")
            top.pack(fill="x", padx=16, pady=13)
            tk.Label(top, text="◈", bg="white", fg=BLUE, font=("Segoe UI", 17)).pack(side="left", padx=(0, 12))
            mid = tk.Frame(top, bg="white")
            mid.pack(side="left", fill="x", expand=True)
            tk.Label(mid, text=self.topic_vi(topic["name"]), bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(mid, text=self.topic_description_vi(topic["name"]), bg="white", fg=MUTED, font=("Segoe UI", 9)).pack(
                anchor="w", pady=(3, 0)
            )
            tk.Label(top, text=f"{topic['unit_count']} nội dung liên quan", bg="white", fg=MUTED, font=("Segoe UI", 9)).pack(
                side="right", padx=12
            )
            ttk.Button(top, text="Mở chủ đề  →", command=lambda tid=topic["id"], n=topic["name"]: self.show_topic(tid, n)).pack(
                side="right"
            )

    def show_topic(self, topic_id, name):
        self.clear()
        self.topbar(self.topic_vi(name), "Các nội dung pháp luật liên quan đến chủ đề này.")
        ttk.Button(self.main, text="←  Quay lại danh sách chủ đề", command=self.show_wiki).pack(anchor="w", padx=30, pady=(0, 12))

        intro = self.panel()
        intro.pack(fill="x", padx=30, pady=(0, 10))
        tk.Label(intro, text="Mô tả chủ đề", bg="white", fg=BLUE, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(12, 3))
        tk.Label(intro, text=self.topic_description_vi(name), bg="white", fg=TEXT, font=("Segoe UI", 11), wraplength=900, justify="left").pack(
            anchor="w", padx=16, pady=(0, 12)
        )

        rows = self.library.topic_units(topic_id)
        box = self.panel()
        box.pack(fill="both", expand=True, padx=30, pady=(0, 25))
        if not rows:
            tk.Label(box, text="Chưa có nội dung nào thuộc chủ đề này.", bg="white", fg=MUTED, font=("Segoe UI", 11)).pack(
                anchor="w", padx=20, pady=25
            )
            return
        inner = self._create_scrollable_frame(box, padx=15)
        for unit in rows:
            self._render_topic_unit_card(inner, unit)

    def _render_topic_unit_card(self, parent, unit):
        card = tk.Frame(parent, bg="#F7F9FC", highlightbackground="#E7EDF5", highlightthickness=1)
        card.pack(fill="x", pady=6, padx=5)
        ref = self._format_unit_location(unit) or unit["heading"] or "Trích đoạn văn bản"
        tk.Label(card, text=ref, bg="#F7F9FC", fg=BLUE, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(12, 3))
        excerpt = unit["content"][:700] + ("…" if len(unit["content"]) > 700 else "")
        tk.Label(card, text=excerpt, bg="#F7F9FC", fg="#34445B", justify="left", wraplength=850, font=("Segoe UI", 9)).pack(
            anchor="w", padx=14, pady=4
        )
        role = unit.get("legal_role") or "General rule / review"
        tk.Label(
            card,
            text=f"Phân loại: {self.role_vi(role)} — {self.role_plain_vi(role)}",
            bg="#EDF4FF",
            fg="#315A91",
            justify="left",
            wraplength=850,
            font=("Segoe UI", 8),
        ).pack(anchor="w", padx=14, pady=(2, 5))

        bottom = tk.Frame(card, bg="#F7F9FC")
        bottom.pack(fill="x", padx=14, pady=(4, 12))
        page_span = f"–{unit['end_page']}" if unit.get("end_page") and unit["end_page"] != unit["start_page"] else ""
        tk.Label(
            bottom,
            text=f"{unit['title']}  ·  {unit['document_number'] or 'Chưa có số hiệu'}  ·  Trang {unit['start_page']}{page_span}",
            bg="#F7F9FC",
            fg=MUTED,
            font=("Segoe UI", 8),
        ).pack(side="left")
        ttk.Button(
            bottom,
            text="Xem trang",
            command=lambda p=unit["source_path"], pg=unit["start_page"], t=unit["title"], did=unit["document_id"]: self.open_reader(
                p, t, pg, document_id=did
            ),
        ).pack(side="right")

    @staticmethod
    def _format_unit_location(row):
        return " · ".join(
            value
            for value in [
                str(row.get("article") or ""),
                ("Khoản " + str(row["clause"])) if row.get("clause") else "",
                ("Điểm " + str(row["point"])) if row.get("point") else "",
            ]
            if value
        )

    @staticmethod
    def topic_vi(name):
        return TOPIC_LABELS_VI.get(name, name)

    @staticmethod
    def topic_description_vi(name):
        return TOPIC_DESCRIPTIONS_VI.get(name, "Các quy định pháp luật liên quan đến chủ đề này.")

    @staticmethod
    def role_vi(role):
        return ROLE_LABELS_VI.get(role, "Quy định chung")

    @staticmethod
    def role_plain_vi(role):
        return ROLE_DESCRIPTIONS_VI.get(role, "Đọc nguyên văn để nắm đầy đủ quy định.")

    @classmethod
    def build_citation(cls, row):
        location = cls._format_unit_location(row)
        title = str(row.get("title") or "Văn bản pháp luật")
        number = str(row.get("document_number") or "Chưa có số hiệu")
        page = str(row.get("page_number") or "")
        citation = f"{title} ({number})"
        if location:
            citation += f", {location}"
        if page:
            citation += f", trang {page}"
        return citation

    # ------------------------------------------------------------------
    # Structure Explorer
    # ------------------------------------------------------------------

    def show_structure(self):
        self.clear()
        self.topbar("Cấu trúc văn bản", "Duyệt và đọc văn bản theo thứ bậc Chương → Điều → Khoản → Điểm.")
        docs = self.library.documents()
        if not docs:
            tk.Label(self.main, text="Thư viện chưa có văn bản. Hãy nhập tệp .txt để bắt đầu.", bg=BG, fg=MUTED, font=("Segoe UI", 11)).pack(
                anchor="w", padx=30, pady=25
            )
            return

        toolbar = tk.Frame(self.main, bg=BG)
        toolbar.pack(fill="x", padx=30, pady=(0, 12))
        tk.Label(toolbar, text="Chọn văn bản:", bg=BG, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 8))
        labels = [f"{d['title']}  ({d['document_number'] or 'Chưa có số hiệu'})" for d in docs]
        selected = tk.StringVar(value=labels[0])
        combo = ttk.Combobox(toolbar, textvariable=selected, values=labels, state="readonly", width=65)
        combo.pack(side="left", fill="x", expand=True)

        body = tk.Frame(self.main, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        tree, detail = self._build_structure_panes(body)
        current = {"units": [], "lookup": {}}

        def reload_tree(event=None):
            did = docs[labels.index(selected.get())]["id"]
            units = self.library.document_units(did)
            current["units"] = units
            current["lookup"] = {u["id"]: u for u in units}
            self._populate_structure_tree(tree, detail, units)

        def on_select(event=None):
            selection = tree.selection()
            if not selection or not selection[0].startswith("u"):
                return
            unit = current["lookup"].get(int(selection[0][1:]))
            if not unit:
                return
            self._set_text_widget(detail, self._format_structure_detail(unit, current["units"]))
            self.selected_structure_unit = unit

        def open_source(event=None):
            unit = self.selected_structure_unit
            if unit:
                self.open_reader(unit["source_path"], unit["title"], unit["start_page"], document_id=unit["document_id"])

        tree.bind("<<TreeviewSelect>>", on_select)
        tree.bind("<Double-1>", open_source)
        ttk.Button(detail.master, text="Mở vị trí trang", command=open_source).pack(anchor="e", padx=12, pady=(0, 10))
        combo.bind("<<ComboboxSelected>>", reload_tree)
        reload_tree()

    def _build_structure_panes(self, body):
        left = self.panel(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = self.panel(body)
        right.pack(side="left", fill="both", expand=True)

        tk.Label(left, text="Mục lục pháp lý", bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=10)
        tree = ttk.Treeview(left, columns=("pages",), show="tree headings", selectmode="browse")
        tree.heading("#0", text="Cấu trúc")
        tree.heading("pages", text="Trang")
        tree.column("#0", width=430, anchor="w")
        tree.column("pages", width=65, anchor="center")
        tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        tk.Label(right, text="Nội dung và ngữ cảnh", bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=10)
        detail = tk.Text(right, wrap="word", font=("Segoe UI", 10), relief="flat", padx=12, pady=8, bg="white", fg="#34445B")
        detail.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._set_text_widget(detail, "Chọn một Điều, Khoản hoặc Điểm trong mục lục để xem nội dung.")
        return tree, detail

    @staticmethod
    def _set_text_widget(widget, content):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def _populate_structure_tree(self, tree, detail, units):
        for item in tree.get_children():
            tree.delete(item)
        chapters, articles, clauses = {}, {}, {}
        for u in units:
            kind, page_text = u["unit_type"], str(u["start_page"] or "")
            if kind == "article":
                ch_key = u["chapter"] or "Văn bản"
                if ch_key not in chapters:
                    chapters[ch_key] = tree.insert("", "end", text=ch_key, values=("",), open=True)
                title = f"{u['article']} — {u['heading']}".strip(" —")
                articles[u["article"]] = tree.insert(chapters[ch_key], "end", iid=f"u{u['id']}", text=title, values=(page_text,), open=True)
            elif kind == "clause" and u["article"] in articles:
                clauses[(u["article"], u["clause"])] = tree.insert(
                    articles[u["article"]], "end", iid=f"u{u['id']}", text=f"Khoản {u['clause']}", values=(page_text,)
                )
            elif kind == "point":
                parent = clauses.get((u["article"], u["clause"])) or articles.get(u["article"])
                if parent:
                    tree.insert(parent, "end", iid=f"u{u['id']}", text=f"Điểm {u['point']}", values=(page_text,))
        if not units:
            self._set_text_widget(detail, "Không nhận diện được cấu trúc Điều/Khoản/Điểm trong văn bản này. Bạn vẫn có thể đọc theo trang.")

    @classmethod
    def _format_structure_detail(cls, unit, siblings):
        unit_rec = LegalUnitRecord.from_row(unit)
        context = []
        if unit_rec.unit_type in ("clause", "point"):
            art = next((x for x in siblings if x["unit_type"] == "article" and x["article"] == unit_rec.article), None)
            if art:
                context.append((f"Ngữ cảnh — {art['article']} {art['heading']}".strip(), art["content"]))
        if unit_rec.unit_type == "point":
            cl = next(
                (x for x in siblings if x["unit_type"] == "clause" and x["article"] == unit_rec.article and x["clause"] == unit_rec.clause),
                None,
            )
            if cl:
                context.append((f"Ngữ cảnh — Khoản {unit_rec.clause}", cl["content"]))

        heading = cls._format_unit_location(unit)
        blocks = [f"{t}\n{txt}" for t, txt in context] + [f"NỘI DUNG ĐƯỢC CHỌN — {heading}\n{unit_rec.content}"]
        page_span = f"–{unit['end_page']}" if unit.get("end_page") and unit["end_page"] != unit["start_page"] else ""
        blocks.append(f"Nguồn: {unit['title']} ({unit['document_number'] or 'Chưa có số hiệu'})\nTrang: {unit['start_page']}{page_span}")
        return "\n\n".join(blocks)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def show_search(self, initial_query=""):
        self.clear()
        self.topbar("Tìm theo từ khóa", "Nhập từ khóa hoặc trích dẫn (ví dụ: Điều 11 khoản 4 điểm c) để tìm nhanh trong văn bản.")
        wrap = tk.Frame(self.main, bg=BG)
        wrap.pack(fill="x", padx=30, pady=(0, 12))
        self._build_query_box(wrap, initial_query)
        self._build_filter_panel(wrap)
        self.results = tk.Frame(self.main, bg=BG)
        self.results.pack(fill="both", expand=True, padx=30, pady=(5, 25))
        tk.Label(self.results, text="Nhập từ khóa hoặc chọn bộ lọc để bắt đầu tra cứu.", bg=BG, fg=MUTED).pack(anchor="w", pady=15)

    def run_search(self, query):
        self.show_search(query)
        self.perform_search()

    def run_situation(self, scenario):
        self.show_search(scenario["search_query"])
        self.perform_search()

    def _build_query_box(self, wrap, initial_query):
        query_panel = self.panel(wrap)
        query_panel.pack(fill="x", pady=(0, 10))
        tk.Label(query_panel, text="Nội dung cần tìm", bg="white", fg=TEXT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", padx=15, pady=(13, 5)
        )
        row = tk.Frame(query_panel, bg="white")
        row.pack(fill="x", padx=15, pady=(0, 12))
        self.search_entry = ttk.Entry(row, font=("Segoe UI", 11))
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=3)
        if initial_query:
            self.search_entry.insert(0, initial_query)
        ttk.Button(row, text="Tra cứu", command=self.perform_search).pack(side="left", padx=(8, 0))
        self.search_entry.bind("<Return>", lambda e: self.perform_search())
        self.simple_situation = tk.Frame(query_panel, bg="#EDF4FF")

    def _build_filter_panel(self, wrap):
        advanced = tk.Frame(wrap, bg=BG)
        advanced.pack(fill="x")
        toggle_btn = ttk.Button(advanced, text="Tùy chọn lọc  ▾")
        toggle_btn.pack(anchor="w", pady=(0, 8))
        filters = self.panel(advanced)

        def toggle_filters():
            if filters.winfo_manager():
                filters.pack_forget()
                toggle_btn.config(text="Tùy chọn lọc  ▾")
            else:
                filters.pack(fill="x")
                toggle_btn.config(text="Ẩn tùy chọn lọc  ▴")

        toggle_btn.config(command=toggle_filters)
        tk.Label(filters, text="Bộ lọc", bg="white", fg=TEXT, font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, sticky="w", padx=15, pady=(12, 7)
        )
        self._populate_filter_combos(filters)
        option_row = tk.Frame(filters, bg="white")
        option_row.grid(row=5, column=0, columnspan=3, sticky="ew", padx=15, pady=(0, 12))
        ttk.Button(option_row, text="Xóa bộ lọc", command=self.reset_search_filters).pack(side="right")

    def _populate_filter_combos(self, filters):
        self.search_doc_options = {"Tất cả văn bản": None}
        for d in self.library.documents():
            base = f"{d['title']} · {d['document_number'] or 'Chưa có số hiệu'}"
            label, copy_no = base, 2
            while label in self.search_doc_options:
                label = f"{base} · bản {copy_no}"
                copy_no += 1
            self.search_doc_options[label] = d["id"]

        self.search_topic_options = {"Tất cả chủ đề": None}
        for topic in self.library.topics():
            self.search_topic_options[self.topic_vi(topic["name"])] = topic["id"]

        self._search_role_map = {v: k for k, v in ROLE_LABELS_VI.items()}
        filter_defs = [
            ("Văn bản", list(self.search_doc_options)),
            ("Chủ đề", list(self.search_topic_options)),
            ("Loại đơn vị", ["Tất cả", "Điều", "Khoản", "Điểm"]),
            ("Vai trò pháp lý", ["Tất cả"] + list(self._search_role_map)),
            ("Cách khớp", ["Tất cả từ", "Bất kỳ từ nào", "Cụm từ chính xác"]),
        ]
        self.search_combo_vars = {}
        for idx, (label, values) in enumerate(filter_defs):
            r, c = 1 + (idx // 3) * 2, idx % 3
            tk.Label(filters, text=label, bg="white", fg=MUTED, font=("Segoe UI", 8)).grid(
                row=r, column=c, sticky="w", padx=15, pady=(4, 3)
            )
            var = tk.StringVar(value=values[0])
            ttk.Combobox(
                filters, textvariable=var, values=values, state="readonly", width=32 if label in ("Văn bản", "Chủ đề") else 23
            ).grid(row=r + 1, column=c, sticky="ew", padx=15, pady=(0, 10))
            self.search_combo_vars[label] = var
        for c in range(3):
            filters.grid_columnconfigure(c, weight=1)

    def reset_search_filters(self):
        defaults = {
            "Văn bản": "Tất cả văn bản",
            "Chủ đề": "Tất cả chủ đề",
            "Loại đơn vị": "Tất cả",
            "Vai trò pháp lý": "Tất cả",
            "Cách khớp": "Tất cả từ",
        }
        for key, value in defaults.items():
            self.search_combo_vars[key].set(value)
        self.search_entry.delete(0, "end")
        for widget in self.results.winfo_children():
            widget.destroy()
        tk.Label(self.results, text="Bộ lọc đã được xóa. Nhập từ khóa hoặc chọn điều kiện mới.", bg=BG, fg=MUTED).pack(
            anchor="w", pady=15
        )

    def _adjust_reading_font(self, delta):
        self.reading_font_size = max(9, min(16, self.reading_font_size + delta))
        for reading in self.reading_text_widgets:
            widget = reading["widget"]
            widget.configure(font=("Segoe UI", self.reading_font_size))
            if not reading["expanded"]:
                height = round(reading["preview_height"] * self.reading_font_size / 10)
                widget.configure(height=max(reading["preview_height"], min(18, height)))
        if self.reading_size_label:
            self.reading_size_label.config(text=f"{self.reading_font_size} pt")

    def _highlight_reading_terms(self, widget):
        terms = sorted(
            {term for term in re.findall(r"\w+", self._result_highlight_query, flags=re.UNICODE) if len(term) > 1},
            key=len,
            reverse=True,
        )[:8]
        widget.tag_configure("search_match", background="#FFE39A", foreground="#172B4D")
        for term in terms:
            start = "1.0"
            while True:
                match = widget.search(term, start, stopindex="end-1c", nocase=True)
                if not match:
                    break
                end = f"{match}+{len(term)}c"
                widget.tag_add("search_match", match, end)
                start = end

    def _resolve_search_scenario(self, original_query):
        scenario = resolve_simple_query(original_query)
        if not scenario:
            if self.simple_situation:
                self.simple_situation.pack_forget()
            return original_query

        if self.simple_situation:
            for child in self.simple_situation.winfo_children():
                child.destroy()
            tk.Label(
                self.simple_situation,
                text=f"Tình huống gợi ý: {scenario['label']} — {scenario['summary']}",
                bg="#EDF4FF",
                fg="#315A91",
                font=("Segoe UI", 9),
                wraplength=900,
                justify="left",
            ).pack(anchor="w", padx=12, pady=8)
            self.simple_situation.pack(fill="x", padx=15, pady=(0, 12))

        topic_label = self.topic_vi(scenario["topic"])
        if topic_label in self.search_topic_options:
            self.search_combo_vars["Chủ đề"].set(topic_label)
        return scenario["search_query"]

    def _collect_search_filters(self):
        return {
            "document_id": self.search_doc_options.get(self.search_combo_vars["Văn bản"].get()),
            "topic_id": self.search_topic_options.get(self.search_combo_vars["Chủ đề"].get()),
            "unit_type": {"Điều": "article", "Khoản": "clause", "Điểm": "point"}.get(self.search_combo_vars["Loại đơn vị"].get()),
            "legal_role": self._search_role_map.get(self.search_combo_vars["Vai trò pháp lý"].get()),
            "match_mode": {"Tất cả từ": "all", "Bất kỳ từ nào": "any", "Cụm từ chính xác": "phrase"}[
                self.search_combo_vars["Cách khớp"].get()
            ],
        }

    def perform_search(self):
        original_query = self.search_entry.get().strip()
        query = self._resolve_search_scenario(original_query)
        filters = self._collect_search_filters()
        has_filter = any((filters["document_id"], filters["topic_id"], filters["unit_type"], filters["legal_role"]))

        for widget in self.results.winfo_children():
            widget.destroy()
        self.reading_text_widgets = []
        self._result_highlight_query = f"{original_query} {query}".strip()

        if not query and not has_filter:
            tk.Label(self.results, text="Hãy nhập từ khóa hoặc chọn ít nhất một bộ lọc.", bg=BG, fg=MUTED).pack(
                anchor="w", pady=15
            )
            return

        rows = self.library.search_advanced(query=query, limit=100, **filters)
        if query:
            self.library.add_search_history(query, filters["match_mode"])

        tk.Label(
            self.results,
            text=f"Tìm thấy {len(rows)} kết quả" + (" · giới hạn 100 kết quả" if len(rows) >= 100 else ""),
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        if not rows:
            self._render_empty_search_state()
            return
        self._render_reading_controls()
        for row in rows:
            self._render_search_result_card(row)

    def _render_empty_search_state(self):
        empty = tk.Frame(self.results, bg="#FFF8E8", highlightbackground="#ECDDAF", highlightthickness=1)
        empty.pack(fill="x", pady=10)
        tk.Label(empty, text="Chưa tìm thấy nội dung phù hợp", bg="#FFF8E8", fg="#805A16", font=("Segoe UI", 11, "bold")).pack(
            anchor="w", padx=16, pady=(14, 4)
        )
        tk.Label(
            empty,
            text="Hãy thử dùng cụm từ ngắn hơn, tìm theo chủ đề thường gặp hoặc bỏ bớt bộ lọc.",
            bg="#FFF8E8",
            fg="#805A16",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=16, pady=(0, 4))
        ttk.Button(empty, text="Mở chủ đề thường gặp", command=self.show_wiki).pack(anchor="w", padx=16, pady=(4, 14))

    def _render_reading_controls(self):
        controls = tk.Frame(self.results, bg=BG)
        controls.pack(fill="x", pady=(0, 8))
        tk.Label(controls, text="Cỡ chữ nội dung", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))
        ttk.Button(controls, text="A−", width=4, command=lambda: self._adjust_reading_font(-1)).pack(side="left")
        self.reading_size_label = tk.Label(
            controls, text=f"{self.reading_font_size} pt", bg=BG, fg=TEXT, width=6, font=("Segoe UI", 9)
        )
        self.reading_size_label.pack(side="left")
        ttk.Button(controls, text="A+", width=4, command=lambda: self._adjust_reading_font(1)).pack(side="left")

    def _render_search_result_card(self, row):
        card = self.panel(self.results)
        card.pack(fill="x", pady=5)
        location = self._format_unit_location(row) or (
            "Kết quả theo trang" if row["entity_type"] == "page" else "Đơn vị pháp lý"
        )
        tk.Label(card, text=location, bg="white", fg=BLUE, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(11, 2))
        tk.Label(card, text=row["title"], bg="white", fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14)

        page_text = f"Trang {row['page_number']}" + (
            f"–{row['end_page']}" if row["end_page"] and row["end_page"] != row["page_number"] else ""
        )
        metadata = f"{row['document_number'] or 'Chưa có số hiệu'}  ·  {page_text}"
        if row.get("effective_date"):
            metadata += f"  ·  Hiệu lực từ {row['effective_date']}"
        if row["legal_role"]:
            metadata += "  ·  " + self.role_vi(row["legal_role"])
        tk.Label(card, text=metadata, bg="white", fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=14, pady=(2, 0))

        if row["legal_role"]:
            tk.Label(
                card,
                text="Cách hiểu ngắn gọn: " + self.role_plain_vi(row["legal_role"]),
                bg="#EDF4FF",
                fg="#315A91",
                wraplength=930,
                justify="left",
                font=("Segoe UI", 8),
            ).pack(anchor="w", padx=14, pady=(6, 0))

        source_text = (row.get("content") or "") if row["entity_type"] == "unit" else (row.get("excerpt") or row.get("content") or "")
        self._render_result_text_box(card, source_text)
        self._render_result_card_footer(card, row)

    def _render_result_text_box(self, card, source_text):
        preview_limit = 800
        box = tk.Frame(card, bg="#F5F8FC", highlightbackground="#DCE5F0", highlightthickness=1)
        box.pack(fill="x", padx=14, pady=(9, 0))
        tk.Label(box, text="Nội dung văn bản", bg="#F5F8FC", fg="#28466E", font=("Segoe UI", 9, "bold")).pack(
            anchor="w", padx=11, pady=(8, 3)
        )
        preview = source_text[:preview_limit]
        preview_height = max(2, min(10, preview.count("\n") + 1 + len(preview) // 110))
        frame = tk.Frame(box, bg="#F5F8FC")
        frame.pack(fill="x", padx=11, pady=(0, 5))

        reader = tk.Text(
            frame, height=preview_height, wrap="word", bg="#F5F8FC", fg="#25364D", relief="flat", borderwidth=0,
            font=("Segoe UI", self.reading_font_size), padx=0, pady=0,
        )
        reader.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=reader.yview)
        reader.configure(yscrollcommand=scrollbar.set)
        reader.insert("1.0", preview)
        self._highlight_reading_terms(reader)
        reader.configure(state="disabled")
        state = {"widget": reader, "preview_height": preview_height, "expanded": False}
        self.reading_text_widgets.append(state)

        if len(source_text) > preview_limit:
            btn = ttk.Button(box, text="Xem toàn bộ nội dung")
            btn.config(command=lambda: self._toggle_result_excerpt(source_text, preview_limit, reader, scrollbar, state, btn))
            btn.pack(anchor="w", padx=8, pady=(0, 7))

    def _toggle_result_excerpt(self, full_text, limit, reader, scrollbar, state, button):
        state["expanded"] = not state["expanded"]
        reader.configure(state="normal")
        reader.delete("1.0", "end")
        reader.insert("1.0", full_text if state["expanded"] else full_text[:limit])
        self._highlight_reading_terms(reader)
        reader.configure(state="disabled", height=18 if state["expanded"] else state["preview_height"])
        if state["expanded"]:
            scrollbar.pack(side="right", fill="y")
        else:
            scrollbar.pack_forget()
            reader.yview_moveto(0)
        button.config(text="Thu gọn" if state["expanded"] else "Xem toàn bộ nội dung")

    def _render_result_card_footer(self, card, row):
        citation = self.build_citation(row)
        tk.Label(card, text="Trích dẫn: " + citation, bg="#F3F6FA", fg="#536277", wraplength=930, justify="left", font=("Segoe UI", 8)).pack(
            anchor="w", padx=14, pady=(6, 0)
        )
        bottom = tk.Frame(card, bg="white")
        bottom.pack(fill="x", padx=12, pady=(4, 10))

        def copy_citation(text=citation):
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("Đã sao chép", "Đã sao chép trích dẫn vào clipboard.", parent=self)

        def save_result(item=row, text=citation):
            count = self.library.save_search_result(item, text)
            msg = "Kết quả đã được lưu trong mục “Kết quả đã lưu”." if count else "Kết quả này đã có trong mục đã lưu."
            messagebox.showinfo("Lưu kết quả", msg, parent=self)

        ttk.Button(bottom, text="Sao chép trích dẫn", command=copy_citation).pack(side="right", padx=(8, 0))
        ttk.Button(bottom, text="Lưu kết quả", command=save_result).pack(side="right", padx=(8, 0))
        ttk.Button(
            bottom,
            text="Mở vị trí trang",
            command=lambda p=row["source_path"], pg=row["page_number"], t=row["title"], did=row["document_id"]: self.open_reader(
                p, t, pg, document_id=did
            ),
        ).pack(side="right")

    # ------------------------------------------------------------------
    # Pure-Tkinter Page Reader
    # ------------------------------------------------------------------

    def open_reader(self, path, title, page=1, document_id=None):
        pages, source_file = self._load_reader_pages(path, title, document_id)
        if pages is None:
            return
        self.reader_pages = pages
        self.reader_path = str(source_file) if source_file else path
        self.reader_page = max(0, min(int(page or 1) - 1, len(self.reader_pages) - 1))
        self.reader_font_size = max(10, self.reading_font_size)

        self.clear()
        self.topbar("Trình đọc văn bản theo trang", title)
        self._build_reader_toolbar(source_file)

        area = self.panel(self.main)
        area.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        self.reader_text = tk.Text(
            area, wrap="word", bg="white", fg=TEXT, relief="flat", font=("Segoe UI", self.reader_font_size), padx=20, pady=16
        )
        sy = ttk.Scrollbar(area, orient="vertical", command=self.reader_text.yview)
        self.reader_text.configure(yscrollcommand=sy.set)
        self.reader_text.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.render_page()

    def _load_reader_pages(self, path, title, document_id):
        pages_rows = self.library.document_pages_with_metadata(document_id) if document_id is not None else []
        if not pages_rows and path:
            existing = self.library.find_document_by_path(path)
            if existing:
                pages_rows = self.library.document_pages_with_metadata(existing["id"])
        if not pages_rows:
            matched_doc = next((d for d in self.library.documents() if d["title"] == title), None)
            if matched_doc:
                pages_rows = self.library.document_pages_with_metadata(matched_doc["id"])

        source_file = self._resolve_source_file(path)
        if pages_rows:
            return [row["content"] for row in pages_rows], source_file
        if source_file and source_file.is_file():
            try:
                return extract_text_file(source_file), source_file
            except Exception as exc:
                messagebox.showerror("Lỗi đọc văn bản", str(exc), parent=self)
                return None, None
        messagebox.showerror("Không tìm thấy nội dung", "Không tìm thấy dữ liệu trang hoặc tệp nguồn.", parent=self)
        return None, None

    def _build_reader_toolbar(self, source_file):
        toolbar = tk.Frame(self.main, bg="white", highlightbackground="#E4EAF2", highlightthickness=1)
        toolbar.pack(fill="x", padx=30, pady=(0, 12))
        ttk.Button(toolbar, text="‹ Trang trước", command=lambda: self.change_page(-1)).pack(side="left", padx=6, pady=7)
        self.page_label = tk.Label(toolbar, text="", bg="white", fg=TEXT, font=("Segoe UI", 9))
        self.page_label.pack(side="left", padx=10)
        ttk.Button(toolbar, text="Trang sau ›", command=lambda: self.change_page(1)).pack(side="left", padx=6)
        if source_file and source_file.is_file():
            ttk.Button(toolbar, text="Mở tệp gốc ngoài", command=lambda p=source_file: self._open_external_file(p)).pack(
                side="right", padx=6
            )
        ttk.Button(toolbar, text="A−", width=4, command=lambda: self.zoom(-1)).pack(side="right", padx=4)
        ttk.Button(toolbar, text="A+", width=4, command=lambda: self.zoom(1)).pack(side="right", padx=4)
        ttk.Button(toolbar, text="100%", command=self.reset_zoom).pack(side="right", padx=4)

    @staticmethod
    def _resolve_source_file(path):
        if not path:
            return None
        candidate = Path(str(path)).expanduser()
        return (BASE_DIR / candidate).resolve() if not candidate.is_absolute() else candidate

    def _open_external_file(self, path):
        try:
            target = self._resolve_source_file(path)
            if hasattr(os, "startfile"):
                os.startfile(str(target))
            else:
                import webbrowser
                webbrowser.open(target.resolve().as_uri())
        except Exception as exc:
            messagebox.showerror("Không mở được tệp", str(exc), parent=self)

    def render_page(self):
        if not self.reader_pages or not self.reader_text:
            return
        content = self.reader_pages[self.reader_page]
        self.reader_text.configure(font=("Segoe UI", self.reader_font_size))
        self._set_text_widget(self.reader_text, content or "(Trang trống)")
        self.reader_text.yview_moveto(0)
        if self.page_label:
            self.page_label.config(text=f"Trang {self.reader_page + 1} / {len(self.reader_pages)}")

    def change_page(self, delta):
        if self.reader_pages:
            self.reader_page = max(0, min(len(self.reader_pages) - 1, self.reader_page + delta))
            self.render_page()

    def zoom(self, delta):
        step = 1 if delta > 0 else -1
        self.reader_font_size = max(9, min(20, self.reader_font_size + step))
        self.render_page()

    def reset_zoom(self):
        self.reader_font_size = 11
        self.render_page()

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------

    def show_help(self):
        self.clear()
        self.topbar("Hướng dẫn sử dụng", "Đọc văn bản, tìm quy định bằng từ khóa thường ngày và duyệt cấu trúc Điều – Khoản – Điểm.")
        wrap = tk.Frame(self.main, bg=BG)
        wrap.pack(fill="both", expand=True, padx=30, pady=(0, 25))
        self._build_help_steps(wrap)
        self._build_help_examples(wrap)
        self._build_help_notes(wrap)

    def _build_help_steps(self, wrap):
        intro = self.panel(wrap)
        intro.pack(fill="x", pady=(0, 12))
        tk.Label(intro, text="Tra cứu trong 3 bước", bg="white", fg=TEXT, font=("Segoe UI", 15, "bold")).pack(
            anchor="w", padx=18, pady=(16, 4)
        )
        steps = [
            ("1", "Tìm điều bạn đang thắc mắc", "Nhập hành vi bằng từ ngữ thường ngày, hoặc chọn tình huống gợi ý trên Trang tra cứu."),
            ("2", "Đọc nội dung được tìm thấy", "Xem nguyên văn kèm trích dẫn Điều – Khoản – Điểm và số trang nguồn."),
            ("3", "Đọc toàn văn theo trang", "Chọn “Mở vị trí trang” hoặc vào “Cấu trúc Điều – Khoản – Điểm” để xem đầy đủ ngữ cảnh."),
        ]
        for number, title, description in steps:
            row = tk.Frame(intro, bg="white")
            row.pack(fill="x", padx=18, pady=7)
            tk.Label(row, text=number, bg="#EAF1FD", fg=BLUE, font=("Segoe UI", 11, "bold"), width=3, pady=5).pack(side="left", anchor="n")
            detail = tk.Frame(row, bg="white")
            detail.pack(side="left", fill="x", expand=True, padx=12)
            tk.Label(detail, text=title, bg="white", fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
            tk.Label(detail, text=description, bg="white", fg=MUTED, font=("Segoe UI", 9), wraplength=850, justify="left").pack(
                anchor="w", pady=(2, 0)
            )
        actions = tk.Frame(intro, bg="white")
        actions.pack(fill="x", padx=18, pady=(10, 16))
        ttk.Button(actions, text="Mở trang tra cứu", command=self.show_search).pack(side="left")
        ttk.Button(actions, text="Mở danh sách văn bản", command=self.show_library).pack(side="left", padx=8)

    def _build_help_examples(self, wrap):
        examples = self.panel(wrap)
        examples.pack(fill="x", pady=(0, 12))
        tk.Label(examples, text="Thử một câu hỏi mẫu", bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(
            anchor="w", padx=18, pady=(14, 3)
        )
        row = tk.Frame(examples, bg="white")
        row.pack(fill="x", padx=14, pady=(0, 12))
        for index, scenario in enumerate(SCENARIOS[:4]):
            ttk.Button(row, text=scenario["label"], command=lambda item=scenario: self.run_situation(item)).grid(
                row=index // 2, column=index % 2, sticky="ew", padx=4, pady=4
            )
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)

    def _build_help_notes(self, wrap):
        notes = self.panel(wrap)
        notes.pack(fill="x")
        tk.Label(notes, text="Lưu ý sử dụng", bg="white", fg=TEXT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", padx=18, pady=(13, 4)
        )
        for message in (
            "Để thêm văn bản mới, chọn tệp .txt ở mục Văn bản pháp luật hoặc bỏ tệp vào thư mục data/documents rồi bấm Quét thư mục.",
            "Ứng dụng chạy hoàn toàn bằng Python chuẩn (không cần cài thư viện ngoài hay database) và không thay thế tư vấn pháp lý chuyên môn.",
        ):
            tk.Label(notes, text="•  " + message, bg="white", fg=MUTED, font=("Segoe UI", 9), wraplength=900, justify="left").pack(
                anchor="w", padx=18, pady=3
            )
        tk.Label(
            notes,
            text="Phím tắt: Ctrl+F mở tra cứu; Ctrl+Plus/Minus thay đổi kích thước giao diện.",
            bg="white",
            fg="#536277",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=18, pady=(8, 14))
