"""
Road Object Detector - simple app.

Start it by double-clicking  start_app.bat  (Windows)
or run:  python -m streamlit run app.py

Users: upload a video -> say where it was filmed -> click Run -> get a map report.

FIXES in this version (for the "black screen" problem):
  1. Startup imports are wrapped so a failure shows a readable error + traceback.
  2. Huge map reports / annotated videos are no longer pushed into the browser
     (this is what freezes or blanks the tab after a run).
  3. The whole results section is wrapped so one failure can't blank the page.
  4. st.map falls back gracefully on older Streamlit versions.
  5. Report/video/CSV file reads are guarded against missing files.
"""

import json
import re
import shlex
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Road Object Detector", page_icon="🛣️", layout="wide")
st.title("🛣️ Road Object Detector")
st.caption("App version: v6 - reads GPS printed on GPS Map Camera videos + same detection defaults as the terminal")

# Limits so the browser tab never gets flooded with huge payloads.
MAX_REPORT_PREVIEW_BYTES = 15 * 1024 * 1024      # 15 MB: max HTML shown inline
MAX_REPORT_DOWNLOAD_BYTES = 200 * 1024 * 1024    # 200 MB: max HTML offered as download
MAX_VIDEO_DOWNLOAD_BYTES = 200 * 1024 * 1024     # 200 MB: max video offered as download

# The first start loads PyTorch/YOLO, which can take a minute. Show a message meanwhile
# so the page is never just blank.
try:
    with st.spinner("Starting up... the first launch can take a minute or two."):
        import cv2
        import pandas as pd
        import requests

        import detect_video as dv
except BaseException as e:  # noqa: BLE001 - includes SystemExit raised by some libs
    st.error(f"The app could not start: {e}")
    st.code("".join(traceback.format_exception(*sys.exc_info())), language="text")
    st.info("Fix the error above (often a missing package: try `pip install -r requirements.txt`) "
            "and refresh the page.")
    st.stop()

