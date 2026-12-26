"""
Học Vẹt - Giao diện điều khiển thao tác trên Windows
Tác giả: Nhật Nam (GitHub: @UIBreaker)

Các chức năng chính:
- Thêm tính năng Xóa kịch bản (Delete Profile) linh hoạt từ thanh điều khiển hoặc trực tiếp trên từng thẻ kịch bản với xác nhận an toàn.
- Bố cục danh sách kịch bản (Script Deck) đẹp mắt, trực quan, dễ quản lý.
- Thông báo Thông báo riêng của ứng dụng cho mọi sự kiện:
  + Bắt đầu học thao tác
  + Dừng học & lưu thao tác
  + Dừng khẩn cấp (Panic Stop)
  + Xóa sạch các bước / Xóa kịch bản
  + Bắt đầu chạy kịch bản
  + Hoàn thành kịch bản
- Tính năng Sao chép & Dán kịch bản (Copy/Paste Script qua Clipboard) để chia sẻ siêu tốc giữa các máy tính.
- Chạy ngầm dưới Khay hệ thống Windows (System Tray), phím tắt hoạt động 100% khi ẩn.
- Tùy biến tổ hợp phím trong Cài đặt.
- Biểu tượng ứng dụng: Chú vẹt xanh gõ phím cơ cổ điển.
"""

import math
import os
import sys
import time
import threading
import queue
import ctypes
from pathlib import Path
from ctypes import wintypes
import tkinter as tk
from tkinter import ttk, filedialog
from record_notice import RecordNotice
from overlay_input import OverlayInput
from retro_controls import RetroSlider
from his_environment import HisEnvironment
from shortcuts import SHORTCUT_ACTIONS, parse_hotkey, tk_sequence, validate_shortcuts

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from core import (
    enable_dpi_awareness,
    MacroAction,
    ScriptProfile,
    MacroManager,
    MacroStorage,
    decode_reference,
    normalize_hotkey,
    play_sound,
)

from app_info import APP_NAME, APP_VERSION
from ui_theme import (
    VINTAGE_BG, VINTAGE_CARD_BG, VINTAGE_CARD_BORDER, VINTAGE_INNER_GROOVE,
    VINTAGE_TEXT_HEAD, VINTAGE_TEXT_BODY, VINTAGE_TEXT_MUTED,
    BTN_YELLOW_TOP, BTN_YELLOW_BOT, BTN_YELLOW_TXT, BTN_GREEN_TOP, BTN_GREEN_BOT, BTN_GREEN_TXT,
    BTN_BLUE_TOP, BTN_BLUE_BOT, BTN_BLUE_TXT, BTN_RED_TOP, BTN_RED_BOT, BTN_RED_TXT,
    BTN_BEIGE_TOP, BTN_BEIGE_BOT, BTN_BEIGE_TXT, FONT_HEADER, FONT_TITLE, FONT_BODY, FONT_BTN,
    apply_theme, create_dialog, ThemedMessages, ThemedInputs, adjust_color, rounded_rect_points,
)
messagebox = ThemedMessages
simpledialog = ThemedInputs


