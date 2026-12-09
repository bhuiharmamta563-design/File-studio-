import hashlib
import io
import json
import shutil
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

st.set_page_config(page_title="My Files Pro", page_icon="📁", layout="centered")

# ---------------------------------------------------------------- setup
ROOT = Path("storage")
TRASH = ROOT / ".trash"
META = ROOT / ".meta.json"

CATS = {
    "Photos": ("🖼️", {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}),
    "Videos": ("🎬", {".mp4", ".mkv", ".mov", ".avi", ".webm"}),
    "Audio": ("🎵", {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}),
    "Documents": ("📄", {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".md"}),
    "APKs": ("🤖", {".apk"}),
    "Archives": ("🗜️", {".zip", ".rar", ".7z", ".tar", ".gz"}),
    "Others": ("📦", set()),
}
RESOLUTIONS = {
    "Phone 1080×2400": (1080, 2400),
    "Phone 1080×1920": (1080, 1920),
    "Desktop 1920×1080": (1920, 1080),
    "4K 3840×2160": (3840, 2160),
}

ROOT.mkdir(exist_ok=True)
TRASH.mkdir(exist_ok=True)
for _c in CATS:
    (ROOT / _c).mkdir(exist_ok=True)

# Soft हमेशा default रहता है; बाकी modes ऊपर Mode बटन से बदलते हैं।
THEMES = {
    "Soft": {"bg": "#F2EEE8", "card": "#FFFFFF", "hover": "#E6DFD5", "text": "#2F3237", "muted": "#7B766E", "accent": "#4F8A8B", "scheme": "light"},
    "Light": {"bg": "#F7F8FA", "card": "#FFFFFF", "hover": "#E6E9EF", "text": "#14171C", "muted": "#5F6672", "accent": "#2563EB", "scheme": "light"},
    "Dim": {"bg": "#1B1F27", "card": "#272C36", "hover": "#363D4A", "text": "#E8EAEE", "muted": "#A3ABB8", "accent": "#7AB2FF", "scheme": "dark"},
    "Dark": {"bg": "#000000", "card": "#1C1C1E", "hover": "#2E2E32", "text": "#FFFFFF", "muted": "#A0A0A8", "accent": "#6AA9FF", "scheme": "dark"},
}
st.session_state.setdefault("mode", "Soft")
if st.session_state["mode"] not in THEMES:
    st.session_state["mode"] = "Soft"
T = THEMES[st.session_state["mode"]]

