# -*- coding: utf-8 -*-
"""
CHUZA TOOLS — All-in-One Toolkit (single-file Flask app)
Style: Royal Navy + Gold (user-approved final). Light mode = cream/navy/gold.
Downloader backend: yt-dlp (same approach as Playza). MP3 downloads are REAL mp3:
yt-dlp extracts audio and ffmpeg (bundled in Docker image) converts to mp3.
TTS MP3 save: no reliable free no-key TTS endpoint was verified, so the TTS tool
ships speechSynthesis playback only (no fake MP3 button) — see BUILD notes.
"""
import os, json, time, uuid, shutil, threading, urllib.request, urllib.error
from datetime import datetime, date
from functools import wraps

from flask import (Flask, request, session, redirect, url_for, jsonify,
                   render_template_string, send_file, abort, make_response, flash)
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("CHUZATOOLS_DATA_DIR", os.path.join(APP_DIR, "data"))
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "db.json")
DL_DIR = os.path.join(DATA_DIR, "downloads")
os.makedirs(DL_DIR, exist_ok=True)

OWNER_EMAIL = "chuzajani1@gmail.com"
BONUS_SECONDS = 24 * 3600

app = Flask(__name__)
app.secret_key = os.environ.get("CHUZATOOLS_SECRET", "chuza-tools-dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024

_db_lock = threading.Lock()

DEFAULT_TOOLS = [
    {"slug": "video-downloader", "name": "Video Downloader", "icon": "⬇", "badge": "HOT", "on": True, "sort": 1},
    {"slug": "tiktok-downloader", "name": "TikTok Downloader", "icon": "🎵", "badge": "", "on": True, "sort": 2},
    {"slug": "text-to-speech", "name": "Text to Speech", "icon": "♪", "badge": "NEW", "on": True, "sort": 3},
    {"slug": "image-resizer", "name": "Image Resizer", "icon": "▣", "badge": "", "on": True, "sort": 4},
    {"slug": "image-compressor", "name": "Image Compressor", "icon": "🗜", "badge": "NEW", "on": True, "sort": 5},
    {"slug": "cv-maker", "name": "CV Maker Pro", "icon": "✎", "badge": "", "on": True, "sort": 6},
    {"slug": "holy-quran", "name": "Holy Quran", "icon": "☾", "badge": "", "on": True, "sort": 7},
    {"slug": "pro-wallpaper", "name": "Pro Wallpaper", "icon": "🖼", "badge": "", "on": True, "sort": 8},
    {"slug": "tool-mangwayein", "name": "Tool Mangwayein", "icon": "🙋", "badge": "NEW", "on": True, "sort": 9},
    {"slug": "qr-maker", "name": "QR Code Maker", "icon": "🔳", "badge": "NEW", "on": True, "sort": 10},
    {"slug": "yt-thumbnail", "name": "YT Thumbnail Downloader", "icon": "🖼", "badge": "NEW", "on": True, "sort": 11},
    {"slug": "age-calculator", "name": "Age Calculator", "icon": "🎂", "badge": "", "on": True, "sort": 12},
    {"slug": "bmi-calculator", "name": "BMI Calculator", "icon": "⚖️", "badge": "", "on": True, "sort": 13},
    {"slug": "password-generator", "name": "Password Generator", "icon": "🔑", "badge": "NEW", "on": True, "sort": 14},
    {"slug": "zakat-calculator", "name": "Zakat Calculator", "icon": "🕌", "badge": "", "on": True, "sort": 15},
    {"slug": "word-counter", "name": "Word Counter", "icon": "🔢", "badge": "", "on": True, "sort": 16},
]

DEFAULT_SETTINGS = {
    "site_name": "CHUZA TOOLS",
    "bonus_amount": 10,
    "guest_limit": 5,
    "default_limit": 15,
    "elaan_on": False,
    "elaan_title": "",
    "elaan_message": "",
    "banner_on": False,
    "banner_text": "",
    "maintenance_on": False,
    "maintenance_message": "Site par kaam chal raha hai — thodi der mein wapas aayein.",
}


def _default_db():
    return {
        "users": [], "tools": [dict(t) for t in DEFAULT_TOOLS],
        "settings": dict(DEFAULT_SETTINGS),
        "files": [], "history": [], "requests": [], "reports": [],
        "support": [], "usage": {}, "guest_usage": {}, "user_usage": {},
    }


def load_db():
    with _db_lock:
        if not os.path.exists(DB_PATH):
            db = _default_db()
            _save_db_raw(db)
            return db
        try:
            with open(DB_PATH, "r", encoding="utf-8") as f:
                db = json.load(f)
        except Exception:
            db = _default_db()
        base = _default_db()
        for k, v in base.items():
            db.setdefault(k, v)
        for k, v in DEFAULT_SETTINGS.items():
            db["settings"].setdefault(k, v)
        have = {t.get("slug") for t in db.get("tools", [])}
        for t in DEFAULT_TOOLS:
            if t["slug"] not in have:
                db["tools"].append(dict(t))
        return db


def _save_db_raw(db):
    tmp = DB_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DB_PATH)


def save_db(db):
    with _db_lock:
        _save_db_raw(db)


def today_str():
    return date.today().isoformat()


def now_ts():
    return int(time.time())


