# MY Ham Dash - CircuitPython, Matrix Portal S3 + 64x32 HUB75 P4 panel
# Settings live in secrets.py on the CIRCUITPY drive, or on the web page
# at http://<board-ip>:8080 (saving reboots the board).
# Libraries needed in lib/: adafruit_ntp, adafruit_display_text, adafruit_requests,
# adafruit_bitmap_font. Fonts: /fonts/MatrixLight6.bdf, /fonts/robotobold16.bdf, /fonts/robotobold13.bdf. Land mask: /land.py.

import time
import board
import displayio
import framebufferio
import rgbmatrix
import terminalio
import rtc
import wifi
import socketpool
import adafruit_ntp
import ssl
import adafruit_requests
from adafruit_bitmap_font import bitmap_font
from adafruit_display_text import label
import webcfg
import math
import random

try:
    from land import LAND
except ImportError:
    LAND = ["0" * 64] * 32
    print("land.py missing")

LAND_THRESHOLD = 8    # hex value from 0 to 15; 8 means at least half land
ICE_ROW = 27          # map rows from here down (about 60 S and south) are ice
ICE_GAIN = (2.4, 1.0, 1.6)   # day, night, twilight brightness for ice (tune here)
NIGHT_GAIN = 1.1             # night ocean/land: below day and twilight
TWILIGHT_GAIN = 1.5          # twilight ocean/land: between night and day

PROP_URL = "https://www.hamqsl.com/solarxml.php"
PROP_REFRESH = 1800
PROP_RETRY = 600

ISS_URL = "https://api.wheretheiss.at/v1/satellites/25544"
ISS_REFRESH = 60
ISS_RETRY = 120

WX_REFRESH = 1800
WX_RETRY = 300
KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
KP_REFRESH = 900
KP_RETRY = 300
PASS_REFRESH = 3600
PASS_RETRY = 600
PASS_NONE_WAIT = 2 * 24 * 3600   # no visible pass in the next 2 days: poll again in 2 days
DX_RETRY = 120
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
WEEKDAYS = DAYS

prop = None
next_prop_fetch = 0
iss = None
iss_alt = 420.0         # ISS altitude in km, from the position feed
next_iss_fetch = 0
wx = None
wx_key = None
next_wx_fetch = 0
kp_now = None            # latest planetary Kp (float)
next_kp_fetch = 0
iss_pass = None          # {"start": epoch, "max_el": deg, "dur": seconds}
next_pass_fetch = 0
http_session = None
dx_sock = None
dx_buf = b""
dx_next_try = 0
dx_spots = []          # (kHz float, call) newest last
web = None

try:
    SMALL_FONT = bitmap_font.load_font("/fonts/MatrixLight6.bdf")
    SMALL_LINE_H = 6
except Exception as e:
    print("small font missing, using default:", e)
    SMALL_FONT = terminalio.FONT
    SMALL_LINE_H = 8

DEFAULT_ZONES = "UTC:0,PAC:-8,EUR:1,JST:9"
# Contests: "NAME | 4SAT JUN 1800" = recurring (nth weekday of month, UTC); "NAME | 2027-06-26 18:00" = one time (UTC)
DEFAULT_CONTESTS = "FIELD DAY | 4SAT JUN 1800"
CONTEST_SECS = 27 * 3600   # Field Day runs 1800Z Sat to 2059Z Sun; show as underway until it ends
# Nets: "PRI DAY HH:MM FREQ NAME" in LOCAL time; separate with ;
DEFAULT_NETS = "2 SUN 20:00 146.520 EXAMPLE NET"

DEFAULTS = {
    "callsign": "",
    "latitude": 0.0,
    "longitude": 0.0,
    "brightness": 0.2,        # 0.01 to 1.0; keeps panel draw low on USB
    "tz_offset": 0,
    "splash_style": "graffiti",
    "splash_dwell": 12,
    "photo_dwell": 8,
    "world_zones": DEFAULT_ZONES,
    "world_style": "analog",  # "analog" dial or "digital" (hours over minutes)
    "contests": DEFAULT_CONTESTS,
    "us_dst": True,
    "dx_cluster": "",
    "nets": DEFAULT_NETS,
    "n2yo_key": "",           # free key from n2yo.com, needed for ISS passes
    "web_pass": "hamdash1",   # change this on the web page
    "SCREENS": {name: True for name, _t in webcfg.SCREEN_LABELS},
    "DWELL": {},              # per-screen seconds set on the web page; empty = webcfg.PAGE_DWELL
}

try:
    import secrets
except ImportError:
    secrets = None


def setting(name):
    if secrets is not None and hasattr(secrets, name):
        return getattr(secrets, name)
    return DEFAULTS.get(name)


# ---------- Display ----------
displayio.release_displays()

matrix = rgbmatrix.RGBMatrix(
    width=64,
    height=32,
    bit_depth=6,      # 6 bits per color channel (was 4); gives the photo real tonal range
    rgb_pins=[board.MTX_R1, board.MTX_G1, board.MTX_B1,
              board.MTX_R2, board.MTX_G2, board.MTX_B2],
    addr_pins=[board.MTX_ADDRA, board.MTX_ADDRB,
               board.MTX_ADDRC, board.MTX_ADDRD],
    clock_pin=board.MTX_CLK,
    latch_pin=board.MTX_LAT,
    output_enable_pin=board.MTX_OE,
)
display = framebufferio.FramebufferDisplay(matrix, auto_refresh=True)

BRIGHT = float(setting("brightness") or 0.2)


def screen_on(name):
    return (setting("SCREENS") or {}).get(name, True)


def dwell_for(name):
    return (setting("DWELL") or {}).get(name) or webcfg.PAGE_DWELL.get(name, 12)


def nap(seconds):
    # Sleep, but keep answering the web page and the DX cluster while waiting.
    end = time.monotonic() + seconds
    while True:
        if web is not None:
            web.poll()
        dx_service()
        left = end - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(0.1, left))


def dim(rgb):
    r = (rgb >> 16) & 0xFF
    g = (rgb >> 8) & 0xFF
    b = rgb & 0xFF
    return (int(r * BRIGHT) << 16) | (int(g * BRIGHT) << 8) | int(b * BRIGHT)


WHITE = dim(0xFFFFFF)
AMBER = dim(0xFFA000)
GREEN = dim(0x00FF00)
LABEL = dim(0x0060CF)
VALUE = dim(0xFFFFFF)
ALERT = dim(0xFF2020)
TEAL = dim(0x00A8A8)
COND_COLOR = {"Good": dim(0x00FF00), "Fair": dim(0xFFD000), "Poor": dim(0xFF2020)}


def show_lines(lines, color, dwell, font=terminalio.FONT, line_h=8):
    # Lines that fit in 32 px show for dwell seconds. Taller lists scroll up.
    page_group = displayio.Group()
    for i, text in enumerate(lines):
        probe = label.Label(font, text=text, color=color, x=1, y=0)
        top_fix = -probe.bounding_box[1]
        page_group.append(label.Label(font, text=text, color=color,
                                      x=1, y=i * line_h + top_fix))
    display.root_group = page_group

    total = len(lines) * line_h
    if total <= 32:
        nap(dwell)
        return

    max_off = total - 32
    nap(1.5)
    for off in range(1, max_off + 1):
        page_group.y = -off
        nap(0.09)
    nap(1.5)


# ---------- Wi-Fi and time ----------
pool = None
synced = False
connected = False


def connect_wifi():
    global pool
    ssid = setting("ssid")
    if not ssid:
        return False
    try:
        wifi.radio.connect(ssid, setting("password") or "")
        pool = socketpool.SocketPool(wifi.radio)
        return True
    except Exception as e:
        print("wifi:", e)
        return False


def sync_time():
    global synced
    if pool is None:
        return
    try:
        ntp = adafruit_ntp.NTP(pool, tz_offset=0)
        rtc.RTC().datetime = ntp.datetime
        synced = True
    except Exception as e:
        print("ntp:", e)


def get_http():
    global http_session
    if http_session is None:
        http_session = adafruit_requests.Session(pool, ssl.create_default_context())
    return http_session


# ---------- Text and layout helpers ----------
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
FIELDS = "ABCDEFGHIJKLMNOPQR"
SUBS = "abcdefghijklmnopqrstuvwx"


