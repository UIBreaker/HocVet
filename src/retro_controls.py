"""Thanh gạt tốc độ kiểu phần cứng bàn phím cơ với khấc & âm tick."""
import tkinter as tk
from ui_theme import VINTAGE_CARD_BG, VINTAGE_TEXT_MUTED, BTN_YELLOW_TOP, BTN_YELLOW_BOT


def _play_tick():
    try:
        import sound_fx
        sound_fx.play('tick')
    except Exception:
        pass


class RetroSlider(tk.Canvas):
    animations_enabled = True

    def __init__(self, parent, values, command, on_preview=None):
        height = round(50 + 8*parent.winfo_fpixels('1i')/96)
        super().__init__(parent, height=height, bg=VINTAGE_CARD_BG, highlightthickness=0,
                         takefocus=True, cursor='hand2')
        self.values = list(values)
        self.index = self.values.index(1.0) if 1.0 in self.values else 0
        self.position = float(self.index)
        self.command = command
        self.on_preview = on_preview
        self._anim_timer = None
        self._hovered = False
        self._dragging = False
        self.bind('<Configure>', lambda event: self._draw())
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<Button-1>', self._drag)
        self.bind('<B1-Motion>', self._drag)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<Left>', lambda event: self._step(-1))
        self.bind('<Right>', lambda event: self._step(1))
        self.bind('<FocusIn>', lambda event: self._draw())
        self.bind('<FocusOut>', lambda event: self._draw())
        self.bind('<Destroy>', lambda event: self._cancel_anim(), add='+')

    def _cancel_anim(self):
        if self._anim_timer:
            try:
                self.after_cancel(self._anim_timer)
            except Exception:
                pass
            self._anim_timer = None

    def _on_enter(self, event=None):
        self._hovered = True
        self._draw()

    def _on_leave(self, event=None):
        self._hovered = False
        self._draw()

    def _animate_to(self, target_pos):
        self._cancel_anim()
        start_pos = self.position
        diff = target_pos - start_pos
        if abs(diff) < 1e-3:
            self.position = target_pos
            self._draw()
            return
        steps = 10
        def glide(step=1):
            if not self.winfo_exists():
                return
            if step <= steps:
                t = step / steps
                # Cubic ease-out mượt ở 60fps
                ease = 1.0 - (1.0 - t) ** 3
                self.position = start_pos + diff * ease
                self._draw()
                self._anim_timer = self.after(15, glide, step + 1)
            else:
                self.position = target_pos
                self._draw()
                self._anim_timer = None
        glide(1)

    def set(self, value, animate=False):
        self.index = min(range(len(self.values)), key=lambda i: abs(self.values[i]-value))
        target_pos = float(self.index)
        for index, (left, right) in enumerate(zip(self.values, self.values[1:])):
            if left <= value <= right and left != right:
                target_pos = index + (value-left)/(right-left)
                break
        if animate and self.animations_enabled and abs(self.position - target_pos) > 0.05:
            self._animate_to(target_pos)
        else:
            self._cancel_anim()
            self.position = target_pos
            self._draw()

    def _step(self, offset):
        new_idx = max(0, min(len(self.values)-1, self.index+offset))
        if new_idx != self.index:
            _play_tick()
        self.index = new_idx
        target_pos = float(self.index)
        if self.animations_enabled:
            self._animate_to(target_pos)
        else:
            self._cancel_anim()
            self.position = target_pos
            self._draw()
        self.command(self.values[self.index])
        return 'break'

    def _drag(self, event):
        self._cancel_anim()
        self.focus_set()
        self._dragging = True
        frac = max(0.0, min(1.0, (event.x - 24) / max(1, self.winfo_width() - 48)))
        continuous = frac * (len(self.values) - 1)
        new_idx = max(0, min(len(self.values) - 1, round(continuous)))
        if new_idx != self.index:
            _play_tick()
        self.index = new_idx
        self.position = continuous if self.animations_enabled else float(self.index)
        self._draw()
        if self.on_preview:
            self.on_preview(self.values[self.index])

    def _release(self, event=None):
        self._dragging = False
        if self.animations_enabled and abs(self.position - float(self.index)) > 0.01:
            self._animate_to(float(self.index))
        else:
            self.position = float(self.index)
            self._draw()
        self.command(self.values[self.index])

    def _draw(self):
        self.delete('all')
        right = max(50, self.winfo_width() - 24)
        x = 24 + (right - 24) * self.position / max(1, len(self.values) - 1)
        # Rãnh phần cứng thụt sâu + thanh mức cam trán vẹt
        self.create_line(24, 20, right, 20, width=10, fill='#cfc7b6', capstyle='round')
        self.create_line(24, 20, right, 20, width=6, fill='#e6dfd1', capstyle='round')
        if x > 25:
            self.create_line(24, 20, x, 20, width=6, fill=BTN_YELLOW_TOP, capstyle='round')
        for index, value in enumerate(self.values):
            tick_x = 24 + (right - 24) * index / max(1, len(self.values) - 1)
            selected = round(self.position) == index
            passed = index < self.position
            self.create_line(tick_x, 30, tick_x, 35,
                             width=2 if selected else 1,
                             fill=BTN_YELLOW_BOT if selected else ('#e6a678' if passed else '#bdb4a2'))
            self.create_text(tick_x, 46, text=f'{value:g}×', tags=('speed_tick_label',),
                             fill=BTN_YELLOW_BOT if selected else '#5e5143',
                             font=('Segoe UI', 9, 'bold' if selected else 'normal'))
        # Núm gạt cơ học 3 lớp màu cam trán chú vẹt (+ vòng sáng mượt khi rê/kéo)
        if self._hovered or self._dragging:
            self.create_oval(x - 14, 7, x + 14, 33, fill='#f7dfc9', outline='')
        self.create_oval(x - 11, 11, x + 11, 31, fill='#bfb6a4', outline='')
        self.create_oval(x - 9, 9, x + 9, 27, fill=BTN_YELLOW_BOT, outline='#963f0c', width=1, tags=('speed_thumb',))
        self.create_oval(x - 7, 10, x + 7, 24, fill=BTN_YELLOW_TOP, outline='')
        self.create_oval(x - 2, 14, x + 2, 18, fill='#fde2cf', outline='')
        if self.focus_get() is self:
            self.create_rectangle(2, 2, max(10, self.winfo_width() - 2), int(self.cget('height')) - 3,
                                  outline=VINTAGE_TEXT_MUTED, dash=(2, 2))
