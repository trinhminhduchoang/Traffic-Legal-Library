"""Root Tkinter window and application theme configuration."""
import logging
import tkinter as tk
from tkinter import messagebox, ttk

from config import APP_NAME, APP_VERSION
from core.library_store import LibraryStore
from gui.main_window import MainWindow


class TrafficLawApp(tk.Tk):
    """Main desktop application window coordinating LibraryStore and MainWindow."""

    def __init__(self):
        """Initialize the root Tk window, data store, and main interface."""
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION} - Thư viện Luật Giao thông")
        self.report_callback_exception = self._report_callback_exception
        self.geometry("1280x820")
        self.minsize(1050, 680)
        self.configure(bg="#F4F6FA")
        self.library = LibraryStore(auto_load_docs=True)
        self._configure_styles()
        MainWindow(self, self.library).pack(fill="both", expand=True)

    def _configure_styles(self):
        """Apply ttk widget styling (Treeview, Buttons, Entries, Comboboxes)."""
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self.style.configure(
            "Treeview",
            background="white",
            fieldbackground="white",
            foreground="#243247",
            rowheight=32,
            font=("Segoe UI", 10),
            borderwidth=0,
        )
        self.style.configure(
            "Treeview.Heading",
            background="#EEF2F7",
            foreground="#34445B",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        self.style.map("Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", "#1E3A8A")])
        self.style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8))
        self.style.configure("TEntry", padding=9)
        self.style.configure("TCombobox", padding=7)

    def _report_callback_exception(self, exc_type, exc_value, exc_traceback):
        """Log unexpected Tk callback errors and show a readable user message."""
        logging.error("Unhandled interface error", exc_info=(exc_type, exc_value, exc_traceback))
        try:
            messagebox.showerror(
                "Đã xảy ra lỗi",
                "Một thao tác gặp lỗi ngoài dự kiến. Dữ liệu đã lưu trước đó không bị xóa.\n\n"
                "Hãy ghi lại thao tác vừa thực hiện và gửi tệp logs\\trafficlaw.log để được hỗ trợ.",
            )
        except Exception:
            pass