def maidenhead(lat, lon):
    lon_a = lon + 180.0
    lat_a = lat + 90.0
    f1 = min(int(lon_a // 20), 17)
    f2 = min(int(lat_a // 10), 17)
    s1 = int((lon_a % 20) // 2)
    s2 = int(lat_a % 10)
    u1 = int((lon_a % 2) * 12)
    u2 = int((lat_a % 1) * 24)
    return FIELDS[f1] + FIELDS[f2] + str(s1) + str(s2) + SUBS[u1] + SUBS[u2]


def center_x(lbl):
    return (64 - lbl.bounding_box[2]) // 2


def set_text_centered(lbl, text):
    lbl.text = text
    lbl.x = center_x(lbl)


def place_centered(group, y, text, color, font):
    lbl = label.Label(font, text=text, color=color, x=0, y=0)
    lbl.x = center_x(lbl)
    lbl.y = y - lbl.bounding_box[1]
    group.append(lbl)
    return lbl


def place(group, x, y, text, color, font, scale=1):
    lbl = label.Label(font, text=text, color=color, x=x, y=0, scale=scale)
    lbl.y = y - lbl.bounding_box[1] * scale
    group.append(lbl)
    return lbl


def put(group, x, row, text, color):
    return put_y(group, x, row * SMALL_LINE_H, text, color)


def put_y(group, x, y, text, color):
    lbl = label.Label(SMALL_FONT, text=text, color=color, x=x, y=0)
    lbl.y = y - lbl.bounding_box[1]
    group.append(lbl)
    return x + lbl.bounding_box[2]


def line(group, row, pieces):
    x = 0
    for text, color in pieces:
        x = put(group, x, row, text, color)


def wrap(text, width, max_lines=2):
    out = []
    cur = ""
    for w in (text or "").split():
        if not cur:
            cur = w[:width]
        elif len(cur) + 1 + len(w) <= width:
            cur = cur + " " + w
        else:
            out.append(cur)
            cur = w[:width]
    if cur:
        out.append(cur)
    return out[:max_lines]


def hhmm(hours):
    m = int(round(hours * 60)) % 1440
    return "{:02d}:{:02d}".format(m // 60, m % 60)


def contest_countdown(sec):
    # More than 4 days out: whole days. Within 4 days: hours and minutes.
    sec = int(sec)
    if sec >= 4 * 86400:
        days = sec // 86400
        return "%d day%s" % (days, "" if days == 1 else "s")
    h, rem = divmod(sec, 3600)
    return "%dh %02dm" % (h, rem // 60)


def fmt_span(sec):
    sec = int(sec)
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return "{}d {:02d}h {:02d}m".format(d, h, m)
    return "{:02d}h {:02d}m {:02d}s".format(h, m, s)


def utc_epoch(y, mo, d, hh, mi):
    # Unix seconds for a UTC date and time (days-from-civil, no time library needed).
    if mo <= 2:
        y -= 1
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (mo + (-3 if mo > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    days = era * 146097 + doe - 719468
    return days * 86400 + hh * 3600 + mi * 60


def fetch_error(dwell, name):
    show_lines([name, "NO DATA"], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)


# ---------- Clock and setup ----------
def ink_rows(font, ch):
    # First and last pixel rows that hold ink in a glyph's own bitmap (relative to the glyph cell top).
    bmp = font.get_glyph(ord(ch)).bitmap
    rows = [y for y in range(bmp.height) if any(bmp[x, y] for x in range(bmp.width))]
    return rows[0], rows[-1]


def colon_dots(g, xs, top, height, color):
    # Two 2x2 dots per colon, at one third and two thirds of the digit height, so the
    # colon sits centred between the top and bottom of the numbers.
    ov = displayio.Bitmap(64, 32, 2)
    pal = displayio.Palette(2)
    pal.make_transparent(0)
    pal[1] = color
    for x0 in xs:
        for ty in (top + height // 3, top + (2 * height) // 3):
            for dx in (0, 1):
                for dy in (0, 1):
                    if 0 <= x0 + dx < 64 and 0 <= ty + dy < 32:
                        ov[x0 + dx, ty + dy] = 1
    g.append(displayio.TileGrid(ov, pixel_shader=pal))


def time_text(g, x, y, text, color, font):
    # "H:MM" with the colon drawn as centred dots. Returns the x after the text.
    i = text.find(":")
    if i < 0:
        place(g, x, y, text, color, font, 1)
        return x + text_width(text, font)
    left, right = text[:i], text[i + 1:]
    place(g, x, y, left, color, font, 1)
    cx = x + text_width(left, font)
    cw = text_width(":", font)
    place(g, cx + cw, y, right, color, font, 1)
    h = font.get_glyph(ord("0")).height
    colon_dots(g, [cx + cw // 2 - 1], y, h, color)  # sun times
    return cx + cw + text_width(right, font)


def clock_page(seconds):
    g = displayio.Group()
    time_lbl = place_centered(g, 0, "-- -- --Z", AMBER, terminalio.FONT)
    adv = text_width(" ", terminalio.FONT)
    colon_xs = [time_lbl.x + text_width("HH", terminalio.FONT) + adv // 2 - 1,
                time_lbl.x + text_width("HH MM", terminalio.FONT) + adv // 2 - 1]
    # Digit ink, not the glyph cell: the cell top comes from a "0" label on the same baseline.
    probe = label.Label(terminalio.FONT, text="0", color=AMBER, x=0, y=0)
    cell_top = time_lbl.y + probe.bounding_box[1]
    first, last = ink_rows(terminalio.FONT, "0")
    colon_dots(g, colon_xs, cell_top + first - 1, last - first + 1, AMBER)  # 1 px up
    date_lbl = place_centered(g, 14, "", WHITE, SMALL_FONT)
    grid_lbl = place_centered(g, 21, "", GREEN, SMALL_FONT)
    set_text_centered(grid_lbl, maidenhead(float(setting("latitude") or 0),
                                           float(setting("longitude") or 0)))
    display.root_group = g

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if synced:
            t = time.localtime()
            set_text_centered(time_lbl, "{:02d} {:02d} {:02d}Z".format(t.tm_hour, t.tm_min, t.tm_sec))
            set_text_centered(date_lbl, "{} {:02d} {}".format(MONTHS[t.tm_mon - 1], t.tm_mday, t.tm_year))
        nap(1)


def setup_page(dwell):
    show_lines(["NO WI-FI", "Edit", "secrets.py", "on the PC", "drive", "then reset"],
               AMBER, dwell, SMALL_FONT, SMALL_LINE_H)


# ---------- Splash ----------
SPRAY = [0xFF2D95, 0x00E5FF, 0xAAE600, 0x39AA14, 0xFF6A00, 0xB026FF]
DARK_SPRAY = [0x9A0040, 0x006B7A, 0x7A6A00, 0x207A18, 0x7A3A00, 0x5A1A8A]


# Splash and large-value font: bitmap sizes 16 and 13 px (largest first; the picker chooses the largest that fits).
def load_splash_fonts():
    # Largest first. Each entry is (font, cap height in pixels).
    fonts = []
    for path in ("/fonts/robotobold16.bdf", "/fonts/robotobold13.bdf"):
        try:
            f = bitmap_font.load_font(path)
            fonts.append((f, f.get_glyph(ord("H")).height))
        except (OSError, AttributeError):
            pass
    if not fonts:
        fonts.append((terminalio.FONT, 12))
    return fonts


SPLASH_FONTS = load_splash_fonts()
SPLASH_FONT, SPLASH_H = SPLASH_FONTS[-1]


def pick_splash_font(cs):
    # The largest size whose letters, with 1 px gaps, fit the 64 px width.
    for font, h in SPLASH_FONTS:
        total = 0
        for ch in cs:
            glyph = font.get_glyph(ord(ch))
            total += glyph.shift_x if glyph else 8
        total += max(len(cs) - 1, 0)
        if total <= 64:
            return font, h
    return SPLASH_FONTS[-1]


def splash_geom(cs):
    # Per-letter widths from the font, so narrow and wide letters are spaced evenly.
    # One pixel between letters when the call fits; the longest call (6 characters) fills the width.
    widths = []
    for ch in cs:
        glyph = SPLASH_FONT.get_glyph(ord(ch))
        widths.append(glyph.shift_x if glyph else 8)
    gap = 1 if sum(widths) + max(len(cs) - 1, 0) <= 64 else 0
    total = sum(widths) + gap * max(len(cs) - 1, 0)
    x = max(0, (64 - total) // 2)
    xs = []
    for w in widths:
        xs.append(x)
        x += w + gap
    return 1, xs, widths, 8


def splash_color(i, ch):
    palette = DARK_SPRAY if ch.isdigit() else SPRAY
    return dim(palette[i % len(palette)])


def splash_graffiti(g, cs, dwell):
    scale, xs, ws, y = splash_geom(cs)
    glyph_h = SPLASH_H * scale
    bmp = displayio.Bitmap(64, 32, len(SPRAY) + 1)
    pal = displayio.Palette(len(SPRAY) + 1)
    pal.make_transparent(0)
    for k, c in enumerate(SPRAY):
        pal[k + 1] = dim(c)
    g.append(displayio.TileGrid(bmp, pixel_shader=pal))

    start = y + glyph_h
    drips = []
    for i, ch in enumerate(cs):
        cx = xs[i]
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            place(g, cx + dx * scale, y + dy * scale, ch, WHITE, SPLASH_FONT, scale)
        place(g, cx, y, ch, splash_color(i, ch), SPLASH_FONT, scale)
        if random.random() < 0.6 and start < 31:
            length = random.randint(1, min(4, 31 - start))
            drips.append((cx + random.randint(1, max(1, ws[i] - 2)), start, i % len(SPRAY) + 1, length))
        nap(0.35)

    for step in range(4):
        for dx, dy, idx, length in drips:
            if step < length:
                bmp[dx, dy + step] = idx
        nap(0.15)

    end = time.monotonic() + dwell
    while time.monotonic() < end:
        bmp[random.randint(0, 63), random.randint(0, 31)] = random.randint(1, len(SPRAY))
        nap(0.2)


def splash_plain(g, cs, dwell):
    scale, xs, ws, y = splash_geom(cs)
    for i, ch in enumerate(cs):
        place(g, xs[i], y, ch, WHITE, SPLASH_FONT, scale)
    nap(dwell)


def splash_stamp(g, cs, dwell):
    # Each letter lands as a hard white flash, then settles into its color.
    scale, xs, ws, y = splash_geom(cs)
    for i, ch in enumerate(cs):
        lbl = place(g, xs[i], y, ch, WHITE, SPLASH_FONT, scale)
        nap(0.12)
        lbl.color = splash_color(i, ch)
        nap(0.3)
    nap(dwell)


def splash_neon(g, cs, dwell):
    # Letters stay put; their colors rotate through the spray palette.
    scale, xs, ws, y = splash_geom(cs)
    labels = []
    for i, ch in enumerate(cs):
        cx = xs[i]
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            place(g, cx + dx * scale, y + dy * scale, ch, dim(0x202020), SPLASH_FONT, scale)
        labels.append(place(g, cx, y, ch, WHITE, SPLASH_FONT, scale))
    end = time.monotonic() + dwell
    step = 0
    while time.monotonic() < end:
        for i, lbl in enumerate(labels):
            lbl.color = dim(SPRAY[(i + step) % len(SPRAY)])
        step += 1
        nap(0.25)


def splash_scroll(g, cs, dwell):
    # Letters slide in from the right edge and settle in place.
    scale, xs, ws, y = splash_geom(cs)
    labels = []
    for i, ch in enumerate(cs):
        labels.append((xs[i], place(g, 64, y, ch, splash_color(i, ch),
                                           SPLASH_FONT, scale)))
    for off in range(64 - xs[0], -1, -2):
        for target, lbl in labels:
            lbl.x = target + off
        nap(0.03)
    for target, lbl in labels:
        lbl.x = target
    nap(dwell)


def splash_rain(g, cs, dwell):
    # Drips run the full height of the panel, then the letters fade to white.
    scale, xs, ws, y = splash_geom(cs)
    bmp = displayio.Bitmap(64, 32, len(SPRAY) + 1)
    pal = displayio.Palette(len(SPRAY) + 1)
    pal.make_transparent(0)
    for k, c in enumerate(SPRAY):
        pal[k + 1] = dim(c)
    g.append(displayio.TileGrid(bmp, pixel_shader=pal))
    labels = []
    drips = []
    start = y + SPLASH_H * scale
    for i, ch in enumerate(cs):
        cx = xs[i]
        labels.append(place(g, cx, y, ch, splash_color(i, ch), SPLASH_FONT, scale))
        if random.random() < 0.7:
            drips.append((cx + random.randint(1, max(1, ws[i] - 2)), start, i % len(SPRAY) + 1))
    for step in range(1, 32 - start):
        for dx, dy, idx in drips:
            if dy + step < 32:
                bmp[dx, dy + step] = idx
        nap(0.08)
    for lbl in labels:
        lbl.color = WHITE
    nap(dwell)


def splash_grid(g, cs, dwell):
    # Callsign with the Maidenhead grid in small type underneath.
    scale, xs, ws, y = splash_geom(cs)
    for i, ch in enumerate(cs):
        place(g, xs[i], y, ch, splash_color(i, ch), SPLASH_FONT, scale)
    grid = maidenhead(float(setting("latitude") or 0), float(setting("longitude") or 0))
    place_centered(g, 23, grid, GREEN, SMALL_FONT)   # two blank rows below the callsign
    nap(dwell)


SPLASH_FUNCS = {
    "graffiti": splash_graffiti,
    "plain": splash_plain,
    "stamp": splash_stamp,
    "neon": splash_neon,
    "scroll": splash_scroll,
    "rain": splash_rain,
    "grid": splash_grid,
}


def splash_page(dwell):
    global SPLASH_FONT, SPLASH_H
    cs = (setting("callsign") or "NOCALL").upper()
    SPLASH_FONT, SPLASH_H = pick_splash_font(cs)
    style = setting("splash_style") or "graffiti"
    if style == "random":
        style = random.choice(list(SPLASH_FUNCS.keys()))
    fn = SPLASH_FUNCS.get(style, splash_graffiti)
    g = displayio.Group()
    display.root_group = g
    fn(g, cs, dwell)


# ---------- Photo (static image after the splash) ----------
PHOTO_PATH = "/photo.bin"
PHOTO_PAL_BYTES = 256 * 3      # 256 colors, RGB, written by the web page
PHOTO_IDX_BYTES = 64 * 32      # one palette index per pixel
PHOTO_TOTAL = PHOTO_PAL_BYTES + PHOTO_IDX_BYTES
# Per-channel color correction for the panel (R, G, B). Raise a value if that color looks weak.
PHOTO_GAIN = (1.0, 1.0, 1.0)


def photo_page(dwell):
    try:
        with open(PHOTO_PATH, "rb") as f:
            data = f.read(PHOTO_TOTAL)
    except OSError:
        show_lines(["NO PHOTO", "Upload on", "web page"], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)
        return
    if len(data) != PHOTO_TOTAL:
        show_lines(["PHOTO", "BAD FILE"], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)
        return
    pal = displayio.Palette(256)
    for i in range(256):
        p = i * 3
        r = min(255, int(data[p] * PHOTO_GAIN[0]))
        g = min(255, int(data[p + 1] * PHOTO_GAIN[1]))
        b = min(255, int(data[p + 2] * PHOTO_GAIN[2]))
        pal[i] = dim((r << 16) | (g << 8) | b)
    bmp = displayio.Bitmap(64, 32, 256)
    base = PHOTO_PAL_BYTES
    for i in range(PHOTO_IDX_BYTES):
        bmp[i % 64, i // 64] = data[base + i]
    g = displayio.Group()
    g.append(displayio.TileGrid(bmp, pixel_shader=pal))
    display.root_group = g
    nap(dwell)


# ---------- Earth map and ISS ----------
def tone(rgb, gain):
    k = BRIGHT * gain
    r = min(255, int(((rgb >> 16) & 0xFF) * k))
    g = min(255, int(((rgb >> 8) & 0xFF) * k))
    b = min(255, int((rgb & 0xFF) * k))
    return (r << 16) | (g << 8) | b


EARTH_PAL = displayio.Palette(19)
EARTH_PAL[0] = tone(0x0B2A6B, NIGHT_GAIN)   # night ocean
EARTH_PAL[1] = tone(0x7A8A3A, NIGHT_GAIN)   # night olive land (default)
EARTH_PAL[2] = tone(0x0030A0, 2.2)   # day ocean
EARTH_PAL[3] = tone(0x7A8A3A, 2.2)   # day olive land (default)
EARTH_PAL[4] = tone(0x1A3A70, TWILIGHT_GAIN)   # twilight ocean
EARTH_PAL[5] = tone(0x7A8A3A, TWILIGHT_GAIN)   # twilight olive land (default)
EARTH_PAL[6] = tone(0xF0F8FF, ICE_GAIN[0])   # day ice
EARTH_PAL[7] = tone(0xF0F8FF, ICE_GAIN[1])   # night ice
EARTH_PAL[8] = tone(0xF0F8FF, ICE_GAIN[2])   # twilight ice
EARTH_PAL[9] = tone(0xFF0000, 2.0)           # ISS marker
EARTH_PAL[10] = tone(0x4E9A3E, NIGHT_GAIN)  # night forest green
EARTH_PAL[11] = tone(0x4E9A3E, 2.2)         # day forest green
EARTH_PAL[12] = tone(0x4E9A3E, TWILIGHT_GAIN)
EARTH_PAL[13] = tone(0xC8A060, NIGHT_GAIN)  # night tan (desert)
EARTH_PAL[14] = tone(0xC8A060, 2.2)         # day tan
EARTH_PAL[15] = tone(0xC8A060, TWILIGHT_GAIN)
EARTH_PAL[16] = tone(0x8A7A66, NIGHT_GAIN)  # night gray-brown (mountains)
EARTH_PAL[17] = tone(0x8A7A66, 2.2)         # day gray-brown
EARTH_PAL[18] = tone(0x8A7A66, TWILIGHT_GAIN)
ICE_BY_BASE = {0: 7, 2: 6, 4: 8}
# Land color by region code: (night, day, twilight) palette indices. 0 = olive default.
LAND_IDX = {0: (1, 3, 5), 1: (10, 11, 12), 2: (13, 14, 15), 3: (16, 17, 18)}
# Region boxes (lat_min, lat_max, lon_min, lon_max, code). Later boxes override earlier ones.
# Codes: 1 forest green, 2 desert tan, 3 mountain gray-brown, 4 ice (north).
EARTH_REGION_BOXES = [
    (-10, 5, -75, -50, 1),      # Amazon
    (-5, 5, 10, 30, 1),         # Congo
    (50, 70, 60, 150, 1),       # Siberian taiga
    (30, 50, -95, -65, 1),      # eastern North America
    (40, 60, -10, 40, 1),       # Europe
    (15, 32, -17, 35, 2),       # Sahara
    (13, 32, 35, 60, 2),        # Arabia
    (36, 50, 50, 100, 2),       # Central Asian steppe and Gobi
    (-35, -18, 115, 150, 2),    # Australian interior
    (-34, -18, 14, 27, 2),      # Kalahari
    (25, 36, -116, -103, 2),    # US Southwest and northern Mexico
    (-55, -40, -72, -64, 2),    # Patagonia
    (35, 55, -120, -105, 3),    # Rockies
    (-55, 10, -78, -66, 3),     # Andes
    (27, 40, 70, 100, 3),       # Himalaya and Tibet
    (70, 90, -180, -10, 4),     # north ice (Greenland, Canadian Arctic)
]
REGION_MAP = None


def earth_region_map():
    # Built once, the first time the Earth screen runs.
    global REGION_MAP
    if REGION_MAP is None:
        rows = []
        for r in range(32):
            lat = 90 - (r + 0.5) * 180 / 32
            row = []
            for c in range(64):
                lon = -180 + (c + 0.5) * 360 / 64
                code = 0
                for la0, la1, lo0, lo1, rc in EARTH_REGION_BOXES:
                    if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                        code = rc
                row.append(code)
            rows.append(row)
        REGION_MAP = rows
    return REGION_MAP


def fetch_iss():
    global iss, iss_alt, next_iss_fetch
    try:
        r = get_http().get(ISS_URL, timeout=8)
        d = r.json()
        r.close()
        iss = (float(d["latitude"]), float(d["longitude"]))
        iss_alt = float(d.get("altitude", 420.0))
        next_iss_fetch = time.monotonic() + ISS_REFRESH
        return True
    except Exception as e:
        print("iss:", e)
        next_iss_fetch = time.monotonic() + ISS_RETRY
        return False


COMPASS16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
             "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def look_angles(lat, lon, lat_s, lon_s, alt_km):
    # Azimuth (degrees clockwise from north) and elevation (degrees) from the observer to the ISS.
    R = 6371.0
    p, l = math.radians(lat), math.radians(lon)
    ps, ls = math.radians(lat_s), math.radians(lon_s)
    r = R + alt_km
    o = (R * math.cos(p) * math.cos(l), R * math.cos(p) * math.sin(l), R * math.sin(p))
    s = (r * math.cos(ps) * math.cos(ls), r * math.cos(ps) * math.sin(ls), r * math.sin(ps))
    d = (s[0] - o[0], s[1] - o[1], s[2] - o[2])
    up = (math.cos(p) * math.cos(l), math.cos(p) * math.sin(l), math.sin(p))
    east = (-math.sin(l), math.cos(l), 0.0)
    north = (-math.sin(p) * math.cos(l), -math.sin(p) * math.sin(l), math.cos(p))
    dist = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    du = d[0] * up[0] + d[1] * up[1] + d[2] * up[2]
    de = d[0] * east[0] + d[1] * east[1] + d[2] * east[2]
    dn = d[0] * north[0] + d[1] * north[1] + d[2] * north[2]
    el = math.degrees(math.asin(max(-1.0, min(1.0, du / dist))))
    az = math.degrees(math.atan2(de, dn)) % 360
    return az, el


def earth_page(dwell):
    t = time.localtime()
    hour = t.tm_hour + t.tm_min / 60
    decl = math.radians(-23.44 * math.cos(2 * math.pi * (t.tm_yday + 10) / 365))
    sun_lon = -15.0 * (hour - 12)
    bmp = displayio.Bitmap(64, 32, 19)
    regions = earth_region_map()
    for r in range(32):
        lat = math.radians(90 - (r + 0.5) * 180 / 32)
        sl, cl = math.sin(lat), math.cos(lat)
        row = LAND[r]
        for c in range(64):
            lon = math.radians(-180 + (c + 0.5) * 360 / 64 - sun_lon)
            cosz = sl * math.sin(decl) + cl * math.cos(decl) * math.cos(lon)
            if cosz > 0.1:
                base = 2
            elif cosz > -0.1:
                base = 4
            else:
                base = 0
            land = int(row[c], 16) >= LAND_THRESHOLD
            if not land:
                bmp[c, r] = base
            else:
                code = regions[r][c]
                if code == 4 or r >= ICE_ROW:
                    bmp[c, r] = ICE_BY_BASE[base]
                else:
                    bmp[c, r] = LAND_IDX[code][{0: 0, 2: 1, 4: 2}[base]]
    g = displayio.Group()
    g.append(displayio.TileGrid(bmp, pixel_shader=EARTH_PAL))
    # The ISS marker is its own layer so it can blink without redrawing the map.
    marker = displayio.Bitmap(64, 32, 2)
    if iss is not None:
        cx = int((iss[1] + 180) / 360 * 64) % 64
        cy = min(31, int((90 - iss[0]) / 180 * 32))
        for dx, dy in ((0, -1), (-1, 0), (0, 0), (1, 0), (0, 1)):
            x = (cx + dx) % 64
            y = cy + dy
            if 0 <= y < 32:
                marker[x, y] = 1
    mark_pal = displayio.Palette(2)
    mark_pal.make_transparent(0)
    mark_pal[1] = EARTH_PAL[9]
    mark_tile = displayio.TileGrid(marker, pixel_shader=mark_pal)
    g.append(mark_tile)
    display.root_group = g
    # Blink the ISS cross on and off about twice a second for the dwell time.
    end = time.monotonic() + dwell
    on = True
    while True:
        mark_tile.hidden = not on
        on = not on
        if time.monotonic() >= end:
            break
        nap(0.5)


# ---------- Propagation ----------
def xml_value(text, tag):
    open_tag = "<" + tag + ">"
    start = text.find(open_tag)
    if start < 0:
        return "--"
    start += len(open_tag)
    end = text.find("</" + tag + ">", start)
    if end < 0:
        return "--"
    return text[start:end].strip() or "--"


def parse_bands(text):
    out = {}
    pos = 0
    while True:
        i = text.find('<band name="', pos)
        if i < 0:
            break
        j = text.find('"', i + 12)
        name = text[i + 12:j]
        k = text.find('time="', j)
        tend = text.find('"', k + 6)
        tm = text[k + 6:tend]
        close = text.find(">", tend)
        end = text.find("</band>", close)
        out[(name, tm)] = text[close + 1:end].strip()
        pos = end
    return out


def fetch_kp():
    global kp_now, next_kp_fetch
    try:
        r = get_http().get(KP_URL, timeout=10)
        data = r.json()
        r.close()
        last = data[-1]
        if isinstance(last, dict):
            kp_now = float(last.get("Kp", last.get("kp")))
        else:
            kp_now = float(last[1])          # rows: [time, Kp, a_running, stations]
        next_kp_fetch = time.monotonic() + KP_REFRESH
    except Exception as e:
        print("kp:", e)
        next_kp_fetch = time.monotonic() + KP_RETRY


def fetch_iss_pass():
    global iss_pass, next_pass_fetch
    key = (setting("n2yo_key") or "").strip()
    if not key:
        iss_pass = None
        next_pass_fetch = time.monotonic() + PASS_REFRESH
        return
    lat = float(setting("latitude") or 0)
    lon = float(setting("longitude") or 0)
    url = ("https://api.n2yo.com/rest/v1/satellite/visualpasses/25544/%.4f/%.4f/0/2/30/&apiKey=%s"
           % (lat, lon, key))
    try:
        r = get_http().get(url, timeout=10)
        data = r.json()
        r.close()
        now = time.time()
        passes = [p for p in data.get("passes", []) if p["endUTC"] > now]
        if passes:
            p = passes[0]
            # dur: full time above the horizon (radio). vis: N2YO's sunlit-and-dark window (by eye).
            iss_pass = {"start": p["startUTC"], "max_el": p["maxEl"],
                        "dur": p["endUTC"] - p["startUTC"], "vis": p.get("duration", 0),
                        "from": p.get("startAzCompass", ""), "to": p.get("endAzCompass", "")}
        else:
            # No visible pass in the 2-day window: don't ask N2YO again until the window has moved on.
            iss_pass = None
            next_pass_fetch = time.monotonic() + PASS_NONE_WAIT
            return
        next_pass_fetch = time.monotonic() + PASS_REFRESH
    except Exception as e:
        print("iss pass:", e)
        next_pass_fetch = time.monotonic() + PASS_RETRY


def fetch_propagation():
    global prop, next_prop_fetch
    try:
        r = get_http().get(PROP_URL, timeout=10)
        text = r.text
        r.close()
        text_fields = {
            "sfi": "solarflux", "sn": "sunspots", "a": "aindex", "k": "kindex",
            "xray": "xray", "geo": "geomagfield", "noise": "signalnoise",
            "aur": "aurora", "sw": "solarwind", "bz": "magneticfield",
        }
        prop = {key: xml_value(text, tag) for key, tag in text_fields.items()}
        prop["bands"] = parse_bands(text)
        next_prop_fetch = time.monotonic() + PROP_REFRESH
    except Exception as e:
        print("propagation:", e)
        next_prop_fetch = time.monotonic() + PROP_RETRY


def dual_canvas(group, colors):
    # Two stacked copies of one layer. Draw into the hidden one, then call present() to show it.
    pal = displayio.Palette(len(colors))
    pal.make_transparent(0)
    for i in range(1, len(colors)):
        pal[i] = dim(colors[i])
    bufs = [displayio.Bitmap(64, 32, len(colors)) for _ in range(2)]
    tiles = [displayio.TileGrid(b, pixel_shader=pal) for b in bufs]
    tiles[1].hidden = True
    for t in tiles:
        group.append(t)
    return bufs, tiles


def show_frames(bufs, tiles, front, draws, delay):
    # Play each draw function in turn: draw into the hidden buffer, show it, wait delay seconds.
    for draw in draws:
        back = 1 - front
        draw(bufs[back])
        front = present(tiles, back)
        nap(delay)
    return front


def present(tiles, back):
    # Show the finished buffer and hide the other one in the same step. Returns the new front index.
    tiles[back].hidden = False
    tiles[1 - back].hidden = True
    return back


def canvas(group, colors):
    # One full-panel bitmap layer. colors[0] is transparent; colors[i] is the color for index i.
    bmp = displayio.Bitmap(64, 32, len(colors))
    pal = displayio.Palette(len(colors))
    pal.make_transparent(0)
    for i in range(1, len(colors)):
        pal[i] = dim(colors[i])
    group.append(displayio.TileGrid(bmp, pixel_shader=pal))
    return bmp


def int_or(text, default=0):
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return default


def solar_page(dwell):
    if prop is None:
        fetch_error(dwell, "PROP")
        return
    g = displayio.Group()
    bufs, tiles = dual_canvas(g, [0, 0x00FF00, 0xFFD040, 0xFF7020, 0xFF2020, 0x252530])
    k = max(0, min(9, int_or(prop["k"])))

    def kbar(b, lit, top_off=False):
        # K-index bar across the bottom: one segment per level, colored by severity.
        for lvl in range(10):
            color = 1 if lvl < 4 else (2 if lvl < 5 else (3 if lvl < 7 else 4))
            on = lvl < lit and not (top_off and lvl == lit - 1)
            for y in range(22, 28):
                for x in range(8 + lvl * 5, 8 + lvl * 5 + 4):
                    b[x, y] = color if on else 5
    put_y(g, 0, 0, "SFI", LABEL)
    place(g, 0, 6, prop["sfi"][:3], WHITE, SPLASH_FONT, 1)
    put_y(g, 36, 0, "A " + prop["a"][:4], VALUE)
    put_y(g, 36, 8, "X " + prop["xray"][:5], VALUE)
    put_y(g, 0, 22, "K", LABEL)
    display.root_group = g
    end = time.monotonic() + dwell
    front = show_frames(bufs, tiles, 1, [lambda b, n=n: kbar(b, n) for n in range(0, k + 1)], 0.12)
    while time.monotonic() < end:
        front = show_frames(bufs, tiles, front,
                            [lambda b: kbar(b, k), lambda b: kbar(b, k, True)], 0.5)


DAY_X, NIGHT_X = 24, 44
BAND_Y = [0, 6, 13, 20, 27]   # header, then one extra blank row between bands


def bands_page(dwell):
    if prop is None:
        return
    g = displayio.Group()
    put_y(g, 0, BAND_Y[0], "BAND", LABEL)
    put_y(g, DAY_X, BAND_Y[0], "DAY", LABEL)
    put_y(g, NIGHT_X, BAND_Y[0], "NIGHT", LABEL)
    for row, band in enumerate(["80m-40m", "30m-20m", "17m-15m", "12m-10m"], start=1):
        y = BAND_Y[row]
        put_y(g, 0, y, band.replace("m", ""), VALUE)
        for x, tm in ((DAY_X, "day"), (NIGHT_X, "night")):
            v = prop["bands"].get((band, tm), "--")
            put_y(g, x, y, v.upper()[:4], COND_COLOR.get(v, VALUE))
    display.root_group = g
    nap(dwell)


# ---------- DX cluster (telnet node) ----------
def dx_enabled():
    return bool((setting("dx_cluster") or "").strip()) and screen_on("dxspots")


def dx_close():
    global dx_sock, dx_buf
    if dx_sock is not None:
        try:
            dx_sock.close()
        except Exception:
            pass
    dx_sock = None
    dx_buf = b""


def dx_connect():
    global dx_sock, dx_buf, dx_next_try
    spec = (setting("dx_cluster") or "").strip()
    call = (setting("callsign") or "").strip()
    dx_next_try = time.monotonic() + DX_RETRY
    if not call:
        return
    s = None
    try:
        host, port = spec.rsplit(":", 1)
        s = pool.socket(pool.AF_INET, pool.SOCK_STREAM)
        s.settimeout(8)
        s.connect((host, int(port)))
        s.settimeout(0)
        s.send((call + "\r\n").encode())
        dx_sock = s
        dx_buf = b""
    except Exception as e:
        print("dx:", e)
        if s is not None:
            try:
                s.close()
            except Exception:
                pass


def parse_dx_line(text):
    global dx_spots
    t = text.split()
    if len(t) < 5 or t[0] != "DX" or t[1] != "de":
        return
    try:
        khz = float(t[3])
    except ValueError:
        return
    dx_spots.append((khz, t[4]))
    dx_spots = dx_spots[-8:]


def dx_service():
    # Non-blocking: called from nap(), so it runs whenever the board waits.
    global dx_buf
    if not dx_enabled():
        if dx_sock is not None:
            dx_close()
        return
    if dx_sock is None:
        if wifi.radio.connected and time.monotonic() >= dx_next_try:
            dx_connect()
        return
    buf = bytearray(256)
    try:
        n = dx_sock.recv_into(buf)
    except OSError:
        return           # no data yet
    if n == 0:
        dx_close()       # node closed the connection; retry later
        return
    # Keep printable text only; telnet option bytes are dropped.
    dx_buf += bytes([c for c in buf[:n] if c == 10 or c == 13 or 32 <= c < 127])
    while b"\n" in dx_buf:
        raw, dx_buf = dx_buf.split(b"\n", 1)
        parse_dx_line(raw.decode().strip())
    if len(dx_buf) > 512:
        dx_buf = dx_buf[-256:]


BAND_RANGES = [
    (1.8, 2.0, "160", 0x3080FF), (3.5, 4.0, "80", 0x3080FF), (7.0, 7.3, "40", 0x3080FF),
    (10.1, 10.15, "30", 0xFFD040), (14.0, 14.35, "20", 0xFFD040),
    (18.068, 18.168, "17", 0x00FF88), (21.0, 21.45, "15", 0x00FF88),
    (24.89, 24.99, "12", 0xFF7020), (28.0, 29.7, "10", 0xFF7020), (50.0, 54.0, "6", 0xB026FF),
]


def band_of(mhz):
    for lo, hi, name, color in BAND_RANGES:
        if lo <= mhz <= hi:
            return name, color
    return "", 0xFFFFFF


def dx_page(dwell):
    if not (setting("dx_cluster") or "").strip():
        show_lines(["DX CLUSTER", "NOT SET"], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)
        return
    if not dx_spots:
        show_lines(["DX CLUSTER", "waiting for", "spots..."], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)
        return
    g = displayio.Group()
    for i, (khz, call) in enumerate(dx_spots[::-1][:4]):
        mhz = khz / 1000.0
        name, color = band_of(mhz)
        y = i * 8
        put_y(g, 0, y, (name + "M") if name else "--", dim(color))
        put_y(g, 15, y, "{:.2f}".format(mhz), VALUE)
        put_y(g, 39, y, call[:6], AMBER)
    display.root_group = g
    nap(dwell)


# ---------- Sun, moon, world clock, contest ----------
def sun_info():
    t = time.localtime()
    n = t.tm_yday
    lat = math.radians(float(setting("latitude") or 0))
    lon = float(setting("longitude") or 0)
    decl = math.radians(-23.44 * math.cos(2 * math.pi * (n + 10) / 365))
    B = 2 * math.pi * (n - 81) / 364
    eot = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B)   # minutes
    noon = 12.0 - lon / 15.0 - eot / 60.0                                  # UTC hours
    utc_now = t.tm_hour + t.tm_min / 60.0
    hour_angle = math.radians(15.0 * (utc_now - noon))
    elev = math.degrees(math.asin(
        math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(hour_angle)))
    denom = math.cos(lat) * math.cos(decl)
    if abs(denom) < 1e-9:
        denom = 1e-9
    c = (math.cos(math.radians(90.833)) - math.sin(lat) * math.sin(decl)) / denom
    if c > 1:
        return {"elev": elev, "rise": None, "set": None, "day_h": 0.0, "polar": "night"}
    if c < -1:
        return {"elev": elev, "rise": None, "set": None, "day_h": 24.0, "polar": "day"}
    ha = math.degrees(math.acos(c)) / 15.0
    return {"elev": elev, "rise": (noon - ha) % 24, "set": (noon + ha) % 24,
            "day_h": 2 * ha, "polar": None}


def fmt12(hours):
    m = int(round(hours * 60)) % 1440
    hh = m // 60
    return "%d:%02d" % (hh % 12 or 12, m % 60), ("A" if hh < 12 else "P")


def text_width(text, font):
    total = 0
    for ch in text:
        glyph = font.get_glyph(ord(ch))
        total += glyph.shift_x if glyph else 4
    return total


def sun_icon(bmp, oy, sunset):
    # Half sun on the horizon with five rays above it, and wave lines below.
    # oy = top row of this half (0 or 16). Sunrise is yellow, sunset is orange.
    cx, hz = 8, oy + 9
    col = 2 if sunset else 1
    for y in range(oy + 3, hz + 1):
        for x in range(cx - 5, cx + 6):
            if (x - cx) ** 2 + (y - hz) ** 2 <= 25:
                bmp[x, y] = col
    for ang in (20, 55, 90, 125, 160):
        a = math.radians(ang)
        for r in (7, 8):
            bmp[round(cx + r * math.cos(a)), round(hz - r * math.sin(a))] = col
    for x in range(1, 16):
        if (x // 2) % 2 == 0:
            bmp[x, hz + 2] = 3
            bmp[x, hz + 4] = 3


def sun_page(dwell):
    s = sun_info()
    tz = local_offset(time.time())
    g = displayio.Group()
    if s["rise"] is None:
        line(g, 1, [("ALL ", LABEL), ("NIGHT" if s["polar"] == "night" else "DAY", VALUE)])
        display.root_group = g
        nap(dwell)
        return
    bmp = displayio.Bitmap(64, 32, 5)
    pal = displayio.Palette(5)
    pal.make_transparent(0)
    pal[1] = dim(0xFFD040)   # sunrise sun
    pal[2] = dim(0xFF7020)   # sunset sun
    pal[3] = dim(0x3080FF)   # horizon waves
    pal[4] = dim(0xFF2020)   # red divider
    for x in range(64):
        bmp[x, 15] = 4
    g.append(displayio.TileGrid(bmp, pixel_shader=pal))
    rows = ((0, s["rise"] + tz, False, 2), (16, s["set"] + tz, True, 18))
    for oy, hours, sunset, y_text in rows:
        sun_icon(bmp, oy, sunset)
        t, suf = fmt12(hours)
        tw = text_width(t, SPLASH_FONT)
        sw = text_width(suf, SMALL_FONT)
        x = max(17, 63 - (tw + 1 + sw))
        time_text(g, x, y_text, t, VALUE, SPLASH_FONT)
        place(g, x + tw + 1, y_text, suf, VALUE, SMALL_FONT, 1)
    display.root_group = g
    nap(dwell)


SYNODIC = 29.530588853
MOON_REF_JD = 2451550.26     # new moon, 2000 Jan 6 18:14 UTC
FULL_AGE = 14.765
MOON_PHASES = [
    (1.85, "NEW"), (7.38, "WAX CRES"), (9.23, "1ST QTR"), (14.77, "WAX GIBB"),
    (16.61, "FULL"), (22.15, "WAN GIBB"), (23.99, "3RD QTR"), (29.54, "WAN CRES"),
]


def moon_info():
    t = time.localtime()
    y, m, d = t.tm_year, t.tm_mon, t.tm_mday
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    jd = int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5
    jd += (t.tm_hour + t.tm_min / 60.0) / 24.0
    age = (jd - MOON_REF_JD) % SYNODIC
    if age > SYNODIC - 0.01:
        age = 0.0
    illum = (1 - math.cos(2 * math.pi * age / SYNODIC)) / 2 * 100
    name = "NEW"
    for limit, phase in MOON_PHASES:
        if age < limit:
            name = phase
            break
    return age, illum, name


MOON_R = 11          # disc radius in pixels (22 px across)
MOON_CX, MOON_CY = 13, 16


def moon_graphic(g, age):
    # Simulated disc: lit side follows the terminator for this phase. Waxing = lit on the right,
    # waning = lit on the left. The dark side keeps a dim outline so the disc reads as a whole moon.
    bmp = displayio.Bitmap(64, 32, 3)
    pal = displayio.Palette(3)
    pal.make_transparent(0)
    pal[1] = dim(0x2A3A5A)
    pal[2] = dim(0xFFF0C0)
    p = math.cos(2 * math.pi * age / SYNODIC)
    waxing = age < SYNODIC / 2
    R = MOON_R
    edge = (R + 0.4) ** 2
    for y in range(MOON_CY - R - 1, MOON_CY + R + 2):
        dy = y - MOON_CY
        Y = dy / R
        for x in range(MOON_CX - R - 1, MOON_CX + R + 2):
            dx = x - MOON_CX
            if dx * dx + dy * dy > edge or not (0 <= x < 64 and 0 <= y < 32):
                continue
            X = dx / R
            t = p * math.sqrt(max(0.0, 1 - Y * Y))
            lit = (X > t) if waxing else (X < -t)
            bmp[x, y] = 2 if lit else 1
    g.append(displayio.TileGrid(bmp, pixel_shader=pal))


def moon_page(dwell):
    age, illum, name = moon_info()
    to_full = (FULL_AGE - age) % SYNODIC
    g = displayio.Group()
    moon_graphic(g, age)
    # Text to the right of the disc (disc ends at x=24).
    rows = [
        [("MOON", AMBER)],
        [(name, VALUE)],
        [("ILL ", LABEL), ("{:d}%".format(int(round(illum))), VALUE)],
        [("AGE ", LABEL), ("{:.1f}d".format(age), VALUE)],
        [("FULL ", LABEL), ("{:.1f}d".format(to_full), VALUE)],
    ]
    for row, pieces in enumerate(rows):
        x = 28
        for text, color in pieces:
            x = put(g, x, row, text, color)
    display.root_group = g
    nap(dwell)


def parse_zones(text):
    out = []
    for item in (text or "").split(","):
        if ":" in item:
            name, off = item.split(":", 1)
            try:
                out.append((name.strip().upper()[:5], float(off)))
            except ValueError:
                pass
    return out[:4]


def zones_digital(dwell, zones):
    # Each zone shows its time as HH stacked over MM, with the zone name below.
    g = displayio.Group()
    n = len(zones)
    spacing = 64 // n
    font, cap = SMALL_FONT, 6
    for f, h in SPLASH_FONTS:
        probe = label.Label(f, text="88", color=WHITE, x=0, y=0)
        if probe.bounding_box[2] <= spacing - 2 and 2 * h + 3 <= 21:
            font, cap = f, h
            break
    top = (21 - (2 * cap + 3)) // 2
    colon_y = top + cap + 1          # the gap row between hours and minutes
    pairs = []
    for i, (name, off) in enumerate(zones):
        cx = spacing * i + spacing // 2
        short = name[:4] if n == 4 else name
        put_y(g, cx - len(short) * 2, 23, short, LABEL)
        hh = label.Label(font, text="00", color=AMBER, x=0, y=0)
        mm = label.Label(font, text="00", color=WHITE, x=0, y=0)
        hh.x = cx - hh.bounding_box[2] // 2
        mm.x = cx - mm.bounding_box[2] // 2
        hh.y = top - hh.bounding_box[1]
        mm.y = top + cap + 3 - mm.bounding_box[1]
        g.append(hh)
        g.append(mm)
        pairs.append((hh, mm, off))
    # Horizontal colon between HH and MM, one pair of dots per zone. It blinks.
    colon_bmp = displayio.Bitmap(64, 32, 2)
    colon_pal = displayio.Palette(2)
    colon_pal.make_transparent(0)
    colon_pal[1] = AMBER
    for i in range(n):
        cx = spacing * i + spacing // 2
        colon_bmp[cx - 3, colon_y] = 1      # 1 px left of centre
        colon_bmp[cx + 1, colon_y] = 1
    colon_tile = displayio.TileGrid(colon_bmp, pixel_shader=colon_pal)
    g.append(colon_tile)
    display.root_group = g
    end = time.monotonic() + dwell
    last_now = None
    colon_on = True
    while True:
        t = time.localtime()
        now = t.tm_hour * 60 + t.tm_min
        if now != last_now:
            last_now = now
            for hh, mm, off in pairs:
                m = int(round(now + off * 60)) % 1440
                hh.text = "%02d" % (m // 60)
                mm.text = "%02d" % (m % 60)
        colon_tile.hidden = not colon_on
        colon_on = not colon_on
        if time.monotonic() >= end:
            break
        nap(0.5)


def zones_page(dwell):
    zones = parse_zones(setting("world_zones") or DEFAULT_ZONES)
    if not zones:
        show_lines(["WORLD CLOCK", "NOT SET"], AMBER, dwell, SMALL_FONT, SMALL_LINE_H)
        return
    if (setting("world_style") or "analog") == "digital":
        zones_digital(dwell, zones)
        return
    g = displayio.Group()
    bufs, tiles = dual_canvas(g, [0, 0x3A4A66, 0xFFB000, 0xFFFFFF])   # 1 dial ring, 2 hour hand, 3 minute hand
    front = 1
    n = len(zones)
    spacing = 64 // n
    R = min(10, spacing // 2)          # faces may touch their neighbors
    cy = 11
    labels = []
    for i, (name, off) in enumerate(zones):
        cx = spacing * i + spacing // 2
        label = name[:4] if n == 4 else name
        put_y(g, cx - len(label) * 2, 23, label, LABEL)
        labels.append((cx, cy))
    display.root_group = g
    end = time.monotonic() + dwell
    last_now = None
    while True:
        t = time.localtime()
        now = t.tm_hour * 60 + t.tm_min
        if now != last_now:
            last_now = now
            back = 1 - front
            bmp = bufs[back]
            for y in range(32):
                for x in range(64):
                    bmp[x, y] = 0
            for i, (name, off) in enumerate(zones):
                cx, cy = labels[i]
                for y in range(cy - R - 1, cy + R + 2):
                    for x in range(cx - R - 1, cx + R + 2):
                        d2 = (x - cx) ** 2 + (y - cy) ** 2
                        if (R - 1) ** 2 <= d2 <= R * R and 0 <= x < 64 and 0 <= y < 32:
                            bmp[x, y] = 1
                m = int(round(now + off * 60)) % 1440
                hour_a = math.radians((m / 60.0 % 12) * 30 - 90)
                min_a = math.radians((m % 60) * 6 - 90)
                for length, ang, idx in ((R - 3, hour_a, 2), (R - 1, min_a, 3)):
                    for step in range(length * 2 + 1):
                        r = step / 2.0
                        bmp[round(cx + r * math.cos(ang)), round(cy + r * math.sin(ang))] = idx
            front = present(tiles, back)
        if time.monotonic() >= end:
            break
        nap(1)


# ---------- Time zone and contest helpers ----------
def weekday_of(epoch):
    # 0 = Monday. 1970-01-01 was a Thursday.
    return ((epoch // 86400) + 3) % 7


def nth_weekday_epoch(y, mo, wd, n, hh, mi):
    # Nth weekday (0 = Monday) of a month, at hh:mi UTC.
    first = utc_epoch(y, mo, 1, 0, 0)
    day = 1 + (wd - weekday_of(first)) % 7 + 7 * (n - 1)
    return utc_epoch(y, mo, day, hh, mi)


def us_dst_active(now):
    # US rules: 2nd Sunday March 2 AM local to 1st Sunday November 2 AM local.
    if not setting("us_dst"):
        return False
    y = time.localtime(now).tm_year
    return nth_weekday_epoch(y, 3, 6, 2, 7, 0) <= now < nth_weekday_epoch(y, 11, 6, 1, 6, 0)


def local_offset(now):
    # tz_offset is standard time; add one hour while US daylight time is in effect.
    return float(setting("tz_offset") or 0) + (1 if us_dst_active(now) else 0)


def parse_contests(text):
    out = []
    for item in (text or "").split(";"):
        if "|" in item:
            name, rule = item.split("|", 1)
            out.append((name.strip().upper()[:12], rule.strip()))
    return out


def contest_start(rule, now):
    # Start (UTC) of the next occurrence, or of one that started under 24 hours ago.
    p = rule.split()
    try:
        if "-" in p[0]:
            y, mo, d = [int(x) for x in p[0].split("-")]
            start = utc_epoch(y, mo, d, int(p[1][:2]), int(p[1][3:5]))
            return start if start + CONTEST_SECS > now else None
        n = int(p[0][0])
        wd = WEEKDAYS.index(p[0][1:4].upper())
        mo = MONTHS.index(p[1].upper()) + 1
        hh, mi = int(p[2][:2]), int(p[2][2:4])
    except (ValueError, IndexError):
        return None
    this_year = time.localtime(now).tm_year
    for y in (this_year, this_year + 1):
        start = nth_weekday_epoch(y, mo, wd, n, hh, mi)
        if start + CONTEST_SECS > now:
            return start
    return None


def contests_page(dwell):
    now = time.time()
    best = None
    for name, rule in parse_contests(setting("contests") or DEFAULT_CONTESTS):
        s_ = contest_start(rule, now)
        if s_ is not None and (best is None or s_ < best[0]):
            best = (s_, name)
    g = displayio.Group()
    if best is None:
        put_y(g, 0, 0, "CONTEST", AMBER)
        put_y(g, 0, 10, "NONE SET", VALUE)
        put_y(g, 0, 18, "Add on web page", LABEL)
        display.root_group = g
        nap(dwell)
        return
    s_, name = best
    bufs, tiles = dual_canvas(g, [0, 0x00FF00, 0x252530])
    if s_ <= now:
        frac = min(1.0, (now - s_) / float(CONTEST_SECS))
        caption, value = "", "In progress"
    else:
        frac = max(0.0, 1.0 - (s_ - now) / (7 * 86400.0))   # bar fills over the 7 days before start
        caption, value = "STARTS IN", contest_countdown(s_ - now)
    put_y(g, 0, 0, name[:10], AMBER)
    if caption:
        put_y(g, 0, 8, caption, LABEL)
    # Largest font whose text fits the 64 px width and stays above the progress bar (row 27).
    vfont = SMALL_FONT
    for font, cap_h in SPLASH_FONTS:
        probe = label.Label(font, text=value, color=WHITE, x=0, y=0)
        if probe.bounding_box[2] <= 62 and 14 + cap_h <= 26:
            vfont = font
            break
    place_centered(g, 14, value, WHITE, vfont)
    filled = int(64 * frac)

    def bar(b, n):
        for y in range(27, 30):
            for x in range(64):
                b[x, y] = 1 if x < n else 2
    display.root_group = g
    end = time.monotonic() + dwell
    show_frames(bufs, tiles, 1, [lambda b, n=n: bar(b, n) for n in list(range(0, filled, 3)) + [filled]], 0.04)
    nap(max(0, end - time.monotonic()))


# ---------- Weather (NWS, US only) ----------
def wx_fetch():
    global wx, wx_key, next_wx_fetch
    lat = float(setting("latitude") or 0)
    lon = float(setting("longitude") or 0)
    key = "%.4f,%.4f" % (lat, lon)
    headers = {"User-Agent": "HAMDASH/1.0 (" + (setting("callsign") or "ham") + ")",
               "Accept": "application/geo+json"}
    try:
        http = get_http()
        if wx_key != key or wx is None or "url" not in wx or "hourly" not in wx:
            r = http.get("https://api.weather.gov/points/" + key, headers=headers, timeout=10)
            props = r.json()["properties"]
            r.close()
            wx_key = key
            wx = {"url": props["forecast"], "hourly": props["forecastHourly"]}
        # Current temperature: the forecast for the hour we are in.
        r = http.get(wx["hourly"], headers=headers, timeout=10)
        hour = r.json()["properties"]["periods"][0]
        r.close()
        r = http.get(wx["url"], headers=headers, timeout=10)
        periods = r.json()["properties"]["periods"]
        r.close()
        r = http.get("https://api.weather.gov/alerts/active?point=" + key,
                     headers=headers, timeout=10)
        feats = r.json().get("features", [])
        r.close()
        wx.update({
            "now_temp": str(hour["temperature"]),
            "now_unit": hour["temperatureUnit"],
            "day": wx_summary(wx_pick(periods, True)),
            "night": wx_summary(wx_pick(periods, False)),
            "alert": feats[0]["properties"]["event"] if feats else None,
        })
        next_wx_fetch = time.monotonic() + WX_REFRESH
    except Exception as e:
        print("weather:", e)
        next_wx_fetch = time.monotonic() + WX_RETRY


def wx_pick(periods, want_day):
    # First forecast period that is day or night, so an afternoon period is not shown after dark.
    for p in periods:
        if bool(p.get("isDaytime")) == want_day:
            return p
    return periods[0]


def wx_summary(p):
    return {"temp": str(p["temperature"]), "unit": p["temperatureUnit"],
            "short": p["shortForecast"]}


def wx_is_dark():
    # Sun below the sunset line (-0.83 degrees), from the same sun math as the Sun screen.
    try:
        return sun_info()["elev"] < -0.83
    except Exception:
        return False


NIGHT_KIND = {"sun": "moon", "partly": "moonpart"}
WX_CX, WX_CY = 12, 11        # icon center (icon fits x 0..26, y 1..24)
WX_FRAME_S = 0.15            # seconds per animation frame
WX_COLORS = [None, 0xFFC000, 0xC8D0DC, 0x3080FF, 0xFFFFFF, 0xFFFF60, 0x8090A0, 0x5A6270]


def wx_kind(text):
    t = (text or "").lower()
    if "thunder" in t or "storm" in t:
        return "storm"
    if "snow" in t or "sleet" in t or "flurr" in t:
        return "snow"
    if "rain" in t or "shower" in t or "drizzle" in t:
        return "rain"
    if "fog" in t or "haze" in t or "mist" in t:
        return "fog"
    if "partly" in t or "mostly sunny" in t or "mostly clear" in t:
        return "partly"
    if "sunny" in t or "clear" in t:
        return "sun"
    return "cloud"


def wx_dot(bmp, x, y, idx):
    if 0 <= x < 27 and 0 <= y < 32:
        bmp[x, y] = idx


def wx_disc(bmp, cx, cy, r, idx):
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                wx_dot(bmp, x, y, idx)


def wx_cloud(bmp, cx, cy, drift):
    # Cloud made from overlapping discs and a flat base; drift slides it left and right.
    cx = cx + drift
    wx_disc(bmp, cx - 3, cy + 1, 3, 7)
    wx_disc(bmp, cx + 2, cy, 4, 7)
    wx_disc(bmp, cx + 6, cy + 2, 2.5, 7)
    for x in range(cx - 7, cx + 9):
        for y in range(cy + 2, cy + 5):
            wx_dot(bmp, x, y, 7)


def wx_sun(bmp, cx, cy, r, frame):
    wx_disc(bmp, cx, cy, r, 1)
    ray = r + 3
    for k in range(8):
        a = frame * (math.pi / 10) + k * (math.pi / 4)
        wx_dot(bmp, round(cx + ray * math.cos(a)), round(cy + ray * math.sin(a)), 1)


def wx_moon(bmp, cx, cy):
    # Crescent in one pass: pixels inside the lit disc but outside the shadow disc.
    for y in range(cy - 6, cy + 7):
        for x in range(cx - 6, cx + 7):
            lit = (x - (cx - 1)) ** 2 + (y - cy) ** 2 <= 25
            shadow = (x - (cx + 2)) ** 2 + (y - (cy - 2)) ** 2 <= 16
            if lit and not shadow:
                wx_dot(bmp, x, y, 2)


def wx_static(bmp, kind):
    # Parts that never move. Drawn once into their own layer, so they never flicker.
    cx, cy = WX_CX, WX_CY
    if kind in ("rain", "storm", "snow"):
        wx_cloud(bmp, cx, cy - 6, 0)
    elif kind == "moon":
        wx_moon(bmp, cx, cy)
    elif kind == "moonpart":
        wx_moon(bmp, cx - 4, cy - 4)


def wx_wisp(bmp, x, y, idx):
    # A narrow, thin cloud: 9 px wide, 2 px tall.
    for dx in range(2, 7):
        wx_dot(bmp, x + dx, y, idx)
    for dx in range(0, 9):
        wx_dot(bmp, x + dx, y + 1, idx)


def wx_wisps(bmp, frame):
    # Two thin clouds drift across the sun or moon at different heights and phases.
    cx, cy = WX_CX, WX_CY
    for x0, y in (((frame % 36) - 10, cy - 3), (((frame + 18) % 36) - 10, cy + 1)):
        wx_wisp(bmp, x0, y, 7)


def wx_draw(bmp, kind, frame):
    # Animated parts only. The static layer is drawn once by wx_static.
    for y in range(32):
        for x in range(27):
            bmp[x, y] = 0
    cx, cy = WX_CX, WX_CY
    drift = [0, 1, 2, 2, 1, 0, -1, -2][frame % 8] // 1
    if kind == "sun":
        wx_sun(bmp, cx, cy, 4, frame)
    elif kind == "partly":
        wx_sun(bmp, cx - 4, cy - 4, 3, frame)
        wx_wisps(bmp, frame)
    elif kind == "moonpart":
        wx_wisps(bmp, frame)
    elif kind == "cloud":
        wx_cloud(bmp, cx, cy - 2, drift)
    elif kind == "fog":
        for row in (cy - 6, cy - 2, cy + 2, cy + 6):
            drift = ((frame + row) % 3) - 1          # each band slides a pixel back and forth
            for x in range(cx - 10, cx + 10):
                wx_dot(bmp, x + drift, row, 6)
    elif kind in ("rain", "storm"):
        for k, x in enumerate((cx - 6, cx - 2, cx + 2, cx + 6)):
            y = cy + 4 + ((frame * 2 + k * 3) % 9)
            wx_dot(bmp, x, y, 3)
            wx_dot(bmp, x, y + 1, 3)
        if kind == "storm" and frame % 8 in (0, 1):
            for x, y in ((cx + 1, cy + 2), (cx, cy + 3), (cx + 1, cy + 4), (cx - 1, cy + 5), (cx, cy + 6)):
                wx_dot(bmp, x, y, 5)
    elif kind == "snow":
        for k, x in enumerate((cx - 6, cx - 2, cx + 2, cx + 6)):
            y = cy + 4 + ((frame + k * 3) % 9)
            sway = [0, 1, 0, -1][(frame + k) % 4]
            wx_dot(bmp, x + sway, y, 4)


WX_SHORT = {"thunderstorms": "t-storms", "thunderstorm": "t-storm", "scattered": "scat",
            "isolated": "isol", "possible": "poss", "chance": "chc"}


def wx_short_words(text):
    # Shorten long forecast words so each one fits the 9-character column.
    out = []
    for w in text.split():
        out.append(WX_SHORT.get(w.lower(), w)[:9])
    return " ".join(out)


def wx_page(dwell):
    if wx is None or "now_temp" not in wx:
        fetch_error(dwell, "WEATHER")
        return
    dark = wx_is_dark()
    v = wx["night"] if dark else wx["day"]
    text = v["short"]
    if dark:
        text = text.replace("Sunny", "Clear").replace("sunny", "clear")
    kind = wx_kind(text)
    if dark:
        kind = NIGHT_KIND.get(kind, kind)
    pal = displayio.Palette(len(WX_COLORS))
    pal.make_transparent(0)
    for i in range(1, len(WX_COLORS)):
        pal[i] = dim(WX_COLORS[i])
    g = displayio.Group()
    static = displayio.Bitmap(64, 32, len(WX_COLORS))
    wx_static(static, kind)
    g.append(displayio.TileGrid(static, pixel_shader=pal))
    # Two animation buffers. Each frame is drawn into the hidden one, then shown in one step,
    # so the panel never sees a half-cleared frame.
    bufs = [displayio.Bitmap(64, 32, len(WX_COLORS)) for _ in range(2)]
    tiles = [displayio.TileGrid(b, pixel_shader=pal) for b in bufs]
    tiles[1].hidden = True
    for t in tiles:
        g.append(t)
    # Text to the right of the icon (icon ends at x=26).
    line_x = 28
    put(g, line_x, 0, "WX", AMBER)
    put(g, line_x, 1, wx["now_temp"] + wx["now_unit"], VALUE)
    short = wrap(wx_short_words(text), 9, 3)
    for i, s_ in enumerate(short):
        put(g, line_x, 2 + i, s_, VALUE)
    display.root_group = g
    end = time.monotonic() + dwell
    frame = 0
    front = 0
    while True:
        back = 1 - front
        wx_draw(bufs[back], kind, frame)      # draw off-screen
        tiles[back].hidden = False            # show the finished frame
        tiles[front].hidden = True
        front = back
        frame += 1
        if time.monotonic() >= end:
            break
        nap(WX_FRAME_S)


# ---------- Net schedule ----------
def parse_nets(text):
    out = []
    for item in (text or "").split(";"):
        p = item.split(None, 4)
        if len(p) < 4:
            continue
        try:
            pri = int(p[0])
            day = p[1].upper()[:3]
            hh, mi = int(p[2][:2]), int(p[2][3:5])
        except (ValueError, IndexError):
            continue
        if day not in DAYS or len(p[2]) != 5 or p[2][2] != ":" or hh > 23 or mi > 59:
            continue
        out.append({"pri": pri, "day": day, "hh": hh, "mi": mi,
                    "freq": p[3], "name": p[4].strip() if len(p) > 4 else ""})
    return out


def next_net_start(n, now):
    # Net times are local. Work in local time, then convert the start back to UTC.
    off = local_offset(now) * 3600
    local_now = now + off
    day_start = local_now - (local_now % 86400)
    days = (DAYS.index(n["day"]) - weekday_of(local_now)) % 7
    start_local = day_start + days * 86400 + n["hh"] * 3600 + n["mi"] * 60
    if start_local <= local_now:
        start_local += 7 * 86400
    return start_local - off


# Which signal arcs show in each frame of the broadcast pulse (radius in pixels).
ARC_PULSE = [(3,), (3, 6), (6,), ()]


def draw_arcs(bmp, radii):
    # Clear the arc area (left of the text, above the tip), then draw the arcs for these radii.
    for y in range(10):
        for x in range(14):
            bmp[x, y] = 0
    for r in radii:
        for a in range(-60, 61, 15):
            rad = math.radians(a)
            bmp[round(6 + r * math.sin(rad)), round(9 - r * math.cos(rad))] = 1
            bmp[round(6 - r * math.sin(rad)), round(9 - r * math.cos(rad))] = 1


def nets_page(dwell):
    nets = parse_nets(setting("nets") or DEFAULT_NETS)
    g = displayio.Group()
    if not nets:
        put_y(g, 0, 0, "NETS", AMBER)
        put_y(g, 0, 10, "NONE SET", VALUE)
        put_y(g, 0, 18, "Add on web page", LABEL)
        display.root_group = g
        nap(dwell)
        return
    now = time.time()
    for n in nets:
        n["until"] = next_net_start(n, now) - now
    nets.sort(key=lambda n: (n["pri"], n["until"]))
    nxt = nets[0]
    bmp = canvas(g, [0, 0x3080FF])   # 1 tower
    # Tower: two legs, a cross brace, and a tip.
    for y in range(9, 21):
        frac = (y - 9) / 11.0
        for x in (round(6 - 5 * frac), round(6 + 5 * frac)):
            bmp[x, y] = 1
    bmp[6, 9] = 1
    for x in range(3, 10):
        bmp[x, 15] = 1
    # Signal arcs above the tip: an animated layer that pulses outward like a broadcast.
    arc_bufs, arc_tiles = dual_canvas(g, [0, 0x00FF00])   # 1 signal arcs
    put_y(g, 16, 0, "NEXT NET", LABEL)
    put_y(g, 16, 6, nxt["name"][:8], AMBER)
    put_y(g, 16, 13, "IN " + fmt_span(max(0, nxt["until"])), VALUE)
    put_y(g, 16, 20, nxt["freq"], LABEL)
    display.root_group = g
    end = time.monotonic() + dwell
    front = 1
    step = 0
    while True:
        back = 1 - front
        draw_arcs(arc_bufs[back], ARC_PULSE[step % len(ARC_PULSE)])
        front = present(arc_tiles, back)
        step += 1
        if time.monotonic() >= end:
            break
        nap(0.35)


def aurora_page(dwell):
    if kp_now is None:
        fetch_error(dwell, "KP")
        return
    lat = abs(float(setting("latitude") or 0))
    need = int(round(min(9, max(1, 5 + (50 - lat) * 0.25))))   # rough Kp needed at this latitude
    g = displayio.Group()
    bufs, tiles = dual_canvas(g, [0, 0x00FF00, 0xFFD040, 0xFF7020, 0xFF2020, 0x252530, 0xFFFFFF])

    def kp_bar(b, lit, frac=0.0):
        # lit full blocks (one per whole Kp), then the next block filled left to right by frac.
        part = max(1, int(round(frac * 6))) if frac > 0 and lit < 9 else 0
        for lvl in range(9):
            color = 1 if lvl < 4 else (2 if lvl < 5 else (3 if lvl < 7 else 4))
            if lvl + 1 == need:
                color = 6
            for y in range(25, 30):
                for x in range(lvl * 7, lvl * 7 + 6):
                    if lvl < lit:
                        b[x, y] = color
                    elif lvl == lit and x - lvl * 7 < part:
                        b[x, y] = color
                    else:
                        b[x, y] = 5
    put_y(g, 0, 0, "AURORA", AMBER)
    place(g, 0, 8, "{:.1f}".format(kp_now), WHITE, SPLASH_FONT, 1)
    visible = kp_now >= need
    put_y(g, 29, 8, "VISIBLE" if visible else "NOT YET", GREEN if visible else AMBER)
    put_y(g, 29, 17, "NEED Kp {}".format(need), VALUE)
    display.root_group = g
    end = time.monotonic() + dwell
    lit = min(9, int(kp_now))
    frac = kp_now - int(kp_now)
    steps = [lambda b, n=n: kp_bar(b, n) for n in range(0, lit)] + [lambda b: kp_bar(b, lit, frac)]
    show_frames(bufs, tiles, 1, steps, 0.1)
    nap(max(0, end - time.monotonic()))


def show_message(title, lines, dwell):
    # Title in amber on the first row, message lines in white below it.
    g = displayio.Group()
    put(g, 0, 0, title, AMBER)
    for i, text in enumerate(lines):
        put(g, 0, i + 1, text, WHITE)
    display.root_group = g
    nap(dwell)


def iss_span(sec):
    # Short countdown for the ISS line: "10h 03m" or "04m 12s", so it fits the panel.
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return "{}h {:02d}m".format(h, m)
    return "{:02d}m {:02d}s".format(m, s)


def iss_page(dwell):
    if not (setting("n2yo_key") or "").strip():
        show_message("ISS PASS", ["Add N2YO key", "on web page"], dwell)
        return
    if iss_pass is None:
        show_message("ISS PASS", ["No visible pass", "in next 2 days"], dwell)
        return
    now = time.time()
    remain = iss_pass["start"] - now
    off = local_offset(now)
    start_h = ((iss_pass["start"] % 86400) / 3600.0 + off) % 24
    t12, suf = fmt12(start_h)
    g = displayio.Group()
    bmp = canvas(g, [0, 0x3080FF, 0xFFFFFF, 0xFFD040])   # 1 horizon, 2 pass arc, 3 peak marker
    for x in range(64):
        bmp[x, 30] = 1
    peak = 30 - int(14 * max(0.0, min(90.0, iss_pass["max_el"])) / 90.0)
    for x in range(2, 62):
        t = (x - 2) / 59.0
        y = 30 - int((30 - peak) * 4 * t * (1 - t))
        bmp[x, y] = 2
    bmp[32, peak] = 3
    put_y(g, 0, 0, "ISS PASS", AMBER)
    put_y(g, 0, 8, t12 + suf, WHITE)
    if remain <= 0:
        put_y(g, 30, 0, "NOW", GREEN)
    else:
        if iss_pass.get("from") and iss_pass.get("to"):
            dtxt = "%s>%s" % (iss_pass["from"], iss_pass["to"])
            put_y(g, max(0, 63 - text_width(dtxt, SMALL_FONT)), 0, dtxt, WHITE)
        txt = "IN " + iss_span(remain)
        put_y(g, max(0, 63 - text_width(txt, SMALL_FONT)), 8, txt, GREEN)   # right-aligned, never clipped
    display.root_group = g
    if remain <= 0:
        # Passing now: show where the station is from here, for the second part of the dwell.
        nap(dwell * 0.6)
        if fetch_iss() and iss is not None and setting("latitude") is not None:
            az, el = look_angles(float(setting("latitude") or 0), float(setting("longitude") or 0),
                                 iss[0], iss[1], iss_alt)
            ap = COMPASS16[int((az + 11.25) // 22.5) % 16]
            show_message("ISS NOW", ["Az %d deg %s" % (int(round(az)) % 360, ap),
                                     "El %d deg" % int(round(el))], dwell * 0.4)
        else:
            nap(dwell * 0.4)
        return
    nap(dwell * 0.6)
    # Second view: how long the pass lasts, how high it gets, and where it runs.
    dur = int(iss_pass["dur"])
    vis = int(iss_pass.get("vis", 0))
    lines = ["Radio %dm %02ds" % (dur // 60, dur % 60),
             "Visible %dm %02ds" % (vis // 60, vis % 60),
             "Peak %d deg" % int(round(iss_pass["max_el"]))]
    if iss_pass.get("from") and iss_pass.get("to"):
        lines.append("From %s to %s" % (iss_pass["from"], iss_pass["to"]))
    show_message("ISS PASS", lines, dwell * 0.4)


METEOR_SHOWERS = [
    ("QUADRANTIDS", 1, 4, 120), ("LYRIDS", 4, 22, 18), ("ETA AQUARIDS", 5, 6, 50),
    ("PERSEIDS", 8, 12, 100), ("ORIONIDS", 10, 21, 20), ("LEONIDS", 11, 17, 15),
    ("GEMINIDS", 12, 14, 150), ("URSIDS", 12, 22, 10),
]


def next_shower(now):
    t = time.localtime(now)
    best = None
    for name, mo, d, zhr in METEOR_SHOWERS:
        peak = utc_epoch(t.tm_year, mo, d, 0, 0)
        if peak < now - 86400:
            peak = utc_epoch(t.tm_year + 1, mo, d, 0, 0)
        if best is None or peak < best[1]:
            best = (name, peak, zhr)
    return best


def meteor_page(dwell):
    now = time.time()
    name, peak, zhr = next_shower(now)
    days = int((peak - now) // 86400) + 1 if peak > now else 0
    g = displayio.Group()
    bmp = canvas(g, [0, 0xFFFFFF, 0x808090, 0x404050])   # streak head, tail, far tail
    put_y(g, 0, 0, "METEORS", AMBER)
    put_y(g, 0, 6, name[:10], VALUE)
    put_y(g, 0, 13, "PEAK IN", LABEL)
    num = str(days)
    place(g, 0, 20, num, WHITE, SPLASH_FONT, 1)
    put_y(g, text_width(num, SPLASH_FONT) + 3, 24, "DAYS", LABEL)
    display.root_group = g
    end = time.monotonic() + dwell
    f = 0
    while True:
        for y in range(32):
            for x in range(40, 64):
                bmp[x, y] = 0
        hx = 63 - (f * 3) % 26
        hy = 3 + (f * 2) % 18
        for k, idx in enumerate((1, 2, 2, 3, 3)):
            tx, ty = hx + k * 2, hy - k
            if 40 <= tx < 64 and 0 <= ty < 32:
                bmp[tx, ty] = idx
        f += 1
        if time.monotonic() >= end:
            break
        nap(0.12)


# ---------- Page cycle ----------
# Order matters: this is the order the screens appear after the clock.
def wx_alert_page(dwell):
    # Shows only when the National Weather Service has an active alert for this location.
    # The red border flashes; the text stays put.
    if wx is None or not wx.get("alert"):
        return
    g = displayio.Group()
    bufs, tiles = dual_canvas(g, [0, 0xFF2020])   # dual_canvas applies the brightness
    put(g, 0, 0, "WX ALERT", AMBER)
    for i, text in enumerate(wrap(wx["alert"], 15, 4)):
        put(g, 0, i + 1, text, WHITE)
    def border(b):
        for x in range(64):
            b[x, 0] = 1
            b[x, 31] = 1
        for y in range(32):
            b[0, y] = 1
            b[63, y] = 1
    def clear(b):
        for y in range(32):
            for x in range(64):
                b[x, y] = 0
    display.root_group = g
    end = time.monotonic() + dwell
    front = 1
    while time.monotonic() < end:
        front = show_frames(bufs, tiles, front, [border, clear], 0.5)


PAGES = [
    ("solar", solar_page, webcfg.PAGE_DWELL["solar"]),
    ("bands", bands_page, webcfg.PAGE_DWELL["bands"]),
    ("dxspots", dx_page, webcfg.PAGE_DWELL["dxspots"]),
    ("earth", earth_page, webcfg.PAGE_DWELL["earth"]),
    ("sun", sun_page, webcfg.PAGE_DWELL["sun"]),
    ("moon", moon_page, webcfg.PAGE_DWELL["moon"]),
    ("zones", zones_page, webcfg.PAGE_DWELL["zones"]),
    ("contest", contests_page, webcfg.PAGE_DWELL["contest"]),
    ("weather", wx_page, webcfg.PAGE_DWELL["weather"]),
    ("wxalert", wx_alert_page, webcfg.PAGE_DWELL["wxalert"]),
    ("nets", nets_page, webcfg.PAGE_DWELL["nets"]),
    ("aurora", aurora_page, webcfg.PAGE_DWELL["aurora"]),
    ("iss", iss_page, webcfg.PAGE_DWELL["iss"]),   # pass graphic: 14 s, then the details: 10 s
    ("meteor", meteor_page, webcfg.PAGE_DWELL["meteor"]),
]


def safe(page, *args):
    try:
        page(*args)
    except Exception as e:
        print("page error:", e)
        show_lines(["ERR", str(e)[:16]], AMBER, 3, SMALL_FONT, SMALL_LINE_H)


def show_address(dwell):
    # Shown once at startup: title, Wi-Fi status, then the address for the settings page.
    ok = False
    try:
        ok = wifi.radio.connected
        ip = str(wifi.radio.ipv4_address) if ok else "no address"
    except Exception:
        ip = "no address"
    page_group = displayio.Group()
    put(page_group, 0, 0, "MY HAM DASH", AMBER)
    if ok:
        put(page_group, 0, 1, "CONNECTED", GREEN)
    else:
        put(page_group, 0, 1, "NOT CONNECTED", ALERT)
    put(page_group, 0, 2, ip, TEAL)
    put(page_group, 0, 3, "web port 8080", TEAL)
    display.root_group = page_group
    nap(dwell)


# ---------- Main ----------
if __name__ == "__main__":
    wifi.radio.hostname = "hamdash"
    connected = connect_wifi()
    if connected:
        sync_time()
    show_address(15)   # one-time: shows Wi-Fi status and the settings address
    last_sync = time.monotonic()
    last_retry = time.monotonic()

    while True:
        if not wifi.radio.connected and time.monotonic() - last_retry > 300:
            last_retry = time.monotonic()
            connected = connect_wifi()
            if connected:
                sync_time()
                last_sync = time.monotonic()
        if wifi.radio.connected and time.monotonic() - last_sync > 3600:
            sync_time()
            last_sync = time.monotonic()
        if wifi.radio.connected and time.monotonic() >= next_prop_fetch:
            fetch_propagation()
        if wifi.radio.connected and time.monotonic() >= next_iss_fetch:
            fetch_iss()
        if wifi.radio.connected and (screen_on("weather") or screen_on("wxalert")) and time.monotonic() >= next_wx_fetch:
            wx_fetch()
        if wifi.radio.connected and screen_on("aurora") and time.monotonic() >= next_kp_fetch:
            fetch_kp()
        if wifi.radio.connected and screen_on("iss") and time.monotonic() >= next_pass_fetch:
            fetch_iss_pass()
        if wifi.radio.connected and web is None and pool is not None:
            try:
                web = webcfg.Web(pool, setting)
                print("settings page on port", webcfg.PORT)
            except Exception as e:
                print("web start:", e)

        if wifi.radio.connected:
            if screen_on("splash"):
                safe(splash_page, setting("splash_dwell") or 12)
            if screen_on("photo"):
                safe(photo_page, setting("photo_dwell") or 8)
        if screen_on("clock") or not wifi.radio.connected:
            clock_page(dwell_for("clock"))
        if wifi.radio.connected:
            for name, page, _dwell in PAGES:
                if screen_on(name):
                    safe(page, dwell_for(name))
        else:
            safe(setup_page, 10)
        nap(0.5)   # keeps the web page responsive even if every screen is off