def fmt_ts(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%d %b %Y, %I:%M %p")


# ---------------------------------------------------------------- users / auth
def current_user(db=None):
    uid = session.get("user_id")
    if not uid:
        return None
    db = db or load_db()
    for u in db["users"]:
        if u["id"] == uid:
            return u
    return None


def guest_id():
    gid = request.cookies.get("ct_guest")
    return gid


def ensure_guest(resp):
    if not request.cookies.get("ct_guest"):
        resp.set_cookie("ct_guest", uuid.uuid4().hex, max_age=365 * 24 * 3600,
                        samesite="Lax")
    return resp


@app.after_request
def _after(resp):
    return ensure_guest(resp)


def login_required(fn):
    @wraps(fn)
    def w(*a, **k):
        if not session.get("user_id"):
            return redirect(url_for("auth_page"))
        return fn(*a, **k)
    return w


def owner_required(fn):
    @wraps(fn)
    def w(*a, **k):
        db = load_db()
        u = current_user(db)
        if not u or not u.get("owner"):
            abort(403)
        return fn(*a, **k)
    return w


def user_limit(db, user):
    if user and user.get("limit") is not None:
        return int(user["limit"])
    if user:
        return int(db["settings"].get("default_limit", 15))
    return int(db["settings"].get("guest_limit", 5))


def usage_key_today():
    return today_str()


def get_usage(db, user):
    t = usage_key_today()
    if user:
        return int(db["user_usage"].get(user["id"], {}).get(t, 0))
    gid = guest_id() or "anon"
    return int(db["guest_usage"].get(gid, {}).get(t, 0))


def bump_usage(db, user, slug=None):
    t = usage_key_today()
    if user:
        db["user_usage"].setdefault(user["id"], {})[t] = \
            int(db["user_usage"].get(user["id"], {}).get(t, 0)) + 1
    else:
        gid = guest_id() or "anon"
        db["guest_usage"].setdefault(gid, {})[t] = \
            int(db["guest_usage"].get(gid, {}).get(t, 0)) + 1
    if slug:
        db["usage"][slug] = int(db["usage"].get(slug, 0)) + 1
        db.setdefault("usage_daily", {})[t] = int(db.get("usage_daily", {}).get(t, 0)) + 1
    save_db(db)


def record_file(db, user, kind, title, quality="", size=0, slug=""):
    if not user:
        return
    db["files"].insert(0, {
        "id": uuid.uuid4().hex[:12], "user_id": user["id"], "kind": kind,
        "title": title, "quality": quality, "size": int(size or 0),
        "slug": slug, "ts": now_ts(),
    })
    db["files"] = db["files"][:500]
    save_db(db)


def record_history(db, user, text, slug=""):
    if not user:
        return
    db["history"].insert(0, {
        "id": uuid.uuid4().hex[:12], "user_id": user["id"],
        "text": text, "slug": slug, "ts": now_ts(),
    })
    db["history"] = db["history"][:1000]
    save_db(db)


def visible_tools(db):
    return sorted([t for t in db["tools"] if t.get("on")],
                  key=lambda t: t.get("sort", 99))


def find_tool(db, slug):
    for t in db["tools"]:
        if t["slug"] == slug:
            return t
    return None


# ------------------------------------------------------------- maintenance
@app.before_request
def _maintenance_gate():
    if request.path.startswith("/static") or request.path in ("/auth", "/logout") \
            or request.path.startswith("/auth/"):
        return None
    db = load_db()
    if not db["settings"].get("maintenance_on"):
        return None
    u = current_user(db)
    if u and u.get("owner"):
        return None
    return render_template_string(MAINT_PAGE,
                                  msg=db["settings"].get("maintenance_message", ""),
                                  site=db["settings"].get("site_name", "CHUZA TOOLS")), 503


# ---------------------------------------------------------------- templates
CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
:root{
 --bg1:#081426;--bg2:#0d2138;--card:rgba(255,255,255,.06);--card2:#0f2742;
 --border:#c9a227;--gold:#e9c767;--gold2:#c9a227;--text:#f3ecd7;--muted:#b7c2cf;
 --dim:#8fa0b3;--input:rgba(255,255,255,.07);--shadow:rgba(0,0,0,.5);--navbg:rgba(255,255,255,.07);
}
html[data-theme="light"]{
 --bg1:#f6f1de;--bg2:#efe8cf;--card:#ffffff;--card2:#ffffff;
 --border:#c9a227;--gold:#8a6d1f;--gold2:#c9a227;--text:#14273d;--muted:#4c5a68;
 --dim:#5c6a58;--input:#ffffff;--shadow:rgba(60,50,10,.18);--navbg:#ffffff;
}
html{width:100%;overflow-x:hidden;-webkit-text-size-adjust:100%;text-size-adjust:100%;touch-action:manipulation}
img,video,canvas,iframe{max-width:100%}
.grid>*{min-width:0}
.tool{overflow:hidden;overflow-wrap:break-word;word-break:break-word}
.bonus,.navbar,.row,.menu{max-width:100%}
body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;background:linear-gradient(170deg,var(--bg1),var(--bg2) 60%,var(--bg1));color:var(--text);min-height:100vh;width:100%;overflow-x:hidden;touch-action:manipulation;overscroll-behavior-x:none}
.wrap{width:94vw;max-width:430px;margin:14px auto 96px;background:linear-gradient(170deg,var(--bg1),var(--bg2) 60%,var(--bg1));border:1px solid var(--border);border-radius:28px;padding:16px 14px 14px;box-shadow:0 12px 34px var(--shadow);position:relative}
a{color:var(--gold);text-decoration:none}
.hdr{display:flex;justify-content:space-between;align-items:center}
.logo{font-weight:900;letter-spacing:.5px;font-size:16px;color:var(--gold)}
.tagline{font-size:11px;color:var(--muted);margin-top:3px}
.dotbtn{background:rgba(233,199,103,.12);border:1px solid #8a6d1f;color:var(--gold);font-size:16px;font-weight:900;padding:4px 11px;border-radius:999px;cursor:pointer}
.menu{display:none;margin-top:12px;margin-left:auto;width:238px;background:var(--card2);border:1px solid var(--border);border-radius:18px;overflow:hidden;box-shadow:0 14px 28px var(--shadow);font-size:13px;position:absolute;right:14px;top:52px;z-index:60}
.menu.open{display:block}
.menu .mhead{background:linear-gradient(90deg,var(--gold2),var(--gold));padding:10px 12px;color:#171200;display:flex;align-items:center;gap:9px}
.avatar{width:30px;height:30px;border-radius:50%;background:#171200;color:#e9c767;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:13px;flex:none}
.menu a,.menu .mrow{display:flex;justify-content:space-between;align-items:center;padding:11px 13px;color:var(--text);border-bottom:1px solid rgba(201,162,39,.22)}
.menu a:last-child{border-bottom:none}
.switch{width:40px;height:22px;border-radius:999px;background:var(--dim);display:inline-flex;align-items:center;padding:2px;cursor:pointer;flex:none}
.switch .knob{width:18px;height:18px;border-radius:50%;background:#fff}
.switch.on{background:var(--gold2);justify-content:flex-end}
.switch.on .knob{background:#171200}
.search{margin-top:12px;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:999px;padding:10px 13px;font-size:13px;color:var(--text);width:100%;outline:none}
.bonus{margin-top:10px;background:linear-gradient(90deg,var(--gold2),var(--gold));border-radius:14px;padding:10px 12px;display:flex;justify-content:space-between;align-items:center;color:#171200;font-size:12px}
.btn{background:#171200;color:#e9c767;font-size:11px;font-weight:900;padding:6px 11px;border-radius:999px;border:none;cursor:pointer}
.btn-gold{background:linear-gradient(90deg,var(--gold2),var(--gold));color:#171200;border-radius:12px;padding:11px;text-align:center;font-size:13px;font-weight:900;border:none;cursor:pointer;width:100%;display:block}
.btn-line{background:var(--card);border:1px solid rgba(201,162,39,.4);color:var(--text);border-radius:12px;padding:11px;text-align:center;font-size:13px;font-weight:800;cursor:pointer;width:100%;display:block}
.banner{margin-top:10px;background:rgba(233,199,103,.14);border:1px solid rgba(201,162,39,.5);border-radius:12px;padding:9px 11px;font-size:12px;color:var(--text)}
.sect{margin-top:14px;font-size:11px;font-weight:900;letter-spacing:.6px;color:var(--gold)}
.grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:8px}
.tool{background:var(--card);border:1px solid rgba(201,162,39,.3);border-radius:14px;padding:11px 5px;text-align:center;color:var(--text);display:block}
.tool .ic{font-size:18px}
.tool .nm{font-size:10px;margin-top:4px;line-height:1.25}
.tool .bd{font-size:8px;color:var(--gold);font-weight:900;margin-top:3px;min-height:10px}
.navbar{margin-top:16px;background:var(--navbg);border:1px solid rgba(201,162,39,.45);border-radius:999px;padding:7px;display:flex;justify-content:space-between;align-items:center;font-size:11px}
.navbar a{flex:1;text-align:center;padding:6px 4px;color:var(--text)}
.navbar a.homebtn{background:var(--gold);color:#171200;font-weight:900;padding:9px 10px;border-radius:999px;flex:none;min-width:86px}
.field{margin-top:10px}
.field label{font-size:11px;color:var(--muted);display:block;margin-bottom:5px}
.field input,.field textarea,.field select{width:100%;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:12px;padding:10px 12px;font-size:13px;color:var(--text);outline:none}
.card{background:var(--card);border:1px solid rgba(201,162,39,.3);border-radius:16px;padding:12px;margin-top:10px}
.row{display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border:1px solid rgba(201,162,39,.25);border-radius:12px;margin-top:7px;font-size:12px;background:var(--card)}
.empty{border:1px dashed rgba(201,162,39,.45);border-radius:16px;padding:26px 12px;text-align:center;margin-top:12px}
.empty .t{font-size:14px;font-weight:900}
.empty .s{font-size:11px;color:var(--muted);margin-top:4px}
.msg{margin-top:10px;border-radius:12px;padding:10px 12px;font-size:12px;background:rgba(233,199,103,.15);border:1px solid rgba(201,162,39,.5)}
.err{background:rgba(255,120,130,.12);border-color:rgba(255,120,130,.5)}
.small{font-size:11px;color:var(--muted)}
.center{text-align:center}
.toast{position:fixed;left:50%;transform:translateX(-50%);bottom:22px;background:#171200;color:#e9c767;border:1px solid var(--gold2);padding:10px 16px;border-radius:999px;font-size:12px;font-weight:800;display:none;z-index:99;max-width:92vw;text-align:center}
.popup{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:center;justify-content:center;z-index:80}
.popup .box{width:320px;max-width:92vw;background:var(--card2);border:1px solid var(--border);border-radius:20px;padding:18px;color:var(--text)}
select,input,textarea{font-family:inherit}
@media print{body{background:#fff}.navbar,.dotbtn,.noprint{display:none!important}.wrap{border:none;box-shadow:none;width:100%}}
"""

BASE_JS = r"""
document.addEventListener('gesturestart',function(e){e.preventDefault()});
document.addEventListener('gesturechange',function(e){e.preventDefault()});
var __lastTouchEnd=0;document.addEventListener('touchend',function(e){var now=Date.now();if(now-__lastTouchEnd<=300){e.preventDefault()}__lastTouchEnd=now},{passive:false});
document.addEventListener('touchmove',function(e){if(e.touches&&e.touches.length>1){e.preventDefault()}},{passive:false});
function toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';setTimeout(function(){t.style.display='none'},3200)}
function toggleMenu(){document.getElementById('menu').classList.toggle('open')}
document.addEventListener('click',function(e){var m=document.getElementById('menu');if(m&&m.classList.contains('open')&&!e.target.closest('#menu')&&!e.target.closest('.dotbtn'))m.classList.remove('open')});
function applyTheme(t){document.documentElement.setAttribute('data-theme',t);try{localStorage.setItem('ct_theme',t)}catch(e){}
 var sw=document.getElementById('dmswitch');if(sw){sw.classList.toggle('on',t==='dark')}}
function toggleTheme(){var cur=document.documentElement.getAttribute('data-theme')||'dark';applyTheme(cur==='dark'?'light':'dark')}
(function(){var t='dark';try{t=localStorage.getItem('ct_theme')||'dark'}catch(e){}applyTheme(t)})();
function toggleFav(slug,name,el){var f=[];try{f=JSON.parse(localStorage.getItem('ct_favs')||'[]')}catch(e){}
 var i=f.findIndex(function(x){return x.slug===slug});
 if(i>=0){f.splice(i,1);toast('Favorites se hata diya')}else{f.push({slug:slug,name:name});toast('Favorites mein add ho gaya')}
 try{localStorage.setItem('ct_favs',JSON.stringify(f))}catch(e){}
 if(el)el.textContent=(i>=0?'🤍':'❤️');}
function isFav(slug){try{return JSON.parse(localStorage.getItem('ct_favs')||'[]').some(function(x){return x.slug===slug})}catch(e){return false}}
function guestHist(text){if(window.__loggedIn)return;var h=[];try{h=JSON.parse(localStorage.getItem('ct_hist')||'[]')}catch(e){}
 h.unshift({text:text,ts:Date.now()});h=h.slice(0,100);try{localStorage.setItem('ct_hist',JSON.stringify(h))}catch(e){}}
function fmtBytes(b){if(!b)return'—';if(b<1024)return b+' B';if(b<1048576)return (b/1024).toFixed(1)+' KB';return (b/1048576).toFixed(1)+' MB'}
function esc(s){var d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
"""

HEAD = """<!DOCTYPE html><html lang="en" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<title>{{ site }} — All-in-One Toolkit</title><style>""" + CSS + """</style>
<script>(function(){var t='dark';try{t=localStorage.getItem('ct_theme')||'dark'}catch(e){}document.documentElement.setAttribute('data-theme',t)})();</script>
</head><body>"""

NAV = """
<div class="navbar">
 <a href="{{ url_for('myfiles') }}">📁<br><b>My Files</b></a>
 <a class="homebtn" href="{{ url_for('home') }}">⌂<br>Home</a>
 <a href="{{ url_for('profile') }}">👤<br><b>Profile</b></a>
</div>"""

HEADER = """
<div class="hdr"><div><div class="logo">◆ {{ site }}</div><div class="tagline">All-in-One Toolkit</div></div>
<button class="dotbtn" onclick="toggleMenu()">⋮</button></div>
<div class="menu" id="menu">
 <div class="mhead">{% if user %}<div class="avatar">{{ user.first[:1]|e }}</div><div><div style="font-size:12px;font-weight:900">{{ user.first|e }} {{ user.last|e }}</div><div style="font-size:10px">{{ user.email|e }}</div></div>{% else %}<div class="avatar">👤</div><div style="flex:1"><div style="font-size:12px;font-weight:900">Guest User</div><div style="font-size:10px">Account login nahi hai</div></div><a href="{{ url_for('auth_page') }}" style="background:#171200;color:#e9c767;font-size:10px;font-weight:900;padding:6px 9px;border-radius:999px;border:none">Sign In</a>{% endif %}</div>
 <a href="{{ url_for('favorites') }}"><span>❤️ &nbsp;Favorites</span><span>›</span></a>
 <a href="{{ url_for('history_page') }}"><span>🕘 &nbsp;History</span><span>›</span></a>
 <div class="mrow"><span>🌙 &nbsp;Dark Mode</span><span class="switch on" id="dmswitch" onclick="toggleTheme()"><span class="knob"></span></span></div>
 <a href="{{ url_for('support_page') }}"><span>💬 &nbsp;Support</span><span>›</span></a>
 {% if user %}<a href="{{ url_for('logout') }}" style="color:#ff9db0"><span>🚪 &nbsp;Logout</span><span>›</span></a>{% else %}<a href="{{ url_for('auth_page') }}"><span>🔑 &nbsp;Sign In / Sign Up</span><span>›</span></a>{% endif %}
</div>"""

FOOT = """<div class="toast" id="toast"></div><script>window.__loggedIn = {{ 'true' if user else 'false' }};""" + BASE_JS + """</script></body></html>"""

MAINT_PAGE = HEAD.replace("{{ site }}", "CHUZA TOOLS") + """
<div class="wrap"><div class="center" style="padding:34px 6px">
<div style="font-size:34px">🔧</div>
<div style="font-size:16px;font-weight:900;margin-top:10px">Maintenance Mode</div>
<p class="small" style="margin-top:8px">{{ msg|e }}</p>
<p class="small" style="margin-top:14px">Owner hain? <a href="/auth">Sign In karein</a></p>
</div></div>""" + FOOT.replace("{{ 'true' if user else 'false' }}", "false")


def ctx(db, user, **kw):
    d = {"site": db["settings"].get("site_name", "CHUZA TOOLS"), "user": user}
    d.update(kw)
    return d


def page(db, user, body, **kw):
    return render_template_string(HEAD + '<div class="wrap">' + HEADER + body + NAV +
                                  "</div>" + FOOT, **ctx(db, user, **kw))


# ---------------------------------------------------------------- home
HOME_BODY = """
{% if settings.banner_on and settings.banner_text %}<div class="banner">📣 {{ settings.banner_text|e }}</div>{% endif %}
<input class="search" id="search" placeholder="Search tools..." oninput="filterTools(this.value)">
<div class="bonus"><div><b>🎁 Daily Bonus</b><div style="font-size:10px" id="bonusline">Roz free bonus — miss na karein</div></div>
{% if user %}<button class="btn" id="claimbtn" onclick="claimBonus()">Claim</button>{% else %}<a class="btn" href="{{ url_for('auth_page') }}">Login</a>{% endif %}</div>
<div class="sect">POPULAR TOOLS</div>
<div class="grid" id="grid">
{% for t in tools %}<a class="tool" data-name="{{ t.name|lower|e }}" href="/tool/{{ t.slug }}"><div class="ic">{{ t.icon }}</div><div class="nm">{{ t.name|e }}</div><div class="bd">{{ t.badge|e }}</div></a>{% endfor %}
</div>
<p class="small center" id="noresult" style="display:none;margin-top:12px">Is naam ka koi tool nahi mila</p>
{% if settings.elaan_on %}
<div class="popup" id="elaan"><div class="box"><div style="font-size:15px;font-weight:900">📢 {{ settings.elaan_title|e }}</div>
<p style="font-size:12px;margin-top:8px;line-height:1.5">{{ settings.elaan_message|e }}</p>
<button class="btn-gold" style="margin-top:14px" onclick="document.getElementById('elaan').style.display='none'">OK</button></div></div>
<script>window.addEventListener('load',function(){document.getElementById('elaan').style.display='flex'})</script>
{% endif %}
<script>
function filterTools(q){q=q.toLowerCase();var n=0;document.querySelectorAll('#grid .tool').forEach(function(el){var s=el.getAttribute('data-name').indexOf(q)>=0;el.style.display=s?'':'none';if(s)n++});document.getElementById('noresult').style.display=n?'none':''}
var bonusLeft = {{ bonus_left }};
function bonusTick(){var b=document.getElementById('claimbtn'),l=document.getElementById('bonusline');
 if(bonusLeft>0){if(b){b.textContent='⏳';b.disabled=true}
  var h=Math.floor(bonusLeft/3600),m=Math.floor(bonusLeft%3600/60),s=bonusLeft%60;
  l.textContent='Agla bonus: '+String(h).padStart(2,'0')+':'+String(m).padStart(2,'0')+':'+String(s).padStart(2,'0')+' baqi';
  bonusLeft--;setTimeout(bonusTick,1000)}else{if(b){b.textContent='Claim';b.disabled=false}l.textContent='Roz free bonus — miss na karein'}}
{% if user %}bonusTick();{% endif %}
function claimBonus(){fetch('/api/bonus/claim',{method:'POST'}).then(function(r){return r.json()}).then(function(j){
 if(j.ok){toast('🎁 Bonus mil gaya! +'+j.amount+' credits');bonusLeft=j.left;bonusTick()}
 else toast(j.error||'Abhi bonus nahi mil sakta')})}
</script>
"""


@app.route("/")
def home():
    db = load_db()
    u = current_user(db)
    left = 0
    if u and u.get("last_bonus"):
        left = max(0, BONUS_SECONDS - (now_ts() - int(u["last_bonus"])))
    return page(db, u, HOME_BODY, tools=visible_tools(db),
                settings=db["settings"], bonus_left=left)


# ---------------------------------------------------------------- auth
AUTH_BODY = """
<div class="center" style="margin-top:8px"><div style="font-size:16px;font-weight:900">Sign in to Continue</div>
<div class="small" style="margin-top:3px">Sign in with Google or Email</div></div>
{% with msgs = get_flashed_messages() %}{% for m in msgs %}<div class="msg {{ 'err' if '⚠' in m else '' }}">{{ m|e }}</div>{% endfor %}{% endwith %}
<div style="margin-top:14px;background:var(--card);border:1px solid rgba(201,162,39,.4);border-radius:999px;padding:4px;display:flex;font-size:12px;font-weight:800">
 <a href="?tab=in" style="flex:1;text-align:center;border-radius:999px;padding:8px;{{ 'background:var(--gold);color:#171200' if tab=='in' else 'color:var(--text)' }}">Sign In</a>
 <a href="?tab=up" style="flex:1;text-align:center;border-radius:999px;padding:8px;{{ 'background:var(--gold);color:#171200' if tab=='up' else 'color:var(--text)' }}">Sign Up</a></div>
{% if tab=='in' %}
<button class="btn-line" style="margin-top:14px;background:#fff;color:#222" onclick="toast('Google login jald aa raha hai — abhi Email se sign in karein')">G &nbsp;Continue with Google</button>
<div class="small center" style="margin:12px 0 2px">— or —</div>
<form method="post" action="/auth/signin">
 <div class="field"><label>Email (gmail.com)</label><input name="email" type="email" required placeholder="yourname@gmail.com"></div>
 <div class="field"><label>Password</label><input name="password" type="password" required placeholder="••••••••"></div>
 <button class="btn-gold" style="margin-top:14px">Sign In with Email</button></form>
<p class="small center" style="margin-top:10px">Only @gmail.com accounts allowed</p>
{% else %}
<div class="small" style="margin-top:12px">Create Account — apne @gmail.com email se sign up karein. Admin approval ke baad account chalega.</div>
<form method="post" action="/auth/signup">
 <div style="display:flex;gap:8px"><div class="field" style="flex:1"><label>First Name</label><input name="first" required></div>
 <div class="field" style="flex:1"><label>Last Name</label><input name="last" required></div></div>
 <div class="field"><label>Email (@gmail.com only)</label><input name="email" type="email" required placeholder="yourname@gmail.com"></div>
 <div class="field"><label>Password (min 6 chars)</label><input name="password" type="password" required minlength="6"></div>
 <div class="field"><label>Confirm Password</label><input name="confirm" type="password" required minlength="6"></div>
 <button class="btn-gold" style="margin-top:14px">Create Account</button></form>
<p class="small center" style="margin-top:10px">Only @gmail.com allowed. Admin approval required.</p>
{% endif %}
"""


@app.route("/auth")
def auth_page():
    db = load_db()
    if current_user(db):
        return redirect(url_for("profile"))
    return page(db, None, AUTH_BODY, tab=request.args.get("tab", "in"))


@app.route("/auth/signup", methods=["POST"])
def signup():
    db = load_db()
    first = (request.form.get("first") or "").strip()
    last = (request.form.get("last") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    pw = request.form.get("password") or ""
    cf = request.form.get("confirm") or ""
    if not email.endswith("@gmail.com"):
        flash("⚠ Sirf @gmail.com wali email chalegi — doosri email allowed nahi hai.")
        return redirect("/auth?tab=up")
    if len(pw) < 6:
        flash("⚠ Password kam se kam 6 characters ka hona chahiye.")
        return redirect("/auth?tab=up")
    if pw != cf:
        flash("⚠ Password aur Confirm Password same nahi hain.")
        return redirect("/auth?tab=up")
    if any(x["email"] == email for x in db["users"]):
        flash("⚠ Is email se account pehle se bana hua hai — Sign In karein.")
        return redirect("/auth?tab=in")
    owner = (email == OWNER_EMAIL)
    u = {"id": uuid.uuid4().hex[:12], "first": first, "last": last, "email": email,
         "pass": generate_password_hash(pw),
         "status": "approved" if owner else "pending",
         "owner": owner, "credits": 0, "limit": None,
         "last_bonus": 0, "created": now_ts()}
    db["users"].append(u)
    save_db(db)
    if owner:
        session["user_id"] = u["id"]
        flash("Owner account tayyar hai — welcome!")
        return redirect(url_for("profile"))
    flash("Account ban gaya hai ✔ Ab admin approval ka wait karein — approve hote hi Sign In ho jayega.")
    return redirect("/auth?tab=in")


@app.route("/auth/signin", methods=["POST"])
def signin():
    db = load_db()
    email = (request.form.get("email") or "").strip().lower()
    pw = request.form.get("password") or ""
    u = next((x for x in db["users"] if x["email"] == email), None)
    if not u or not check_password_hash(u["pass"], pw):
        flash("⚠ Email ya password ghalat hai.")
        return redirect("/auth?tab=in")
    if u["status"] == "pending":
        flash("⚠ Aap ka account abhi admin approval ke wait mein hai.")
        return redirect("/auth?tab=in")
    if u["status"] == "blocked":
        flash("⚠ Aap ka account block hai — Support se rabta karein.")
        return redirect("/auth?tab=in")
    session["user_id"] = u["id"]
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------------------------------------------------------- bonus api
@app.route("/api/bonus/claim", methods=["POST"])
def bonus_claim():
    db = load_db()
    u = current_user(db)
    if not u:
        return jsonify(ok=False, error="Bonus ke liye pehle login karein"), 401
    last = int(u.get("last_bonus") or 0)
    left = BONUS_SECONDS - (now_ts() - last) if last else 0
    if left > 0:
        return jsonify(ok=False, error="Bonus abhi nahi mil sakta", left=left)
    amt = int(db["settings"].get("bonus_amount", 10))
    for x in db["users"]:
        if x["id"] == u["id"]:
            x["last_bonus"] = now_ts()
            x["credits"] = int(x.get("credits", 0)) + amt
    save_db(db)
    return jsonify(ok=True, amount=amt, left=BONUS_SECONDS)


@app.route("/api/bonus/status")
def bonus_status():
    db = load_db()
    u = current_user(db)
    if not u:
        return jsonify(ok=False, error="login required")
    last = int(u.get("last_bonus") or 0)
    left = max(0, BONUS_SECONDS - (now_ts() - last)) if last else 0
    return jsonify(ok=True, left=left, credits=int(u.get("credits", 0)),
                   amount=int(db["settings"].get("bonus_amount", 10)))


# ---------------------------------------------------------------- profile
PROFILE_BODY = """
{% if user %}
<div class="center" style="margin-top:10px">
 <div class="avatar" style="width:64px;height:64px;font-size:26px;margin:0 auto;border:2px solid var(--border)">{{ user.first[:1]|e }}</div>
 <div style="margin-top:9px;font-size:15px;font-weight:900">{{ user.first|e }} {{ user.last|e }}{% if user.owner %} 👑 Owner{% endif %}</div>
 <div class="small" style="margin-top:2px">{{ user.email|e }}</div>
 <div class="banner" style="display:inline-block;margin-top:9px">Status: {{ user.status|e }} &nbsp;•&nbsp; Credits: {{ user.credits }} &nbsp;•&nbsp; Aaj use: {{ used }} / {{ limit }}</div>
</div>
{% with msgs = get_flashed_messages() %}{% for m in msgs %}<div class="msg">{{ m|e }}</div>{% endfor %}{% endwith %}
<div class="row"><span>🎁 Daily Bonus</span><b id="bstat">{{ bonus_text }}</b></div>
<a class="row" href="{{ url_for('myfiles') }}"><span>📁 My Files</span><span>›</span></a>
<a class="row" href="{{ url_for('favorites') }}"><span>❤️ Favorites</span><span>›</span></a>
<a class="row" href="{{ url_for('history_page') }}"><span>🕘 History</span><span>›</span></a>
<a class="row" href="{{ url_for('support_page') }}"><span>💬 Support</span><span>›</span></a>
{% if user.owner %}<a class="row" href="{{ url_for('admin') }}" style="border-color:var(--gold);background:rgba(233,199,103,.14)"><span>🛠 <b>Admin Panel</b></span><span>›</span></a>{% endif %}
<form method="post" action="/profile/password">
 <div class="field"><label>Password Badlein — naya password (min 6)</label><input name="password" type="password" required minlength="6"></div>
 <button class="btn-line" style="margin-top:9px">Password Badlein</button></form>
<a class="btn-line" style="margin-top:10px;color:#ff9db0" href="{{ url_for('logout') }}">🚪 Logout</a>
{% else %}
<div class="center" style="margin-top:14px">
 <div class="avatar" style="width:64px;height:64px;font-size:28px;margin:0 auto;border:2px solid var(--border)">👤</div>
 <div style="margin-top:9px;font-size:15px;font-weight:900">Guest User</div>
 <div class="small" style="margin-top:2px">Aap login nahi hain</div></div>
<button class="btn-line" style="margin-top:16px;background:#fff;color:#222" onclick="toast('Google login jald aa raha hai — abhi Email se sign in karein')">G &nbsp;Continue with Google</button>
<a class="btn-gold" style="margin-top:9px" href="{{ url_for('auth_page') }}">Sign In / Account Banayein</a>
<a class="row" href="{{ url_for('support_page') }}"><span>💬 Support</span><span>›</span></a>
{% endif %}
"""


@app.route("/profile")
def profile():
    db = load_db()
    u = current_user(db)
    used = get_usage(db, u)
    limit = user_limit(db, u)
    bt = "—"
    if u:
        last = int(u.get("last_bonus") or 0)
        left = max(0, BONUS_SECONDS - (now_ts() - last)) if last else 0
        bt = "Claim available hai" if left == 0 else "Agla bonus %02d:%02d:%02d mein" % (
            left // 3600, (left % 3600) // 60, left % 60)
    return page(db, u, PROFILE_BODY, used=used, limit=limit, bonus_text=bt)


@app.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    db = load_db()
    u = current_user(db)
    pw = request.form.get("password") or ""
    if len(pw) < 6:
        flash("⚠ Password kam se kam 6 characters ka hona chahiye.")
        return redirect(url_for("profile"))
    for x in db["users"]:
        if x["id"] == u["id"]:
            x["pass"] = generate_password_hash(pw)
    save_db(db)
    flash("Password badal gaya ✔")
    return redirect(url_for("profile"))


# ------------------------------------------------------- my files / lists
MYFILES_BODY = """
<div style="font-weight:900;font-size:15px;margin-top:4px">📁 My Files</div>
{% if not user %}<div class="empty"><div class="t">No File</div><div class="s">Abhi tak koi file save nahi hai</div></div>
{% elif not files %}<div class="empty"><div class="t">No File</div><div class="s">Abhi tak koi file save nahi hai</div></div>
{% else %}{% for f in files %}
<div class="row"><div style="flex:1;min-width:0"><b>{{ {'video':'🎬','mp3':'🎵','photo':'🖼','cv':'📄'}.get(f.kind,'📁') }} {{ f.title|e }}</b>
<div class="small">{{ f.quality|e }} • {{ (f.size/1048576)|round(2) if f.size else '—' }} MB • {{ f.date }}</div></div>
{% if f.slug %}<a href="/tool/{{ f.slug }}">↻</a>{% endif %}
<form method="post" action="/myfiles/delete" style="margin-left:8px"><input type="hidden" name="id" value="{{ f.id }}"><button class="btn" style="background:rgba(255,120,130,.2);color:#ff9db0">🗑</button></form></div>
{% endfor %}<p class="small" style="margin-top:8px">↻ = tool dobara kholein (re-download wahan se hoga) • Files aap ke phone/browser mein bhi download hoti hain</p>{% endif %}
"""


@app.route("/myfiles")
def myfiles():
    db = load_db()
    u = current_user(db)
    files = []
    if u:
        files = [dict(f, date=fmt_ts(f["ts"])) for f in db["files"] if f["user_id"] == u["id"]]
    return page(db, u, MYFILES_BODY, files=files)


@app.route("/myfiles/delete", methods=["POST"])
@login_required
def myfiles_delete():
    db = load_db()
    u = current_user(db)
    fid = request.form.get("id")
    db["files"] = [f for f in db["files"] if not (f["id"] == fid and f["user_id"] == u["id"])]
    save_db(db)
    return redirect(url_for("myfiles"))


FAV_BODY = """
<div style="font-weight:900;font-size:15px;margin-top:4px">❤️ Favorites</div>
<div id="favlist"></div>
<div class="empty" id="favempty" style="display:none"><div class="t">No Favorite</div><div class="s">Abhi tak koi tool favorite nahi hai — tool page par ❤️ dabayein</div></div>
<script>
var f=[];try{f=JSON.parse(localStorage.getItem('ct_favs')||'[]')}catch(e){}
var box=document.getElementById('favlist');
if(!f.length){document.getElementById('favempty').style.display=''}
f.forEach(function(x){var a=document.createElement('a');a.className='row';a.href='/tool/'+x.slug;
 a.innerHTML='<span>❤️ &nbsp;</span>';a.firstChild.appendChild(document.createTextNode(x.name));
 var ar=document.createElement('span');ar.textContent='›';a.appendChild(ar);box.appendChild(a)});
</script>
"""


@app.route("/favorites")
def favorites():
    db = load_db()
    return page(db, current_user(db), FAV_BODY)


HIST_BODY = """
<div style="font-weight:900;font-size:15px;margin-top:4px">🕘 History</div>
{% if user %}
{% if not items %}<div class="empty"><div class="t">No History</div><div class="s">Abhi tak koi history nahi hai</div></div>
{% else %}{% for h in items %}<div class="row"><span>{{ h.text|e }}</span><span class="small">{{ h.date }}</span></div>{% endfor %}{% endif %}
{% else %}
<div id="ghist"></div>
<div class="empty" id="gempty" style="display:none"><div class="t">No History</div><div class="s">Abhi tak koi history nahi hai</div></div>
<script>
var h=[];try{h=JSON.parse(localStorage.getItem('ct_hist')||'[]')}catch(e){}
var box=document.getElementById('ghist');
if(!h.length){document.getElementById('gempty').style.display=''}
h.forEach(function(x){var d=document.createElement('div');d.className='row';
 var s=document.createElement('span');s.textContent=x.text;d.appendChild(s);
 var t=document.createElement('span');t.className='small';t.textContent=new Date(x.ts).toLocaleDateString();d.appendChild(t);box.appendChild(d)});
</script>
{% endif %}
"""


@app.route("/history")
def history_page():
    db = load_db()
    u = current_user(db)
    items = []
    if u:
        items = [dict(h, date=fmt_ts(h["ts"])) for h in db["history"] if h["user_id"] == u["id"]]
    return page(db, u, HIST_BODY, items=items)


SUPPORT_BODY = """
<div style="font-weight:900;font-size:15px;margin-top:4px">💬 Support</div>
<p class="small" style="margin-top:6px">Masla ho to admin se rabta karein:</p>
{% if not contacts %}<div class="empty"><div class="t">Support</div><div class="s">Abhi koi support contact add nahi hai</div></div>
{% else %}{% for c in contacts %}<div class="row"><span>👤 {{ c.name|e }}</span><b>{{ c.number|e }}</b></div>{% endfor %}{% endif %}
<div class="card"><div style="font-weight:900;font-size:13px">Tool kharab hai? Report karein</div>
<p class="small" style="margin-top:4px">Har tool page ke neeche bhi Report ka link hai.</p></div>
"""


@app.route("/support")
def support_page():
    db = load_db()
    return page(db, current_user(db), SUPPORT_BODY, contacts=db["support"])


# ------------------------------------------------------------- generic APIs
@app.route("/api/tools")
def api_tools():
    db = load_db()
    return jsonify(ok=True, tools=visible_tools(db), usage=db["usage"])


@app.route("/api/use/<slug>", methods=["POST"])
def api_use(slug):
    db = load_db()
    u = current_user(db)
    if get_usage(db, u) >= user_limit(db, u):
        return jsonify(ok=False, error="Aaj ki free limit khatam ho gayi hai — kal dobara try karein, ya login karke limit barhayein"), 429
    bump_usage(db, u, slug)
    return jsonify(ok=True, used=get_usage(load_db(), u), limit=user_limit(db, u))


@app.route("/api/history", methods=["POST"])
def api_history():
    db = load_db()
    u = current_user(db)
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "")[:200]
    if u and text:
        record_history(db, u, text, (data.get("slug") or "")[:60])
    return jsonify(ok=True)


@app.route("/api/files", methods=["POST"])
def api_files_add():
    db = load_db()
    u = current_user(db)
    if not u:
        return jsonify(ok=True, note="guest — file sirf device par save hui")
    data = request.get_json(silent=True) or {}
    record_file(db, u, (data.get("kind") or "photo")[:10],
                (data.get("title") or "File")[:150],
                (data.get("quality") or "")[:40],
                int(data.get("size") or 0), (data.get("slug") or "")[:60])
    record_history(db, u, "File bani: " + (data.get("title") or "File")[:100],
                   (data.get("slug") or "")[:60])
    return jsonify(ok=True)


@app.route("/api/report", methods=["POST"])
def api_report():
    db = load_db()
    data = request.get_json(silent=True) or request.form
    slug = (data.get("slug") or "")[:60]
    msg = (data.get("message") or "Tool kaam nahi kar raha")[:300]
    u = current_user(db)
    db["reports"].insert(0, {"id": uuid.uuid4().hex[:12], "slug": slug,
                             "message": msg, "by": (u or {}).get("email", "guest"),
                             "ts": now_ts()})
    save_db(db)
    return jsonify(ok=True, msg="Report bhej di gayi — shukriya!")


@app.route("/api/request", methods=["POST"])
def api_request_tool():
    db = load_db()
    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()[:120]
    detail = (data.get("detail") or "").strip()[:500]
    if not name:
        return jsonify(ok=False, error="Tool ka naam lazmi likhein"), 400
    u = current_user(db)
    db["requests"].insert(0, {"id": uuid.uuid4().hex[:12], "name": name,
                              "detail": detail, "by": (u or {}).get("email", "guest"),
                              "done": False, "ts": now_ts()})
    save_db(db)
    if u:
        record_history(db, u, "Tool request: " + name, "tool-mangwayein")
    return jsonify(ok=True, msg="Request bhej di gayi — admin ko mil gayi hai ✔")


# ------------------------------------------------------------- text to speech
TTS_VOICES = {
    "ur-asad": ("ur-PK-AsadNeural", "Urdu — Asad (Larka)", "ur"),
    "ur-uzma": ("ur-PK-UzmaNeural", "Urdu — Uzma (Larki)", "ur"),
    "hi-madhur": ("hi-IN-MadhurNeural", "Hindi — Madhur (Larka)", "hi"),
    "hi-swara": ("hi-IN-SwaraNeural", "Hindi — Swara (Larki)", "hi"),
    "en-christopher": ("en-US-ChristopherNeural", "English — Christopher (Larka, YouTube narrator)", "en"),
    "en-eric": ("en-US-EricNeural", "English — Eric (Larka)", "en"),
    "en-guy": ("en-US-GuyNeural", "English — Guy (Larka)", "en"),
    "en-jenny": ("en-US-JennyNeural", "English — Jenny (Larki)", "en"),
    "en-aria": ("en-US-AriaNeural", "English — Aria (Larki)", "en"),
    "en-ryan": ("en-GB-RyanNeural", "English British — Ryan (Larka)", "en"),
    "en-sonia": ("en-GB-SoniaNeural", "English British — Sonia (Larki)", "en"),
    "en-prabhat": ("en-IN-PrabhatNeural", "English Indian — Prabhat (Larka)", "en"),
    "en-neerja": ("en-IN-NeerjaNeural", "English Indian — Neerja (Larki)", "en"),
}


@app.route("/api/tts", methods=["POST"])
def api_tts():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    vid = data.get("voice") or "ur-asad"
    rate = data.get("rate") or "+0%"
    if rate not in ("-20%", "+0%", "+20%"):
        rate = "+0%"
    if not text:
        return jsonify(ok=False, error="Pehle text likhein"), 400
    if len(text) > 600:
        return jsonify(ok=False, error="Text bohat lamba hai — 600 haroof tak rakhein"), 400
    if vid not in TTS_VOICES:
        vid = "ur-asad"
    edge_voice, label, glang = TTS_VOICES[vid]
    db = load_db()
    u = current_user(db)
    if get_usage(db, u) >= user_limit(db, u):
        return jsonify(ok=False, error="Aaj ki free limit khatam ho gayi hai"), 429
    job = uuid.uuid4().hex[:10]
    path = os.path.join(DL_DIR, "voice_" + job + ".mp3")
    made = False
    try:
        import asyncio, edge_tts
        async def _gen():
            await edge_tts.Communicate(text, edge_voice, rate=rate).save(path)
        asyncio.run(_gen())
        made = os.path.exists(path) and os.path.getsize(path) > 800
    except Exception:
        made = False
    if not made:
        try:
            from gtts import gTTS
            gTTS(text, lang=glang).save(path)
            made = os.path.exists(path) and os.path.getsize(path) > 800
        except Exception:
            made = False
    if not made:
        return jsonify(ok=False, error="Awaz nahi ban saki — dobara try karein"), 200
    size = os.path.getsize(path)
    bump_usage(db, u, "text-to-speech")
    if u:
        db2 = load_db()

        record_history(db2, u, "TTS awaz: " + label, "text-to-speech")
    return jsonify(ok=True, file="/api/file/" + os.path.basename(path),
                   name="ChuzaTTS_" + vid + ".mp3", size=size, label=label)

@app.route("/api/qr")
def api_qr():
    text = (request.args.get("text") or "").strip()[:500]
    if not text:
        abort(400)
    try:
        import io, qrcode
        from qrcode.image.svg import SvgPathImage
        img = qrcode.make(text, image_factory=SvgPathImage, box_size=10, border=2)
        buf = io.BytesIO()
        img.save(buf)
        resp = make_response(buf.getvalue())
        resp.headers["Content-Type"] = "image/svg+xml"
        if request.args.get("dl"):
            resp.headers["Content-Disposition"] = "attachment; filename=qrcode.svg"
        return resp
    except Exception:
        abort(500)

# ------------------------------------------------------------- downloader
def _ydl_info(url):
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "socket_timeout": 20}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


@app.route("/api/formats", methods=["POST"])
def api_formats():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url or "http" not in url:
        return jsonify(ok=False, error="Sahi wala video link paste karein"), 400
    db = load_db()
    u = current_user(db)
    if get_usage(db, u) >= user_limit(db, u):
        return jsonify(ok=False, error="Aaj ki free limit khatam ho gayi hai"), 429
    try:
        info = _ydl_info(url)
    except Exception:
        return jsonify(ok=False, error="Video load nahi ho saka — link check karke dobara try karein. (YouTube kabhi server ko block bhi kar deta hai)"), 200
    formats = []
    for f in info.get("formats", []):
        h = f.get("height")
        size = f.get("filesize") or f.get("filesize_approx") or 0
        if f.get("vcodec") not in (None, "none") and h:
            formats.append({"id": f["format_id"], "label": "%dp MP4" % h,
                            "size": size, "kind": "video"})
        elif f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none"):
            formats.append({"id": f["format_id"], "label": "MP3 Audio",
                            "size": size, "kind": "mp3"})
    best = {}
    for f in formats:
        key = f["label"]
        if key not in best or f["size"] > best[key]["size"]:
            best[key] = f
    formats = sorted(best.values(),
                     key=lambda x: (x["kind"] != "video", -(int(x["label"].split("p")[0]) if x["label"][0].isdigit() else 0)))
    bump_usage(db, u, data.get("slug") or "video-downloader")
    if u:
        record_history(db, u, "Video dekha: " + (info.get("title") or url)[:100],
                       data.get("slug") or "video-downloader")
    return jsonify(ok=True, title=info.get("title", ""), thumb=info.get("thumbnail", ""),
                   duration=info.get("duration", 0), formats=formats, url=url)


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    fid = (data.get("format_id") or "").strip()
    kind = data.get("kind") or "video"
    title = (data.get("title") or "video")[:120]
    if not url or not fid:
        return jsonify(ok=False, error="Pehle link paste karke quality chunein"), 400
    db = load_db()
    u = current_user(db)
    job = uuid.uuid4().hex[:10]
    outtmpl = os.path.join(DL_DIR, job + ".%(ext)s")
    try:
        import yt_dlp
        if kind == "mp3":
            # REAL MP3: yt-dlp + ffmpeg postprocessor converts audio to mp3.
            opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
                    "format": "bestaudio/best", "outtmpl": outtmpl,
                    "socket_timeout": 25,
                    "postprocessors": [{"key": "FFmpegExtractAudio",
                                        "preferredcodec": "mp3",
                                        "preferredquality": "160"}]}
            ext = "mp3"
        else:
            opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
                    "format": fid + "+bestaudio/best/" + fid + "/best",
                    "merge_output_format": "mp4", "outtmpl": outtmpl,
                    "socket_timeout": 25}
            ext = "mp4"
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception:
        return jsonify(ok=False, error="Download nahi ho saka — dobara try karein. (Server se YouTube kabhi block kar deta hai)"), 200
    path = None
    for fn in os.listdir(DL_DIR):
        if fn.startswith(job + "."):
            path = os.path.join(DL_DIR, fn)
            break
    if not path:
        return jsonify(ok=False, error="File tayyar nahi ho saki — dobara try karein"), 200
    size = os.path.getsize(path)
    safe = "".join(c for c in title if c.isalnum() or c in " -_")[:60].strip() or "chuza"
    dl_name = "%s.%s" % (safe, ext)
    if u:
        db2 = load_db()
        record_file(db2, u, "mp3" if kind == "mp3" else "video", title,
                    "MP3" if kind == "mp3" else data.get("label", ""), size,
                    data.get("slug") or "video-downloader")
        record_history(db2, u, "Download: " + title, data.get("slug") or "video-downloader")
        db3 = load_db()
        db3.setdefault("downloads_daily", {})[today_str()] = \
            int(db3.get("downloads_daily", {}).get(today_str(), 0)) + 1
        save_db(db3)

    @app.after_request
    def _cleanup(resp):  # best-effort temp cleanup marker (file removed by OS cron in prod)
        return resp
    return jsonify(ok=True, file="/api/file/" + os.path.basename(path), name=dl_name, size=size)


@app.route("/api/file/<name>")
def api_file(name):
    if "/" in name or ".." in name:
        abort(404)
    path = os.path.join(DL_DIR, name)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True)


# ------------------------------------------------------------- quran proxy
SURAHS_FALLBACK = ["Al-Fatiha","Al-Baqarah","Aal-e-Imran","An-Nisa","Al-Ma'idah","Al-An'am","Al-A'raf","Al-Anfal","At-Tawbah","Yunus","Hud","Yusuf","Ar-Ra'd","Ibrahim","Al-Hijr","An-Nahl","Al-Isra","Al-Kahf","Maryam","Ta-Ha","Al-Anbiya","Al-Hajj","Al-Mu'minun","An-Nur","Al-Furqan","Ash-Shu'ara","An-Naml","Al-Qasas","Al-Ankabut","Ar-Rum","Luqman","As-Sajdah","Al-Ahzab","Saba","Fatir","Ya-Sin","As-Saffat","Sad","Az-Zumar","Ghafir","Fussilat","Ash-Shura","Az-Zukhruf","Ad-Dukhan","Al-Jathiyah","Al-Ahqaf","Muhammad","Al-Fath","Al-Hujurat","Qaf","Adh-Dhariyat","At-Tur","An-Najm","Al-Qamar","Ar-Rahman","Al-Waqi'ah","Al-Hadid","Al-Mujadila","Al-Hashr","Al-Mumtahanah","As-Saff","Al-Jumu'ah","Al-Munafiqun","At-Taghabun","At-Talaq","At-Tahrim","Al-Mulk","Al-Qalam","Al-Haqqah","Al-Ma'arij","Nuh","Al-Jinn","Al-Muzzammil","Al-Muddaththir","Al-Qiyamah","Al-Insan","Al-Mursalat","An-Naba","An-Nazi'at","Abasa","At-Takwir","Al-Infitar","Al-Mutaffifin","Al-Inshiqaq","Al-Buruj","At-Tariq","Al-A'la","Al-Ghashiyah","Al-Fajr","Al-Balad","Ash-Shams","Al-Layl","Ad-Duha","Ash-Sharh","At-Tin","Al-Alaq","Al-Qadr","Al-Bayyinah","Az-Zalzalah","Al-Adiyat","Al-Qari'ah","At-Takathur","Al-Asr","Al-Humazah","Al-Fil","Quraysh","Al-Ma'un","Al-Kawthar","Al-Kafirun","An-Nasr","Al-Masad","Al-Ikhlas","Al-Falaq","An-Nas"]


@app.route("/api/quran/surahs")
def api_quran_surahs():
    try:
        req = urllib.request.Request("https://api.alquran.cloud/v1/surah",
                                     headers={"User-Agent": "CHUZA-TOOLS"})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
        out = [{"n": s["number"], "name": s["englishName"],
                "arabic": s["name"], "ayahs": s["numberOfAyahs"]}
               for s in data["data"]]
        return jsonify(ok=True, surahs=out, source="api")
    except Exception:
        out = [{"n": i + 1, "name": n, "arabic": "", "ayahs": 0}
               for i, n in enumerate(SURAHS_FALLBACK)]
        return jsonify(ok=True, surahs=out, source="fallback")


@app.route("/api/quran/surah/<int:n>")
def api_quran_surah(n):
    base = "https://api.alquran.cloud/v1/surah/%d/editions/quran-uthmani,ur.jalandhry,ar.alafasy" % n
    try:
        req = urllib.request.Request(base, headers={"User-Agent": "CHUZA-TOOLS"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        eds = data["data"]
        ayahs = []
        for i, a in enumerate(eds[0]["ayahs"]):
            ayahs.append({
                "arabic": a["text"],
                "urdu": eds[1]["ayahs"][i]["text"] if i < len(eds[1]["ayahs"]) else "",
                "audio": eds[2]["ayahs"][i]["audio"] if len(eds) > 2 and i < len(eds[2]["ayahs"]) else "",
            })
        return jsonify(ok=True, name=eds[0]["englishName"], ayahs=ayahs)
    except Exception:
        return jsonify(ok=False, error="Quran load nahi ho saka — net check karke dobara try karein"), 200


# ------------------------------------------------------------- tool pages
TOOL_HEAD = """
<div style="display:flex;align-items:center;gap:10px;margin-top:2px">
 <a href="{{ url_for('home') }}" style="background:rgba(233,199,103,.12);border:1px solid #8a6d1f;color:var(--gold);font-size:14px;font-weight:900;padding:5px 10px;border-radius:999px">‹</a>
 <div style="flex:1"><div style="font-weight:900;font-size:14px">{{ tool.icon }} {{ tool.name|e }}</div><div class="small">{{ sub }}</div></div>
 <span id="favbtn" style="cursor:pointer;font-size:17px" onclick="toggleFav('{{ tool.slug }}','{{ tool.name|e }}',this)">🤍</span></div>
<script>document.getElementById('favbtn').textContent=isFav('{{ tool.slug }}')?'❤️':'🤍';
guestHist('Tool khola: {{ tool.name|e }}');
fetch('/api/history',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:'Tool khola: {{ tool.name|e }}',slug:'{{ tool.slug }}'})});</script>
"""

REPORT_FOOT = """
<p class="small center" style="margin-top:14px">Tool mein masla hai? <a href="#" onclick="reportTool(event)">⚠ Report karein</a></p>
<script>function reportTool(e){e.preventDefault();var m=prompt('Masla likhein (ya khali chhor dein):')||'';
fetch('/api/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug:'{{ tool.slug }}',message:m})}).then(function(r){return r.json()}).then(function(j){toast(j.msg||'Report bhej di')})}</script>
"""

DL_BODY = TOOL_HEAD + """
<div class="field"><label>Video ka link idhar paste karein...</label>
<input id="vurl" placeholder="https://..."></div>
<button class="btn-gold" style="margin-top:10px" onclick="getFormats()">Formats Dekhein</button>
<div id="result"></div>
<script>
var curUrl='',curTitle='';
function esc(s){var d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
function getFormats(){var url=document.getElementById('vurl').value.trim();
 if(!url){toast('Pehle link paste karein');return}
 document.getElementById('result').innerHTML='<p class="small center" style="margin-top:12px">⏳ Video load ho raha hai...</p>';
 fetch('/api/formats',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:url,slug:'{{ tool.slug }}'})})
 .then(function(r){return r.json()}).then(function(j){
  if(!j.ok){document.getElementById('result').innerHTML='<div class="msg err">'+esc(j.error)+'</div>';return}
  curUrl=j.url;curTitle=j.title;
  var h='<div class="card"><div style="display:flex;gap:10px;align-items:center">'+(j.thumb?'<img src="'+esc(j.thumb)+'" style="width:74px;height:48px;object-fit:cover;border-radius:10px">':'')+'<div style="flex:1"><b style="font-size:12px">'+esc(j.title)+'</b></div></div>';
  h+='<div class="sect">QUALITY CHUNEIN — HAR EK KE SATH ASAL MB</div><div id="fmtlist"></div>';
  
  h+='<p class="small" style="margin-top:8px">Kisi quality par tap karein — download shuru ho jayega</p></div>';
  document.getElementById('result').innerHTML=h;
  j.formats.forEach(function(f){var d=document.createElement('div');d.className='row';d.style.cursor='pointer';d.innerHTML='<span>'+(f.kind==='mp3'?'🎵 ':'🎬 ')+esc(f.label)+'</span><b>'+(f.size?fmtBytes(f.size):'—')+'</b>';d.onclick=function(){dl(d,f.id,f.kind,f.label)};document.getElementById('fmtlist').appendChild(d)});
 }).catch(function(){document.getElementById('result').innerHTML='<div class="msg err">Server se rabta nahi ho saka — dobara try karein</div>'})}
function dl(el,fid,kind,label){el.style.background='rgba(233,199,103,.2)';toast('⏳ File tayyar ho rahi hai...');
 fetch('/api/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:curUrl,format_id:fid,kind:kind,title:curTitle,label:label,slug:'{{ tool.slug }}'})})
 .then(function(r){return r.json()}).then(function(j){
  if(!j.ok){toast(j.error||'Download nahi ho saka');return}
  var a=document.createElement('a');a.href=j.file;a.download=j.name;document.body.appendChild(a);a.click();a.remove();
  toast('✔ Download shuru — file My Files mein bhi save ho gayi');
 }).catch(function(){toast('Download nahi ho saka — dobara try karein')})}
</script>
""" + REPORT_FOOT

TTS_BODY = TOOL_HEAD + """
<div class="field"><label>Idhar apna text likhein — asal AI awaz mein sunaya aur MP3 mein save hoga</label>
<textarea id="tt" rows="5" placeholder="Apna text idhar likhein... (600 haroof tak)"></textarea></div>
<div class="field"><label>Awaz chunein — har awaz asal mein mukhtalif hai</label>
<select id="voice">
 <optgroup label="🇵🇰 Urdu">
  <option value="ur-asad">Urdu — Asad (Larka)</option>
  <option value="ur-uzma">Urdu — Uzma (Larki)</option>
 </optgroup>
 <optgroup label="🇮🇳 Hindi">
  <option value="hi-madhur">Hindi — Madhur (Larka)</option>
  <option value="hi-swara">Hindi — Swara (Larki)</option>
 </optgroup>
 <optgroup label="🎬 English — TikTok / YouTube par mashhoor">
  <option value="en-christopher">Christopher (Larka — narrator)</option>
  <option value="en-eric">Eric (Larka)</option>
  <option value="en-guy">Guy (Larka)</option>
  <option value="en-jenny">Jenny (Larki)</option>
  <option value="en-aria">Aria (Larki)</option>
  <option value="en-ryan">Ryan (British Larka)</option>
  <option value="en-sonia">Sonia (British Larki)</option>
  <option value="en-prabhat">Prabhat (Indian Larka)</option>
  <option value="en-neerja">Neerja (Indian Larki)</option>
 </optgroup>
</select></div>
<div class="field"><label>Speed</label><select id="rate"><option value="-20%">Slow</option><option value="+0%" selected>Normal</option><option value="+20%">Fast</option></select></div>
<button class="btn-gold" style="margin-top:12px" onclick="genTTS()">🎙 Awaz Banayein</button>
<div id="tstat"></div>
<div id="tplay" style="display:none;margin-top:10px">
 <audio id="taudio" controls style="width:100%"></audio>
 <a class="btn-gold" id="tdl" style="margin-top:8px" href="#" download>⬇ MP3 Download</a>
 <p class="small" style="margin-top:6px">Login hon to ye MP3 My Files mein bhi save ho jati hai.</p>
</div>
<script>
function genTTS(){var t=document.getElementById('tt').value.trim();if(!t){toast('Pehle text likhein');return}
 document.getElementById('tstat').innerHTML='<p class="small center" style="margin-top:12px">⏳ Awaz ban rahi hai...</p>';
 document.getElementById('tplay').style.display='none';
 fetch('/api/tts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,voice:document.getElementById('voice').value,rate:document.getElementById('rate').value})})
 .then(function(r){return r.json()}).then(function(j){
  if(!j.ok){document.getElementById('tstat').innerHTML='<div class="msg err">'+esc(j.error||'Awaz nahi ban saki')+'</div>';return}
  document.getElementById('tstat').innerHTML='<p class="small center" style="margin-top:10px">✔ Awaz tayyar — '+esc(j.label)+' ('+fmtBytes(j.size)+')</p>';
  var a=document.getElementById('taudio');a.src=j.file;
  var d=document.getElementById('tdl');d.href=j.file;d.setAttribute('download',j.name);   d.onclick=function(){fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'mp3',title:t,quality:j.label,size:j.size,slug:'{{ tool.slug }}'})})};
  document.getElementById('tplay').style.display='block';a.play();
 }).catch(function(){document.getElementById('tstat').innerHTML='<div class="msg err">Server se rabta nahi ho saka — dobara try karein</div>'})}
</script>
""" + REPORT_FOOT

RESIZER_BODY = TOOL_HEAD + """
<div class="field"><label>Photo upload karein</label><input type="file" id="img" accept="image/*"></div>
<div style="display:flex;gap:8px">
 <div class="field" style="flex:1"><label>Size preset</label><select id="preset" onchange="presetCh()">
  <option value="1080x1080">1080 × 1080 (Square)</option><option value="1280x720">1280 × 720 (HD)</option>
  <option value="720x1280">720 × 1280 (Story)</option><option value="800x800">800 × 800</option><option value="custom">Custom</option></select></div>
 <div class="field" style="flex:1"><label>Width</label><input id="w" type="number" value="1080"></div>
 <div class="field" style="flex:1"><label>Height</label><input id="h" type="number" value="1080"></div></div>
<button class="btn-gold" style="margin-top:10px" onclick="doResize()">Nayi Photo Banayein</button>
<div id="out" class="center" style="margin-top:10px"></div>
<canvas id="cv" style="display:none"></canvas>
<script>
function presetCh(){var v=document.getElementById('preset').value;if(v!=='custom'){var p=v.split('x');document.getElementById('w').value=p[0];document.getElementById('h').value=p[1]}}
function doResize(){var f=document.getElementById('img').files[0];if(!f){toast('Pehle photo chunein');return}
 var img=new Image();img.onload=function(){var cv=document.getElementById('cv');
  cv.width=parseInt(document.getElementById('w').value)||img.width;cv.height=parseInt(document.getElementById('h').value)||img.height;
  cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);
  cv.toBlob(function(b){var url=URL.createObjectURL(b);
   document.getElementById('out').innerHTML='<img src="'+url+'" style="max-width:100%;border-radius:12px"><br><a class="btn-gold" style="margin-top:8px" href="'+url+'" download="resized.jpg">⬇ Download — '+fmtBytes(b.size)+'</a>';
   document.querySelector('#out a').onclick=function(){fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'photo',title:'Resized — '+f.name,quality:cv.width+'x'+cv.height,size:b.size,slug:'{{ tool.slug }}'})})};
   fetch('/api/use/{{ tool.slug }}',{method:'POST'});toast('Photo tayyar ✔')},'image/jpeg',0.92)};
 img.src=URL.createObjectURL(f)}
</script>
""" + REPORT_FOOT

COMPRESSOR_BODY = TOOL_HEAD + """
<div class="field"><label>Photo upload karein</label><input type="file" id="img" accept="image/*"></div>
<div class="field"><label>Quality: <b id="qv">80%</b></label>
<input type="range" id="q" min="10" max="95" value="80" style="width:100%" oninput="document.getElementById('qv').textContent=this.value+'%'"></div>
<button class="btn-gold" onclick="doComp()">Compress Karein</button>
<div id="out" class="center" style="margin-top:10px"></div>
<canvas id="cv" style="display:none"></canvas>
<script>
function doComp(){var f=document.getElementById('img').files[0];if(!f){toast('Pehle photo chunein');return}
 var img=new Image();img.onload=function(){var cv=document.getElementById('cv');cv.width=img.width;cv.height=img.height;
  cv.getContext('2d').drawImage(img,0,0);
  var q=parseInt(document.getElementById('q').value)/100;
  cv.toBlob(function(b){var url=URL.createObjectURL(b);
   document.getElementById('out').innerHTML='<p class="small">Pehle: <b>'+fmtBytes(f.size)+'</b> → Ab: <b>'+fmtBytes(b.size)+'</b></p><img src="'+url+'" style="max-width:100%;border-radius:12px;margin-top:8px"><br><a class="btn-gold" style="margin-top:8px" href="'+url+'" download="compressed.jpg">⬇ Download</a>';
   document.querySelector('#out a').onclick=function(){fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'photo',title:'Compressed — '+f.name,quality:document.getElementById('q').value+'%',size:b.size,slug:'{{ tool.slug }}'})})};
   fetch('/api/use/{{ tool.slug }}',{method:'POST'});toast('Compress ho gaya ✔')},'image/jpeg',q)};
 img.src=URL.createObjectURL(f)}
