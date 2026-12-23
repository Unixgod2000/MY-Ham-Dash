# webcfg.py - MY Ham Dash settings page, served on port 8080.
# Plain CircuitPython only: socketpool sockets, os, microcontroller.
# Saving rewrites secrets.py and reboots the board so the new values load.

import os
import time
import microcontroller

PORT = 8080
SECRETS_PATH = "/secrets.py"
PCMODE_PATH = "/PCMODE"
PHOTO_PATH = "/photo.bin"
PHOTO_PAL_BYTES = 256 * 3
PHOTO_IDX_BYTES = 64 * 32

SCREEN_LABELS = [
    ("splash", "Splash"),
    ("photo", "Photo (after splash)"),
    ("clock", "Clock (time, date, grid)"),
    ("solar", "Solar (flux and K-index)"),
    ("bands", "Band conditions"),
    ("dxspots", "DX cluster spots"),
    ("earth", "Earth day/night map + ISS"),
    ("sun", "Sun rise / set"),
    ("moon", "Moon phase"),
    ("zones", "World clock"),
    ("contest", "Contest countdown"),
    ("weather", "Local weather"),
    ("wxalert", "Weather alert (shows only when active)"),
    ("nets", "Net schedule"),
    ("aurora", "Aurora / Kp index"),
    ("iss", "ISS pass (needs N2YO key). Graphic 14 s, then details 10 s"),
    ("meteor", "Meteor showers"),
]

# Seconds each screen stays on the board (code.py reads these). Splash and photo use their own settings.
PAGE_DWELL = {
    "clock": 10, "solar": 12, "bands": 15, "dxspots": 12, "earth": 15, "sun": 12,
    "moon": 12, "zones": 12, "contest": 12, "weather": 12, "wxalert": 12, "nets": 12,
    "aurora": 12, "iss": 24, "meteor": 15,
}

SPLASH_STYLES = [
    ("graffiti", "Graffiti drip"),
    ("plain", "Plain text"),
    ("stamp", "Stamp (letter flash)"),
    ("neon", "Neon (colors cycle)"),
    ("scroll", "Scroll-in from right"),
    ("rain", "Rain (drips, then white)"),
    ("grid", "Grid tag (grid under call)"),
    ("random", "Random each time"),
]

SETTING_KEYS = [
    "ssid", "password", "callsign", "latitude", "longitude", "tz_offset",
    "brightness", "splash_style", "splash_dwell", "photo_dwell", "world_style",
    "world_zones", "contests", "us_dst", "dx_cluster", "nets", "n2yo_key", "web_pass", "DWELL",
]

CSS = (
    "body{font-family:sans-serif;max-width:460px;margin:auto;padding:10px;background:#111;color:#eee}"
    "h2{color:#fc0}"
    ".row{display:flex;align-items:center;gap:8px}"
    ".row label{flex:1}"
    ".dw{display:flex;align-items:center;flex:none}"
    ".dw input{width:52px;margin:0 4px 0 0}"
    "fieldset{border:1px solid #444;margin:0 0 12px;padding:8px}"
    "legend{color:#0cf;padding:0 4px}"
    "label{display:block;margin:4px 0;font-size:14px}"
    "input[type=text],input[type=password],input[type=number],select"
    "{width:100%;box-sizing:border-box;padding:6px;margin-top:2px;background:#222;color:#eee;border:1px solid #555}"
    "input[type=checkbox]{transform:scale(1.2);margin-right:6px}"
    "button{padding:10px 18px;font-size:16px;margin-top:8px}"
    ".msg{color:#fc0;font-weight:bold}.note{color:#888;font-size:12px}"
)


# ---------- Form and HTTP helpers ----------

def url_decode(s):
    s = s.replace("+", " ")
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "%" and i + 2 < len(s):
            try:
                out.append(chr(int(s[i + 1:i + 3], 16)))
                i += 3
                continue
            except ValueError:
                pass
        out.append(c)
        i += 1
    return "".join(out)


def parse_form(body):
    fields = {}
    for pair in body.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            fields[url_decode(k)] = url_decode(v)
        elif pair:
            fields[url_decode(pair)] = ""
    return fields


def esc(value):
    s = "" if value is None else str(value)
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))