CSS = """
<style>
:root {color-scheme: __SCHEME__;}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {background:__BG__ !important;}
.stApp {color:__TEXT__; font-weight:700;}

/* टेक्स्ट */
.stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp summary {color:__TEXT__ !important;}
.stApp p, .stApp label, .stApp li {font-size:1.15rem !important; font-weight:700 !important;}
.stApp h1 {font-size:2.7rem !important; font-weight:800 !important;}
.stApp h2, .stApp h3 {font-size:1.9rem !important; font-weight:800 !important;}
[data-testid="stCaptionContainer"] p {font-size:1.05rem !important; font-weight:600 !important; color:__MUTED__ !important;}
.muted {color:__MUTED__ !important; font-size:1.1rem; font-weight:700;}
.big {font-size:2.6rem; font-weight:800;}

/* card (storage वाला बॉक्स) */
.card {background:__CARD__; border:1px solid __HOVER__; border-radius:24px; padding:22px 24px; margin-bottom:14px; box-shadow:0 2px 8px rgba(0,0,0,.08);}
.card, .card span {color:__TEXT__;}

/* बटन */
div.stButton > button, div.stDownloadButton > button, [data-testid="stBaseButton-secondary"] {
    border-radius:18px; padding:16px 8px; background-color:__CARD__ !important;
    border:1px solid __HOVER__ !important; box-shadow:0 1px 3px rgba(0,0,0,.08);
}
div.stButton > button p, div.stDownloadButton > button p, [data-testid="stBaseButton-secondary"] p {font-size:1.2rem !important; font-weight:800 !important; color:__TEXT__ !important;}
div.stButton > button:hover, div.stDownloadButton > button:hover, [data-testid="stBaseButton-secondary"]:hover {background-color:__HOVER__ !important; border-color:__ACCENT__ !important;}
div.stButton > button:hover p, div.stDownloadButton > button:hover p, [data-testid="stBaseButton-secondary"]:hover p {color:__ACCENT__ !important;}
[data-testid="stBaseButton-primary"] {background-color:__ACCENT__ !important; border-color:__ACCENT__ !important; border-radius:18px;}
[data-testid="stBaseButton-primary"] p {color:#FFFFFF !important;}

/* लिखने वाले बॉक्स और dropdown */
[data-testid="stTextInputRootElement"], [data-testid="stTextInputRootElement"] div,
[data-testid="stNumberInputContainer"], [data-testid="stNumberInputContainer"] div,
[data-baseweb="input"], [data-baseweb="input"] > div, [data-baseweb="base-input"],
[data-baseweb="select"] > div, [data-baseweb="select"] > div > div,
[data-testid="stFileUploaderDropzone"] {background-color:__CARD__ !important; border-color:__HOVER__ !important;}
.stApp input, .stApp textarea {color:__TEXT__ !important; -webkit-text-fill-color:__TEXT__ !important; font-size:1.15rem !important; font-weight:700 !important;}
.stApp input::placeholder, .stApp textarea::placeholder {color:__MUTED__ !important; -webkit-text-fill-color:__MUTED__ !important; opacity:1 !important;}
[data-baseweb="select"] div, [data-baseweb="select"] span, [data-baseweb="select"] input {color:__TEXT__ !important; font-size:1.15rem !important; font-weight:700 !important;}
[data-baseweb="select"] svg {fill:__MUTED__ !important;}
[data-testid="stFileUploaderDropzone"] *:not(button):not(button *) {color:__TEXT__ !important;}

/* dropdown की लिस्ट (ये पेज के बाहर खुलती है) */
[data-baseweb="popover"], [data-baseweb="popover"] > div, [data-baseweb="menu"], [data-baseweb="popover"] ul, [data-baseweb="popover"] [role="listbox"] {background-color:__CARD__ !important;}
[role="option"] {background-color:__CARD__ !important; color:__TEXT__ !important; font-size:1.15rem !important; font-weight:700 !important; padding-top:12px !important; padding-bottom:12px !important;}
[role="option"] * {color:__TEXT__ !important; font-size:1.15rem !important; font-weight:700 !important;}
[role="option"]:hover, [role="option"][aria-selected="true"] {background-color:__HOVER__ !important;}

/* radio बटन */
label[data-baseweb="radio"] > div:first-child {background-color:__CARD__ !important; border:2px solid __MUTED__ !important;}
label[data-baseweb="radio"]:has(input:checked) > div:first-child {background-color:__ACCENT__ !important; border-color:__ACCENT__ !important;}
label[data-baseweb="radio"]:has(input:checked) p {color:__ACCENT__ !important;}

/* expander, tabs, alerts, progress */
[data-testid="stExpander"] {background-color:__CARD__; border:1px solid __HOVER__ !important; border-radius:18px;}
[data-testid="stExpander"] details, [data-testid="stExpander"] summary {background-color:transparent !important;}
button[role="tab"] p {color:__MUTED__ !important;}
button[role="tab"][aria-selected="true"] p {color:__ACCENT__ !important;}
[data-baseweb="tab-highlight"] {background-color:__ACCENT__ !important;}
[data-testid="stAlert"] {background-color:__CARD__ !important; border:1px solid __HOVER__; border-radius:16px;}
[data-testid="stAlert"] p {color:__TEXT__ !important;}
.stProgress > div > div > div > div {background-color:__ACCENT__ !important;}
</style>
"""
for _k, _v in {
    "__SCHEME__": T["scheme"], "__BG__": T["bg"], "__CARD__": T["card"], "__HOVER__": T["hover"],
    "__TEXT__": T["text"], "__MUTED__": T["muted"], "__ACCENT__": T["accent"],
}.items():
    CSS = CSS.replace(_k, _v)
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------- helpers
def human(n):
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def cat_of(p: Path):
    ext = p.suffix.lower()
    for c, (_, exts) in CATS.items():
        if ext in exts:
            return c
    return "Others"