</script>
""" + REPORT_FOOT

CV_BODY = TOOL_HEAD + """
<form id="cvform">
 <div class="field"><label>Naam</label><input id="c_name" required></div>
 <div style="display:flex;gap:8px"><div class="field" style="flex:1"><label>Phone</label><input id="c_phone"></div>
 <div class="field" style="flex:1"><label>Email</label><input id="c_email"></div></div>
 <div style="display:flex;gap:8px"><div class="field" style="flex:1"><label>Sheher (City)</label><input id="c_city"></div>
 <div class="field" style="flex:1"><label>Kaam (Job Title)</label><input id="c_job"></div></div>
 <div class="field"><label>Maharat (Skills — comma se alag)</label><input id="c_skills"></div>
 <div class="field"><label>Taleem (Education)</label><textarea id="c_edu" rows="2"></textarea></div>
 <div class="field"><label>Tajurba (Experience)</label><textarea id="c_exp" rows="3"></textarea></div>
 <div class="field"><label>Apne baare mein (About)</label><textarea id="c_about" rows="2"></textarea></div>
 <div class="field"><label>Design</label><select id="c_design"><option value="royal">Royal (Navy + Gold)</option><option value="simple">Simple</option></select></div>
 <button class="btn-gold" style="margin-top:10px" type="submit">CV Banayein</button></form>