def get_resource_path(relative_path: str) -> str:
    """Lấy đường dẫn tài nguyên chuẩn xác kể cả khi chạy từ mã nguồn hoặc file .exe đóng gói."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    asset = os.path.join(root, "assets", relative_path)
    return asset if os.path.exists(asset) else os.path.join(root, relative_path)


def _create_exit_badge_icon(master, size=14):
    """Tạo biểu tượng dấu × nền đỏ thuần Tk (không cần nạp PIL khi khởi động)."""
    img = tk.PhotoImage(master=master, width=size, height=size)
    pad = max(3, size // 4)
    for y in range(size):
        row = []
        for x in range(size):
            corner = (x in (0, size - 1) and y in (0, 1, size - 2, size - 1)) or (
                y in (0, size - 1) and x in (1, size - 2)
            )
            if corner:
                row.append(VINTAGE_BG)
            elif pad <= x < size - pad and pad <= y < size - pad and (abs(x - y) <= 1 or abs(x + y - (size - 1)) <= 1):
                row.append(BTN_RED_TXT)
            else:
                row.append(BTN_RED_BOT)
        img.put('{' + ' '.join(row) + '}', to=(0, y))
    return img


def create_tray_icon_image():
    """Tạo biểu tượng System Tray từ ảnh chú vẹt xanh gõ phím cơ với bo tròn mềm mại."""
    from PIL import Image, ImageDraw
    icon_path = get_resource_path("app_icon.png")
    if os.path.exists(icon_path):
        try:
            img = Image.open(icon_path).convert("RGBA")
            size = (64, 64)
            img = img.resize(size, Image.Resampling.LANCZOS)
            mask = Image.new("L", size, 0)
            draw = ImageDraw.Draw(mask)
            draw.rounded_rectangle([(0, 0), (63, 63)], radius=14, fill=255)
            output = Image.new("RGBA", size, (0, 0, 0, 0))
            output.paste(img, (0, 0), mask=mask)
            return output
        except Exception:
            pass

    # Fallback
    img = Image.new("RGBA", (64, 64), color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill="#ece7de", outline="#ded7cb", width=3)
    draw.ellipse([14, 14, 50, 50], fill="#d94f4f", outline="#a42a2a", width=2)
    return img


class Retro3DButton(tk.Canvas):
    """Nút bấm 3D bề mặt mờ (Matte) có độ nảy cơ học và chuyển động mượt mà khi tương tác."""
    animations_enabled = True

    def __init__(
        self,
        parent,
        text="",
        command=None,
        width=130,
        height=38,
        top_color=BTN_YELLOW_TOP,
        bot_color=BTN_YELLOW_BOT,
        text_color=BTN_YELLOW_TXT,
        font=FONT_BTN,
        radius=8,
        **kwargs
    ):
        dpi_scale = parent.winfo_fpixels('1i') / 96
        width, height = round(width * dpi_scale), round(height * dpi_scale)
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent.cget("bg") if hasattr(parent, "cget") else VINTAGE_CARD_BG,
            highlightthickness=0,
            cursor="hand2",
            **kwargs
        )
        self.text = text
        self.command = command
        self.width = width
        self.height = height
        self.top_color = top_color
        self.bot_color = bot_color
        self.text_color = text_color
        self.font = font
        self.radius = radius
        self.pressed = False
        self.hovered = False
        self.offset = 0.0
        self._hover_t = 0.0
        self.state = "normal"
        self._anim_timer = None
        self._hover_timer = None

        self.bind('<Configure>', self._resize)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Destroy>", self._on_destroy, add='+')
        self.configure(takefocus=True)
        self.bind('<Return>', self._activate)
        self.bind('<space>', self._activate)
        self.bind('<FocusIn>', lambda event: self.configure(highlightthickness=2, highlightbackground=BTN_BLUE_BOT))
        self.bind('<FocusOut>', lambda event: self.configure(highlightthickness=0))
        self._draw()

    def _resize(self, event):
        if (self.width, self.height) != (event.width, event.height):
            self.width, self.height = event.width, event.height
            self._draw()

    def _cancel_anim(self):
        if self._anim_timer:
            try:
                self.after_cancel(self._anim_timer)
            except Exception:
                pass
            self._anim_timer = None

    def _cancel_hover_anim(self):
        if self._hover_timer:
            try:
                self.after_cancel(self._hover_timer)
            except Exception:
                pass
            self._hover_timer = None

    def _on_destroy(self, event=None):
        self._cancel_anim()
        self._cancel_hover_anim()

    def _animate_hover(self, target: float):
        self._cancel_hover_anim()
        if not self.animations_enabled:
            self._hover_t = target
            self._draw()
            return
        start = self._hover_t
        diff = target - start
        if abs(diff) < 0.02:
            self._hover_t = target
            self._draw()
            return
        steps = 6
        def step(i=1):
            if not self.winfo_exists():
                return
            if i <= steps:
                t = i / steps
                self._hover_t = start + diff * (1.0 - (1.0 - t) ** 3)
                self._draw()
                self._hover_timer = self.after(15, step, i + 1)
            else:
                self._hover_t = target
                self._draw()
                self._hover_timer = None
        step(1)

    def _on_enter(self, event=None):
        if self.state == "disabled":
            return
        self.hovered = True
        self._animate_hover(1.0)

    def _on_leave(self, event=None):
        self.hovered = False
        if self.pressed:
            self.pressed = False
            self.offset = 0.0
        self._cancel_anim()
        self._animate_hover(0.0)

    @staticmethod
    def _play_key_sound(kind: str):
        try:
            import sound_fx
            sound_fx.play(kind)
        except Exception:
            pass

    def _activate(self, event=None):
        if self.state != 'disabled' and self.command:
            self._play_key_sound('key_down')
            if self.animations_enabled:
                self._animate_press_release(self.command)
            else:
                self.command()
        return 'break'

    def _animate_press_release(self, command):
        """Mô phỏng chu kỳ nhấn nảy cơ học mượt 60fps khi kích hoạt qua phím."""
        self._cancel_anim()
        frames = [3.0, 2.5, 1.7, 0.8, -0.3, -0.8, -0.5, -0.1, 0.0]
        def step(idx=0):
            if not self.winfo_exists():
                return
            if idx < len(frames):
                self.offset = frames[idx]
                self._draw()
                self._anim_timer = self.after(15, step, idx + 1)
            else:
                self._anim_timer = None
        self.offset = 3.0
        self._draw()
        self._anim_timer = self.after(15, step, 0)
        command()

    def _draw_round_rect(self, x1, y1, x2, y2, r, **kwargs):
        return self.create_polygon(rounded_rect_points(x1, y1, x2, y2, r), **kwargs)

    def _draw(self):
        self.delete("all")
        hover_t = self._hover_t if (self.state != "disabled" and not self.pressed) else 0.0
        hover_lift = -1.2 * hover_t if self.offset == 0.0 else 0.0
        offset = self.offset + hover_lift
        w, h = self.width, self.height
        r = self.radius

        if self.state == "disabled":
            t_col = VINTAGE_INNER_GROOVE
            b_col = VINTAGE_CARD_BORDER
            txt_col = VINTAGE_TEXT_MUTED
            highlight_col = None
            dish_col = None
        else:
            if self.pressed:
                t_col = adjust_color(self.top_color, 0.92)
                highlight_col = None
                dish_col = adjust_color(self.top_color, 0.96)
            else:
                t_col = adjust_color(self.top_color, 1.0 + 0.075 * hover_t)
                highlight_col = adjust_color(self.top_color, 1.18 + 0.08 * hover_t)
                dish_col = adjust_color(self.top_color, 1.05 + 0.07 * hover_t)
            b_col = self.bot_color
            txt_col = self.text_color

        # Hốc phím cơ thụt xuống (key well) + vách nghiêng keycap 3D
        self._draw_round_rect(1, 2, w - 1, h, r + 1, fill='#cdc5b4', outline="")
        self._draw_round_rect(2, 2, w - 2, h - 1, r, fill=b_col, outline="")
        # Mặt nắp phím PBT chuyển động dọc mượt theo sub-pixel offset
        top_y = max(0.5, 2.0 + offset)
        bot_y = min(h - 2.0, h - 5.0 + offset)
        self._draw_round_rect(3, top_y, w - 3, bot_y, max(2, r - 1), fill=t_col, outline="")
        # Lòng phím hơi lõm đặc trưng bàn phím cơ cổ điển
        if dish_col and bot_y - top_y >= 24 and w >= 72:
            self._draw_round_rect(7, top_y + 3, w - 7, bot_y - 3, max(2, r - 3), fill=dish_col, outline="")
        # Viền phản quang tinh tế mép trên (tắt khi nhấn kịch đáy)
        if highlight_col and not self.pressed and h > 20:
            self.create_line(5 + r, top_y + 1, w - 5 - r, top_y + 1, fill=highlight_col, width=1)

        # Tự tách ký hiệu phím tắt (F8 / F9 / ESC) lên góc keycap nếu đủ cao
        main_txt, legend = self.text, None
        if h >= 42 and w >= 120 and ' · ' in self.text:
            left, right = self.text.rsplit(' · ', 1)
            if 1 <= len(right) <= 6 and ' ' not in right:
                main_txt, legend = left, right

        center_y = (top_y + bot_y) // 2
        if legend:
            badge_w = max(24, len(legend) * 7 + 10)
            bx2, bx1 = w - 9, w - 9 - badge_w
            by1, by2 = top_y + 5, top_y + 20
            badge_bg = adjust_color(b_col, 0.92) if self.state != 'disabled' else VINTAGE_CARD_BORDER
            self._draw_round_rect(bx1, by1, bx2, by2, 4, fill=badge_bg, outline="")
            self.create_text((bx1 + bx2) // 2, (by1 + by2) // 2, text=legend, fill=txt_col, font=('Segoe UI', 7, 'bold'))
            self.create_text((w - badge_w // 2) // 2 + 2, center_y, text=main_txt, fill=txt_col, font=self.font,
                             width=max(20, w - badge_w - 20), justify='center')
        else:
            self.create_text(
                w // 2, center_y, text=main_txt, fill=txt_col, font=self.font,
                width=max(20, w - 16), justify='center',
            )

    def _on_press(self, event):
        if self.state == "disabled":
            return
        self.focus_set()
        self.pressed = True
        self._cancel_anim()
        self.offset = 3.0
        self._play_key_sound('key_down')
        self._draw()

    def _on_release(self, event):
        if self.state == "disabled":
            return
        self.pressed = False
        self._cancel_anim()
        self._play_key_sound('key_up')
        if self.animations_enabled:
            # Độ nảy lò xo cơ học mượt 60fps (damped spring rebound)
            frames = [2.6, 1.9, 1.0, 0.2, -0.5, -0.85, -0.5, -0.15, 0.0]
            def bounce(idx=0):
                if not self.winfo_exists():
                    return
                if idx < len(frames):
                    self.offset = frames[idx]
                    self._draw()
                    self._anim_timer = self.after(15, bounce, idx + 1)
                else:
                    self._anim_timer = None
            self._anim_timer = self.after(12, bounce, 0)
        else:
            self.offset = 0.0
            self._draw()
        if self.command:
            self.command()

    def configure_state(self, state: str):
        self.state = state
        if state == 'disabled':
            self.pressed = False
            self.hovered = False
            self._hover_t = 0.0
            self.offset = 0.0
            self._cancel_anim()
            self._cancel_hover_anim()
        self.configure(takefocus=state != 'disabled')
        self.configure(cursor="hand2" if state != "disabled" else "arrow")
        self._draw()

    def set_text(self, new_text: str):
        self.text = new_text
        self._draw()


class HocVetApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} // Nhật Nam (@UIBreaker) [v{APP_VERSION}]")
        enable_dpi_awareness()
        self.dpi_scale = root.winfo_fpixels('1i') / 96
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        self.root.geometry(f"{min(round(800*self.dpi_scale), screen_w - 60)}x{min(round(740*self.dpi_scale), screen_h - 80)}")
        self.root.minsize(min(round(740*self.dpi_scale), screen_w-40), min(round(700*self.dpi_scale), screen_h-70))
        self.root.configure(bg=VINTAGE_BG)

        # Cài đặt biểu tượng ứng dụng chú vẹt gõ phím cơ
        ico_path = get_resource_path("app_icon.ico")
        png_path = get_resource_path("app_icon.png")
        if os.path.exists(ico_path):
            try:
                self.root.iconbitmap(default=ico_path)
            except Exception:
                pass
        elif os.path.exists(png_path):
            try:
                self._app_icon_tk = tk.PhotoImage(file=png_path)
                self.root.iconphoto(True, self._app_icon_tk)
            except Exception:
                pass

        # Khởi tạo Core MacroManager
        self.manager = MacroManager()
        self.his = HisEnvironment(Path(self.manager.library_path).with_name('his_environment.json'))
        self.his_panel = None
        self.his_window = None
        self.manager.prepare_field_data = self.his.prepare
        self._shortcut_dialogs = {}
        self._shortcut_bindings = []
        self._closing = False
        self._ui_events = queue.SimpleQueue()
        self._recorded_count = 0
        self._rendered_record_count = 0
        self._pending_progress = None
        self._pending_panel_drag = None
        self._last_progress_draw = 0.0
        self._preview_start = 0
        self._preview_profile = None
        self.record_notice = RecordNotice(root)
        self.record_notice.on_hide = self._hide_controls
        self._pending_play = None
        self.root._hocvet_app = self
        self._shortcut_commands = {
            'play': lambda:self._cmd_start_playing(from_hotkey=True), 'stop_record': lambda:self._cmd_stop_recording(from_hotkey=True),
            'add_profile': self._cmd_add_profile, 'edit_profile': self._edit_active_profile,
            'delete_profile': self._cmd_delete_active_profile,
            'copy_script': self._cmd_copy_script, 'paste_script': self._cmd_paste_script,
            'import_file': self._cmd_load_file, 'export_file': self._cmd_save_file,
            'edit_delay': self._cmd_edit_delay, 'delete_action': self._cmd_delete_selected_action,
            'clear_actions': self._cmd_clear_actions,
            'wait_window': lambda: self._cmd_add_condition('wait_window'),
            'wait_image': lambda: self._cmd_add_condition('wait_image'),
            'list_next': lambda: self._cmd_add_condition('list_next'),
            'edit_condition': self._cmd_edit_condition,
            'details': self._toggle_details,
            'prev_page': lambda: self._change_preview(-1),
            'next_page': lambda: self._change_preview(1),
            'settings': self._cmd_open_settings, 'help': self._cmd_help,
            'hide': self._hide_to_tray, 'show': self._show_from_tray,
            'data_folder': lambda: os.startfile(os.path.dirname(self.manager.library_path)),
            'exit': self._exit_app,
            'toggle_movement': lambda: self.ignore_movement_var.set(not self.ignore_movement_var.get()),
            'toggle_countdown': lambda: self.countdown_var.set(not self.countdown_var.get()),
        }
        for name in SHORTCUT_ACTIONS:
            if name.startswith('speed_'):
                self._shortcut_commands[name] = lambda value=name[6:]: self._set_speed(value + 'x')
        self.manager.on_command = lambda name: self._post(self._dispatch_shortcut, name)
        self.manager.on_record_toggle = lambda: self._post(self._toggle_recording)
        self.manager.on_panic = lambda: self._post(self._cmd_emergency_stop, True)
        self.manager.has_pending_activity = lambda: self._pending_play is not None or self.countdown_timer is not None
        self.manager.on_record_stopped = lambda profile, count: self._post(self._record_saved, profile, count)
        self.manager.recorder.ignore_mouse = lambda x,y:self.record_notice.moving or self._is_own_window(x,y)
        self.manager.recorder.ignore_keyboard = self._is_own_focus
        from date_paste import DatePaste
        self.date_paste=DatePaste(self._is_own_focus,lambda error:self._post(self.notify_app,'Chưa dán được ngày',error))
        self.manager.recorder.ignore_key_event=self.date_paste.ignore_recording
        self.manager.player.protect_mouse = self._is_own_window
        self.manager.player.protect_keyboard = self._is_own_focus
        self.overlay_input = OverlayInput()
        self.overlay_input.on_physical_mouse = self.manager.player.notify_user_mouse
        self.manager.player.on_input_finished = self.overlay_input.drain

        # Biến cấu hình giao diện
        self.speed_var = tk.StringVar(value="1.0x")
        self.loop_count_var = tk.StringVar(value="1")
        self.loop_delay_var = tk.StringVar(value="1.0")
        self.ignore_movement_var = tk.BooleanVar(value=True)
        self.countdown_var = tk.BooleanVar(value=True)

        self.countdown_timer = None
        self.tray_icon = None
        self._extensions = None
        self._workspace = None
        self.work_tab = None

        # Kết nối Callbacks từ Core Manager
        self.manager.on_state_changed = self._on_manager_state_changed
        self.manager.on_action_recorded = self._on_action_recorded
        self.manager.on_step = self._on_player_step
        self.manager.on_play_finished = lambda success, aborted: self._post(self._on_player_finished, success, aborted)
        self.manager.on_profile_triggered = self._on_profile_triggered
        self.manager.player.on_wait = lambda text: self._post(self._show_wait, text)
        self.manager.player.on_pause_changed = lambda paused, step, total, cur_loop, total_loops: self._post(
            self._on_player_pause_changed, paused, step, total, cur_loop, total_loops
        )
        self.manager.player.on_field_copied=lambda env,field,row:self._post(self._his_field_copied,env,field,row)

        # Cài đặt Theme (bỏ qua nếu _run_primary_app đã áp dụng) & Xây dựng Giao diện
        Retro3DButton.animations_enabled = self.manager.animations_enabled
        RetroSlider.animations_enabled = self.manager.animations_enabled
        if not getattr(self.root, '_hocvet_theme_applied', False):
            self._setup_retro_styles()
        self._build_ui()
        self._sync_his_window()
        self._install_shortcuts()

        # Khởi động phím tắt toàn cục
        self.manager.start_global_hotkeys()

        # Khởi động Khay hệ thống (System Tray) sau khi cửa sổ sẵn sàng
        self.root.after(120, self._setup_system_tray)

        # Bắt sự kiện đóng cửa sổ
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self._handle_state_ui(self.manager.state)
        self._pump_timer = self.root.after(40, self._process_ui_events)
        self.root.bind('<Destroy>', self._cleanup_ui, add='+')

    @property
    def extensions(self):
        if self._extensions is None:
            from extensions_ui import ExtensionsPanel
            win = self.extensions_window = tk.Toplevel(self.root)
            win.withdraw()
            win.title(f'Tiện ích mở rộng — {APP_NAME}')
            win.configure(bg='#12151c')
            w = min(round(780 * self.dpi_scale), self.root.winfo_screenwidth() - 60)
            h = min(round(520 * self.dpi_scale), self.root.winfo_screenheight() - 80)
            win.geometry(f'{w}x{h}')
            win.minsize(min(w, round(620 * self.dpi_scale)), min(h, round(420 * self.dpi_scale)))
            win.protocol('WM_DELETE_WINDOW', lambda: self._toggle_extensions_drawer(False))
            win.bind('<Escape>', lambda e: self._toggle_extensions_drawer(False))
            self._extensions = ExtensionsPanel(win, self)
        return self._extensions

    @property
    def workspace(self):
        if self._workspace is None:
            from workspace_ui import WorkspacePanel
            if self.work_tab is None:
                self.work_tab = tk.Frame()
            self._workspace = WorkspacePanel(self.work_tab, self)
            self._workspace.set_activation_mode(self.manager.script_activation)
        return self._workspace

    def _post(self, callback, *args):
        if not self._closing:
            self._ui_events.put((callback, args))

    def _process_ui_events(self):
        if self._closing:
            return
        if getattr(self, '_pump_timer', None):
            self.root.after_cancel(self._pump_timer)
        self._pump_timer = self.root.after(40, self._process_ui_events)
        for _ in range(50):
            try:
                callback, args = self._ui_events.get_nowait()
            except queue.Empty:
                break
            try:
                callback(*args)
            except Exception as error:
                self._set_hud(str(error), BTN_RED_BOT)
                self.record_notice.show('Không thể thực hiện', str(error), duration=5000)
        if self._pending_panel_drag is not None:
            position,self._pending_panel_drag=self._pending_panel_drag,None
            self.record_notice.drag_to(*position)
        if self.manager.state == MacroManager.STATE_RECORDING and self._recorded_count != self._rendered_record_count:
            count = self._recorded_count
            self.lbl_stats.configure(text=f'Đang học · {count:,} thao tác · phím dừng: {self.manager.button_hotkeys.get("stop_record") or self.manager.hotkey_record_str}')
            self._rendered_record_count = count
        if self._workspace is not None: self._workspace.poll_frame()
        self.record_notice.set_busy(self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None)
        if self.overlay_input.active and self.manager.state != MacroManager.STATE_PLAYING:
            self.overlay_input.deactivate()
        now = time.monotonic()
        if self._pending_progress and now-self._last_progress_draw >= .1:
            progress, self._pending_progress = self._pending_progress, None
            self._draw_player_step(*progress)
            self._last_progress_draw = now

    def _show_wait(self, text):
        self._pending_progress = None
        self._set_hud(text, '#1f4d66')

    def _cleanup_ui(self, event):
        if event.widget is self.root:
            self._closing = True
            self.date_paste.close()
            self.overlay_input.close()
            self.record_notice.close(force=True)
            if self._workspace is not None: self._workspace.close()
            for timer in (getattr(self, '_pump_timer', None), self.countdown_timer, self._pending_play, getattr(self, '_sim_timer', None)):
                if timer:
                    try:
                        self.root.after_cancel(timer)
                    except tk.TclError:
                        pass

    @staticmethod
    def _is_own_window(x, y):
        user32 = ctypes.windll.user32
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        process = wintypes.DWORD()
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process))
        return process.value == os.getpid()

    @staticmethod
    def _is_own_focus():
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        process = wintypes.DWORD()
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(process))
        return process.value == os.getpid()

    def _setup_retro_styles(self):
        apply_theme(self.root, self.dpi_scale)
        self.root._hocvet_theme_applied = True

    def _new_dialog(self, title, subtitle='', size=(700, 520), modal=True):
        return create_dialog(self.root, title, subtitle, size=size, modal=modal)

    def _create_section_card(self, parent, section_name: str) -> tk.Frame:
        container = tk.Frame(parent, bg=VINTAGE_BG)
        container.pack(fill=tk.BOTH if parent is getattr(self, 'details', None) else tk.X,
                       expand=parent is getattr(self, 'details', None), padx=18, pady=(4, 3))

        heading = tk.Frame(container, bg=VINTAGE_BG)
        heading.pack(fill=tk.X, pady=(0, 4))
        parts = section_name.split('  ', 1)
        if len(parts) == 2 and parts[0].isdigit():
            tk.Label(heading, text=parts[0], font=('Segoe UI', 8, 'bold'),
                     bg='#2c2219', fg='#fcfbf7', padx=7, pady=1).pack(side=tk.LEFT, padx=(2, 8))
            tk.Label(heading, text=parts[1], font=('Segoe UI Semibold', 10),
                     bg=VINTAGE_BG, fg=VINTAGE_TEXT_HEAD).pack(side=tk.LEFT)
        else:
            tk.Label(heading, text=section_name, font=('Segoe UI Semibold', 11),
                     bg=VINTAGE_BG, fg=VINTAGE_TEXT_HEAD).pack(side=tk.LEFT, padx=2)

        card = tk.Frame(
            container,
            bg=VINTAGE_CARD_BG,
            highlightbackground=VINTAGE_CARD_BORDER,
            highlightthickness=1,
            padx=16,
            pady=10,
        )
        card.pack(fill=tk.BOTH, expand=True)
        tk.Frame(container, height=2, bg='#d4cbb9').pack(fill=tk.X, padx=(2, 1))
        return card

    def _build_ui(self):
        status_wrap = tk.Frame(self.root, bg=VINTAGE_CARD_BORDER)
        status_wrap.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Frame(status_wrap, height=1, bg=VINTAGE_CARD_BORDER).pack(fill=tk.X)
        self.status_banner = tk.Label(status_wrap, text='●  SẴN SÀNG', bg='#eaf4ee', fg='#166534',
                                      font=('Segoe UI Semibold', 9), pady=7, padx=16, anchor='w', wraplength=720)
        self.status_banner.pack(fill=tk.X)
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill=tk.BOTH, expand=True, padx=10, pady=(6, 0))
        self.content = tk.Frame(self.tabs, bg=VINTAGE_BG)
        self.details = tk.Frame(self.tabs, bg=VINTAGE_BG)
        self.settings_tab = tk.Frame(self.tabs, bg=VINTAGE_BG)
        self.exit_tab = tk.Frame(self.tabs, bg=VINTAGE_BG)
        for frame, label in ((self.content, 'Chính'), (self.details, 'Chi tiết / sửa bước'),
                             (self.settings_tab, 'Cài đặt'), (self.exit_tab, 'Thoát toàn bộ')):
            self.tabs.add(frame, text=label)
        self._exit_tab_image = _create_exit_badge_icon(self.root, max(12, round(13 * self.dpi_scale)))
        self.tabs.tab(self.exit_tab, image=self._exit_tab_image, compound='left')
        self.tabs.bind('<<NotebookTabChanged>>', self._tab_changed)
        self._settings_built = False
        self._settings_bindings = []
        for name, method in (('open', 'open'), ('learn', 'learn'), ('stop', 'stop'), ('run', 'run'),
                ('save', 'save'), ('load', 'load'), ('export', 'export'), ('send', '_send_text'), ('windows', '_windows')):
            self._shortcut_commands[f'work_{name}'] = lambda m=method: getattr(self.workspace, m)()
        self._shortcut_commands['work_learn'] = lambda: self.workspace.learn(from_hotkey=True)
        self._shortcut_commands['work_run'] = lambda: self.workspace.run(from_hotkey=True)

        header = tk.Frame(self.content, bg=VINTAGE_BG, padx=18, pady=9)
        header.pack(fill=tk.X)
        brand = tk.Frame(header, bg=VINTAGE_BG)
        brand.pack(side=tk.LEFT)
        # Khung ảnh biểu tượng chú vẹt gõ phím cơ đặc trưng
        self._header_parrot_photo = None
        png_path = get_resource_path('app_icon.png')
        if os.path.exists(png_path):
            try:
                from PIL import Image, ImageTk
                icon_px = max(36, round(40 * self.dpi_scale))
                im = Image.open(png_path).convert('RGB').resize((icon_px, icon_px), Image.Resampling.LANCZOS)
                self._header_parrot_photo = ImageTk.PhotoImage(im)
                badge_frame = tk.Frame(brand, bg='#2c2219', padx=2, pady=2)
                badge_frame.pack(side=tk.LEFT, padx=(0, 10))
                tk.Label(badge_frame, image=self._header_parrot_photo, bg='#2c2219', bd=0).pack()
            except Exception:
                pass
        brand_text = tk.Frame(brand, bg=VINTAGE_BG)
        brand_text.pack(side=tk.LEFT)
        brand_top = tk.Frame(brand_text, bg=VINTAGE_BG)
        brand_top.pack(anchor='w')
        tk.Label(brand_top, text='HỌC VẸT', bg=VINTAGE_BG, fg=VINTAGE_TEXT_HEAD,
                 font=('Bahnschrift SemiCondensed', 22, 'bold')).pack(side=tk.LEFT)
        tk.Label(brand_top, text=f'v{APP_VERSION}', bg='#dff4e3', fg='#1b7a2c',
                 font=('Segoe UI Semibold', 8), padx=8, pady=2).pack(side=tk.LEFT, padx=(9, 0), pady=(4, 0))
        tk.Label(brand_text, text='Trợ lý gõ & tự động hóa thao tác HIS', bg=VINTAGE_BG, fg=VINTAGE_TEXT_MUTED,
                 font=('Segoe UI', 9)).pack(anchor='w')

        header_right = tk.Frame(header, bg=VINTAGE_BG)
        header_right.pack(side=tk.RIGHT)
        # 3 đèn LED trạng thái kiểu bàn phím cơ IBM Model M (Sẵn sàng / Học / Chạy)
        led_plate = tk.Frame(header_right, bg='#2c2219', padx=9, pady=4)
        led_plate.pack(anchor='e', pady=(0, 5))
        self._led_dots = {}
        for led_key, led_lbl in (('idle', 'SẴN SÀNG'), ('rec', 'HỌC'), ('play', 'CHẠY')):
            dot = tk.Canvas(led_plate, width=10, height=10, bg='#2c2219', highlightthickness=0)
            dot.pack(side=tk.LEFT, padx=(0, 3))
            dot.create_oval(1, 1, 9, 9, fill='#4a3e33', outline='#1b140e', tags=('bulb',))
            self._led_dots[led_key] = dot
            tk.Label(led_plate, text=led_lbl, bg='#2c2219', fg='#d6ccb8',
                     font=('Segoe UI', 7, 'bold')).pack(side=tk.LEFT, padx=(0, 9 if led_key != 'play' else 0))
        self._update_hardware_leds(MacroManager.STATE_IDLE)

        util_row = tk.Frame(header_right, bg=VINTAGE_BG)
        util_row.pack(anchor='e')
        Retro3DButton(util_row, text='? Hướng dẫn', width=96, height=31, top_color=BTN_BEIGE_TOP,
                      bot_color=BTN_BEIGE_BOT, text_color=BTN_BEIGE_TXT, command=self._cmd_help).pack(side=tk.RIGHT)
        Retro3DButton(util_row, text='▼ Thu khay', width=94, height=31, top_color=BTN_BEIGE_TOP,
                      bot_color=BTN_BEIGE_BOT, text_color=BTN_BEIGE_TXT, command=self._hide_to_tray).pack(side=tk.RIGHT, padx=(6, 6))
        Retro3DButton(util_row, text='☰ Bảng nổi', width=102, height=31, top_color=BTN_BEIGE_TOP,
                      bot_color=BTN_BEIGE_BOT, text_color=BTN_BEIGE_TXT, command=self._toggle_controls).pack(side=tk.RIGHT)
        tk.Frame(self.content, height=1, bg=VINTAGE_CARD_BORDER).pack(fill=tk.X, padx=18, pady=(0, 6))

        select = self._create_section_card(self.content, '01  KỊCH BẢN')
        choice_row = tk.Frame(select, bg=VINTAGE_CARD_BG)
        choice_row.pack(fill=tk.X)
        self.profile_choice = ttk.Combobox(choice_row, state='readonly', font=('Segoe UI Semibold', 10),
            height=8, style='Profile.TCombobox', postcommand=self._style_profile_dropdown)
        self.profile_choice.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.profile_choice.bind('<<ComboboxSelected>>', self._choose_profile)
        self.btn_delete_profile = ttk.Button(choice_row, text='Xóa', style='Danger.TButton',
            command=self._cmd_delete_active_profile)
        self.btn_delete_profile.pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(choice_row, text='+ Tạo mới', style='Info.TButton', command=self._cmd_add_profile).pack(side=tk.RIGHT)
        meta_row = tk.Frame(select, bg=VINTAGE_CARD_BG)
        meta_row.pack(fill=tk.X, pady=(8, 0))
        self.profile_summary = tk.Label(meta_row, bg=VINTAGE_CARD_BG, fg=VINTAGE_TEXT_MUTED,
            font=FONT_BODY, anchor='w', justify='left')
        self.profile_summary.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(meta_row, text='Chia sẻ', command=self._cmd_save_file).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(meta_row, text='Nhập file', command=self._cmd_load_file).pack(side=tk.RIGHT, padx=(8, 0))
        self.lbl_stats = tk.Label(meta_row, bg='#efeae0', fg=VINTAGE_TEXT_BODY, font=('Segoe UI Semibold', 8), padx=8, pady=2)
        self.lbl_stats.pack(side=tk.RIGHT)

        controls = self._create_section_card(self.content, '02  CẤU HÌNH CHẠY')
        track = tk.Frame(controls, bg=VINTAGE_CARD_BG)
        track.pack(fill=tk.X)
        tk.Label(track, text='TỐC ĐỘ PHÁT', bg=VINTAGE_CARD_BG, fg=VINTAGE_TEXT_MUTED, font=('Segoe UI', 8, 'bold')).pack(side=tk.LEFT)
        self.speed_readout = tk.Label(track, text='1.0×', font=('Bahnschrift', 16, 'bold'), fg=BTN_YELLOW_BOT, bg=VINTAGE_CARD_BG)
        self.speed_readout.pack(side=tk.RIGHT)
        self.speed_buttons = {}
        self.speed_slider = RetroSlider(controls, list(range(1, 11)), lambda value: self._set_speed(f'{value:g}x'),
            on_preview=lambda value:self.speed_readout.configure(text=f'{value:g}×'))
        self.speed_slider.pack(fill=tk.X, pady=(2, 8))
        options = tk.Frame(controls, bg='#f4f0e6', highlightbackground='#d8d0c0', highlightthickness=1, padx=12, pady=8)
        options.pack(fill=tk.X)
        tk.Label(options, text='Số lần chạy', bg='#f4f0e6', fg=VINTAGE_TEXT_HEAD, font=('Segoe UI Semibold', 9)).pack(side=tk.LEFT)
        self.entry_loop = ttk.Spinbox(options, from_=0, to=9999, textvariable=self.loop_count_var, width=6, font=('Segoe UI', 10))
        self.entry_loop.pack(side=tk.LEFT, padx=(8, 4))
        tk.Label(options, text='lần', bg='#f4f0e6', fg=VINTAGE_TEXT_BODY, font=('Segoe UI', 9)).pack(side=tk.LEFT, padx=(0, 24))
        tk.Label(options, text='Nghỉ giữa các lần', bg='#f4f0e6', fg=VINTAGE_TEXT_HEAD, font=('Segoe UI Semibold', 9)).pack(side=tk.LEFT)
        self.entry_delay = ttk.Spinbox(options, from_=0, to=3600, increment=0.5, textvariable=self.loop_delay_var, width=6, font=('Segoe UI', 10))
        self.entry_delay.pack(side=tk.LEFT, padx=(8, 4))
        tk.Label(options, text='giây', bg='#f4f0e6', fg=VINTAGE_TEXT_BODY, font=('Segoe UI', 9)).pack(side=tk.LEFT)
        tk.Label(controls, text='0 lần = chạy liên tục (tự dừng với Danh sách tự chạy)  ·  Nghỉ 0.1s để chạy lô nhanh hơn', bg=VINTAGE_CARD_BG,
                 fg=VINTAGE_TEXT_MUTED, font=FONT_BODY).pack(anchor='w', pady=(6, 0))

        action = self._create_section_card(self.content, '03  ĐIỀU KHIỂN')
        row = tk.Frame(action, bg=VINTAGE_CARD_BG)
        row.pack(fill=tk.X, pady=(2, 10))
        for column in range(3): row.columnconfigure(column, weight=1, uniform='actions')
        self.btn_rec = Retro3DButton(row, text='● HỌC · F8', width=165, height=50, command=self._cmd_start_recording)
        self.btn_play = Retro3DButton(row, text='► CHẠY · F9', width=165, height=50,
            top_color=BTN_GREEN_TOP, bot_color=BTN_GREEN_BOT, text_color=BTN_GREEN_TXT, command=self._cmd_start_playing)
        self.btn_stop = Retro3DButton(row, text='■ DỪNG HỌC', width=165, height=50,
            top_color=BTN_BLUE_TOP, bot_color=BTN_BLUE_BOT, text_color=BTN_BLUE_TXT, command=self._cmd_stop_recording)
        for column, button in enumerate((self.btn_rec, self.btn_play, self.btn_stop)):
            button.grid(row=0, column=column, sticky='ew', padx=4)
        def arrange(event):
            narrow = event.width < round(500*self.dpi_scale)
            for column, button in enumerate((self.btn_rec, self.btn_play, self.btn_stop)):
                button.grid(row=column if narrow else 0, column=0 if narrow else column,
                            columnspan=3 if narrow else 1, sticky='ew', padx=4, pady=3)
        row.bind('<Configure>', arrange)
        self.btn_stop.configure_state('disabled')
        panic_bar = tk.Frame(action, bg='#fbeee9', highlightbackground='#e6bfb4', highlightthickness=1, padx=10, pady=7)
        panic_bar.pack(fill=tk.X, padx=4, pady=(0, 2))
        self.btn_panic = Retro3DButton(panic_bar, text='■ DỪNG KHẨN CẤP · ESC', width=216, height=34,
            top_color=BTN_RED_TOP, bot_color=BTN_RED_BOT, text_color=BTN_RED_TXT, command=self._cmd_emergency_stop)
        self.btn_panic.pack(side=tk.LEFT)
        self.workflow_hint = tk.StringVar()
        tk.Label(panic_bar, textvariable=self.workflow_hint, bg='#fbeee9',
                 fg='#7a241c', font=FONT_BODY, wraplength=350, justify='left').pack(side=tk.LEFT, padx=(12, 4))

        detail_card = self._create_section_card(self.details, 'LUỒNG THAO TÁC')
        tools = tk.Frame(detail_card, bg=VINTAGE_CARD_BG)
        tools.pack(fill=tk.X, pady=(0, 6))
        self.btn_list_next = ttk.Button(tools, text='+ Danh sách tự chạy', style='Info.TButton',
                                        command=lambda: self._cmd_add_condition('list_next'))
        self.btn_wait_window = ttk.Button(tools, text='+ Chờ cửa sổ', style='TButton',
                                          command=lambda: self._cmd_add_condition('wait_window'))
        self.btn_wait_image = ttk.Button(tools, text='+ Chờ ảnh / nút', style='TButton',
                                         command=lambda: self._cmd_add_condition('wait_image'))
        self.btn_wait_image.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(tools, text='Sửa bước', style='TButton', command=self._cmd_edit_selected_step).pack(side=tk.LEFT, padx=(0, 6))
        self.btn_extensions_drawer = ttk.Button(tools, text='+ Tiện ích mở rộng', style='TButton',
                                                command=self._toggle_extensions_drawer)
        self.btn_extensions_drawer.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(tools, text='Xóa bước', style='Danger.TButton', command=self._cmd_delete_selected_action).pack(side=tk.RIGHT)
        self._sync_list_next_extension()

        self.extensions_window = None
        self._extensions_open = False

        self.flow_canvas = tk.Canvas(detail_card, height=42, bg='#f4f0e6', highlightbackground='#d8d0c0', highlightthickness=1)
        self.flow_canvas.pack(fill=tk.X, pady=(0, 6))
        self.flow_canvas.bind('<Configure>', lambda e: self._draw_flow_strip())

        self._preview_backdrop_pil = None
        self._screen_preview_images = []
        self._sim_timer = None
        self._sim_running = False
        self._sim_path = []
        preview_box = tk.Frame(detail_card, bg='#f4f0e6', highlightbackground='#d8d0c0', highlightthickness=1, padx=8, pady=6)
        preview_box.pack(fill=tk.X, pady=(0, 6))
        self.screen_preview = tk.Canvas(preview_box, height=196, bg='#e7e0d2', highlightthickness=0)
        self.screen_preview.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.screen_preview.bind('<Configure>', lambda e: self._draw_screen_preview())
        preview_side = tk.Frame(preview_box, bg='#f4f0e6', width=188)
        preview_side.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        preview_side.pack_propagate(False)
        side_head = tk.Frame(preview_side, bg='#f4f0e6')
        side_head.pack(fill=tk.X)
        tk.Label(side_head, text='MÔ PHỎNG MÀN HÌNH', bg='#f4f0e6', fg=VINTAGE_TEXT_HEAD,
                 font=('Segoe UI', 8, 'bold'), anchor='w').pack(side=tk.LEFT)
        self.screen_res_badge = tk.Label(side_head, text='', bg='#e6dfd1', fg='#5b4d3e',
                                         font=('Segoe UI', 7, 'bold'), padx=5, pady=1)
        self.screen_res_badge.pack(side=tk.RIGHT)
        self.screen_preview_info = tk.Label(
            preview_side, bg='#f4f0e6', fg=VINTAGE_TEXT_BODY, font=('Segoe UI', 8),
            anchor='nw', justify='left', wraplength=180,
            text='● Bấm chuột  ·  ☰ Danh sách\n◉ Chờ ảnh  ·  Bấm điểm để chọn bước.',
        )
        self.screen_preview_info.pack(fill=tk.BOTH, expand=True, pady=(5, 4))
        self.btn_sim_play = ttk.Button(preview_side, text='▶ Xem thử đường đi', style='Info.TButton',
                                       command=self._toggle_screen_simulation)
        self.btn_sim_play.pack(fill=tk.X, pady=(0, 4))
        btn_row = tk.Frame(preview_side, bg='#f4f0e6')
        btn_row.pack(fill=tk.X, side=tk.BOTTOM)
        ttk.Button(btn_row, text='📷 Chụp nền', command=self._cmd_capture_screen_backdrop).pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_clear_backdrop = ttk.Button(btn_row, text='×', width=3, command=self._cmd_clear_screen_backdrop)

        self.detail_hint = tk.Label(
            detail_card, bg='#e7f4fa', fg='#145573', font=('Segoe UI', 9),
            anchor='w', justify='left', padx=10, pady=4, wraplength=640,
            highlightbackground='#b5dced', highlightthickness=1,
            text='Bấm vào sơ đồ, điểm trên mô phỏng màn hình hoặc dòng bên dưới để chọn · Bấm đúp để sửa.',
        )
        self.detail_hint.pack(fill=tk.X, pady=(0, 6))
        self.detail_hint.bind('<Configure>', lambda e: self.detail_hint.configure(wraplength=max(200, e.width - 22)))

        self.tree = ttk.Treeview(detail_card, columns=('stt', 'delay', 'type', 'detail'), show='headings',
                                 selectmode='browse', height=6, style='RetroHardware.Treeview')
        self.tree.tag_configure('even', background='#fcfbf7', foreground='#261e16')
        self.tree.tag_configure('odd', background='#f5f1e7', foreground='#261e16')
        self.tree.tag_configure('release_row', background='#fcfbf7', foreground='#9c9183')
        self.tree.tag_configure('list_row', background='#e6f4fa', foreground='#146185')
        self.tree.tag_configure('cond_row', background='#fef3e7', foreground='#b34d10')
        self.tree.tag_configure('his_row', background='#e8f7eb', foreground='#1b7a2c')
        for name, label, width in (('stt', '#', 42), ('delay', 'Chờ', 64), ('type', 'Thao tác', 162), ('detail', 'Chi tiết', 320)):
            self.tree.heading(name, text=label)
            self.tree.column(name, width=width, minwidth=40, stretch=name=='detail')
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind('<Double-1>', lambda event: self._cmd_edit_selected_step())
        self.tree.bind('<<TreeviewSelect>>', lambda event: self._update_detail_hint())
        self.tree.bind('<MouseWheel>', lambda event: (self._change_preview(-1 if event.delta > 0 else 1), 'break')[1])

        bottom_bar = tk.Frame(self.details, bg=VINTAGE_BG, padx=20, pady=8)
        bottom_bar.pack(fill=tk.X)
        for label, command in (('↑ Lên', lambda: self._cmd_move_action(-1)),
                               ('↓ Xuống', lambda: self._cmd_move_action(1)),
                               ('Xóa hết', self._cmd_clear_actions)):
            ttk.Button(bottom_bar, text=label, command=command).pack(side=tk.LEFT, padx=(0, 6))
        self.next_page = ttk.Button(bottom_bar, text='Sau →', command=lambda: self._change_preview(1))
        self.next_page.pack(side=tk.RIGHT)
        self.preview_label = tk.Label(bottom_bar, bg=VINTAGE_BG, fg=VINTAGE_TEXT_MUTED, font=('Segoe UI Semibold', 9))
        self.preview_label.pack(side=tk.RIGHT, padx=10)
        self.prev_page = ttk.Button(bottom_bar, text='← Trước', command=lambda: self._change_preview(-1))
        self.prev_page.pack(side=tk.RIGHT)
        self._refresh_profile_deck()

    def _toggle_details(self):
        self.tabs.select(self.details)
        self._refresh_action_tree()

    def _tab_changed(self, event=None):
        selected = self.tabs.select()
        if selected==str(self.exit_tab):
            self._exit_app()
            return
        editing = selected == str(self.settings_tab)
        if editing and (self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy):
            self.tabs.select(self.content)
            return
        if editing and not self._settings_built:
            self._build_settings_tab()
        if self.manager.state == MacroManager.STATE_IDLE:
            self.manager.shortcuts_suspended = editing
            if editing:
                self.manager.stop_global_hotkeys()
            else:
                self.manager.reload_global_hotkeys()
        if self._workspace is not None:
            self._workspace.set_visible(False)
        if selected == str(self.details):
            self._refresh_action_tree()
            if self._extensions is not None:
                self._extensions.refresh()
        else:
            self._stop_screen_simulation()
        if self.his_panel:self.his_panel.sync_state()

    def _change_preview(self, direction):
        self._preview_start = max(0, self._preview_start + direction*12)
        self._refresh_action_tree()

    # ==========================================
    # THÔNG BÁO ỨNG DỤNG
    # ==========================================
    def notify_app(self, title: str, message: str, progress=None):
        self.record_notice.show(title, message, duration=None if progress is not None else 4000, progress=progress)

    # ==========================================
    # QUẢN LÝ KHAY HỆ THỐNG (SYSTEM TRAY)
    # ==========================================
    def _setup_system_tray(self):
        """Khởi tạo icon khay hệ thống Windows."""
        if self._closing:
            return
        import pystray
        icon_img = create_tray_icon_image()

        def _action_open(icon, item):
            self._post(self._show_from_tray)
        def _action_controls(icon,item):
            self._post(self._toggle_controls)

        def _action_panic(icon, item):
            if self.manager.script_activation=='mouse': self._post(self._cmd_emergency_stop)

        def _action_exit(icon, item):
            self._post(self._exit_app)

        tray_menu = pystray.Menu(
            pystray.MenuItem("📌 Mở giao diện chính", _action_open, default=True),
            pystray.MenuItem('Bảng điều khiển · Mở / ẩn',_action_controls),
            pystray.MenuItem("🛑 Dừng công việc", _action_panic, enabled=lambda item:self.manager.script_activation=='mouse'),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("❌ Thoát ứng dụng", _action_exit),
        )

        self.tray_icon = pystray.Icon(
            "HocVet",
            icon_img,
            f"{APP_NAME} v{APP_VERSION} - Nhật Nam (@UIBreaker)",
            tray_menu,
        )

        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _hide_to_tray(self):
        """Ẩn cửa sổ xuống khay hệ thống."""
        if self._closing:return
        self.root.withdraw()
        if self.his_window:self.his_window.withdraw()
        if getattr(self, 'extensions_window', None) and self.extensions_window.winfo_exists():
            self.extensions_window.withdraw()
            self._extensions_open = False
        if self._workspace is not None:
            self._workspace.set_visible(False)
        self._pin_controls()

    def _pin_controls(self):
        self.record_notice.pin(self.manager.profiles, self._run_from_panel, self._cmd_emergency_stop,
            self._show_from_tray, self.manager.script_activation, on_repeat=self._set_panel_repeat,
            on_speed=self._set_panel_speed,
            size=self.manager.panel_size, on_resize=self._save_panel_size)
        self.record_notice.set_busy(self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None)
        self.record_notice.on_geometry=self._sync_overlay_geometry
        self._sync_overlay_geometry()

    def _toggle_controls(self):
        if self._closing:return
        notice=self.record_notice
        if notice.pinned and notice.window and notice.window.winfo_ismapped() and not notice.hidden:
            self._hide_controls()
        else:
            notice.hidden=False;self._pin_controls()

    def _hide_controls(self):
        self.record_notice.hide();self._sync_overlay_geometry()

    def _sync_overlay_geometry(self):
        route=self.overlay_input;notice=self.record_notice
        if not route.active:return
        win=notice.window
        if not win or not win.winfo_ismapped():
            route.bounds=route.stop_bounds=route.close_bounds=route.drag_bounds=(0,0,0,0);return
        win.update_idletasks()
        def bounds(widget):
            return (widget.winfo_rootx(),widget.winfo_rooty(),widget.winfo_rootx()+widget.winfo_width(),widget.winfo_rooty()+widget.winfo_height())
        route.bounds=bounds(win);route.stop_bounds=bounds(notice.stop_button)
        route.close_bounds=bounds(notice.hide_button);route.drag_bounds=bounds(notice.title)
        route.on_hide=lambda:self._post(self._hide_controls)
        route.on_drag_start=lambda x,y:self._post(notice.start_drag_at,x,y)
        route.on_drag_move=self._queue_panel_drag
        route.on_drag_end=lambda:self._post(notice.end_drag)

    def _queue_panel_drag(self,x,y):
        if not self._closing:self._pending_panel_drag=(x,y)

    def _toggle_extensions_drawer(self, force_open=None):
        want = (not self._extensions_open) if force_open is None else bool(force_open)
        if want:
            ext = self.extensions
            ext.refresh()
            win = self.extensions_window
            if win and win.winfo_exists():
                if self.root.state() == 'normal':
                    win.transient(self.root)
                win.update_idletasks()
                rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
                rw, rh = max(1, self.root.winfo_width()), max(1, self.root.winfo_height())
                ww, wh = max(620, win.winfo_width()), max(420, win.winfo_height())
                x = max(20, min(self.root.winfo_screenwidth() - ww - 20, rx + (rw - ww) // 2))
                y = max(20, min(self.root.winfo_screenheight() - wh - 40, ry + (rh - wh) // 2))
                win.geometry(f'+{x}+{y}')
                win.deiconify()
                win.lift()
                win.focus_set()
            self._extensions_open = True
        else:
            win = getattr(self, 'extensions_window', None)
            if win and win.winfo_exists():
                win.withdraw()
            self._extensions_open = False

    def _sync_list_next_extension(self):
        if not hasattr(self, 'btn_list_next'):
            return
        if self.manager.list_next_installed:
            if not self.btn_list_next.winfo_manager():
                self.btn_list_next.pack(side=tk.LEFT, padx=(0, 6), before=self.btn_wait_image)
        else:
            self.btn_list_next.pack_forget()
        if hasattr(self, 'btn_wait_window'):
            if self.manager.wait_window_installed:
                if not self.btn_wait_window.winfo_manager():
                    self.btn_wait_window.pack(side=tk.LEFT, padx=(0, 6), before=self.btn_wait_image)
            else:
                self.btn_wait_window.pack_forget()

    def _set_wait_window_installed(self, installed: bool):
        if self._closing:
            return False
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None:
            self.notify_app('Hãy dừng công việc trước', 'Không cài / gỡ tiện ích khi đang học hoặc chạy.')
            return False
        previous = self.manager.wait_window_installed
        self.manager.wait_window_installed = bool(installed)
        try:
            self.manager.save_library()
        except OSError as error:
            self.manager.wait_window_installed = previous
            self.notify_app('Chưa lưu được cài đặt tiện ích', str(error))
            return False
        self._sync_list_next_extension()
        if self._extensions is not None:
            self._extensions.refresh()
        self.notify_app(
            'Đã thêm Chờ cửa sổ' if installed else 'Đã gỡ Chờ cửa sổ',
            'Nút "+ Chờ cửa sổ" đã hiện trong tab Chi tiết / sửa bước.' if installed
            else 'Đã ẩn nút khỏi Luồng thao tác. Các kịch bản đã lưu vẫn giữ nguyên.',
        )
        return True

    def _set_list_next_installed(self, installed: bool):
        if self._closing:
            return False
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None:
            self.notify_app('Hãy dừng công việc trước', 'Không cài / gỡ tiện ích khi đang học hoặc chạy.')
            return False
        previous = self.manager.list_next_installed
        self.manager.list_next_installed = bool(installed)
        try:
            self.manager.save_library()
        except OSError as error:
            self.manager.list_next_installed = previous
            self.notify_app('Chưa lưu được cài đặt tiện ích', str(error))
            return False
        self._sync_list_next_extension()
        if self._extensions is not None:
            self._extensions.refresh()
        self.notify_app(
            'Đã bật Danh sách tự chạy' if installed else 'Đã gỡ Danh sách tự chạy',
            'Nút "+ Danh sách tự chạy" đã hiện trong tab Chi tiết / sửa bước.' if installed
            else 'Đã ẩn nút khỏi Luồng thao tác. Các kịch bản đã lưu vẫn giữ nguyên.',
        )
        return True

    def _set_his_installed(self,installed):
        if self._closing:return
        if self.manager.state!=MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None:
            self.notify_app('Hãy dừng công việc trước','Không cài / gỡ tiện ích khi đang học hoặc chạy.');return
        if self.his_panel:self.his_panel.commit_editor()
        try:self.his.update(installed=installed)
        except (OSError,ValueError) as error:
            self.notify_app('Chưa đổi được tiện ích',str(error));return
        self._sync_his_window()
        if self._extensions is not None:
            self._extensions.refresh()
        self.notify_app('Đã cài đặt tiện ích' if installed else 'Đã gỡ tiện ích',
            'Hỗ trợ ĐK KCB HIS đã sẵn sàng. Mở môi trường thao tác để bắt đầu.' if installed else 'Đã tắt công cụ và đóng môi trường. Dữ liệu bảng được giữ để cài lại.')
        return True

    def _sync_his_window(self):
        if self.his.installed and self.his_panel is None:
            from extensions_ui import HisPanel
            win=self.his_window=tk.Toplevel(self.root);win.withdraw()
            win.title('Học Vẹt · Môi trường thao tác HIS');win.geometry('1000x780');win.minsize(760,660)
            win.configure(bg=VINTAGE_BG);win.protocol('WM_DELETE_WINDOW',self._hide_his_environment)
            self.his_panel=HisPanel(win,self)
        elif not self.his.installed and self.his_panel:
            self.his_panel.end_drag();self.his_window.destroy()
            self.his_panel=self.his_window=None

    def _hide_his_environment(self):
        if not self.his_window:return
        self.his_panel.commit_editor();self.his_window.withdraw()
        if self.manager.state==MacroManager.STATE_RECORDING:self._pin_controls()

    def _show_his_environment(self):
        if self._closing:return
        if not self.his.installed or not self.his_panel:
            self.notify_app('Chưa cài tiện ích','Cài Hỗ trợ ĐK KCB HIS ở mục Tính năng mở rộng.');return
        if self.manager.state not in (MacroManager.STATE_IDLE,MacroManager.STATE_RECORDING) or self.manager.external_busy or self._pending_play is not None:return
        self.his_window.deiconify();self.his_window.lift();self.his_window.focus_force()
        self.his_panel.sync_state();self.his_panel.refresh()

    def _set_panel_repeat(self, profile_id, value=None):
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None: return
        profile = next((p for p in self.manager.profiles if p.id==profile_id),None)
        if not profile: return
        if value is None:
            value = simpledialog.askstring('Số lần lặp', f'{profile.name}\nNhập số lần lặp; 0 = liên tục.',
                initialvalue=str(profile.loop_count),parent=self.record_notice.window or self.root)
        if value is None: return
        try:
            count = int(str(value).strip())
            if count < 0: raise ValueError()
        except ValueError:
            self.notify_app('Số lần lặp không hợp lệ','Nhập số nguyên từ 0 trở lên; 0 = liên tục.')
            return
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None: return
        previous = profile.loop_count
        profile.loop_count = count
        try:
            self.manager.save_library()
        except OSError as error:
            profile.loop_count = previous
            self.notify_app('Chưa lưu được số lần lặp',str(error))
            return
        self._refresh_profile_deck()
        self.notify_app('Đã lưu số lần lặp', f'{profile.name} · {"Liên tục" if count==0 else str(count)+" lần"}')

    def _set_panel_speed(self, profile_id, value=None):
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None: return
        profile = next((p for p in self.manager.profiles if p.id==profile_id), None)
        if not profile: return
        if value is None:
            value = simpledialog.askfloat('Tốc độ', f'{profile.name}\nNhập tốc độ từ 1.0 đến 10.0×.',
                initialvalue=profile.speed, minvalue=1.0, maxvalue=10.0,
                parent=self.record_notice.window or self.root)
        if value is None: return
        try:
            speed = float(value)
            if not (1.0 <= speed <= 10.0): raise ValueError()
        except ValueError:
            self.notify_app('Tốc độ không hợp lệ', 'Nhập một số từ 1.0 đến 10.0.')
            return
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None: return
        previous = profile.speed
        profile.speed = round(speed, 2)
        try:
            self.manager.save_library()
        except OSError as error:
            profile.speed = previous
            self.notify_app('Chưa lưu được tốc độ', str(error))
            return
        self._refresh_profile_deck()
        self.notify_app('Đã lưu tốc độ', f'{profile.name} · {profile.speed:g}×')

    def _save_panel_size(self, width, height):
        previous = self.manager.panel_size
        self.manager.panel_size = [width,height]
        try:
            self.manager.save_library()
        except OSError as error:
            self.manager.panel_size = previous
            self.notify_app('Chưa lưu được kích thước bảng',str(error))

    def _show_from_tray(self):
        """Khôi phục cửa sổ từ khay hệ thống."""
        if self._closing:return
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None:
            self.notify_app('Công việc đang chạy', 'Bấm Dừng trước khi mở giao diện chính.')
            return
        self.record_notice.close(force=True)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        if self._workspace is not None:
            self._workspace.set_visible(False)

    def _on_window_close(self):
        """Khi người dùng bấm nút [X] ở góc cửa sổ."""
        if self.manager.minimize_to_tray_on_close:
            self._hide_to_tray()
        else:
            self._exit_app()

    def _exit_app(self):
        """Thoát hoàn toàn ứng dụng."""
        if self._closing:return
        if self._extensions is not None:
            self._extensions.cancel_installation()
        if self.his_panel:self.his_panel.commit_editor()
        self._closing = True
        self.date_paste.close()
        self.manager.stop_global_hotkeys()
        self._exit_error=''
        self._exit_workspace_recording=bool(self._workspace is not None and self._workspace.engine and self._workspace.engine.recording is True)
        try:self.manager.stop_playing()
        except OSError as error:self._exit_error=str(error)
        self.record_notice.close(force=True)
        self.overlay_input.close()
        if self._pending_play:
            self.root.after_cancel(self._pending_play)
            self._pending_play = None
        if self._workspace is not None:
            self._workspace.close()
        if self.countdown_timer:
            self.root.after_cancel(self.countdown_timer)
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.status_banner.configure(text='●  Đang lưu và thoát toàn bộ ứng dụng…')
        self._finish_exit()

    def _finish_exit(self):
        engine = self._workspace.engine if self._workspace is not None else None
        if self.manager.player.is_playing or engine and engine.thread.is_alive():
            self.root.after(50,self._finish_exit)
        else:
            if self._exit_workspace_recording and self._workspace is not None:
                self._exit_workspace_recording=False
                try:self._workspace.save_on_exit()
                except (OSError,ValueError) as error:self._exit_error=str(error)
            if self._exit_error:
                error,self._exit_error=self._exit_error,''
                self.root.deiconify();self.root.lift()
                messagebox.showerror('Đã dừng nhưng chưa lưu được',error,parent=self.root)
            self.root.after(0,self.root.destroy)

    # ==========================================
    # CÀI ĐẶT TỔ HỢP PHÍM (HOTKEY SETTINGS)
    # ==========================================
    def _install_shortcuts(self):
        for sequence, binding in getattr(self, '_settings_bindings', []):
            self.root.unbind(sequence, binding)
        self._settings_bindings = []
        for sequence, binding in self._shortcut_bindings:
            self.root.unbind(sequence, binding)
        self._shortcut_bindings.clear()
        if self.manager.script_activation == 'mouse': return
        for name, callback in getattr(self, '_settings_commands', {}).items():
            key = self.manager.button_hotkeys.get(name, '')
            if key:
                def invoke_settings(event, command=callback):
                    if self.tabs.select() == str(self.settings_tab):
                        command()
                        return 'break'
                sequence = tk_sequence(key)
                self._settings_bindings.append((sequence, self.root.bind(sequence, invoke_settings, add='+')))
        for name, text in self.manager.button_hotkeys.items():
            if text and self.manager.button_hotkey_scopes.get(name) == 'app':
                sequence = tk_sequence(text)
                def invoke(event, action=name, hotkey=text):
                    if event.widget.winfo_toplevel() != self.root or self.tabs.select() == str(self.settings_tab):
                        return
                    # Phím chữ đơn không cướp ký tự đang nhập trong ô văn bản.
                    if '+' not in hotkey and len(hotkey) == 1 and isinstance(event.widget, (tk.Entry, tk.Text, ttk.Entry, ttk.Spinbox)):
                        return
                    self._dispatch_shortcut(action)
                    return 'break'
                sequences = [sequence]
                key = sequence[:-1].rsplit('-', 1)[-1].lstrip('<')
                if len(key) == 1 and key.isalpha():
                    sequences.append(sequence[:-2] + key.swapcase() + '>')
                for variant in sequences:
                    binding = self.root.bind(variant, invoke, add='+')
                    self._shortcut_bindings.append((variant, binding))

    def _dispatch_shortcut(self, name):
        if self._pending_play is not None: return
        if self.his_panel and self.his_panel.editor:return
        if self.manager.script_activation == 'mouse':
            return
        if name == 'stop_record' and self.manager.external_busy:
            self.workspace.stop(); return
        if self.manager.external_busy and name not in ('show', 'hide', 'help', 'work_stop'): return
        if name == 'stop_record' and self.manager.state in (MacroManager.STATE_RECORDING, MacroManager.STATE_COUNTDOWN):
            self._cmd_stop_recording(from_hotkey=True)
            return
        if self.root.grab_current() is not None or any(win.winfo_exists() for win in self._shortcut_dialogs):
            return
        if self.manager.state != MacroManager.STATE_IDLE and not (
                name == 'stop_record' and self.manager.state in (MacroManager.STATE_RECORDING, MacroManager.STATE_COUNTDOWN)):
            return
        command = self._shortcut_commands.get(name)
        if command:
            command()

    def _edit_active_profile(self):
        profile = self.manager.get_active_profile()
        if profile:
            self._cmd_quick_edit_profile(profile.id)

    def _register_shortcut_dialog(self, win, commands):
        self._shortcut_dialogs[win] = commands
        if self.manager.state == MacroManager.STATE_IDLE:
            self.manager.shortcuts_suspended = True
            self.manager.stop_global_hotkeys()
        for name, callback in commands.items():
            text = self.manager.button_hotkeys.get(name, '') if self.manager.script_activation=='hotkey' else ''
            if text:
                def invoke(event, command=callback):
                    command()
                    return 'break'
                win.bind(tk_sequence(text), invoke)
        def close(event):
            if event.widget is win:
                self._shortcut_dialogs.pop(win, None)
                if not self._shortcut_dialogs and not self._closing:
                    self.manager.shortcuts_suspended = False
                    self.manager.reload_global_hotkeys()
        win.bind('<Destroy>', close, add='+')

    def _cmd_open_settings(self):
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy:return
        self.tabs.select(self.settings_tab)
        self._tab_changed()

    def _show_settings_page(self,page):
        self._settings_page=max(0,min((len(self._settings_widgets)-1)//6,page))
        for index,row in enumerate(self._settings_widgets):
            for widget in row:
                if self._settings_page*6 <= index < (self._settings_page+1)*6:widget.grid(row=index%6+1)
                else:widget.grid_remove()
        self._settings_page_label.configure(text=f'Trang {self._settings_page+1}/{(len(self._settings_widgets)+5)//6}')

    def _build_settings_tab(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        self._settings_built = True
        win = self.settings_tab
        win.body = ttk.Frame(win, padding=12)
        win.body.pack(fill=tk.BOTH, expand=True)
        win.footer = ttk.Frame(win, padding=12)
        win.footer.pack(fill=tk.X)
        panel = win.body
        ttk.Label(panel, text='Cài đặt phím tắt', font=('Bahnschrift',17)).pack(anchor='w',pady=(0,8))
        ttk.Label(panel, text='Gõ tên phím (F6, Ctrl+Shift+K) hoặc bấm Ghi phím rồi nhấn tổ hợp.', wraplength=650).pack(anchor='w')
        ttk.Label(panel, text='Ở chế độ phím, các lệnh hoạt động theo phạm vi đã chọn. Chế độ chuột tắt phím kích hoạt nhưng phím Dừng khẩn cấp (mặc định ESC) vẫn luôn hoạt động.', wraplength=650).pack(anchor='w', pady=(4, 8))
        rows = ttk.Frame(panel)
        rows.pack(fill=tk.BOTH, expand=True)
        self._settings_widgets = []
        variables = {name: tk.StringVar(value=value) for name, value in self.manager.shortcut_values().items()}
        scopes = {name: tk.StringVar(value='Toàn cục' if value == 'global' else 'Trong ứng dụng')
                  for name, value in self.manager.button_hotkey_scopes.items()}
        self.shortcut_entries = {}
        entries = self.shortcut_entries
        capture_hint = ttk.Label(panel, text='Phím đang lưu chỉ được đổi sau khi bấm Lưu cài đặt.')
        capture_hint.pack(anchor='w', pady=6)
        armed = [None]
        def capture(entry, variable):
            if armed[0]:
                armed[0].unbind('<KeyPress>')
            armed[0] = entry
            capture_hint.configure(text='Đang ghi phím: bấm một phím chính, có thể giữ Ctrl / Alt / Shift / Win.')
            entry.focus_set()
            def pressed(event):
                modifiers = {'Control_L', 'Control_R', 'Shift_L', 'Shift_R', 'Alt_L', 'Alt_R', 'Meta_L', 'Meta_R', 'Super_L', 'Super_R'}
                if event.keysym in modifiers:
                    return 'break'
                names = {'Return': 'Enter', 'KP_Enter': 'Enter', 'Escape': 'ESC', 'Prior': 'Page_Up',
                         'Next': 'Page_Down', 'BackSpace': 'Backspace', 'space': 'Space',
                         'comma': ',', 'period': '.', 'minus': '-', 'slash': '/', 'backslash': chr(92)}
                key = names.get(event.keysym, event.keysym)
                parts = []
                if event.state & 4: parts.append('Ctrl')
                if event.state & (8 | 0x20000): parts.append('Alt')
                if event.state & 1: parts.append('Shift')
                if event.state & 0x40: parts.append('Win')
                parts.append(key.upper() if len(key) == 1 else key)
                text = '+'.join(parts)
                try:
                    parse_hotkey(text)
                    variable.set(text)
                    capture_hint.configure(text=f'Đã chọn {text}. Bấm Lưu cài đặt để áp dụng.')
                    entry.unbind('<KeyPress>')
                    armed[0] = None
                except ValueError:
                    capture_hint.configure(text='Không nhận diện được phím này. Bạn có thể gõ tên phím trực tiếp.')
                return 'break'
            entry.bind('<KeyPress>', pressed)
        for column, heading in enumerate(('Thao tác', 'Phạm vi', 'Phím / tổ hợp', '')):
            ttk.Label(rows, text=heading, font=('Segoe UI', 9, 'bold')).grid(row=0, column=column, sticky='w', pady=6)
        for index, (name, (label, default, scope)) in enumerate(SHORTCUT_ACTIONS.items(), start=1):
            ttk.Label(rows, text=label, wraplength=300).grid(row=index, column=0, sticky='w', pady=5)
            if name in scopes and name != 'stop_record':
                ttk.Combobox(rows, textvariable=scopes[name], values=('Trong ứng dụng', 'Toàn cục'),
                             state='readonly', width=15).grid(row=index, column=1, padx=8)
            else:
                ttk.Label(rows, text='Hộp thoại' if scope == 'dialog' else 'Toàn cục').grid(row=index, column=1, padx=8)
            entry = ttk.Entry(rows, textvariable=variables[name], width=20)
            entry.grid(row=index, column=2, padx=4, sticky='ew')
            entries[name] = entry
            ttk.Button(rows, text='Ghi phím', width=9, command=lambda e=entry, v=variables[name]: capture(e, v)).grid(row=index, column=3, padx=4)
            self._settings_widgets.append(rows.grid_slaves(row=index))
        rows.columnconfigure(0, weight=1)
        navigation = ttk.Frame(panel)
        navigation.pack(fill=tk.X, pady=6)
        ttk.Button(navigation,text='← Trang trước',command=lambda:self._show_settings_page(self._settings_page-1)).pack(side=tk.LEFT)
        self._settings_page_label=ttk.Label(navigation)
        self._settings_page_label.pack(side=tk.LEFT,padx=12)
        ttk.Button(navigation,text='Trang sau →',command=lambda:self._show_settings_page(self._settings_page+1)).pack(side=tk.RIGHT)
        self._show_settings_page(0)
        tray_var = tk.BooleanVar(value=self.manager.minimize_to_tray_on_close)
        ttk.Checkbutton(panel, text='Thu nhỏ xuống khay khi bấm đóng [X]', variable=tray_var).pack(anchor='w')
        toggles = ttk.Frame(panel)
        toggles.pack(fill='x', pady=(4, 0))
        anim_var = tk.BooleanVar(value=self.manager.animations_enabled)
        ttk.Checkbutton(toggles, text='Hiệu ứng nảy phím cơ', variable=anim_var).pack(side='left', padx=(0, 18))
        sound_var = tk.BooleanVar(value=self.manager.sounds_enabled)
        ttk.Checkbutton(toggles, text='Âm thanh phím cơ & tiếng vẹt', variable=sound_var).pack(side='left')
        pause_mouse_var = tk.BooleanVar(value=self.manager.pause_on_mouse_move)
        ttk.Checkbutton(panel, text='Tự tạm dừng khi di chuyển chuột (để yên để tiếp tục)', variable=pause_mouse_var).pack(anchor='w', pady=(4, 0))
        activation = self.activation_var = tk.StringVar(value=self.manager.script_activation)
        modes = ttk.Frame(panel)
        modes.pack(fill='x', pady=(6, 0))
        ttk.Label(modes, text='Kích hoạt kịch bản:').pack(side='left', padx=(0,8))
        ttk.Radiobutton(modes, text='Bấm chuột ở bảng nổi', value='mouse', variable=activation).pack(side='left')
        ttk.Radiobutton(modes, text='Dùng phím đã gán', value='hotkey', variable=activation).pack(side='left', padx=8)
        ttk.Label(panel, text='Dùng chuột: tắt phím kích hoạt, vẫn giữ phím Dừng khẩn cấp (ESC). Dùng phím: khóa nút Học / Chạy / Dừng bằng chuột.',
            wraplength=650).pack(anchor='w', pady=(4,0))
        def save():
            values = {name: value.get().strip() for name, value in variables.items()}
            previous = (self.manager.hotkey_record_str, self.manager.hotkey_panic_str,
                        dict(self.manager.button_hotkeys), dict(self.manager.button_hotkey_scopes),
                        self.manager.minimize_to_tray_on_close, self.manager.script_activation,
                        self.manager.animations_enabled, self.manager.sounds_enabled,
                        self.manager.pause_on_mouse_move)
            try:
                if self.manager.state != MacroManager.STATE_IDLE:
                    raise ValueError('Hãy dừng ghi / chạy trước khi lưu cài đặt.')
                for name, text in values.items():
                    if text and (SHORTCUT_ACTIONS[name][2] == 'dialog' or
                            name in scopes and scopes[name].get() == 'Trong ứng dụng'):
                        sequence = tk_sequence(text)
                        try:
                            binding = win.bind(sequence, lambda event: None, add='+')
                            win.unbind(sequence, binding)
                        except tk.TclError as error:
                            raise ValueError(f'{SHORTCUT_ACTIONS[name][0]}: phím này chưa được hỗ trợ trong cửa sổ ứng dụng.') from error
                self.manager.apply_shortcuts(values, {name: 'global' if value.get() == 'Toàn cục' else 'app' for name, value in scopes.items()})
                self.manager.minimize_to_tray_on_close = tray_var.get()
                self.manager.animations_enabled = anim_var.get()
                self.manager.sounds_enabled = sound_var.get()
                self.manager.pause_on_mouse_move = pause_mouse_var.get()
                self.manager.player.pause_on_mouse_move = self.manager.pause_on_mouse_move
                Retro3DButton.animations_enabled = self.manager.animations_enabled
                RetroSlider.animations_enabled = self.manager.animations_enabled
                import sound_fx
                sound_fx.set_enabled(self.manager.sounds_enabled)
                if activation.get() not in ('mouse', 'hotkey'):
                    raise ValueError('Chọn cách kích hoạt kịch bản hợp lệ.')
                self.manager.script_activation = activation.get()
                self.manager.save_library()
            except (ValueError, OSError) as error:
                (self.manager.hotkey_record_str, self.manager.hotkey_panic_str,
                 self.manager.button_hotkeys, self.manager.button_hotkey_scopes,
                 self.manager.minimize_to_tray_on_close, self.manager.script_activation,
                 self.manager.animations_enabled, self.manager.sounds_enabled,
                 self.manager.pause_on_mouse_move) = previous
                self.manager.player.pause_on_mouse_move = self.manager.pause_on_mouse_move
                Retro3DButton.animations_enabled = self.manager.animations_enabled
                RetroSlider.animations_enabled = self.manager.animations_enabled
                import sound_fx
                sound_fx.set_enabled(self.manager.sounds_enabled)
                messagebox.showerror('Không thể lưu phím tắt', str(error), parent=win)
                return
            self._install_shortcuts()
            self.btn_rec.set_text(f'● HỌC · {self.manager.hotkey_record_str}')
            self.btn_panic.set_text(f'■ DỪNG KHẨN CẤP · {self.manager.hotkey_panic_str}')
            self.tabs.select(self.content)
            self._tab_changed()
            self._load_active_profile_ui()
            self._handle_state_ui(self.manager.state)
            self.notify_app('Đã lưu cài đặt', 'Phím tắt của các nút đã được áp dụng.')
        buttons = win.footer
        def reset():
            for name, (_, default, _) in SHORTCUT_ACTIONS.items():
                variables[name].set(default)
            for name, value in scopes.items():
                value.set('Toàn cục' if name in ('show', 'stop_record') else 'Trong ứng dụng')
            anim_var.set(True)
            sound_var.set(True)
            pause_mouse_var.set(True)
        ttk.Button(buttons, text='Khôi phục phím mặc định', command=reset).pack(side=tk.LEFT)
        ttk.Button(buttons, text='Lưu cài đặt', style='Primary.TButton', command=save).pack(side=tk.RIGHT)
        ttk.Button(buttons, text='Hủy', command=lambda:self.tabs.select(self.content)).pack(side=tk.RIGHT, padx=8)
        self._settings_commands = {'dialog_save':save,'dialog_cancel':lambda:self.tabs.select(self.content),
                'toggle_tray':lambda:tray_var.set(not tray_var.get()),'restore_shortcuts':reset}
        self._install_shortcuts()

    # ==========================================
    # QUẢN LÝ BỘ THẺ KỊCH BẢN (SCRIPT DECK)
    # ==========================================
    def _refresh_profile_deck(self):
        active = self.manager.get_active_profile()
        self.record_notice.update_profiles(self.manager.profiles)
        self.profile_choice.configure(values=[f'{p.name}   |   Phím: {p.hotkey or "chưa gán"}' for p in self.manager.profiles])
        if active:
            self.profile_choice.current(self.manager.profiles.index(active))
        self._load_active_profile_ui()

    def _style_profile_dropdown(self):
        popdown = self.root.tk.call('ttk::combobox::PopdownWindow', self.profile_choice)
        self.root.tk.call(f'{popdown}.f.l', 'configure', '-font', ('Segoe UI', 11),
            '-background', '#fffdf8', '-foreground', VINTAGE_TEXT_HEAD,
            '-selectbackground', BTN_BLUE_TOP, '-selectforeground', BTN_BLUE_TXT,
            '-activestyle', 'none', '-borderwidth', 0)

    def _choose_profile(self, event=None):
        index = self.profile_choice.current()
        if 0 <= index < len(self.manager.profiles):
            self._select_profile(self.manager.profiles[index].id)

    def _select_profile(self, profile_id: str):
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy:
            self._refresh_profile_deck()
            return
        self.manager.set_active_profile(profile_id)
        self._refresh_profile_deck()

    def _load_active_profile_ui(self):
        """Nạp dữ liệu của profile đang chọn lên bảng."""
        active = self.manager.get_active_profile()
        if not active:
            return
        if active.id != self._preview_profile:
            self._preview_start = 0
            self._preview_profile = active.id
        self.btn_play.set_text(f"► CHẠY · {active.hotkey or 'nút chạy'}")
        self.btn_rec.set_text(f"● HỌC · {self.manager.hotkey_record_str}")
        self.btn_stop.set_text(f"■ DỪNG · {self.manager.button_hotkeys.get('stop_record') or self.manager.hotkey_record_str}")
        self.btn_panic.set_text(f'■ DỪNG KHẨN CẤP · {self.manager.hotkey_panic_str}')
        self.workflow_hint.set(f'{self.manager.hotkey_record_str} → đợi 3s → thao tác → [{self.manager.button_hotkeys.get("stop_record") or self.manager.hotkey_record_str}] lưu · [{self.manager.hotkey_panic_str}] dừng khẩn cấp')
        if self.manager.script_activation == 'mouse':
            self.btn_play.set_text('► CHẠY · THU VÀO KHAY')
            self.btn_rec.set_text('● HỌC THAO TÁC')
            self.btn_stop.set_text('■ DỪNG HỌC')
            self.btn_panic.set_text(f'■ DỪNG KHẨN CẤP · {self.manager.hotkey_panic_str}')
            self.workflow_hint.set(f'Bấm Học → đợi 3s → thao tác → bấm Dừng hoặc nhấn [{self.manager.hotkey_panic_str}] dừng ngay')
        active.speed=max(1.,min(10.,active.speed))
        self.speed_var.set(f"{active.speed:g}x")
        self.speed_slider.set(active.speed)
        self.speed_readout.configure(text=f"{active.speed:g}×")
        self.loop_count_var.set(str(active.loop_count))
        self.loop_delay_var.set(str(active.loop_delay))
        self._refresh_action_tree()
        if self.manager.state == MacroManager.STATE_IDLE:
            self._set_hud(self._idle_status(), '#28522b')

    def _idle_status(self):
        active = self.manager.get_active_profile()
        if self.manager.script_activation == 'mouse':
            return f'SẴN SÀNG · {active.name if active else "Chọn kịch bản"} · Chế độ chuột · Nhấn [{self.manager.hotkey_panic_str}] dừng khẩn cấp'
        name = active.name if active else 'Chọn kịch bản'
        stop = self.manager.button_hotkeys.get('stop_record') or self.manager.hotkey_record_str
        return f'SẴN SÀNG · {name} · HỌC [{self.manager.hotkey_record_str}] · DỪNG [{stop}] · KHẨN CẤP [{self.manager.hotkey_panic_str}]'

    def _cmd_add_profile(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        """Thêm kịch bản mới."""
        name = simpledialog.askstring("TẠO KỊCH BẢN MỚI", "Nhập tên kịch bản mới:", parent=self.root)
        if not name or not name.strip():
            return
        hotkey = simpledialog.askstring("GÁN PHÍM TẮT", f"Nhập tổ hợp phím kích hoạt cho '{name}' (VD: F9, F10, Ctrl+F1):", initialvalue="F10", parent=self.root)
        if hotkey is None:
            return

        new_profile = ScriptProfile(
            name=name.strip(),
            hotkey=hotkey.strip().upper(),
            actions=[],
            speed=1.0,
            loop_count=1,
            loop_delay=1.0,
        )
        try:
            validate_shortcuts(self.manager.shortcut_values(), self.manager.profiles + [new_profile], self.manager.button_hotkey_scopes)
        except ValueError as error:
            messagebox.showerror('Không thể gán phím', str(error), parent=self.root)
            return
        self.manager.profiles.append(new_profile)
        self.manager.set_active_profile(new_profile.id)
        self.manager.save_library()
        self.manager.reload_global_hotkeys()
        self._refresh_profile_deck()
        self.notify_app("Đã tạo kịch bản mới", f"Kịch bản '{name}' đã gán phím tắt [{hotkey.strip().upper()}].")

    def _cmd_quick_edit_profile(self, profile_id: str):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        for p in self.manager.profiles:
            if p.id == profile_id:
                new_name = simpledialog.askstring("ĐỔI TÊN KỊCH BẢN", "Tên kịch bản:", initialvalue=p.name, parent=self.root)
                if new_name is None:
                    return
                new_name = new_name.strip() if new_name.strip() else p.name
                new_hk = simpledialog.askstring("ĐỔI PHÍM TẮT", f"Phím tắt cho '{new_name}' (để trống để bỏ gán):", initialvalue=p.hotkey, parent=self.root)
                new_hk = p.hotkey if new_hk is None else new_hk.strip().upper()
                candidate = ScriptProfile(name=new_name, hotkey=new_hk)
                try:
                    validate_shortcuts(self.manager.shortcut_values(),
                        [candidate if item is p else item for item in self.manager.profiles], self.manager.button_hotkey_scopes)
                except ValueError as error:
                    messagebox.showerror('Không thể gán phím', str(error), parent=self.root)
                    return
                p.name, p.hotkey = new_name, new_hk

                self.manager.save_library()
                self.manager.reload_global_hotkeys()
                self._refresh_profile_deck()
                break

    def _cmd_delete_active_profile(self):
        """Xóa kịch bản hiện đang được chọn từ thanh điều khiển Deck."""
        active = self.manager.get_active_profile()
        if active:
            self._cmd_delete_profile(active.id)

    def _cmd_delete_profile(self, profile_id: str):
        """Xóa kịch bản sau khi xác nhận, khi ứng dụng đang rảnh."""
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy:
            self.notify_app('Chưa thể xóa kịch bản', 'Dừng học / chạy trước khi xóa kịch bản.')
            return
        if len(self.manager.profiles) <= 1:
            messagebox.showwarning(
                "Không thể xóa",
                "Không thể xóa kịch bản duy nhất còn lại!\nThư viện cần có ít nhất 1 kịch bản để hoạt động.",
                parent=self.root,
            )
            return

        target = next((p for p in self.manager.profiles if p.id == profile_id), None)
        if not target:
            return

        confirm = messagebox.askyesno(
            "Xác nhận xóa kịch bản",
            f"Bạn có chắc chắn muốn xóa kịch bản:\n\n"
            f"• Tên: '{target.name}'\n"
            f"• Phím tắt: [{target.hotkey}]\n"
            f"• Số bước: {len(target.actions)} thao tác\n\n"
            f"Thao tác này sẽ xóa vĩnh viễn kịch bản khỏi thư viện!",
            parent=self.root,
        )
        if not confirm:
            return

        deleted_name = target.name
        try:
            deleted = self.manager.delete_profile(profile_id)
        except OSError as error:
            messagebox.showerror('Không thể xóa kịch bản', f'Chưa lưu được thư viện. Kịch bản được giữ nguyên.\n{error}', parent=self.root)
            return
        if deleted:
            self._refresh_profile_deck()
            self.notify_app(
                "🗑️ Đã xóa kịch bản",
                f"Đã xóa kịch bản '{deleted_name}' khỏi thư viện.",
            )

    # ==========================================
    # SAO CHÉP & DÁN KỊCH BẢN QUA CLIPBOARD (GỬI QUA MÁY KHÁC)
    # ==========================================
    def _cmd_copy_script(self):
        """Sao chép mã kịch bản vào Clipboard để gửi qua máy tính khác."""
        active = self.manager.get_active_profile()
        if not active or not active.actions:
            messagebox.showwarning("Cảnh báo", "Kịch bản hiện tại chưa có thao tác nào để sao chép!")
            return

        exported_str = MacroStorage.export_profile_to_string(active)

        self.root.clipboard_clear()
        self.root.clipboard_append(exported_str)

        self.notify_app(
            "📋 Đã sao chép kịch bản",
            f"Đã copy mã kịch bản '{active.name}' ({len(active.actions)} bước). Bạn có thể dán (Paste) gửi qua Zalo / email sang máy khác!"
        )
        messagebox.showinfo(
            "Đã sao chép thành công",
            f"Đã sao chép toàn bộ kịch bản '{active.name}' vào bộ nhớ tạm!\n\n"
            f"Bạn có thể dán (Ctrl+V) gửi nội dung này qua Zalo, Messenger hoặc email sang máy tính khác.\n"
            f"Ở máy tính kia, chỉ cần mở Học Vẹt và bấm nút '📥 DÁN KỊCH BẢN' là chạy được ngay!"
        )

    def _cmd_paste_script(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        """Nhập kịch bản từ Clipboard được sao chép từ máy tính khác."""
        try:
            clipboard_text = self.root.clipboard_get()
        except Exception:
            messagebox.showwarning("Lỗi", "Bộ nhớ tạm (Clipboard) đang trống!")
            return

        imported_profile = MacroStorage.import_profile_from_string(clipboard_text)
        if not imported_profile:
            messagebox.showerror(
                "Lỗi định dạng",
                "Nội dung trong bộ nhớ tạm không phải là mã kịch bản của Học Vẹt!\n\n"
                "Hãy sao chép lại mã kịch bản bằng nút '📋 SAO CHÉP MÃ' từ máy gốc."
            )
            return

        # Hỏi xác nhận thêm kịch bản
        msg = f"Tìm thấy kịch bản: '{imported_profile.name}'\n" \
              f"- Số thao tác: {len(imported_profile.actions)} bước\n" \
              f"- Phím tắt đề xuất: [{imported_profile.hotkey}]\n\n" \
              f"Bạn có muốn thêm kịch bản này vào thư viện của máy tính này không?"

        if messagebox.askyesno("Xác nhận nhập kịch bản", msg):
            self._accept_import(imported_profile)

    # ==========================================
    # LOGIC ĐIỀU KHIỂN & CẬP NHẬT TRẠNG THÁI
    # ==========================================
    def _set_speed(self, spd_text: str):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        self.speed_var.set(spd_text)
        self.speed_slider.set(self._parse_speed())
        self.speed_readout.configure(text=f'{self._parse_speed():g}×')
        active = self.manager.get_active_profile()
        if active:
            active.speed = self._parse_speed()
            self.manager.save_library()

        for k, btn in self.speed_buttons.items():
            is_active = (k == spd_text)
            btn.top_color = BTN_RED_TOP if is_active else BTN_BEIGE_TOP
            btn.bot_color = BTN_RED_BOT if is_active else BTN_BEIGE_BOT
            btn.text_color = BTN_RED_TXT if is_active else BTN_BEIGE_TXT
            btn._draw()

    def _parse_speed(self) -> float:
        raw = self.speed_var.get()
        try:
            return float(raw.replace("x", "").strip())
        except Exception:
            return 1.0

    def _parse_loop_count(self) -> int:
        try:
            return max(0, int(self.loop_count_var.get().strip()))
        except Exception:
            return 1

    def _parse_loop_delay(self) -> float:
        try:
            return max(0.0, float(self.loop_delay_var.get().strip()))
        except Exception:
            return 1.0

    def _toggle_recording(self):
        if self.manager.external_busy:
            self.notify_app('Công việc riêng đang chạy', 'Dừng công việc trước khi học màn hình.'); return
        if self.manager.state in (MacroManager.STATE_RECORDING, MacroManager.STATE_COUNTDOWN):
            self._cmd_stop_recording(from_hotkey=True)
        elif self.manager.state == MacroManager.STATE_IDLE and not self._shortcut_dialogs:
            self._cmd_start_recording(force_countdown=True, from_hotkey=True)

    def _cmd_start_recording(self, force_countdown=False, from_hotkey=False):
        if self._closing:return
        if self.date_paste.busy:return
        if self._extensions is not None and self._extensions.busy:return
        if (self.manager.script_activation == 'hotkey') != from_hotkey: return
        if self.his_panel and self.his_panel.editor:return
        if self._pending_play is not None: return
        if self.manager.external_busy: return
        if self.manager.state != MacroManager.STATE_IDLE or self.countdown_timer:
            return
        self.record_notice.hidden=False
        if self.manager.script_activation == 'mouse':
            if self.his_window and self.his_window.winfo_ismapped():self._pin_controls()
            else:self._hide_to_tray()
        if force_countdown or self.countdown_var.get():
            self.manager._set_state(MacroManager.STATE_COUNTDOWN)
            self._start_countdown(3)
        else:
            self._do_start_record()

    def _start_countdown(self, seconds_left):
        self.countdown_timer = None
        if self._closing or self.manager.state != MacroManager.STATE_COUNTDOWN:
            return
        if seconds_left > 0:
            if self.his_panel:self.his_panel.show_countdown(seconds_left)
            self._set_hud(f'Bắt đầu học sau {seconds_left} giây · nhấn phím dừng để hủy', BTN_RED_BOT)
            self.record_notice.show('Sắp bắt đầu học thao tác', 'Chuyển sang phần mềm cần thao tác. Bấm Dừng để hủy.' if self.manager.script_activation == 'mouse'
                else 'Chuyển sang phần mềm cần thao tác. Phím dừng có thể hủy đếm ngược.', number=seconds_left)
            self.countdown_timer = self.root.after(1000, lambda: self._start_countdown(seconds_left-1))
        else:
            self._do_start_record()

    def _do_start_record(self):
        if self.manager.state not in (MacroManager.STATE_IDLE, MacroManager.STATE_COUNTDOWN):
            return
        self.record_notice.end_drag()
        self._recorded_count = self._rendered_record_count = 0
        if self.his_panel:self.his_panel.reset_progress()
        self._clear_tree()
        self.lbl_stats.configure(text='Đang học · 0 thao tác')
        self.manager.start_recording(record_movement=not self.ignore_movement_var.get())
        active = self.manager.get_active_profile()
        stop = self.manager.button_hotkeys.get('stop_record') or self.manager.hotkey_record_str
        name = active.name if active else 'Kịch bản'
        instruction = 'Bấm Dừng ở bảng nổi để lưu.' if self.manager.script_activation == 'mouse' else f'Nhấn [{stop}] để dừng và lưu.'
        self.record_notice.show('ĐANG HỌC THAO TÁC', f'{name} · {instruction}', duration=3500)
        if self.his_window and self.his_window.winfo_ismapped():self.his_panel.sync_state()

    def _cancel_countdown(self):
        if self.countdown_timer:
            self.root.after_cancel(self.countdown_timer)
            self.countdown_timer = None
        if self.manager.state == MacroManager.STATE_COUNTDOWN:
            self.manager._set_state(MacroManager.STATE_IDLE)
            self.record_notice.show('Đã hủy đếm ngược', 'Chưa ghi hoặc thay đổi kịch bản nào.', duration=2500)
            return True
        return False

    def _cmd_stop_recording(self, from_hotkey=False):
        if (self.manager.script_activation == 'hotkey') != from_hotkey: return
        if self._cancel_countdown():
            return
        if self.manager.state != MacroManager.STATE_RECORDING:
            return
        self.manager.stop_recording()

    def _record_saved(self, profile, count):
        name = profile.name if profile else 'Kịch bản'
        self._refresh_profile_deck()
        self.record_notice.show('ĐÃ DỪNG & LƯU THÀNH CÔNG', f'{name} · {count:,} thao tác. Nút / phím dừng không được ghi.', duration=4500)

    def _cmd_start_playing(self, from_hotkey=False):
        if self._closing:return
        if self.date_paste.busy:return
        if self._extensions is not None and self._extensions.busy:return
        if (self.manager.script_activation == 'hotkey') != from_hotkey: return
        if self._shortcut_dialogs: return
        if self.his_panel and self.his_panel.editor:return
        if self._pending_play is not None: return
        if self.manager.external_busy:
            self.notify_app('Công việc riêng đang chạy', 'Không chạy đồng thời chuột màn hình.'); return
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active or not active.actions:
            messagebox.showwarning("Chưa có thao tác", f"Nhấn [{self.manager.hotkey_record_str}] để học hoặc nhập file kịch bản.")
            return
        active.speed = self._parse_speed()
        active.loop_count = self._parse_loop_count()
        active.loop_delay = self._parse_loop_delay()
        try:self.his.prepare(active.actions,active.loop_count)
        except ValueError as error:
            self.notify_app('Chưa thể chạy kịch bản HIS',str(error));return
        self._hide_to_tray()
        self.record_notice.set_busy(True)
        self.notify_app('Đang chuẩn bị chạy', f'{active.name} · Đã thu vào khay.', progress=0)
        def start():
            self._pending_play = None
            if self._closing or self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy: return
            win = self.record_notice.window
            stop = self.record_notice.stop_button
            win.update_idletasks()
            bounds = (win.winfo_rootx(),win.winfo_rooty(),win.winfo_rootx()+win.winfo_width(),win.winfo_rooty()+win.winfo_height())
            stop_bounds = (stop.winfo_rootx(),stop.winfo_rooty(),stop.winfo_rootx()+stop.winfo_width(),stop.winfo_rooty()+stop.winfo_height())
            try:
                self.overlay_input.activate(self.record_notice.hwnd, bounds, stop_bounds,
                    lambda:self._post(self._cmd_emergency_stop), self.manager.script_activation=='mouse')
            except Exception as error:
                self.notify_app('Chưa thể chạy', str(error))
                return
            self.manager.start_playing_profile(active)
            self._sync_overlay_geometry()
            instruction = f'Bấm Dừng hoặc nhấn [{self.manager.hotkey_panic_str}] để dừng khẩn cấp.' if self.manager.script_activation=='mouse' else f'Nhấn [{self.manager.hotkey_panic_str}] để dừng.'
            self.notify_app('Đang chạy kịch bản', f'{active.name} · {instruction}', progress=0)
        self._pending_play = self.root.after(200, start)

    def _run_from_panel(self, profile_id, from_hotkey=False):
        if self._closing:return
        if (self.manager.script_activation == 'hotkey') != from_hotkey: return
        if self._shortcut_dialogs: return
        if self.manager.state != MacroManager.STATE_IDLE or self.manager.external_busy or self._pending_play is not None: return
        profile = next((p for p in self.manager.profiles if p.id == profile_id), None)
        if not profile or not profile.enabled or not profile.actions: return
        self._select_profile(profile.id)
        self._cmd_start_playing(from_hotkey=from_hotkey)

    def _cmd_emergency_stop(self, from_hotkey=False):
        was_active = (
            self._pending_play is not None
            or self.countdown_timer is not None
            or self.manager.state != MacroManager.STATE_IDLE
            or self.manager.external_busy
            or self.manager.player.is_running()
        )
        if from_hotkey and not was_active:
            return
        if self._pending_play is not None:
            self.root.after_cancel(self._pending_play)
            self._pending_play = None
        if self._workspace is not None:
            self._workspace.stop()
        if self._cancel_countdown():
            return
        if self.manager.state == MacroManager.STATE_RECORDING:
            self._cmd_stop_recording(from_hotkey=self.manager.script_activation=='hotkey')
            return
        was_playing = self.manager.state == MacroManager.STATE_PLAYING or self.manager.player.is_running()
        self.manager.stop_playing()
        if not was_playing:
            self.notify_app('Đã dừng thao tác', 'Mọi thao tác tự động đã được dừng.')

    def _set_hud(self, text: str, fg: str):
        self.status_banner.configure(text=f'●  {text}', fg=fg)
        self.root.title(f"Học Vẹt — {text[:90]}")

    def _on_manager_state_changed(self, new_state: str):
        self.date_paste.clear()
        if self.date_paste.busy:self.date_paste.cancel.set()
        self._post(self._handle_state_ui, new_state)

    def _on_profile_triggered(self, profile: ScriptProfile):
        """Được gọi khi người dùng bấm phím tắt của một kịch bản từ bất kỳ đâu."""
        self._post(self._run_from_panel, profile.id, True)

    def _update_hardware_leds(self, state: str):
        if not hasattr(self, '_led_dots'):
            return
        colors = {
            'idle': '#3ddc5b' if state == MacroManager.STATE_IDLE else '#4a3e33',
            'rec': '#ff9347' if state in (MacroManager.STATE_RECORDING, MacroManager.STATE_COUNTDOWN) else '#4a3e33',
            'play': '#38bdf8' if state == MacroManager.STATE_PLAYING else '#4a3e33',
        }
        for key, color in colors.items():
            dot = self._led_dots.get(key)
            if dot and dot.winfo_exists():
                dot.itemconfigure('bulb', fill=color)

    def _handle_state_ui(self, state: str):
        self._update_hardware_leds(state)
        if self.his_panel and state==MacroManager.STATE_PLAYING:self.his_panel.reset_progress()
        if self.his_panel:self.his_panel.sync_state()
        idle = state == MacroManager.STATE_IDLE and not self.manager.external_busy
        self.profile_choice.configure(state='readonly' if idle else 'disabled')
        self.btn_delete_profile.configure(state='normal' if idle else 'disabled')
        active = self.manager.get_active_profile()
        p_name = active.name if active else "Mặc định"
        p_hk = active.hotkey if active else "F9"

        self.status_banner.configure(bg={MacroManager.STATE_IDLE: '#ecfdf5',
                                         MacroManager.STATE_RECORDING: '#fef2f2',
                                         MacroManager.STATE_PLAYING: '#eff6ff',
                                         MacroManager.STATE_COUNTDOWN: '#fffbeb'}[state])
        if state == MacroManager.STATE_IDLE:
            self._set_hud(
                self._idle_status(),
                fg='#166534',
            )
            self.btn_rec.configure_state("normal")
            self.btn_stop.configure_state("disabled")
            self.btn_play.configure_state("normal")

        elif state == MacroManager.STATE_COUNTDOWN:
            self.btn_rec.configure_state('disabled')
            self.btn_play.configure_state('disabled')
            self.btn_stop.configure_state('normal')
        elif state == MacroManager.STATE_RECORDING:
            self._set_hud(
                f'ĐANG HỌC · {p_name} · Bấm Dừng hoặc nhấn [{self.manager.hotkey_panic_str}] để dừng và lưu' if self.manager.script_activation=='mouse' else
                f"ĐANG HỌC · {p_name} · Nhấn [{self.manager.button_hotkeys.get('stop_record') or self.manager.hotkey_record_str}] để dừng và lưu",
                fg=BTN_RED_BOT,
            )
            self.btn_rec.configure_state("disabled")
            self.btn_stop.configure_state("normal")
            self.btn_play.configure_state("disabled")

        elif state == MacroManager.STATE_PLAYING:
            self._set_hud(
                f"ĐANG CHẠY '{p_name}' · NHẤN [{self.manager.hotkey_panic_str}] ĐỂ DỪNG KHẨN CẤP",
                fg='#1f4d66',
            )
            self.btn_rec.configure_state("disabled")
            self.btn_stop.configure_state("disabled")
            self.btn_play.configure_state("disabled")
        if self.manager.script_activation == 'hotkey':
            for button in (self.btn_rec,self.btn_play,self.btn_stop,self.btn_panic):
                button.configure_state('disabled')
        if self._workspace is not None:
            self._workspace.set_activation_mode(self.manager.script_activation)

    def _on_action_recorded(self, action: MacroAction, count: int):
        self._recorded_count = count

    def _on_player_step(self, step: int, total: int, cur_loop: int, total_loops: int):
        self._pending_progress = (step, total, cur_loop, total_loops)

    def _on_player_pause_changed(self, paused: bool, step: int, total: int, cur_loop: int, total_loops: int):
        if self.manager.state != MacroManager.STATE_PLAYING:
            return
        if paused:
            self._pending_progress = None
            active = self.manager.get_active_profile()
            p_name = active.name if active else ""
            loop_str = f"VÒNG {cur_loop}/{total_loops}" if total_loops > 0 else f"VÒNG {cur_loop} (VÔ HẠN)"
            self.status_banner.configure(bg='#fffbeb')
            self._set_hud(
                f"TẠM DỪNG '{p_name}' · {loop_str} · BƯỚC {step:02d}/{total:02d} · ĐỂ YÊN CHUỘT ĐỂ TIẾP TỤC",
                fg=BTN_YELLOW_TXT,
            )
            done = max(0, step - 1)
            percent = ((cur_loop - 1) * total + done) / max(1, total * total_loops) * 100 if total_loops else done / max(1, total) * 100
            self.notify_app(
                '⏸ Tạm dừng (đang dùng chuột)',
                f'{p_name} · Dừng tại Bước {step}/{total} · Vòng {cur_loop} · Để yên chuột để tiếp tục.',
                progress=percent,
            )
        else:
            self.status_banner.configure(bg='#eff6ff')
            self._draw_player_step(step, total, cur_loop, total_loops)
            self._last_progress_draw = time.monotonic()

    def _his_field_copied(self,environment_id,field_id,row):
        if self.his_panel:self.his_panel.mark_copied(environment_id,field_id,row)

    def _draw_player_step(self, step, total, cur_loop, total_loops):
        active = self.manager.get_active_profile()
        p_name = active.name if active else ""
        loop_str = f"VÒNG {cur_loop}/{total_loops}" if total_loops > 0 else f"VÒNG {cur_loop} (VÔ HẠN)"
        txt = f"CHẠY '{p_name}' · {loop_str} · BƯỚC {step:02d}/{total:02d} · NHẤN [{self.manager.hotkey_panic_str}] ĐỂ DỪNG"
        self._set_hud(txt, fg='#1f4d66')
        percent = ((cur_loop-1)*total+step)/max(1, total*total_loops)*100 if total_loops else step/max(1,total)*100
        base=self.manager.player.data_start_row
        row_info=f' · STT {base+cur_loop-1}' if base else ''
        if self.his_panel and base and self.his_panel.latest_row==base+cur_loop-1:
            row_info=f' · {self.his_panel.latest_copy}'
        self.notify_app('Đang chạy kịch bản', f'{p_name}{row_info} · Bước {step}/{total} · Vòng {cur_loop}', progress=percent)

    def _on_player_finished(self, success: bool, aborted: bool):
        self._pending_progress = None
        if self.his_panel:self.his_panel.finish_progress(success and not aborted)
        active = self.manager.get_active_profile()
        p_name = active.name if active else ""
        if self.manager.player.last_error:
            error = self.manager.player.last_error
            self.root.after(0, lambda: self._set_hud(f'LỖI: {error}', BTN_RED_BOT))
            if self.record_notice.pinned:
                self.notify_app('Kịch bản đã dừng', error)
            else:
                self.root.after(0, lambda: messagebox.showerror('Kịch bản đã dừng', error, parent=self.root))
            return
        if aborted:
            msg = f"ĐÃ DỪNG KHẨN CẤP '{p_name}' THEO LỆNH ({self.manager.hotkey_panic_str})"
            self.root.after(0, lambda: self._set_hud(f"⚠️ {msg}", fg=BTN_YELLOW_TXT))
            self.notify_app("🛑 Đã dừng khẩn cấp", f"Kịch bản '{p_name}' đã dừng theo lệnh người dùng.")
        else:
            msg = f"HOÀN TẤT KỊCH BẢN '{p_name}' THÀNH CÔNG!"
            self.root.after(0, lambda: self._set_hud(f"⭐ {msg}", fg='#28522b'))
            # THÔNG BÁO WINDOWS KHI HOÀN TẤT CHẠY
            self.notify_app("Đã hoàn tất kịch bản", f"{p_name} · Chọn kịch bản tiếp theo bên dưới.", progress=100)

    # ==========================================
    # QUẢN LÝ BẢNG KỊCH BẢN (TREEVIEW)
    # ==========================================
    @staticmethod
    def _pretty_key_name(raw_key: str) -> str:
        mapping = {
            'Key.enter': 'Enter', 'Key.tab': 'Tab', 'Key.esc': 'Esc', 'Key.space': 'Space',
            'Key.backspace': 'Backspace', 'Key.delete': 'Delete',
            'Key.ctrl_l': 'Ctrl', 'Key.ctrl_r': 'Ctrl', 'Key.alt_l': 'Alt', 'Key.alt_r': 'Alt',
            'Key.shift': 'Shift', 'Key.shift_l': 'Shift', 'Key.shift_r': 'Shift',
            'Key.up': '↑', 'Key.down': '↓', 'Key.left': '←', 'Key.right': '→',
        }
        return mapping.get(raw_key, raw_key[4:].upper() if raw_key.startswith('Key.') else raw_key)

    @staticmethod
    def _click_pair_indices(actions, idx):
        if not (0 <= idx < len(actions)):
            return ()
        act = actions[idx]
        if act.action_type != 'mouse_click':
            return (idx,)
        if act.pressed and idx + 1 < len(actions):
            nxt = actions[idx + 1]
            if (nxt.action_type == 'mouse_click' and nxt.pressed is False and nxt.button == act.button
                    and nxt.x is not None and act.x is not None
                    and abs(nxt.x - act.x) <= 6 and abs(nxt.y - act.y) <= 6):
                return (idx, idx + 1)
        if act.pressed is False and idx - 1 >= 0:
            prv = actions[idx - 1]
            if (prv.action_type == 'mouse_click' and prv.pressed is True and prv.button == act.button
                    and prv.x is not None and act.x is not None
                    and abs(prv.x - act.x) <= 6 and abs(prv.y - act.y) <= 6):
                return (idx - 1, idx)
        return (idx,)

    @classmethod
    def _clicks_inside_region(cls, actions, x, y, width, height):
        """Tìm các cụm bấm chuột cố định nằm bên trong vùng danh sách (tránh bấm quay lại dòng 1)."""
        if any(v is None for v in (x, y, width, height)):
            return []
        found = []
        seen = set()
        for idx, act in enumerate(actions):
            if idx in seen or act.action_type != 'mouse_click' or act.x is None or act.y is None:
                continue
            if x <= act.x <= x + width and y <= act.y <= y + height:
                pair = cls._click_pair_indices(actions, idx)
                seen.update(pair)
                found.append(pair)
        return found

    def _format_action_display(self, action: MacroAction):
        act_type = action.action_type
        timeout_hint = {'stop_ok': 'Dừng gọn', 'skip_loop': 'Bỏ qua vòng'}.get(action.on_timeout, 'Báo lỗi')
        if act_type == "mouse_click":
            btn = {'left': 'trái', 'right': 'phải', 'middle': 'giữa'}.get((action.button or 'left').lower(), action.button or 'trái')
            t_name = f"{'● Bấm' if action.pressed else '○ Nhả'} chuột {btn}"
            detail = f"Vị trí ({action.x}, {action.y})"
        elif act_type == "mouse_move":
            t_name = "→ Di chuột"
            detail = f"Tới ({action.x}, {action.y})"
        elif act_type == "mouse_scroll":
            t_name = "↕ Cuộn chuột"
            direction = 'xuống' if (action.dy or 0) < 0 else 'lên'
            detail = f"Cuộn {direction} ({abs(action.dy or 0)} nấc) tại ({action.x}, {action.y})"
        elif act_type == 'wait_window':
            t_name = '▣ Chờ cửa sổ'
            detail = f'"{action.window_title}" · Tối đa {action.timeout:g}s · Hết hạn: {timeout_hint}'
        elif act_type == 'wait_image':
            t_name = '◉ Chờ ảnh / nút'
            detail = f'Khớp ảnh ({action.x}, {action.y}) · Tối đa {action.timeout:g}s · Không khớp: {timeout_hint}'
        elif act_type == 'list_next':
            t_name = '☰ Danh sách tự chạy'
            approx = max(1, int(action.height // action.row_height)) if action.height and action.row_height else 1
            clicks = action.click_count if action.click_count in (1, 2, 3) else (1 if action.double_click is False else 2)
            click_mode = {1: 'Bấm 1×', 2: 'Nhấp đúp 2×', 3: 'Kích hoạt + đúp 3×'}[clicks]
            scroll_tag = {'keys': ' · Cuộn phím ↓', 'scrollbar': ' · Bấm nút ▼'}.get(action.scroll_mode, '')
            detail = f'Dòng 1 → hết (~{approx} dòng/khung) · {action.row_height:g}px · {click_mode}{scroll_tag}'
        elif act_type in ('copy_field', 'paste_date'):
            t_name = '▤ Dán ngày → 3 ô HIS' if act_type == 'paste_date' else '▤ Lấy dữ liệu HIS'
            detail = f'{action.data_label or action.data_field} · STT {action.data_row} + tự tăng mỗi vòng'
        elif act_type == "key_press":
            t_name = "⌨ Nhấn phím"
            detail = f"Phím [{self._pretty_key_name(action.key or '')}]"
        elif act_type == "key_release":
            t_name = "⌨ Nhả phím"
            detail = f"Phím [{self._pretty_key_name(action.key or '')}]"
        else:
            t_name = act_type.upper()
            detail = str(action.to_dict())

        delay_str = f"{action.delay:.3f}s"
        return t_name, detail, delay_str

    def _row_tag(self, action: MacroAction, index: int) -> str:
        if action.action_type == 'list_next':
            return 'list_row'
        if action.action_type in ('wait_image', 'wait_window'):
            return 'cond_row'
        if action.action_type in ('copy_field', 'paste_date'):
            return 'his_row'
        if (action.action_type == 'mouse_click' and action.pressed is False) or action.action_type == 'key_release':
            return 'release_row'
        return 'odd' if index % 2 else 'even'

    def _draw_flow_strip(self):
        if not hasattr(self, 'flow_canvas') or not self.flow_canvas.winfo_exists():
            return
        canvas = self.flow_canvas
        canvas.delete('all')
        active = self.manager.get_active_profile()
        if not active or not active.actions:
            canvas.create_text(14, 22, anchor='w', fill=VINTAGE_TEXT_MUTED, font=('Segoe UI', 9),
                               text='Sơ đồ trực quan các bước sẽ hiện tại đây sau khi bạn học thao tác.')
            return
        # Gộp cặp Bấm+Nhả thành 1 thẻ trực quan trên sơ đồ luồng
        items = []
        skip = set()
        for idx, act in enumerate(active.actions):
            if idx in skip:
                continue
            if act.action_type == 'mouse_click':
                pair = self._click_pair_indices(active.actions, idx)
                skip.update(pair)
                if act.pressed is False and len(pair) == 1:
                    continue
                items.append((idx, f'● Bấm ({act.x},{act.y})', '#fcfbf7', '#bfb6a4', '#2b2219'))
            elif act.action_type == 'list_next':
                items.append((idx, '☰ Danh sách tự chạy', '#e6f4fa', '#1e88b5', '#146185'))
            elif act.action_type == 'wait_image':
                tag = ' · Bỏ qua' if act.on_timeout == 'skip_loop' else ' · Dừng gọn' if act.on_timeout == 'stop_ok' else ''
                items.append((idx, f'◉ Chờ ảnh{tag}', '#fef3e7', '#f27d32', '#b34d10'))
            elif act.action_type == 'wait_window':
                items.append((idx, f'▣ Chờ {act.window_title[:12]}', '#fef3e7', '#f27d32', '#b34d10'))
            elif act.action_type == 'key_press':
                items.append((idx, f'⌨ {self._pretty_key_name(act.key or "")}', '#fcfbf7', '#bfb6a4', '#2b2219'))
            elif act.action_type in ('copy_field', 'paste_date'):
                items.append((idx, f'▤ {act.data_label or "HIS"}', '#e8f7eb', '#2fb344', '#1b7a2c'))
            elif act.action_type == 'mouse_scroll':
                items.append((idx, '↕ Cuộn', '#fcfbf7', '#bfb6a4', '#2b2219'))
        max_w = max(500, canvas.winfo_width() or 680)
        x = 10
        for step_no, (orig_idx, label, bg, border, fg) in enumerate(items, start=1):
            text = f'{step_no}. {label}'
            pill_w = min(195, max(82, len(text) * 7 + 16))
            if x + pill_w + 36 > max_w and step_no < len(items):
                canvas.create_text(x + 4, 23, anchor='w', fill=VINTAGE_TEXT_MUTED, font=('Segoe UI Semibold', 8),
                                   text=f'+{len(items) - step_no + 1} bước nữa')
                break
            tag = f'flow_{orig_idx}'
            # Vẽ thẻ dạng mini-keycap 3D (có chân đế 2px ăn khớp giao diện bàn phím cơ)
            canvas.create_polygon(rounded_rect_points(x, 10, x + pill_w, 39, 7), fill=border, outline='', tags=(tag,))
            canvas.create_polygon(rounded_rect_points(x, 8, x + pill_w, 36, 7), fill=bg, outline=border, width=1, tags=(tag,))
            canvas.create_text(x + pill_w // 2, 22, text=text, fill=fg, font=('Segoe UI Semibold', 8), tags=(tag,))
            def pick(event, target=orig_idx):
                self._preview_start = (target // 12) * 12
                self._refresh_action_tree()
                if str(target) in self.tree.get_children():
                    self.tree.selection_set(str(target))
                    self._update_detail_hint()
            canvas.tag_bind(tag, '<Button-1>', pick)
            canvas.tag_bind(tag, '<Enter>', lambda e: canvas.configure(cursor='hand2'))
            canvas.tag_bind(tag, '<Leave>', lambda e: canvas.configure(cursor=''))
            x += pill_w + 4
            if step_no < len(items):
                canvas.create_text(x + 6, 22, text='→', fill='#94a3b8', font=('Segoe UI', 9, 'bold'))
                x += 16

    def _cmd_capture_screen_backdrop(self):
        if self._closing or self.manager.state != MacroManager.STATE_IDLE:
            return
        self.root.withdraw()
        def grab_and_restore():
            try:
                from PIL import ImageGrab
                self._preview_backdrop_pil = ImageGrab.grab(all_screens=True).convert('RGB')
            except Exception:
                self._preview_backdrop_pil = None
            finally:
                if not self._closing and self.root.winfo_exists():
                    self.root.deiconify()
                    self.root.lift()
                    if self._preview_backdrop_pil is not None and not self.btn_clear_backdrop.winfo_manager():
                        self.btn_clear_backdrop.pack(side=tk.RIGHT, padx=(4, 0))
                    self._draw_screen_preview()
        self.root.after(160, grab_and_restore)

    def _cmd_clear_screen_backdrop(self):
        self._preview_backdrop_pil = None
        self.btn_clear_backdrop.pack_forget()
        self._draw_screen_preview()

    def _stop_screen_simulation(self):
        self._sim_running = False
        if getattr(self, '_sim_timer', None):
            try:
                self.root.after_cancel(self._sim_timer)
            except Exception:
                pass
            self._sim_timer = None
        if hasattr(self, 'screen_preview') and self.screen_preview.winfo_exists():
            self.screen_preview.delete('sim_cursor')
        if hasattr(self, 'btn_sim_play') and self.btn_sim_play.winfo_exists():
            self.btn_sim_play.configure(text='▶ Xem thử đường đi')

    def _toggle_screen_simulation(self):
        if self._sim_running:
            self._stop_screen_simulation()
            return
        if len(self._sim_path) < 1 or not self.screen_preview.winfo_exists():
            return
        self._sim_running = True
        self.btn_sim_play.configure(text='■ Dừng xem thử')
        pts = list(self._sim_path)
        if len(pts) == 1:
            pts = [pts[0], pts[0]]
        seg_frames = 26
        ripple_frames = 14
        canvas = self.screen_preview

        def draw_cursor(x, y, ripple=0.0):
            canvas.delete('sim_cursor')
            if ripple > 0.0:
                rr = 6 + ripple * 16
                canvas.create_oval(x - rr, y - rr, x + rr, y + rr,
                                   outline='#f97316' if ripple < 0.6 else '#fdba74',
                                   width=max(1.0, 2.5 * (1.0 - ripple)), tags=('sim_cursor',))
            # Con trỏ chuột thu nhỏ rõ nét (viền đen, ruột trắng)
            arrow = [x, y, x, y + 13, x + 3.5, y + 10, x + 6.5, y + 15, x + 8.5, y + 14, x + 5.5, y + 9, x + 10, y + 9]
            canvas.create_polygon(arrow, fill='#ffffff', outline='#0f172a', width=1.4, tags=('sim_cursor',))

        def step(seg=0, frame=0, in_ripple=False):
            if not self._sim_running or not canvas.winfo_exists():
                self._stop_screen_simulation()
                return
            if seg >= len(pts) - 1:
                self._stop_screen_simulation()
                return
            x1, y1 = pts[seg]
            x2, y2 = pts[seg + 1]
            if in_ripple:
                if frame < ripple_frames:
                    draw_cursor(x2, y2, ripple=(frame + 1) / ripple_frames)
                    self._sim_timer = self.root.after(16, step, seg, frame + 1, True)
                else:
                    self._sim_timer = self.root.after(16, step, seg + 1, 0, False)
                return
            if frame <= seg_frames:
                t = frame / seg_frames
                eased = t * t * t * (t * (6.0 * t - 15.0) + 10.0)
                mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
                dx, dy = x2 - x1, y2 - y1
                dist = math.hypot(dx, dy)
                bend = min(18.0, dist * 0.14) if dist > 18 else 0.0
                cx = mx - (dy / dist) * bend if dist else mx
                cy = my + (dx / dist) * bend if dist else my
                u = 1.0 - eased
                px = u * u * x1 + 2 * u * eased * cx + eased * eased * x2
                py = u * u * y1 + 2 * u * eased * cy + eased * eased * y2
                draw_cursor(px, py)
                self._sim_timer = self.root.after(16, step, seg, frame + 1, False)
            else:
                self._sim_timer = self.root.after(16, step, seg, 0, True)

        draw_cursor(*pts[0], ripple=0.25)
        self._sim_timer = self.root.after(120, step, 0, 0, False)

    def _draw_screen_preview(self):
        if not hasattr(self, 'screen_preview') or not self.screen_preview.winfo_exists():
            return
        self._stop_screen_simulation()
        canvas = self.screen_preview
        canvas.delete('all')
        self._screen_preview_images = []
        self._sim_path = []
        cw = max(280, canvas.winfo_width() or 480)
        ch = max(170, canvas.winfo_height() or 196)

        screen_w = max(640, self.root.winfo_screenwidth() or 1920)
        screen_h = max(360, self.root.winfo_screenheight() or 1080)
        if hasattr(self, 'screen_res_badge'):
            self.screen_res_badge.configure(text=f'{screen_w}×{screen_h}')
        min_x, min_y, max_x, max_y = 0, 0, screen_w, screen_h

        active = self.manager.get_active_profile()
        actions = active.actions if active else []
        selected = self.tree.selection()
        sel_idx = int(selected[0]) if selected else None
        sel_pair = set(self._click_pair_indices(actions, sel_idx)) if (sel_idx is not None and 0 <= sel_idx < len(actions)) else set()

        # Mở rộng khung mô phỏng nếu kịch bản có tọa độ ở màn hình phụ.
        for act in actions:
            if act.x is not None and act.y is not None:
                min_x = min(min_x, act.x - 20)
                min_y = min(min_y, act.y - 20)
                max_x = max(max_x, act.x + (act.width or 20) + 20)
                max_y = max(max_y, act.y + (act.height or 20) + 20)
        span_w = max(1, max_x - min_x)
        span_h = max(1, max_y - min_y)

        # Khung màn hình rộng rõ giữ đúng tỷ lệ thực tế + chân đế màn hình tinh gọn.
        pad_x, pad_top, pad_bot = 14, 10, 18
        avail_w = max(160, cw - pad_x * 2)
        avail_h = max(100, ch - pad_top - pad_bot)
        scale = min(avail_w / span_w, avail_h / span_h)
        mon_w = max(120, round(span_w * scale))
        mon_h = max(72, round(span_h * scale))
        ox = (cw - mon_w) // 2
        oy = pad_top + (avail_h - mon_h) // 2

        def to_px(px, py):
            return ox + (px - min_x) * scale, oy + (py - min_y) * scale

        # Bóng đổ, chân đế & viền màn hình phần cứng cổ điển
        stand_cx = ox + mon_w // 2
        bezel_b = oy + mon_h + 7
        canvas.create_oval(stand_cx - 34, bezel_b + 5, stand_cx + 34, bezel_b + 11, fill='#cfc7b6', outline='')
        canvas.create_rectangle(stand_cx - 10, bezel_b - 1, stand_cx + 10, bezel_b + 7, fill='#3b3026', outline='')
        canvas.create_polygon(rounded_rect_points(stand_cx - 28, bezel_b + 5, stand_cx + 28, bezel_b + 10, 3), fill='#4a3c30', outline='')
        canvas.create_polygon(rounded_rect_points(ox - 7, oy - 6, ox + mon_w + 7, bezel_b, 8), fill='#2c2219', outline='#1a130d', width=1)
        canvas.create_polygon(rounded_rect_points(ox - 5, oy - 4, ox + mon_w + 5, oy + mon_h + 4, 6), fill='#3a2e23', outline='')
        # Đèn LED nguồn nhỏ màu xanh lá ở góc dưới phải màn hình
        canvas.create_oval(ox + mon_w - 6, oy + mon_h + 2, ox + mon_w - 2, oy + mon_h + 6, fill='#22c55e', outline='')
        canvas.create_rectangle(ox, oy, ox + mon_w, oy + mon_h, fill='#f1f5f9', outline='#0f172a', width=1)

        tb_h = max(9, round(mon_h * 0.062))
        if self._preview_backdrop_pil is not None:
            try:
                from PIL import Image, ImageEnhance, ImageTk
                bg = self._preview_backdrop_pil.resize((mon_w, mon_h), Image.Resampling.LANCZOS)
                bg = ImageEnhance.Brightness(bg).enhance(0.84)
                photo = ImageTk.PhotoImage(bg)
                self._screen_preview_images.append(photo)
                canvas.create_image(ox, oy, anchor='nw', image=photo)
            except Exception:
                pass
        else:
            # Mô phỏng giao diện cửa sổ ứng dụng + thước chia tọa độ + taskbar Windows trực quan
            win_t = oy + max(10, round(mon_h * 0.07))
            canvas.create_rectangle(ox + 1, oy + 1, ox + mon_w - 1, win_t, fill='#e2e8f0', outline='')
            for i, col in enumerate(('#ef4444', '#f59e0b', '#22c55e')):
                dx = ox + 7 + i * 7
                dy = (oy + win_t) * 0.5
                canvas.create_oval(dx - 2, dy - 2, dx + 2, dy + 2, fill=col, outline='')
            canvas.create_rectangle(ox + 30, oy + 3, ox + min(mon_w - 12, 130), win_t - 2, fill='#f8fafc', outline='#cbd5e1')
            # Lưới tọa độ 4×4 kèm nhãn thước
            for frac in (0.25, 0.5, 0.75):
                gx = ox + mon_w * frac
                gy = oy + (mon_h - tb_h) * frac
                canvas.create_line(gx, win_t, gx, oy + mon_h - tb_h, fill='#dde5ef', dash=(2, 3))
                canvas.create_line(ox + 1, gy, ox + mon_w - 1, gy, fill='#dde5ef', dash=(2, 3))
            # Thanh Taskbar tối hiện đại ở cạnh dưới màn hình
            canvas.create_rectangle(ox + 1, oy + mon_h - tb_h, ox + mon_w - 1, oy + mon_h - 1, fill='#1e293b', outline='')
            st_x = ox + 5
            st_y = oy + mon_h - tb_h + (tb_h - 5) * 0.5
            canvas.create_rectangle(st_x, st_y, st_x + 5, st_y + 5, fill='#38bdf8', outline='')
            for i in range(3):
                ix = st_x + 11 + i * 9
                canvas.create_rectangle(ix, st_y + 1, ix + 5, st_y + 5, fill='#64748b', outline='')
            canvas.create_text(ox + mon_w - 5, oy + mon_h - tb_h * 0.5, anchor='e', fill='#cbd5e1',
                               font=('Segoe UI', 6), text=f'{screen_w}×{screen_h}')

        # Gom các bước có tọa độ để vẽ theo đúng thứ tự thực thi
        markers = []
        skip = set()
        step_no = 0
        for idx, act in enumerate(actions):
            if idx in skip:
                continue
            if act.action_type == 'mouse_click':
                pair = self._click_pair_indices(actions, idx)
                skip.update(pair)
                if act.pressed is False and len(pair) == 1:
                    continue
                step_no += 1
                if act.x is not None and act.y is not None:
                    markers.append(('click', idx, step_no, act, set(pair)))
            elif act.action_type == 'list_next':
                step_no += 1
                if act.x is not None and act.y is not None and act.width and act.height:
                    markers.append(('list', idx, step_no, act, {idx}))
            elif act.action_type == 'wait_image':
                step_no += 1
                if act.x is not None and act.y is not None:
                    markers.append(('image', idx, step_no, act, {idx}))
            elif act.action_type == 'mouse_scroll':
                step_no += 1
                if act.x is not None and act.y is not None:
                    markers.append(('scroll', idx, step_no, act, {idx}))
            elif act.action_type in ('key_press', 'wait_window', 'copy_field', 'paste_date'):
                step_no += 1

        # 1. Vẽ đường cong mượt (quadratic Bézier) + mũi tên + nhãn thời gian giữa các bước
        path_items = []
        for kind, idx, num, act, group in markers:
            if kind == 'list':
                cx, cy = to_px(act.x + act.width * 0.5, act.y + min(act.height * 0.5, (act.row_height or 28) * 1.4))
                path_items.append((cx, cy, act.delay))
            elif kind in ('click', 'scroll'):
                px, py = to_px(act.x, act.y)
                path_items.append((px, py, act.delay))
        self._sim_path = [(p[0], p[1]) for p in path_items]

        for (x1, y1, _), (x2, y2, delay_s) in zip(path_items, path_items[1:]):
            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy)
            if dist >= 8:
                bend = min(18.0, dist * 0.14) if dist > 18 else 0.0
                mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
                cx = mx - (dy / dist) * bend
                cy = my + (dx / dist) * bend
                pts = []
                for s in range(13):
                    t = s / 12.0
                    u = 1.0 - t
                    pts.extend((u * u * x1 + 2 * u * t * cx + t * t * x2, u * u * y1 + 2 * u * t * cy + t * t * y2))
                canvas.create_line(*pts, fill='#0284c7', width=1.8, dash=(4, 3), arrow=tk.LAST, arrowshape=(8, 9, 3.5))
                if dist >= 42 and delay_s >= 0.05:
                    lx = 0.25 * x1 + 0.5 * cx + 0.25 * x2
                    ly = 0.25 * y1 + 0.5 * cy + 0.25 * y2
                    tag_txt = f'{delay_s:.1f}s'
                    canvas.create_rectangle(lx - 13, ly - 6, lx + 13, ly + 6, fill='#ffffff', outline='#bae6fd')
                    canvas.create_text(lx, ly, text=tag_txt, fill='#0369a1', font=('Segoe UI', 6, 'bold'))

        def bind_select(tag, target_idx):
            def pick(event, target=target_idx):
                self._preview_start = (target // 12) * 12
                self._refresh_action_tree()
                if str(target) in self.tree.get_children():
                    self.tree.selection_set(str(target))
                    self._update_detail_hint()
            canvas.tag_bind(tag, '<Button-1>', pick)
            canvas.tag_bind(tag, '<Enter>', lambda e: canvas.configure(cursor='hand2'))
            canvas.tag_bind(tag, '<Leave>', lambda e: canvas.configure(cursor=''))

        # 2. Vẽ vùng Danh sách tự chạy (mô phỏng bảng dữ liệu chi tiết) & vùng Chờ ảnh
        for kind, idx, num, act, group in markers:
            is_sel = bool(sel_pair & group)
            tag = f'scr_{idx}'
            if kind == 'list':
                x1, y1 = to_px(act.x, act.y)
                x2, y2 = to_px(act.x + act.width, act.y + act.height)
                x2, y2 = max(x1 + 18, x2), max(y1 + 16, y2)
                outline = '#dc2626' if is_sel else '#0284c7'
                fill = '#fffbeb' if is_sel else '#e0f2fe'
                canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=outline, width=2 if is_sel else 1.6, tags=(tag,))
                hdr_h = min(10, max(6, (y2 - y1) * 0.16))
                canvas.create_rectangle(x1 + 1, y1 + 1, x2 - 1, y1 + hdr_h, fill='#dc2626' if is_sel else '#0369a1', outline='', tags=(tag,))
                row_px = max(4.5, (act.row_height or 28) * scale)
                ry = y1 + hdr_h
                row_i = 0
                while ry + 2 < y2 - 1:
                    r_bot = min(y2 - 1, ry + row_px)
                    if row_i == 0:
                        canvas.create_rectangle(x1 + 2, ry + 1, x2 - 2, r_bot, fill='#fde68a' if is_sel else '#bae6fd', outline='', tags=(tag,))
                    elif row_i % 2 == 1:
                        canvas.create_rectangle(x1 + 2, ry + 1, x2 - 2, r_bot, fill='#ffffff', outline='', tags=(tag,))
                    canvas.create_line(x1 + 1, r_bot, x2 - 1, r_bot, fill='#93c5fd', tags=(tag,))
                    ry = r_bot
                    row_i += 1
                approx = max(1, int(act.height // act.row_height)) if act.height and act.row_height else 1
                canvas.create_text(x1 + 4, y1 + hdr_h * 0.5, anchor='w', text=f'{num}. ☰ ~{approx} dòng',
                                   fill='#ffffff', font=('Segoe UI', 6, 'bold'), tags=(tag,))
                if act.scroll_mode == 'scrollbar' and act.scroll_x is not None and act.scroll_y is not None:
                    sx, sy = to_px(act.scroll_x, act.scroll_y)
                    canvas.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, fill='#0284c7', outline='#ffffff', width=1.2, tags=(tag,))
                    canvas.create_text(sx, sy, text='▼', fill='#ffffff', font=('Segoe UI', 5, 'bold'), tags=(tag,))
                bind_select(tag, idx)
            elif kind == 'image':
                iw, ih = 60, 28
                thumb = None
                if act.image:
                    try:
                        from PIL import Image, ImageTk
                        ref = decode_reference(act.image)
                        iw, ih = ref.size
                        rw, rh = max(12, round(iw * scale)), max(8, round(ih * scale))
                        thumb = ImageTk.PhotoImage(ref.resize((rw, rh), Image.Resampling.LANCZOS))
                        self._screen_preview_images.append(thumb)
                    except Exception:
                        thumb = None
                x1, y1 = to_px(act.x, act.y)
                x2, y2 = max(x1 + 12, to_px(act.x + iw, act.y + ih)[0]), max(y1 + 8, to_px(act.x + iw, act.y + ih)[1])
                if thumb is not None:
                    canvas.create_image(x1, y1, anchor='nw', image=thumb, tags=(tag,))
                canvas.create_rectangle(x1 - 1, y1 - 1, x2 + 1, y2 + 1,
                                        outline='#dc2626' if is_sel else '#ea580c', width=2 if is_sel else 1.5,
                                        dash=(3, 2), tags=(tag,))
                canvas.create_text(x1, max(oy + 8, y1 - 2), anchor='sw', text=f'{num}. ◉',
                                   fill='#c2410c', font=('Segoe UI', 7, 'bold'), tags=(tag,))
                bind_select(tag, idx)

        # 3. Vẽ các điểm bấm chuột / cuộn chuột nổi bật kèm vòng target và nhãn tọa độ gọn gàng
        for kind, idx, num, act, group in markers:
            if kind not in ('click', 'scroll'):
                continue
            is_sel = bool(sel_pair & group)
            tag = f'scr_{idx}'
            px, py = to_px(act.x, act.y)
            if is_sel:
                canvas.create_line(ox + 1, py, ox + mon_w - 1, py, fill='#f59e0b', dash=(2, 2))
                canvas.create_line(px, oy + 1, px, oy + mon_h - 1, fill='#f59e0b', dash=(2, 2))
                canvas.create_oval(px - 14, py - 14, px + 14, py + 14, outline='#fca5a5', width=2, tags=(tag,))
                canvas.create_oval(px - 10, py - 10, px + 10, py + 10, outline='#dc2626', width=1.8, tags=(tag,))
            else:
                canvas.create_oval(px - 10, py - 10, px + 10, py + 10, outline='#93c5fd', width=1, tags=(tag,))
            # Bóng nhẹ + nút tròn đánh số sắc nét
            r = 8.5 if is_sel else 7.5
            canvas.create_oval(px - r + 1, py - r + 1.5, px + r + 1, py + r + 1.5, fill='#94a3b8', outline='', tags=(tag,))
            fill = '#dc2626' if is_sel else ('#0d9488' if kind == 'scroll' else '#2563eb')
            canvas.create_oval(px - r, py - r, px + r, py + r, fill=fill, outline='#ffffff', width=1.6, tags=(tag,))
            canvas.create_text(px, py, text='↕' if kind == 'scroll' else str(num), fill='#ffffff',
                               font=('Segoe UI', 7, 'bold'), tags=(tag,))
            # Hiển thị nhãn tọa độ cho bước đang chọn hoặc khi số điểm gọn (<= 6 điểm)
            if is_sel or len(markers) <= 6:
                coord_txt = f'({act.x},{act.y})'
                place_left = (px + 54 > ox + mon_w)
                lx = px - r - 3 if place_left else px + r + 3
                anchor = 'e' if place_left else 'w'
                ly = max(oy + 10, min(oy + mon_h - tb_h - 6, py))
                canvas.create_text(lx, ly, anchor=anchor, text=coord_txt,
                                   fill='#991b1b' if is_sel else '#1e3a8a', font=('Segoe UI', 6, 'bold'), tags=(tag,))
            bind_select(tag, idx)

        if not markers:
            canvas.create_text(ox + mon_w // 2, oy + (mon_h - tb_h) // 2, fill='#64748b', font=('Segoe UI', 8),
                               text='Học thao tác hoặc thêm bước có tọa độ\nđể xem mô phỏng trực quan trên màn hình', justify='center')

        if hasattr(self, 'btn_sim_play'):
            self.btn_sim_play.configure(state='normal' if self._sim_path else 'disabled')

        if sel_idx is not None and 0 <= sel_idx < len(actions):
            s_act = actions[sel_idx]
            title_txt = self._format_action_display(s_act)[0]
            if s_act.x is not None and s_act.y is not None:
                extra = f'\nVùng {s_act.width}×{s_act.height}px' if s_act.action_type == 'list_next' else f'\nĐộ trễ: {s_act.delay:.2f}s'
                self.screen_preview_info.configure(text=f'Bước #{sel_idx+1:02d} · {title_txt}\nTọa độ ({s_act.x}, {s_act.y}){extra}')
            else:
                self.screen_preview_info.configure(text=f'Bước #{sel_idx+1:02d} · {title_txt}\nĐộ trễ: {s_act.delay:.2f}s')
        else:
            self.screen_preview_info.configure(
                text=f'{len(markers)} vị trí trên màn hình\n● Bấm chuột  ☰ Danh sách\n◉ Chờ ảnh · Bấm điểm để chọn'
            )

    def _update_detail_hint(self):
        if not hasattr(self, 'detail_hint'):
            return
        self._draw_screen_preview()
        active = self.manager.get_active_profile()
        selected = self.tree.selection()
        if not active or not active.actions:
            self.detail_hint.configure(bg='#eff6ff', fg='#1e3a8a', highlightbackground='#bfdbfe',
                text='Chưa có bước nào. Hãy bấm "Học thao tác" trên tab Chính rồi quay lại đây để thêm Danh sách tự chạy hoặc Chờ ảnh.')
            return
        # Cảnh báo ngay nếu còn cú bấm cố định nằm bên trong khung Danh sách tự chạy (dễ kéo ngược về dòng 1).
        for act in active.actions:
            if act.action_type == 'list_next':
                clashes = self._clicks_inside_region(active.actions, act.x, act.y, act.width, act.height)
                if clashes:
                    first_clash = clashes[0][0] + 1
                    self.detail_hint.configure(bg='#fef2f2', fg='#991b1b', highlightbackground='#fca5a5',
                        text=f'⚠ Phát hiện bước #{first_clash:02d} (Bấm chuột) nằm TRONG khung Danh sách tự chạy — dễ bấm quay lại dòng 1 mỗi vòng! Hãy chọn bước #{first_clash:02d} rồi bấm "Xóa bước".')
                    return
        self.detail_hint.configure(bg='#eff6ff', fg='#1e3a8a', highlightbackground='#bfdbfe')
        if not selected:
            self.detail_hint.configure(text='Bấm vào thẻ trên sơ đồ hoặc dòng bên dưới để chọn · Bấm đúp để sửa · Lăn chuột để chuyển trang.')
            return
        idx = int(selected[0])
        if not (0 <= idx < len(active.actions)):
            return
        act = active.actions[idx]
        if act.action_type == 'list_next':
            self.detail_hint.configure(text=f'Bước #{idx+1:02d}: Tự chọn từng dòng có dữ liệu, nhớ dòng đã thao tác kể cả khi cuộn và dừng ngay khi gặp dòng trống. Bấm đúp để sửa.')
        elif act.action_type == 'wait_image':
            self.detail_hint.configure(text=f'Bước #{idx+1:02d}: Kiểm tra nút trước khi bấm (tránh bấm nhầm Hủy thanh toán). Bấm đúp để xem ảnh mẫu hoặc đổi hành động khi không khớp.')
        elif act.action_type == 'mouse_click':
            self.detail_hint.configure(text=f'Bước #{idx+1:02d}: Bấm cố định tại ({act.x}, {act.y}). Nếu đây là bước bấm dòng đầu danh sách, bấm "+ Danh sách tự chạy" để tự chạy lần lượt.')
        else:
            self.detail_hint.configure(text=f'Bước #{idx+1:02d}: Dùng ↑/↓ để đổi thứ tự, bấm đúp để sửa, hoặc bấm + để chèn điều kiện lên trước bước này.')

    def _clear_tree(self):
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self._update_stats()

    def _refresh_action_tree(self):
        self._clear_tree()
        active = self.manager.get_active_profile()
        if not active:
            self._draw_flow_strip()
            self._update_detail_hint()
            return
        start = min(self._preview_start, max(0, (len(active.actions)-1)//12*12))
        self._preview_start = start
        end = min(start+12, len(active.actions))
        self.preview_label.configure(text=f'{start+1 if active.actions else 0}–{end} / {len(active.actions):,} bước')
        self.prev_page.configure(state='normal' if start else 'disabled')
        self.next_page.configure(state='normal' if end < len(active.actions) else 'disabled')
        for index in range(start, end):
            action = active.actions[index]
            t_name, detail, delay_str = self._format_action_display(action)
            self.tree.insert('', tk.END, iid=str(index), values=(f'{index+1:02d}', delay_str, t_name, detail),
                             tags=(self._row_tag(action, index),))
        self._draw_flow_strip()
        self._update_stats()
        self._update_detail_hint()

    def _update_stats(self):
        active = self.manager.get_active_profile()
        actions = active.actions if active else []
        total = len(actions)
        total_time = sum(act.delay for act in actions)
        if active:
            self.profile_summary.configure(text=f'{total:,} bước thao tác  ·  Phím chạy: {active.hotkey or "Chưa gán"}  ·  {len(self.manager.profiles)} kịch bản')
        self.lbl_stats.configure(text=f"{total_time:.2f}s / vòng  ·  Dừng: [{self.manager.hotkey_panic_str}]")

    def _cmd_move_action(self, delta: int):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active:
            return
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("THÔNG BÁO", "Hãy chọn một bước trong bảng để đổi thứ tự!")
            return
        idx = int(selected[0])
        pair = self._click_pair_indices(active.actions, idx)
        if not pair:
            return
        first, last = pair[0], pair[-1]
        if delta < 0:
            if first == 0:
                return
            prev_pair = self._click_pair_indices(active.actions, first - 1)
            target = prev_pair[0]
            block = active.actions[first:last + 1]
            del active.actions[first:last + 1]
            active.actions[target:target] = block
            new_sel = target
        else:
            if last >= len(active.actions) - 1:
                return
            next_pair = self._click_pair_indices(active.actions, last + 1)
            next_len = len(next_pair)
            block = active.actions[first:last + 1]
            del active.actions[first:last + 1]
            insert_at = first + next_len
            active.actions[insert_at:insert_at] = block
            new_sel = insert_at
        self.manager.save_library()
        self._preview_start = (new_sel // 12) * 12
        self._refresh_action_tree()
        if str(new_sel) in self.tree.get_children():
            self.tree.selection_set(str(new_sel))
            self._update_detail_hint()

    def _cmd_edit_selected_step(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        selected = self.tree.selection()
        if not active or not selected:
            messagebox.showinfo('Sửa bước', 'Chọn một bước trong bảng trước.', parent=self.root)
            return
        idx = int(selected[0])
        if 0 <= idx < len(active.actions):
            if active.actions[idx].action_type in ('wait_window', 'wait_image', 'list_next'):
                self._cmd_add_condition(active.actions[idx].action_type, active.actions[idx])
            else:
                self._cmd_edit_delay()

    def _cmd_delete_selected_action(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active:
            return
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("THÔNG BÁO", "Hãy chọn một dòng trong bảng để xóa!")
            return
        idx = int(selected[0])
        pair = self._click_pair_indices(active.actions, idx)
        if pair:
            del active.actions[pair[0]:pair[-1] + 1]
            self.manager.save_library()
            self._refresh_action_tree()
            self._refresh_profile_deck()

    def _cmd_edit_delay(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active:
            return
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("THÔNG BÁO", "Hãy chọn một dòng trong bảng để sửa thời gian chờ!")
            return
        idx = int(selected[0])
        action = active.actions[idx]

        new_val = simpledialog.askfloat(
            "SỬA ĐỘ TRỄ",
            f"Nhập thời gian chờ trước bước #{idx + 1} (giây):",
            initialvalue=action.delay,
            minvalue=0.0,
            maxvalue=300.0,
        )
        if new_val is not None:
            action.delay = round(new_val, 4)
            self.manager.save_library()
            self._refresh_action_tree()

    def _cmd_clear_actions(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active or not active.actions:
            return
        if messagebox.askyesno("XÁC NHẬN", f"Bạn có chắc muốn xóa tất cả thao tác của '{active.name}'?"):
            active.actions = []
            self.manager.save_library()
            self._refresh_action_tree()
            self._refresh_profile_deck()

            # THÔNG BÁO WINDOWS KHI XÓA SẠCH BƯỚC
            self.notify_app(
                "🗑 Đã xóa sạch thao tác",
                f"Đã xóa toàn bộ các bước của kịch bản '{active.name}'."
            )

    def _cmd_save_file(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        active = self.manager.get_active_profile()
        if not active:
            return
        filename = ''.join(c for c in active.name if c not in '<>:"/\\|?*').strip() or 'kich_ban'
        path = filedialog.asksaveasfilename(parent=self.root, title='Xuất một kịch bản để chia sẻ',
                defaultextension='.hocvet', initialfile=filename + '.hocvet',
                filetypes=[('Kịch bản nén Học Vẹt', '*.hocvet'), ('JSON', '*.json')])
        if path:
            try:
                MacroStorage.export_profile(active, path)
                messagebox.showinfo('Đã xuất kịch bản', 'Gửi file này cho người khác. Trên máy nhận, chọn NHẬP FILE. Ảnh mẫu đã nằm trong file.', parent=self.root)
            except Exception as error:
                messagebox.showerror('Không thể xuất', str(error), parent=self.root)

    def _cmd_load_file(self):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        path = filedialog.askopenfilename(parent=self.root, title='Nhập kịch bản được chia sẻ',
                filetypes=[('Kịch bản Học Vẹt / JSON', '*.hocvet *.json'), ('Tất cả', '*.*')])
        if path:
            try:
                self._accept_import(MacroStorage.import_profile(path))
            except Exception as error:
                messagebox.showerror('Không thể nhập', str(error), parent=self.root)

    def _accept_import(self, profile):
        if self.manager.state != MacroManager.STATE_IDLE:
            messagebox.showinfo('Chưa thể nhập', 'Hãy dừng ghi / chạy rồi nhập lại file.', parent=self.root)
            return
        # Phím tắt trùng được bỏ gán; không để một file nhập thay kịch bản đang có.
        used = {normalize_hotkey(p.hotkey) for p in self.manager.profiles}
        used.update(normalize_hotkey(value) for name, value in self.manager.button_hotkeys.items()
                    if value and SHORTCUT_ACTIONS[name][2] != 'dialog')
        if normalize_hotkey(profile.hotkey) in used or normalize_hotkey(profile.hotkey) in {
                normalize_hotkey(self.manager.hotkey_record_str), normalize_hotkey(self.manager.hotkey_panic_str)}:
            profile.hotkey = ''
        try:
            validate_shortcuts(self.manager.shortcut_values(), self.manager.profiles + [profile], self.manager.button_hotkey_scopes)
        except ValueError:
            profile.hotkey = ''
        self.manager.profiles.append(profile)
        self.manager.set_active_profile(profile.id)
        self.manager.save_library()
        self.manager.reload_global_hotkeys()
        self._refresh_profile_deck()
        messagebox.showinfo('Đã nhập kịch bản', f"Đã thêm '{profile.name}' ({len(profile.actions)} bước).\nKiểm tra tọa độ, ảnh và gán lại phím tắt nếu cần trước khi chạy.", parent=self.root)

    def _cmd_help(self):
        win = self._new_dialog('Hướng dẫn sử dụng',
            'Học thao tác, chia sẻ kịch bản và chạy theo điều kiện.', size=(760, 620), modal=False)
        text = tk.Text(win.body, wrap='word', padx=16, pady=14, font=FONT_BODY,
                       bg=VINTAGE_CARD_BG, fg=VINTAGE_TEXT_BODY, relief='flat', borderwidth=0)
        bar = ttk.Scrollbar(win.body, command=text.yview)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        text.configure(yscrollcommand=bar.set)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert('1.0', f"""HỌC VẸT — HƯỚNG DẪN

