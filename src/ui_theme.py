"""Màu sắc và kiểu hiển thị chung của Học Vẹt."""
import math
import tkinter as tk
from tkinter import ttk

# ==========================================
# MODERN KEYCAP DESK PALETTE (IBM Model M + Parrot Icon)
# ==========================================
VINTAGE_BG = "#eae4d7"             # Vỏ bàn phím cơ cổ điển ấm sạch
VINTAGE_CARD_BG = "#fcfbf7"        # Mặt phím PBT ngà sáng sắc nét
VINTAGE_CARD_BORDER = "#cfc7b6"    # Viền vách phím
VINTAGE_INNER_GROOVE = "#dfd8c8"   # Hốc phím / bề mặt rãnh
VINTAGE_TEXT_HEAD = "#261e16"      # Nâu gỗ trầm (mặt bàn) độ tương phản cao
VINTAGE_TEXT_BODY = "#54473a"      # Nâu gỗ ấm cho nội dung
VINTAGE_TEXT_MUTED = "#7d7061"     # Chữ phụ ấm

BTN_YELLOW_TOP = "#f27d32"         # Cam trán chú vẹt (HỌC)
BTN_YELLOW_BOT = "#c45714"
BTN_YELLOW_TXT = "#ffffff"

BTN_GREEN_TOP = "#2fb344"          # Xanh lá lông cánh vẹt (CHẠY)
BTN_GREEN_BOT = "#1e8731"
BTN_GREEN_TXT = "#ffffff"

BTN_BLUE_TOP = "#1e88b5"           # Xanh ngọc đỉnh đầu & chóp cánh (DANH SÁCH)
BTN_BLUE_BOT = "#146185"
BTN_BLUE_TXT = "#ffffff"

BTN_RED_TOP = "#dc3e35"            # Phím ESC đỏ kinh điển (DỪNG / XÓA)
BTN_RED_BOT = "#a6261e"
BTN_RED_TXT = "#ffffff"

BTN_BEIGE_TOP = "#f7f4ec"          # Mặt phím PBT cổ điển
BTN_BEIGE_BOT = "#bfb6a4"
BTN_BEIGE_TXT = "#2b2219"

FONT_HEADER = ("Segoe UI", 12, "bold")
FONT_TITLE = ("Segoe UI", 9, "bold")
FONT_BODY = ("Segoe UI", 9)
FONT_BTN = ("Segoe UI", 9, "bold")