<div id="cvout"></div>
<script>
function esc(s){var d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
document.getElementById('cvform').addEventListener('submit',function(e){e.preventDefault();
 var g=function(id){return document.getElementById(id).value.trim()};
 var royal=document.getElementById('c_design').value==='royal';
 var hd=royal?'background:#0d2138;color:#e9c767;padding:16px;border-radius:12px':'background:#eee;color:#14273d;padding:16px;border-radius:12px';
 var h='<div class="card" id="cvcard"><div style="'+hd+'"><div style="font-size:18px;font-weight:900">'+esc(g('c_name'))+'</div><div style="font-size:12px">'+esc(g('c_job'))+'</div><div style="font-size:11px;margin-top:4px">'+esc(g('c_phone'))+' • '+esc(g('c_email'))+' • '+esc(g('c_city'))+'</div></div>';
 if(g('c_about'))h+='<p style="font-size:12px;margin-top:10px;line-height:1.5">'+esc(g('c_about'))+'</p>';
 if(g('c_skills'))h+='<div class="sect">SKILLS</div><p style="font-size:12px;margin-top:5px">'+esc(g('c_skills'))+'</p>';
 if(g('c_edu'))h+='<div class="sect">EDUCATION</div><p style="font-size:12px;margin-top:5px;white-space:pre-line">'+esc(g('c_edu'))+'</p>';
 if(g('c_exp'))h+='<div class="sect">EXPERIENCE</div><p style="font-size:12px;margin-top:5px;white-space:pre-line">'+esc(g('c_exp'))+'</p>';
 h+='</div><button class="btn-gold noprint" style="margin-top:10px" onclick="recCV();window.print()">🖨 Print / PDF Save Karein</button>';
 h+='<button class="btn-line noprint" style="margin-top:8px" onclick="recCV();dlHtml()">⬇ CV File (.html) Download</button>';
 document.getElementById('cvout').innerHTML=h;
 window._cvn=g('c_name');window._cvd=0;
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});toast('CV tayyar ✔')});
function recCV(){if(window._cvd)return;window._cvd=1; fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'cv',title:'CV — '+(window._cvn||''),quality:document.getElementById('c_design').value,size:0,slug:'{{ tool.slug }}'})})} function dlHtml(){var el=document.getElementById('cvcard');if(!el)return;
 var blob=new Blob(['<html><body style="font-family:sans-serif">'+el.innerHTML+'</body></html>'],{type:'text/html'});
 var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='my-cv.html';a.click()}