def num(text, lo, hi):
    v = float(text or "")
    if v < lo or v > hi:
        raise ValueError("out of range")
    return v


def recv_some(conn, n):
    # CircuitPython sockets have recv_into, not recv. The request often arrives a moment
    # after the connection is accepted, so wait (up to about 3 s) instead of failing with EAGAIN.
    buf = bytearray(n)
    end = time.monotonic() + 3
    while True:
        try:
            got = conn.recv_into(buf)
            return bytes(buf[:got])
        except OSError as e:
            if e.args and e.args[0] == 11 and time.monotonic() < end:   # EAGAIN: no data yet
                time.sleep(0.02)
                continue
            raise


def read_request(conn):
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 4096:
        chunk = recv_some(conn, 512)
        if not chunk:
            break
        data += chunk
    parts = data.split(b"\r\n\r\n", 1) + [b""]
    head, body = parts[0], parts[1]
    lines = head.split(b"\r\n")
    first = lines[0].decode().split(" ")
    method, path = first[0], first[1]
    clen = 0
    for line in lines[1:]:
        if line.lower().startswith(b"content-length:"):
            clen = int(line.split(b":", 1)[1].strip().decode())
    while len(body) < clen:
        chunk = recv_some(conn, clen - len(body))
        if not chunk:
            break
        body += chunk
    return method, path, body.decode()


def send_html(conn, html, ctype="text/html"):
    body = html.encode()
    head = ("HTTP/1.1 200 OK\r\nContent-Type: " + ctype + "\r\n"
            "Content-Length: %d\r\nConnection: close\r\n\r\n" % len(body))
    data = head.encode() + body
    sent = 0
    end = time.monotonic() + 5
    while sent < len(data):
        try:
            sent += conn.send(data[sent:])
        except OSError as e:
            # EAGAIN: the send buffer is full, so wait for it to drain and try again.
            if e.args and e.args[0] == 11 and time.monotonic() < end:
                time.sleep(0.02)
                continue
            raise


# ---------- secrets.py and PC mode ----------

def write_secrets(vals, screens, path=SECRETS_PATH):
    lines = ["# MY Ham Dash settings, written by the web page. Safe to edit by hand.", ""]
    for key in SETTING_KEYS:
        lines.append("%s = %r" % (key, vals[key]))
    lines.append("SCREENS = %r" % (screens,))
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def pc_mode_on():
    try:
        os.stat(PCMODE_PATH)
        return True
    except OSError:
        return False


def set_pcmode(on):
    try:
        if on:
            open(PCMODE_PATH, "w").close()
        else:
            os.remove(PCMODE_PATH)
    except OSError:
        pass


