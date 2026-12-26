"""Tiện ích theo công việc và bảng dữ liệu học sao chép theo từng vòng."""
import csv
import io
import tkinter as tk
from tkinter import ttk

from clipboard_text import set_clipboard_text
from sheet_grid import SheetGrid
from ui_theme import ThemedInputs, ThemedMessages, rounded_rect_points


_MKT_BG = '#12151c'
_MKT_SURFACE = '#1a1f2b'
_MKT_SURFACE_HOVER = '#232a3b'
_MKT_BORDER = '#283042'
_MKT_TEXT = '#f8fafc'
_MKT_SUB = '#94a3b8'
_MKT_MUTED = '#64748b'
_MKT_ACCENT = '#3b82f6'
_MKT_ACCENT_HOVER = '#2563eb'
_MKT_SUCCESS = '#22c55e'


class ExtensionsPanel:
    """Giao diện Tiện ích mở rộng dạng Marketplace hiện đại (nhấn + để thêm tiện ích)."""

    _CATALOG = (
        {
            'id': 'list_next',
            'name': 'Danh sách tự chạy',
            'summary': 'Tự chọn từng dòng chưa tương tác, nhớ dấu vân tay khi cuộn & tự dừng khi hết.',
            'detail': (
                'Tự động bấm lần lượt từng dòng có dữ liệu trong danh sách dài (HIS, bảng web, lưới WinForms).\n\n'
                '• Phân biệt chuẩn xác dòng đã tương tác và chưa tương tác (kể cả sau khi cuộn trang, đổi màu chọn hoặc đổi chữ in đậm).\n'
                '• Hỗ trợ cuộn chuột, phím mũi tên ↓ hoặc bấm trực tiếp nút ▼ trên thanh cuộn.\n'
                '• Tự động dừng gọn khi đã chạy hết danh sách.'
            ),
            'glyph': '☰',
            'color': '#0ea5e9',
            'attr': 'list_next_installed',
        },
        {
            'id': 'wait_window',
            'name': 'Chờ cửa sổ',
            'summary': 'Đợi đúng cửa sổ ứng dụng hiện lên phía trước rồi mới chạy bước tiếp theo.',
            'detail': (
                'Chèn bước kiểm tra tiêu đề cửa sổ phía trước trước khi thực thi thao tác kế tiếp.\n\n'
                '• Giúp kịch bản chờ hộp thoại HIS, trình duyệt hoặc cửa sổ ký số mở hẳn rồi mới bấm.\n'
                '• Cho phép tùy chỉnh thời hạn chờ và hành động khi hết hạn (Dừng báo lỗi, Dừng gọn hoặc Bỏ qua vòng).'
            ),
            'glyph': '▣',
            'color': '#f59e0b',
            'attr': 'wait_window_installed',
        },
    )

    def __init__(self, parent, app):
        self.app = app
        self.busy = False
        self.timer = None
        self._tab = 'marketplace'  # 'marketplace' | 'installed'
        self._placeholder = 'Tìm kiếm tiện ích mở rộng...'
        self._search_has_placeholder = True
        self._action_widgets = {}

        root_bg = tk.Frame(parent, bg=_MKT_BG, padx=22, pady=18)
        root_bg.pack(fill='both', expand=True)
        self._container = root_bg

        # 1. Thanh tiêu đề: Tiện ích mở rộng + chuyển đổi [Kho tiện ích | Đã cài đặt]
        top = tk.Frame(root_bg, bg=_MKT_BG)
        top.pack(fill='x')
        tk.Label(top, text='Tiện ích mở rộng', bg=_MKT_BG, fg=_MKT_TEXT,
                 font=('Segoe UI', 16, 'bold')).pack(side='left')
        seg_wrap = tk.Frame(top, bg='#181c26', highlightbackground=_MKT_BORDER, highlightthickness=1, padx=3, pady=3)
        seg_wrap.pack(side='right')
        self._btn_tab_mkt = tk.Label(seg_wrap, text='Kho tiện ích', font=('Segoe UI Semibold', 9),
                                     padx=12, pady=4, cursor='hand2')
        self._btn_tab_mkt.pack(side='left')
        self._btn_tab_mkt.bind('<Button-1>', lambda e: self._set_tab('marketplace'))
        self._btn_tab_inst = tk.Label(seg_wrap, text='Đã cài đặt', font=('Segoe UI Semibold', 9),
                                      padx=12, pady=4, cursor='hand2')
        self._btn_tab_inst.pack(side='left')
        self._btn_tab_inst.bind('<Button-1>', lambda e: self._set_tab('installed'))

        # 2. Ô tìm kiếm dạng thanh bo tròn + ghi chú
        search_box = tk.Frame(root_bg, bg=_MKT_SURFACE, highlightbackground=_MKT_BORDER, highlightthickness=1, padx=10, pady=6)
        search_box.pack(fill='x', pady=(14, 6))
        tk.Label(search_box, text='🔍', bg=_MKT_SURFACE, fg=_MKT_MUTED, font=('Segoe UI', 9)).pack(side='left', padx=(0, 6))
        self.search_var = tk.StringVar(value=self._placeholder)
        self.search_entry = tk.Entry(
            search_box, textvariable=self.search_var, bg=_MKT_SURFACE, fg=_MKT_MUTED,
            insertbackground=_MKT_TEXT, relief='flat', borderwidth=0, font=('Segoe UI', 9),
        )
        self.search_entry.pack(side='left', fill='x', expand=True)
        self.search_entry.bind('<FocusIn>', self._search_focus_in)
        self.search_entry.bind('<FocusOut>', self._search_focus_out)
        self.search_entry.bind('<KeyRelease>', lambda e: self.refresh())

        tk.Label(
            root_bg,
            text='ⓘ  Các tiện ích được cài đặt ngay trên máy (không cần mạng) và gắn trực tiếp vào thanh Luồng thao tác.',
            bg=_MKT_BG, fg=_MKT_MUTED, font=('Segoe UI', 8), anchor='w',
        ).pack(fill='x', pady=(2, 12))

        # 3. Thẻ Nổi bật (Hero Banner 2 cột giống ảnh tham khảo)
        self.hero_frame = tk.Frame(root_bg, bg=_MKT_SURFACE, highlightbackground=_MKT_BORDER, highlightthickness=1)
        self.hero_frame.pack(fill='x', pady=(0, 16))
        self.hero_canvas = tk.Canvas(self.hero_frame, width=320, height=166, bg='#131d3a', highlightthickness=0)
        self.hero_canvas.pack(side='left', fill='y')
        self._draw_hero_showcase()

        hero_right = tk.Frame(self.hero_frame, bg=_MKT_SURFACE, padx=20, pady=16)
        hero_right.pack(side='left', fill='both', expand=True)
        tk.Label(hero_right, text='Nổi bật', bg=_MKT_SURFACE, fg=_MKT_SUB, font=('Segoe UI', 8)).pack(anchor='w')
        tk.Label(hero_right, text='Danh sách tự chạy', bg=_MKT_SURFACE, fg=_MKT_TEXT,
                 font=('Segoe UI', 15, 'bold')).pack(anchor='w', pady=(2, 6))
        tk.Label(
            hero_right,
            text='Tự chọn từng dòng chưa tương tác trong danh sách dài, nhận diện dấu vân tay khi cuộn trang hoặc đổi trạng thái và tự dừng khi hết.',
            bg=_MKT_SURFACE, fg=_MKT_SUB, font=('Segoe UI', 9), wraplength=330, justify='left', anchor='w',
        ).pack(fill='x')
        hero_btns = tk.Frame(hero_right, bg=_MKT_SURFACE)
        hero_btns.pack(anchor='w', pady=(14, 0))
        self.list_install = tk.Label(
            hero_btns, text='+ Thêm', bg=_MKT_ACCENT, fg='#ffffff',
            font=('Segoe UI Semibold', 9), padx=16, pady=6, cursor='hand2',
        )
        self.list_install.pack(side='left', padx=(0, 8))
        self.list_install.bind('<Button-1>', lambda e: self._hero_primary_click())
        self.list_install.bind('<Enter>', lambda e: self._style_hero_btn(hover=True))
        self.list_install.bind('<Leave>', lambda e: self._style_hero_btn(hover=False))

        self.btn_hero_detail = tk.Label(
            hero_btns, text='Chi tiết', bg='#262f42', fg=_MKT_TEXT,
            font=('Segoe UI Semibold', 9), padx=14, pady=6, cursor='hand2',
        )
        self.btn_hero_detail.pack(side='left')
        self.btn_hero_detail.bind('<Button-1>', lambda e: self._show_detail(self._CATALOG[0]))
        self.btn_hero_detail.bind('<Enter>', lambda e: self.btn_hero_detail.configure(bg='#334155'))
        self.btn_hero_detail.bind('<Leave>', lambda e: self.btn_hero_detail.configure(bg='#262f42'))

        # 4. Danh mục & lưới 2 cột (nhấn + để thêm / ⋮ để mở menu khi đã cài)
        self.section_head = tk.Frame(root_bg, bg=_MKT_BG)
        self.section_head.pack(fill='x')
        self.section_title = tk.Label(self.section_head, text='Tự động hóa Luồng thao tác', bg=_MKT_BG, fg=_MKT_TEXT,
                                      font=('Segoe UI', 12, 'bold'), anchor='w')
        self.section_title.pack(anchor='w')
        self.section_sub = tk.Label(
            self.section_head,
            text='Nhấn dấu + ở bên phải mỗi tiện ích để thêm nhanh vào thanh công cụ Luồng thao tác.',
            bg=_MKT_BG, fg=_MKT_SUB, font=('Segoe UI', 8), anchor='w',
        )
        self.section_sub.pack(anchor='w', pady=(2, 10))

        self.grid_frame = tk.Frame(root_bg, bg=_MKT_BG)
        self.grid_frame.pack(fill='both', expand=True)
        self.grid_frame.columnconfigure(0, weight=1, uniform='extcol')
        self.grid_frame.columnconfigure(1, weight=1, uniform='extcol')

        self.refresh()

    def _draw_hero_showcase(self):
        c = self.hero_canvas
        c.delete('all')
        # Nền xanh đậm nhiều lớp tạo chiều sâu giống ảnh tham khảo
        c.create_rectangle(0, 0, 320, 166, fill='#0f172a', outline='')
        c.create_oval(-35, -35, 210, 175, fill='#172554', outline='')
        c.create_oval(10, 5, 175, 155, fill='#1e3a8a', outline='')
        c.create_oval(45, 30, 155, 130, fill='#1d4ed8', outline='')
        # Các ô biểu tượng nổi (ô Danh sách tự chạy phát sáng viền xanh nổi bật)
        tiles = (
            (54, 48, '⚡', '#f97316', False),
            (132, 40, '▣', '#10b981', False),
            (220, 48, '◉', '#a855f7', False),
            (92, 114, '☰', '#0ea5e9', True),
            (176, 110, '↕', '#64748b', False),
            (256, 104, '▶', '#6366f1', False),
        )
        for cx, cy, glyph, accent, active in tiles:
            half = 24 if active else 21
            if active:
                c.create_polygon(rounded_rect_points(cx - half - 4, cy - half - 4, cx + half + 4, cy + half + 4, 13),
                                 fill='', outline='#60a5fa', width=2.4)
            c.create_polygon(rounded_rect_points(cx - half, cy - half, cx + half, cy + half, 10),
                             fill='#1e293b' if not active else '#0f172a',
                             outline='#334155' if not active else '#3b82f6', width=1.2)
            # Nền biểu tượng thu nhỏ bên trong ô
            ih = 12 if active else 10
            c.create_polygon(rounded_rect_points(cx - ih, cy - ih, cx + ih, cy + ih, 5), fill=accent, outline='')
            c.create_text(cx, cy, text=glyph, fill='#ffffff', font=('Segoe UI', 11 if active else 10, 'bold'))

    def _search_focus_in(self, event=None):
        if self._search_has_placeholder:
            self._search_has_placeholder = False
            self.search_var.set('')
            self.search_entry.configure(fg=_MKT_TEXT)

    def _search_focus_out(self, event=None):
        if not self.search_var.get().strip():
            self._search_has_placeholder = True
            self.search_var.set(self._placeholder)
            self.search_entry.configure(fg=_MKT_MUTED)

    def _query(self) -> str:
        if self._search_has_placeholder:
            return ''
        return self.search_var.get().strip().casefold()

    def _set_tab(self, tab: str):
        self._tab = tab
        self.refresh()

    def _is_installed(self, item_id: str) -> bool:
        if item_id == 'list_next':
            return bool(getattr(self.app.manager, 'list_next_installed', False))
        if item_id == 'wait_window':
            return bool(getattr(self.app.manager, 'wait_window_installed', False))
        return False

    def _idle(self) -> bool:
        return (
            not self.busy
            and self.app.manager.state == self.app.manager.STATE_IDLE
            and not self.app.manager.external_busy
            and self.app._pending_play is None
        )

    def _toggle_list_next(self, installed: bool):
        self._toggle_extension('list_next', installed)

    def _toggle_extension(self, item_id: str, installed: bool):
        if not self._idle() or self.app._closing:
            return
        item = next((x for x in self._CATALOG if x['id'] == item_id), None)
        if not item:
            return
        if not installed and not ThemedMessages.askyesno(
            'Gỡ tiện ích',
            f'Gỡ tiện ích "{item["name"]}" khỏi thanh công cụ Luồng thao tác? Các kịch bản đã lưu vẫn giữ nguyên.',
            parent=self.app.extensions_window or self.app.root,
        ):
            return
        if item_id == 'list_next':
            self.app._set_list_next_installed(installed)
        elif item_id == 'wait_window':
            self.app._set_wait_window_installed(installed)

    def _use_extension(self, item_id: str):
        if not self._idle() or not self._is_installed(item_id):
            return
        self.app._toggle_extensions_drawer(False)
        self.app.tabs.select(self.app.details)
        self.app._cmd_add_condition(item_id)

    def _hero_primary_click(self):
        if not self._idle():
            return
        if self._is_installed('list_next'):
            self._use_extension('list_next')
        else:
            self._toggle_extension('list_next', True)

    def _style_hero_btn(self, hover=False):
        installed = self._is_installed('list_next')
        if installed:
            bg = '#16a34a' if hover else '#15803d'
            text = '✓ Dùng ngay'
        else:
            bg = _MKT_ACCENT_HOVER if hover else _MKT_ACCENT
            text = '+ Thêm'
        self.list_install.configure(bg=bg, text=text)

    def _show_detail(self, item):
        parent = getattr(self.app, 'extensions_window', None) or self.app.root
        ThemedMessages.showinfo(item['name'], item['detail'], parent=parent)

    def _open_item_menu(self, event, item):
        menu = tk.Menu(self._container, tearoff=False, bg=_MKT_SURFACE, fg=_MKT_TEXT,
                       activebackground=_MKT_ACCENT, activeforeground='#ffffff', relief='flat')
        menu.add_command(label=f'+ Thêm bước {item["name"]}', command=lambda i=item['id']: self._use_extension(i))
        menu.add_command(label='Xem chi tiết', command=lambda it=item: self._show_detail(it))
        menu.add_separator()
        menu.add_command(label='Gỡ tiện ích', command=lambda i=item['id']: self._toggle_extension(i, False))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _draw_item_icon(self, parent, glyph, color):
        ic = tk.Canvas(parent, width=38, height=38, bg=_MKT_BG, highlightthickness=0)
        ic.create_polygon(rounded_rect_points(2, 2, 36, 36, 9), fill=_MKT_SURFACE, outline=_MKT_BORDER, width=1)
        ic.create_polygon(rounded_rect_points(8, 8, 30, 30, 6), fill=color, outline='')
        ic.create_text(19, 19, text=glyph, fill='#ffffff', font=('Segoe UI', 11, 'bold'))
        return ic

    def refresh(self):
        # Cập nhật trạng thái nút chuyển tab Kho tiện ích / Đã cài đặt
        if self._tab == 'marketplace':
            self._btn_tab_mkt.configure(bg='#2a3347', fg=_MKT_TEXT)
            self._btn_tab_inst.configure(bg='#181c26', fg=_MKT_SUB)
        else:
            self._btn_tab_mkt.configure(bg='#181c26', fg=_MKT_SUB)
            self._btn_tab_inst.configure(bg='#2a3347', fg=_MKT_TEXT)

        self._style_hero_btn(hover=False)

        q = self._query()
        show_hero = (self._tab == 'marketplace' and not q)
        if show_hero and not self.hero_frame.winfo_manager():
            self.hero_frame.pack(fill='x', pady=(0, 16), before=self.section_head)
        elif not show_hero and self.hero_frame.winfo_manager():
            self.hero_frame.pack_forget()

        items = []
        for item in self._CATALOG:
            installed = self._is_installed(item['id'])
            if self._tab == 'installed' and not installed:
                continue
            if q and q not in item['name'].casefold() and q not in item['summary'].casefold():
                continue
            items.append((item, installed))

        self.section_title.configure(text='Tiện ích đã cài đặt' if self._tab == 'installed' else 'Tự động hóa Luồng thao tác')
        self.section_sub.configure(
            text='Nhấn dấu ⋮ để sử dụng nhanh hoặc gỡ tiện ích.' if self._tab == 'installed'
            else 'Nhấn dấu + ở bên phải mỗi tiện ích để thêm nhanh vào thanh công cụ Luồng thao tác.'
        )

        for child in self.grid_frame.winfo_children():
            child.destroy()
        self._action_widgets = {}

        if not items:
            empty_msg = (
                'Chưa cài đặt tiện ích nào. Chuyển sang "Kho tiện ích" và nhấn dấu + để thêm.'
                if self._tab == 'installed'
                else 'Không tìm thấy tiện ích phù hợp với từ khóa.'
            )
            tk.Label(self.grid_frame, text=empty_msg, bg=_MKT_BG, fg=_MKT_MUTED,
                     font=('Segoe UI', 9), pady=24).grid(row=0, column=0, columnspan=2, sticky='ew')
            return

        for idx, (item, installed) in enumerate(items):
            r, col = divmod(idx, 2)
            cell = tk.Frame(self.grid_frame, bg=_MKT_BG, padx=8, pady=8)
            cell.grid(row=r, column=col, sticky='ew', padx=(0 if col == 0 else 10, 0), pady=2)

            icon = self._draw_item_icon(cell, item['glyph'], item['color'])
            icon.pack(side='left', padx=(0, 12))

            info = tk.Frame(cell, bg=_MKT_BG)
            info.pack(side='left', fill='both', expand=True)
            title_row = tk.Frame(info, bg=_MKT_BG)
            title_row.pack(anchor='w')
            tk.Label(title_row, text=item['name'], bg=_MKT_BG, fg=_MKT_TEXT,
                     font=('Segoe UI Semibold', 10)).pack(side='left')
            if installed:
                tk.Label(title_row, text='✓ Đã thêm', bg='#143326', fg=_MKT_SUCCESS,
                         font=('Segoe UI', 7, 'bold'), padx=6, pady=1).pack(side='left', padx=(8, 0))
            tk.Label(info, text=item['summary'], bg=_MKT_BG, fg=_MKT_SUB,
                     font=('Segoe UI', 8), wraplength=220, justify='left', anchor='w').pack(anchor='w', pady=(2, 0))

            # Nút + để thêm tiện ích (chưa cài) hoặc ⋮ mở menu (đã cài) — đúng bố cục ảnh tham khảo
            action_lbl = tk.Label(
                cell,
                text='⋮' if installed else '+',
                bg=_MKT_BG,
                fg=_MKT_SUB if installed else _MKT_TEXT,
                font=('Segoe UI', 15 if not installed else 13, 'bold'),
                width=2,
                cursor='hand2',
            )
            action_lbl.pack(side='right', padx=(8, 0))
            if installed:
                action_lbl.bind('<Button-1>', lambda e, it=item: self._open_item_menu(e, it))
            else:
                action_lbl.bind('<Button-1>', lambda e, iid=item['id']: self._toggle_extension(iid, True))
            action_lbl.bind('<Enter>', lambda e, w=action_lbl: w.configure(bg=_MKT_SURFACE_HOVER, fg=_MKT_TEXT))
            action_lbl.bind('<Leave>', lambda e, w=action_lbl, inst=installed: w.configure(bg=_MKT_BG, fg=_MKT_SUB if inst else _MKT_TEXT))
            self._action_widgets[item['id']] = action_lbl

    def cancel_installation(self):
        if self.timer:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        self.busy = False