</script>
""" + REPORT_FOOT

QURAN_BODY = TOOL_HEAD + """
<input class="search" id="qs" placeholder="Surah dhundein..." oninput="filterSurah(this.value)">
<div id="slist" style="margin-top:8px"><p class="small center">⏳ Surah list load ho rahi hai...</p></div>
<div id="surahview"></div>
<script>
var allSurahs=[];
fetch('/api/quran/surahs').then(function(r){return r.json()}).then(function(j){
 allSurahs=j.surahs;renderSurahs(allSurahs)}).catch(function(){
 document.getElementById('slist').innerHTML='<div class="msg err">Surah list load nahi ho saki — net check karein</div>'});
function renderSurahs(list){var h='';list.forEach(function(s){
 h+='<div class="row" style="cursor:pointer" onclick="openSurah('+s.n+')"><span><b>'+s.n+'.</b> '+esc(s.name)+'</span><span class="small">'+(s.ayahs?s.ayahs+' ayahs':'')+' ›</span></div>'});
 document.getElementById('slist').innerHTML=h||'<p class="small center">Koi Surah nahi mili</p>'}
function esc(s){var d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
function filterSurah(q){q=q.toLowerCase();renderSurahs(allSurahs.filter(function(s){return s.name.toLowerCase().indexOf(q)>=0||String(s.n)===q}))}
function openSurah(n){document.getElementById('surahview').innerHTML='<p class="small center" style="margin-top:12px">⏳ Surah load ho rahi hai...</p>';
 window.scrollTo(0,document.body.scrollHeight);
 fetch('/api/quran/surah/'+n).then(function(r){return r.json()}).then(function(j){
  if(!j.ok){document.getElementById('surahview').innerHTML='<div class="msg err">'+esc(j.error)+'</div>';return}
  var h='<div class="card"><div style="font-weight:900;font-size:14px">'+esc(j.name)+'</div>';
  j.ayahs.forEach(function(a,i){h+='<div style="margin-top:12px"><div style="font-size:19px;line-height:2;text-align:right" dir="rtl">'+esc(a.arabic)+'</div><div style="font-size:12px;line-height:1.7;margin-top:4px">'+esc(a.urdu)+'</div>'+(a.audio?'<audio controls preload="none" src="'+esc(a.audio)+'" style="width:100%;margin-top:5px;height:32px"></audio>':'')+'</div>'});
  h+='</div>';document.getElementById('surahview').innerHTML=h;
  fetch('/api/use/{{ tool.slug }}',{method:'POST'});
 }).catch(function(){document.getElementById('surahview').innerHTML='<div class="msg err">Surah load nahi ho saki — dobara try karein</div>'})}
</script>
""" + REPORT_FOOT

WALLPAPER_BODY = TOOL_HEAD + """
<div class="grid" style="grid-template-columns:1fr 1fr 1fr" id="wgrid"></div>
<div id="wview"></div>
<script>
var seeds=[101,205,309,412,517,623,718,824,931,1042,1150,1267];
var box=document.getElementById('wgrid');
seeds.forEach(function(s){var d=document.createElement('div');
 d.style.cssText='height:92px;border-radius:12px;cursor:pointer;background-size:cover;background-position:center;border:1px solid rgba(201,162,39,.35)';
 d.style.backgroundImage='url(https://picsum.photos/seed/chuza'+s+'/300/400)';
 d.onclick=function(){openWp(s)};box.appendChild(d)});
function openWp(s){var url='https://picsum.photos/seed/chuza'+s+'/1080/1920';
 document.getElementById('wview').innerHTML='<div class="card center"><img src="'+url+'" style="max-width:100%;border-radius:12px"><a class="btn-gold" style="margin-top:9px" href="'+url+'" target="_blank" rel="noopener">⬇ Download HD</a></div>';
 document.querySelector('#wview a').onclick=function(){fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'photo',title:'Wallpaper #'+s,quality:'HD 1080x1920',size:0,slug:'{{ tool.slug }}'})})};
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});window.scrollTo(0,document.body.scrollHeight)}
</script>
""" + REPORT_FOOT

MANGWAYEIN_BODY = TOOL_HEAD + """
<div class="field"><label>Tool ka naam</label><input id="rname" placeholder="jese: Age Calculator"></div>
<div class="field"><label>Tafseel — tool kya kare, kis kaam ayega</label><textarea id="rdetail" rows="4" placeholder="Tafseel likhein..."></textarea></div>
<button class="btn-gold" style="margin-top:10px" onclick="sendReq()">Request Bhejein → Admin Ko</button>
<script>
function sendReq(){var n=document.getElementById('rname').value.trim();
 if(!n){toast('Tool ka naam lazmi likhein');return}
 fetch('/api/request',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:n,detail:document.getElementById('rdetail').value})})
 .then(function(r){return r.json()}).then(function(j){toast(j.msg||j.error||'Ho gaya');
  if(j.ok){document.getElementById('rname').value='';document.getElementById('rdetail').value=''}})}