def rounded_rect_points(x1, y1, x2, y2, r, steps=5):
    """Tạo danh sách tọa độ góc bo tròn thật (cung tròn) thay cho đa giác spline bị méo."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    if r <= 0:
        return [x1, y1, x2, y1, x2, y2, x1, y2]
    corners = (
        (x2 - r, y1 + r, -math.pi / 2, 0.0),
        (x2 - r, y2 - r, 0.0, math.pi / 2),
        (x1 + r, y2 - r, math.pi / 2, math.pi),
        (x1 + r, y1 + r, math.pi, 1.5 * math.pi),
    )
    pts = []
    for cx, cy, start, end in corners:
        for i in range(steps + 1):
            angle = start + (end - start) * i / steps
            pts.extend((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return pts


def adjust_color(hex_color: str, factor: float) -> str:
    """Điều chỉnh độ sáng màu hex (factor > 1 làm sáng, factor < 1 làm tối)."""
    try:
        r = int(hex_color[1:3], 16)
        g = int(hex_color[3:5], 16)
        b = int(hex_color[5:7], 16)
        if factor >= 1.0:
            r = min(255, int(r + (255 - r) * (factor - 1.0)))
            g = min(255, int(g + (255 - g) * (factor - 1.0)))
            b = min(255, int(b + (255 - b) * (factor - 1.0)))
        else:
            r = max(0, int(r * factor))
            g = max(0, int(g * factor))
            b = max(0, int(b * factor))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return hex_color


def apply_theme(root, scale):
    root.option_add('*Font', FONT_BODY)
    root.option_add('*Background', VINTAGE_BG)
    root.option_add('*Foreground', VINTAGE_TEXT_HEAD)
    root.option_add('*Entry.Background', '#fffdf8')
    root.option_add('*Entry.selectBackground', BTN_BLUE_TOP)
    root.option_add('*Text.selectBackground', BTN_BLUE_TOP)
    root.option_add('*Menu.activeBackground', BTN_BLUE_TOP)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=VINTAGE_CARD_BG, foreground=VINTAGE_TEXT_HEAD, font=FONT_BODY)
    style.configure('TFrame', background=VINTAGE_CARD_BG)
    style.configure('TNotebook', background=VINTAGE_BG, borderwidth=0, tabmargins=[round(10*scale), round(6*scale), round(10*scale), 0])
    style.configure('TNotebook.Tab', font=('Segoe UI Semibold', 9), padding=(round(16*scale), round(8*scale)),
                    background='#dfd8c8', bordercolor=VINTAGE_CARD_BORDER, lightcolor='#dfd8c8')
    style.map('TNotebook.Tab',
              background=[('selected', VINTAGE_CARD_BG), ('active', '#e7e1d3')],
              foreground=[('selected', '#261e16'), ('active', '#3b2f24'), ('!selected', '#6d6051')],
              lightcolor=[('selected', VINTAGE_CARD_BG)],
              bordercolor=[('selected', VINTAGE_CARD_BORDER)])
    style.configure('Horizontal.TProgressbar', background=BTN_GREEN_TOP, troughcolor=VINTAGE_INNER_GROOVE,
                    bordercolor=VINTAGE_CARD_BORDER, lightcolor=BTN_GREEN_TOP, darkcolor=BTN_GREEN_BOT, thickness=round(8*scale))
    style.configure('TLabel', background=VINTAGE_CARD_BG, foreground=VINTAGE_TEXT_BODY)
    style.configure('TCheckbutton', background=VINTAGE_CARD_BG, foreground=VINTAGE_TEXT_BODY,
                    padding=round(4 * scale))
    style.map('TCheckbutton', background=[('active', VINTAGE_CARD_BG)])
    style.configure('TRadiobutton', background=VINTAGE_CARD_BG, foreground=VINTAGE_TEXT_BODY,
                    padding=round(4 * scale))
    style.map('TRadiobutton', background=[('active', VINTAGE_CARD_BG)])
    style.configure('TEntry', fieldbackground='#ffffff', padding=round(5 * scale),
                    bordercolor=VINTAGE_CARD_BORDER, lightcolor=VINTAGE_CARD_BORDER)
    style.configure('TSpinbox', fieldbackground='#ffffff', background=BTN_BEIGE_TOP,
                    arrowcolor=VINTAGE_TEXT_HEAD, bordercolor=VINTAGE_CARD_BORDER, padding=round(4 * scale))
    style.configure('TCombobox', fieldbackground='#ffffff', background=BTN_BEIGE_TOP,
                    arrowcolor=VINTAGE_TEXT_HEAD, bordercolor=VINTAGE_CARD_BORDER, padding=round(5 * scale))
    style.map('TCombobox', fieldbackground=[('readonly', '#ffffff')],
              selectbackground=[('readonly', BTN_BLUE_TOP)], selectforeground=[('readonly', BTN_BLUE_TXT)])
    style.configure('Profile.TCombobox', padding=(round(10*scale), round(6*scale)))
    for name, top, bottom, text in (
            ('TButton', BTN_BEIGE_TOP, BTN_BEIGE_BOT, BTN_BEIGE_TXT),
            ('Primary.TButton', BTN_GREEN_TOP, BTN_GREEN_BOT, BTN_GREEN_TXT),
            ('Info.TButton', BTN_BLUE_TOP, BTN_BLUE_BOT, BTN_BLUE_TXT),
            ('Danger.TButton', BTN_RED_TOP, BTN_RED_BOT, BTN_RED_TXT)):
        style.configure(name, background=top, foreground=text, bordercolor=bottom,
                        lightcolor=adjust_color(top, 1.06), darkcolor=bottom, relief='raised', borderwidth=1,
                        font=FONT_BTN, padding=(round(11*scale), round(6*scale)), focusthickness=1)
        style.map(name, background=[('disabled', VINTAGE_INNER_GROOVE), ('pressed', bottom), ('active', adjust_color(top, 1.07))],
                  foreground=[('disabled', VINTAGE_TEXT_MUTED)], relief=[('pressed', 'sunken')])
    style.configure('TSeparator', background=VINTAGE_CARD_BORDER)
    style.configure('TScrollbar', background=BTN_BEIGE_BOT, troughcolor=VINTAGE_INNER_GROOVE,
                    arrowcolor=VINTAGE_TEXT_HEAD, bordercolor=VINTAGE_CARD_BORDER)
    style.configure('RetroHardware.Vertical.TScrollbar', background=BTN_BEIGE_BOT,
                    troughcolor=VINTAGE_INNER_GROOVE, arrowcolor=VINTAGE_TEXT_HEAD)
    style.configure('RetroHardware.Treeview', background='#ffffff', fieldbackground='#ffffff',
                    foreground=VINTAGE_TEXT_HEAD, font=FONT_BODY, rowheight=round(29*scale), borderwidth=0)
    style.configure('RetroHardware.Treeview.Heading', background=VINTAGE_INNER_GROOVE,
                    foreground=VINTAGE_TEXT_HEAD, font=FONT_TITLE, relief='flat', padding=(round(8*scale), round(7*scale)))
    style.map('RetroHardware.Treeview', background=[('selected', BTN_BLUE_TOP)],
              foreground=[('selected', BTN_BLUE_TXT)])


def create_dialog(parent, title, subtitle='', size=(640, 420), modal=True):
    from app_info import APP_NAME, APP_VERSION
    win = tk.Toplevel(parent)
    win.title(f'{title} — {APP_NAME}')
    win.configure(bg=VINTAGE_BG)
    win.transient(parent.winfo_toplevel())
    scale = parent.winfo_fpixels('1i') / 96
    width = min(round(size[0] * scale), parent.winfo_screenwidth() - 60)
    height = min(round(size[1] * scale), parent.winfo_screenheight() - 80)
    win.geometry(f'{width}x{height}')
    win.minsize(min(width, round(460*scale)), min(height, round(320*scale)))
    header = tk.Frame(win, bg=VINTAGE_BG, padx=18, pady=12)
    header.pack(fill=tk.X)
    tk.Label(header, text=f'{APP_NAME.upper()}  ·  v{APP_VERSION}', bg=VINTAGE_INNER_GROOVE,
             fg=VINTAGE_TEXT_BODY, font=('Segoe UI', 8, 'bold'), padx=8, pady=2).pack(anchor='w')
    tk.Label(header, text=title, bg=VINTAGE_BG, fg=VINTAGE_TEXT_HEAD,
             font=('Bahnschrift SemiCondensed', 19, 'bold')).pack(anchor='w', pady=(6, 0))
    if subtitle:
        label = tk.Label(header, text=subtitle, bg=VINTAGE_BG, fg=VINTAGE_TEXT_BODY,
                         font=FONT_BODY, justify='left', anchor='w', wraplength=width-48)
        label.pack(fill=tk.X, pady=(4, 0))
        win.bind('<Configure>', lambda event: label.configure(wraplength=max(200, win.winfo_width()-48))
                 if event.widget is win else None, add='+')
    win.footer = ttk.Frame(win, padding=(18, 10, 18, 14))
    win.footer.pack(side=tk.BOTTOM, fill=tk.X)
    win.body = ttk.Frame(win, padding=16, relief='solid', borderwidth=1)
    win.body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 4))
    if modal:
        win.grab_set()
    return win


def _run_modal(win, accept, cancel):
    root = win._root()
    app = getattr(root, '_hocvet_app', None)
    if app:
        app._register_shortcut_dialog(win, {'dialog_save': accept, 'dialog_cancel': cancel})
    else:
        win.bind('<Control-Return>', lambda event: accept())
        win.bind('<Escape>', lambda event: cancel())
    win.protocol('WM_DELETE_WINDOW', cancel)
    win.wait_window()


class ThemedMessages:
    @staticmethod
    def _show(title, message, parent=None, question=False, error=False):
        parent = parent or tk._default_root
        previous_grab = parent.grab_current()
        win = create_dialog(parent, title, 'Vui lòng xác nhận để tiếp tục.' if question else '', size=(600, 380))
        result = [False]
        # Vùng văn bản có cuộn để tên kịch bản dài / lỗi dài vẫn đọc được.
        text = tk.Text(win.body, wrap='word', font=FONT_BODY, bg=VINTAGE_CARD_BG,
                       fg=VINTAGE_TEXT_BODY, relief='flat', borderwidth=0, height=7, padx=4, pady=4)
        scroll = ttk.Scrollbar(win.body, command=text.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        text.configure(yscrollcommand=scroll.set)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert('1.0', message)
        text.configure(state='disabled')
        def finish(value):
            result[0] = value
            win.destroy()
        accept = lambda: finish(True)
        cancel = lambda: finish(False)
        ttk.Button(win.footer, text='Xác nhận' if question else 'Đóng',
                   style='Danger.TButton' if question or error else 'Primary.TButton',
                   command=accept).pack(side=tk.RIGHT)
        if question:
            button = ttk.Button(win.footer, text='Hủy', command=cancel)
            button.pack(side=tk.RIGHT, padx=8)
            button.focus_set()
        _run_modal(win, accept, cancel)
        if previous_grab and previous_grab.winfo_exists():
            previous_grab.grab_set()
        return result[0]

    @staticmethod
    def showinfo(title, message, parent=None):
        return ThemedMessages._show(title, message, parent)

    showwarning = showinfo

    @staticmethod
    def showerror(title, message, parent=None):
        return ThemedMessages._show(title, message, parent, error=True)

    @staticmethod
    def askyesno(title, message, parent=None):
        return ThemedMessages._show(title, message, parent, question=True)


class ThemedInputs:
    @staticmethod
    def _ask(title, prompt, parent=None, initialvalue='', minvalue=None, maxvalue=None, numeric=False):
        parent = parent or tk._default_root
        previous_grab = parent.grab_current()
        win = create_dialog(parent, title, 'Nhập thông tin rồi chọn Lưu.', size=(620, 340))
        ttk.Label(win.body, text=prompt, wraplength=480, justify='left').pack(anchor='w', pady=(0, 12))
        value = tk.StringVar(value='' if initialvalue is None else str(initialvalue))
        entry = ttk.Entry(win.body, textvariable=value)
        entry.pack(fill=tk.X)
        entry.select_range(0, tk.END)
        result = [None]
        def accept():
            answer = value.get()
            if numeric:
                try:
                    answer = float(answer)
                    if not math.isfinite(answer):
                        raise ValueError()
                    if minvalue is not None and answer < minvalue or maxvalue is not None and answer > maxvalue:
                        raise ValueError()
                except ValueError:
                    ThemedMessages.showerror('Giá trị không hợp lệ',
                        f'Nhập một số từ {minvalue if minvalue is not None else "−∞"} đến {maxvalue if maxvalue is not None else "+∞"}.', parent=win)
                    entry.focus_set()
                    return
            result[0] = answer
            win.destroy()
        cancel = win.destroy
        ttk.Button(win.footer, text='Lưu', style='Primary.TButton', command=accept).pack(side=tk.RIGHT)
        ttk.Button(win.footer, text='Hủy', command=cancel).pack(side=tk.RIGHT, padx=8)
        win.bind('<Return>', lambda event: accept())
        entry.focus_set()
        _run_modal(win, accept, cancel)
        if previous_grab and previous_grab.winfo_exists():
            previous_grab.grab_set()
        return result[0]

    @staticmethod
    def askstring(title, prompt, **options):
        return ThemedInputs._ask(title, prompt, **options)

    @staticmethod
    def askfloat(title, prompt, **options):
        return ThemedInputs._ask(title, prompt, numeric=True, **options)