# ---------- Photo upload ----------
# The browser converts the picked photo to 64x32 RGB332 (with dithering) and
# posts it as hex: 768 palette bytes then 2048 index bytes. The board stores them as /photo.bin.
PHOTO_JS = r"""
function $(i){return document.getElementById(i)}
var photoImg=null, photoHex='';
// Photo to panel: crop, gamma (LED drive = (sRGB/255)^gamma), adaptive 256-color palette
// (k-means), Floyd-Steinberg dither. Output: 768 palette bytes + 2048 index bytes, as hex.
function convertPhoto(d, W, H, opts) {
  var clamp = function (v, a, b) { return Math.min(Math.max(v, a), b); };
  var gam = opts.gamma, dith = opts.dither, PAL = 256, N = W * H, i, k;
  var gray = !!opts.gray, cont = clamp(opts.contrast || 0, 0, 1);
  // Work on sRGB values first: optional grayscale, then optional contrast stretch.
  var src = new Float32Array(N * 3);
  for (i = 0; i < N; i++) for (k = 0; k < 3; k++) src[i * 3 + k] = d[i * 4 + k];
  if (gray) for (i = 0; i < N; i++) {
    var L = 0.299 * src[i * 3] + 0.587 * src[i * 3 + 1] + 0.114 * src[i * 3 + 2];
    src[i * 3] = src[i * 3 + 1] = src[i * 3 + 2] = L;
  }
  if (cont > 0) {
    // Stretch the 2nd..98th percentile of luminance to full range. One mapping for all
    // channels so hue is preserved; cont blends between no change (0) and full stretch (1).
    var lum = new Float32Array(N);
    for (i = 0; i < N; i++) lum[i] = 0.299 * src[i * 3] + 0.587 * src[i * 3 + 1] + 0.114 * src[i * 3 + 2];
    var srt = Float32Array.from(lum).sort();
    var lo = srt[Math.floor(N * 0.02)], hi = srt[Math.min(N - 1, Math.floor(N * 0.98))];
    if (hi - lo > 1) {
      var sc = 255 / (hi - lo);
      for (i = 0; i < N * 3; i++) {
        var st = clamp((src[i] - lo) * sc, 0, 255);
        src[i] = clamp(src[i] + (st - src[i]) * cont, 0, 255);
      }
    }
  }
  var px = new Float32Array(N * 3);
  for (i = 0; i < N * 3; i++) px[i] = 255 * Math.pow(src[i] / 255, gam);

  var cen = new Float32Array(PAL * 3);
  var order = [];
  for (i = 0; i < N; i++) order.push(i);
  order.sort(function (a, b) {
    return (px[a * 3] + px[a * 3 + 1] + px[a * 3 + 2]) - (px[b * 3] + px[b * 3 + 1] + px[b * 3 + 2]);
  });
  for (k = 0; k < PAL; k++) {
    var s = order[Math.floor(k * N / PAL)];
    for (var c3 = 0; c3 < 3; c3++) cen[k * 3 + c3] = px[s * 3 + c3];
  }
  function nearest(r, g, b) {
    var best = 0, bd = 1e18;
    for (var j = 0; j < PAL; j++) {
      var dr = r - cen[j * 3], dg = g - cen[j * 3 + 1], db = b - cen[j * 3 + 2];
      var dd = dr * dr + dg * dg + db * db;
      if (dd < bd) { bd = dd; best = j; }
    }
    return best;
  }
  for (var it = 0; it < 10; it++) {
    var sum = new Float64Array(PAL * 3), cnt = new Int32Array(PAL);
    for (i = 0; i < N; i++) {
      var a = nearest(px[i * 3], px[i * 3 + 1], px[i * 3 + 2]);
      cnt[a]++;
      for (k = 0; k < 3; k++) sum[a * 3 + k] += px[i * 3 + k];
    }
    for (var j = 0; j < PAL; j++) if (cnt[j]) for (k = 0; k < 3; k++) cen[j * 3 + k] = sum[j * 3 + k] / cnt[j];
  }

  var buf = new Float32Array(px), out = new Uint8Array(N);
  function add(xx, yy, er, eg, eb, f) {
    if (xx < 0 || xx >= W || yy >= H) return;
    var p = (yy * W + xx) * 3;
    buf[p] += er * f; buf[p + 1] += eg * f; buf[p + 2] += eb * f;
  }
  for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) {
    var q = y * W + x, p3 = q * 3;
    var r = clamp(buf[p3], 0, 255), g = clamp(buf[p3 + 1], 0, 255), b = clamp(buf[p3 + 2], 0, 255);
    var idx = nearest(r, g, b);
    out[q] = idx;
    if (dith) {
      var er = r - cen[idx * 3], eg = g - cen[idx * 3 + 1], eb = b - cen[idx * 3 + 2];
      add(x + 1, y, er, eg, eb, 7 / 16); add(x - 1, y + 1, er, eg, eb, 3 / 16);
      add(x, y + 1, er, eg, eb, 5 / 16); add(x + 1, y + 1, er, eg, eb, 1 / 16);
    }
  }
  var hx = [];
  function hex2(v) { return ('0' + v.toString(16)).slice(-2); }
  for (k = 0; k < PAL; k++) for (var c4 = 0; c4 < 3; c4++) hx.push(hex2(Math.round(clamp(cen[k * 3 + c4], 0, 255))));
  for (i = 0; i < N; i++) hx.push(hex2(out[i]));
  return hx.join('');
}

function photoOpts(){
  return {gamma:+$('pg').value||1.4, dither:$('pd').checked,
          gray:$('pk').checked, contrast:+$('pc').value||0};
}
function cropTo64(im){
  var z=+$('pz').value||1.8, fx=+$('px').value, fy=+$('py').value;
  var IW=im.width, IH=im.height, cw=IW/z, ch=cw/2;
  var x0=Math.min(Math.max(fx*IW-cw/2,0),IW-cw), y0=Math.min(Math.max(fy*IH-ch/2,0),IH-ch);
  var c=document.createElement('canvas'); c.width=64; c.height=32;
  var cx=c.getContext('2d'); cx.imageSmoothingQuality='high';
  cx.drawImage(im,x0,y0,cw,ch,0,0,64,32);
  return cx.getImageData(0,0,64,32).data;
}
function showPreview(hex){
  var b=[]; for(var i=0;i<hex.length;i+=2) b.push(parseInt(hex.substr(i,2),16));
  var pv=$('pv').getContext('2d'), pim=pv.createImageData(64,32);
  for(var q=0;q<2048;q++){
    var idx=b[768+q]*3;
    pim.data[q*4]=b[idx]; pim.data[q*4+1]=b[idx+1]; pim.data[q*4+2]=b[idx+2]; pim.data[q*4+3]=255;
  }
  pv.putImageData(pim,0,0);
}
function redo(){
  if(!photoImg) return;
  $('ps').textContent='Converting...';
  setTimeout(function(){
    var d=cropTo64(photoImg);
    photoHex=convertPhoto(d,64,32,photoOpts());
    showPreview(photoHex);
    $('ps').textContent='Preview ready. Upload when it looks right.';
  },10);
}
$('pf').onchange=function(){
  var f=this.files[0]; if(!f) return;
  var im=new Image(); im.onload=function(){ photoImg=im; redo(); };
  im.src=URL.createObjectURL(f);
};
['pz','px','py','pg','pd','pk','pc'].forEach(function(id){ $(id).onchange=redo; });
$('pu').onclick=function(){
  if(!photoHex){ $('ps').textContent='Choose a photo first.'; return; }
  $('ps').textContent='Uploading...';
  fetch('/photo',{method:'POST',headers:{'Content-Type':'text/plain'},body:photoHex})
    .then(function(r){return r.text();})
    .then(function(t){ $('ps').textContent=t; })
    .catch(function(e){ $('ps').textContent='Upload failed: '+e; });
};
"""