</script>
""" + REPORT_FOOT

QR_BODY = TOOL_HEAD + """
<div class="field"><label>Koi text ya link likhein — us ka QR code ban jayega</label>
<input id="qtext" placeholder="https://... ya koi bhi text"></div>
<button class="btn-gold" style="margin-top:10px" onclick="makeQR()">QR Banayein</button>
<div id="qout" class="center" style="margin-top:12px"></div>
<script>
function makeQR(){var t=document.getElementById('qtext').value.trim();if(!t){toast('Pehle text ya link likhein');return}
 var u='/api/qr?text='+encodeURIComponent(t);
 document.getElementById('qout').innerHTML='<div style="background:#fff;padding:14px;border-radius:14px;display:inline-block"><img src="'+u+'" style="width:220px;height:220px"></div><br><a class="btn-gold" style="margin-top:10px" href="'+u+'&dl=1">⬇ QR Download (SVG)</a>'; document.querySelector('#qout a').onclick=function(){fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'photo',title:'QR Code — '+t.slice(0,40),quality:'SVG',size:0,slug:'{{ tool.slug }}'})})};
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});}
</script>
""" + REPORT_FOOT

YTTHUMB_BODY = TOOL_HEAD + """
<div class="field"><label>YouTube video ka link paste karein — HD thumbnail mil jayega</label>
<input id="yurl" placeholder="https://youtube.com/watch?v=..."></div>
<button class="btn-gold" style="margin-top:10px" onclick="getThumb()">Thumbnail Dekhein</button>
<div id="yout" style="margin-top:12px"></div>
<script>
function getThumb(){var v=document.getElementById('yurl').value.trim();
 var m=v.match(/(?:v=|youtu\\.be\\/|shorts\\/|embed\\/)([A-Za-z0-9_-]{11})/)||v.match(/^([A-Za-z0-9_-]{11})$/);
 if(!m){toast('Sahi YouTube link paste karein');return}
 var id=m[1],hd='https://i.ytimg.com/vi/'+id+'/maxresdefault.jpg',hq='https://i.ytimg.com/vi/'+id+'/hqdefault.jpg';
 document.getElementById('yout').innerHTML='<img src="'+hd+'" onerror="this.onerror=null;this.src=\\''+hq+'\\'" style="width:100%;border-radius:12px"><a class="btn-gold" style="margin-top:9px" target="_blank" rel="noopener" href="'+hd+'">⬇ HD Thumbnail (1280×720)</a><a class="btn-line" style="margin-top:8px" target="_blank" rel="noopener" href="'+hq+'">⬇ HQ Thumbnail (480×360)</a>';
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});
 var recY=function(){if(window._ytd)return;window._ytd=1;fetch('/api/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'photo',title:'YT Thumbnail — '+id,quality:'HD',size:0,slug:'{{ tool.slug }}'})})}; document.querySelectorAll('#yout a').forEach(function(a){a.onclick=recY});}
</script>
""" + REPORT_FOOT

AGE_BODY = TOOL_HEAD + """
<div class="field"><label>Paidaish ki tareekh chunein</label><input id="dob" type="date"></div>
<button class="btn-gold" style="margin-top:10px" onclick="calcAge()">Umar Nikalein</button>
<div id="aout"></div>
<script>
function calcAge(){var v=document.getElementById('dob').value;if(!v){toast('Pehle tareekh chunein');return}
 var b=new Date(v+'T00:00:00'),n=new Date();if(b>n){toast('Tareekh aaj se aage ki hai');return}
 var y=n.getFullYear()-b.getFullYear(),mo=n.getMonth()-b.getMonth(),d=n.getDate()-b.getDate();
 if(d<0){mo--;d+=new Date(n.getFullYear(),n.getMonth(),0).getDate()}
 if(mo<0){y--;mo+=12}
 var days=Math.floor((n-b)/864e5);
 var nb=new Date(n.getFullYear(),b.getMonth(),b.getDate());if(nb<n)nb.setFullYear(n.getFullYear()+1);
 var toB=Math.ceil((nb-n)/864e5);
 document.getElementById('aout').innerHTML='<div class="card center"><b style="font-size:19px">'+y+' saal, '+mo+' mahine, '+d+' din</b><p class="small" style="margin-top:7px">Kul din: <b>'+days.toLocaleString()+'</b> • Agli salgirah mein: <b>'+toB+' din</b> baqi</p></div>';
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});}
</script>
""" + REPORT_FOOT

BMI_BODY = TOOL_HEAD + """
<div class="field"><label>Wazan (kg)</label><input id="bw" type="number" step="0.1" placeholder="70"></div>
<div class="field"><label>Qad (cm)</label><input id="bh" type="number" step="0.1" placeholder="170"></div>
<button class="btn-gold" style="margin-top:10px" onclick="calcBMI()">BMI Nikalein</button>
<div id="bout"></div>
<script>
function calcBMI(){var w=parseFloat(document.getElementById('bw').value),h=parseFloat(document.getElementById('bh').value)/100;
 if(!w||!h){toast('Wazan aur qad dono likhein');return}
 var bmi=w/(h*h),cat,color;
 if(bmi<18.5){cat='Kamzor (Underweight)';color='#7db4ff'}else if(bmi<25){cat='Theek (Normal)';color='#7be495'}else if(bmi<30){cat='Thora zyada (Overweight)';color='#e9c767'}else{cat='Bohat zyada (Obese)';color='#ff9db0'}
 var lo=(18.5*h*h).toFixed(1),hi=(24.9*h*h).toFixed(1);
 document.getElementById('bout').innerHTML='<div class="card center"><b style="font-size:22px;color:'+color+'">'+bmi.toFixed(1)+'</b><p style="margin-top:4px">'+cat+'</p><p class="small" style="margin-top:6px">Aap ke qad ke hisab se theek wazan: <b>'+lo+' – '+hi+' kg</b></p></div>';
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});}
</script>
""" + REPORT_FOOT

PASS_BODY = TOOL_HEAD + """
<div class="field"><label>Lambai (8–32)</label><input id="plen" type="number" value="14" min="8" max="32"></div>
<div style="display:flex;gap:12px;margin-top:10px;font-size:12px;flex-wrap:wrap">
 <label><input type="checkbox" id="pup" checked> ABC (baray)</label>
 <label><input type="checkbox" id="pnum" checked> 123 (number)</label>
 <label><input type="checkbox" id="psym" checked> #$&amp; (nishan)</label></div>