class HisPanel:
    def __init__(self,parent,app):
        self.app=app;self.model=app.his;self.parent=parent
        self.cell=None;self.editor=None;self.anchor=None;self.extent=None;self.drag_timer=None
        self.completed={};self.current_copy=None;self.latest_copy='';self.latest_row=None;self.countdown_seconds=3
        top=ttk.Frame(parent,padding=(12,10));top.pack(fill='x')
        ttk.Label(top,text='Môi trường thao tác',font=('Segoe UI',15,'bold')).pack(side='left')
        self.learn=ttk.Button(top,text='Học với bảng',style='Primary.TButton',command=lambda:app._cmd_start_recording(force_countdown=True))
        self.learn.pack(side='right')
        self.stop=ttk.Button(top,text='Dừng học',style='Danger.TButton',command=app._cmd_stop_recording)
        self.stop.pack(side='right',padx=8)
        self.instructions=ttk.Label(parent,text='Nhấn + ở tiêu đề để thêm trường. Nhấp đúp ô để nhập; dán vùng Excel không gồm STT / tiêu đề.',wraplength=700)
        self.instructions.pack(fill='x',padx=14,pady=(0,6))
        environments=ttk.LabelFrame(parent,text='Bảng dữ liệu đang thao tác',padding=(10,8));environments.pack(fill='x',padx=12,pady=4)
        self.environment_choice=ttk.Combobox(environments,state='readonly',width=26,font=('Segoe UI',11))
        self.environment_choice.pack(side='left',fill='x',expand=True)
        self.environment_choice.bind('<<ComboboxSelected>>',self.switch_environment)
        self.new_button=ttk.Button(environments,text='+ Tạo mới',command=self.new_environment)
        self.new_button.pack(side='left',padx=6)
        self.remove_environment_button=ttk.Button(environments,text='Xóa bảng',style='Danger.TButton',command=self.delete_environment)
        self.remove_environment_button.pack(side='right',padx=(6,0))
        self.clear_all_button=ttk.Button(environments,text='Làm trống dữ liệu',command=self.clear_all)
        self.clear_all_button.pack(side='right')
        self.environment_summary=ttk.Label(parent,wraplength=700)
        self.environment_summary.pack(fill='x',padx=16,pady=(0,4))
        mode_row=ttk.Frame(parent,padding=(12,2));mode_row.pack(fill='x')
        self.paste_mode_label=ttk.Label(mode_row,text='Chọn cột để xem kiểu dán:',wraplength=300)
        self.paste_mode_label.pack(side='left',padx=(0,8))
        self.paste_mode_choice=ttk.Combobox(mode_row,state='disabled',width=40,values=['Văn bản → 1 ô','Ngày → 3 ô (tự nhận biết chuyển ô)','Ngày → 3 ô (HIS tự chuyển ô)'])
        self.paste_mode_choice.pack(side='left')
        self.paste_mode_choice.bind('<<ComboboxSelected>>',lambda event:self.set_paste_mode(('text','date_dmy','date_dmy_auto')[self.paste_mode_choice.current()]))
        controls=ttk.Frame(parent,padding=(12,4));controls.pack(fill='x')
        self.add_field_button=ttk.Menubutton(controls,text='Trường dữ liệu ▾');self.add_field_button.pack(side='left')
        self.field_menu=tk.Menu(self.add_field_button,tearoff=False,postcommand=self.update_field_menu)
        self.add_field_button.configure(menu=self.field_menu)
        for text,command in (('+ Thêm trường',self.add_field),('Đổi tên trường',self.rename_field),('Chuyển sang trái',lambda:self.move_field(-1)),
                             ('Chuyển sang phải',lambda:self.move_field(1)),('Xóa trường dữ liệu',self.delete_field)):
            self.field_menu.add_command(label=text,command=command)
        self.field_menu.add_separator()
        self.field_menu.add_command(label='Kiểu dán: văn bản một ô',command=lambda:self.set_paste_mode('text'))
        self.field_menu.add_command(label='Kiểu dán: ngày → 3 ô HIS (dd/mm/yyyy)',command=lambda:self.set_paste_mode('date_dmy'))
        self.field_menu.add_command(label='Kiểu dán: ngày → 3 ô (HIS tự chuyển ô)',command=lambda:self.set_paste_mode('date_dmy_auto'))
        self.add_row_button=ttk.Button(controls,text='+ Hàng',command=self.add_row);self.add_row_button.pack(side='left',padx=6)
        self.paste_button=ttk.Button(controls,text='Dán dữ liệu · Ctrl+V',command=self.paste);self.paste_button.pack(side='left')
        self.copy_button=ttk.Button(controls,text='Sao chép',style='Info.TButton',command=self.copy_cell);self.copy_button.pack(side='right')
        self.delete_button=ttk.Button(controls,text='Xóa vùng chọn',command=self.clear_selection)
        self.delete_button.pack(side='right',padx=6)
        grid=ttk.Frame(parent);grid.pack(fill='both',expand=True,padx=12,pady=6)
        grid.rowconfigure(0,weight=1);grid.columnconfigure(0,weight=1)
        self.table=SheetGrid(grid,max_rows=self.model.MAX_ROWS)
        self.table.grid(row=0,column=0,sticky='nsew')
        self.vertical=ttk.Scrollbar(grid,orient='vertical',command=self.table.yview)
        self.vertical.grid(row=0,column=1,sticky='ns')
        self.horizontal=ttk.Scrollbar(grid,orient='horizontal',command=self.scroll_horizontal)
        self.horizontal.grid(row=1,column=0,sticky='ew')
        self.table.on_yview_change=self.vertical.set
        self.table.configure(xscrollcommand=self.horizontal.set)
        self.table.before_scroll=self.commit_editor
        self.table.bind('<Button-1>',self.select_cell)
        self.table.bind('<Button-3>',self.open_field_menu)
        self.table.bind('<B1-Motion>',self.drag_select)
        self.table.bind('<ButtonRelease-1>',self.end_drag)
        self.table.bind('<Destroy>',self.end_drag)
        self.table.bind('<Double-1>',self.edit_or_copy)
        self.table.bind('<Return>',self.edit_or_copy)
        self.table.bind('<Control-c>',lambda event:self.copy_cell())
        self.table.bind('<Control-v>',lambda event:self.paste())
        self.table.bind('<Control-a>',self.select_all)
        self.table.bind('<Delete>',lambda event:self.clear_selection())
        for key,direction in (('Prior',-1),('Next',1)):
            self.table.bind(f'<{key}>',lambda event,d=direction:self.scroll_page(d))
        for key,delta in (('Left',(0,-1)),('Right',(0,1)),('Up',(-1,0)),('Down',(1,0))):
            self.table.bind(f'<{key}>',lambda event,d=delta:self.move_cell(*d))
            self.table.bind(f'<Shift-{key}>',lambda event,d=delta:self.move_cell(*d,extend=True))
        self.info=ttk.Label(parent,text='Chọn một ô dữ liệu để sao chép.');self.info.pack(fill='x',padx=14)
        self.progress_info=ttk.Label(parent,text='Tiến độ lấy dữ liệu: vàng = ô vừa lấy · xanh = đã đi qua.',wraplength=700)
        self.progress_info.pack(fill='x',padx=14,pady=(2,0))
        ttk.Label(parent,text='Kéo chuột / Shift để quét ô · Ctrl+A chọn tất cả · Delete xóa vùng · Ctrl+C / Ctrl+V sao chép / dán.',
                  wraplength=700).pack(fill='x',padx=14,pady=(4,10))
        self.refresh();self.sync_state()

    def idle(self):
        return not self.app._closing and not self.app.date_paste.busy and self.app.manager.state==self.app.manager.STATE_IDLE and not self.app.manager.external_busy and self.app._pending_play is None

    def sync_state(self):
        idle=self.idle()
        for button in (self.add_field_button,self.add_row_button,self.paste_button,self.new_button,self.clear_all_button,self.delete_button,self.remove_environment_button):button.configure(state='normal' if idle else 'disabled')
        self.environment_choice.configure(state='readonly' if idle else 'disabled')
        learning=self.app.manager.state==self.app.manager.STATE_RECORDING
        countdown=self.app.manager.state==self.app.manager.STATE_COUNTDOWN
        self.copy_button.configure(state='normal' if idle or learning else 'disabled')
        self.learn.configure(state='normal' if idle and self.app.manager.script_activation=='mouse' else 'disabled')
        self.stop.configure(state='normal' if (learning or countdown) and self.app.manager.script_activation=='mouse' else 'disabled')
        self.instructions.configure(text='ĐANG HỌC: nhấp đúp hoặc Sao chép ô → quay về HIS dán. Bấm Môi trường ở bảng nổi để lấy trường tiếp theo.' if learning else
            'Chọn ô rồi Ctrl+V để dán danh sách: mỗi dòng vào một STT. Nhấp đúp để sửa. Dán từ Excel không gồm STT / tiêu đề.')
        if countdown:self.instructions.configure(text=f'SẴN SÀNG HỌC SAU {self.countdown_seconds} GIÂY · Bấm Dừng học để hủy, chưa ghi thao tác.')
        self.sync_paste_mode()

    def sync_paste_mode(self):
        field=self.selected_field()
        self.paste_mode_choice.configure(state='readonly' if field and self.idle() else 'disabled')
        self.paste_mode_label.configure(text=f'Cột {field["name"]} · Kiểu dán:' if field else 'Chọn cột để xem kiểu dán:')
        if field:self.paste_mode_choice.current(('text','date_dmy','date_dmy_auto').index(field.get('paste_mode','text')))
        else:self.paste_mode_choice.set('')

    def refresh(self):
        self.environment_choice.configure(values=[env['name'] for env in self.model.environments])
        self.environment_choice.current(next(i for i,env in enumerate(self.model.environments) if env['id']==self.model.active_id))
        count=sum(any(value.strip() for value in row.values()) for row in self.model.rows)
        self.environment_summary.configure(text=f'{len(self.model.environments)} bảng · Bảng đang chọn: {len(self.model.fields)} cột, {count} hàng có dữ liệu · Cột ngày tách ô: chọn cột → Trường dữ liệu → Kiểu dán ngày.')
        self.visible_fields=self.model.fields
        self.table.selection=self.selection_bounds()
        self.table.processed=self.completed.get(self.model.active_id,set())
        self.table.current_copy=self.current_copy[1:] if self.current_copy and self.current_copy[0]==self.model.active_id else None
        self.table.set_data(self.visible_fields,self.model.rows,self.table.start,self.cell)
        self.sync_paste_mode()

    def reset_progress(self):
        self.completed.clear();self.current_copy=None;self.latest_copy='';self.latest_row=None
        self.progress_info.configure(text='Tiến độ lấy dữ liệu: vàng = ô vừa lấy · xanh = đã đi qua.')
        self.refresh()

    def mark_copied(self,environment_id,field_id,row):
        env=next((item for item in self.model.environments if item['id']==environment_id),None)
        field=next((item for item in env['fields'] if item['id']==field_id),None) if env else None
        if not field:return
        if self.current_copy:self.completed.setdefault(self.current_copy[0],set()).add(self.current_copy[1:])
        self.current_copy=(environment_id,row-1,field_id)
        self.latest_copy=f'{env["name"]} · STT {row} · {field["name"]}';self.latest_row=row
        self.progress_info.configure(text=f'Đang tới: {self.latest_copy} · Màu chỉ xác nhận lấy dữ liệu, chưa xác nhận nhập HIS.')
        if self.parent.winfo_ismapped():
            self.refresh()
            if self.model.active_id==environment_id:self.table.see(row-1,field_id)

    def finish_progress(self,success):
        if not self.current_copy:return
        if success:self.completed.setdefault(self.current_copy[0],set()).add(self.current_copy[1:]);self.current_copy=None
        self.progress_info.configure(text=f'{"Đã lấy xong" if success else "Đã dừng tại"}: {self.latest_copy}. Màu không xác nhận kết quả nhập HIS.')
        self.refresh()

    def show_countdown(self,seconds):
        self.countdown_seconds=seconds
        self.sync_state()

    def selected_field(self):
        return next((field for field in self.model.fields if self.cell and field['id']==self.cell[1]),None)

    def update_field_menu(self):
        field=self.selected_field();idle=self.idle()
        index=next((i for i,item in enumerate(self.model.fields) if field and item['id']==field['id']),-1)
        for item in range(5):
            enabled=idle and (item==0 or field is not None)
            if item==2:enabled=enabled and index>0
            if item==3:enabled=enabled and index<len(self.model.fields)-1
            self.field_menu.entryconfigure(item,state='normal' if enabled else 'disabled')
        for item in (6,7,8):self.field_menu.entryconfigure(item,state='normal' if idle and field else 'disabled')

    def set_paste_mode(self,mode):
        field=self.selected_field()
        if not self.idle() or not field:self.sync_paste_mode();return
        self.commit_editor();self.app.date_paste.clear()
        try:
            self.model.set_paste_mode(field['id'],mode);self.refresh()
            self.info.configure(text=f'{field["name"]}: '+('chọn ô ngày đầu tiên trên HIS rồi Ctrl+V, nhả Ctrl để điền ngày / tháng / năm. '+('HIS tự chuyển ô; không gửi thêm Tab.' if mode=='date_dmy_auto' else 'Chỉ gửi Tab nếu HIS chưa tự chuyển ô.') if mode in ('date_dmy','date_dmy_auto') else 'dán văn bản vào một ô.'))
        except (ValueError,OSError) as error:self.app.notify_app('Chưa đổi được kiểu dán',str(error))

    def open_field_menu(self,event):
        if not self.idle():return 'break'
        column=self.table.identify_column(event.x)
        if column and 1<=int(column[1:])-1<=len(self.model.fields):
            self.cell=self.anchor=self.extent=(self.table.start,self.model.fields[int(column[1:])-2]['id'])
            self.show_selection()
        try:self.field_menu.tk_popup(event.x_root,event.y_root)
        finally:self.field_menu.grab_release()
        return 'break'

    def rename_field(self):
        field=self.selected_field()
        if not self.idle() or not field:return
        self.commit_editor()
        name=ThemedInputs.askstring('Đổi tên trường','Tên trường mới:',initialvalue=field['name'],parent=self.parent)
        if not name or not self.idle():return
        try:self.model.rename_field(field['id'],name);self.refresh()
        except (ValueError,OSError) as error:self.app.notify_app('Chưa đổi tên được',str(error))

    def move_field(self,direction):
        field=self.selected_field()
        if not self.idle() or not field:return
        self.commit_editor()
        try:
            self.model.move_field(field['id'],direction);self.anchor=self.extent=self.cell
            self.refresh();self.table.see(*self.cell)
        except (ValueError,OSError) as error:self.app.notify_app('Chưa chuyển được trường',str(error))

    def delete_field(self):
        field=self.selected_field()
        if not self.idle() or not field:return
        self.commit_editor()
        if not ThemedMessages.askyesno('Xóa trường dữ liệu',f'Xóa cột “{field["name"]}” và toàn bộ dữ liệu trong cột? Kịch bản dùng trường này cần học lại bước lấy dữ liệu. Các cột khác được giữ.',parent=self.parent):return
        if not self.idle():return
        try:
            self.model.delete_field(field['id']);self.reset_selection();self.reset_progress()
        except (ValueError,OSError) as error:self.app.notify_app('Chưa xóa được trường',str(error))

    def reset_selection(self):
        self.end_drag()
        self.cell=self.anchor=self.extent=None;self.table.selection=None;self.table.start=0
        self.table.xview_moveto(0);self.refresh()

    def new_environment(self):
        if not self.idle():return
        self.commit_editor()
        name=ThemedInputs.askstring('Tạo môi trường mới','Tên bảng mới (bảng hiện tại được giữ lại):',parent=self.parent)
        if not name or not self.idle():return
        try:self.model.create_environment(name);self.reset_selection()
        except (ValueError,OSError) as error:self.app.notify_app('Chưa tạo được môi trường',str(error))

    def switch_environment(self,event=None):
        if not self.idle():self.refresh();return
        index=self.environment_choice.current();self.commit_editor()
        if not 0<=index<len(self.model.environments):return
        try:self.model.select_environment(self.model.environments[index]['id']);self.reset_selection()
        except (ValueError,OSError) as error:self.refresh();self.app.notify_app('Chưa đổi được môi trường',str(error))

    def delete_environment(self):
        if not self.idle() or self.app.date_paste.busy:return
        self.commit_editor()
        name=next(env['name'] for env in self.model.environments if env['id']==self.model.active_id)
        if not ThemedMessages.askyesno('Xóa bảng',f'Xóa bảng “{name}”, toàn bộ cột và dữ liệu? Không thể hoàn tác. Kịch bản dùng bảng này cần học lại. Nếu đây là bảng cuối, phần mềm sẽ tạo một bảng trống.',parent=self.parent):return
        if not self.idle():return
        try:
            self.model.delete_environment();self.app.date_paste.clear();self.reset_selection();self.reset_progress()
            self.info.configure(text=f'Đã xóa bảng “{name}”.')
        except (ValueError,OSError) as error:self.app.notify_app('Chưa xóa được bảng',str(error))

    def clear_all(self):
        if not self.idle():return
        self.commit_editor()
        name=next(env['name'] for env in self.model.environments if env['id']==self.model.active_id)
        if not ThemedMessages.askyesno('Làm trống bảng',f'Xóa toàn bộ dữ liệu trong “{name}”? Giữ tên trường, STT và các bảng khác.',parent=self.parent):return
        if not self.idle():return
        try:
            self.model.update(rows=[{}]);self.reset_selection();self.reset_progress()
            self.info.configure(text=f'Đã làm trống “{name}”. Có thể dán dữ liệu mới.')
        except (ValueError,OSError) as error:self.app.notify_app('Chưa xóa được dữ liệu',str(error))

    def selection_bounds(self):
        if not self.model.fields:return None
        ids=[field['id'] for field in self.model.fields]
        first=self.anchor or self.cell;last=self.extent or self.cell
        if not first or not last or first[1] not in ids or last[1] not in ids:return None
        return min(first[0],last[0]),min(ids.index(first[1]),ids.index(last[1])),max(first[0],last[0]),max(ids.index(first[1]),ids.index(last[1]))

    def show_selection(self):
        self.sync_paste_mode()
        self.table.selection=self.selection_bounds();self.table.selected=self.cell;self.table.draw()
        if self.table.selection:
            r1,c1,r2,c2=self.table.selection
            self.info.configure(text=f'Đã chọn {r2-r1+1} hàng × {c2-c1+1} cột · STT {r1+1}–{r2+1} · Delete để xóa dữ liệu')

    def select_all(self,event=None):
        if not self.idle() or not self.model.fields:return 'break'
        self.commit_editor()
        self.cell=self.anchor=(0,self.model.fields[0]['id'])
        self.extent=(max(0,len(self.model.rows)-1),self.model.fields[-1]['id']);self.show_selection()
        return 'break'

    def clear_selection(self):
        if not self.idle():return 'break'
        self.commit_editor();bounds=self.selection_bounds()
        if not bounds:return 'break'
        r1,c1,r2,c2=bounds
        try:
            self.model.clear_cells(r1,r2,c1,c2);self.reset_progress()
            self.info.configure(text=f'Đã xóa dữ liệu vùng STT {r1+1}–{r2+1}. Giữ nguyên hàng và trường.')
        except (ValueError,OSError) as error:self.app.notify_app('Chưa xóa được vùng chọn',str(error))
        return 'break'

    def scroll_horizontal(self,*args):
        self.commit_editor();self.table.xview(*args)

    def scroll_page(self,direction):
        self.table.yview('scroll',direction,'pages');return 'break'

    def add_field(self):
        if not self.idle():return
        name=ThemedInputs.askstring('Thêm trường dữ liệu','Tên trường (ví dụ: Họ và tên, Ngày sinh, CCCD):',parent=self.parent)
        if not name:return
        try:
            if not self.idle():return
            self.model.add_field(name)
            self.refresh()
            self.cell=(0,self.model.fields[-1]['id'])
            self.anchor=self.extent=self.cell;self.table.selection=self.selection_bounds()
            self.table.selected=self.cell;self.table.see(*self.cell)
        except (ValueError,OSError) as error:self.app.notify_app('Chưa thêm được trường',str(error))

    def add_row(self):
        if not self.idle():return
        try:
            self.model.update(rows=self.model.rows+[{}])
            self.refresh()
            if self.model.fields:
                self.cell=(len(self.model.rows)-1,self.model.fields[0]['id'])
                self.anchor=self.extent=self.cell;self.table.selection=self.selection_bounds()
                self.table.selected=self.cell;self.table.see(*self.cell)
        except (ValueError,OSError) as error:self.app.notify_app('Chưa thêm được hàng',str(error))

    def select_cell(self,event):
        self.end_drag()
        self.commit_editor()
        row=self.table.identify_row(event.y);column=self.table.identify_column(event.x)
        if not row:
            self.cell=self.anchor=self.extent=None;self.table.selection=None;self.table.selected=None;self.table.draw()
        if event.y<self.table.header_height and column==f'#{len(self.visible_fields)+2}':
            self.add_field();return
        if event.y<self.table.header_height and column and 0<=int(column[1:])-2<len(self.model.fields):
            field=self.model.fields[int(column[1:])-2]
            self.cell=self.anchor=(0,field['id']);self.extent=(max(0,len(self.model.rows)-1),field['id'])
            self.table.focus_set();self.show_selection();return
        if not row or not column:return
        self.table.focus_set()
        index=int(column[1:])-2
        if 0<=index<len(self.visible_fields):
            field=self.visible_fields[index]
            self.cell=(int(row),field['id'])
            if not self.idle() or not getattr(event,'state',0)&1 or not self.anchor:self.anchor=self.cell
            self.extent=self.cell
            self.info.configure(text=f'STT {int(row)+1} · {field["name"]} · Ctrl+C / Sao chép ô')
        else:self.cell=self.anchor=self.extent=None
        self.show_selection()

    def drag_select(self,event):
        if not self.idle() or not self.anchor:return 'break'
        self.end_drag()
        table=self.table
        if event.y<table.header_height:table.yview('scroll',-1,'units')
        elif event.y>=table.header_height+table.page_rows*table.row_height:table.yview('scroll',1,'units')
        if event.x<0:table.xview_scroll(-1,'units')
        elif event.x>=table.winfo_width():table.xview_scroll(1,'units')
        y=max(table.header_height,min(event.y,table.header_height+table.page_rows*table.row_height-1))
        row=table.identify_row(y)
        column=table.identify_column(max(1,min(event.x,table.winfo_width()-2)))
        if row and column:
            index=max(0,min(len(self.model.fields)-1,int(column[1:])-2))
            self.extent=(int(row),self.model.fields[index]['id']);self.show_selection()
        if event.y<table.header_height or event.y>=table.header_height+table.page_rows*table.row_height or event.x<0 or event.x>=table.winfo_width():
            self.drag_timer=table.after(80,lambda:self.drag_select(event))
        return 'break'

    def end_drag(self,event=None):
        if self.drag_timer:
            self.table.after_cancel(self.drag_timer);self.drag_timer=None

    def move_cell(self,dr,dc,extend=False):
        if not self.model.fields:return 'break'
        row,field=(self.extent if extend else self.cell) or (self.table.start,self.visible_fields[0]['id'])
        column=next((i for i,item in enumerate(self.model.fields) if item['id']==field),0)
        row=max(0,min(self.model.MAX_ROWS-1,max(len(self.model.rows),self.table.page_rows-1),row+dr))
        column=max(0,min(len(self.model.fields)-1,column+dc))
        target=(row,self.model.fields[column]['id'])
        if extend and self.idle():
            self.anchor=self.anchor or self.cell or target;self.extent=target
        else:self.cell=self.anchor=self.extent=target
        self.refresh();self.table.see(*target)
        self.info.configure(text=f'STT {row+1} · {self.model.fields[column]["name"]} · Ctrl+C / Sao chép ô')
        return 'break'

    def edit_or_copy(self,event=None):
        if self.app.manager.state==self.app.manager.STATE_RECORDING:return self.copy_cell()
        if not self.idle() or not self.cell:return 'break'
        self.commit_editor()
        row,field=self.cell
        box=self.table.bbox(str(row),field)
        if not box:return 'break'
        entry=ttk.Entry(self.table)
        entry.insert(0,self.model.rows[row].get(field,'') if row<len(self.model.rows) else '')
        entry.place(x=box[0],y=box[1],width=box[2],height=box[3])
        self.editor=(entry,row,field)
        self.app.manager.shortcuts_suspended=True;self.app.manager.stop_global_hotkeys()
        entry.focus_set();entry.select_range(0,'end')
        entry.bind('<Return>',lambda e:self.commit_editor())
        entry.bind('<Escape>',lambda e:self.commit_editor(cancel=True))
        entry.bind('<FocusOut>',lambda e:self.commit_editor())
        entry.bind('<MouseWheel>',self.table._wheel)
        entry.bind('<Shift-MouseWheel>',self.table._horizontal_wheel)
        return 'break'

    def commit_editor(self,cancel=False):
        if not self.editor:return
        entry,row,field=self.editor;self.editor=None
        value=entry.get();entry.destroy()
        try:
            if not cancel and self.idle():self.model.set_cell(row,field,value);self.reset_progress()
        except (ValueError,OSError) as error:self.app.notify_app('Chưa lưu được ô',str(error))
        finally:
            self.app.manager.shortcuts_suspended=False
            if not self.app._closing:self.app.manager.reload_global_hotkeys()
        self.refresh()

    def copy_cell(self):
        state=self.app.manager.state
        if state not in (self.app.manager.STATE_IDLE,self.app.manager.STATE_RECORDING) or self.app.manager.external_busy:return 'break'
        if self.app.date_paste.busy:return 'break'
        self.app.date_paste.clear()
        self.commit_editor()
        bounds=self.selection_bounds()
        if state==self.app.manager.STATE_IDLE and bounds and (bounds[0]!=bounds[2] or bounds[1]!=bounds[3]):
            r1,c1,r2,c2=bounds
            stream=io.StringIO(newline='');writer=csv.writer(stream,delimiter='\t',lineterminator='\r\n')
            for row in range(r1,r2+1):writer.writerow([self.model.rows[row].get(field['id'],'') if row<len(self.model.rows) else '' for field in self.model.fields[c1:c2+1]])
            try:set_clipboard_text(stream.getvalue())
            except (OSError,ValueError,RuntimeError) as error:self.app.notify_app('Chưa sao chép được',str(error))
            else:self.info.configure(text=f'Đã sao chép {r2-r1+1} hàng × {c2-c1+1} cột.')
            return 'break'
        if not self.cell:
            self.app.notify_app('Chọn ô dữ liệu','Bấm vào ô cần lấy trước khi sao chép.');return 'break'
        row,field_id=self.cell
        field=next((field for field in self.model.fields if field['id']==field_id),None)
        if not field or not 0<=row<self.model.MAX_ROWS:return 'break'
        value=self.model.rows[row].get(field_id,'') if row<len(self.model.rows) else ''
        if not value.strip():
            self.app.notify_app('Ô đang trống',f'STT {row+1} · {field["name"]}: hãy nhập dữ liệu trước khi học.');return 'break'
        if state==self.app.manager.STATE_RECORDING:
            first=next((action for action in self.app.manager.recorder.actions if action.action_type in ('copy_field','paste_date')),None)
            if first and first.data_row!=row+1:
                self.app.notify_app('Hãy lấy cùng một STT',f'Lượt học này đang lấy STT {first.data_row}. Chọn các trường trên cùng hàng đó.');return 'break'
        is_date=field.get('paste_mode') in ('date_dmy','date_dmy_auto')
        try:
            if is_date:
                from date_paste import date_parts
                date_parts(value)
            set_clipboard_text(value)
            if is_date:
                recorder=self.app.manager.recorder
                callback=lambda:recorder.record_date_field(field_id,field['name'],row+1) if state==self.app.manager.STATE_RECORDING else None
                if field.get('paste_mode')=='date_dmy_auto':self.app.date_paste.arm(value,callback,navigation='auto')
                else:self.app.date_paste.arm(value,callback)
        except (OSError,ValueError,RuntimeError) as error:
            self.app.notify_app('Chưa sao chép được',str(error));return 'break'
        if state==self.app.manager.STATE_RECORDING:
            if not is_date:self.app.manager.recorder.record_field(field_id,field['name'],row+1)
            self.app.root.withdraw()
            self.app.his_window.withdraw()
            self.app.workspace.set_visible(False)
        self.app.notify_app('Đã sao chép ô',f'STT {row+1} · {field["name"]}. '+('Chọn ô ngày đầu tiên trên HIS, Ctrl+V rồi nhả Ctrl để điền 3 ô (trong 60 giây).' if is_date else 'Quay về HIS và dán.'))
        return 'break'

    def paste(self):
        if not self.idle():return 'break'
        self.commit_editor()
        try:
            text=self.app.root.clipboard_get()
            if len(text)>5000000:raise ValueError('Bảng dán quá lớn.')
            values=list(csv.reader(io.StringIO(text,newline=None),delimiter='\t'))
            if not values or not any(values):raise ValueError('Clipboard chưa có dữ liệu để dán.')
            if not self.model.fields:raise ValueError('Nhấn + để thêm trường dữ liệu trước khi dán danh sách.')
            bounds=self.selection_bounds()
            row,field=(bounds[0],self.model.fields[bounds[1]]['id']) if bounds else self.cell if self.cell else (0,self.model.fields[0]['id'])
            column=next((i for i,f in enumerate(self.model.fields) if f['id']==field),0)
            if values and values[0]:
                first=[value.strip().casefold() for value in values[0]]
                names=[item['name'].strip().casefold() for item in self.model.fields[column:column+len(first)]]
                if first[0]=='stt' or first==names:
                    raise ValueError('Vùng dán đang gồm STT / tiêu đề. Chỉ chọn các ô dữ liệu trong Excel rồi dán lại.')
            self.model.paste(row,column,values)
            self.reset_progress()
            self.refresh()
            self.cell=(row,self.model.fields[column]['id'])
            self.anchor=self.cell;self.extent=(row+len(values)-1,self.model.fields[column+max(map(len,values))-1]['id'])
            self.table.selection=self.selection_bounds()
            self.table.selected=self.cell;self.table.see(*self.cell);self.table.focus_set()
            self.info.configure(text=f'Đã dán {len(values)} hàng · STT {row+1}–{row+len(values)} · {self.model.fields[column]["name"]}')
        except (tk.TclError,ValueError,OSError,csv.Error) as error:self.app.notify_app('Chưa dán được bảng',str(error))
        return 'break'
