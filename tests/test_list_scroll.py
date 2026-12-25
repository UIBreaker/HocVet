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

from conditions import detect_row_height, is_row_blank, measure_vertical_scroll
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


if __name__ == '__main__':
    unittest.main()