Mặc định dùng chuột: toàn bộ phím đã gán đều tắt, kể cả Dừng khẩn cấp. Bấm Học trên màn hình chính, Dừng ở bảng nổi để lưu. Chọn Cài đặt → Dùng phím đã gán để dùng bàn phím; khi đó các nút Học / Chạy / Dừng bằng chuột bị khóa.

1. Tạo / chọn kịch bản. Nhấn {self.manager.hotkey_record_str}, chờ thông báo đếm ngược 3–2–1 và ĐANG HỌC rồi thực hiện thao tác. Nhấn lại hoặc phím Dừng học đã gán để lưu; thông báo xác nhận xuất hiện cả khi chạy nền. Nhấn {self.manager.hotkey_panic_str} để dừng khẩn cấp.
2. Chọn CHẠY hoặc dùng phím tắt của kịch bản. Thanh trạng thái luôn hiện ở cuối cửa sổ: ĐANG GHI, ĐANG CHẠY, ĐANG CHỜ hoặc lỗi.
3. Mở Chi tiết / sửa bước rồi chọn một bước trong bảng, bấm + Chờ cửa sổ hoặc + Chờ ảnh / nút để chèn điều kiện TRƯỚC bước đó. Không chọn dòng sẽ thêm ở cuối. Sửa điều kiện để đổi thời hạn / ảnh. Hết hạn thì kịch bản dừng, không bấm tiếp.
4. Chờ cửa sổ: nhập một phần tên trên thanh tiêu đề. Chỉ tiếp tục khi cửa sổ đó ở phía trước.
5. Chờ ảnh: bấm Chụp vùng, chuyển sang ứng dụng đích rồi kéo chọn riêng nút / vùng ổn định. Esc để hủy. Ảnh được so sánh ở đúng vị trí đã chụp; tối đa 2% pixel được khác (bỏ qua chênh lệch màu nhỏ). Có thể điều chỉnh sai số khi sửa điều kiện. Giữ cùng vị trí cửa sổ, giao diện, độ phân giải và DPI khi chia sẻ kịch bản.
6. XUẤT FILE ({self.manager.button_hotkeys.get('export_file') or 'chưa gán'}) tạo một file .hocvet nén, gồm cài đặt, các bước và ảnh mẫu. Gửi file này; người nhận dùng NHẬP FILE ({self.manager.button_hotkeys.get('import_file') or 'chưa gán'}). Nhập sẽ thêm kịch bản mới, không ghi đè kịch bản đang có. Phím tắt trùng được bỏ gán để bạn đặt lại.
7. Dữ liệu tự lưu tại:
{self.manager.library_path}
Cập nhật / thay file ứng dụng không xóa thư viện. File .bak giữ lần lưu trước. Muốn chuyển máy, dùng Xuất file cho từng kịch bản hoặc sao lưu cả thư mục dữ liệu. Dữ liệu cũ cạnh ứng dụng được chuyển ở lần đầu chạy bản mới.
8. Tiếng Việt: giữ cùng bộ gõ Unicode, Telex/VNI và Caps Lock khi học / chạy. Kịch bản cũ bị lặp dấu cần học lại.
9. Các tab Chính, Chi tiết / sửa bước, Cài đặt và mục Tiện ích mở rộng không có thanh cuộn. Chi tiết chia 12 bước/trang; phím tắt chia 6 lệnh/trang. Tốc độ từ 1× đến 10×. Thông báo và thanh tiến độ do ứng dụng hiển thị.
10. Công việc riêng: chọn Web hoặc cửa sổ Windows / HIS, rồi Mở phiên. Nhấn Học trong tab và thao tác trên ảnh xem trước bằng chuột đỏ; gửi tiếng Việt qua ô Nhập chữ. Dừng để tự lưu, sau đó Chạy công việc. Có thể đổi tab, thu Học Vẹt vào khay hoặc dùng ứng dụng khác. Công việc trong tab được lưu / chia sẻ riêng với kịch bản màn hình.
11. Web cần Microsoft Edge; trình duyệt dùng hồ sơ riêng. Windows chỉ hỗ trợ ô nhập Edit/RichEdit và nút chuẩn trong một cửa sổ tương thích, không thu nhỏ cửa sổ đích. HIS dùng điều khiển tùy biến, popup hoặc không cung cấp ảnh cần phiên Windows / máy ảo riêng để chạy độc lập hoàn toàn. Chế độ này không chuyển sang điều khiển chuột thật.
12. Dùng Tab, Enter / Space để thao tác. Vào Cài đặt để gán phím cho các nút, kể cả công việc riêng; chọn Trong ứng dụng / Toàn cục. Phím Dừng học hoặc Dừng khẩn cấp cũng dừng công việc riêng.
13. Bấm Chạy sẽ thu vào khay trước rồi bắt đầu. Bảng nổi luôn có tiến trình và kịch bản bên dưới; bấm Chạy từng dòng, Trước / Sau hoặc lăn chuột để chuyển trang. Dừng vẫn dùng được khi đang chạy; nút Mở ứng dụng dùng sau khi đã dừng.
14. Kéo tiêu đề bảng để đổi vị trí. Nút × chỉ ẩn bảng; mở lại bằng nút Bảng điều khiển trên màn hình chính hoặc menu khay. Khi phát, chuột của kịch bản xuyên qua bảng tới cửa sổ bên dưới, không làm dừng kịch bản hoặc bấm các nút trên bảng. Ở chế độ chuột, chỉ cú bấm chuột thật vào Dừng mới dừng; ở chế độ phím dùng phím Dừng đã gán. Sau khi phát xong bảng nhận chuột trở lại.
15. Dưới mỗi kịch bản trên bảng nổi có −/+, bấm vào số để nhập số lần lặp. 0 là lặp liên tục. Mỗi kịch bản giữ số riêng, tự lưu và đồng bộ với màn hình chính.
16. Kéo cạnh / góc bảng nổi để đổi chiều rộng, chiều cao. Số kịch bản mỗi trang tự điều chỉnh; kích thước được ghi nhớ khi thả chuột. Chỉ chỉnh lặp / kích thước khi đã dừng để giữ vùng bấm xuyên bảng ổn định.
17. Trong tab Chi tiết / sửa bước, bấm Tiện ích mở rộng để cài / gỡ Danh sách tự chạy ngay trong Luồng thao tác; bấm Xem thử đường đi hoặc Chụp nền để xem mô phỏng trực quan màn hình.
18. Chọn Học với bảng (hoặc F8 ở chế độ phím). Khi đang học, nhấp đúp / Sao chép ở STT 1, quay về HIS và dán; bấm Môi trường ở bảng nổi để lấy trường tiếp theo cùng STT. Dừng để lưu rồi chọn số lần chạy: mỗi vòng lấy hàng tiếp theo. Ví dụ 7 vòng lấy STT 1–7. Với kịch bản dùng bảng, 0 vòng chạy đến hàng cuối có dữ liệu. Thiếu hàng / trường / ô trống sẽ được báo trước khi chạy.
19. Gỡ công cụ sẽ đóng cửa sổ môi trường và bỏ nút mở trên bảng điều khiển, nhưng giữ bảng để cài lại. Dữ liệu ở his_environment.json trong thư mục dữ liệu ứng dụng; kịch bản chia sẻ chỉ chứa tham chiếu trường, không chứa các hàng đã nhập. Máy nhận cần tạo trường cùng tên và nhập bảng riêng. Kịch bản cũ lấy tọa độ bảng cần học lại các bước lấy dữ liệu trong cửa sổ Môi trường thao tác.
20. Chọn tab Thoát toàn bộ màu đỏ ở cuối cùng bên phải để dừng / lưu, chờ các công việc đóng xong và thoát hẳn; không thu vào khay. Menu Thoát toàn bộ cũng dùng cùng lệnh này.
21. Trong Môi trường thao tác, + Tạo mới tạo bảng riêng và giữ bảng cũ. Chọn bảng bằng danh sách Bảng. Kịch bản vẫn lấy đúng bảng chứa trường đã học dù đang xem bảng khác. Khi học hoặc chạy không đổi môi trường.
22. Kéo chuột hoặc Shift + chọn để quét ô; Ctrl+A chọn tất cả, Ctrl+C sao chép vùng, Delete / Xóa vùng chọn xóa nội dung và giữ STT / trường. Làm trống bảng sẽ hỏi xác nhận, chỉ xóa dữ liệu bảng hiện tại, giữ cột và các bảng khác.
23. Chọn tiêu đề / ô rồi mở Trường dữ liệu hoặc nhấp chuột phải: thêm, đổi tên, chuyển trái / phải, xóa cột. Xóa cột có xác nhận; kịch bản dùng trường đã xóa phải học lại. Học với bảng luôn đếm ngược 3–2–1 và Dừng học có thể hủy trước khi ghi.
24. Khi chạy, bảng nổi hiện STT / trường vừa lấy; mở lại bảng xem ô vàng vừa lấy hoặc dừng tới, xanh đã đi qua. Lượt mới / sửa dữ liệu xóa dấu cũ. Màu chỉ theo dõi việc sao chép, không xác nhận kết quả nhập HIS.
25. Tiện ích mở rộng đi kèm ứng dụng, cài trực tiếp trên máy không cần tải mạng; gỡ tiện ích không làm mất kịch bản đã lưu.