<button class="btn-gold" style="margin-top:12px" onclick="genPass()">🔑 Password Banayein</button>
<div class="field" style="margin-top:12px"><input id="pout" readonly placeholder="Password yahan ayega"></div>
<button class="btn-line" onclick="copyPass()">📋 Copy Karein</button>
<p class="small" style="margin-top:9px">Password aap ke phone par hi banta hai — server par kahin save nahi hota.</p>
<script>
function genPass(){var L=Math.max(8,Math.min(32,parseInt(document.getElementById('plen').value)||14));
 var set='abcdefghijkmnpqrstuvwxyz';
 if(document.getElementById('pup').checked)set+='ABCDEFGHJKLMNPQRSTUVWXYZ';
 if(document.getElementById('pnum').checked)set+='23456789';
 if(document.getElementById('psym').checked)set+='@#$%&*!?';
 var arr=new Uint32Array(L);crypto.getRandomValues(arr);var p='';
 for(var i=0;i<L;i++)p+=set[arr[i]%set.length];
 document.getElementById('pout').value=p;
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});}
function copyPass(){var o=document.getElementById('pout');if(!o.value){toast('Pehle password banayein');return}
 o.select();if(navigator.clipboard)navigator.clipboard.writeText(o.value);try{document.execCommand('copy')}catch(e){}
 toast('✔ Copy ho gaya');}
</script>
""" + REPORT_FOOT

ZAKAT_BODY = TOOL_HEAD + """
<div class="field"><label>Naqdi / Bank mein raqam (Rs)</label><input id="zcash" type="number" value="0"></div>
<div class="field"><label>Sonay ki qeemat (Rs) — jo sona aap ke pas hai</label><input id="zgold" type="number" value="0"></div>
<div class="field"><label>Chandi ki qeemat (Rs)</label><input id="zsilv" type="number" value="0"></div>
<div class="field"><label>Tijarat ka maal (Rs)</label><input id="zgoods" type="number" value="0"></div>
<div class="field"><label>Qarz jo aap ne dena hai (Rs, minus hoga)</label><input id="zdebt" type="number" value="0"></div>
<button class="btn-gold" style="margin-top:10px" onclick="calcZakat()">Zakat Nikalein</button>
<div id="zout"></div>
<p class="small" style="margin-top:9px">Note: Zakat kul maal ka 2.5% hoti hai, jab maal nisab ke barabar ya zyada ho aur us par saal guzar jaye. Nisab ki aaj ki raqam apne sheher ke sona/chandi rate se check kar lein.</p>
<script>
function gv(id){return parseFloat(document.getElementById(id).value)||0}
function calcZakat(){var total=gv('zcash')+gv('zgold')+gv('zsilv')+gv('zgoods')-gv('zdebt');
 if(total<=0){toast('Pehle raqam likhein');return}
 var z=total*0.025;
 document.getElementById('zout').innerHTML='<div class="card center"><p class="small">Kul maal: <b>Rs '+total.toLocaleString()+'</b></p><b style="font-size:20px">Zakat: Rs '+z.toLocaleString(undefined,{maximumFractionDigits:0})+'</b><p class="small" style="margin-top:5px">(2.5% ke hisab se)</p></div>';
 fetch('/api/use/{{ tool.slug }}',{method:'POST'});}
</script>
""" + REPORT_FOOT

WORD_BODY = TOOL_HEAD + """
<div class="field"><label>Apna text idhar paste karein ya likhein — gin-ti khud hoti rahegi</label>
<textarea id="wt" rows="7" placeholder="Text idhar likhein..." oninput="countW()"></textarea></div>
<div id="wout"><div class="card center"><p class="small">Words: <b>0</b> • Characters: <b>0</b></p></div></div>
<script>
function countW(){var t=document.getElementById('wt').value;
 var words=t.trim()?t.trim().split(/\\s+/).length:0;
 var chars=t.length,nospace=t.replace(/\\s/g,'').length;
 var sent=t.trim()?(t.match(/[.!?]+/g)||[]).length:0;
 var para=t.trim()?t.split(/\\n\\s*\\n/).filter(function(x){return x.trim()}).length:0;
 var mins=words?Math.max(1,Math.round(words/200)):0;
 document.getElementById('wout').innerHTML='<div class="card center"><p>Words: <b>'+words+'</b> • Characters: <b>'+chars+'</b></p><p class="small" style="margin-top:5px">Bina space: <b>'+nospace+'</b> • Jumlay: <b>'+sent+'</b> • Paragraph: <b>'+para+'</b> • Parhne ka waqt: ~<b>'+mins+' min</b></p></div>';}
</script>
""" + REPORT_FOOT

TOOL_BODIES = {
    "video-downloader": (DL_BODY, "YouTube • TikTok • Facebook • Instagram"),
    "tiktok-downloader": (DL_BODY, "TikTok link paste karein — bina rukawat download"),
    "text-to-speech": (TTS_BODY, "Likha hua bol kar sunayein"),
    "image-resizer": (RESIZER_BODY, "Photo ka size badlein"),
    "image-compressor": (COMPRESSOR_BODY, "Photo ki MB kam karein"),
    "cv-maker": (CV_BODY, "Form bharein — tayyar CV (PDF) My Files mein"),
    "holy-quran": (QURAN_BODY, "Arabic text + Urdu tarjuma + awaz"),
    "pro-wallpaper": (WALLPAPER_BODY, "HD wallpapers — tap karke download karein"),
    "tool-mangwayein": (MANGWAYEIN_BODY, "Jo tool chahiye, admin ko mangwayein"),
    "qr-maker": (QR_BODY, "Text ya link ka QR code — download ke sath"),
    "yt-thumbnail": (YTTHUMB_BODY, "YouTube video ki HD photo (thumbnail)"),
    "age-calculator": (AGE_BODY, "Paidaish ki tareekh se asal umar"),
    "bmi-calculator": (BMI_BODY, "Wazan aur qad se sehat ka hisab"),
    "password-generator": (PASS_BODY, "Mazboot password — phone par hi banta hai"),
    "zakat-calculator": (ZAKAT_BODY, "Maal par 2.5% zakat ka hisab"),
    "word-counter": (WORD_BODY, "Words, characters aur parhne ka waqt"),
}


@app.route("/tool/<slug>")
def tool_page(slug):
    db = load_db()
    t = find_tool(db, slug)
    if not t or not t.get("on"):
        abort(404)
    u = current_user(db)
    body, sub = TOOL_BODIES.get(slug, (TOOL_HEAD + '<div class="empty"><div class="t">Tool jald aa raha hai</div></div>' + REPORT_FOOT, ""))
    return page(db, u, body, tool=t, sub=sub)


# ------------------------------------------------------------- admin
ADMIN_BODY = """
<div style="font-weight:900;font-size:16px;margin-top:2px">🛠 Admin Panel</div>
<p class="small">Sirf owner ko dikhta hai — saari changes live save hoti hain.</p>
{% with msgs = get_flashed_messages() %}{% for m in msgs %}<div class="msg">{{ m|e }}</div>{% endfor %}{% endwith %}

<div class="sect">1 • DASHBOARD</div>
<div class="grid" style="grid-template-columns:1fr 1fr">
 <div class="card center"><b style="font-size:18px">{{ stats.users }}</b><div class="small">Kul Users</div></div>
 <div class="card center"><b style="font-size:18px">{{ stats.pending }}</b><div class="small">Pending Approval</div></div>
 <div class="card center"><b style="font-size:18px">{{ stats.uses_today }}</b><div class="small">Aaj Tool Uses</div></div>
 <div class="card center"><b style="font-size:18px">{{ stats.dl_today }}</b><div class="small">Aaj Downloads</div></div></div>

<div class="sect">2 • TOOLS MANAGER</div>
{% for t in tools_all %}
<form method="post" action="/admin/tool" class="card">
 <input type="hidden" name="slug" value="{{ t.slug }}">
 <div style="display:flex;gap:6px"><input name="icon" value="{{ t.icon }}" style="width:52px;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:10px;padding:8px;color:var(--text);text-align:center">
 <input name="name" value="{{ t.name|e }}" style="flex:1;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:10px;padding:8px;color:var(--text)"></div>
 <div style="display:flex;gap:6px;margin-top:6px">
  <select name="badge" style="flex:1;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:10px;padding:8px;color:var(--text)"><option value="" {{ 'selected' if not t.badge }}>No badge</option><option {{ 'selected' if t.badge=='HOT' }}>HOT</option><option {{ 'selected' if t.badge=='NEW' }}>NEW</option></select>
  <input name="sort" type="number" value="{{ t.sort }}" style="width:64px;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:10px;padding:8px;color:var(--text)">
  <select name="on" style="flex:1;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:10px;padding:8px;color:var(--text)"><option value="1" {{ 'selected' if t.on }}>ON</option><option value="0" {{ 'selected' if not t.on }}>OFF</option></select></div>
 <div style="display:flex;gap:6px;margin-top:7px"><button class="btn-gold" style="flex:1;padding:9px">Save</button>
 <button class="btn-line" style="flex:1;padding:9px;color:#ff9db0" name="delete" value="1" onclick="return confirm('Tool delete kar dein?')">Delete</button></div>
 <div class="small" style="margin-top:4px">/{{ t.slug }} • use: {{ usage.get(t.slug,0) }}</div></form>
{% endfor %}
<form method="post" action="/admin/tool-add" class="card">
 <div style="font-weight:900;font-size:13px">Naya Tool Add Karein</div>
 <div class="field"><label>Naam</label><input name="name" required></div>
 <div class="field"><label>Slug (chhota naam, jese age-calculator)</label><input name="slug" required></div>
 <div class="field"><label>Icon (emoji)</label><input name="icon" value="🧰"></div>
 <button class="btn-gold" style="margin-top:9px">Add Tool</button>
 <p class="small" style="margin-top:5px">Note: naya custom tool home par dabba ban kar ayega; us ka andar wala page "jald aa raha hai" dikhayega jab tak code na bane.</p></form>