def photo_present():
    try:
        os.stat(PHOTO_PATH)
        return True
    except OSError:
        return False


def photo_section():
    return ("<fieldset><legend>Photo (after splash)</legend>"
            "<p class=note>Current photo on board: " + ("yes" if photo_present() else "none") + "</p>"
            "<input type=file id=pf accept='image/*'>"
            "<label>Zoom (1 = full width, larger = tighter)<input id=pz type=number step=0.1 min=1 max=4 value=1.8></label>"
            "<label>Focus left-right, 0 to 1<input id=px type=number step=0.01 min=0 max=1 value=0.51></label>"
            "<label>Focus top-bottom, 0 to 1<input id=py type=number step=0.01 min=0 max=1 value=0.40></label>"
            "<label>Gamma (1 = as photo, higher = darker midtones)<input id=pg type=number step=0.1 min=1 max=3 value=1.4></label>"
            "<label><input type=checkbox id=pd checked>Dither (smoother, recommended)</label>"
            "<label><input type=checkbox id=pk>Grayscale (often cleaner on LEDs)</label>"
            "<label>Contrast stretch, 0 (off) to 1 (full)<input id=pc type=number step=0.1 min=0 max=1 value=0.6></label>"
            "<canvas id=pv width=64 height=32 style='width:256px;height:128px;image-rendering:pixelated;background:#000;margin:6px 0'></canvas>"
            "<button type=button id=pu>Upload photo to board</button>"
            "<p class=note id=ps></p>"
            "<script>" + PHOTO_JS + "</script></fieldset>")


# ---------- Page ----------

def text_in(name, label, value, kind="text", extra=""):
    return "<label>%s<input name=%s type=%s value='%s' %s></label>" % (
        label, name, kind, esc(value), extra)


def select_in(name, label, options, current):
    opts = "".join("<option value=%s%s>%s</option>" % (
        v, " selected" if v == current else "", t) for v, t in options)
    return "<label>%s<select name=%s>%s</select></label>" % (label, name, opts)


def check_in(name, label, checked):
    return "<label><input type=checkbox name=%s%s>%s</label>" % (
        name, " checked" if checked else "", label)


