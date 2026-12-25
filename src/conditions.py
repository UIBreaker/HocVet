"""Điều kiện chờ trên Windows, dùng tọa độ pixel vật lý."""
import base64
import ctypes
import io
from ctypes import wintypes

from PIL import Image, ImageChops, ImageGrab, ImageStat


def foreground_title():
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    handle = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(handle)
    text = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(handle, text, len(text))
    return text.value


def decode_reference(encoded):
    raw = base64.b64decode(encoded, validate=True)
    with Image.open(io.BytesIO(raw)) as image:
        if image.width * image.height > 2_000_000:
            raise ValueError('Ảnh mẫu quá lớn; hãy chọn riêng vùng nút cần chờ.')
        return image.convert('RGB')


def image_matches(reference, screenshot, tolerance):
    if reference.size != screenshot.size:
        return False
    channels = ImageChops.difference(reference, screenshot.convert('RGB')).split()
    difference = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    changed = difference.point(lambda value: 255 if value > 24 else 0)
    return ImageStat.Stat(changed).mean[0] / 255 <= tolerance


def _content_box(width, height):
    # Bỏ thanh cuộn dọc bên phải và thanh cuộn ngang phía dưới nếu vùng chọn bao gồm chúng.
    right = max(min(width, 20), width - min(24, width // 6))
    bottom = max(min(height, 20), height - min(18, height // 10))
    return (0, 0, right, bottom)


def is_row_blank(image, y_top, y_bottom, min_stddev=4.0):
    """Nhận biết dòng trống phía dưới cuối danh sách (không có chữ/nội dung)."""
    width, height = image.size
    right = max(min(width, 20), width - min(24, width // 6))
    top = max(0, int(round(y_top)) + 3)
    bottom = min(height, int(round(y_bottom)) - 3)
    if bottom - top < 4 or right < 8:
        return True
    band = image.crop((0, top, right, bottom)).convert('L')
    return ImageStat.Stat(band).stddev[0] < min_stddev


def measure_vertical_scroll(before, after):
    """Đo chính xác số pixel danh sách vừa cuộn lên. Trả về 0 nếu đã chạm đáy, -1 nếu trượt quá khung."""
    if before.size != after.size:
        return -1
    box = _content_box(*before.size)
    g1 = before.crop(box).convert('L')
    g2 = after.crop(box).convert('L')
    cw, ch = g1.size
    zero_diff = ImageStat.Stat(ImageChops.difference(g1, g2)).mean[0]
    if zero_diff <= 1.5:
        return 0
    min_overlap = max(20, ch // 4)
    max_shift = ch - min_overlap
    if max_shift < 2:
        return -1
    # Quét từng pixel (step=1): chữ mảnh 1px sẽ lệch hẳn nếu bỏ qua bước lẻ và nhảy nhầm sang bội số chiều cao dòng.
    best = (999.0, 0)
    for shift in range(1, max_shift + 1):
        diff = ImageStat.Stat(ImageChops.difference(
            g1.crop((0, shift, cw, ch)), g2.crop((0, 0, cw, ch - shift)))).mean[0]
        if diff < best[0]:
            best = (diff, shift)
    if best[0] < 18.0 and best[0] < zero_diff * 0.75:
        return best[1]
    return -1


def detect_row_height(image, min_row=16, max_row=80):
    """Ước lượng chiều cao 1 dòng (px) từ ảnh chụp vùng danh sách dựa trên chu kỳ lặp theo trục Y."""
    box = _content_box(*image.size)
    gray = image.crop(box).convert('L')
    cw, ch = gray.size
    if ch < min_row * 2 or cw < 12:
        return None
    left = min(24, cw // 8) if cw > 80 else 0
    if left:
        gray = gray.crop((left, 0, cw, ch))
        cw = gray.width
    rows = [gray.crop((0, y, cw, y + 1)) for y in range(ch)]
    stats = [ImageStat.Stat(row) for row in rows]
    means = [st.mean[0] for st in stats]
    stds = [st.stddev[0] for st in stats]
    # Bỏ vùng trắng phía dưới nếu danh sách ngắn hơn khung nhìn.
    active = ch
    while active > min_row * 2 and stds[active - 1] < 2.0 and abs(means[active - 1] - means[active - 2]) < 1.5:
        active -= 1
    limit = min(max_row, active // 2)
    if limit < min_row:
        return None
    def period_cost(step):
        n = active - step
        return sum(abs(means[y] - means[y + step]) + abs(stds[y] - stds[y + step]) for y in range(n)) / n
    scores = [(period_cost(p), p) for p in range(min_row, limit + 1)]
    best_cost = min(cost for cost, _ in scores)
    # Chọn chu kỳ cơ bản nhỏ nhất gần mức cực tiểu (tránh nhầm sang 2× chiều cao dòng).
    p0 = next(p for cost, p in scores if cost <= best_cost * 1.15 + 0.5)
    # Tinh chỉnh số thập phân qua nhiều dòng lặp để tránh trôi tọa độ khi cuộn 50+ dòng.
    k = max(2, min(10, (active // p0) - 1))
    if k >= 2 and k * p0 + k < active:
        lo = max(k * min_row, k * p0 - k)
        hi = min(active - 4, k * p0 + k)
        best_span = min(range(lo, hi + 1), key=period_cost)
        return round(best_span / k, 2)
    return float(p0)


def condition_check(action):
    if action.action_type == 'wait_window':
        return lambda: action.window_title.casefold() in foreground_title().casefold()
    reference = decode_reference(action.image)
    bbox = (action.x, action.y, action.x + reference.width, action.y + reference.height)
    return lambda: image_matches(reference, ImageGrab.grab(bbox=bbox, all_screens=True), action.tolerance)