def all_files():
    return [p for p in ROOT.rglob("*") if p.is_file() and not p.name.startswith(".") and ".trash" not in p.parts]


def load_meta():
    try:
        return json.loads(META.read_text())
    except Exception:
        return {"fav": []}


def save_meta(m):
    META.write_text(json.dumps(m))


def unique_path(path: Path):
    if not path.exists():
        return path
    i = 1
    while True:
        cand = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not cand.exists():
            return cand
        i += 1


def go(page, cat=None):
    st.session_state["page"] = page
    if cat:
        st.session_state["cat"] = cat


def open_preview(p):
    st.session_state["preview"] = str(p)


def md5(p: Path):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def when(p: Path):
    return datetime.fromtimestamp(p.stat().st_mtime).strftime("%d %b %Y, %H:%M")


# ---------------------------------------------------------------- preview
def wallpaper_maker(p: Path):
    img = Image.open(p).convert("RGB")
    res = st.selectbox("Size", list(RESOLUTIONS), key="wp_res")
    c1, c2 = st.columns(2)
    blur = c1.slider("Blur", 0, 20, 0, key="wp_blur")
    bright = c2.slider("Brightness", 0.3, 1.7, 1.0, 0.05, key="wp_bright")
    out = ImageOps.fit(img, RESOLUTIONS[res], Image.LANCZOS)
    if blur:
        out = out.filter(ImageFilter.GaussianBlur(blur))
    out = ImageEnhance.Brightness(out).enhance(bright)
    st.image(out)
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=92)
    st.download_button("⬇️ Download wallpaper", buf.getvalue(), f"wallpaper_{p.stem}.jpg", "image/jpeg", key="wp_dl")


def preview_block():
    sp = st.session_state.get("preview")
    if not sp:
        return
    p = Path(sp)
    if not p.exists():
        st.session_state["preview"] = None
        return
    with st.container(border=True):
        top = st.columns([5, 1])
        top[0].markdown(f"**{p.name}**  \n<span class='muted'>{human(p.stat().st_size)} · {when(p)}</span>", unsafe_allow_html=True)
        if top[1].button("✖", key="close_prev"):
            st.session_state["preview"] = None
            st.rerun()
        c = cat_of(p)
        if c == "Photos":
            st.image(str(p))
            if st.toggle("🎨 Wallpaper maker", key="wp_toggle"):
                wallpaper_maker(p)
        elif c == "Videos":
            st.video(str(p))
        elif c == "Audio":
            st.audio(str(p))
        elif p.suffix.lower() in {".txt", ".md"}:
            st.text(p.read_text(errors="ignore")[:5000])
        elif p.suffix.lower() == ".csv":
            try:
                st.dataframe(pd.read_csv(p).head(200))
            except Exception:
                st.info("CSV preview नहीं हो पाया।")
        else:
            st.info("इस फाइल का preview उपलब्ध नहीं है, डाउनलोड कर लो।")
        st.download_button("⬇️ Download", p.read_bytes(), p.name, key=f"pv_dl_{p}")


# ---------------------------------------------------------------- file actions
def file_actions(p: Path):
    meta = load_meta()
    rel = str(p)
    is_fav = rel in meta["fav"]
    c1, c2, c3, c4 = st.columns(4)
    c1.button("👁️ Open", key=f"o_{p}", on_click=open_preview, args=(p,))
    c2.download_button("⬇️", p.read_bytes(), p.name, key=f"d_{p}")
    if c3.button("⭐" if not is_fav else "★", key=f"f_{p}"):
        if is_fav:
            meta["fav"].remove(rel)
        else:
            meta["fav"].append(rel)
        save_meta(meta)
        st.rerun()
    if c4.button("🗑️", key=f"x_{p}"):
        shutil.move(str(p), str(unique_path(TRASH / f"{int(time.time())}__{p.name}")))
        if rel in meta["fav"]:
            meta["fav"].remove(rel)
            save_meta(meta)
        st.rerun()
    new = st.text_input("Rename", p.name, key=f"rn_{p}")
    if new != p.name and st.button("Save name", key=f"rs_{p}"):
        target = p.with_name(new)
        if target.exists():
            st.error("इस नाम की फाइल पहले से है।")
        else:
            p.rename(target)
            if rel in meta["fav"]:
                meta["fav"][meta["fav"].index(rel)] = str(target)
                save_meta(meta)
            st.rerun()


