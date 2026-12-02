"""Main Tkinter presentation layer for reading and searching Vietnamese traffic law documents."""
from pathlib import Path
import re
import tkinter as tk
from tkinter import messagebox, ttk

from config import APP_VERSION, BASE_DIR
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
        """Initialize the main window frame, state attributes, layout, and dashboard."""
        super().__init__(master)
        self.master = master
        self.library = library
        self.reader_pages = []
        self.reader_path = None
        self.reader_page = 0
        self.reader_font_size = 11
        self.selected_structure_unit = None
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
        """Create the fixed left sidebar and scrollable main content canvas."""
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
        """Bind mousewheel scrolling and Ctrl+F search shortcut."""
        self.master.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.master.bind_all("<Button-4>", self._on_mousewheel, add="+")
        self.master.bind_all("<Button-5>", self._on_mousewheel, add="+")
        self.master.bind_all("<Control-f>", lambda event: self.show_search())

    def _on_mousewheel(self, event):
        """Scroll the nearest Canvas widget under the mouse pointer."""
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
        """Convert mousewheel event delta/button into -1 (up) or 1 (down)."""
        if getattr(event, "num", None) == 4:
            return -1
        if getattr(event, "num", None) == 5:
            return 1
        delta = getattr(event, "delta", 0)
        return (-1 if delta > 0 else 1) if delta else 0

    def _add_nav_button(self, icon, label, command, pady=2, btn_pady=13):
        """Create and pack a styled navigation button in the sidebar."""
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
        """Populate the sidebar with navigation buttons and version footer."""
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
            ("☷", "Cấu trúc Điều – Khoản – Điểm", self.show_structure),
        ]
        for icon, label, cmd in nav_items:
            self._add_nav_button(icon, label, cmd)

        tk.Frame(self.sidebar, bg=NAVY).pack(fill="both", expand=True)
        tk.Label(
            self.sidebar, text=f"TRAFFICLAW LIBRARY  •  v{APP_VERSION}", bg=NAVY, fg="#91A8C8", font=("Segoe UI", 8)
        ).pack(anchor="w", padx=20, pady=18)

    def clear(self):
        """Destroy all widgets currently displayed in the main content area."""
        for widget in self.main.winfo_children():
            widget.destroy()

    def topbar(self, title, subtitle=""):
        """Render the page title, subtitle, and local library status indicator."""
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
        """Create a styled white card frame with a subtle border."""
        return tk.Frame(parent or self.main, bg="white", highlightbackground="#E4EAF2", highlightthickness=1)

    @staticmethod
    def _create_scrollable_frame(box, padx=12):
        """Create a vertically scrollable inner frame inside a container."""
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
        """Render the home dashboard with hero search, stats, and topic shortcuts."""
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
        """Build the main search banner and quick situation buttons on the dashboard."""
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
        """Display summary counts for documents, legal units, and topics."""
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
        """Display clickable common traffic law topic buttons on the dashboard."""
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
        """Display quick navigation buttons for search and structure browsing."""
        right = self.panel(parent)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="Tra cứu & duyệt văn bản", bg="white", fg=TEXT, font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=18, pady=(16, 8)
        )
        tk.Label(
            right,
            text="Tìm nhanh quy định theo từ khóa hoặc duyệt cấu trúc Chương – Điều – Khoản – Điểm của văn bản.",
            bg="white",
            fg=MUTED,
            wraplength=330,
            justify="left",
            font=("Segoe UI", 10),
        ).pack(anchor="w", padx=18, pady=5)
        btn_row = tk.Frame(right, bg="white")
        btn_row.pack(anchor="w", padx=18, pady=12)
        ttk.Button(btn_row, text="Tìm theo từ khóa", command=self.show_search).pack(side="left")
        ttk.Button(btn_row, text="Duyệt cấu trúc văn bản", command=self.show_structure).pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------------
    # Topics
    # ------------------------------------------------------------------

    def show_wiki(self):
        """Render the filterable list of common traffic law topics."""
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
        """Filter displayed topic cards by the user's search text."""
        for widget in holder.winfo_children():
            widget.destroy()
        q = query.strip().lower()
        topics = self.library.topics()
        if q and q != "nhập tên chủ đề...":
            topics = [t for t in topics if q in self.topic_vi(t["name"]).lower() or q in t["name"].lower()]
        self.populate_topics(holder, topics)

    def populate_topics(self, holder, topics):
        """Render topic cards inside the topics container."""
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
        """Display all legal units belonging to a selected topic."""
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
        """Render a single legal unit card inside the topic detail view."""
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
        """Format Article, Clause, and Point into a readable citation string."""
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
        """Translate an internal topic key to its Vietnamese display label."""
        return TOPIC_LABELS_VI.get(name, name)

    @staticmethod
    def topic_description_vi(name):
        """Return the Vietnamese description for a topic."""
        return TOPIC_DESCRIPTIONS_VI.get(name, "Các quy định pháp luật liên quan đến chủ đề này.")

    @staticmethod
    def role_vi(role):
        """Translate an internal legal role key to Vietnamese."""
        return ROLE_LABELS_VI.get(role, "Quy định chung")

    @staticmethod
    def role_plain_vi(role):
        """Return a plain-language Vietnamese explanation for a legal role."""
        return ROLE_DESCRIPTIONS_VI.get(role, "Đọc nguyên văn để nắm đầy đủ quy định.")

    @classmethod
    def build_citation(cls, row):
        """Build a full Vietnamese legal citation string for a result row."""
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
        """Render the hierarchical Chapter/Article/Clause/Point structure explorer."""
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
        doc_records = [DocumentRecord.from_row(d) for d in docs]
        labels = [f"{d.title}  ({d.document_number or 'Chưa có số hiệu'})" for d in doc_records]
        selected = tk.StringVar(value=labels[0])
        combo = ttk.Combobox(toolbar, textvariable=selected, values=labels, state="readonly", width=65)
        combo.pack(side="left", fill="x", expand=True)

        body = tk.Frame(self.main, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        tree, detail = self._build_structure_panes(body)
        current = {"units": [], "lookup": {}}

        def reload_tree(event=None):
            """Reload the Treeview hierarchy when the selected document changes."""
            did = docs[labels.index(selected.get())]["id"]
            units = self.library.document_units(did)
            current["units"] = units
            current["lookup"] = {u["id"]: u for u in units}
            self._populate_structure_tree(tree, detail, units)

        def on_select(event=None):
            """Display the selected unit's content and parent context in the detail pane."""
            selection = tree.selection()
            if not selection or not selection[0].startswith("u"):
                return
            unit = current["lookup"].get(int(selection[0][1:]))
            if not unit:
                return
            self._set_text_widget(detail, self._format_structure_detail(unit, current["units"]))
            self.selected_structure_unit = unit

        def open_source(event=None):
            """Open the page reader at the selected unit's starting page."""
            unit = self.selected_structure_unit
            if unit:
                self.open_reader(unit["source_path"], unit["title"], unit["start_page"], document_id=unit["document_id"])

        tree.bind("<<TreeviewSelect>>", on_select)
        tree.bind("<Double-1>", open_source)
        ttk.Button(detail.master, text="Mở vị trí trang", command=open_source).pack(anchor="e", padx=12, pady=(0, 10))
        combo.bind("<<ComboboxSelected>>", reload_tree)
        reload_tree()

    def _build_structure_panes(self, body):
        """Create the left Treeview pane and right detail Text pane."""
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
        """Replace the contents of a read-only Text widget safely."""
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def _populate_structure_tree(self, tree, detail, units):
        """Insert Article, Clause, and Point nodes into the structure Treeview."""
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
        """Format a unit's parent context, content, and source page metadata."""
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
        """Render the keyword and filter search screen."""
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
        """Switch to the search screen and immediately execute a query."""
        self.show_search(query)
        self.perform_search()

    def run_situation(self, scenario):
        """Switch to the search screen and run a predefined citizen scenario."""
        self.show_search(scenario["search_query"])
        self.perform_search()

    def _build_query_box(self, wrap, initial_query):
        """Build the search input bar and scenario explanation banner."""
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
        """Build the collapsible advanced filter panel."""
        advanced = tk.Frame(wrap, bg=BG)
        advanced.pack(fill="x")
        toggle_btn = ttk.Button(advanced, text="Tùy chọn lọc  ▾")
        toggle_btn.pack(anchor="w", pady=(0, 8))
        filters = self.panel(advanced)

        def toggle_filters():
            """Show or hide the advanced search filter panel."""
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
        """Populate document, topic, unit type, role, and match-mode comboboxes."""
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
        """Reset all search filters and clear the search input."""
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

    def _highlight_reading_terms(self, widget):
        """Highlight matched query terms inside a result Text widget."""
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
        """Map plain-language citizen input to a matching scenario query."""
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
        """Read current filter combobox selections into a dictionary."""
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
        """Execute advanced search and render result cards or empty state."""
        original_query = self.search_entry.get().strip()
        query = self._resolve_search_scenario(original_query)
        filters = self._collect_search_filters()
        has_filter = any((filters["document_id"], filters["topic_id"], filters["unit_type"], filters["legal_role"]))

        for widget in self.results.winfo_children():
            widget.destroy()
        self._result_highlight_query = f"{original_query} {query}".strip()

        if not query and not has_filter:
            tk.Label(self.results, text="Hãy nhập từ khóa hoặc chọn ít nhất một bộ lọc.", bg=BG, fg=MUTED).pack(
                anchor="w", pady=15
            )
            return

        rows = self.library.search_advanced(query=query, limit=100, **filters)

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
        for row in rows:
            self._render_search_result_card(row)

    def _render_empty_search_state(self):
        """Display a helpful message when no search results are found."""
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

    def _render_search_result_card(self, row):
        """Render a single search result card with metadata and text."""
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
        """Render the preview text box and expand/collapse toggle button."""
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
            font=("Segoe UI", 10), padx=0, pady=0,
        )
        reader.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=reader.yview)
        reader.configure(yscrollcommand=scrollbar.set)
        reader.insert("1.0", preview)
        self._highlight_reading_terms(reader)
        reader.configure(state="disabled")
        state = {"widget": reader, "preview_height": preview_height, "expanded": False}

        if len(source_text) > preview_limit:
            btn = ttk.Button(box, text="Xem toàn bộ nội dung")
            btn.config(command=lambda: self._toggle_result_excerpt(source_text, preview_limit, reader, scrollbar, state, btn))
            btn.pack(anchor="w", padx=8, pady=(0, 7))

    def _toggle_result_excerpt(self, full_text, limit, reader, scrollbar, state, button):
        """Expand or collapse a long legal provision in a result card."""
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
        """Render citation text, copy button, and open-page button."""
        citation = self.build_citation(row)
        tk.Label(card, text="Trích dẫn: " + citation, bg="#F3F6FA", fg="#536277", wraplength=930, justify="left", font=("Segoe UI", 8)).pack(
            anchor="w", padx=14, pady=(6, 0)
        )
        bottom = tk.Frame(card, bg="white")
        bottom.pack(fill="x", padx=12, pady=(4, 10))

        def copy_citation(text=citation):
            """Copy the formatted legal citation to the system clipboard."""
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("Đã sao chép", "Đã sao chép trích dẫn vào clipboard.", parent=self)

        ttk.Button(bottom, text="Sao chép trích dẫn", command=copy_citation).pack(side="right", padx=(8, 0))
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
        """Open the pure-Tkinter page-by-page document reader."""
        pages = self._load_reader_pages(path, title, document_id)
        if pages is None:
            return
        self.reader_pages = pages
        self.reader_page = max(0, min(int(page or 1) - 1, len(self.reader_pages) - 1))

        self.clear()
        self.topbar("Trình đọc văn bản theo trang", title)
        toolbar = tk.Frame(self.main, bg="white", highlightbackground="#E4EAF2", highlightthickness=1)
        toolbar.pack(fill="x", padx=30, pady=(0, 12))
        ttk.Button(toolbar, text="‹ Trang trước", command=lambda: self.change_page(-1)).pack(side="left", padx=6, pady=7)
        self.page_label = tk.Label(toolbar, text="", bg="white", fg=TEXT, font=("Segoe UI", 9))
        self.page_label.pack(side="left", padx=10)
        ttk.Button(toolbar, text="Trang sau ›", command=lambda: self.change_page(1)).pack(side="left", padx=6)

        area = self.panel(self.main)
        area.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        self.reader_text = tk.Text(area, wrap="word", bg="white", fg=TEXT, relief="flat", font=("Segoe UI", 10), padx=20, pady=16)
        sy = ttk.Scrollbar(area, orient="vertical", command=self.reader_text.yview)
        self.reader_text.configure(yscrollcommand=sy.set)
        self.reader_text.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.render_page()

    def _load_reader_pages(self, path, title, document_id):
        """Load document pages from the store or fallback text file."""
        pages_rows = self.library.document_pages_with_metadata(document_id) if document_id is not None else []
        if not pages_rows and path:
            existing = self.library.find_document_by_path(path)
            if existing:
                pages_rows = self.library.document_pages_with_metadata(existing["id"])
        if not pages_rows:
            matched_doc = next((d for d in self.library.documents() if d["title"] == title), None)
            if matched_doc:
                pages_rows = self.library.document_pages_with_metadata(matched_doc["id"])
        if pages_rows:
            return [row["content"] for row in pages_rows]

        if path:
            candidate = Path(str(path)).expanduser()
            source_file = (BASE_DIR / candidate).resolve() if not candidate.is_absolute() else candidate
            if source_file.is_file():
                try:
                    return extract_text_file(source_file)
                except Exception as exc:
                    messagebox.showerror("Lỗi đọc văn bản", str(exc), parent=self)
                    return None
        messagebox.showerror("Không tìm thấy nội dung", "Không tìm thấy dữ liệu trang hoặc tệp nguồn.", parent=self)
        return None

    def render_page(self):
        """Display the current page text and update the page counter label."""
        if not self.reader_pages or not self.reader_text:
            return
        self._set_text_widget(self.reader_text, self.reader_pages[self.reader_page] or "(Trang trống)")
        self.reader_text.yview_moveto(0)
        if self.page_label:
            self.page_label.config(text=f"Trang {self.reader_page + 1} / {len(self.reader_pages)}")

    def change_page(self, delta):
        """Navigate forward or backward by delta pages in the reader."""
        if self.reader_pages:
            self.reader_page = max(0, min(len(self.reader_pages) - 1, self.reader_page + delta))
            self.render_page()
