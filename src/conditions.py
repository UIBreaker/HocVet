"""Điều kiện chờ trên Windows, dùng tọa độ pixel vật lý."""
import base64
import ctypes
import io
from ctypes import wintypes

from PIL import Image, ImageChops, ImageFilter, ImageGrab, ImageStat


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


def _row_band(image, y_top, y_bottom):
    width, height = image.size
    left = min(20, width // 12) if width > 120 else 0
    right = max(left + 20, width - min(24, width // 6))
    top = max(0, int(round(y_top)) + 3)
    bottom = min(height, int(round(y_bottom)) - 3)
    if bottom - top < 4 or right - left < 8:
        return None
    return image.crop((left, top, right, bottom)).convert('L')


def has_row_data(image, y_top, y_bottom, min_stddev=4.5):
    """Kiểm tra dòng có chữ/dữ liệu thật hay không (loại khoảng trắng, đường kẻ cột trống, thanh cuộn ngang)."""
    band = _row_band(image, y_top, y_bottom)
    if band is None:
        return False
    bw, bh = band.size
    if ImageStat.Stat(band).stddev[0] < min_stddev:
        return False
    hist = band.histogram()
    bg = max(range(256), key=hist.__getitem__)
    ink = band.point(lambda p: 255 if abs(p - bg) >= 24 else 0).histogram()[255]
    if ink < 20:
        return False
    # Chữ/nội dung thật luôn có đồng thời biên ngang và biên dọc (kẻ cột chỉ có biên ngang, thanh cuộn chỉ có biên dọc).
    hdiff = ImageChops.difference(band.crop((0, 0, bw - 1, bh)), band.crop((1, 0, bw, bh)))
    vdiff = ImageChops.difference(band.crop((0, 0, bw, bh - 1)), band.crop((0, 1, bw, bh)))
    return sum(hdiff.histogram()[24:]) >= 24 and sum(vdiff.histogram()[24:]) >= 18


def is_row_blank(image, y_top, y_bottom, min_stddev=4.5):
    """Nhận biết dòng trống phía dưới cuối danh sách (không có chữ/nội dung)."""
    return not has_row_data(image, y_top, y_bottom, min_stddev=min_stddev)


def _mask_bins8(mask):
    w, h = mask.size
    step = max(1, w // 8)
    return tuple(
        mask.crop((i * step, 0, w if i == 7 else min(w, (i + 1) * step), h)).histogram()[255]
        for i in range(8)
    )


def row_fingerprint(image, y_top, y_bottom):
    """Tạo dấu vân tay nét chữ của 1 dòng để nhận biết dòng đã thao tác kể cả sau khi cuộn."""
    band = _row_band(image, y_top, y_bottom)
    if band is None:
        return None
    hist = band.histogram()
    bg = max(range(256), key=hist.__getitem__)
    # Ngưỡng thích nghi theo độ tương phản dòng để giữ nguyên nét chữ khi đổi màu nền/chữ chọn.
    peak = max((abs(v - bg) for v, c in enumerate(hist) if c >= 4), default=0)
    if peak < 24:
        return None
    thr = max(24, int(peak * 0.28))
    mask = band.point(lambda p: 255 if abs(p - bg) >= thr else 0)
    ink = mask.histogram()[255]
    if ink < 16:
        return None
    bbox = mask.getbbox() or (0, 0, mask.width, mask.height)
    return (mask, ink, bbox[0], bbox[2], _mask_bins8(mask))


def _mask_matches(m1, m2, max_mismatch=0.015, max_diff_px=14, ink1=None, ink2=None):
    w = min(m1.width, m2.width)
    h = min(m1.height, m2.height)
    if w < 8 or h < 4:
        return False
    if m1.size != (w, h):
        m1 = m1.crop((0, 0, w, h))
        ink1 = None
    if m2.size != (w, h):
        m2 = m2.crop((0, 0, w, h))
        ink2 = None
    if ink1 is None:
        ink1 = m1.histogram()[255]
    if ink2 is None:
        ink2 = m2.histogram()[255]
    if min(ink1, ink2) < 12:
        return False
    if abs(ink1 - ink2) > max(60, int(0.18 * max(ink1, ink2))):
        return False
    for dy in (0, -1, 1, -2, 2, -3, 3):
        if abs(dy) >= h - 2:
            continue
        if dy == 0:
            a, b = m1, m2
        elif dy > 0:
            a, b = m1.crop((0, dy, w, h)), m2.crop((0, 0, w, h - dy))
        else:
            a, b = m1.crop((0, 0, w, h + dy)), m2.crop((0, -dy, w, h))
        diff_img = ImageChops.difference(a, b)
        diff = diff_img.histogram()[255]
        denom = max(1, (ink1 + ink2) if dy == 0 else (a.histogram()[255] + b.histogram()[255]))
        if diff <= 4:
            return True
        if diff <= max_diff_px and (diff / denom) <= max_mismatch:
            max_slot = max(
                diff_img.crop((sx, 0, min(w, sx + 12), a.height)).histogram()[255]
                for sx in range(0, w, 12)
            )
            if max_slot <= 5:
                return True
        # Cho phép viền mảnh 1px do ClearType / đổi màu nền chọn khi không có ký tự nào lệch cục bộ.
        if (diff / denom) <= 0.12:
            max_slot = max(
                diff_img.crop((sx, 0, min(w, sx + 12), a.height)).histogram()[255]
                for sx in range(0, w, 12)
            )
            if max_slot <= 6:
                chamfer = ImageChops.lighter(
                    ImageChops.subtract(a, b.filter(ImageFilter.MaxFilter(3))),
                    ImageChops.subtract(b, a.filter(ImageFilter.MaxFilter(3))),
                )
                if chamfer.histogram()[255] <= max(4, int(denom * 0.005)):
                    return True
    return False


def row_fingerprint_matches(fp1, fp2, max_mismatch=0.015, max_diff_px=14):
    """So khớp dấu vân tay 2 dòng (chịu dịch ±3px khi cuộn lẻ & đổi nền chọn, vẫn phân biệt dòng chỉ khác 1 ký tự)."""
    if not fp1 or not fp2:
        return False
    ink1, ink2 = fp1[1], fp2[1]
    if abs(ink1 - ink2) > max(60, int(0.18 * max(ink1, ink2))):
        return False
    if len(fp1) >= 5 and len(fp2) >= 5:
        b1, b2 = fp1[4], fp2[4]
        # Lọc nhanh O(1) theo phân bố nét chữ 8 cột trước khi so khớp pixel.
        if sum(abs(x - y) for x, y in zip(b1, b2)) > max(70, int(0.24 * max(ink1, ink2))):
            return False
    return _mask_matches(fp1[0], fp2[0], max_mismatch=max_mismatch, max_diff_px=max_diff_px, ink1=ink1, ink2=ink2)


def row_prefix_matches(fp1, fp2, ratio=0.5):
    """So khớp phần đầu (mã/tên) theo bề rộng nét chữ để nhận biết dòng đã xử lý dù cột trạng thái đổi chữ."""
    if not fp1 or not fp2:
        return False
    m1, m2 = fp1[0], fp2[0]
    if len(fp1) >= 5 and len(fp2) >= 5:
        # Lọc nhanh 4 cột đầu (tương ứng nửa trái dòng) trước khi crop ảnh.
        left_ink1 = sum(fp1[4][:4])
        left_ink2 = sum(fp2[4][:4])
        if min(left_ink1, left_ink2) < 20:
            return False
        if abs(left_ink1 - left_ink2) > max(36, int(0.22 * max(left_ink1, left_ink2))):
            return False
        left = min(fp1[2], fp2[2])
        right = max(fp1[3], fp2[3])
    else:
        b1, b2 = m1.getbbox(), m2.getbbox()
        if not b1 or not b2:
            return False
        left, right = min(b1[0], b2[0]), max(b1[2], b2[2])
    span = right - left
    pw = int(span * ratio)
    if pw < 32:
        return False
    x1 = min(m1.width, m2.width, left + pw)
    if x1 - left < 32:
        return False
    return _mask_matches(m1.crop((left, 0, x1, m1.height)), m2.crop((left, 0, x1, m2.height)))


def detect_row_phase(image, row_h):
    """Tìm độ lệch dọc (0 <= phase < row_h) của đường biên trên dòng đầu tiên (tâm rãnh trắng giữa các dòng)."""
    box = _content_box(*image.size)
    gray = image.crop(box).convert('L')
    cw, ch = gray.size
    if ch < row_h * 1.5 or cw < 16:
        return 0.0
    left = min(20, cw // 12) if cw > 120 else 0
    if left:
        gray = gray.crop((left, 0, cw, ch))
        cw = gray.width
    hdiff = ImageChops.difference(gray.crop((0, 0, cw - 1, ch)), gray.crop((1, 0, cw, ch)))
    scores = [sum(hdiff.crop((0, y, cw - 1, y + 1)).histogram()[20:]) for y in range(ch)]
    limit = max(1, int(round(row_h)))
    avgs = []
    for p in range(limit):
        total = 0.0
        count = 0
        k = 0
        while True:
            y = int(round(p + k * row_h))
            if y >= ch:
                break
            total += scores[y]
            count += 1
            k += 1
        avgs.append(total / count if count else float('inf'))
    min_cost = min(avgs)
    thr = min_cost + max(2.0, min_cost * 0.15)
    low = [v <= thr for v in avgs]
    # Chọn tâm của rãnh ít nét chữ rộng nhất (tuần hoàn theo chu kỳ row_h) để không lệch sang mép trên/dưới của đệm dòng.
    if all(low):
        return 0.0
    doubled = low + low
    best_start, best_len = 0, 0
    cur_start, cur_len = 0, 0
    for i, is_low in enumerate(doubled):
        if is_low:
            if cur_len == 0:
                cur_start = i
            cur_len += 1
            if cur_len > best_len and cur_len <= limit:
                best_start, best_len = cur_start, cur_len
        else:
            cur_len = 0
    if best_len == 0:
        return float(avgs.index(min_cost))
    mid = (best_start + (best_len - 1) * 0.5) % limit
    return float(mid)


def measure_vertical_scroll_signed(before, after):
    """Đo dịch chuyển dọc 2 chiều giữa 2 khung hình: >0 cuộn xuống, <0 cuộn lên, 0 đứng yên, None nhảy quá 1 trang."""
    if before.size != after.size:
        return None
    box = _content_box(*before.size)
    g1 = before.crop(box).convert('L')
    g2 = after.crop(box).convert('L')
    cw, ch = g1.size
    zero_diff = ImageStat.Stat(ImageChops.difference(g1, g2)).mean[0]
    if zero_diff <= 1.5:
        return 0
    min_overlap = max(20, ch // 6)
    max_shift = ch - min_overlap
    if max_shift < 2:
        return 0 if zero_diff <= 14.0 else None
    best_diff, best_shift = 999.0, 0
    for shift in range(1, max_shift + 1):
        # Cuộn xuống (+shift): nội dung dịch lên trên
        d_down = ImageStat.Stat(ImageChops.difference(
            g1.crop((0, shift, cw, ch)), g2.crop((0, 0, cw, ch - shift)))).mean[0]
        if d_down < best_diff:
            best_diff, best_shift = d_down, shift
        # Cuộn lên (-shift): nội dung dịch xuống dưới
        d_up = ImageStat.Stat(ImageChops.difference(
            g1.crop((0, 0, cw, ch - shift)), g2.crop((0, shift, cw, ch)))).mean[0]
        if d_up < best_diff:
            best_diff, best_shift = d_up, -shift
    if best_diff < 18.0 and best_diff < zero_diff * 0.72:
        return best_shift
    return 0 if zero_diff <= 14.0 else None


def band_unchanged_outside(before, after, y_top, y_bottom, max_diff=1.8):
    """Kiểm tra phần khung ngoài dải [y_top, y_bottom] có đứng yên hay không (xác nhận dòng không bị xóa/dồn)."""
    if before.size != after.size:
        return False
    box = _content_box(*before.size)
    g1 = before.crop(box).convert('L')
    g2 = after.crop(box).convert('L')
    cw, ch = g1.size
    t = max(0, int(round(y_top)) - 2)
    b = min(ch, int(round(y_bottom)) + 2)
    checked = 0
    diffs = []
    if t >= 12:
        diffs.append(ImageStat.Stat(ImageChops.difference(g1.crop((0, 0, cw, t)), g2.crop((0, 0, cw, t)))).mean[0])
        checked += t
    if ch - b >= 12:
        diffs.append(ImageStat.Stat(ImageChops.difference(g1.crop((0, b, cw, ch)), g2.crop((0, b, cw, ch)))).mean[0])
        checked += ch - b
    return checked >= 12 and all(d <= max_diff for d in diffs)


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
    min_overlap = max(20, ch // 8)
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