# ---------------------------------------------------------------- pages
def page_home():
    files = all_files()
    used = sum(f.stat().st_size for f in files)
    total, _, free = shutil.disk_usage(".")
    st.markdown(
        f"<div class='card'><div class='muted'>All files</div><br>"
        f"<span class='big'>{human(used)}</span> <span class='muted'>| {human(total)} server disk</span></div>",
        unsafe_allow_html=True,
    )
    st.progress(min(used / total, 1.0))

    counts = {c: 0 for c in CATS}
    for f in files:
        counts[cat_of(f)] += 1
    cols = st.columns(3)
    for i, (c, (icon, _)) in enumerate(CATS.items()):
        cols[i % 3].button(f"{icon}\n\n{c}\n\n{counts[c]}", key=f"tile_{c}", on_click=go, args=("Files", c))

    meta = load_meta()
    favs = [Path(x) for x in meta["fav"] if Path(x).exists()]
    if favs:
        st.subheader("⭐ Favorites")
        for p in favs[:5]:
            st.button(f"{CATS[cat_of(p)][0]} {p.name}", key=f"hf_{p}", on_click=open_preview, args=(p,))

    st.subheader("🕘 Recents")
    recents = sorted(files, key=lambda x: x.stat().st_mtime, reverse=True)[:8]
    if not recents:
        st.info("अभी कोई फाइल नहीं है। Upload tab से फाइलें डालो।")
    for p in recents:
        st.button(f"{CATS[cat_of(p)][0]} {p.name} · {human(p.stat().st_size)}", key=f"hr_{p}", on_click=open_preview, args=(p,))


