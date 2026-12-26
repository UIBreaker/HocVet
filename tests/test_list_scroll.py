"""Kiểm thử danh sách động / cuộn (list_next) và hành động khi hết hạn chờ (on_timeout)."""
import base64
import io
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from conditions import (
    detect_row_height,
    has_row_data,
    is_row_blank,
    measure_vertical_scroll,
    row_fingerprint,
    row_fingerprint_matches,
)
from core import MacroAction, MacroManager, MacroPlayer, MacroStorage, ScriptProfile


def _render_virtual_list(total_rows, scroll_top, width=320, height=290, row_h=28.75):
    """Tạo ảnh danh sách giả lập với chiều cao dòng thập phân và vùng trắng cuối danh sách."""
    img = Image.new('RGB', (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    for idx in range(total_rows):
        y1 = round(idx * row_h - scroll_top)
        y2 = round((idx + 1) * row_h - scroll_top)
        if y2 <= 0 or y1 >= height:
            continue
        # Kẻ đường phân cách và vẽ họa tiết đặc trưng riêng cho từng dòng
        draw.line([(0, y2 - 1), (width - 20, y2 - 1)], fill=(215, 215, 215))
        bar_y = max(0, y1 + 8)
        bar_y2 = min(height - 1, y1 + 18)
        if bar_y2 >= bar_y:
            for k in range(6):
                x0 = 18 + k * 34 + ((idx * 7 + k * 3) % 9)
                w = 14 + ((idx + k) % 10)
                draw.rectangle([x0, bar_y, min(width - 24, x0 + w), bar_y2], fill=(45, 55, 70))
    # Thanh cuộn dọc bên phải để kiểm tra hàm đo bỏ qua scrollbar
    draw.rectangle([width - 16, 0, width - 1, height - 1], fill=(238, 238, 238))
    thumb_y = min(height - 30, max(0, int(scroll_top / max(1, total_rows * row_h) * height)))
    draw.rectangle([width - 14, thumb_y, width - 3, thumb_y + 28], fill=(160, 160, 160))
    return img


class FakeMouse:
    def __init__(self, on_click, on_scroll):
        self.position = (0, 0)
        self._on_click = on_click
        self._on_scroll = on_scroll

    def press(self, button):
        self._on_click(self.position)

    def release(self, button):
        pass

    def scroll(self, dx, dy):
        self._on_scroll(dy)


class ListScrollTests(unittest.TestCase):
    def test_visual_helpers_detect_row_height_scroll_and_blank_rows(self):
        img50 = _render_virtual_list(50, scroll_top=0, height=345, row_h=28.75)
        detected = detect_row_height(img50)
        self.assertIsNotNone(detected)
        self.assertAlmostEqual(detected, 28.75, delta=0.5)

        scrolled = _render_virtual_list(50, scroll_top=115, height=345, row_h=28.75)
        self.assertEqual(measure_vertical_scroll(img50, scrolled), 115)
        self.assertEqual(measure_vertical_scroll(scrolled, scrolled), 0)

        img5 = _render_virtual_list(5, scroll_top=0, height=345, row_h=28.75)
        self.assertFalse(is_row_blank(img5, 0, 29))
        self.assertFalse(is_row_blank(img5, 4 * 28.75, 5 * 28.75))
        self.assertTrue(is_row_blank(img5, 5 * 28.75, 6 * 28.75))

    def test_validation_and_roundtrip_for_list_next_and_on_timeout(self):
        action = MacroAction('list_next', 0.05, x=100, y=200, width=320, height=300, row_height=28.75, scroll_steps=-1)
        wait = MacroAction('wait_window', 0.0, window_title='HIS', timeout=1.0, on_timeout='skip_loop')
        profile = ScriptProfile(name='Thanh toán cuộn', actions=[action, wait])
        MacroStorage.validate_profile(profile)
        restored = ScriptProfile.from_dict(profile.to_dict())
        self.assertEqual(restored.actions[0].to_dict(), action.to_dict())
        self.assertEqual(restored.actions[1].on_timeout, 'skip_loop')

        for bad in (
            MacroAction('list_next', 0, x=0, y=0, width=10, height=200, row_height=28),
            MacroAction('list_next', 0, x=0, y=0, width=200, height=200, row_height=4),
            MacroAction('list_next', 0, x=0, y=0, width=200, height=200, row_height=28, scroll_steps=2),
            MacroAction('wait_window', 0, window_title='HIS', timeout=1, on_timeout='invalid'),
        ):
            with self.assertRaises(ValueError):
                MacroStorage.validate_profile(ScriptProfile(actions=[bad]))

    def _run_virtual_list_case(self, total_rows, prepaid=()):
        row_h = 28.75
        height = 290
        scroll = [0]
        max_scroll = max(0, round(total_rows * row_h) - height)
        selected = [None]
        paid = set(prepaid)
        clicked_rows = []
        paid_order = []

        def on_click(pos):
            row = int((pos[1] - 200 + scroll[0]) // row_h)
            if pos[0] < 500:
                selected[0] = row
                if not clicked_rows or clicked_rows[-1] != row:
                    clicked_rows.append(row)
            else:
                if selected[0] is not None:
                    if selected[0] in paid:
                        paid.remove(selected[0])
                    else:
                        paid.add(selected[0])
                        paid_order.append(selected[0])

        def on_scroll(dy):
            scroll[0] = min(max_scroll, max(0, scroll[0] + abs(dy) * 105))

        player = MacroPlayer()
        player.mouse_controller = FakeMouse(on_click, on_scroll)

        # Dùng wait_window giả làm điều kiện kiểm tra ca hiện tại chưa thanh toán
        actions = [
            MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_steps=-1),
            MacroAction('wait_window', 0.0, window_title='UNPAID', timeout=0.02, on_timeout='skip_loop'),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=True),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=False),
        ]

        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())

        def fake_grab(bbox=None, all_screens=True):
            return _render_virtual_list(total_rows, scroll[0], width=320, height=height, row_h=row_h)

        def fake_title():
            return 'PAID' if selected[0] in paid else 'UNPAID'

        with patch('PIL.ImageGrab.grab', side_effect=fake_grab), \
                patch('conditions.foreground_title', side_effect=fake_title), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async(actions, speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))
        return outcome, clicked_rows, paid, paid_order

    def test_virtual_list_5_and_50_rows_with_prepaid_skips_and_clean_stop(self):
        outcome5, clicks5, paid5, _ = self._run_virtual_list_case(5)
        self.assertTrue(outcome5['ok'], outcome5)
        self.assertFalse(outcome5['aborted'])
        self.assertEqual(clicks5, list(range(5)))
        self.assertEqual(paid5, set(range(5)))

        prepaid = {0, 7, 19, 34, 49}
        outcome50, clicks50, paid50, paid_order = self._run_virtual_list_case(50, prepaid=prepaid)
        self.assertTrue(outcome50['ok'], outcome50)
        self.assertFalse(outcome50['aborted'])
        self.assertEqual(clicks50, list(range(50)))
        self.assertEqual(paid50, set(range(50)))
        self.assertEqual(set(paid_order), set(range(50)) - prepaid)

    def test_wait_stop_ok_ends_cleanly_without_error(self):
        player = MacroPlayer()
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())
        action = MacroAction('wait_window', 0.0, window_title='KHONG_CO', timeout=0.02, on_timeout='stop_ok')
        with patch('conditions.foreground_title', return_value='HIS'):
            player.play_async([action], speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(5))
        self.assertEqual(outcome['ok'], True)
        self.assertFalse(outcome['aborted'])
        self.assertEqual(outcome['err'], '')

    def test_exact_fit_13_rows_without_vertical_scrollbar(self):
        # Đúng trường hợp 13 dòng khớp vừa khung, không có thanh cuộn dọc (max_scroll = 0)
        row_h = 28.75
        height = round(13 * row_h)
        scroll = [0]
        clicked_rows = []
        player = MacroPlayer()
        player.mouse_controller = FakeMouse(
            lambda pos: clicked_rows.append(int((pos[1] - 200) // row_h)) if (not clicked_rows or clicked_rows[-1] != int((pos[1] - 200) // row_h)) else None,
            lambda dy: None,  # Không có thanh cuộn dọc nên scrollTop luôn = 0
        )
        action = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_steps=-1)
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())
        img13 = _render_virtual_list(13, 0, width=320, height=height, row_h=row_h)
        with patch('PIL.ImageGrab.grab', return_value=img13), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async([action], speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(clicked_rows, list(range(13)))

    def test_list_next_holds_click_firmly_waits_for_load_and_supports_double_click(self):
        waits = []
        events = []

        class RecordingMouse:
            def __init__(self):
                self.position = (0, 0)
            def press(self, button):
                events.append(('press', self.position))
            def release(self, button):
                events.append(('release', self.position))
            def scroll(self, dx, dy):
                events.append(('scroll', dy))

        def fake_wait(seconds):
            waits.append(seconds)
            events.append(('wait', seconds))
            return False

        player = MacroPlayer()
        player.mouse_controller = RecordingMouse()
        img5 = _render_virtual_list(5, 0, width=320, height=290, row_h=28.75)

        # Mặc định (click_count=None) tự nâng cấp lên nhấp đúp 2 lần cho HIS + chờ nạp dữ liệu 0.28s
        default_act = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=290, row_height=28.75, scroll_steps=-1)
        with patch('PIL.ImageGrab.grab', return_value=img5), \
                patch.object(player._abort_event, 'wait', side_effect=fake_wait):
            player._execute_list_next(default_act, 1)
        self.assertEqual(
            [e[0] for e in events],
            ['wait', 'press', 'wait', 'release', 'wait', 'press', 'wait', 'release', 'wait'],
        )
        self.assertEqual(waits, [0.04, 0.055, 0.065, 0.055, 0.28])

        # Chế độ bấm 1 lần (click_count=1)
        events.clear(); waits.clear(); player._list_state.clear()
        single = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=290, row_height=28.75, scroll_steps=-1, click_count=1)
        with patch('PIL.ImageGrab.grab', return_value=img5), \
                patch.object(player._abort_event, 'wait', side_effect=fake_wait):
            player._execute_list_next(single, 1)
        self.assertEqual([e[0] for e in events], ['wait', 'press', 'wait', 'release', 'wait'])
        self.assertEqual(waits, [0.04, 0.06, 0.18])

        # Chế độ kích hoạt popup + nhấp đúp (click_count=3) và lưu/đọc lại qua MacroStorage
        events.clear(); waits.clear(); player._list_state.clear()
        triple = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=290, row_height=28.75, scroll_steps=-1, click_count=3)
        MacroStorage.validate_profile(ScriptProfile(actions=[triple]))
        self.assertEqual(MacroAction.from_dict(triple.to_dict()).click_count, 3)
        with patch('PIL.ImageGrab.grab', return_value=img5), \
                patch.object(player._abort_event, 'wait', side_effect=fake_wait):
            player._execute_list_next(triple, 1)
        self.assertEqual(
            [e[0] for e in events],
            ['wait', 'press', 'wait', 'release', 'wait', 'press', 'wait', 'release', 'wait', 'press', 'wait', 'release', 'wait'],
        )
        self.assertEqual(waits, [0.04, 0.05, 0.11, 0.055, 0.065, 0.055, 0.28])

    def test_auto_scroll_falls_back_to_focus_wheel_and_keyboard_down_on_stubborn_his(self):
        """Mô phỏng HIS thực tế (BVST 6.0): bỏ qua cuộn chuột hoàn toàn -> tự chuyển sang phím ↓ và đi hết 25 dòng."""
        row_h = 28.75
        height = 290
        total_rows = 25
        scroll = [0]
        max_scroll = round(total_rows * row_h) - height
        focused = [False]
        clicked_rows = []
        down_presses = [0]

        class StubbornKeyboard:
            def press(self, key):
                if focused[0] and getattr(key, 'name', '') == 'down':
                    down_presses[0] += 1
                    scroll[0] = min(max_scroll, scroll[0] + round(row_h))
            def release(self, key):
                pass

        def on_click(pos):
            focused[0] = True
            row = int((pos[1] - 200 + scroll[0]) // row_h)
            if not clicked_rows or clicked_rows[-1] != row:
                clicked_rows.append(row)

        player = MacroPlayer()
        # Con lăn chuột hoàn toàn vô tác dụng (no-op) như nhiều lưới DevExpress/HIS
        player.mouse_controller = FakeMouse(on_click, lambda dy: None)
        player.keyboard_controller = StubbornKeyboard()
        action = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_steps=-1)

        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())
        with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: _render_virtual_list(total_rows, scroll[0], width=320, height=height, row_h=row_h)), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async([action], speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(clicked_rows, list(range(total_rows)))
        self.assertGreater(down_presses[0], 0)
        self.assertEqual(player._list_scroll_method.get(1), 'keys')

    def test_scrollbar_button_mode_clicks_arrow_and_validates(self):
        row_h = 28.75
        height = 290
        total_rows = 20
        scroll = [0]
        max_scroll = round(total_rows * row_h) - height
        clicked_rows = []
        sb_clicks = [0]

        def on_click(pos):
            if pos == (412, 480):
                sb_clicks[0] += 1
                scroll[0] = min(max_scroll, scroll[0] + round(row_h))
            else:
                row = int((pos[1] - 200 + scroll[0]) // row_h)
                if not clicked_rows or clicked_rows[-1] != row:
                    clicked_rows.append(row)

        action = MacroAction(
            'list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h,
            scroll_steps=-1, scroll_mode='scrollbar', scroll_x=412, scroll_y=480,
        )
        MacroStorage.validate_profile(ScriptProfile(actions=[action]))
        restored = MacroAction.from_dict(action.to_dict())
        self.assertEqual((restored.scroll_mode, restored.scroll_x, restored.scroll_y), ('scrollbar', 412, 480))
        with self.assertRaises(ValueError):
            MacroStorage.validate_profile(ScriptProfile(actions=[
                MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_mode='scrollbar')
            ]))

        player = MacroPlayer()
        player.mouse_controller = FakeMouse(on_click, lambda dy: None)
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())
        with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: _render_virtual_list(total_rows, scroll[0], width=320, height=height, row_h=row_h)), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async([action], speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(clicked_rows, list(range(total_rows)))
        self.assertGreater(sb_clicks[0], 0)

    def test_list_next_replaces_selected_click_pair_sets_loop_zero_and_reorders(self):
        import tkinter as tk
        from tkinter import ttk
        import ui

        parent = Path(__file__).resolve().parent.parent / 'build' / 'test-list-scroll'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            root = tk.Tk()
            root.withdraw()
            try:
                with patch.object(MacroManager, 'start_global_hotkeys'), \
                        patch.object(MacroStorage, 'default_library_path', return_value=str(Path(tmp) / 'lib.json')), \
                        patch.object(ui.HocVetApp, '_setup_system_tray'):
                    app = ui.HocVetApp(root)
                app.manager.list_next_installed = True
                app._sync_list_next_extension()
                profile = ScriptProfile(
                    name='Thanh toán KSK',
                    loop_count=1,
                    actions=[
                        MacroAction('mouse_click', 0.1, x=220, y=505, button='left', pressed=True),
                        MacroAction('mouse_click', 0.01, x=220, y=505, button='left', pressed=False),
                        MacroAction('mouse_click', 0.2, x=900, y=700, button='left', pressed=True),
                        MacroAction('mouse_click', 0.01, x=900, y=700, button='left', pressed=False),
                    ],
                )
                app.manager.profiles = [profile]
                app.manager.active_profile_id = profile.id
                app._refresh_profile_deck()
                app._refresh_action_tree()

                # Chọn bước #01 (bấm vào ĐIỂU LEM) rồi bấm + Danh sách tự chạy
                app.tree.selection_set('0')
                sample = _render_virtual_list(13, 0, width=320, height=374, row_h=28.75)
                buf = io.BytesIO()
                sample.save(buf, format='PNG')
                encoded = base64.b64encode(buf.getvalue()).decode('ascii')

                app._cmd_add_condition('list_next')
                dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                with patch('screen_capture.capture_region', side_effect=lambda r, cb: cb((120, 220, encoded))), \
                        patch.object(root, 'after', side_effect=lambda ms, fn: fn()):
                    btn = next(
                        b for frame in dialog.body.winfo_children() if isinstance(frame, ttk.Frame)
                        for b in frame.winfo_children() if isinstance(b, ttk.Button) and 'Chụp vùng' in b.cget('text')
                    )
                    btn.invoke()
                save = next(b for b in dialog.footer.winfo_children() if isinstance(b, ttk.Button) and b.cget('text') == 'Lưu điều kiện')
                save.invoke()

                # Cú bấm press+release cũ bị thay thế gọn bằng 1 bước list_next và tự đặt loop_count=0
                self.assertEqual([a.action_type for a in profile.actions], ['list_next', 'mouse_click', 'mouse_click'])
                self.assertEqual(profile.loop_count, 0)
                self.assertEqual(app.loop_count_var.get(), '0')

                # Kiểm tra đổi thứ tự xuống rồi lên giữ nguyên cặp bấm chuột
                app.tree.selection_set('0')
                app._cmd_move_action(1)
                self.assertEqual([a.action_type for a in profile.actions], ['mouse_click', 'mouse_click', 'list_next'])
                app._cmd_move_action(-1)
                self.assertEqual([a.action_type for a in profile.actions], ['list_next', 'mouse_click', 'mouse_click'])

                # Xóa cú bấm chuột xóa trọn cặp press+release (kể cả lệch 1px khi nhả tay)
                profile.actions[2].x += 1
                profile.actions[2].y += 1
                app.tree.selection_set('1')
                app._cmd_delete_selected_action()
                self.assertEqual([a.action_type for a in profile.actions], ['list_next'])

                # Không chọn sẵn dòng nào: vẫn tự phát hiện và thay thế cú bấm nằm trong khung danh sách
                profile.actions = [
                    MacroAction('mouse_click', 0.1, x=220, y=300, button='left', pressed=True),
                    MacroAction('mouse_click', 0.01, x=221, y=301, button='left', pressed=False),
                    MacroAction('mouse_click', 0.2, x=900, y=700, button='left', pressed=True),
                    MacroAction('mouse_click', 0.01, x=900, y=700, button='left', pressed=False),
                ]
                app._refresh_action_tree()
                app.tree.selection_remove(app.tree.selection())
                app._cmd_add_condition('list_next')
                dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                with patch('screen_capture.capture_region', side_effect=lambda r, cb: cb((120, 220, encoded))), \
                        patch.object(root, 'after', side_effect=lambda ms, fn: fn()):
                    btn = next(
                        b for frame in dialog.body.winfo_children() if isinstance(frame, ttk.Frame)
                        for b in frame.winfo_children() if isinstance(b, ttk.Button) and 'Chụp vùng' in b.cget('text')
                    )
                    btn.invoke()
                save = next(b for b in dialog.footer.winfo_children() if isinstance(b, ttk.Button) and b.cget('text') == 'Lưu điều kiện')
                save.invoke()
                self.assertEqual([a.action_type for a in profile.actions], ['list_next', 'mouse_click', 'mouse_click'])
                self.assertEqual(profile.actions[1].x, 900)
            finally:
                root.destroy()

    def test_list_next_dialog_adds_and_edits_action(self):
        import tkinter as tk
        from tkinter import ttk
        import ui

        parent = Path(__file__).resolve().parent.parent / 'build' / 'test-list-scroll'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            root = tk.Tk()
            root.withdraw()
            try:
                with patch.object(MacroManager, 'start_global_hotkeys'), \
                        patch.object(MacroStorage, 'default_library_path', return_value=str(Path(tmp) / 'lib.json')), \
                        patch.object(ui.HocVetApp, '_setup_system_tray'):
                    app = ui.HocVetApp(root)
                app.manager.list_next_installed = True
                app._sync_list_next_extension()
                profile = ScriptProfile(name='Test List', actions=[MacroAction('key_press', 0, key='a')])
                app.manager.profiles = [profile]
                app.manager.active_profile_id = profile.id
                app._refresh_profile_deck()

                sample = _render_virtual_list(15, 0, width=320, height=290, row_h=28.75)
                buf = io.BytesIO()
                sample.save(buf, format='PNG')
                encoded = base64.b64encode(buf.getvalue()).decode('ascii')

                app._cmd_add_condition('list_next')
                dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                with patch('screen_capture.capture_region', side_effect=lambda r, cb: cb((120, 220, encoded))), \
                        patch.object(root, 'after', side_effect=lambda ms, fn: fn()):
                    btn = next(
                        b for frame in dialog.body.winfo_children() if isinstance(frame, ttk.Frame)
                        for b in frame.winfo_children() if isinstance(b, ttk.Button) and 'Chụp vùng' in b.cget('text')
                    )
                    btn.invoke()
                save = next(b for b in dialog.footer.winfo_children() if isinstance(b, ttk.Button) and b.cget('text') == 'Lưu điều kiện')
                save.invoke()

                self.assertEqual(profile.actions[-1].action_type, 'list_next')
                self.assertEqual((profile.actions[-1].x, profile.actions[-1].y), (120, 220))
                self.assertEqual((profile.actions[-1].width, profile.actions[-1].height), (320, 290))
                self.assertAlmostEqual(profile.actions[-1].row_height, 28.75, delta=0.5)
                self.assertEqual(profile.actions[-1].scroll_steps, -1)
            finally:
                root.destroy()

    def test_has_row_data_rejects_empty_grid_dividers_and_horizontal_scrollbar(self):
        # Dòng có dữ liệu thật -> True; khoảng trắng, đường kẻ cột trống, thanh cuộn ngang -> False
        img5 = _render_virtual_list(5, 0, width=320, height=290, row_h=28.75)
        self.assertTrue(has_row_data(img5, 0, 29))
        self.assertFalse(has_row_data(img5, 5 * 28.75, 6 * 28.75))

        empty_grid = Image.new('RGB', (360, 30), (255, 255, 255))
        draw_eg = ImageDraw.Draw(empty_grid)
        for vx in (90, 210, 300):
            draw_eg.line([(vx, 0), (vx, 29)], fill=(180, 180, 180))
        self.assertFalse(has_row_data(empty_grid, 0, 30))

        hscroll = Image.new('RGB', (360, 30), (242, 242, 242))
        ImageDraw.Draw(hscroll).rectangle([20, 8, 280, 20], fill=(165, 165, 165))
        self.assertFalse(has_row_data(hscroll, 0, 30))

    def test_row_fingerprint_tracks_same_row_across_scroll_and_distinguishes_similar_rows(self):
        from PIL import ImageFont

        font = ImageFont.load_default()
        row_h = 28.75
        img0 = _render_virtual_list(20, scroll_top=0, width=320, height=290, row_h=row_h)
        img1 = _render_virtual_list(20, scroll_top=125, width=320, height=290, row_h=row_h)

        # Cùng dòng 7 trước và sau khi cuộn 125px (lệch thập phân) phải khớp nhau
        fp_before = row_fingerprint(img0, 7 * row_h, 8 * row_h)
        fp_after = row_fingerprint(img1, 7 * row_h - 125, 8 * row_h - 125)
        self.assertTrue(row_fingerprint_matches(fp_before, fp_after))

        # Hai dòng khác nhau không được nhận nhầm
        fp_other = row_fingerprint(img0, 8 * row_h, 9 * row_h)
        self.assertFalse(row_fingerprint_matches(fp_before, fp_other))

        # Kiểm tra 2 dòng chữ cực giống nhau (như HIS thực tế: LE THI LAI vs LE THI LIEU)
        canvas = Image.new('RGB', (380, 60), (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        d.text((24, 9), '2600173995   LE THI LAI    Kham suc khoe', fill=(30, 35, 45), font=font)
        d.text((24, 39), '2600173996   LE THI LIEU   Kham suc khoe', fill=(30, 35, 45), font=font)
        fp_a = row_fingerprint(canvas, 0, 30)
        fp_b = row_fingerprint(canvas, 30, 60)
        self.assertFalse(row_fingerprint_matches(fp_a, fp_b))

        # Cùng 1 dòng khi đổi màu nền chọn (trắng -> xanh nhạt) vẫn khớp
        selected_row = Image.new('RGB', (380, 30), (227, 240, 255))
        ImageDraw.Draw(selected_row).text((24, 9), '2600173995   LE THI LAI    Kham suc khoe', fill=(15, 75, 185), font=font)
        fp_a_sel = row_fingerprint(selected_row, 0, 30)
        self.assertTrue(row_fingerprint_matches(fp_a, fp_a_sel))

    def test_list_next_skips_seen_rows_across_imprecise_scrolls_and_empty_grid_tail(self):
        # Giả lập cuộn không đều (15px, 210px gần hết trang, 45px, 90px) + phần đuôi có kẻ cột dọc trống
        row_h = 28.75
        height = 290
        total_rows = 22
        max_scroll = round(total_rows * row_h) - height
        scroll = [0]
        scroll_plan = iter([15, 45, 210, 60, 120, 20, 200, 200])
        clicked = []
        selected = [None]

        def render_with_empty_grid():
            img = _render_virtual_list(total_rows, scroll[0], width=320, height=height, row_h=row_h)
            draw = ImageDraw.Draw(img)
            # Kẻ đường chia cột suốt chiều cao khung (kể cả vùng trống bên dưới dòng cuối)
            for vx in (85, 200):
                draw.line([(vx, 0), (vx, height - 1)], fill=(200, 200, 200))
            if selected[0] is not None:
                y1 = round(selected[0] * row_h - scroll[0])
                y2 = round((selected[0] + 1) * row_h - scroll[0])
                if 0 <= y1 and y2 <= height:
                    # Giả lập tô nền xanh nhạt cho dòng đang chọn
                    region = img.crop((0, y1, 300, y2))
                    tinted = Image.eval(region, lambda p: 232 if p > 245 else p)
                    img.paste(tinted, (0, y1))
            return img

        def on_click(pos):
            row = int((pos[1] - 200 + scroll[0]) // row_h)
            selected[0] = row
            if not clicked or clicked[-1] != row:
                clicked.append(row)

        def on_scroll(dy):
            step = next(scroll_plan, 90)
            scroll[0] = min(max_scroll, scroll[0] + step)

        player = MacroPlayer()
        player.mouse_controller = FakeMouse(on_click, on_scroll)
        action = MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_steps=-1)
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())

        with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: render_with_empty_grid()), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async([action], speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))

        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(clicked, list(range(total_rows)))

    def test_list_next_handles_disappearing_rows_without_skipping(self):
        # Giả lập HIS xóa dòng vừa thanh toán (stayInList=false): dòng kế tiếp tự dồn lên vị trí cũ
        row_h = 28.75
        height = 290
        remaining = list(range(8))
        processed = []

        def render_remaining():
            img = Image.new('RGB', (320, height), (255, 255, 255))
            draw = ImageDraw.Draw(img)
            for slot, idx in enumerate(remaining):
                y1 = round(slot * row_h)
                y2 = round((slot + 1) * row_h)
                draw.line([(0, y2 - 1), (300, y2 - 1)], fill=(215, 215, 215))
                for k in range(6):
                    x0 = 18 + k * 34 + ((idx * 7 + k * 3) % 9)
                    w = 14 + ((idx + k) % 10)
                    draw.rectangle([x0, y1 + 8, min(296, x0 + w), y1 + 18], fill=(45, 55, 70))
            return img

        def on_click(pos):
            if pos[0] < 500:
                slot = int((pos[1] - 200) // row_h)
                if 0 <= slot < len(remaining):
                    cur = remaining[slot]
                    if not processed or processed[-1] != cur:
                        processed.append(cur)
            else:
                if remaining:
                    remaining.pop(0)

        player = MacroPlayer()
        player.mouse_controller = FakeMouse(on_click, lambda dy: None)
        actions = [
            MacroAction('list_next', 0.0, x=100, y=200, width=320, height=height, row_height=row_h, scroll_steps=-1),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=True),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=False),
        ]
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())

        with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: render_remaining()), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async(actions, speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))

        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(processed, list(range(8)))
        self.assertEqual(remaining, [])

    def test_list_next_recognizes_status_changed_rows_and_scrolled_back_to_top(self):
        """Mô phỏng HIS thực tế: sau thanh toán dòng đổi chữ 'Chua TT' -> 'Da TT' và danh sách bật lại đầu trang khi cuộn."""
        from PIL import ImageFont

        font = ImageFont.truetype('segoeui.ttf', 13)
        row_h = 28.75
        height = 174  # ~6 dòng/khung
        total_rows = 12
        max_scroll = round(total_rows * row_h) - height
        scroll = [0]
        paid = set()
        selected = [None]
        clicked_order = []

        def render_his():
            img = Image.new('RGB', (420, height), (255, 255, 255))
            draw = ImageDraw.Draw(img)
            for idx in range(total_rows):
                y1 = round(idx * row_h - scroll[0])
                y2 = round((idx + 1) * row_h - scroll[0])
                if y2 <= 0 or y1 >= height:
                    continue
                bg = (225, 240, 255) if selected[0] == idx else ((235, 250, 235) if idx in paid else (255, 255, 255))
                fg = (15, 75, 185) if selected[0] == idx else ((20, 110, 40) if idx in paid else (30, 35, 45))
                draw.rectangle([0, max(0, y1), 395, min(height, y2)], fill=bg)
                draw.line([(0, y2 - 1), (395, y2 - 1)], fill=(215, 215, 215))
                status = 'Da TT  ' if idx in paid else 'Chua TT'
                draw.text((22, y1 + 6), f'26001739{idx:02d}   NGUYEN VAN {idx:02d}   {status}', fill=fg, font=font)
            return img

        def on_click(pos):
            if pos[0] < 550:
                row = int((pos[1] - 200 + scroll[0]) // row_h)
                selected[0] = row
                if not clicked_order or clicked_order[-1] != row:
                    clicked_order.append(row)
            else:
                if selected[0] is not None:
                    paid.add(selected[0])
                    # Giả lập HIS nhảy ngược thanh cuộn lên đầu trang sau khi xử lý xong dòng #6
                    if selected[0] == 6:
                        scroll[0] = 0

        def on_scroll(dy):
            scroll[0] = min(max_scroll, scroll[0] + 85)

        player = MacroPlayer()
        player.smooth_mouse = False
        player.mouse_controller = FakeMouse(on_click, on_scroll)
        actions = [
            MacroAction('list_next', 0.0, x=100, y=200, width=420, height=height, row_height=row_h, scroll_steps=-1),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=True),
            MacroAction('mouse_click', 0.0, x=700, y=600, button='left', pressed=False),
        ]
        done = threading.Event()
        outcome = {}
        player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())

        with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: render_his()), \
                patch.object(player._abort_event, 'wait', return_value=False):
            player.play_async(actions, speed=10.0, loop_count=0, loop_delay=0.0)
            self.assertTrue(done.wait(10))

        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(clicked_order, list(range(total_rows)))
        self.assertEqual(paid, set(range(total_rows)))

    def test_preselected_bold_row1_and_user_manual_scroll_never_cancel_paid_rows(self):
        """Tái hiện đúng 2 video lỗi HIS (204353 & 205116222):
        1) Dòng 1 được chọn sẵn bằng chữ xanh IN ĐẬM (segoeuib.ttf) -> mất chọn thành chữ thường không bị bấm lại hủy TT.
        2) Người dùng tạm dừng bằng di chuyển chuột rồi tự cuộn tay lệch pha (+22px) -> tiếp tục không bấm lại các dòng đã TT.
        """
        from PIL import ImageFont

        font_reg = ImageFont.truetype('segoeui.ttf', 13)
        font_bold = ImageFont.truetype('segoeuib.ttf', 13)
        row_h = 28.75
        names = [
            'ĐIỂU LEM', 'BÙI VĂN THƯƠNG', 'NGUYỄN THỊ THÚY', 'TRẦN THỊ THÙY LINH',
            'TRẦN THỊ THANH', 'BÙI THỊ TỪ', 'NGÔ TIẾN THÀNH', 'LÊ THỊ MAI',
            'PHẠM VĂN HÙNG', 'VÕ THỊ LAN', 'ĐẶNG MINH TUẤN', 'HOÀNG THỊ HỒNG',
            'PHAN QUỐC BẢO', 'TRỊNH THỊ HOA', 'HỒ THỊ AN', 'HUỲNH THANH BÌNH',
        ]

        def run_his_case(total_rows, height, manual_scroll_after_row=None):
            max_scroll = max(0, round(total_rows * row_h) - height)
            scroll = [0]
            paid = set()
            selected = [0]  # HIS chọn sẵn dòng 1 (ĐIỂU LEM) bằng chữ IN ĐẬM trước khi bấm Chạy!
            clicked_order = []
            cancelled = []

            def render_his():
                img = Image.new('RGB', (420, height), (255, 255, 255))
                draw = ImageDraw.Draw(img)
                for idx in range(total_rows):
                    y1 = round(idx * row_h - scroll[0])
                    y2 = round((idx + 1) * row_h - scroll[0])
                    if y2 <= 0 or y1 >= height:
                        continue
                    is_sel = (selected[0] == idx)
                    bg = (225, 240, 255) if is_sel else (255, 255, 255)
                    draw.rectangle([0, max(0, y1), 395, min(height, y2)], fill=bg)
                    draw.line([(0, y2 - 1), (395, y2 - 1)], fill=(215, 215, 215))
                    # Cột mã giữ chữ thường, cột họ tên in đậm xanh khi được chọn (đúng như giao diện HIS thật).
                    draw.text((16, y1 + 6), f'26001736{idx:02d}', fill=(40, 45, 55), font=font_reg)
                    draw.text(
                        (108, y1 + 6), names[idx],
                        fill=(15, 75, 185) if is_sel else (30, 35, 45),
                        font=font_bold if is_sel else font_reg,
                    )
                    draw.text((295, y1 + 6), 'Khám sức khỏe', fill=(60, 65, 75), font=font_reg)
                return img

            def on_click(pos):
                if pos[0] < 600:
                    row = int((pos[1] - 200 + scroll[0]) // row_h)
                    selected[0] = row
                    if not clicked_order or clicked_order[-1] != row:
                        clicked_order.append(row)
                else:
                    # Mô phỏng nút Thanh toán / Hủy thanh toán dùng chung 1 tọa độ (1118, 986)!
                    cur = selected[0]
                    if cur in paid:
                        paid.remove(cur)
                        cancelled.append(cur)
                    else:
                        paid.add(cur)
                        if manual_scroll_after_row is not None and cur == manual_scroll_after_row:
                            # Mô phỏng người dùng di chuột tạm dừng rồi cuộn tay lệch pha +22px!
                            scroll[0] = min(max_scroll, scroll[0] + 22)

            def on_scroll(dy):
                scroll[0] = min(max_scroll, scroll[0] + 85)

            player = MacroPlayer()
            player.smooth_mouse = False
            player.mouse_controller = FakeMouse(on_click, on_scroll)
            actions = [
                MacroAction('list_next', 0.0, x=100, y=200, width=420, height=height, row_height=row_h, scroll_steps=-1),
                MacroAction('mouse_click', 0.0, x=1118, y=986, button='left', pressed=True),
                MacroAction('mouse_click', 0.0, x=1118, y=986, button='left', pressed=False),
            ]
            done = threading.Event()
            outcome = {}
            player.on_finished = lambda ok, aborted: (outcome.update(ok=ok, aborted=aborted, err=player.last_error), done.set())
            with patch('PIL.ImageGrab.grab', side_effect=lambda bbox=None, all_screens=True: render_his()), \
                    patch.object(player._abort_event, 'wait', return_value=False):
                player.play_async(actions, speed=10.0, loop_count=0, loop_delay=0.0)
                self.assertTrue(done.wait(10))
            return outcome, clicked_order, paid, cancelled

        # Kịch bản 1 (204353.mp4): 7 BN vừa khung, ĐIỂU LEM được chọn sẵn chữ IN ĐẬM -> 7/7 Đã TT, 0 hủy!
        out7, clicks7, paid7, cancel7 = run_his_case(7, height=403)
        self.assertTrue(out7['ok'], out7)
        self.assertEqual(clicks7, list(range(7)))
        self.assertEqual(paid7, set(range(7)))
        self.assertEqual(cancel7, [])

        # Kịch bản 2 (205116222.mp4): 16 BN (~14 dòng/khung), ĐIỂU LEM in đậm + người dùng cuộn tay lệch pha +22px sau BN #8 -> 16/16 Đã TT, 0 hủy!
        out16, clicks16, paid16, cancel16 = run_his_case(16, height=403, manual_scroll_after_row=8)
        self.assertTrue(out16['ok'], out16)
        self.assertEqual(clicks16, list(range(16)))
        self.assertEqual(paid16, set(range(16)))
        self.assertEqual(cancel16, [])

    def test_list_next_extension_gating_and_screen_simulation_preview(self):
        import tkinter as tk
        import ui

        parent = Path(__file__).resolve().parent.parent / 'build' / 'test-list-scroll'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            root = tk.Tk()
            root.withdraw()
            try:
                lib_path = str(Path(tmp) / 'lib.json')
                with patch.object(MacroManager, 'start_global_hotkeys'), \
                        patch.object(MacroStorage, 'default_library_path', return_value=lib_path), \
                        patch.object(ui.HocVetApp, '_setup_system_tray'):
                    app = ui.HocVetApp(root)

                # Mặc định: 4 tab chính, Tiện ích mở rộng nằm trong tab Chi tiết / sửa bước (không có Hỗ trợ ĐK KCB HIS).
                tab_labels = [app.tabs.tab(t, 'text') for t in app.tabs.tabs()]
                self.assertEqual(len(tab_labels), 4)
                self.assertNotIn('Tính năng mở rộng', tab_labels)
                self.assertNotIn('Tiện ích mở rộng', tab_labels)
                self.assertIn('Tiện ích mở rộng', app.btn_extensions_drawer.cget('text'))
                self.assertFalse(app.manager.list_next_installed)
                self.assertEqual(app.btn_list_next.winfo_manager(), '')

                # Mở cửa sổ bung ra Tiện ích mở rộng từ tab Chi tiết / sửa bước và nhấn + để thêm tiện ích.
                app._toggle_extensions_drawer(True)
                self.assertTrue(app._extensions_open)
                self.assertIsNotNone(app.extensions_window)
                self.assertEqual(app.extensions_window.state(), 'normal')
                ext = app.extensions
                self.assertFalse(hasattr(ext, 'install'))  # Đã bỏ thẻ Hỗ trợ ĐK KCB HIS
                self.assertEqual(ext._action_widgets['list_next'].cget('text'), '+')
                self.assertEqual(ext._action_widgets['wait_window'].cget('text'), '+')
                ext._toggle_extension('list_next', True)
                self.assertTrue(app.manager.list_next_installed)
                self.assertNotEqual(app.btn_list_next.winfo_manager(), '')
                self.assertEqual(ext._action_widgets['list_next'].cget('text'), '⋮')
                ext._toggle_extension('wait_window', True)
                self.assertTrue(app.manager.wait_window_installed)
                self.assertNotEqual(app.btn_wait_window.winfo_manager(), '')
                reloaded = MacroManager(lib_path)
                self.assertTrue(reloaded.list_next_installed)
                self.assertTrue(reloaded.wait_window_installed)
                # Kiểm tra chuyển sang tab Đã cài đặt và đóng cửa sổ tiện ích
                ext._set_tab('installed')
                self.assertIn('list_next', ext._action_widgets)
                app._toggle_extensions_drawer(False)
                self.assertEqual(app.extensions_window.state(), 'withdrawn')

                # Kiểm tra ảnh mô phỏng màn hình chi tiết + xem thử đường đi trong Luồng thao tác
                profile = ScriptProfile(
                    name='Mô phỏng HIS',
                    actions=[
                        MacroAction('list_next', 0.0, x=120, y=220, width=320, height=290, row_height=28.75, scroll_steps=-1),
                        MacroAction('mouse_click', 0.2, x=1212, y=972, button='left', pressed=True),
                        MacroAction('mouse_click', 0.05, x=1212, y=973, button='left', pressed=False),
                        MacroAction('mouse_click', 0.2, x=1104, y=689, button='left', pressed=True),
                        MacroAction('mouse_click', 0.05, x=1105, y=689, button='left', pressed=False),
                    ],
                )
                app.manager.profiles = [profile]
                app.manager.active_profile_id = profile.id
                app._refresh_profile_deck()
                app._refresh_action_tree()
                root.update()

                # Có đủ marker vùng danh sách (scr_0), 2 điểm bấm (scr_1, scr_3), nhãn độ phân giải và chạy thử đường đi
                self.assertTrue(app.screen_preview.find_withtag('scr_0'))
                self.assertTrue(app.screen_preview.find_withtag('scr_1'))
                self.assertTrue(app.screen_preview.find_withtag('scr_3'))
                self.assertIn('×', app.screen_res_badge.cget('text'))
                app._toggle_screen_simulation()
                self.assertTrue(app._sim_running)
                self.assertTrue(app.screen_preview.find_withtag('sim_cursor'))
                app._stop_screen_simulation()
                self.assertFalse(app._sim_running)
                app.tree.selection_set('1')
                app._update_detail_hint()
                self.assertIn('(1212, 972)', app.screen_preview_info.cget('text'))

                # Gỡ tiện ích -> ẩn lại nút
                app._set_list_next_installed(False)
                self.assertEqual(app.btn_list_next.winfo_manager(), '')
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