HERE = Path(__file__).resolve().parent
WEIGHTS = HERE / "best.pt"
VIDEO_TYPES = ["mp4", "mov", "avi", "mkv", "webm", "m4v"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
COORD_RE = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*[,;\s]\s*-?\d+(?:\.\d+)?\s*$")

# --- Built-in test route (Alangilan / Golden Country Homes) -----------------
# The test videos all pass these streets, in this order. No searching, no questions.
#
# !! The coordinates below are PLACEHOLDERS (roughly 100 m apart near the campus area),
# !! because the streets could not be looked up online. Put the exact numbers in once:
# !! run the app -> "Route settings" -> paste lat, lon for each street -> "Save pins".
# !! (Or just edit the numbers here.) Saved pins are stored in known_places.json.
TEST_ROUTE = [
    ("Mars Street",    13.7861, 121.0751),
    ("Universe 2",     13.7861, 121.0761),
    ("Neptune Street", 13.7861, 121.0771),
]
KNOWN_PLACES_FILE = HERE / "known_places.json"

OPT_PRESET = "Automatic - Alangilan / Golden Country Homes test area"
OPT_AUTO = "Use the GPS saved inside the video (automatic)"
OPT_PLACES = "I'll type the streets / places the video passed"
OPT_GPX = "I have a GPX file from a GPS app"
OPT_SKIP = "Skip - I don't need a map"

ss = st.session_state
ss.setdefault("video_path", None)
ss.setdefault("video_key", None)
ss.setdefault("result", None)
ss.setdefault("gps_check", {})


# ----------------------------------------------------------------- helpers
@st.cache_resource(show_spinner="Loading the detection model...")
def load_model():
    if not WEIGHTS.exists():
        return None
    return dv.YOLO(str(WEIGHTS))


@st.cache_data(show_spinner=False, ttl=3600)
def geocode(query: str):
    """Return (lat, lon, label) for coordinates or a place name, or None."""
    if COORD_RE.match(query):
        lat, lon = dv.parse_latlon(query)
        return lat, lon, "Coordinates you typed"
    r = requests.get(
        NOMINATIM,
        params={"q": query, "format": "jsonv2", "limit": 1},
        headers={"User-Agent": "RoadObjectDetector/1.0 (local app)"},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        return None
    d = data[0]
    return float(d["lat"]), float(d["lon"]), d.get("display_name", "")


def resolve_places(lines, area):
    rows = []
    for raw in lines:
        q = raw.strip()
        if not q:
            continue
        is_coord = bool(COORD_RE.match(q))
        query = q
        if not is_coord and area and area.lower() not in q.lower():
            query = f"{q}, {area}"
        try:
            res = geocode(query)
            if not is_coord:
                time.sleep(1.1)  # be polite to the free geocoding service
        except requests.RequestException:
            rows.append({"text": raw, "ok": False, "error": "Could not reach the search service (check internet)."})
            continue
        except Exception as e:  # bad coordinates etc.
            rows.append({"text": raw, "ok": False, "error": f"Could not read this line: {e}"})
            continue
        if res is None:
            rows.append({"text": raw, "ok": False, "error": "Not found - try adding more detail, or paste coordinates."})
        else:
            rows.append({"text": raw, "ok": True, "lat": res[0], "lon": res[1], "label": res[2]})
    return rows


def load_known_places():
    """Pins you saved earlier: {"Mars Street": [lat, lon], ...}"""
    try:
        data = json.loads(KNOWN_PLACES_FILE.read_text(encoding="utf-8"))
        return {k: (float(v[0]), float(v[1])) for k, v in data.items()}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {}


def save_known_places(places):
    KNOWN_PLACES_FILE.write_text(
        json.dumps({k: [v[0], v[1]] for k, v in places.items()}, indent=2),
        encoding="utf-8",
    )


def preset_points():
    """The built-in test route as (name, lat, lon, confirmed).

    'confirmed' is True when you saved an exact pin for that street (known_places.json).
    """
    known = load_known_places()
    pts = []
    for name, lat, lon in TEST_ROUTE:
        if name in known:
            lat, lon = known[name]
            pts.append((name, lat, lon, True))
        else:
            pts.append((name, lat, lon, False))
    return pts


def video_info(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    cap.release()
    return (frames / fps) if frames > 0 else 0.0


def gps_status(path):
    if path in ss.gps_check:
        return ss.gps_check[path]
    msg = None

    # 1) GPS stored inside the video file (needs ExifTool)
    if not shutil.which("exiftool"):
        why_inside = "ExifTool isn't installed"
    else:
        try:
            track, why_inside = dv.read_embedded_gps(path, video_info(path))
            if track:
                msg = ("success", f"Good news: this video has GPS saved in it ({track.method}). "
                                  "Nothing else is needed.")
        except Exception as e:
            why_inside = f"could not check: {e}"

    # 2) coordinates printed on the picture (e.g. the 'GPS Map Camera' app)
    why_printed = "not available"
    if msg is None and hasattr(dv, "read_overlay_gps"):
        try:
            with st.spinner("Looking for GPS coordinates printed on the video..."):
                track, why_printed = dv.read_overlay_gps(path, video_info(path))
            if track:
                msg = ("success", "Good news: GPS coordinates are printed on this video and were "
                                  f"read automatically ({track.method}). Nothing else is needed.")
        except Exception as e:
            why_printed = f"could not check: {e}"

    if msg is None:
        msg = ("info", f"No GPS found inside this video ({why_inside}) or printed on it "
                       f"({why_printed}). Another option below is used instead.")
    ss.gps_check[path] = msg
    return msg


def save_upload(up):
    tmp = Path(tempfile.mkdtemp(prefix="rod_"))
    dest = tmp / Path(up.name).name
    dest.write_bytes(up.getbuffer())
    return str(dest)


def show_html(html, height=1150):
    """Show an HTML string. Uses st.iframe on new Streamlit, components.html on old ones."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:
        components.html(html, height=height, scrolling=True)


def show_map(df):
    """st.map with a fallback for Streamlit versions that don't accept size/zoom."""
    try:
        st.map(df, size=30, zoom=15)
    except TypeError:
        st.map(df)


def file_size(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return -1


def mb(n):
    return f"{n / (1024 * 1024):.1f} MB"


# ------------------------------------------------------------------ header
st.write("Upload a road video. The app finds objects such as potholes, signs and poles, "
         "and shows **where** they are on a map.")

try:
    model_ok = load_model() is not None
except Exception as e:
    st.error(f"The detection model could not be loaded: {e}")
    st.code("".join(traceback.format_exception(*sys.exc_info())), language="text")
    st.stop()

if not model_ok:
    st.error(f"The model file **best.pt** was not found. Put it in:  \n`{HERE}`")
    st.stop()

# ----------------------------------------------------------------- step 1
st.header("1. Your video")
tab_up, tab_link = st.tabs(["Upload a file", "Paste a link"])
with tab_up:
    up = st.file_uploader("Drag a video here", type=VIDEO_TYPES)
    if up is not None:
        key = ("file", up.name, up.size)
        if ss.video_key != key:
            ss.video_path, ss.video_key, ss.result = save_upload(up), key, None
with tab_link:
    url = st.text_input("YouTube or direct video link")
    if st.button("Download this video") and url.strip():
        try:
            with st.spinner("Downloading..."):
                ss.video_path = dv.download_video(url.strip())
            ss.video_key, ss.result = ("url", url.strip()), None
        except (Exception, SystemExit) as e:
            st.error(f"Could not download that link: {e}")

video_path = ss.video_path
if video_path and Path(video_path).exists():
    st.success(f"Ready: {Path(video_path).name}")
else:
    video_path = None

# ----------------------------------------------------------------- step 2
st.header("2. Where was it filmed?")
mode = st.radio("How should we find the locations?",
                [OPT_PRESET, OPT_AUTO, OPT_PLACES, OPT_GPX, OPT_SKIP],
                label_visibility="collapsed")

route_str, gpx_path, location_ok = None, None, True

if mode == OPT_PRESET:
    # 1) If the video has GPS inside it, that is the most accurate - use it automatically.
    use_embedded = False
    if video_path:
        kind, text = gps_status(video_path)
        if kind == "success":
            st.success(text)
            use_embedded = True

    # 2) Otherwise use the built-in Alangilan test route. Nothing to type or choose.
    if not use_embedded:
        points = preset_points()

        with st.expander("Route settings (optional)"):
            st.caption("Streets are taken in this order: "
                       + " → ".join(p[0] for p in points) + ".")
            reverse = st.checkbox("This video went the other way (reverse the order)")
            st.caption("Exact position of each street - right-click the spot in Google Maps, "
                       "click the numbers to copy them, paste here as  lat, lon.")
            overrides = {}
            for name, lat, lon, _ in points:
                val = st.text_input(name, value=f"{lat:.6f}, {lon:.6f}", key=f"pin_{name}")
                if COORD_RE.match(val):
                    overrides[name] = dv.parse_latlon(val)
                else:
                    st.caption(f"⚠️ Could not read '{val}' for {name} - using the previous value.")
            if st.button("Save pins (do this once)"):
                known = load_known_places()
                known.update(overrides)
                save_known_places(known)
                st.success(f"Saved to {KNOWN_PLACES_FILE.name}. Used automatically from now on.")

        route = [(n, *overrides.get(n, (la, lo)), ok) for n, la, lo, ok in points]
        if reverse:
            route = route[::-1]

        if video_path:
            st.info("No GPS inside this video, so the built-in test route is used: "
                    + " → ".join(r[0] for r in route) + ".")
        else:
            st.caption("Upload a video first. If it has no GPS inside, the built-in test route is used: "
                       + " → ".join(r[0] for r in route) + ".")
        if not all(r[3] for r in route):
            st.warning("Street positions are approximate until you save exact pins "
                       "(open 'Route settings' once, paste the coordinates, click Save pins). "
                       "Until then map positions are only rough.")
        show_map(pd.DataFrame([{"lat": r[1], "lon": r[2]} for r in route]))
        route_str = "; ".join(f"{r[1]},{r[2]}" for r in route)

elif mode == OPT_AUTO:
    if video_path:
        kind, text = gps_status(video_path)
        getattr(st, kind)(text)
    else:
        st.caption("Upload a video first and we'll check it for GPS.")

elif mode == OPT_PLACES:
    area = st.text_input("Town / city (added to every search)", value="Batangas City, Philippines")
    text = st.text_area(
        "One place per line, in the order the video travelled",
        placeholder="Mars Street, Golden Country Homes, Alangilan\nNeptune Street, Golden Country Homes, Alangilan",
        height=130,
    )
    st.caption("First line = where the video starts, last line = where it ends. "
               "You can also paste coordinates (e.g. 13.7861, 121.0751). "
               "Tip: in Google Maps, right-click a spot and click the numbers to copy them.")
    lines = [l for l in text.splitlines() if l.strip()]
    if lines:
        with st.spinner("Finding places..."):
            rows = resolve_places(lines, area.strip())
        found = [r for r in rows if r["ok"]]
        for r in rows:
            if r["ok"]:
                st.write(f"✅ **{r['text']}** → {r['label']}")
            else:
                st.write(f"❌ **{r['text']}** - {r['error']}")
        if found:
            show_map(pd.DataFrame(found)[["lat", "lon"]])
            route_str = "; ".join(f"{r['lat']},{r['lon']}" for r in found)
        st.caption("Check the map: if a pin is in the wrong place, replace that line with coordinates.")
    location_ok = route_str is not None

elif mode == OPT_GPX:
    gpx = st.file_uploader("GPX file", type=["gpx"])
    if gpx is not None:
        gp = Path(tempfile.mkdtemp(prefix="rod_gpx_")) / Path(gpx.name).name
        gp.write_bytes(gpx.getbuffer())
        gpx_path = str(gp)
    location_ok = gpx_path is not None

# ----------------------------------------------------------------- step 3
st.header("3. Options")
def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


with st.expander("Change detection settings (optional)"):
    st.caption("These start at the SAME defaults as running detect_video.py in the terminal. "
               "If you used extra options in the terminal, paste them below.")
    extra = st.text_input("Extra terminal options (optional)", value="",
                          placeholder="e.g.  --conf 0.15 --min-hits 3")
    try:
        base = dv.build_parser().parse_args(shlex.split(extra))
    except (Exception, SystemExit):
        st.warning("Could not read those options, so they are ignored.")
        extra = ""
        base = dv.build_parser().parse_args([])

    d_conf = _clamp(round(float(getattr(base, "conf", dv.CONF)), 2), 0.05, 0.90)
    d_hits = _clamp(int(getattr(base, "min_hits", 5)), 1, 30)
    d_stride = _clamp(int(getattr(base, "stride", 1)), 1, 5)

    conf = st.slider("Minimum confidence - higher means fewer but surer detections",
                     0.05, 0.90, d_conf, 0.01)
    min_hits = st.slider("Frames an object must stay in view before it is counted",
                         1, 30, d_hits)
    stride = st.slider("Speed: check every Nth frame (higher = faster, less thorough)",
                       1, 5, d_stride)

# ----------------------------------------------------------------- step 4
st.header("4. Run")
can_run = video_path is not None and location_ok
if video_path and not location_ok:
    st.info("Finish step 2 above to continue.")
if st.button("▶ Run detection", type="primary", disabled=not can_run):
    model = load_model()
    args = dv.build_parser().parse_args(shlex.split(extra))
    args.conf, args.min_hits, args.stride = conf, min_hits, stride
    ss.settings_used = f"conf={conf}, min_hits={min_hits}, stride={stride}" + (f", extra: {extra}" if extra else "")
    args.show, args.open_report, args.no_prompt, args.hud = False, False, True, True
    args.gpx = gpx_path
    args.route = route_str if mode in (OPT_PLACES, OPT_PRESET) else None
    ss.location_used = (f"route: {args.route}" if args.route else
                        f"GPX file: {args.gpx}" if args.gpx else
                        "nothing sent - detector will look for GPS inside the video"
                        if mode != OPT_SKIP else "map skipped")
    if mode == OPT_SKIP:
        args.no_prompt = True

    bar = st.progress(0.0, text="Starting...")

    def on_progress(done, total):
        frac = min(done / total, 1.0) if total else 0.0
        bar.progress(frac, text=f"Analysing video... {frac * 100:.0f}%")

    args.progress_cb = on_progress
    try:
        if mode == OPT_SKIP:
            args.route = args.gpx = None
        res = dv.process_video(model, video_path, args, dv.DetectionLog())
        bar.progress(1.0, text="Done")
        ss.result = res
    except (Exception, SystemExit) as e:
        bar.empty()
        ss.result = None
        st.error(f"Something went wrong: {e}")
        st.code("".join(traceback.format_exception(*sys.exc_info())), language="text")


# ---------------------------------------------------------------- results
def show_results(res):
    st.header("Results")
    c1, c2, c3 = st.columns(3)
    c1.metric("Objects found", res["total"])
    c2.metric("Placed on the map", f"{res['geotagged']} of {res['total']}")
    c3.metric("Video length", f"{res['duration']:.0f} s")

    st.caption(f"Detection settings used -> {ss.get('settings_used', 'unknown')}")
    st.caption(f"Location input given to the detector -> {ss.get('location_used', 'unknown')}")
    if res["total"] > 0 and res["geotagged"] == 0:
        st.error("Objects were found but none were placed on the map. "
                 "The detector did not use the location input above. "
                 "Please send the line above and the note below to whoever maintains detect_video.py.")

    if res["gps"].get("approximate"):
        st.warning(res["gps"]["note"])
    else:
        st.info(res["gps"]["note"])

    if res["counts"]:
        st.subheader("What was found")
        st.bar_chart(pd.Series(res["counts"]).sort_values(ascending=False))
        st.caption("Counts are objects followed across several frames. In busy scenes the "
                   "same object can occasionally be counted twice - raise the frames setting "
                   "in step 3 if the numbers look too high.")
    else:
        st.write("Nothing was detected. Try lowering the minimum confidence in step 3.")

    # ---- Map report (guarded: huge HTML freezes / blanks the browser tab)
    st.subheader("Map report")
    report_path = Path(res["report"])
    report_size = file_size(report_path)
    report_html = None

    if report_size < 0:
        st.warning(f"The map report file was not found:\n`{report_path}`")
    elif report_size <= MAX_REPORT_PREVIEW_BYTES:
        report_html = report_path.read_text(encoding="utf-8")
        show_html(report_html, height=1150)
    else:
        st.warning(f"The map report is large ({mb(report_size)}), so it isn't previewed here "
                   "to keep the page responsive. Open the file directly in your browser:")
        st.code(str(report_path), language="text")

    # ---- Downloads (guarded)
    st.subheader("Download")
    d1, d2, d3, d4 = st.columns(4)

    with d1:
        if report_size < 0:
            st.caption("Map report: file missing.")
        elif report_size <= MAX_REPORT_DOWNLOAD_BYTES:
            if report_html is None:
                report_html = report_path.read_text(encoding="utf-8")
            st.download_button("Map report (HTML)", report_html,
                               file_name=report_path.name, mime="text/html")
        else:
            st.caption(f"Map report too large ({mb(report_size)}). Saved at:\n`{report_path}`")

    for col, label, key, mime in (
        (d2, "Spreadsheet (CSV)", "csv", "text/csv"),
        (d3, "GeoJSON (for QGIS / Google Earth)", "geojson", "application/geo+json"),
    ):
        with col:
            p = Path(res[key])
            if file_size(p) < 0:
                st.caption(f"{label}: file missing.")
            else:
                st.download_button(label, p.read_bytes(), file_name=p.name, mime=mime)

    with d4:
        vid = Path(res["annotated_video"])
        vsize = file_size(vid)
        if vsize < 0:
            st.caption("Annotated video: file missing.")
        elif vsize <= MAX_VIDEO_DOWNLOAD_BYTES:
            st.download_button("Annotated video", vid.read_bytes(),
                               file_name=vid.name, mime="video/mp4")
        else:
            st.caption(f"Annotated video too large to download here ({mb(vsize)}). "
                       f"Saved at:\n`{vid}`")


res = ss.result
if res:
    try:
        show_results(res)
    except Exception as e:
        st.error(f"Could not display the results: {e}")
        st.code("".join(traceback.format_exception(*sys.exc_info())), language="text")