<div class="sect">3 • USERS &amp; APPROVAL</div>
{% if not users %}<div class="empty"><div class="t">No User</div><div class="s">Abhi koi user nahi hai</div></div>{% endif %}
{% for x in users %}
<div class="card"><b>{{ x.first|e }} {{ x.last|e }}</b> {% if x.owner %}👑{% endif %}<div class="small">{{ x.email|e }} • {{ x.status }} • credits {{ x.credits }} • limit {{ x.limit if x.limit is not none else 'default' }}</div>
 <form method="post" action="/admin/user" style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap">
  <input type="hidden" name="id" value="{{ x.id }}">
  <button class="btn" name="act" value="approve">Approve</button>
  <button class="btn" name="act" value="block" style="background:#5c2a30;color:#ff9db0">Block</button>
  <button class="btn" name="act" value="delete" style="background:#5c2a30;color:#ff9db0" onclick="return confirm('User delete kar dein?')">Delete</button>
  <input name="limit" type="number" placeholder="Limit" style="width:76px;background:var(--input);border:1px solid rgba(201,162,39,.4);border-radius:999px;padding:6px 9px;color:var(--text)">
  <button class="btn" name="act" value="limit">Set Limit</button></form></div>
{% endfor %}

<div class="sect">4 • CREDITS &amp; LIMIT</div>
<form method="post" action="/admin/limits" class="card">
 <div class="field"><label>Default Free Limit (approved users, roz)</label><input name="default_limit" type="number" value="{{ settings.default_limit }}"></div>
 <div class="field"><label>Guest Limit (bina login, roz)</label><input name="guest_limit" type="number" value="{{ settings.guest_limit }}"></div>
 <div class="field"><label>Daily Bonus Amount (credits)</label><input name="bonus_amount" type="number" value="{{ settings.bonus_amount }}"></div>
 <button class="btn-gold" style="margin-top:9px">Save Limits</button></form>
<form method="post" action="/admin/addall" class="card">
 <div class="field"><label>Sab approved users ko credits dein</label><input name="amount" type="number" value="10"></div>
 <button class="btn-line" style="margin-top:9px">Sab Ko Dein</button></form>

<div class="sect">5 • ELAAN (NOTIFICATION)</div>
<form method="post" action="/admin/elaan" class="card">
 <div class="field"><label>On / Off</label><select name="on"><option value="1" {{ 'selected' if settings.elaan_on }}>ON</option><option value="0" {{ 'selected' if not settings.elaan_on }}>OFF</option></select></div>
 <div class="field"><label>Title</label><input name="title" value="{{ settings.elaan_title|e }}"></div>
 <div class="field"><label>Message</label><textarea name="message" rows="2">{{ settings.elaan_message|e }}</textarea></div>
 <button class="btn-gold" style="margin-top:9px">Save Elaan</button></form>

<div class="sect">6 • SUPPORT DESK</div>
{% for c in support %}<div class="row"><span>👤 {{ c.name|e }} — {{ c.number|e }}</span>
<form method="post" action="/admin/support-del"><input type="hidden" name="id" value="{{ c.id }}"><button class="btn" style="background:#5c2a30;color:#ff9db0">✕</button></form></div>{% endfor %}
<form method="post" action="/admin/support-add" class="card">
 <div class="field"><label>Naam</label><input name="name" required></div>
 <div class="field"><label>Number</label><input name="number" required></div>
 <button class="btn-gold" style="margin-top:9px">Add Contact</button></form>

<div class="sect">7 • TOOL REQUESTS</div>
{% if not requests %}<div class="empty"><div class="t">No Request</div><div class="s">Abhi koi tool request nahi hai</div></div>{% endif %}
{% for r in requests %}<div class="card"><b>{{ r.name|e }}</b> {{ '✔ done' if r.done else '' }}<div class="small">{{ r.detail|e }}</div><div class="small">{{ r.by|e }} • {{ r.date }}</div>
 <form method="post" action="/admin/request" style="display:flex;gap:6px;margin-top:7px"><input type="hidden" name="id" value="{{ r.id }}">
 <button class="btn" name="act" value="done">Done</button><button class="btn" name="act" value="delete" style="background:#5c2a30;color:#ff9db0">Delete</button></form></div>{% endfor %}

<div class="sect">8 • KHARAB TOOL REPORT</div>
{% if not reports %}<div class="empty"><div class="t">No Report</div><div class="s">Abhi koi kharab tool report nahi hai</div></div>{% endif %}
{% for r in reports %}<div class="card"><b>{{ r.slug|e }}</b><div class="small">{{ r.message|e }}</div><div class="small">{{ r.by|e }} • {{ r.date }}</div>
 <form method="post" action="/admin/report-del" style="margin-top:7px"><input type="hidden" name="id" value="{{ r.id }}"><button class="btn" style="background:#5c2a30;color:#ff9db0">Delete</button></form></div>{% endfor %}

<div class="sect">9 • BANNER MANAGER</div>
<form method="post" action="/admin/banner" class="card">
 <div class="field"><label>On / Off</label><select name="on"><option value="1" {{ 'selected' if settings.banner_on }}>ON</option><option value="0" {{ 'selected' if not settings.banner_on }}>OFF</option></select></div>
 <div class="field"><label>Banner Text (home par search ke neeche)</label><input name="text" value="{{ settings.banner_text|e }}"></div>
 <button class="btn-gold" style="margin-top:9px">Save Banner</button></form>

<div class="sect">10 • TOP TOOLS</div>
{% if not top %}<div class="empty"><div class="t">No Data</div><div class="s">Abhi koi tool use nahi hua</div></div>{% endif %}
{% for name, cnt in top %}<div class="row"><span>{{ name|e }}</span><b>{{ cnt }} use</b></div>{% endfor %}

<div class="sect">11 • MAINTENANCE MODE</div>
<form method="post" action="/admin/maintenance" class="card">
 <div class="field"><label>On / Off</label><select name="on"><option value="1" {{ 'selected' if settings.maintenance_on }}>ON</option><option value="0" {{ 'selected' if not settings.maintenance_on }}>OFF</option></select></div>
 <div class="field"><label>Message</label><textarea name="message" rows="2">{{ settings.maintenance_message|e }}</textarea></div>
 <button class="btn-gold" style="margin-top:9px">Save</button>
 <p class="small" style="margin-top:5px">ON ho to sirf owner ko site khulti hai, baqi sab ko maintenance wala page dikhta hai.</p></form>

<div class="sect">12 • SITE SETTINGS</div>
<form method="post" action="/admin/settings" class="card">
 <div class="field"><label>Site Name</label><input name="site_name" value="{{ settings.site_name|e }}"></div>
 <button class="btn-gold" style="margin-top:9px">Save Name</button></form>
<a class="btn-line" style="margin-top:10px" href="/admin/backup">⬇ Backup Download (JSON)</a>
<form method="post" action="/profile/password" class="card">
 <div class="field"><label>Owner Password Badlein (min 6)</label><input name="password" type="password" required minlength="6"></div>
 <button class="btn-line" style="margin-top:9px">Password Badlein</button></form>
"""


@app.route("/admin")
@owner_required
def admin():
    db = load_db()
    u = current_user(db)
    t = today_str()
    stats = {
        "users": len(db["users"]),
        "pending": sum(1 for x in db["users"] if x["status"] == "pending"),
        "uses_today": int(db.get("usage_daily", {}).get(t, 0)),
        "dl_today": int(db.get("downloads_daily", {}).get(t, 0)),
    }
    names = {x["slug"]: x["name"] for x in db["tools"]}
    top = sorted(((names.get(k, k), v) for k, v in db["usage"].items()),
                 key=lambda x: -x[1])
    reqs = [dict(r, date=fmt_ts(r["ts"])) for r in db["requests"]]
    reps = [dict(r, date=fmt_ts(r["ts"])) for r in db["reports"]]
    return page(db, u, ADMIN_BODY, stats=stats, tools_all=sorted(db["tools"], key=lambda x: x.get("sort", 99)),
                users=db["users"], settings=db["settings"], support=db["support"],
                requests=reqs, reports=reps, top=top, usage=db["usage"])


def _admin_save(fn):
    db = load_db()
    fn(db)
    save_db(db)
    flash("Save ho gaya ✔")
    return redirect(url_for("admin"))


@app.route("/admin/tool", methods=["POST"])
@owner_required
def admin_tool():
    def f(db):
        slug = request.form.get("slug")
        if request.form.get("delete"):
            db["tools"] = [t for t in db["tools"] if t["slug"] != slug]
            return
        for t in db["tools"]:
            if t["slug"] == slug:
                t["name"] = (request.form.get("name") or t["name"])[:60]
                t["icon"] = (request.form.get("icon") or t["icon"])[:4]
                t["badge"] = request.form.get("badge") or ""
                t["sort"] = int(request.form.get("sort") or t["sort"])
                t["on"] = request.form.get("on") == "1"
    return _admin_save(f)


@app.route("/admin/tool-add", methods=["POST"])
@owner_required
def admin_tool_add():
    def f(db):
        slug = (request.form.get("slug") or "").strip().lower().replace(" ", "-")[:40]
        if slug and not find_tool(db, slug):
            db["tools"].append({"slug": slug,
                                "name": (request.form.get("name") or slug)[:60],
                                "icon": (request.form.get("icon") or "🧰")[:4],
                                "badge": "", "on": True,
                                "sort": max([t.get("sort", 0) for t in db["tools"]] + [0]) + 1})
    return _admin_save(f)


@app.route("/admin/user", methods=["POST"])
@owner_required
def admin_user():
    def f(db):
        uid = request.form.get("id")
        act = request.form.get("act")
        for x in db["users"]:
            if x["id"] == uid:
                if act == "approve":
                    x["status"] = "approved"
                elif act == "block":
                    x["status"] = "blocked"
                elif act == "limit":
                    try:
                        x["limit"] = int(request.form.get("limit"))
                    except Exception:
                        x["limit"] = None
                elif act == "delete" and not x.get("owner"):
                    db["users"] = [y for y in db["users"] if y["id"] != uid]
    return _admin_save(f)


@app.route("/admin/limits", methods=["POST"])
@owner_required
def admin_limits():
    def f(db):
        for k in ("default_limit", "guest_limit", "bonus_amount"):
            try:
                db["settings"][k] = max(0, int(request.form.get(k)))
            except Exception:
                pass
    return _admin_save(f)


@app.route("/admin/addall", methods=["POST"])
@owner_required
def admin_addall():
    def f(db):
        try:
            amt = int(request.form.get("amount") or 0)
        except Exception:
            amt = 0
        for x in db["users"]:
            if x["status"] == "approved":
                x["credits"] = int(x.get("credits", 0)) + amt
    return _admin_save(f)


@app.route("/admin/elaan", methods=["POST"])
@owner_required
def admin_elaan():
    def f(db):
        db["settings"]["elaan_on"] = request.form.get("on") == "1"
        db["settings"]["elaan_title"] = (request.form.get("title") or "")[:120]
        db["settings"]["elaan_message"] = (request.form.get("message") or "")[:500]
    return _admin_save(f)


@app.route("/admin/support-add", methods=["POST"])
@owner_required
def admin_support_add():
    def f(db):
        db["support"].append({"id": uuid.uuid4().hex[:12],
                              "name": (request.form.get("name") or "")[:60],
                              "number": (request.form.get("number") or "")[:30]})
    return _admin_save(f)


@app.route("/admin/support-del", methods=["POST"])
@owner_required
def admin_support_del():
    def f(db):
        db["support"] = [c for c in db["support"] if c["id"] != request.form.get("id")]
    return _admin_save(f)


@app.route("/admin/request", methods=["POST"])
@owner_required
def admin_request():
    def f(db):
        rid = request.form.get("id")
        if request.form.get("act") == "delete":
            db["requests"] = [r for r in db["requests"] if r["id"] != rid]
        else:
            for r in db["requests"]:
                if r["id"] == rid:
                    r["done"] = True
    return _admin_save(f)


@app.route("/admin/report-del", methods=["POST"])
@owner_required
def admin_report_del():
    def f(db):
        db["reports"] = [r for r in db["reports"] if r["id"] != request.form.get("id")]
    return _admin_save(f)


@app.route("/admin/banner", methods=["POST"])
@owner_required
def admin_banner():
    def f(db):
        db["settings"]["banner_on"] = request.form.get("on") == "1"
        db["settings"]["banner_text"] = (request.form.get("text") or "")[:200]
    return _admin_save(f)


@app.route("/admin/maintenance", methods=["POST"])
@owner_required
def admin_maintenance():
    def f(db):
        db["settings"]["maintenance_on"] = request.form.get("on") == "1"
        db["settings"]["maintenance_message"] = (request.form.get("message") or "")[:300]
    return _admin_save(f)


@app.route("/admin/settings", methods=["POST"])
@owner_required
def admin_settings():
    def f(db):
        name = (request.form.get("site_name") or "").strip()[:40]
        if name:
            db["settings"]["site_name"] = name
    return _admin_save(f)


@app.route("/admin/backup")
@owner_required
def admin_backup():
    db = load_db()
    resp = make_response(json.dumps(db, ensure_ascii=False, indent=1))
    resp.headers["Content-Disposition"] = "attachment; filename=chuza-tools-backup.json"
    resp.headers["Content-Type"] = "application/json"
    return resp


@app.errorhandler(404)
def _404(e):
    db = load_db()
    return page(db, current_user(db),
                '<div class="empty"><div class="t">Page Nahi Mila</div><div class="s">Ye page maujood nahi hai — Home par wapas jayein</div></div>'), 404


@app.errorhandler(403)
def _403(e):
    db = load_db()
    return page(db, current_user(db),
                '<div class="empty"><div class="t">Access Nahi Hai</div><div class="s">Ye page sirf owner ke liye hai</div></div>'), 403


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
