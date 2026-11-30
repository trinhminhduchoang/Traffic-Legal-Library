import tkinter as tk
import json
import logging
import re
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from config import APP_VERSION
try:
    import pymupdf
except ImportError:
    pymupdf = None

from PIL import Image, ImageTk
from core.amendment_linker import extract_document_number, extract_effective_date
from core.models import AmendmentLinkRecord, DocumentRecord, LegalUnitRecord, VerificationStatus
from core.pdf_processor import extract_pdf, parse_legal_units
from core.topic_classifier import classify_units
from core.simple_query import SCENARIOS, resolve_simple_query

NAVY="#172B4D"; NAVY2="#203A63"; BG="#F4F6FA"; TEXT="#172B4D"; MUTED="#718096"; BLUE="#2864DC"

class MainWindow(ttk.Frame):
    def __init__(self,master,db):
        super().__init__(master)
        self.master,self.db=master,db
        self.current_page="Trang chủ"
        self.reader_doc=None; self.reader_path=None; self.reader_page=0; self.reader_zoom=1.0; self.reader_image=None
        self.font_scale=1.0
        self.reading_font_size=10
        self.reading_text_widgets=[]
        self.pack_propagate(False)
        self.sidebar=tk.Frame(self,bg=NAVY,width=232); self.sidebar.pack(side="left",fill="y"); self.sidebar.pack_propagate(False)

        # Keep the navigation fixed while making the complete content area scrollable.
        self.content_host=tk.Frame(self,bg=BG)
        self.content_host.pack(side="left",fill="both",expand=True)
        self.content_canvas=tk.Canvas(self.content_host,bg=BG,highlightthickness=0)
        self.content_scrollbar=ttk.Scrollbar(self.content_host,orient="vertical",command=self.content_canvas.yview)
        self.content_canvas.configure(yscrollcommand=self.content_scrollbar.set)
        self.content_scrollbar.pack(side="right",fill="y")
        self.content_canvas.pack(side="left",fill="both",expand=True)
        self.main=tk.Frame(self.content_canvas,bg=BG)
        self.content_window=self.content_canvas.create_window((0,0),window=self.main,anchor="nw")
        self.main.bind("<Configure>",self._update_content_scrollregion)
        self.content_canvas.bind("<Configure>",self._resize_content_window)

        # Route the wheel to the nearest scrollable canvas under the pointer.
        self.master.bind_all("<MouseWheel>",self._on_mousewheel,add="+")
        self.master.bind_all("<Button-4>",self._on_mousewheel,add="+")
        self.master.bind_all("<Button-5>",self._on_mousewheel,add="+")
        self.master.bind_all("<Control-f>",lambda event:self.show_search())
        self.master.bind_all("<Control-plus>",lambda event:self._change_font_scale(1.1))
        self.master.bind_all("<Control-equal>",lambda event:self._change_font_scale(1.1))
        self.master.bind_all("<Control-minus>",lambda event:self._change_font_scale(0.9))

        self._build_sidebar()
        self.show_dashboard()

    def _update_content_scrollregion(self,event=None):
        self.content_canvas.configure(scrollregion=self.content_canvas.bbox("all"))

    def _resize_content_window(self,event):
        self.content_canvas.itemconfigure(self.content_window,width=event.width)

    def _change_font_scale(self,scale):
        self.font_scale=max(0.9,min(1.3,self.font_scale*scale))
        try:
            self.master.tk.call("tk","scaling",1.333333*self.font_scale)
        except tk.TclError:
            pass
        messagebox.showinfo(
            "Chế độ chữ",
            f"Kích thước giao diện: {int(self.font_scale*100)}%.",
            parent=self,
        )

    def _on_mousewheel(self,event):
        # Find the closest canvas so nested lists and the PDF reader scroll independently.
        try:
            widget=self.winfo_containing(event.x_root,event.y_root)
            target=None
            while widget is not None:
                if isinstance(widget,tk.Canvas):
                    target=widget
                    break
                widget=getattr(widget,"master",None)
            if target is None:
                return
            if getattr(event,"num",None)==4:
                direction=-1
            elif getattr(event,"num",None)==5:
                direction=1
            else:
                delta=getattr(event,"delta",0)
                if not delta:
                    return
                direction=-1 if delta>0 else 1
            target.yview_scroll(direction*3,"units")
            return "break"
        except (tk.TclError,AttributeError):
            return

    def _build_sidebar(self):
        tk.Label(self.sidebar,text="◈  TRAFFICLAW",bg=NAVY,fg="white",font=("Segoe UI",17,"bold")).pack(anchor="w",padx=22,pady=(26,2))
        tk.Label(self.sidebar,text="TRA CỨU LUẬT DỄ HIỂU",bg=NAVY,fg="#AFC4E5",font=("Segoe UI",8,"bold")).pack(anchor="w",padx=24,pady=(0,30))
        nav=[("⌂","Trang tra cứu",self.show_dashboard),("▣","Chủ đề thường gặp",self.show_wiki),
             ("⌕","Tìm theo từ khóa",self.show_search),("★","Kết quả đã lưu",self.show_saved_results),
             ("▤","Văn bản pháp luật",self.show_library),
             ("☷","Cấu trúc Điều – Khoản – Điểm",self.show_structure),
             ("⟳","Cập nhật nghị định",lambda:self.show_verification(default_tab=2)),
             ("⚙","OCR & Chatbot",self.show_coming_soon)]
        for icon,label,cmd in nav:
            b=tk.Button(self.sidebar,text=f"  {icon}    {label}",command=cmd,anchor="w",bg=NAVY,fg="#E6EDF7",
                        activebackground=NAVY2,activeforeground="white",relief="flat",bd=0,
                        font=("Segoe UI",10),padx=15,pady=13,cursor="hand2")
            b.pack(fill="x",padx=10,pady=2)
        tk.Frame(self.sidebar,bg="#385071",height=1).pack(fill="x",padx=18,pady=18)
        tk.Label(self.sidebar,text="TRỢ GIÚP",bg=NAVY,fg="#91A8C8",
                 font=("Segoe UI",8,"bold")).pack(anchor="w",padx=23,pady=(0,8))
        tk.Button(self.sidebar,text="  ?    Hướng dẫn sử dụng",command=self.show_help,anchor="w",
                  bg=NAVY,fg="#E6EDF7",activebackground=NAVY2,relief="flat",bd=0,
                  font=("Segoe UI",10),padx=15,pady=12).pack(fill="x",padx=10)
        tk.Frame(self.sidebar,bg=NAVY).pack(fill="both",expand=True)
        tk.Label(self.sidebar,text=f"TRAFFICLAW LIBRARY  •  v{APP_VERSION}",bg=NAVY,fg="#91A8C8",
                 font=("Segoe UI",8)).pack(anchor="w",padx=20,pady=18)

    def clear(self):
        for w in self.main.winfo_children(): w.destroy()

    def topbar(self,title,subtitle=""):
        bar=tk.Frame(self.main,bg=BG); bar.pack(fill="x",padx=30,pady=(24,18))
        left=tk.Frame(bar,bg=BG); left.pack(side="left",fill="x",expand=True)
        tk.Label(left,text=title,bg=BG,fg=TEXT,font=("Segoe UI",22,"bold")).pack(anchor="w")
        if subtitle: tk.Label(left,text=subtitle,bg=BG,fg=MUTED,font=("Segoe UI",10)).pack(anchor="w",pady=(4,0))
        tk.Label(bar,text="●  THƯ VIỆN CỤC BỘ",bg=BG,fg="#27845C",font=("Segoe UI",9,"bold")).pack(side="right",anchor="n",pady=8)

    def panel(self,parent=None):
        f=tk.Frame(parent or self.main,bg="white",highlightbackground="#E4EAF2",highlightthickness=1)
        return f

    def show_dashboard(self):
        self.clear(); self.topbar("Tra cứu luật giao thông","Tìm nhanh quy định, xem nguyên văn và mở đúng trang trong văn bản pháp luật.")
        wrap=tk.Frame(self.main,bg=BG); wrap.pack(fill="both",expand=True,padx=30,pady=(0,28))
        hero=tk.Frame(wrap,bg=NAVY2); hero.pack(fill="x",pady=(0,18))
        tk.Label(hero,text="HỎI ĐIỀU GÌ CẦN QUAN TÂM — HỆ THỐNG GIÚP TÌM QUY ĐỊNH LIÊN QUAN",bg=NAVY2,fg="#BBD2F4",
                 font=("Segoe UI",9,"bold")).pack(anchor="w",padx=25,pady=(20,5))
        tk.Label(hero,text="Bạn đang muốn tra cứu hành vi nào?",bg=NAVY2,fg="white",
                 font=("Segoe UI",20,"bold")).pack(anchor="w",padx=25)
        searchrow=tk.Frame(hero,bg=NAVY2); searchrow.pack(fill="x",padx=25,pady=18)
        ent=ttk.Entry(searchrow,font=("Segoe UI",11)); ent.pack(side="left",fill="x",expand=True,ipady=4)
        ent.insert(0,"Ví dụ: đi ngược chiều, nồng độ cồn, đội mũ bảo hiểm")
        ent.bind("<FocusIn>",lambda e: ent.delete(0,"end") if ent.get().startswith("Ví dụ:") else None)
        ent.bind("<FocusOut>",lambda e: ent.insert(0,"Ví dụ: đi ngược chiều, nồng độ cồn, đội mũ bảo hiểm") if not ent.get() else None)
        ttk.Button(searchrow,text="Tìm kiếm",command=lambda:self.run_search("" if ent.get().startswith("Ví dụ:") else ent.get())).pack(side="left",padx=(10,0))
        ent.bind("<Return>",lambda e:self.run_search("" if ent.get().startswith("Ví dụ:") else ent.get()))
        situations=tk.Frame(hero,bg=NAVY2);situations.pack(fill="x",padx=25,pady=(0,18))
        tk.Label(situations,text="Tình huống thường gặp:",bg=NAVY2,fg="#BBD2F4",
                 font=("Segoe UI",9,"bold")).pack(anchor="w",pady=(0,7))
        quick=tk.Frame(situations,bg=NAVY2);quick.pack(fill="x")
        for index,scenario in enumerate(SCENARIOS[:5]):
            button=tk.Button(
                quick,text=scenario["label"],anchor="w",
                command=lambda item=scenario:self.run_situation(item),
                bg="#294A73",fg="white",activebackground="#365D8A",
                relief="flat",bd=0,font=("Segoe UI",9),padx=10,pady=7,cursor="hand2")
            button.grid(row=index//3,column=index%3,sticky="ew",padx=(0,7),pady=(0,7))
        for column in range(3):quick.columnconfigure(column,weight=1)
        counts=self.db.counts()
        stats=tk.Frame(wrap,bg=BG); stats.pack(fill="x",pady=(0,20))
        for label,key,sub in [("Văn bản pháp luật","documents","Văn bản đã nhập"),("Trang nội dung","pages","Trang đã trích xuất từ PDF"),
                              ("Đơn vị pháp lý","units","Điều, khoản, điểm đã nhận diện"),("Chủ đề","topics","Chủ đề tra cứu")]:
            card=self.panel(stats); card.pack(side="left",fill="both",expand=True,padx=(0,12))
            tk.Label(card,text=label,bg="white",fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=17,pady=(14,2))
            tk.Label(card,text=str(counts[key]),bg="white",fg=TEXT,font=("Segoe UI",23,"bold")).pack(anchor="w",padx=17)
            tk.Label(card,text=sub,bg="white",fg="#9AA7B8",font=("Segoe UI",8)).pack(anchor="w",padx=17,pady=(0,13))
        lower=tk.Frame(wrap,bg=BG); lower.pack(fill="both",expand=True)
        left=self.panel(lower); left.pack(side="left",fill="both",expand=True,padx=(0,12))
        tk.Label(left,text="Tra cứu theo chủ đề",bg="white",fg=TEXT,font=("Segoe UI",13,"bold")).pack(anchor="w",padx=18,pady=(16,10))
        topics=self.db.topics()[:6]
        grid=tk.Frame(left,bg="white"); grid.pack(fill="both",expand=True,padx=12,pady=(0,12))
        for i,t in enumerate(topics):
            b=tk.Button(grid,text=f"{self.topic_vi(t['name'])}   ›",anchor="w",command=lambda tid=t["id"],name=t["name"]:self.show_topic(tid,name),
                        bg="#F5F8FD",fg="#28466E",activebackground="#E8F0FC",relief="flat",bd=0,
                        font=("Segoe UI",10),padx=12,pady=11,cursor="hand2")
            b.grid(row=i//2,column=i%2,sticky="ew",padx=5,pady=5)
        grid.columnconfigure(0,weight=1); grid.columnconfigure(1,weight=1)
        right=self.panel(lower); right.pack(side="left",fill="both",expand=True)
        tk.Label(right,text="Bắt đầu với thư viện",bg="white",fg=TEXT,font=("Segoe UI",13,"bold")).pack(anchor="w",padx=18,pady=(16,8))
        tk.Label(right,text="Nhập văn bản pháp luật định dạng PDF để trích xuất nội dung và đưa vào hệ thống tra cứu.",
                 bg="white",fg=MUTED,wraplength=330,justify="left",font=("Segoe UI",10)).pack(anchor="w",padx=18,pady=5)
        ttk.Button(right,text="＋  Nhập văn bản PDF",command=self.import_pdf).pack(anchor="w",padx=18,pady=12)
        tk.Label(right,text="Lưu ý: các phân loại tự động cần được đối chiếu với văn bản gốc.",
                 bg="white",fg="#A16A19",wraplength=330,justify="left",font=("Segoe UI",9)).pack(anchor="w",padx=18,pady=5)
        tk.Label(right,text="Tra cứu gần đây",bg="white",fg=TEXT,font=("Segoe UI",10,"bold")).pack(anchor="w",padx=18,pady=(10,4))
        recent=self.db.recent_searches(4)
        if recent:
            for item in recent:
                ttk.Button(right,text=item["query"],command=lambda query=item["query"]:self.run_search(query)).pack(anchor="w",fill="x",padx=18,pady=2)
        else:
            tk.Label(right,text="Chưa có tra cứu gần đây.",bg="white",fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=18,pady=(0,10))

    def show_saved_results(self):
        self.clear()
        self.topbar("Kết quả đã lưu","Các trích dẫn và kết quả pháp lý bạn muốn xem lại.")
        toolbar=tk.Frame(self.main,bg=BG);toolbar.pack(fill="x",padx=30,pady=(0,10))
        ttk.Button(toolbar,text="Làm mới",command=self.show_saved_results).pack(side="left")
        box=self.panel();box.pack(fill="both",expand=True,padx=30,pady=(0,25))
        rows=self.db.saved_search_results()
        if not rows:
            tk.Label(box,text="Chưa có kết quả nào được lưu.",
                     bg="white",fg=MUTED,font=("Segoe UI",11)).pack(anchor="w",padx=20,pady=25)
            return
        canvas=tk.Canvas(box,bg="white",highlightthickness=0)
        scrollbar=ttk.Scrollbar(box,orient="vertical",command=canvas.yview)
        inner=tk.Frame(canvas,bg="white")
        inner.bind("<Configure>",lambda event:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0),window=inner,anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left",fill="both",expand=True,padx=12,pady=12)
        scrollbar.pack(side="right",fill="y")
        for item in rows:
            card=tk.Frame(inner,bg="#F7F9FC",highlightbackground="#E7EDF5",highlightthickness=1)
            card.pack(fill="x",pady=6,padx=5)
            tk.Label(card,text=item["citation"],bg="#F7F9FC",fg=BLUE,
                     font=("Segoe UI",10,"bold"),wraplength=850,justify="left").pack(anchor="w",padx=14,pady=(12,4))
            tk.Label(card,text=item["excerpt"] or "",bg="#F7F9FC",fg="#536277",
                     wraplength=850,justify="left",font=("Segoe UI",9)).pack(anchor="w",padx=14,pady=(0,8))
            bottom=tk.Frame(card,bg="#F7F9FC");bottom.pack(fill="x",padx=14,pady=(0,12))
            def copy_item(text=item["citation"]+"\n"+(item["excerpt"] or "")):
                self.clipboard_clear()
                self.clipboard_append(text)
                messagebox.showinfo("Đã sao chép","Đã sao chép kết quả và trích dẫn.",parent=self)
            def remove_item(saved_id=item["id"]):
                self.db.remove_saved_search_result(saved_id)
                self.show_saved_results()
            ttk.Button(bottom,text="Sao chép",command=copy_item).pack(side="right",padx=(8,0))
            ttk.Button(bottom,text="Mở PDF",command=lambda path=item["pdf_path"],page=item["page_number"],title=item["title"]:self.open_reader(path,title,page)).pack(side="right",padx=(8,0))
            ttk.Button(bottom,text="Xóa",command=remove_item).pack(side="right")

    def show_library(self):
        self.clear(); self.topbar("Thư viện văn bản","Quản lý và mở các văn bản pháp luật đã nhập.")
        toolbar=tk.Frame(self.main,bg=BG); toolbar.pack(fill="x",padx=30,pady=(0,6))
        ttk.Button(toolbar,text="＋  Nhập PDF",command=self.import_pdf).pack(side="left")
        ttk.Button(toolbar,text="Làm mới",command=self.show_library).pack(side="left",padx=8)
        tk.Label(self.main,text="Lưu ý: Tính năng quét OCR (PDF ảnh) và Chatbot hiện đang được cải tiến. Vui lòng nhập PDF có lớp văn bản chọn/copy được.",
                 bg=BG,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=30,pady=(0,10))
        box=self.panel(); box.pack(fill="both",expand=True,padx=30,pady=(0,25))
        cols=("title","number","pages","effective","imported")
        tree=ttk.Treeview(box,columns=cols,show="headings")
        for c,label,width in [("title","Tên văn bản",340),("number","Số hiệu",145),("pages","Trang",65),("effective","Hiệu lực",120),("imported","Ngày nhập",135)]:
            tree.heading(c,text=label); tree.column(c,width=width,anchor="w")
        tree.pack(fill="both",expand=True,padx=12,pady=12)
        docs=self.db.documents()
        for d in docs:
            tree.insert("","end",iid=str(d["id"]),values=(d["title"],d["document_number"],d["page_count"],
                d["effective_date"],d["imported_at"]))
        def remove_selected():
            selection=tree.selection()
            if not selection:
                messagebox.showwarning("Chưa chọn văn bản","Hãy chọn một văn bản cần gỡ khỏi thư viện.",parent=self)
                return
            did=int(selection[0])
            doc=next((item for item in docs if item["id"]==did),None)
            if not doc:
                return
            doc_rec=DocumentRecord.from_row(doc)
            confirmed=messagebox.askyesno(
                "Gỡ văn bản khỏi thư viện",
                f"Bạn muốn gỡ “{doc_rec.title}” khỏi thư viện?\n\n"
                "Thao tác này xóa dữ liệu văn bản và nội dung trích xuất khỏi ứng dụng, "
                "nhưng KHÔNG xóa tệp PDF trên máy.",
                parent=self,
            )
            if not confirmed:
                return
            try:
                deleted=self.db.delete_document(did)
            except Exception as exc:
                logging.exception("Removing document from library failed")
                messagebox.showerror("Không thể gỡ văn bản",str(exc),parent=self)
                return
            if not deleted:
                messagebox.showwarning("Không tìm thấy văn bản","Văn bản này đã được gỡ khỏi thư viện.",parent=self)
                return
            self.show_library()

        ttk.Button(toolbar,text="−  Gỡ khỏi thư viện",command=remove_selected).pack(side="left",padx=8)
        def open_selected(event=None):
            sel=tree.selection()
            if not sel:return
            did=int(sel[0]); doc=next((x for x in docs if x["id"]==did),None)
            if doc:self.open_reader(doc["pdf_path"],doc["title"],1)
        tree.bind("<Double-1>",open_selected)
        tk.Label(box,text="Nhấp đúp để mở PDF. Gỡ khỏi thư viện không xóa tệp PDF trên máy.",bg=BG,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=15,pady=(0,10))

    def import_pdf(self):
        if pymupdf is None:
            messagebox.showerror(
                "Thiếu thư viện đọc PDF",
                "Không thể đọc PDF vì PyMuPDF chưa được cài trong môi trường Python hiện tại.\n\n"
                "Hãy kích hoạt venv rồi chạy:\n"
                "python -m pip install --upgrade PyMuPDF"
            )
            return
        path=filedialog.askopenfilename(title="Chọn văn bản PDF",filetypes=[("PDF","*.pdf")])
        if not path:return
        try:
            existing=self.db.find_document_by_path(path)
            if existing and not messagebox.askyesno(
                "Văn bản đã có trong thư viện",
                f"Tệp này đã được nhập với tên '{existing['title']}'.\nBạn có muốn nhập thêm một bản ghi mới không?",
                parent=self):
                return
            pages = extract_pdf(path)
            units,report=parse_legal_units(pages,return_report=True)
            # PDFs without recognized legal structure remain searchable at page level.
            units=classify_units(units,self.db.topics())
            meta={
                "title": Path(path).stem,
                "number": extract_document_number(pages[0]),
                "body": "",
                "issue_date": "",
                "effective_date": extract_effective_date("\n".join(pages)),
            }
            did=self.db.add_document(meta,path,pages)
            try:
                n=self.db.insert_units(did,units)
                self.db.insert_unlinked_amendment_notes(did, report.get("unlinked_amendment_notes", []))
                amendment_suggestions = self.db.suggest_provision_amendments(did)
                update_report = self.db.detect_document_updates(did)
            except Exception:
                # Remove the document and its pages if parsing or indexing fails midway.
                self.db.delete_document(did)
                raise
            structure_note=("Không nhận diện được cấu trúc Điều/Khoản/Điểm; nội dung vẫn có thể được tìm ở cấp trang PDF." if n==0 else "")
            amendment_note = (f"\nĐã ghi nhận {amendment_suggestions} đề xuất liên kết tới các quy định cũ. Các đề xuất chưa được xác minh và không tự thay đổi tình trạng hiệu lực."
                              if amendment_suggestions else "")
            update_note = ""
            if update_report["target_count"]:
                target_names = ", ".join(
                    target["target_document_number"] or target["target_title"]
                    for target in update_report["targets"]
                )
                update_note = f"\nPhát hiện văn bản cập nhật liên quan đến: {target_names}. Các liên kết vẫn ở trạng thái chờ xác minh."
            messagebox.showinfo("Nhập văn bản thành công", f"Đã đọc {len(pages)} trang và nhận diện {n} đơn vị pháp lý.\n\nBáo cáo phân tích: {report['articles']} điều, {report['clauses']} khoản, {report['points']} điểm.\nGhi chú sửa đổi phát hiện: {report['amendment_notes_detected']}; đã liên kết: {report['footnote_references_linked']}; chưa liên kết: {len(report['unlinked_amendment_notes'])}.\n{structure_note}{amendment_note}{update_note}\nCác liên kết chủ đề là gợi ý và cần được đối chiếu với văn bản gốc.", parent=self)
            self.show_library()
        except Exception as exc:
            logging.exception("PDF import failed")
            messagebox.showerror("Không thể nhập PDF",str(exc),parent=self)

    def show_wiki(self):
        self.clear(); self.topbar("Chủ đề thường gặp","Chọn một hành vi để xem quy định liên quan bằng ngôn ngữ dễ hiểu.")
        wrap=tk.Frame(self.main,bg=BG); wrap.pack(fill="both",expand=True,padx=30,pady=(0,25))
        searchbar=tk.Frame(wrap,bg=BG); searchbar.pack(fill="x",pady=(0,14))
        ent=ttk.Entry(searchbar); ent.pack(side="left",fill="x",expand=True)
        ent.insert(0,"Nhập tên chủ đề...")
        ttk.Button(searchbar,text="Tìm",command=lambda:self.filter_topics(ent.get(),holder)).pack(side="left",padx=8)
        holder=tk.Frame(wrap,bg=BG); holder.pack(fill="both",expand=True)
        self.populate_topics(holder,self.db.topics())
        ent.bind("<Return>",lambda e:self.filter_topics(ent.get(),holder))

    def filter_topics(self,q,holder):
        for w in holder.winfo_children():w.destroy()
        rows=[t for t in self.db.topics() if q.strip().lower() in self.topic_vi(t["name"]).lower() or q.strip().lower() in t["name"].lower()] if q.strip() else self.db.topics()
        self.populate_topics(holder,rows)

    def populate_topics(self,holder,topics):
        if not topics:
            tk.Label(holder,text="Không tìm thấy chủ đề phù hợp.",bg=BG,fg=MUTED).pack(pady=30);return
        for t in topics:
            card=self.panel(holder); card.pack(fill="x",pady=5)
            top=tk.Frame(card,bg="white"); top.pack(fill="x",padx=16,pady=13)
            tk.Label(top,text="◈",bg="white",fg=BLUE,font=("Segoe UI",17)).pack(side="left",padx=(0,12))
            mid=tk.Frame(top,bg="white");mid.pack(side="left",fill="x",expand=True)
            tk.Label(mid,text=self.topic_vi(t["name"]),bg="white",fg=TEXT,font=("Segoe UI",11,"bold")).pack(anchor="w")
            tk.Label(mid,text=self.topic_description_vi(t["name"]),
                     bg="white",fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",pady=(3,0))
            tk.Label(top,text=f"{t['unit_count']} nội dung liên quan",bg="white",fg=MUTED,font=("Segoe UI",9)).pack(side="right",padx=12)
            ttk.Button(top,text="Mở chủ đề  →",command=lambda tid=t["id"],name=t["name"]:self.show_topic(tid,name)).pack(side="right")

    def show_topic(self,topic_id,name):
        self.clear(); self.topbar(self.topic_vi(name),"Các nội dung pháp luật được liên kết với chủ đề này.")
        ttk.Button(self.main,text="←  Quay lại danh sách chủ đề",command=self.show_wiki).pack(anchor="w",padx=30,pady=(0,12))
        intro=self.panel();intro.pack(fill="x",padx=30,pady=(0,10))
        tk.Label(intro,text="Dành cho người dân",bg="white",fg=BLUE,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=16,pady=(12,3))
        tk.Label(intro,text=self.topic_description_vi(name),
                 bg="white",fg=TEXT,font=("Segoe UI",11),wraplength=900,justify="left").pack(anchor="w",padx=16,pady=(0,12))
        rows=self.db.topic_units(topic_id)
        box=self.panel();box.pack(fill="both",expand=True,padx=30,pady=(0,25))
        if not rows:
            tk.Label(box,text="Chưa có nội dung pháp luật nào được liên kết với chủ đề này.",bg="white",fg=MUTED,
                     font=("Segoe UI",11)).pack(anchor="w",padx=20,pady=25)
            tk.Label(box,text="Hãy nhập văn bản PDF để phân tích nội dung và đề xuất liên kết chủ đề.",bg="white",fg=MUTED).pack(anchor="w",padx=20)
            return
        canvas=tk.Canvas(box,bg="white",highlightthickness=0)
        scroll=ttk.Scrollbar(box,orient="vertical",command=canvas.yview)
        inner=tk.Frame(canvas,bg="white")
        inner.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0),window=inner,anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left",fill="both",expand=True,padx=15,pady=12);scroll.pack(side="right",fill="y")
        for u in rows:
            card=tk.Frame(inner,bg="#F7F9FC",highlightbackground="#E7EDF5",highlightthickness=1)
            card.pack(fill="x",pady=6,padx=5)
            ref=" · ".join(x for x in [u["article"],("Khoản "+u["clause"]) if u["clause"] else "",("Điểm "+u["point"]) if u["point"] else ""] if x)
            tk.Label(card,text=ref or u["heading"] or "Trích đoạn văn bản",bg="#F7F9FC",fg=BLUE,
                     font=("Segoe UI",10,"bold")).pack(anchor="w",padx=14,pady=(12,3))
            excerpt=u["content"][:700]+("…" if len(u["content"])>700 else "")
            tk.Label(card,text=excerpt,bg="#F7F9FC",fg="#34445B",justify="left",wraplength=850,
                     font=("Segoe UI",9)).pack(anchor="w",padx=14,pady=4)
            role = u["legal_role"] if "legal_role" in u.keys() else "General rule / review"
            review_state = self.db.topic_review_items("all")
            current = next((x for x in review_state if x["unit_id"] == u["id"] and x["topic_name"] == name), None)
            state_text = {"suggested":"Đề xuất tự động — Chờ xác minh", "verified":"Đã xác minh", "rejected":"Đã từ chối"}.get(current["status"] if current else "suggested", "Chờ xác minh")
            tk.Label(card,text=f"Phân loại: {self.role_vi(role)}  ·  {state_text}",
                     bg="#F7F9FC",fg="#8A641E",justify="left",wraplength=850,
                     font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(2,5))
            tk.Label(card,text="Cách hiểu ngắn gọn: "+self.role_plain_vi(role),
                     bg="#EDF4FF",fg="#315A91",justify="left",wraplength=850,
                     font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(2,5))
            summary=self.db.legal_summary(u["id"])
            if summary and summary["status"]=="verified":
                tk.Label(card,text="Tóm tắt đã rà soát: "+summary["summary"].strip(),
                         bg="#F0FFF7",fg="#27734C",justify="left",wraplength=850,
                         font=("Segoe UI",9)).pack(anchor="w",padx=14,pady=(2,5))
                tk.Label(card,text=f"Rà soát: {summary['reviewer_name']} · Nguồn: {summary['source_reference']}",
                         bg="#F0FFF7",fg="#527462",justify="left",wraplength=850,
                         font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(0,5))
            try:
                amendment_notes=json.loads(u["amendment_notes"] or "[]")
            except (TypeError, ValueError):
                amendment_notes=[]
            for note in amendment_notes:
                note_text=note.get("text", "") if isinstance(note,dict) else str(note)
                tk.Label(card,text=f"Phát hiện ghi chú sửa đổi (chưa xác minh): {note_text}",
                         bg="#FFF8E8",fg="#805A16",justify="left",wraplength=850,
                         font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=4)
            bottom=tk.Frame(card,bg="#F7F9FC");bottom.pack(fill="x",padx=14,pady=(4,12))
            tk.Label(bottom,text=f'{u["title"]}  ·  {u["document_number"] or "Chưa có số hiệu"}  ·  Trang {u["start_page"]}' + (f'–{u["end_page"]}' if 'end_page' in u.keys() and u['end_page'] and u['end_page'] != u['start_page'] else '') + '',
                     bg="#F7F9FC",fg=MUTED,font=("Segoe UI",8)).pack(side="left")
            ttk.Button(bottom,text="Mở PDF",command=lambda p=u["pdf_path"],pg=u["start_page"],title=u["title"]:self.open_reader(p,title,pg)).pack(side="right")
            tk.Label(bottom,text="Gợi ý từ khóa — cần đối chiếu nguồn",
                     bg="#F7F9FC",fg="#A16A19",font=("Segoe UI",8)).pack(side="right",padx=12)

    @staticmethod
    def topic_vi(name):
        # Translate stable topic identifiers for the Vietnamese user interface.
        labels = {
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
        return labels.get(name, name)

    @staticmethod
    def topic_description_vi(name):
        descriptions = {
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
        return descriptions.get(name, "Các quy định pháp luật liên quan đến chủ đề này.")

    @staticmethod
    def role_vi(role):
        # Keep stable internal labels while presenting Vietnamese descriptions to users.
        labels = {
            "Prohibition": "Quy định cấm",
            "Obligation": "Nghĩa vụ",
            "Exception / permission": "Ngoại lệ / cho phép",
            "Procedure": "Trình tự / thủ tục",
            "Definition / scope": "Định nghĩa / phạm vi",
            "General rule / review": "Quy định chung / cần xem xét",
        }
        return labels.get(role, "Quy định chung / cần xem xét")

    @staticmethod
    def role_plain_vi(role):
        descriptions = {
            "Prohibition": "Nội dung này cho biết hành vi nào không được thực hiện.",
            "Obligation": "Nội dung này cho biết người tham gia giao thông cần làm gì.",
            "Exception / permission": "Nội dung này mô tả trường hợp được phép hoặc không áp dụng quy định thông thường.",
            "Procedure": "Nội dung này mô tả các bước, điều kiện hoặc cách thực hiện thủ tục.",
            "Definition / scope": "Nội dung này giải thích phạm vi hoặc ý nghĩa của một khái niệm.",
            "General rule / review": "Nội dung này là quy định chung và cần đối chiếu nguyên văn để hiểu đầy đủ.",
        }
        return descriptions.get(role, "Đây là phần thông tin pháp lý; cần đọc nguyên văn và đối chiếu văn bản gốc.")

    @staticmethod
    def legal_status_vi(status):
        labels = {
            "unknown": "Chưa xác định tình trạng",
            "in_force": "Còn hiệu lực",
            "expired": "Hết hiệu lực",
            "replaced": "Đã bị thay thế",
            "partially_amended": "Được sửa đổi một phần",
        }
        return labels.get(status or "unknown", "Chưa xác định tình trạng")

    @staticmethod
    def build_citation(row):
        location = " · ".join(
            value for value in [
                str(row.get("article") or ""),
                ("Khoản " + str(row["clause"])) if row.get("clause") else "",
                ("Điểm " + str(row["point"])) if row.get("point") else "",
            ] if value
        )
        title = str(row.get("title") or "Văn bản pháp luật")
        number = str(row.get("document_number") or "Chưa có số hiệu")
        page = str(row.get("page_number") or "")
        citation = f"{title} ({number})"
        if location:
            citation += f", {location}"
        if page:
            citation += f", trang PDF {page}"
        return citation

    def show_coming_soon(self):
        self.clear()
        self.topbar("Tính năng đang được cải tiến", "Quét OCR và Chatbot hiện đang được nâng cấp để đảm bảo độ chính xác pháp lý.")
        wrap=tk.Frame(self.main,bg=BG); wrap.pack(fill="both",expand=True,padx=30,pady=(0,25))
        items=[
            (
                "Quét OCR (PDF ảnh / scan)",
                "Đang được cải tiến",
                "Tính năng nhận dạng văn bản từ tệp PDF scan hoặc hình ảnh hiện đang được cải tiến để nâng cao độ chính xác tiếng Việt và bảng biểu.\n\n"
                "Trong thời gian này, bạn có thể nhập các tệp PDF có sẵn lớp văn bản chọn/copy được tại mục Văn bản pháp luật.",
            ),
            (
                "Chatbot hỏi đáp pháp luật",
                "Đang được cải tiến",
                "Trợ lý Chatbot hỏi đáp tự nhiên hiện đang được cải tiến nhằm hạn chế sai sót thông tin pháp lý và luôn gắn trích dẫn nguồn chính xác.\n\n"
                "Trong thời gian này, bạn có thể dùng Trang tra cứu hoặc Tìm theo từ khóa để tra cứu nhanh theo tình huống thường gặp.",
            ),
        ]
        for title, badge, desc in items:
            card=self.panel(wrap); card.pack(fill="x",pady=(0,14))
            header=tk.Frame(card,bg="white"); header.pack(fill="x",padx=18,pady=(16,6))
            tk.Label(header,text=title,bg="white",fg=TEXT,font=("Segoe UI",13,"bold")).pack(side="left")
            tk.Label(header,text=f"  {badge}  ",bg="#FFF8E8",fg="#805A16",font=("Segoe UI",9,"bold")).pack(side="right")
            tk.Label(card,text=desc,bg="white",fg="#34445B",font=("Segoe UI",10),wraplength=900,justify="left").pack(anchor="w",padx=18,pady=(0,16))

    def show_verification(self, default_tab=0):
        self.clear()
        self.topbar("Kiểm tra độ chính xác & Cập nhật nghị định", "Rà soát liên kết chủ đề, ghi chú sửa đổi, liên kết sửa đổi, tóm tắt dễ hiểu và tình trạng văn bản. Mọi kết luận cần có nguồn đối chiếu.")
        notebook = ttk.Notebook(self.main)
        notebook.pack(fill="both", expand=True, padx=30, pady=(0,25))
        topic_tab = tk.Frame(notebook, bg=BG); amendment_tab = tk.Frame(notebook, bg=BG); provision_tab = tk.Frame(notebook, bg=BG); summary_tab = tk.Frame(notebook, bg=BG); document_tab = tk.Frame(notebook, bg=BG)
        notebook.add(topic_tab, text="Liên kết chủ đề")
        notebook.add(amendment_tab, text="Ghi chú sửa đổi")
        notebook.add(provision_tab, text="Liên kết sửa đổi")
        notebook.add(summary_tab, text="Tóm tắt đã rà soát")
        notebook.add(document_tab, text="Tình trạng văn bản")
        self._build_topic_review_tab(topic_tab)
        self._build_amendment_review_tab(amendment_tab)
        self._build_provision_amendment_review_tab(provision_tab)
        self._build_summary_review_tab(summary_tab)
        self._build_document_review_tab(document_tab)
        if 0 <= default_tab < 5:
            notebook.select(default_tab)

    def _build_topic_review_tab(self, parent):
        bar=tk.Frame(parent,bg=BG);bar.pack(fill="x",pady=10)
        state=tk.StringVar(value="Chờ xác minh")
        ttk.Label(bar,text="Lọc trạng thái:").pack(side="left",padx=(8,5))
        combo=ttk.Combobox(bar,textvariable=state,state="readonly",values=["Chờ xác minh","Đã xác minh","Đã từ chối","Tất cả"],width=18)
        combo.pack(side="left")
        labels={"suggested":"Chờ xác minh","verified":"Đã xác minh","rejected":"Đã từ chối","all":"Tất cả"}
        state_codes={"Chờ xác minh":"suggested","Đã xác minh":"verified","Đã từ chối":"rejected","Tất cả":"all"}
        tree=ttk.Treeview(parent,columns=("topic","reference","source","status","page"),show="headings",height=15)
        for col,title,width in [("topic","Chủ đề",190),("reference","Điều khoản",140),("source","Văn bản",210),("status","Trạng thái",130),("page","Trang",60)]:
            tree.heading(col,text=title);tree.column(col,width=width,anchor="w")
        tree.pack(fill="both",expand=True,padx=8,pady=6)
        note=tk.StringVar()
        ttk.Label(parent,text="Ghi chú đối chiếu:").pack(anchor="w",padx=8)
        ttk.Entry(parent,textvariable=note).pack(fill="x",padx=8,pady=4)
        selected={}
        def refresh(*_):
            tree.delete(*tree.get_children());selected.clear()
            for item in self.db.topic_review_items(state_codes.get(state.get(), "suggested")):
                ref=" · ".join(x for x in [item["article"],("Khoản "+item["clause"]) if item["clause"] else "",("Điểm "+item["point"]) if item["point"] else ""] if x)
                iid=tree.insert("","end",values=(self.topic_vi(item["topic_name"]),ref,item["title"],labels.get(item["status"],item["status"]),item["start_page"]))
                selected[iid]=item
        def apply(status):
            iid=tree.focus();item=selected.get(iid)
            if not item:
                messagebox.showwarning("Chưa chọn nội dung","Hãy chọn một liên kết cần rà soát.");return
            if status=="verified" and not note.get().strip():
                messagebox.showwarning("Thiếu ghi chú","Hãy ghi ngắn gọn cách bạn đã đối chiếu với văn bản gốc.");return
            self.db.set_topic_review(item["unit_id"],item["topic_id"],status,note.get())
            note.set("");refresh()
        ttk.Button(bar,text="Làm mới",command=refresh).pack(side="left",padx=8)
        actions=tk.Frame(parent,bg=BG);actions.pack(anchor="e",padx=8,pady=8)
        ttk.Button(actions,text="Đánh dấu đã xác minh",command=lambda:apply("verified")).pack(side="left",padx=4)
        ttk.Button(actions,text="Từ chối liên kết",command=lambda:apply("rejected")).pack(side="left",padx=4)
        ttk.Button(actions,text="Đưa về chờ xác minh",command=lambda:apply("suggested")).pack(side="left",padx=4)
        combo.bind("<<ComboboxSelected>>",refresh);refresh()

    def _build_amendment_review_tab(self, parent):
        tree=ttk.Treeview(parent,columns=("reference","text","status","source"),show="headings",height=14)
        for col,title,width in [("reference","Điều khoản",130),("text","Ghi chú phát hiện trong PDF",430),("status","Trạng thái",110),("source","Nguồn đối chiếu",220)]:
            tree.heading(col,text=title);tree.column(col,width=width,anchor="w")
        tree.pack(fill="both",expand=True,padx=8,pady=10)
        source=tk.StringVar();date=tk.StringVar();memo=tk.StringVar();selected={}
        fields=tk.Frame(parent,bg=BG);fields.pack(fill="x",padx=8)
        ttk.Label(fields,text="Nguồn pháp lý (bắt buộc khi xác minh):").grid(row=0,column=0,sticky="w")
        ttk.Entry(fields,textvariable=source,width=75).grid(row=0,column=1,sticky="ew",padx=5)
        ttk.Label(fields,text="Ngày có hiệu lực (YYYY-MM-DD, nếu biết):").grid(row=1,column=0,sticky="w",pady=4)
        ttk.Entry(fields,textvariable=date,width=24).grid(row=1,column=1,sticky="w",padx=5)
        ttk.Label(fields,text="Ghi chú:").grid(row=2,column=0,sticky="w")
        ttk.Entry(fields,textvariable=memo).grid(row=2,column=1,sticky="ew",padx=5)
        fields.columnconfigure(1,weight=1)
        def refresh():
            tree.delete(*tree.get_children());selected.clear()
            for item in self.db.amendment_review_items("all"):
                iid=tree.insert("","end",values=(item["article"] or ("Chú thích "+item["footnote_reference"]),item["note_text"],{"pending":"Chờ xác minh","verified":"Đã xác minh","rejected":"Đã từ chối"}.get(item["status"],item["status"]),item["source_reference"]))
                selected[iid]=item
        def apply(status):
            item=selected.get(tree.focus())
            if not item:
                messagebox.showwarning("Chưa chọn ghi chú","Hãy chọn một ghi chú sửa đổi.");return
            try:self.db.set_amendment_review(item["id"],status,source.get(),date.get(),memo.get())
            except ValueError as exc:
                messagebox.showerror("Không thể lưu xác minh",str(exc));return
            refresh()
        actions=tk.Frame(parent,bg=BG);actions.pack(anchor="e",padx=8,pady=8)
        ttk.Button(actions,text="Xác minh ghi chú",command=lambda:apply("verified")).pack(side="left",padx=4)
        ttk.Button(actions,text="Từ chối",command=lambda:apply("rejected")).pack(side="left",padx=4)
        ttk.Button(actions,text="Đặt lại chờ xác minh",command=lambda:apply("pending")).pack(side="left",padx=4)
        refresh()

    def _build_provision_amendment_review_tab(self, parent):
        bar=tk.Frame(parent,bg=BG);bar.pack(fill="x",pady=10)
        state=tk.StringVar(value="Tất cả")
        ttk.Label(bar,text="Lọc trạng thái:").pack(side="left",padx=(8,5))
        combo=ttk.Combobox(bar,textvariable=state,state="readonly",width=18,
                           values=["Tất cả","Chờ xác minh","Đã xác minh","Đã từ chối"])
        combo.pack(side="left")
        ttk.Button(bar,text="Làm mới",command=lambda:refresh()).pack(side="left",padx=8)
        history_label=tk.Label(bar,text="",bg=BG,fg=MUTED,font=("Segoe UI",9))
        history_label.pack(side="right",padx=8)

        tree=ttk.Treeview(parent,columns=("source","target","action","evidence","status","reference"),show="headings",height=12)
        headings={
            "source":"Văn bản sửa đổi",
            "target":"Quy định được sửa đổi",
            "action":"Hành vi",
            "evidence":"Dẫn chứng",
            "status":"Trạng thái",
            "reference":"Nguồn xác minh",
        }
        widths={"source":210,"target":190,"action":100,"evidence":250,"status":110,"reference":220}
        for col,title in headings.items():
            tree.heading(col,text=title);tree.column(col,width=widths[col],anchor="w")
        tree.pack(fill="both",expand=True,padx=8,pady=(0,8))

        source=tk.StringVar();date=tk.StringVar();memo=tk.StringVar();selected={}
        fields=tk.Frame(parent,bg=BG);fields.pack(fill="x",padx=8)
        ttk.Label(fields,text="Nguồn pháp lý (bắt buộc khi xác minh):").grid(row=0,column=0,sticky="w")
        ttk.Entry(fields,textvariable=source,width=70).grid(row=0,column=1,sticky="ew",padx=5)
        ttk.Label(fields,text="Ngày có hiệu lực (YYYY-MM-DD):").grid(row=1,column=0,sticky="w",pady=4)
        ttk.Entry(fields,textvariable=date,width=24).grid(row=1,column=1,sticky="w",padx=5)
        ttk.Label(fields,text="Ghi chú:").grid(row=2,column=0,sticky="w")
        ttk.Entry(fields,textvariable=memo,width=70).grid(row=2,column=1,sticky="ew",padx=5)
        fields.columnconfigure(1,weight=1)

        preview_box=tk.Text(parent,height=5,wrap="word",bg="#F5F8FC",fg="#25364D",font=("Segoe UI",9),relief="flat",padx=8,pady=6)
        preview_box.pack(fill="x",padx=8,pady=(6,2))
        preview_box.insert("1.0","Chọn một liên kết ở trên để xem đối chiếu nội dung cũ và nội dung mới từ nghị định.")
        preview_box.configure(state="disabled")

        def refresh():
            tree.delete(*tree.get_children());selected.clear()
            history=self.db.document_update_history()
            verified=sum(entry["verified"] for entry in history)
            pending=sum(entry["pending"] for entry in history)
            history_label.config(text=f"Lịch sử: {len(history)} văn bản cập nhật · {pending} chờ · {verified} đã xác minh")
            status_map={"Tất cả":"all","Chờ xác minh":"pending","Đã xác minh":"verified","Đã từ chối":"rejected"}
            action_map={"amends":"Sửa đổi","replaces":"Thay thế","supplements":"Bổ sung","repeals":"Bãi bỏ"}
            status_label={"pending":"Chờ xác minh","verified":"Đã xác minh","rejected":"Đã từ chối"}
            for item in self.db.provision_amendment_items(status_map[state.get()]):
                target=item["target_article"]
                if item["target_clause"]:
                    target+=f", Khoản {item['target_clause']}"
                if item["target_point"]:
                    target+=f", Điểm {item['target_point']}"
                source_label=f"{item['source_title']} ({item['source_document_number']})".strip()
                iid=tree.insert("","end",values=(
                    source_label,target,action_map.get(item["action"],item["action"]),
                    item["evidence"],status_label.get(item["status"],item["status"]),
                    item["source_reference"]))
                selected[iid]=item

        def select_item(event=None):
            item=selected.get(tree.focus())
            if not item:
                return
            link_rec=AmendmentLinkRecord.from_row(item)
            default_src=f"{item['source_document_number'] or item['source_title']}, {item['source_article']}".strip(", ")
            source.set(link_rec.source_reference or default_src)
            date.set(link_rec.effective_date or "")
            memo.set(item["reviewer_note"] or "")
            details=self.db.provision_amendment_details(link_rec.id)
            old_text=(item["target_content"] or "").strip()[:300]
            new_text=(details.get("source_content","") if details else "").strip()[:400]
            preview_box.configure(state="normal")
            preview_box.delete("1.0","end")
            preview_box.insert("1.0",f"[Quy định cũ] {old_text}\n\n[Nội dung nghị định mới] {new_text}")
            preview_box.configure(state="disabled")

        def apply(status):
            item=selected.get(tree.focus())
            if not item:
                messagebox.showwarning("Chưa chọn liên kết","Hãy chọn một liên kết sửa đổi cần rà soát.");return
            try:
                self.db.set_provision_amendment(item["id"],status,source.get(),date.get(),memo.get())
            except ValueError as exc:
                messagebox.showerror("Không thể lưu xác minh",str(exc));return
            refresh()

        tree.bind("<<TreeviewSelect>>",select_item)
        actions=tk.Frame(parent,bg=BG);actions.pack(anchor="e",padx=8,pady=8)
        ttk.Button(actions,text="Xác minh liên kết",command=lambda:apply(VerificationStatus.VERIFIED.value)).pack(side="left",padx=4)
        ttk.Button(actions,text="Từ chối",command=lambda:apply(VerificationStatus.REJECTED.value)).pack(side="left",padx=4)
        ttk.Button(actions,text="Đặt lại chờ xác minh",command=lambda:apply(VerificationStatus.PENDING.value)).pack(side="left",padx=4)
        combo.bind("<<ComboboxSelected>>",lambda event:refresh())
        refresh()

    def _build_summary_review_tab(self, parent):
        tree=ttk.Treeview(parent,columns=("location","source","summary","status"),show="headings",height=12)
        headings={"location":"Điều – Khoản – Điểm","source":"Văn bản","summary":"Tóm tắt người dân","status":"Trạng thái"}
        widths={"location":180,"source":220,"summary":430,"status":110}
        for col,title in headings.items():
            tree.heading(col,text=title);tree.column(col,width=widths[col],anchor="w")
        tree.pack(fill="both",expand=True,padx=8,pady=(10,8))

        fields=tk.Frame(parent,bg=BG);fields.pack(fill="x",padx=8)
        tk.Label(fields,text="Tóm tắt ngắn bằng ngôn ngữ dễ hiểu:",bg=BG,fg=TEXT,
                 font=("Segoe UI",9,"bold")).grid(row=0,column=0,sticky="w")
        summary=tk.Text(fields,height=4,wrap="word")
        summary.grid(row=1,column=0,columnspan=2,sticky="ew",padx=(0,5),pady=(4,8))
        ttk.Label(fields,text="Nguồn pháp lý (bắt buộc khi xác minh):").grid(row=2,column=0,sticky="w")
        source=tk.StringVar();reviewer=tk.StringVar();memo=tk.StringVar();selected={}
        ttk.Entry(fields,textvariable=source,width=70).grid(row=2,column=1,sticky="ew",padx=5)
        ttk.Label(fields,text="Người/đơn vị đã rà soát:").grid(row=3,column=0,sticky="w",pady=4)
        ttk.Entry(fields,textvariable=reviewer,width=70).grid(row=3,column=1,sticky="ew",padx=5)
        ttk.Label(fields,text="Ghi chú rà soát:").grid(row=4,column=0,sticky="w")
        ttk.Entry(fields,textvariable=memo,width=70).grid(row=4,column=1,sticky="ew",padx=5)
        fields.columnconfigure(1,weight=1)

        def refresh():
            tree.delete(*tree.get_children());selected.clear()
            status_label={"draft":"Bản nháp","verified":"Đã rà soát","rejected":"Đã từ chối"}
            for item in self.db.legal_units_for_summary():
                location=" · ".join(value for value in [
                    item["article"] or "",
                    ("Khoản "+item["clause"]) if item["clause"] else "",
                    ("Điểm "+item["point"]) if item["point"] else "",
                ] if value)
                iid=tree.insert("","end",values=(
                    location or "Đơn vị pháp lý",
                    f"{item['title']} ({item['document_number'] or 'Chưa có số hiệu'})",
                    item["summary"] or "",status_label.get(item["status"],"Chưa có tóm tắt")))
                selected[iid]=item

        def select_item(event=None):
            item=selected.get(tree.focus())
            if not item:return
            summary.delete("1.0","end")
            summary.insert("1.0",item["summary"] or "")
            source.set(item["source_reference"] or "")
            reviewer.set(item["reviewer_name"] or "")
            memo.set(item["reviewer_note"] or "")

        def apply(status):
            item=selected.get(tree.focus())
            if not item:
                messagebox.showwarning("Chưa chọn quy định","Hãy chọn một Điều, Khoản hoặc Điểm cần tóm tắt.");return
            try:
                self.db.set_legal_summary(
                    item["unit_id"],summary.get("1.0","end"),status,
                    source.get(),reviewer.get(),memo.get())
            except ValueError as exc:
                messagebox.showerror("Không thể lưu tóm tắt",str(exc));return
            refresh()

        tree.bind("<<TreeviewSelect>>",select_item)
        actions=tk.Frame(parent,bg=BG);actions.pack(anchor="e",padx=8,pady=8)
        ttk.Button(actions,text="Xác minh tóm tắt",command=lambda:apply("verified")).pack(side="left",padx=4)
        ttk.Button(actions,text="Lưu bản nháp",command=lambda:apply("draft")).pack(side="left",padx=4)
        ttk.Button(actions,text="Từ chối",command=lambda:apply("rejected")).pack(side="left",padx=4)
        refresh()

    def _build_document_review_tab(self, parent):
        tree=ttk.Treeview(parent,columns=("title","number","status","source","checked"),show="headings",height=13)
        for col,title,width in [("title","Văn bản",260),("number","Số hiệu",120),("status","Tình trạng",130),("source","Nguồn",260),("checked","Ngày kiểm tra",110)]:
            tree.heading(col,text=title);tree.column(col,width=width,anchor="w")
        tree.pack(fill="both",expand=True,padx=8,pady=10)
        selected={}
        def refresh():
            tree.delete(*tree.get_children());selected.clear()
            for item in self.db.document_review_items():
                iid=tree.insert("","end",values=(item["title"],item["document_number"],{"unknown":"Chưa xác định","in_force":"Còn hiệu lực","partially_amended":"Đã được sửa đổi một phần","replaced":"Đã bị thay thế","expired":"Hết hiệu lực"}.get(item["legal_status"],item["legal_status"]),item["status_source"],item["status_checked_at"]))
                selected[iid]=item
        controls=tk.Frame(parent,bg=BG);controls.pack(fill="x",padx=8,pady=8)
        status=tk.StringVar(value="Chưa xác định");source=tk.StringVar();date=tk.StringVar()
        ttk.Combobox(controls,textvariable=status,state="readonly",values=["Chưa xác định","Còn hiệu lực","Đã được sửa đổi một phần","Đã bị thay thế","Hết hiệu lực"],width=22).pack(side="left",padx=4)
        ttk.Entry(controls,textvariable=source,width=45).pack(side="left",padx=4)
        ttk.Entry(controls,textvariable=date,width=14).pack(side="left",padx=4)
        def apply():
            item=selected.get(tree.focus())
            if not item:
                messagebox.showwarning("Chưa chọn văn bản","Hãy chọn văn bản cần cập nhật.");return
            try:self.db.set_document_legal_status(item["id"],{"Chưa xác định":"unknown","Còn hiệu lực":"in_force","Đã được sửa đổi một phần":"partially_amended","Đã bị thay thế":"replaced","Hết hiệu lực":"expired"}.get(status.get(),"unknown"),source.get(),date.get())
            except ValueError as exc:
                messagebox.showerror("Không thể lưu tình trạng",str(exc));return
            refresh()
        ttk.Button(controls,text="Lưu tình trạng",command=apply).pack(side="left",padx=4)
        ttk.Label(parent,text="Mọi tình trạng khác “Chưa xác định” phải kèm nguồn kiểm tra.",background=BG,foreground=MUTED).pack(anchor="w",padx=8)
        refresh()

    def show_structure(self):
        self.clear(); self.topbar("Cấu trúc văn bản", "Duyệt văn bản theo thứ bậc Chương → Điều → Khoản → Điểm.")
        docs = self.db.documents()
        if not docs:
            tk.Label(self.main, text="Thư viện chưa có văn bản. Hãy nhập PDF để bắt đầu.",
                     bg=BG, fg=MUTED, font=("Segoe UI", 11)).pack(anchor="w", padx=30, pady=25)
            return
        toolbar = tk.Frame(self.main, bg=BG); toolbar.pack(fill="x", padx=30, pady=(0, 12))
        tk.Label(toolbar, text="Chọn văn bản:", bg=BG, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 8))
        labels = [f"{d['title']}  ({d['document_number'] or 'Chưa có số hiệu'})" for d in docs]
        selected = tk.StringVar(value=labels[0])
        combo = ttk.Combobox(toolbar, textvariable=selected, values=labels, state="readonly", width=65)
        combo.pack(side="left", fill="x", expand=True)
        body = tk.Frame(self.main, bg=BG); body.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        left = self.panel(body); left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = self.panel(body); right.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="Mục lục pháp lý", bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=10)
        tree = ttk.Treeview(left, columns=("pages",), show="tree headings", selectmode="browse")
        tree.heading("#0", text="Cấu trúc"); tree.heading("pages", text="Trang")
        tree.column("#0", width=430, anchor="w"); tree.column("pages", width=65, anchor="center")
        tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        tk.Label(right, text="Nội dung và ngữ cảnh", bg="white", fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=10)
        detail = tk.Text(right, wrap="word", font=("Segoe UI", 10), relief="flat", padx=12, pady=8,
                         bg="white", fg="#34445B")
        detail.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        detail.insert("1.0", "Chọn một Điều, Khoản hoặc Điểm trong mục lục để xem nội dung và ngữ cảnh.")
        detail.configure(state="disabled")
        current = {"units": [], "lookup": {}}

        def load_document(event=None):
            for item in tree.get_children(): tree.delete(item)
            did = docs[labels.index(selected.get())]["id"]
            units = self.db.document_units(did)
            current["units"] = units
            current["lookup"] = {u["id"]: u for u in units}
            chapter_nodes = {}; article_nodes = {}; clause_nodes = {}
            for u in units:
                kind = u["unit_type"]
                page_text = str(u["start_page"] or "")
                if kind == "article":
                    chapter_key = u["chapter"] or "Văn bản"
                    if chapter_key not in chapter_nodes:
                        chapter_nodes[chapter_key] = tree.insert("", "end", text=chapter_key, values=("",), open=True)
                    title = f"{u['article']} — {u['heading']}".strip(" —")
                    node = tree.insert(chapter_nodes[chapter_key], "end", iid=f"u{u['id']}", text=title, values=(page_text,), open=True)
                    article_nodes[u["article"]] = node
                elif kind == "clause":
                    parent = article_nodes.get(u["article"])
                    if parent:
                        node = tree.insert(parent, "end", iid=f"u{u['id']}", text=f"Khoản {u['clause']}", values=(page_text,))
                        clause_nodes[(u["article"], u["clause"])] = node
                elif kind == "point":
                    parent = clause_nodes.get((u["article"], u["clause"])) or article_nodes.get(u["article"])
                    if parent:
                        tree.insert(parent, "end", iid=f"u{u['id']}", text=f"Điểm {u['point']}", values=(page_text,))
            if not units:
                detail.configure(state="normal"); detail.delete("1.0", "end")
                detail.insert("1.0", "Không nhận diện được cấu trúc pháp lý trong văn bản này. Có thể PDF không có lớp văn bản hoặc định dạng khác với mẫu parser hỗ trợ.")
                detail.configure(state="disabled")

        def show_unit(event=None):
            selection = tree.selection()
            if not selection or not selection[0].startswith("u"): return
            unit = current["lookup"].get(int(selection[0][1:]))
            if not unit: return
            unit_rec = LegalUnitRecord.from_row(unit)
            siblings = current["units"]
            context = []
            if unit_rec.unit_type in ("clause", "point"):
                article = next((x for x in siblings if x["unit_type"] == "article" and x["article"] == unit_rec.article), None)
                if article: context.append(("Ngữ cảnh — " + article["article"] + " " + article["heading"], article["content"]))
            if unit_rec.unit_type == "point":
                clause = next((x for x in siblings if x["unit_type"] == "clause" and x["article"] == unit_rec.article and x["clause"] == unit_rec.clause), None)
                if clause: context.append(("Ngữ cảnh — Khoản " + unit_rec.clause, clause["content"]))
            heading = unit_rec.article
            if unit_rec.clause: heading += " · Khoản " + unit_rec.clause
            if unit_rec.point: heading += " · Điểm " + unit_rec.point
            content = "\n\n".join([f"{title}\n{text}" for title, text in context] + [f"NỘI DUNG ĐƯỢC CHỌN — {heading}\n{unit_rec.content}"])
            amendments = self.db.unit_amendments(unit_rec.id)
            if amendments:
                action_map = {"amends": "Sửa đổi", "replaces": "Thay thế", "supplements": "Bổ sung", "repeals": "Bãi bỏ"}
                status_map = {"verified": "Đã xác minh", "pending": "Chờ xác minh", "rejected": "Đã từ chối"}
                amend_lines = ["--- CẬP NHẬT TỪ NGHỊ ĐỊNH MỚI ---"]
                for am in amendments:
                    src = am["source_document_number"] or am["source_title"]
                    amend_lines.append(
                        f"• [{status_map.get(am['status'], am['status'])}] {action_map.get(am['action'], am['action'])} "
                        f"theo {src} ({am['source_article']}):\n{(am['source_content'] or '').strip()[:500]}"
                    )
                content += "\n\n" + "\n\n".join(amend_lines)
            content += f"\n\nNguồn: {unit['title']} ({unit['document_number'] or 'Chưa có số hiệu'})\nTrang PDF: {unit['start_page']}" + (f"–{unit['end_page']}" if unit['end_page'] and unit['end_page'] != unit['start_page'] else "")
            detail.configure(state="normal"); detail.delete("1.0", "end"); detail.insert("1.0", content); detail.configure(state="disabled")
            self.selected_structure_unit = unit

        def open_source(event=None):
            unit = getattr(self, "selected_structure_unit", None)
            if unit: self.open_reader(unit["pdf_path"], unit["title"], unit["start_page"])

        tree.bind("<<TreeviewSelect>>", show_unit)
        tree.bind("<Double-1>", open_source)
        ttk.Button(right, text="Mở vị trí trong PDF", command=open_source).pack(anchor="e", padx=12, pady=(0, 10))
        combo.bind("<<ComboboxSelected>>", load_document)
        load_document()

    def show_search(self, initial_query=""):
        self.clear()
        self.topbar("Tìm theo từ khóa", "Nhập hành vi hoặc nội dung cần hỏi. Kết quả được ưu tiên theo Điều – Khoản – Điểm và luôn dẫn về trang PDF gốc.")
        self.search_page(initial_query)

    def run_search(self, q):
        self.show_search(q)
        self.perform_search()

    def run_situation(self, scenario):
        self.show_search(scenario["search_query"])
        self.perform_search()

    def search_page(self, initial_query=""):
        wrap=tk.Frame(self.main,bg=BG);wrap.pack(fill="x",padx=30,pady=(0,12))
        query_panel=self.panel(wrap);query_panel.pack(fill="x",pady=(0,10))
        tk.Label(query_panel,text="Nội dung cần tìm",bg="white",fg=TEXT,font=("Segoe UI",10,"bold")).pack(anchor="w",padx=15,pady=(13,5))
        row=tk.Frame(query_panel,bg="white");row.pack(fill="x",padx=15,pady=(0,12))
        self.search_entry=ttk.Entry(row,font=("Segoe UI",11))
        self.search_entry.pack(side="left",fill="x",expand=True,ipady=3)
        if initial_query:self.search_entry.insert(0,initial_query)
        ttk.Button(row,text="Tra cứu",command=self.perform_search).pack(side="left",padx=(8,0))
        self.search_entry.bind("<Return>",lambda e:self.perform_search())
        self.simple_situation=tk.Frame(query_panel,bg="#EDF4FF")
        tk.Label(self.simple_situation,text="",bg="#EDF4FF",fg="#315A91",
                 font=("Segoe UI",9),wraplength=900,justify="left").pack(anchor="w",padx=12,pady=8)

        advanced_section=tk.Frame(wrap,bg=BG)
        advanced_section.pack(fill="x")
        filters_toggle=ttk.Button(advanced_section,text="Tùy chọn nâng cao  ▾")
        filters_toggle.pack(anchor="w",pady=(0,8))
        filters=self.panel(advanced_section)
        def toggle_filters():
            if filters.winfo_manager():
                filters.pack_forget()
                filters_toggle.config(text="Tùy chọn nâng cao  ▾")
            else:
                filters.pack(fill="x")
                filters_toggle.config(text="Ẩn tùy chọn nâng cao  ▴")
        filters_toggle.config(command=toggle_filters)
        tk.Label(filters,text="Bộ lọc",bg="white",fg=TEXT,font=("Segoe UI",10,"bold")).grid(row=0,column=0,sticky="w",padx=15,pady=(12,7))
        docs=self.db.documents()
        self.search_doc_options={"Tất cả văn bản":None}
        for d in docs:
            base_label=f'{d["title"]} · {d["document_number"] or "Chưa có số hiệu"}'
            label=base_label
            if label in self.search_doc_options:
                label=f'{base_label} · nhập {d["imported_at"]}'
                copy_number=2
                while label in self.search_doc_options:
                    label=f'{base_label} · bản sao {copy_number}'
                    copy_number+=1
            self.search_doc_options[label]=d["id"]
        topics=self.db.topics()
        self.search_topic_options={"Tất cả chủ đề":None}
        for topic in topics:
            self.search_topic_options[self.topic_vi(topic["name"])]=topic["id"]
        self.search_filter_vars={}

        labels=[("Văn bản",list(self.search_doc_options)),
                ("Chủ đề",list(self.search_topic_options)),
                ("Loại đơn vị",["Tất cả","Điều","Khoản","Điểm"]),
                ("Vai trò pháp lý",["Tất cả","Quy định cấm","Nghĩa vụ","Ngoại lệ / cho phép","Trình tự / thủ tục","Định nghĩa / phạm vi","Quy định chung / cần xem xét"]),
                ("Cách khớp",["Tất cả từ","Bất kỳ từ nào","Cụm từ chính xác"])]
        self.search_combo_vars={}
        internal_roles={"Quy định cấm":"Prohibition","Nghĩa vụ":"Obligation","Ngoại lệ / cho phép":"Exception / permission",
                        "Trình tự / thủ tục":"Procedure","Định nghĩa / phạm vi":"Definition / scope",
                        "Quy định chung / cần xem xét":"General rule / review"}
        for idx,(label,values) in enumerate(labels):
            r=1+(idx//3)*2;c=idx%3
            tk.Label(filters,text=label,bg="white",fg=MUTED,font=("Segoe UI",8)).grid(row=r,column=c,sticky="w",padx=15,pady=(4,3))
            var=tk.StringVar(value=values[0] if label not in ("Cách khớp",) else "Tất cả từ")
            combo=ttk.Combobox(filters,textvariable=var,values=values,state="readonly",width=32 if label in ("Văn bản","Chủ đề") else 23)
            combo.grid(row=r+1,column=c,sticky="ew",padx=15,pady=(0,10))
            self.search_combo_vars[label]=var
        for c in range(3):filters.grid_columnconfigure(c,weight=1)
        option_row=tk.Frame(filters,bg="white");option_row.grid(row=5,column=0,columnspan=3,sticky="ew",padx=15,pady=(0,12))
        self.include_suggested_var=tk.BooleanVar(value=False)
        ttk.Checkbutton(option_row,text="Cho phép kết quả từ liên kết chủ đề chưa xác minh",variable=self.include_suggested_var).pack(side="left")
        ttk.Button(option_row,text="Xóa bộ lọc",command=self.reset_search_filters).pack(side="right")
        self._search_role_map=internal_roles
        self.results=tk.Frame(self.main,bg=BG);self.results.pack(fill="both",expand=True,padx=30,pady=(5,25))
        tk.Label(self.results,text="Nhập từ khóa hoặc chọn bộ lọc để bắt đầu tra cứu.",bg=BG,fg=MUTED).pack(anchor="w",pady=15)

    def reset_search_filters(self):
        defaults={"Văn bản":"Tất cả văn bản","Chủ đề":"Tất cả chủ đề","Loại đơn vị":"Tất cả",
                  "Vai trò pháp lý":"Tất cả","Cách khớp":"Tất cả từ"}
        for key,value in defaults.items():self.search_combo_vars[key].set(value)
        self.include_suggested_var.set(False)
        self.search_entry.delete(0,"end")
        for w in self.results.winfo_children():w.destroy()
        tk.Label(self.results,text="Bộ lọc đã được xóa. Nhập từ khóa hoặc chọn điều kiện mới.",bg=BG,fg=MUTED).pack(anchor="w",pady=15)

    def _adjust_reading_font(self, delta):
        self.reading_font_size=max(9,min(16,self.reading_font_size+delta))
        for reading in self.reading_text_widgets:
            widget=reading["widget"]
            widget.configure(font=("Segoe UI",self.reading_font_size))
            if not reading["expanded"]:
                height=round(reading["preview_height"]*self.reading_font_size/10)
                widget.configure(height=max(reading["preview_height"],min(18,height)))
        self.reading_size_label.config(text=f"{self.reading_font_size} pt")

    def _highlight_reading_terms(self, widget):
        terms=sorted(
            {term for term in re.findall(r"\w+",self._result_highlight_query,flags=re.UNICODE) if len(term)>1},
            key=len,reverse=True,
        )[:8]
        widget.tag_configure("search_match",background="#FFE39A",foreground="#172B4D")
        for term in terms:
            start="1.0"
            while True:
                match=widget.search(term,start,stopindex="end-1c",nocase=True)
                if not match:
                    break
                end=f"{match}+{len(term)}c"
                widget.tag_add("search_match",match,end)
                start=end

    def perform_search(self):
        original_query=self.search_entry.get().strip()
        q=original_query
        scenario=resolve_simple_query(q)
        if scenario:
            q=scenario["search_query"]
            if getattr(self,"simple_situation",None):
                for child in self.simple_situation.winfo_children():child.destroy()
                tk.Label(self.simple_situation,text=f"Tình huống được hiểu là: {scenario['label']}. {scenario['summary']}",
                         bg="#EDF4FF",fg="#315A91",font=("Segoe UI",9),
                         wraplength=900,justify="left").pack(anchor="w",padx=12,pady=8)
                self.simple_situation.pack(fill="x",padx=15,pady=(0,12))
            topic_label=next((label for label in self.search_topic_options if label==next(
                (self.topic_vi(name) for name in self.db.topics() if name["name"]==scenario["topic"]), ""
            )), "Tất cả chủ đề")
            if topic_label != "Tất cả chủ đề":
                self.search_combo_vars["Chủ đề"].set(topic_label)
                self.include_suggested_var.set(True)
        else:
            if getattr(self,"simple_situation",None):
                self.simple_situation.pack_forget()
        doc_label=self.search_combo_vars["Văn bản"].get()
        topic_label=self.search_combo_vars["Chủ đề"].get()
        unit_label=self.search_combo_vars["Loại đơn vị"].get()
        role_label=self.search_combo_vars["Vai trò pháp lý"].get()
        match_label=self.search_combo_vars["Cách khớp"].get()
        document_id=self.search_doc_options.get(doc_label)
        topic_id=self.search_topic_options.get(topic_label)
        unit_types={"Điều":"article","Khoản":"clause","Điểm":"point"}
        match_modes={"Tất cả từ":"all","Bất kỳ từ nào":"any","Cụm từ chính xác":"phrase"}
        role=self._search_role_map.get(role_label)
        has_filter=bool(document_id or topic_id or unit_label!="Tất cả" or role)
        for w in self.results.winfo_children():w.destroy()
        self.reading_text_widgets=[]
        self._result_highlight_query=f"{original_query} {q}".strip()
        if not q and not has_filter:
            tk.Label(self.results,text="Hãy nhập từ khóa hoặc chọn ít nhất một bộ lọc.",bg=BG,fg=MUTED).pack(anchor="w",pady=15);return
        try:
            rows=self.db.search_advanced(query=q,match_mode=match_modes[match_label],document_id=document_id,
                topic_id=topic_id,unit_type=unit_types.get(unit_label),legal_role=role,
                include_suggested=self.include_suggested_var.get(),limit=100)
        except Exception as exc:
            messagebox.showerror("Không thể thực hiện tra cứu",f"Đã xảy ra lỗi khi tìm kiếm:\n{exc}")
            return
        if q:
            self.db.add_search_history(q,match_modes[match_label])
        tk.Label(self.results,text=f"Tìm thấy {len(rows)} kết quả" + (" · giới hạn 100 kết quả" if len(rows)>=100 else ""),
                 bg=BG,fg=TEXT,font=("Segoe UI",11,"bold")).pack(anchor="w",pady=(0,8))
        if not rows:
            empty=tk.Frame(self.results,bg="#FFF8E8",highlightbackground="#ECDDAF",highlightthickness=1)
            empty.pack(fill="x",pady=10)
            tk.Label(empty,text="Chưa tìm thấy nội dung phù hợp",
                     bg="#FFF8E8",fg="#805A16",font=("Segoe UI",11,"bold"),
                     wraplength=900,justify="left").pack(anchor="w",padx=16,pady=(14,4))
            tk.Label(empty,text="Hãy thử dùng cụm từ ngắn hơn, tìm theo chủ đề thường gặp hoặc bỏ một bộ lọc.",
                     bg="#FFF8E8",fg="#805A16",wraplength=900,justify="left",
                     font=("Segoe UI",9)).pack(anchor="w",padx=16,pady=(0,4))
            ttk.Button(empty,text="Tìm chủ đề thường gặp",command=self.show_wiki).pack(anchor="w",padx=16,pady=(4,14))
            return
        reading_controls=tk.Frame(self.results,bg=BG)
        reading_controls.pack(fill="x",pady=(0,8))
        tk.Label(reading_controls,text="Cỡ chữ nội dung",bg=BG,fg=MUTED,
                 font=("Segoe UI",9)).pack(side="left",padx=(0,8))
        ttk.Button(reading_controls,text="A−",width=4,
                   command=lambda:self._adjust_reading_font(-1)).pack(side="left")
        self.reading_size_label=tk.Label(reading_controls,text=f"{self.reading_font_size} pt",
                                         bg=BG,fg=TEXT,width=6,font=("Segoe UI",9))
        self.reading_size_label.pack(side="left")
        ttk.Button(reading_controls,text="A+",width=4,
                   command=lambda:self._adjust_reading_font(1)).pack(side="left")
        for r in rows:
            card=self.panel(self.results);card.pack(fill="x",pady=5)
            identifier=[]
            if r["article"]:identifier.append(str(r["article"]))
            if r["clause"]:identifier.append("Khoản "+str(r["clause"]))
            if r["point"]:identifier.append("Điểm "+str(r["point"]))
            location=" · ".join(identifier) if identifier else ("Kết quả theo trang – chưa gắn cấu trúc" if r["entity_type"]=="page" else "Đơn vị pháp lý")
            tk.Label(card,text=location,bg="white",fg=BLUE,font=("Segoe UI",10,"bold")).pack(anchor="w",padx=14,pady=(11,2))
            tk.Label(card,text=r["title"],bg="white",fg=TEXT,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=14)
            page_text=f'Trang PDF {r["page_number"]}'
            if r["end_page"] and r["end_page"]!=r["page_number"]:page_text+=f'–{r["end_page"]}'
            metadata=f'{r["document_number"] or "Chưa có số hiệu"}  ·  {page_text}'
            if r["legal_role"]:metadata+='  ·  '+self.role_vi(r["legal_role"])
            tk.Label(card,text=metadata,bg="white",fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(2,0))
            if r["legal_role"]:
                tk.Label(card,text="Cách hiểu ngắn gọn: "+self.role_plain_vi(r["legal_role"]),
                         bg="#EDF4FF",fg="#315A91",wraplength=930,justify="left",
                         font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(6,0))
            has_verified_summary=False
            if r["entity_type"]=="unit":
                amendments=self.db.unit_amendments(r["entity_id"])
                if amendments:
                    am=amendments[0]
                    action_map={"amends":"Sửa đổi","replaces":"Thay thế","supplements":"Bổ sung","repeals":"Bãi bỏ"}
                    src=am["source_document_number"] or am["source_title"]
                    if am["status"]=="verified":
                        am_bg,am_border,am_fg="#FFF8E8","#E6C987","#805A16"
                        am_title=f"Đã được {action_map.get(am['action'],am['action']).lower()} bởi {src} ({am['source_article']})"
                        am_body=(am["source_content"] or "").strip()[:320]
                    else:
                        am_bg,am_border,am_fg="#F3F6FA","#DCE5F0","#536277"
                        am_title=f"Gợi ý {action_map.get(am['action'],am['action']).lower()} (chờ xác minh) từ {src} ({am['source_article']})"
                        am_body=(am["evidence"] or "").strip()[:220]
                    am_box=tk.Frame(card,bg=am_bg,highlightbackground=am_border,highlightthickness=1)
                    am_box.pack(fill="x",padx=14,pady=(8,0))
                    tk.Label(am_box,text=am_title,bg=am_bg,fg=am_fg,font=("Segoe UI",8,"bold"),wraplength=900,justify="left").pack(anchor="w",padx=10,pady=(6,2))
                    if am_body:
                        tk.Label(am_box,text=am_body,bg=am_bg,fg=am_fg,font=("Segoe UI",8),wraplength=900,justify="left").pack(anchor="w",padx=10,pady=(0,6))
                summary=self.db.legal_summary(r["entity_id"])
                if summary and summary["status"]=="verified":
                    has_verified_summary=True
                    summary_box=tk.Frame(card,bg="#F0FFF7",highlightbackground="#CDE9D8",highlightthickness=1)
                    summary_box.pack(fill="x",padx=14,pady=(10,0))
                    tk.Label(summary_box,text="Hiểu nhanh · Tóm tắt đã rà soát",
                             bg="#F0FFF7",fg="#27734C",font=("Segoe UI",9,"bold")).pack(
                                 anchor="w",padx=11,pady=(8,2))
                    tk.Label(summary_box,text=summary["summary"].strip(),
                             bg="#F0FFF7",fg="#244B36",wraplength=900,justify="left",
                             font=("Segoe UI",10)).pack(anchor="w",padx=11,pady=(0,5))
                    tk.Label(summary_box,text=f"Người rà soát: {summary['reviewer_name']} · Nguồn: {summary['source_reference']}",
                             bg="#F0FFF7",fg="#527462",wraplength=900,justify="left",
                             font=("Segoe UI",8)).pack(anchor="w",padx=11,pady=(0,8))
            source_text=(r.get("content") or "") if r["entity_type"]=="unit" else (r.get("excerpt") or r.get("content") or "")
            preview_limit=800
            content_box=tk.Frame(card,bg="#F5F8FC",highlightbackground="#DCE5F0",highlightthickness=1)
            content_box.pack(fill="x",padx=14,pady=(9,0))
            tk.Label(content_box,text="Nội dung trong văn bản gốc" if r["entity_type"]=="unit" else "Đoạn văn bản liên quan",
                     bg="#F5F8FC",fg="#28466E",font=("Segoe UI",9,"bold")).pack(
                         anchor="w",padx=11,pady=(8,3))
            if r["entity_type"]=="unit" and not has_verified_summary:
                tk.Label(content_box,text="Chưa có tóm tắt dễ hiểu đã được rà soát. Nội dung dưới đây là nguyên văn.",
                         bg="#F5F8FC",fg=MUTED,wraplength=900,justify="left",
                         font=("Segoe UI",8)).pack(anchor="w",padx=11,pady=(0,4))
            preview_text=source_text[:preview_limit]
            preview_height=max(2,min(10,preview_text.count("\n")+1+len(preview_text)//110))
            content_frame=tk.Frame(content_box,bg="#F5F8FC")
            content_frame.pack(fill="x",padx=11,pady=(0,5))
            content_text=tk.Text(content_frame,height=preview_height,wrap="word",bg="#F5F8FC",
                                 fg="#25364D",relief="flat",borderwidth=0,
                                 font=("Segoe UI",self.reading_font_size),padx=0,pady=0)
            content_text.pack(side="left",fill="both",expand=True)
            content_scroll=ttk.Scrollbar(content_frame,orient="vertical",command=content_text.yview)
            content_text.configure(yscrollcommand=content_scroll.set)
            content_text.insert("1.0",preview_text)
            self._highlight_reading_terms(content_text)
            content_text.configure(state="disabled")
            reading_state={"widget":content_text,"preview_height":preview_height,"expanded":False}
            self.reading_text_widgets.append(reading_state)
            if len(source_text)>preview_limit:
                content_toggle=ttk.Button(content_box,text="Xem toàn bộ nội dung")
                def toggle_content(text=source_text,reader=content_text,scrollbar=content_scroll,
                                   button_state=reading_state,button=content_toggle,
                                   collapsed_height=preview_height):
                    button_state["expanded"]=not button_state["expanded"]
                    reader.configure(state="normal")
                    reader.delete("1.0","end")
                    reader.insert("1.0",text if button_state["expanded"] else text[:preview_limit])
                    self._highlight_reading_terms(reader)
                    reader.configure(state="disabled",height=18 if button_state["expanded"] else collapsed_height)
                    if button_state["expanded"]:
                        scrollbar.pack(side="right",fill="y")
                    else:
                        scrollbar.pack_forget()
                        reader.yview_moveto(0)
                    button.config(text="Thu gọn" if button_state["expanded"] else "Xem toàn bộ nội dung")
                content_toggle.config(command=toggle_content)
                content_toggle.pack(anchor="w",padx=8,pady=(0,7))
            status_text=self.legal_status_vi(r.get("legal_status"))
            status_detail=r.get("status_source") or ""
            checked=r.get("status_checked_at") or ""
            status_line=f"Tình trạng: {status_text}"
            if r.get("effective_date"):
                status_line+=f" · Có hiệu lực từ {r['effective_date']}"
            if checked:
                status_line+=f" · Kiểm tra: {checked}"
            status_color="#805A16" if r.get("legal_status") in ("unknown","replaced","expired","partially_amended") else "#27845C"
            tk.Label(card,text=status_line,bg="#FFF8E8",fg=status_color,wraplength=930,justify="left",
                     font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(7,0))
            if status_detail:
                tk.Label(card,text="Nguồn tình trạng: "+status_detail,bg="#FFF8E8",fg="#805A16",
                         wraplength=930,justify="left",font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(2,0))
            citation=self.build_citation(r)
            tk.Label(card,text="Trích dẫn: "+citation,bg="#F3F6FA",fg="#536277",
                     wraplength=930,justify="left",font=("Segoe UI",8)).pack(anchor="w",padx=14,pady=(6,0))
            bottom=tk.Frame(card,bg="white");bottom.pack(fill="x",padx=12,pady=(0,10))
            def copy_citation(text=citation):
                self.clipboard_clear()
                self.clipboard_append(text)
                messagebox.showinfo("Đã sao chép","Đã sao chép trích dẫn vào clipboard.",parent=self)
            def save_result(row=r,text=citation):
                try:
                    count=self.db.save_search_result(row,text)
                    if count:
                        messagebox.showinfo("Đã lưu","Kết quả đã được lưu trong danh mục “Kết quả đã lưu”.",parent=self)
                    else:
                        messagebox.showinfo("Đã lưu trước đó","Kết quả này đã có trong danh mục đã lưu.",parent=self)
                except ValueError as exc:
                    messagebox.showwarning("Không thể lưu",str(exc),parent=self)
            ttk.Button(bottom,text="Sao chép trích dẫn",command=copy_citation).pack(side="right",padx=(8,0))
            ttk.Button(bottom,text="Lưu kết quả",command=save_result).pack(side="right",padx=(8,0))
            ttk.Button(bottom,text="Mở vị trí trong PDF",command=lambda path=r["pdf_path"],page=r["page_number"],title=r["title"]:self.open_reader(path,title,page)).pack(side="right")

    def open_reader(self,path,title,page=1):
        if pymupdf is None:
            messagebox.showerror(
                "Thiếu thư viện đọc PDF",
                "Không thể mở PDF vì PyMuPDF chưa được cài. Hãy kích hoạt venv và chạy "
                "'python -m pip install --upgrade PyMuPDF'."
            )
            return
        if not Path(path).exists():
            messagebox.showerror("Không tìm thấy PDF","Tệp PDF gốc đã bị di chuyển hoặc xóa.");return
        self.clear();self.topbar("Trình đọc PDF",title)
        try:
            self.reader_doc=pymupdf.open(path);self.reader_path=path;self.reader_page=max(0,min(page-1,len(self.reader_doc)-1));self.reader_zoom=1.0
        except Exception as e:
            messagebox.showerror("Lỗi PDF",str(e));return
        toolbar=tk.Frame(self.main,bg="white",highlightbackground="#E4EAF2",highlightthickness=1);toolbar.pack(fill="x",padx=30,pady=(0,12))
        ttk.Button(toolbar,text="‹ Trang trước",command=lambda:self.change_page(-1)).pack(side="left",padx=6,pady=7)
        self.page_label=tk.Label(toolbar,text="",bg="white",fg=TEXT,font=("Segoe UI",9));self.page_label.pack(side="left",padx=10)
        ttk.Button(toolbar,text="Trang sau ›",command=lambda:self.change_page(1)).pack(side="left",padx=6)
        ttk.Button(toolbar,text="−",width=3,command=lambda:self.zoom(-.15)).pack(side="right",padx=4)
        ttk.Button(toolbar,text="+",width=3,command=lambda:self.zoom(.15)).pack(side="right",padx=4)
        ttk.Button(toolbar,text="100%",command=lambda:self.reset_zoom()).pack(side="right",padx=4)
        area=tk.Frame(self.main,bg="#E9EEF5");area.pack(fill="both",expand=True,padx=30,pady=(0,24))
        self.pdf_canvas=tk.Canvas(area,bg="#E9EEF5",highlightthickness=0)
        sy=ttk.Scrollbar(area,orient="vertical",command=self.pdf_canvas.yview)
        sx=ttk.Scrollbar(area,orient="horizontal",command=self.pdf_canvas.xview)
        self.pdf_canvas.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.pdf_canvas.pack(side="left",fill="both",expand=True);sy.pack(side="right",fill="y");sx.pack(side="bottom",fill="x")
        self.render_page()

    def render_page(self):
        if not self.reader_doc:return
        page=self.reader_doc.load_page(self.reader_page)
        pix=page.get_pixmap(matrix=pymupdf.Matrix(self.reader_zoom,self.reader_zoom),alpha=False)
        img=Image.frombytes("RGB",[pix.width,pix.height],pix.samples)
        self.reader_image=ImageTk.PhotoImage(img)
        self.pdf_canvas.delete("all")
        self.pdf_canvas.create_image(18,18,image=self.reader_image,anchor="nw")
        self.pdf_canvas.configure(scrollregion=(0,0,pix.width+36,pix.height+36))
        self.page_label.config(text=f"Trang {self.reader_page+1} / {len(self.reader_doc)}")

    def change_page(self,delta):
        self.reader_page=max(0,min(len(self.reader_doc)-1,self.reader_page+delta));self.render_page()
    def zoom(self,delta):
        self.reader_zoom=max(.45,min(2.5,self.reader_zoom+delta));self.render_page()
    def reset_zoom(self):
        self.reader_zoom=1.0;self.render_page()

    def show_maintenance(self):
        self.clear()
        self.topbar("Bảo trì & sao lưu", "Kiểm tra tình trạng cơ sở dữ liệu, tái tạo chỉ mục tìm kiếm và tạo bản sao lưu.")
        wrap=tk.Frame(self.main,bg=BG)
        wrap.pack(fill="both",expand=True,padx=30,pady=(0,25))
        toolbar=tk.Frame(wrap,bg=BG); toolbar.pack(fill="x",pady=(0,12))
        ttk.Button(toolbar,text="Làm mới kiểm tra",command=self._refresh_maintenance_report).pack(side="left")
        ttk.Button(toolbar,text="Tạo bản sao lưu",command=self._create_database_backup).pack(side="left",padx=8)
        ttk.Button(toolbar,text="Tái tạo chỉ mục tìm kiếm",command=self._rebuild_search_index).pack(side="left")
        box=self.panel(wrap); box.pack(fill="both",expand=True)
        self.maintenance_output=tk.Text(box,wrap="word",height=22,bg="white",fg=TEXT,
                                        relief="flat",font=("Consolas",10),padx=16,pady=14)
        self.maintenance_output.pack(fill="both",expand=True,padx=8,pady=8)
        tk.Label(wrap,text="Bản sao lưu chỉ chứa cơ sở dữ liệu SQLite. Các tệp PDF gốc vẫn nằm ở đường dẫn đã nhập và cần được tự sao lưu riêng.",
                 bg=BG,fg="#986515",font=("Segoe UI",9),wraplength=900,justify="left").pack(anchor="w",pady=(10,0))
        self._refresh_maintenance_report()

    def _refresh_maintenance_report(self):
        try:
            report=self.db.integrity_report()
            counts=report["counts"]
            lines=[
                "BÁO CÁO TÌNH TRẠNG THƯ VIỆN",
                "="*68,
                f"Kiểm tra SQLite: {'; '.join(report['integrity'])}",
                f"Kiểm tra khóa ngoại: {'Không phát hiện lỗi' if not report['foreign_key_issues'] else str(len(report['foreign_key_issues']))+' lỗi'}",
                "",
                "DỮ LIỆU",
                f"  Văn bản: {counts['documents']}",
                f"  Trang PDF đã trích xuất: {counts['pages']}",
                f"  Đơn vị pháp lý: {counts['units']}",
                f"  Chủ đề: {counts['topics']}",
                f"  Liên kết chủ đề: {counts['topic_links']}",
                f"  Ghi chú sửa đổi: {counts['amendment_notes']}",
                "",
                "CHỈ MỤC TÌM KIẾM",
                f"  FTS5 khả dụng: {'Có' if report['fts5_available'] else 'Không — dùng tìm kiếm dự phòng'}",
                f"  Số dòng chỉ mục: {report['search_index_rows'] if report['search_index_rows'] is not None else 'Không áp dụng'}",
                "",
                f"Trang trống: {report['empty_pages']}",
                f"PDF nguồn không tìm thấy tại đường dẫn đã lưu: {len(report['missing_sources'])}",
            ]
            if report["missing_sources"]:
                lines.append("Các đường dẫn cần kiểm tra:")
                for item in report["missing_sources"][:30]:
                    lines.append(f"  • [{item['id']}] {item['title']} — {item['path']}")
                if len(report["missing_sources"]) > 30:
                    lines.append(f"  … và {len(report['missing_sources'])-30} tệp khác.")
            if report["foreign_key_issues"]:
                lines.extend(["", "CHI TIẾT LỖI KHÓA NGOẠI"])
                lines.extend(str(item) for item in report["foreign_key_issues"][:20])
            if self.db.fts5_available and report["search_index_rows"] is not None:
                expected=counts["units"]+counts["pages"]
                if report["search_index_rows"] != expected:
                    lines.extend(["", "CẢNH BÁO: Số dòng chỉ mục không khớp tổng số Điều/Khoản/Điểm và trang. Hãy tái tạo chỉ mục tìm kiếm."])
            if report["integrity"] != ["ok"]:
                lines.extend(["", "CẢNH BÁO: SQLite báo lỗi toàn vẹn. Hãy sao lưu tệp hiện tại và nhờ hỗ trợ trước khi tiếp tục chỉnh sửa dữ liệu."])
            text="\n".join(lines)
            self.maintenance_output.configure(state="normal")
            self.maintenance_output.delete("1.0","end")
            self.maintenance_output.insert("1.0",text)
            self.maintenance_output.configure(state="disabled")
        except Exception as exc:
            logging.exception("Database diagnostics failed")
            messagebox.showerror("Không thể kiểm tra dữ liệu",str(exc),parent=self)

    def _create_database_backup(self):
        from datetime import datetime
        default_name=f"trafficlaw_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        destination=filedialog.asksaveasfilename(
            title="Lưu bản sao lưu cơ sở dữ liệu",defaultextension=".db",
            initialfile=default_name,filetypes=[("Cơ sở dữ liệu SQLite","*.db"),("Tất cả tệp","*.*")])
        if not destination:
            return
        try:
            path=self.db.backup_to(destination)
            messagebox.showinfo("Sao lưu thành công",f"Đã tạo và kiểm tra bản sao lưu:\n{path}\n\nLưu ý: tệp PDF nguồn không nằm trong bản sao lưu này.",parent=self)
        except Exception as exc:
            logging.exception("Database backup failed")
            messagebox.showerror("Không thể tạo bản sao lưu",str(exc),parent=self)

    def _rebuild_search_index(self):
        try:
            result=self.db.rebuild_search_index()
            if not result["available"]:
                messagebox.showwarning("Tìm kiếm dự phòng", "SQLite hiện tại không hỗ trợ FTS5. Ứng dụng vẫn có thể tìm kiếm bằng cơ chế dự phòng.",parent=self)
            else:
                messagebox.showinfo("Đã tái tạo chỉ mục",f"Đã lập chỉ mục {result['units']} đơn vị pháp lý và {result['pages']} trang PDF. Nội dung nguồn không bị thay đổi.",parent=self)
            self._refresh_maintenance_report()
        except Exception as exc:
            logging.exception("Search index rebuild failed")
            messagebox.showerror("Không thể tái tạo chỉ mục",str(exc),parent=self)

    def show_help(self):
        self.clear()
        self.topbar("Bắt đầu sử dụng","Tìm quy định bằng cách mô tả điều bạn muốn biết — không cần nhớ số Điều.")
        wrap=tk.Frame(self.main,bg=BG)
        wrap.pack(fill="both",expand=True,padx=30,pady=(0,25))

        intro=self.panel(wrap)
        intro.pack(fill="x",pady=(0,12))
        tk.Label(intro,text="Tra cứu trong 3 bước",bg="white",fg=TEXT,
                 font=("Segoe UI",15,"bold")).pack(anchor="w",padx=18,pady=(16,4))
        steps=[
            ("1","Tìm điều bạn đang thắc mắc","Nhập hành vi hoặc câu hỏi bằng từ ngữ thường ngày, hoặc chọn một tình huống gợi ý."),
            ("2","Đọc nội dung được tìm thấy","Xem phần nội dung gốc được làm nổi bật. Nếu có tóm tắt đã rà soát, phần đó sẽ được ghi nhãn riêng."),
            ("3","Đối chiếu với văn bản","Chọn “Mở vị trí trong PDF” để xem văn bản gốc tại đúng trang; có thể sao chép trích dẫn hoặc lưu kết quả."),
        ]
        for number,title,description in steps:
            row=tk.Frame(intro,bg="white")
            row.pack(fill="x",padx=18,pady=7)
            tk.Label(row,text=number,bg="#EAF1FD",fg=BLUE,font=("Segoe UI",11,"bold"),
                     width=3,pady=5).pack(side="left",anchor="n")
            detail=tk.Frame(row,bg="white")
            detail.pack(side="left",fill="x",expand=True,padx=12)
            tk.Label(detail,text=title,bg="white",fg=TEXT,
                     font=("Segoe UI",10,"bold")).pack(anchor="w")
            tk.Label(detail,text=description,bg="white",fg=MUTED,
                     font=("Segoe UI",9),wraplength=850,justify="left").pack(anchor="w",pady=(2,0))

        actions=tk.Frame(intro,bg="white")
        actions.pack(fill="x",padx=18,pady=(10,16))
        ttk.Button(actions,text="Mở trang tra cứu",command=self.show_search).pack(side="left")
        ttk.Button(actions,text="Thêm PDF vào thư viện",command=self.show_library).pack(side="left",padx=8)

        examples=self.panel(wrap)
        examples.pack(fill="x",pady=(0,12))
        tk.Label(examples,text="Thử một câu hỏi mẫu",bg="white",fg=TEXT,
                 font=("Segoe UI",11,"bold")).pack(anchor="w",padx=18,pady=(14,3))
        tk.Label(examples,text="Các ví dụ này sẽ tìm trong những văn bản đã có trong thư viện.",
                 bg="white",fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=18,pady=(0,8))
        example_row=tk.Frame(examples,bg="white")
        example_row.pack(fill="x",padx=14,pady=(0,12))
        for index,scenario in enumerate(SCENARIOS[:4]):
            ttk.Button(example_row,text=scenario["label"],
                       command=lambda item=scenario:self.run_situation(item)).grid(
                           row=index//2,column=index%2,sticky="ew",padx=4,pady=4)
        example_row.columnconfigure(0,weight=1)
        example_row.columnconfigure(1,weight=1)

        notes=self.panel(wrap)
        notes.pack(fill="x")
        tk.Label(notes,text="Một vài lưu ý",bg="white",fg=TEXT,
                 font=("Segoe UI",10,"bold")).pack(anchor="w",padx=18,pady=(13,4))
        for message in (
            "Nếu thư viện chưa có văn bản, hãy thêm PDF có thể chọn hoặc sao chép chữ trước khi tra cứu.",
            "Kết quả giúp tìm nhanh quy định, không thay thế việc đọc văn bản gốc. Tình trạng hiệu lực có thể chưa được cập nhật hoặc xác minh.",
            "PDF scan chỉ chứa hình ảnh chưa được hỗ trợ; ứng dụng không tự đưa ra kết luận pháp lý."
        ):
            tk.Label(notes,text="•  "+message,bg="white",fg=MUTED,
                     font=("Segoe UI",9),wraplength=900,justify="left").pack(
                         anchor="w",padx=18,pady=3)
        tk.Label(notes,text="Phím tắt: Ctrl+F mở tra cứu; Ctrl+Plus/Minus thay đổi kích thước giao diện.",
                 bg="white",fg="#536277",font=("Segoe UI",9,"bold")).pack(
                     anchor="w",padx=18,pady=(8,14))
        tk.Label(notes,text="Trong kết quả tra cứu, dùng A− / A+ để chỉnh cỡ chữ nội dung; từ khóa được tô sáng khi khớp với văn bản.",
                 bg="white",fg="#536277",font=("Segoe UI",9)).pack(
                     anchor="w",padx=18,pady=(0,14))