def page_files():
    c1, c2 = st.columns(2)
    cat = c1.selectbox("Category", ["All", "Favorites"] + list(CATS), key="cat")
    sort = c2.selectbox("Sort", ["Newest", "Oldest", "Name A-Z", "Largest", "Smallest"])
    q = st.text_input("🔍 Search", placeholder="फाइल का नाम लिखो")
    view = st.radio("View", ["List", "Grid"], horizontal=True)

    files = all_files()
    if cat == "Favorites":
        fav = set(load_meta()["fav"])
        files = [f for f in files if str(f) in fav]
    elif cat != "All":
        files = [f for f in files if cat_of(f) == cat]
    if q:
        files = [f for f in files if q.lower() in f.name.lower()]
    keyf = {
        "Newest": (lambda x: -x.stat().st_mtime),
        "Oldest": (lambda x: x.stat().st_mtime),
        "Name A-Z": (lambda x: x.name.lower()),
        "Largest": (lambda x: -x.stat().st_size),
        "Smallest": (lambda x: x.stat().st_size),
    }[sort]
    files.sort(key=keyf)

    st.caption(f"{len(files)} files · {human(sum(f.stat().st_size for f in files))}")
    per = 12
    pages = max(1, -(-len(files) // per))
    pg = st.number_input("Page", 1, pages, 1) if pages > 1 else 1
    chunk = files[(pg - 1) * per : pg * per]

    if view == "Grid":
        cols = st.columns(3)
        for i, p in enumerate(chunk):
            with cols[i % 3]:
                if cat_of(p) == "Photos":
                    st.image(str(p))
                else:
                    st.markdown(f"<div style='font-size:3rem;text-align:center'>{CATS[cat_of(p)][0]}</div>", unsafe_allow_html=True)
                st.caption(p.name)
                st.button("Open", key=f"g_{p}", on_click=open_preview, args=(p,))
    else:
        for p in chunk:
            with st.expander(f"{CATS[cat_of(p)][0]} {p.name} · {human(p.stat().st_size)} · {when(p)}"):
                file_actions(p)

    if files:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p, p.name)
        st.download_button(f"📦 Download all {len(files)} as ZIP", buf.getvalue(), "files.zip", "application/zip")


def page_upload():
    st.subheader("⬆️ Upload")
    ups = st.file_uploader("फाइलें चुनो (अपने-आप category में चली जाएँगी)", accept_multiple_files=True)
    if ups and st.button("Save files"):
        for u in ups:
            tmp = Path(u.name)
            dest = unique_path(ROOT / cat_of(tmp) / tmp.name)
            dest.write_bytes(u.getbuffer())
        st.success(f"{len(ups)} फाइलें save हो गईं।")


def page_downloader():
    st.subheader("⬇️ Video Downloader")
    st.caption("YouTube, Instagram, Facebook और बाकी साइटों के लिंक। सिर्फ़ अपने या अनुमति वाले वीडियो डाउनलोड करो।")
    try:
        import yt_dlp
    except ImportError:
        st.error("yt-dlp install नहीं है। requirements.txt में `yt-dlp` जोड़ो।")
        return

    url = st.text_input("🔗 Video link", placeholder="https://...")
    mode = st.radio("Type", ["Video", "Audio (MP3)"], horizontal=True)
    quality = "Best"
    if mode == "Video":
        quality = st.selectbox("Quality", ["Best", "1080p", "720p", "480p", "360p"])
    with st.expander("🍪 cookies.txt (optional)"):
        st.caption(
            "Private या login वाले वीडियो, या YouTube की 'Sign in' error के लिए। "
            "ये फाइल आपके अकाउंट की चाबी है: किसी को मत दो और GitHub पर कभी मत डालो।"
        )
        ck = st.file_uploader("cookies.txt", type=["txt"], key="ck_file")

    has_ffmpeg = shutil.which("ffmpeg") is not None
    if not has_ffmpeg:
        st.warning("ffmpeg नहीं मिला। Video एक ही फाइल वाली quality में आएगा और MP3 नहीं बनेगा। GitHub पर `packages.txt` में `ffmpeg` लिखो।")

    if st.button("⬇️ Download", disabled=not url.strip(), type="primary"):
        bar = st.progress(0.0, text="शुरू हो रहा है...")

        def hook(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                if total:
                    frac = min(d.get("downloaded_bytes", 0) / total, 1.0)
                    bar.progress(frac, text=f"{frac * 100:.0f}%")
            elif d.get("status") == "finished":
                bar.progress(1.0, text="प्रोसेस हो रहा है...")

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            opts = {
                "outtmpl": str(tmp / "%(title).80s-%(id)s.%(ext)s"),
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "progress_hooks": [hook],
                "max_filesize": 800 * 1024 * 1024,
            }
            if ck is not None:
                cpath = tmp / "cookies.txt"
                cpath.write_bytes(ck.getvalue())
                opts["cookiefile"] = str(cpath)

            if mode == "Audio (MP3)":
                opts["format"] = "bestaudio/best"
                if has_ffmpeg:
                    opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
            else:
                h = None if quality == "Best" else int(quality[:-1])
                hf = f"[height<={h}]" if h else ""
                if has_ffmpeg:
                    opts["format"] = f"bv*{hf}+ba/b{hf}/b"
                    opts["merge_output_format"] = "mp4"
                else:
                    opts["format"] = f"b{hf}[ext=mp4]/b{hf}/b"

            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url.strip()])
            except Exception as e:
                msg = str(e)
                bar.empty()
                if "Sign in" in msg or "bot" in msg.lower():
                    st.error("YouTube ने इस सर्वर को block किया है। cookies.txt डालकर देखो, या ऐप अपने कंप्यूटर/फोन पर चलाओ।")
                elif "login" in msg.lower() or "private" in msg.lower():
                    st.error("ये वीडियो private है या login माँगता है। cookies.txt डालकर देखो।")
                elif "larger than max-filesize" in msg:
                    st.error("वीडियो 800 MB से बड़ा है। कम quality चुनो।")
                else:
                    st.error(f"डाउनलोड नहीं हो पाया: {msg[:300]}")
                return

            done = [f for f in tmp.iterdir() if f.is_file() and f.name != "cookies.txt" and f.suffix not in {".part", ".ytdl"}]
            if not done:
                bar.empty()
                st.error("कोई फाइल नहीं बनी। लिंक जाँचो।")
                return
            best = max(done, key=lambda x: x.stat().st_size)
            dest = unique_path(ROOT / cat_of(best) / best.name)
            shutil.move(str(best), str(dest))

        bar.progress(1.0, text="पूरा हुआ ✅")
        st.success(f"सेव हो गया: {dest.name} ({human(dest.stat().st_size)})")
        c1, c2 = st.columns(2)
        c1.button("👁️ Open", key="dl_open", on_click=open_preview, args=(dest,))
        with open(dest, "rb") as fh:
            c2.download_button("⬇️ Download", fh, dest.name, key="dl_get")