def page(get, msg="", reload_after=None):
    # reload_after: seconds, then the browser loads "/" (the settings page), so the address bar
    # shows the settings URL instead of /save.
    screens = get("SCREENS") or {}
    refresh = ("<meta http-equiv=refresh content='%d;url=/'>" % reload_after) if reload_after else ""
    parts = [
        "<!DOCTYPE html><html><head><meta name=viewport "
        "content='width=device-width,initial-scale=1'>" + refresh,
        "<title>MY Ham Dash</title><style>", CSS, "</style></head><body>",
        "<h2>MY Ham Dash settings</h2>",
    ]
    if msg:
        parts.append("<p class=msg>" + esc(msg) + "</p>")
    parts.append("<form method=post action=/save>")

    parts.append("<fieldset><legend>Station</legend>")
    parts.append(text_in("ssid", "Wi-Fi network (SSID)", get("ssid")))
    parts.append(text_in("password", "Wi-Fi password (blank keeps current)", "", "password"))
    parts.append(text_in("callsign", "Callsign", get("callsign")))
    parts.append(text_in("latitude", "Latitude (north +)", get("latitude"), "number", "step=any"))
    parts.append(text_in("longitude", "Longitude (west -)", get("longitude"), "number", "step=any"))
    parts.append(text_in("tz_offset", "UTC offset, standard time (-5 for Eastern)",
                         get("tz_offset"), "number", "step=any"))
    parts.append(check_in("us_dst", "Automatic US daylight saving time", get("us_dst")))
    parts.append("</fieldset>")

    parts.append("<fieldset><legend>Display</legend>")
    parts.append(text_in("brightness", "Brightness, 0.01 to 1.0",
                         get("brightness"), "number", "step=any"))
    parts.append(select_in("splash_style", "Splash style", SPLASH_STYLES, get("splash_style")))
    parts.append(text_in("splash_dwell", "Splash seconds (3 to 60)", get("splash_dwell"), "number"))
    parts.append(text_in("photo_dwell", "Photo seconds (2 to 120)", get("photo_dwell"), "number"))
    parts.append("</fieldset>")

    parts.append("<fieldset><legend>Data screens</legend>")
    parts.append(text_in("world_zones", "World clock zones (NAME:offset, up to 4)",
                         get("world_zones")))
    parts.append(select_in("world_style", "World clock style",
                           [("analog", "Analog dial"), ("digital", "Digital: HH over MM")],
                           get("world_style") or "analog"))
    parts.append(text_in("contests", "Contests: NAME | rule; ... (4SAT JUN 1800 = recurring UTC, 2027-06-26 18:00 = one time UTC)",
                         get("contests")))
    parts.append(text_in("dx_cluster", "DX cluster telnet host:port (blank = off)",
                         get("dx_cluster")))
    parts.append(text_in("nets", "Nets: PRI DAY HH:MM FREQ NAME; ... (local time, PRI 1 = first)",
                         get("nets")))
    parts.append(text_in("n2yo_key", "N2YO API key (free at n2yo.com, needed for ISS passes)",
                         get("n2yo_key")))
    dwell = get("DWELL") or {}
    for name, label in SCREEN_LABELS:
        box = check_in("scr_" + name, label, screens.get(name, True))
        if name in PAGE_DWELL:
            # Seconds this screen stays on the board, 3 to 120; blank or bad values keep the default.
            box += "<span class=dw><input name=dw_%s type=number min=3 max=120 value=%d><span>s</span></span>" % (
                name, int(dwell.get(name, PAGE_DWELL[name])))
        parts.append("<div class=row>" + box + "</div>")
    parts.append("</fieldset>")

    parts.append("<fieldset><legend>Security</legend>")
    parts.append(text_in("web_pass", "Current web password (required to save)", "", "password"))
    parts.append(text_in("new_web_pass", "New web password (blank keeps current)", "", "password"))
    parts.append(check_in("pc_mode", "Leave drive for PC editing on next boot", pc_mode_on()))
    parts.append("<p class=note>PC mode blocks web saves. To return to web mode, "
                 "delete /PCMODE from the PC and reset the board.</p>")
    parts.append("</fieldset>")

    parts.append("<button type=submit>Save and restart</button></form>")
    parts.append(photo_section())
    parts.append("</body></html>")
    return "".join(parts)