Kịch bản có thể chứa thông tin đã gõ và ảnh chụp màn hình; kiểm tra nội dung trước khi chia sẻ.
""")
        text.configure(state='disabled')
        ttk.Button(win.footer, text='Đóng', command=win.destroy).pack(side=tk.RIGHT)
        self._register_shortcut_dialog(win, {'dialog_cancel': win.destroy})

    def _cmd_add_condition(self, kind, existing=None):
        if self.manager.state != MacroManager.STATE_IDLE:
            return
        if kind == 'list_next' and existing is None and not self.manager.list_next_installed:
            if messagebox.askyesno(
                'Tiện ích mở rộng',
                'Tiện ích "Danh sách tự chạy" nằm trong mục Tiện ích mở rộng và hiện chưa được cài đặt.\n\nBạn có muốn mở Tiện ích mở rộng để cài đặt ngay không?',
                parent=self.root,
            ):
                self.tabs.select(self.details)
                self._toggle_extensions_drawer(True)
            return
        active = self.manager.get_active_profile()
        if not active:
            return
        selected = self.tree.selection()
        index = int(selected[0]) if selected else len(active.actions)
        selected_click_pair = (
            self._click_pair_indices(active.actions, index)
            if (not existing and selected and 0 <= index < len(active.actions)
                and active.actions[index].action_type == 'mouse_click')
            else ()
        )
        titles = {
            'wait_window': ('Chờ cửa sổ phía trước', 'Chèn trước bước đã chọn. Chọn cách xử lý khi hết thời hạn.'),
            'wait_image': ('Chờ ảnh / nút xuất hiện', 'Kiểm tra nút trên màn hình trước khi bấm (tránh bấm nhầm Hủy thanh toán).'),
            'list_next': ('Danh sách tự chạy (tự chọn từng dòng & tự cuộn)',
                          'Tự kiểm tra dòng có dữ liệu mới chạy, nhớ dòng đã thao tác kể cả sau khi cuộn và tự dừng ngay khi hết danh sách.'),
        }
        dlg_size = (760, 660) if kind == 'list_next' else (720, 560) if kind == 'wait_image' else (700, 460)
        win = self._new_dialog(*titles[kind], size=dlg_size)
        box = win.body
        title = tk.StringVar(value=existing.window_title if existing else '')
        timeout = tk.StringVar(value=str(existing.timeout if existing else (0.5 if kind == 'wait_image' else 30)))
        tolerance = tk.StringVar(value=str(round(existing.tolerance * 100, 2) if existing else 2))
        timeout_modes = [
            ('stop_error', 'Dừng và báo lỗi (mặc định)'),
            ('stop_ok', 'Dừng gọn (báo hoàn tất)'),
            ('skip_loop', 'Bỏ qua vòng này, sang vòng kế tiếp'),
        ]
        timeout_labels = [label for _, label in timeout_modes]
        current_mode = existing.on_timeout if existing and existing.on_timeout else 'stop_error'
        on_timeout_var = tk.StringVar(value=dict(timeout_modes).get(current_mode, timeout_labels[0]))
        reference = [existing.image, existing.x, existing.y] if existing else [None, None, None]
        list_region = [existing.x, existing.y, existing.width, existing.height] if existing and kind == 'list_next' else [None, None, None, None]
        row_height_var = tk.StringVar(value=str(existing.row_height) if existing and existing.row_height else '28')
        scroll_notches_var = tk.StringVar(value=str(abs(existing.scroll_steps)) if existing and existing.scroll_steps else '1')
        click_modes = [
            (2, 'Nhấp đúp 2 lần (khuyên dùng cho HIS để nạp dữ liệu)'),
            (3, 'Kích hoạt cửa sổ + Nhấp đúp 3 lần (nếu popup HIS hay mất focus)'),
            (1, 'Nhấp 1 lần (dùng nếu nhấp đúp làm đóng danh sách)'),
        ]
        click_mode_labels = [label for _, label in click_modes]
        existing_clicks = (
            existing.click_count if (existing and existing.click_count in (1, 2, 3))
            else (1 if (existing and existing.double_click is False) else 2)
        )
        click_mode_var = tk.StringVar(value=dict(click_modes).get(existing_clicks, click_mode_labels[0]))
        scroll_modes = [
            ('auto', 'Tự động (Cuộn chuột → Kích hoạt → Phím ↓ · khuyên dùng)'),
            ('keys', 'Dùng phím mũi tên ↓ (cho HIS bỏ qua con lăn chuột)'),
            ('scrollbar', 'Bấm trực tiếp nút ▼ trên thanh cuộn (kéo chọn nút ▼)'),
        ]
        scroll_mode_labels = [label for _, label in scroll_modes]
        existing_smode = existing.scroll_mode if (existing and existing.scroll_mode in ('auto', 'keys', 'scrollbar')) else 'auto'
        scroll_mode_var = tk.StringVar(value=dict(scroll_modes).get(existing_smode, scroll_mode_labels[0]))
        scroll_btn_pos = [existing.scroll_x, existing.scroll_y] if (existing and kind == 'list_next') else [None, None]
        replace_click_var = tk.BooleanVar(value=True)
        auto_loop_zero_var = tk.BooleanVar(value=(not existing and active.loop_count == 1))
        preview_state = {'image': None, 'photo': None, 'clashes': []}

        def start_region_capture(on_picked):
            win.grab_release()
            win.withdraw()
            self.root.withdraw()
            def complete(result):
                self.root.deiconify()
                win.deiconify()
                win.grab_set()
                if result:
                    on_picked(result)
            def begin():
                try:
                    from screen_capture import capture_region
                    capture_region(self.root, complete)
                except Exception as error:
                    complete(None)
                    messagebox.showerror('Không thể chụp', str(error), parent=win)
            self.root.after(3000, begin)

        capture = None
        if kind == 'wait_window':
            ttk.Label(box, text='Một phần tên cửa sổ:').pack(anchor='w', pady=(10, 0))
            ttk.Entry(box, textvariable=title, width=55).pack(fill=tk.X)
        elif kind == 'wait_image':
            ttk.Label(box, text='Kéo chọn riêng nút cần kiểm tra (vd. nút Thanh toán lúc chưa thanh toán, đưa chuột ra ngoài nút để không dính màu hover).',
                      wraplength=660, justify='left').pack(anchor='w', pady=(4, 6))
            summary = ttk.Label(box, text=f'Đã có ảnh mẫu tại ({reference[1]}, {reference[2]})' if reference[0] else 'Chưa chọn ảnh mẫu')
            summary.pack(anchor='w')
            preview_canvas = tk.Canvas(box, height=96, bg='#efe9dc', highlightbackground=VINTAGE_CARD_BORDER, highlightthickness=1)
            preview_canvas.pack(fill=tk.X, pady=(6, 6))

            def draw_image_preview():
                preview_canvas.delete('all')
                if not reference[0]:
                    preview_canvas.create_text(20, 48, anchor='w', fill=VINTAGE_TEXT_MUTED, text='Ảnh nút đã chụp sẽ hiện ở đây để bạn kiểm tra trực quan.')
                    return
                try:
                    from PIL import Image, ImageTk
                    from conditions import decode_reference
                    img = decode_reference(reference[0])
                    max_w, max_h = 640, 84
                    scale = min(1.0, max_w / max(1, img.width), max_h / max(1, img.height))
                    shown = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.Resampling.LANCZOS) if scale < 1 else img
                    photo = ImageTk.PhotoImage(shown)
                    preview_state['photo'] = photo
                    preview_canvas.create_image(12, 48, anchor='w', image=photo)
                    preview_canvas.create_text(shown.width + 26, 48, anchor='w', fill=VINTAGE_TEXT_BODY,
                                               text=f'Kích thước: {img.width}×{img.height} px · Vị trí ({reference[1]}, {reference[2]})')
                except Exception:
                    pass

            draw_image_preview()

            def capture():
                def picked(result):
                    reference[:] = [result[2], result[0], result[1]]
                    summary.configure(text=f'Đã chụp ảnh tại ({result[0]}, {result[1]})')
                    draw_image_preview()
                start_region_capture(picked)
            ttk.Button(box, text='Chụp vùng ảnh / nút sau 3 giây', style='Info.TButton', command=capture).pack(anchor='w', pady=(2, 6))
            ttk.Label(box, text='Sai số pixel cho phép (0–20%):').pack(anchor='w')
            ttk.Entry(box, textvariable=tolerance).pack(fill=tk.X)
        else:
            ttk.Label(
                box,
                text='Bước 1: Chụp vùng danh sách từ mép trên dòng bệnh nhân #1 xuống đáy khung (không gồm tiêu đề cột và thanh cuộn ngang).\n'
                     'Bước 2: Nhìn khung xem trước bên dưới xem vạch xanh + chấm đỏ có khớp từng người chưa; chỉnh −/+ nếu cần rồi Lưu.',
                wraplength=680, justify='left',
            ).pack(anchor='w', pady=(2, 6))
            btn_row = ttk.Frame(box)
            btn_row.pack(anchor='w', pady=(0, 6))
            summary = ttk.Label(box, text=(f'Vùng ({list_region[0]}, {list_region[1]}) · {list_region[2]}×{list_region[3]} px'
                                           if list_region[0] is not None else 'Chưa chọn vùng danh sách'))
            preview_canvas = tk.Canvas(box, height=215, bg='#efe9dc', highlightbackground=VINTAGE_CARD_BORDER, highlightthickness=1)

            def draw_list_preview(*_):
                preview_canvas.delete('all')
                img = preview_state['image']
                if img is None:
                    preview_canvas.create_text(20, 108, anchor='w', fill=VINTAGE_TEXT_MUTED,
                                               text='Sau khi chụp vùng danh sách, ảnh thật và vạch đánh số dòng 1, 2, 3… sẽ hiện ngay tại đây.')
                    return
                try:
                    from PIL import Image, ImageTk
                    cw = max(560, preview_canvas.winfo_width() or 660)
                    ch = 205
                    scale = min((cw - 24) / max(1, img.width), ch / max(1, img.height), 1.0)
                    dw, dh = max(1, round(img.width * scale)), max(1, round(img.height * scale))
                    shown = img.resize((dw, dh), Image.Resampling.LANCZOS) if scale < 1 else img
                    photo = ImageTk.PhotoImage(shown)
                    preview_state['photo'] = photo
                    ox, oy = 12, max(5, (215 - dh) // 2)
                    preview_canvas.create_image(ox, oy, anchor='nw', image=photo)
                    preview_canvas.create_rectangle(ox, oy, ox + dw, oy + dh, outline='#1e5fa8', width=2)
                    try:
                        rh = float(row_height_var.get().strip())
                    except ValueError:
                        rh = 0
                    if 8 <= rh <= 500:
                        y_pos = 0.0
                        row_num = 1
                        while y_pos + rh * 0.4 <= img.height and row_num <= 40:
                            sy = oy + round(y_pos * scale)
                            cy = oy + round((y_pos + rh * 0.5) * scale)
                            if row_num > 1:
                                preview_canvas.create_line(ox, sy, ox + dw, sy, fill='#2b76d2', dash=(3, 2))
                            preview_canvas.create_oval(ox + dw // 2 - 3, cy - 3, ox + dw // 2 + 3, cy + 3, fill='#c8372d', outline='#fff')
                            preview_canvas.create_text(ox + dw + 10, cy, anchor='w', fill='#14457a', font=('Segoe UI', 8, 'bold'), text=f'Dòng {row_num}')
                            y_pos += rh
                            row_num += 1
                        summary.configure(text=f'Khung {img.width}×{img.height} px · Khớp {row_num - 1} dòng hiển thị ({rh:g} px/dòng) · Tự cuộn khi dài hơn khung')
                except Exception:
                    pass

            def nudge_row_height(step):
                try:
                    val = round(max(8.0, min(500.0, float(row_height_var.get().strip()) + step)), 2)
                except ValueError:
                    val = 28.0
                row_height_var.set(f'{val:g}')
                draw_list_preview()

            def capture():
                def picked(result):
                    from conditions import decode_reference, detect_row_height
                    img = decode_reference(result[2])
                    list_region[:] = [result[0], result[1], img.width, img.height]
                    preview_state['image'] = img
                    preview_state['clashes'] = self._clicks_inside_region(active.actions, *list_region)
                    if replace_chk is not None:
                        if preview_state['clashes']:
                            steps_txt = ', '.join(f'#{p[0]+1:02d}' for p in preview_state['clashes'])
                            replace_chk.configure(text=f'Tự động thay thế cú bấm cũ nằm trong khung danh sách (bước {steps_txt}) để không bấm quay lại dòng 1')
                        elif selected_click_pair:
                            replace_chk.configure(text=f'Thay thế cú bấm cố định đang chọn (bước #{selected_click_pair[0]+1:02d})')
                    detected = detect_row_height(img)
                    if detected:
                        row_height_var.set(f'{detected:g}')
                    draw_list_preview()
                start_region_capture(picked)

            def measure_row():
                def picked(result):
                    from conditions import decode_reference
                    img = decode_reference(result[2])
                    row_height_var.set(str(img.height))
                    draw_list_preview()
                start_region_capture(picked)

            ttk.Button(btn_row, text='Chụp vùng danh sách sau 3 giây', style='Info.TButton', command=capture).pack(side=tk.LEFT, padx=(0, 8))
            ttk.Button(btn_row, text='Đo riêng 1 dòng (3s)', command=measure_row).pack(side=tk.LEFT)
            summary.pack(anchor='w')
            preview_canvas.pack(fill=tk.X, pady=(6, 6))
            row_height_var.trace_add('write', draw_list_preview)
            if existing and list_region[0] is not None:
                try:
                    from PIL import ImageGrab
                    preview_state['image'] = ImageGrab.grab(
                        bbox=(list_region[0], list_region[1], list_region[0] + list_region[2], list_region[1] + list_region[3]),
                        all_screens=True,
                    )
                except Exception:
                    pass
            draw_list_preview()

            tune = ttk.Frame(box)
            tune.pack(fill=tk.X, pady=(2, 4))
            ttk.Label(tune, text='Chiều cao 1 dòng (px):').pack(side=tk.LEFT)
            ttk.Button(tune, text='−', width=3, command=lambda: nudge_row_height(-0.5)).pack(side=tk.LEFT, padx=(6, 2))
            ttk.Entry(tune, textvariable=row_height_var, width=8).pack(side=tk.LEFT)
            ttk.Button(tune, text='+', width=3, command=lambda: nudge_row_height(0.5)).pack(side=tk.LEFT, padx=(2, 16))
            ttk.Label(tune, text='Cuộn mỗi lần:').pack(side=tk.LEFT)
            ttk.Entry(tune, textvariable=scroll_notches_var, width=4).pack(side=tk.LEFT, padx=(6, 4))
            ttk.Label(tune, text='nấc (mặc định 1)').pack(side=tk.LEFT)
            click_row = ttk.Frame(box)
            click_row.pack(fill=tk.X, pady=(4, 0))
            ttk.Label(click_row, text='Kiểu bấm dòng:').pack(side=tk.LEFT, padx=(0, 8))
            ttk.Combobox(click_row, textvariable=click_mode_var, values=click_mode_labels, state='readonly').pack(side=tk.LEFT, fill=tk.X, expand=True)

            scroll_row = ttk.Frame(box)
            scroll_row.pack(fill=tk.X, pady=(4, 0))
            ttk.Label(scroll_row, text='Cách cuộn:').pack(side=tk.LEFT, padx=(0, 34))
            scroll_combo = ttk.Combobox(scroll_row, textvariable=scroll_mode_var, values=scroll_mode_labels, state='readonly')
            scroll_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

            sb_pick_row = ttk.Frame(box)
            sb_pos_lbl = ttk.Label(sb_pick_row, text=(
                f'Nút ▼ tại ({scroll_btn_pos[0]}, {scroll_btn_pos[1]})' if scroll_btn_pos[0] is not None
                else 'Chưa chọn vị trí nút ▼ trên thanh cuộn'
            ))
            def pick_scrollbar_btn():
                def picked(result):
                    from conditions import decode_reference
                    img = decode_reference(result[2])
                    scroll_btn_pos[:] = [result[0] + img.width // 2, result[1] + img.height // 2]
                    sb_pos_lbl.configure(text=f'Đã chọn nút ▼ tại ({scroll_btn_pos[0]}, {scroll_btn_pos[1]})')
                start_region_capture(picked)
            ttk.Button(sb_pick_row, text='Chọn nút ▼ trên thanh cuộn (3s)', style='Info.TButton', command=pick_scrollbar_btn).pack(side=tk.LEFT, padx=(0, 10))
            sb_pos_lbl.pack(side=tk.LEFT)

            def sync_scroll_picker(*_):
                code = {label: c for c, label in scroll_modes}.get(scroll_mode_var.get(), 'auto')
                if code == 'scrollbar':
                    sb_pick_row.pack(fill=tk.X, pady=(4, 0), after=scroll_row)
                else:
                    sb_pick_row.pack_forget()
            scroll_combo.bind('<<ComboboxSelected>>', sync_scroll_picker)
            sync_scroll_picker()

            replace_chk = None
            if not existing:
                replace_text = (f'Thay thế cú bấm cố định đang chọn (bước #{selected_click_pair[0]+1:02d})'
                                if selected_click_pair else
                                'Tự động xóa cú bấm cố định nằm trong khung danh sách vừa chụp (tránh bấm quay lại dòng 1)')
                replace_chk = ttk.Checkbutton(box, variable=replace_click_var, text=replace_text)
                replace_chk.pack(anchor='w', pady=(4, 0))
            if not existing and active.loop_count == 1:
                ttk.Checkbutton(
                    box, variable=auto_loop_zero_var,
                    text='Tự đặt Lặp lại = 0 (tự chạy từ dòng 1 đến hết danh sách rồi dừng gọn)',
                ).pack(anchor='w', pady=(4, 0))

        if kind != 'list_next':
            ttk.Label(box, text='Thời hạn chờ (giây, tối đa 3600):').pack(anchor='w', pady=(8, 0))
            ttk.Entry(box, textvariable=timeout).pack(fill=tk.X)
            ttk.Label(box, text='Khi hết thời hạn / không khớp:').pack(anchor='w', pady=(8, 0))
            ttk.Combobox(box, textvariable=on_timeout_var, values=timeout_labels, state='readonly').pack(fill=tk.X)

        def save():
            try:
                if self.manager.state != MacroManager.STATE_IDLE:
                    raise ValueError('Hãy dừng ghi / chạy trước khi sửa kịch bản.')
                if kind == 'list_next':
                    notches = int(scroll_notches_var.get().strip())
                    if not 1 <= notches <= 20:
                        raise ValueError('Số nấc cuộn phải từ 1 đến 20.')
                    clicks_val = {label: code for code, label in click_modes}.get(click_mode_var.get(), 2)
                    smode_val = {label: code for code, label in scroll_modes}.get(scroll_mode_var.get(), 'auto')
                    action = MacroAction(
                        'list_next', delay=existing.delay if existing else 0,
                        x=list_region[0], y=list_region[1],
                        width=list_region[2], height=list_region[3],
                        row_height=float(row_height_var.get().strip()),
                        scroll_steps=-notches,
                        click_count=clicks_val,
                        scroll_mode=None if smode_val == 'auto' else smode_val,
                        scroll_x=scroll_btn_pos[0] if smode_val == 'scrollbar' else None,
                        scroll_y=scroll_btn_pos[1] if smode_val == 'scrollbar' else None,
                    )
                else:
                    label_to_code = {label: code for code, label in timeout_modes}
                    mode_code = label_to_code.get(on_timeout_var.get(), 'stop_error')
                    action = MacroAction(kind, delay=existing.delay if existing else 0,
                        window_title=title.get().strip() if kind == 'wait_window' else None,
                        image=reference[0], x=reference[1], y=reference[2],
                        timeout=float(timeout.get()), tolerance=float(tolerance.get())/100,
                        on_timeout=None if mode_code == 'stop_error' else mode_code)
                MacroStorage.validate_profile(ScriptProfile(actions=[action]))
                if existing:
                    active.actions[index] = action
                elif kind == 'list_next' and replace_click_var.get():
                    clashes = self._clicks_inside_region(active.actions, action.x, action.y, action.width, action.height)
                    to_remove = sorted({i for pair in clashes for i in pair} | set(selected_click_pair))
                    if to_remove:
                        insert_at = to_remove[0]
                        for i in reversed(to_remove):
                            del active.actions[i]
                        active.actions.insert(insert_at, action)
                    else:
                        active.actions.insert(index, action)
                else:
                    active.actions.insert(index, action)
                if kind == 'list_next' and not existing and auto_loop_zero_var.get():
                    active.loop_count = 0
                    self.loop_count_var.set('0')
                self.manager.save_library()
                self._refresh_action_tree()
                self._refresh_profile_deck()
                win.destroy()
            except Exception as error:
                messagebox.showerror('Không thể lưu điều kiện', str(error), parent=win)
        ttk.Button(win.footer, text='Lưu điều kiện', style='Primary.TButton', command=save).pack(side=tk.RIGHT, pady=(10, 0))
        ttk.Button(win.footer, text='Hủy', command=win.destroy).pack(side=tk.RIGHT, padx=8, pady=(10, 0))
        commands = {'dialog_save': save, 'dialog_cancel': win.destroy}
        if capture is not None:
            commands['capture'] = capture
        self._register_shortcut_dialog(win, commands)

    def _cmd_edit_condition(self):
        selected = self.tree.selection()
        active = self.manager.get_active_profile()
        if selected and active:
            action = active.actions[int(selected[0])]
            if action.action_type in ('wait_window', 'wait_image', 'list_next'):
                self._cmd_add_condition(action.action_type, action)
                return
        messagebox.showinfo('Sửa điều kiện', 'Chọn một bước chờ hoặc danh sách cuộn trong bảng trước.', parent=self.root)


def run_app():
    from single_instance import SingleInstance
    instance=SingleInstance()
    if not instance.primary:
        instance.close();return
    try:
        _run_primary_app(instance)
    finally:instance.close()


def _run_primary_app(instance):
    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    apply_theme(root, root.winfo_fpixels('1i') / 96)
    root._hocvet_theme_applied = True
    try:
        app = HocVetApp(root)
    except (OSError, ValueError, TypeError) as error:
        messagebox.showerror('Không thể mở dữ liệu Học Vẹt',
            f'Không thể đọc thư viện hoặc bản dự phòng. Dữ liệu được giữ nguyên.\n\n{error}', parent=root)
        root.destroy()
        return
    root.deiconify()
    def check_open_request():
        if app._closing:return
        if instance.requested():app._show_from_tray()
        root.after(250,check_open_request)
    root.after(250,check_open_request)
    root.mainloop()


if __name__ == "__main__":
    run_app()