def page_tools():
    t1, t2, t3, t4 = st.tabs(["📊 Storage", "👯 Duplicates", "🗑️ Trash", "💾 Backup"])
    files = all_files()

    with t1:
        if files:
            rows = {}
            for f in files:
                rows[cat_of(f)] = rows.get(cat_of(f), 0) + f.stat().st_size / 1e6
            st.bar_chart(pd.Series(rows, name="MB"))
            st.markdown("**Top 10 largest**")
            top = sorted(files, key=lambda x: -x.stat().st_size)[:10]
            st.dataframe(pd.DataFrame({"File": [f.name for f in top], "Size": [human(f.stat().st_size) for f in top]}))
        else:
            st.info("कोई फाइल नहीं।")

    with t2:
        if st.button("Scan for duplicates"):
            by_size = {}
            for f in files:
                by_size.setdefault(f.stat().st_size, []).append(f)
            groups = {}
            for fl in by_size.values():
                if len(fl) > 1:
                    for f in fl:
                        groups.setdefault(md5(f), []).append(f)
            st.session_state["dups"] = [g for g in groups.values() if len(g) > 1]
        for g in st.session_state.get("dups", []):
            with st.container(border=True):
                for p in g:
                    if p.exists():
                        c1, c2 = st.columns([4, 1])
                        c1.write(f"{p.name} · {human(p.stat().st_size)}")
                        if c2.button("🗑️", key=f"dup_{p}"):
                            shutil.move(str(p), str(unique_path(TRASH / f"{int(time.time())}__{p.name}")))
                            st.rerun()
        if "dups" in st.session_state and not st.session_state["dups"]:
            st.success("कोई duplicate नहीं मिला 🎉")

    with t3:
        trashed = [p for p in TRASH.iterdir() if p.is_file()]
        if not trashed:
            st.info("Trash खाली है।")
        for p in trashed:
            c1, c2 = st.columns([4, 1])
            name = p.name.split("__", 1)[-1]
            c1.write(f"{name} · {human(p.stat().st_size)}")
            if c2.button("↩️", key=f"rst_{p}"):
                shutil.move(str(p), str(unique_path(ROOT / cat_of(Path(name)) / name)))
                st.rerun()
        if trashed and st.button("Empty trash"):
            for p in trashed:
                p.unlink()
            st.rerun()

    with t4:
        if files:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for p in files:
                    z.write(p, str(p.relative_to(ROOT)))
            st.download_button("Download full backup (ZIP)", buf.getvalue(), "backup.zip", "application/zip")
        st.caption("⚠️ Streamlit Cloud पर server restart होने से फाइलें मिट सकती हैं, इसलिए backup लेते रहो।")


# ---------------------------------------------------------------- main
st.title("My Files")
st.radio("🎨 Mode", list(THEMES), key="mode", horizontal=True)
st.session_state.setdefault("page", "Home")
st.radio("Menu", ["Home", "Files", "Upload", "Downloader", "Tools"], key="page", horizontal=True, label_visibility="collapsed")

preview_block()

{
    "Home": page_home,
    "Files": page_files,
    "Upload": page_upload,
    "Downloader": page_downloader,
    "Tools": page_tools,
}[st.session_state["page"]]()