# ---------- Server ----------

class Web:
    def __init__(self, pool, get):
        self.get = get
        self.reboot = False
        self.sock = pool.socket(pool.AF_INET, pool.SOCK_STREAM)
        self.sock.setsockopt(pool.SOL_SOCKET, pool.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", PORT))
        self.sock.listen(2)
        self.sock.settimeout(0)

    def poll(self):
        try:
            conn, _addr = self.sock.accept()
        except OSError:
            return          # nothing waiting
        try:
            conn.settimeout(3)
            method, path, body = read_request(conn)
            if method == "POST" and path.startswith("/save"):
                html = self.save(parse_form(body))
            elif method == "POST" and path.startswith("/photo"):
                send_html(conn, self.save_photo(body), "text/plain")
                return
            else:
                html = page(self.get)
            send_html(conn, html)
        except Exception as e:
            print("web:", e)
        finally:
            conn.close()
        if self.reboot:
            microcontroller.reset()

    def save_photo(self, body):
        hx = body.strip()
        if len(hx) != 2 * (PHOTO_PAL_BYTES + PHOTO_IDX_BYTES):
            return "Photo data was the wrong size. Nothing was saved."
        try:
            data = bytes([int(hx[i:i + 2], 16) for i in range(0, len(hx), 2)])
        except ValueError:
            return "Photo data was not valid. Nothing was saved."
        try:
            with open(PHOTO_PATH, "wb") as f:
                f.write(data)
        except OSError:
            return "Could not write the photo. Storage may be in PC mode."
        return "Photo saved. It shows after the splash screen."

    def save(self, form):
        get = self.get
        if pc_mode_on():
            return page(get, "PC mode is on, so the web page cannot write. "
                             "Delete /PCMODE from the PC and reset the board.")
        if form.get("web_pass", "") != (get("web_pass") or "hamdash1"):
            return page(get, "Current web password is wrong. Nothing was saved.")
        try:
            vals = {
                "ssid": form.get("ssid", "").strip() or get("ssid") or "",
                "password": form.get("password", "") or get("password") or "",
                "callsign": form.get("callsign", "").strip().upper()[:12],
                "latitude": num(form.get("latitude"), -90, 90),
                "longitude": num(form.get("longitude"), -180, 180),
                "tz_offset": num(form.get("tz_offset"), -12, 14),
                "brightness": num(form.get("brightness"), 0.01, 1.0),
                "splash_style": form.get("splash_style", "graffiti"),
                "world_style": "digital" if form.get("world_style") == "digital" else "analog",
                "splash_dwell": int(num(form.get("splash_dwell"), 3, 60)),
                "photo_dwell": int(num(form.get("photo_dwell"), 2, 120)),
                "world_zones": form.get("world_zones", "").strip()[:60],
                "contests": form.get("contests", "").strip()[:240],
                "us_dst": "us_dst" in form,
                "dx_cluster": form.get("dx_cluster", "").strip()[:60],
                "nets": form.get("nets", "").strip()[:240],
                "n2yo_key": form.get("n2yo_key", "").strip()[:40],
                "web_pass": form.get("new_web_pass", "").strip() or get("web_pass") or "hamdash1",
            }
        except ValueError:
            return page(get, "A number is missing or out of range. Nothing was saved.")
        if vals["splash_style"] not in [s for s, _t in SPLASH_STYLES]:
            vals["splash_style"] = "graffiti"
        screens = {}
        for name, _label in SCREEN_LABELS:
            screens[name] = ("scr_" + name) in form
        dwell = {}
        for name in PAGE_DWELL:
            try:
                dwell[name] = int(num(form.get("dw_" + name), 3, 120))
            except ValueError:
                dwell[name] = PAGE_DWELL[name]
        vals["DWELL"] = dwell
        try:
            write_secrets(vals, screens)
        except OSError:
            return page(get, "Could not write secrets.py. Nothing was saved.")
        set_pcmode("pc_mode" in form)
        self.reboot = True
        # Show the values just saved (the board is still running the old ones until it restarts).
        def saved_get(key):
            if key == "SCREENS":
                return screens
            return vals.get(key, get(key))
        return page(saved_get, "Saved. The board is restarting and this page will reload in about 15 seconds.",
                    reload_after=15)
