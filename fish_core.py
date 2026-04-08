import json
import math
import os
import platform
import sqlite3
import struct
import threading
import time
from collections import deque
from datetime import datetime

try:
    import serial
except Exception:
    serial = None
from werkzeug.security import generate_password_hash

try:
    from serial.tools import list_ports
except Exception:
    list_ports = None

try:
    import cv2
    import numpy as np
except Exception:
    cv2 = None
    np = None

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "fish_monitor.sqlite3")
PRESETS_FILE = os.path.join(BASE_DIR, "camera_presets.json")
MODEL_DIR = os.path.join(BASE_DIR, "models")
LOCAL_MY_FISH_MODEL = os.path.join(MODEL_DIR, "my_model.pt")
LOCAL_TEST_ANY_MODEL = "yolov8n.pt"
FISH_RULER_BASIS_LEGACY = "legacy_max_dim"
FISH_RULER_BASIS_FRAME_DIAGONAL = "frame_diagonal"

PORT = "COM6"
BAUD = 2000000
MAGIC = b"\xAA\x55"
MAX_FRAME = 200000
SER_TIMEOUT = 0.03
DEFAULT_ADMIN_USER = os.environ.get("FISH_APP_USER", "admin")
DEFAULT_ADMIN_PASS = os.environ.get("FISH_APP_PASS", "@admin123")

BRIGHTNESS_MIN, BRIGHTNESS_MAX = -2, 2
CONTRAST_MIN, CONTRAST_MAX = -2, 2
SATURATION_MIN, SATURATION_MAX = -2, 2
DENOISE_MIN, DENOISE_MAX = 0, 2

RES_OPTIONS = {"96x96": "1", "QQVGA": "2", "QVGA": "8"}
RES_DIMENSIONS = {"96x96": (96, 96), "QQVGA": (160, 120), "QVGA": (320, 240)}
QUALITY_OPTIONS = {"Q10": "3", "Q20": "4", "Q40": "5"}
SHARP_OPTIONS = {"Sharp": "6", "Soft": "7"}
SETTING_COMMANDS = {
    "brightness": {"up": "9", "down": "a", "min": -2, "max": 2, "default": 1},
    "contrast": {"up": "b", "down": "c", "min": -2, "max": 2, "default": 1},
    "saturation": {"up": "d", "down": "e", "min": -2, "max": 2, "default": 0},
    "denoise": {"up": "f", "down": "g", "min": 0, "max": 2, "default": 0},
}
AUTO_CALIBRATION_PROFILES = {
    "96x96": {
        "label": "96x96 Speed",
        "quality": "Q40",
        "sharpness": "Soft",
        "view_scale": 4,
        "fish_min_area": 70,
        "fish_threshold": 22,
        "fish_line_y_frac": 0.55,
        "target_brightness": 110,
        "preview_boost": False,
        "saturation": 0,
        "denoise": 0,
    },
    "QQVGA": {
        "label": "QQVGA Balanced",
        "quality": "Q20",
        "sharpness": "Sharp",
        "view_scale": 3,
        "fish_min_area": 180,
        "fish_threshold": 28,
        "fish_line_y_frac": 0.55,
        "target_brightness": 118,
        "preview_boost": False,
        "saturation": 0,
        "denoise": 0,
    },
    "QVGA": {
        "label": "QVGA Detail",
        "quality": "Q10",
        "sharpness": "Sharp",
        "view_scale": 2,
        "fish_min_area": 320,
        "fish_threshold": 36,
        "fish_line_y_frac": 0.55,
        "target_brightness": 125,
        "preview_boost": True,
        "saturation": 0,
        "denoise": 1,
    },
}
FISH_MODELS = {
    "generic": {
        "label": "Generic Fish",
        "detector": "motion",
        "track_match_px": 60,
        "track_max_lost": 10,
        "min_hits_to_count": 2,
        "line_margin_px": 4,
        "min_crossing_distance_px": 8,
        "count_dedupe_seconds": 0.35,
        "count_dedupe_distance_px": 18,
    },
    "my_model_fish": {
        "label": "My Fish Model",
        "detector": "yolo_local",
        "fallback_detector": "motion",
        "model_path": LOCAL_MY_FISH_MODEL,
        "confidence": 0.25,
        "imgsz": 320,
        "grayscale_input": True,
        "track_match_px": 72,
        "track_max_lost": 16,
        "min_hits_to_count": 2,
        "line_margin_px": 6,
        "min_crossing_distance_px": 10,
        "count_dedupe_seconds": 0.45,
        "count_dedupe_distance_px": 24,
    },
    "test_anything": {
        "label": "Test Anything",
        "detector": "yolo_local",
        "fallback_detector": "motion",
        "model_path": LOCAL_TEST_ANY_MODEL,
        "confidence": 0.35,
        "imgsz": 320,
        "grayscale_input": False,
        "class_agnostic": True,
        "track_match_px": 64,
        "track_max_lost": 12,
        "min_hits_to_count": 1,
        "line_margin_px": 5,
        "min_crossing_distance_px": 8,
        "count_dedupe_seconds": 0.30,
        "count_dedupe_distance_px": 16,
    },
}
DEFAULT_FISH_MODEL = "generic"
FISH_MODEL_ALIASES = {
    "generic": "generic",
    "default": "generic",
    "my fish": "my_model_fish",
    "my_model_fish": "my_model_fish",
    "my model fish": "my_model_fish",
    "custom fish": "my_model_fish",
    "test anything": "test_anything",
    "anything": "test_anything",
    "any object": "test_anything",
}
PERSISTED_KEYS = (
    "port",
    "baud",
    "auto_connect",
    "grayscale",
    "view_scale",
    "paused",
    "auto_lighting",
    "avg_brightness",
    "target_brightness",
    "brightness",
    "contrast",
    "saturation",
    "denoise",
    "resolution",
    "quality",
    "sharpness",
    "preview_boost",
    "fish_detect",
    "fish_min_area",
    "fish_blur",
    "fish_threshold",
    "fish_erode",
    "fish_dilate",
    "fish_line_y_frac",
    "fish_ruler_length_cm",
    "fish_ruler_span_px",
    "fish_ruler_span_norm",
    "fish_ruler_resolution",
    "fish_ruler_basis",
    "fish_model",
    "fish_small_max_cm",
    "fish_medium_max_cm",
    "fish_large_reference_cm",
    "arduino_port",
    "arduino_baud",
    "arduino_auto_connect",
)

state = {
    "serial_ok": False,
    "serial_running": False,
    "last_error": "",
    "rx_fps": 0.0,
    "view_fps": 0.0,
    "good_frames": 0,
    "bad_frames": 0,
    "dropped_frames": 0,
    "last_bytes": 0,
    "port": PORT,
    "baud": BAUD,
    "auto_connect": False,
    "grayscale": False,
    "view_scale": 3,
    "paused": False,
    "auto_lighting": False,
    "avg_brightness": 0.0,
    "target_brightness": 118.0,
    "brightness": 1,
    "contrast": 1,
    "saturation": 0,
    "denoise": 0,
    "resolution": "QQVGA",
    "quality": "Q20",
    "sharpness": "Sharp",
    "preview_boost": False,
    "fish_detect": False,
    "fish_min_area": 180,
    "fish_blur": 5,
    "fish_threshold": 28,
    "fish_erode": 0,
    "fish_dilate": 1,
    "fish_line_y_frac": 0.55,
    "fish_ruler_length_cm": 0.0,
    "fish_ruler_span_px": 0.0,
    "fish_ruler_span_norm": 0.0,
    "fish_ruler_resolution": "QQVGA",
    "fish_ruler_basis": FISH_RULER_BASIS_LEGACY,
    "fish_model": DEFAULT_FISH_MODEL,
    "fish_small_max_cm": 3.0,
    "fish_medium_max_cm": 6.0,
    "fish_large_reference_cm": 0.0,
    "fish_total_count": 0,
    "fish_live_objects": 0,
    "fish_peak_live_objects": 0,
    "fish_small_count": 0,
    "fish_medium_count": 0,
    "fish_large_count": 0,
    "counting_active": False,
    "counting_paused": False,
    "count_session_id": None,
    "count_started_at": "",
    "count_paused_at": "",
    "last_count_at": "",
    "servo_auto_move_on_detect": False,
    "servo1_open_angle": 10,
    "servo1_close_angle": 90,
    "servo1_open_ms": 500,
    "servo1_close_ms": 500,
    "servo2_open_angle": 90,
    "servo2_close_angle": 90,
    "servo2_open_ms": 500,
    "servo2_close_ms": 500,
    "servo3_open_angle": 170,
    "servo3_close_angle": 90,
    "servo3_open_ms": 500,
    "servo3_close_ms": 500,
    "arduino_port": "COM7",
    "arduino_baud": 115200,
    "arduino_auto_connect": False,
    "arduino_ok": False,
    "arduino_running": False,
}

raw_lock = threading.Lock()
raw_condition = threading.Condition(raw_lock)
latest_raw_jpg = None
latest_raw_seq = 0

out_lock = threading.Lock()
out_condition = threading.Condition(out_lock)
latest_out_jpg = None
latest_out_seq = 0

arduino_thread = None
arduino_stop = threading.Event()
arduino_conn = {"ser": None}
arduino_write_lock = threading.Lock()

serial_thread = None
process_thread = None
serial_stop = threading.Event()
serial_conn = {"ser": None}
serial_write_lock = threading.Lock()

state_lock = threading.Lock()
history_lock = threading.Lock()
history = {
    "t": deque(maxlen=120),
    "rx_fps": deque(maxlen=120),
    "view_fps": deque(maxlen=120),
    "bytes": deque(maxlen=120),
    "brightness": deque(maxlen=120),
    "count": deque(maxlen=120),
}

detector_lock = threading.Lock()
bg_subtractor = None
yolo_model = None
yolo_model_path = ""
tracks = {}
next_track_id = 1
recent_count_events = deque(maxlen=64)
last_auto_adjust_ts = 0.0
last_brightness_sample_ts = 0.0


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def get_resolution_dimensions(label=None):
    return RES_DIMENSIONS.get(label or state["resolution"], RES_DIMENSIONS["QQVGA"])


def normalize_ruler_basis(value):
    if str(value or "").strip().lower() == FISH_RULER_BASIS_FRAME_DIAGONAL:
        return FISH_RULER_BASIS_FRAME_DIAGONAL
    return FISH_RULER_BASIS_LEGACY


def get_reference_span_for_dimensions(width, height, basis=None):
    width = float(width)
    height = float(height)
    resolved_basis = normalize_ruler_basis(basis or state.get("fish_ruler_basis"))
    if resolved_basis == FISH_RULER_BASIS_FRAME_DIAGONAL:
        return float(math.hypot(width, height))
    return float(max(width, height))


def get_resolution_reference_span(label=None, basis=None):
    width, height = get_resolution_dimensions(label)
    return get_reference_span_for_dimensions(width, height, basis=basis)


def parse_fish_model(value):
    raw_value = str(value or "").strip().lower()
    if not raw_value:
        return None
    collapsed = " ".join(raw_value.replace("-", " ").replace("_", " ").split())
    return FISH_MODEL_ALIASES.get(collapsed)


def normalize_fish_model(value):
    return parse_fish_model(value) or DEFAULT_FISH_MODEL


def fish_model_label(value=None):
    model_value = state.get("fish_model") if value is None else value
    return FISH_MODELS[normalize_fish_model(model_value)]["label"]


def fish_model_detection_profile(value=None):
    model_value = normalize_fish_model(state.get("fish_model") if value is None else value)
    profile = dict(FISH_MODELS.get(model_value, FISH_MODELS[DEFAULT_FISH_MODEL]))
    profile["key"] = model_value
    requested_detector = profile.get("detector", "motion")
    profile["requested_detector"] = requested_detector
    profile["model_ready"] = True
    if requested_detector == "yolo_local":
        model_path = profile.get("model_path", "")
        if YOLO is None or not model_path:
            profile["detector"] = profile.get("fallback_detector", "motion")
            profile["model_ready"] = False
        elif not os.path.exists(model_path):
            # allow remote or auto-download YOLO names like yolov8n.pt
            basename = os.path.basename(model_path).lower()
            if basename.endswith(".pt") and os.path.dirname(model_path) == "":
                pass
            else:
                profile["detector"] = profile.get("fallback_detector", "motion")
                profile["model_ready"] = False
    return profile


def scale_profile_px(value, frame_shape):
    base_height = 120.0
    frame_height = float(frame_shape[0]) if frame_shape and len(frame_shape) >= 1 else base_height
    scaled = float(value) * max(0.5, frame_height / base_height)
    return max(1, int(round(scaled)))


def fish_size_calibration_ready():
    return (
        float(state.get("fish_ruler_length_cm", 0.0)) > 0
        and float(state.get("fish_ruler_span_norm", 0.0)) > 0
        and float(state.get("fish_small_max_cm", 0.0)) > 0
        and float(state.get("fish_medium_max_cm", 0.0)) > float(state.get("fish_small_max_cm", 0.0))
    )


def get_effective_ruler_span_px(label=None):
    if not fish_size_calibration_ready():
        return 0.0
    return float(state["fish_ruler_span_norm"]) * get_resolution_reference_span(
        label,
        basis=state.get("fish_ruler_basis"),
    )


def estimate_fish_length_cm(pixel_length, label=None):
    effective_ruler_span = get_effective_ruler_span_px(label)
    if effective_ruler_span <= 0:
        return 0.0
    return (float(pixel_length) / effective_ruler_span) * float(state["fish_ruler_length_cm"])


def estimate_fish_length_cm_for_frame(pixel_length, frame_shape):
    if not fish_size_calibration_ready():
        return 0.0
    if not frame_shape or len(frame_shape) < 2:
        return estimate_fish_length_cm(pixel_length, state["resolution"])
    frame_span = get_reference_span_for_dimensions(
        int(frame_shape[1]),
        int(frame_shape[0]),
        basis=state.get("fish_ruler_basis"),
    )
    effective_ruler_span = float(state["fish_ruler_span_norm"]) * frame_span
    if effective_ruler_span <= 0:
        return 0.0
    return (float(pixel_length) / effective_ruler_span) * float(state["fish_ruler_length_cm"])


def classify_fish_size(length_cm):
    if length_cm <= 0:
        return "", (34, 211, 153)
    if length_cm <= float(state["fish_small_max_cm"]):
        return "Small", (34, 197, 94)
    if length_cm <= float(state["fish_medium_max_cm"]):
        return "Medium", (245, 158, 11)
    return "Large", (239, 68, 68)


def fish_size_summary_text():
    if not fish_size_calibration_ready():
        return "Calibration not saved"
    summary = (
        f"Small <= {float(state['fish_small_max_cm']):.1f} cm | "
        f"Medium <= {float(state['fish_medium_max_cm']):.1f} cm | "
        f"Large > {float(state['fish_medium_max_cm']):.1f} cm"
    )
    large_reference_cm = float(state.get("fish_large_reference_cm", 0.0))
    if large_reference_cm > float(state["fish_medium_max_cm"]):
        summary += f" | Large sample {large_reference_cm:.1f} cm"
    return summary


def parse_timestamp(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def format_duration(started_at, ended_at):
    start_dt = parse_timestamp(started_at)
    end_dt = parse_timestamp(ended_at) or datetime.now()
    if not start_dt:
        return "-"
    delta = max(0, int((end_dt - start_dt).total_seconds()))
    hours, remainder = divmod(delta, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m {seconds}s"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def db_connect():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def save_json_setting(key, payload):
    stamp = now_text()
    with db_connect() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, json.dumps(payload), stamp),
        )


def load_json_setting(key, default=None):
    with db_connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return default


def persist_runtime_settings():
    save_json_setting("runtime_state", {key: state[key] for key in PERSISTED_KEYS})


def load_runtime_settings():
    saved = load_json_setting("runtime_state", {})
    if not isinstance(saved, dict):
        return
    for key in PERSISTED_KEYS:
        if key in saved:
            state[key] = saved[key]
    state["fish_ruler_basis"] = normalize_ruler_basis(state.get("fish_ruler_basis"))
    state["fish_model"] = normalize_fish_model(state.get("fish_model"))


def ensure_table_column(conn, table_name, column_name, column_sql):
    columns = {
        row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_sql}")


def wait_for_serial_stop(timeout=2.5):
    deadline = time.time() + max(0.0, float(timeout))
    thread = serial_thread
    if thread and thread.is_alive():
        thread.join(max(0.0, deadline - time.time()))
    while state["serial_running"] and time.time() < deadline:
        time.sleep(0.05)
    return not state["serial_running"]


def reconnect_serial(port=None, baud=None):
    if state["serial_running"]:
        stop_serial(wait=True)
        if not wait_for_serial_stop():
            return False, "serial did not stop cleanly"
    return start_serial(port or state["port"], baud or state["baud"])


def save_connection_settings(port=None, baud=None, auto_connect=None, connect_now=False):
    previous_port = str(state["port"])
    previous_baud = int(state["baud"])

    port_value = str(port if port is not None else state["port"]).strip()
    if not port_value:
        return False, "port is required"

    try:
        baud_value = max(1, int(baud if baud is not None else state["baud"]))
    except (TypeError, ValueError):
        return False, "invalid baud rate"

    if auto_connect is None:
        auto_connect_value = bool(state.get("auto_connect", False))
    else:
        auto_connect_value = bool(auto_connect)

    state["port"] = port_value
    state["baud"] = baud_value
    state["auto_connect"] = auto_connect_value
    persist_runtime_settings()

    connection_changed = previous_port != port_value or previous_baud != baud_value
    if not connect_now:
        return True, "connection settings saved"

    if state["serial_running"]:
        if not connection_changed:
            return True, "settings saved and serial already connected"
        ok, message = reconnect_serial(port_value, baud_value)
        if ok:
            return True, "settings saved and serial reconnected"
        return False, f"connection settings saved, but {message}"

    ok, message = start_serial(port_value, baud_value)
    if ok:
        return True, "settings saved and serial starting"
    return False, f"connection settings saved, but {message}"


def set_fish_model(value, persist=True):
    resolved = parse_fish_model(value)
    if not resolved:
        return False, "invalid fish model"
    state["fish_model"] = resolved
    if persist:
        persist_runtime_settings()
    if state["count_session_id"]:
        update_session_snapshot(
            status=current_count_status().lower(),
            ended_at=state["count_paused_at"] or None,
        )
    return True, "fish model updated"


def restore_auto_connection():
    messages = []
    if state.get("auto_connect"):
        if not state["serial_running"]:
            _, msg = start_serial(state["port"], state["baud"])
            messages.append(f"Cam: {msg}")
    if state.get("arduino_auto_connect"):
        if not state["arduino_running"]:
            _, msg = start_arduino(state["arduino_port"], state["arduino_baud"])
            messages.append(f"Arduino: {msg}")
    return True, " | ".join(messages) if messages else "auto-connect disabled"


def save_fish_size_calibration(
    ruler_length_cm,
    ruler_span_px,
    small_max_cm,
    medium_max_cm,
    large_reference_cm=None,
):
    try:
        ruler_length_cm = float(ruler_length_cm)
        ruler_span_px = float(ruler_span_px)
        small_max_cm = float(small_max_cm)
        medium_max_cm = float(medium_max_cm)
        large_reference_cm = 0.0 if large_reference_cm in (None, "") else float(large_reference_cm)
    except (TypeError, ValueError):
        return False, "invalid fish size calibration values"

    if ruler_length_cm <= 0:
        return False, "ruler length must be greater than zero"
    if ruler_span_px <= 0:
        return False, "ruler pixel span must be greater than zero"
    if small_max_cm <= 0:
        return False, "small fish size must be greater than zero"
    if medium_max_cm <= small_max_cm:
        return False, "medium fish size must be larger than small fish size"
    if large_reference_cm < 0:
        return False, "large fish reference cannot be negative"
    if large_reference_cm and large_reference_cm <= medium_max_cm:
        return False, "large fish reference must be larger than medium fish size"

    resolution_label = state["resolution"]
    ruler_basis = FISH_RULER_BASIS_FRAME_DIAGONAL
    reference_span = get_resolution_reference_span(resolution_label, basis=ruler_basis)
    if reference_span <= 0:
        return False, "invalid resolution reference"

    state["fish_ruler_length_cm"] = round(ruler_length_cm, 3)
    state["fish_ruler_span_px"] = round(ruler_span_px, 3)
    state["fish_ruler_span_norm"] = round(ruler_span_px / reference_span, 6)
    state["fish_ruler_resolution"] = resolution_label
    state["fish_ruler_basis"] = ruler_basis
    state["fish_small_max_cm"] = round(small_max_cm, 3)
    state["fish_medium_max_cm"] = round(medium_max_cm, 3)
    state["fish_large_reference_cm"] = round(large_reference_cm, 3)
    persist_runtime_settings()
    return True, "fish size calibration saved"


def camera_preset_payload():
    return {
        "brightness": state["brightness"],
        "contrast": state["contrast"],
        "saturation": state["saturation"],
        "denoise": state["denoise"],
        "grayscale": state["grayscale"],
        "view_scale": state["view_scale"],
        "target_brightness": state["target_brightness"],
        "auto_lighting": state["auto_lighting"],
        "resolution": state["resolution"],
        "quality": state["quality"],
        "sharpness": state["sharpness"],
        "preview_boost": state["preview_boost"],
        "fish_detect": state["fish_detect"],
        "fish_min_area": state["fish_min_area"],
        "fish_threshold": state["fish_threshold"],
        "fish_line_y_frac": state["fish_line_y_frac"],
        "fish_ruler_length_cm": state["fish_ruler_length_cm"],
        "fish_ruler_span_px": state["fish_ruler_span_px"],
        "fish_ruler_span_norm": state["fish_ruler_span_norm"],
        "fish_ruler_resolution": state["fish_ruler_resolution"],
        "fish_ruler_basis": state["fish_ruler_basis"],
        "fish_model": state["fish_model"],
        "fish_small_max_cm": state["fish_small_max_cm"],
        "fish_medium_max_cm": state["fish_medium_max_cm"],
        "fish_large_reference_cm": state["fish_large_reference_cm"],
    }


def save_preset_record(name, payload):
    stamp = now_text()
    with db_connect() as conn:
        conn.execute(
            """
            INSERT INTO camera_presets (name, payload, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                payload = excluded.payload,
                updated_at = excluded.updated_at
            """,
            (name, json.dumps(payload), stamp, stamp),
        )


def load_presets():
    presets = {}
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT name, payload FROM camera_presets ORDER BY name COLLATE NOCASE"
        ).fetchall()
    for row in rows:
        try:
            presets[row["name"]] = json.loads(row["payload"])
        except Exception:
            continue
    return presets


def delete_preset_record(name):
    with db_connect() as conn:
        conn.execute("DELETE FROM camera_presets WHERE name = ?", (name,))


def delete_fish_session(session_id):
    try:
        session_id = int(session_id)
    except (TypeError, ValueError):
        return False, "invalid session id"
    if session_id <= 0:
        return False, "invalid session id"

    if int(state.get("count_session_id") or 0) == session_id:
        return False, "cannot delete the current count session"

    with db_connect() as conn:
        conn.execute("DELETE FROM fish_events WHERE session_id = ?", (session_id,))
        cursor = conn.execute("DELETE FROM fish_sessions WHERE id = ?", (session_id,))
    if cursor.rowcount <= 0:
        return False, "session not found"
    return True, "history row deleted"


def migrate_legacy_presets():
    if not os.path.exists(PRESETS_FILE):
        return
    with db_connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM camera_presets").fetchone()[0]
    if count > 0:
        return
    try:
        with open(PRESETS_FILE, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except Exception:
        return
    if not isinstance(payload, dict):
        return
    for name, preset in payload.items():
        if isinstance(preset, dict):
            save_preset_record(str(name), preset)


def init_db():
    with db_connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                inactive_at TEXT
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS camera_presets (
                name TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS fish_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                ended_at TEXT,
                status TEXT NOT NULL,
                total_count INTEGER NOT NULL DEFAULT 0,
                peak_live_objects INTEGER NOT NULL DEFAULT 0,
                small_count INTEGER NOT NULL DEFAULT 0,
                medium_count INTEGER NOT NULL DEFAULT 0,
                large_count INTEGER NOT NULL DEFAULT 0,
                resolution TEXT NOT NULL,
                quality TEXT NOT NULL,
                fish_model TEXT NOT NULL DEFAULT 'generic',
                frame_bytes INTEGER NOT NULL DEFAULT 0,
                avg_brightness REAL NOT NULL DEFAULT 0,
                detection_enabled INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS fish_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                count_value INTEGER NOT NULL DEFAULT 0,
                live_objects INTEGER NOT NULL DEFAULT 0,
                frame_bytes INTEGER NOT NULL DEFAULT 0,
                avg_brightness REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES fish_sessions(id)
            );

            CREATE INDEX IF NOT EXISTS idx_fish_sessions_updated_at
                ON fish_sessions(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_fish_events_session
                ON fish_events(session_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS pos_sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                items_json TEXT NOT NULL,
                unit_type TEXT NOT NULL,
                size TEXT,
                quantity REAL NOT NULL,
                unit_price REAL NOT NULL,
                total_amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'PHP',
                payment_mode TEXT NOT NULL DEFAULT 'cash'
            );
            CREATE INDEX IF NOT EXISTS idx_pos_sales_created_at
                ON pos_sales(created_at DESC);
            """
        )
        ensure_table_column(
            conn,
            "fish_sessions",
            "fish_model",
            "fish_model TEXT NOT NULL DEFAULT 'generic'",
        )
        ensure_table_column(
            conn,
            "fish_sessions",
            "small_count",
            "small_count INTEGER NOT NULL DEFAULT 0",
        )
        ensure_table_column(
            conn,
            "fish_sessions",
            "medium_count",
            "medium_count INTEGER NOT NULL DEFAULT 0",
        )
        ensure_table_column(
            conn,
            "fish_sessions",
            "large_count",
            "large_count INTEGER NOT NULL DEFAULT 0",
        )
        ensure_table_column(
            conn,
            "pos_sales",
            "payment_mode",
            "payment_mode TEXT NOT NULL DEFAULT 'cash'",
        )
        ensure_table_column(
            conn,
            "users",
            "inactive_at",
            "inactive_at TEXT",
        )
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, created_at)
                VALUES (?, ?, ?)
                """,
                (DEFAULT_ADMIN_USER, generate_password_hash(DEFAULT_ADMIN_PASS), now_text()),
            )
        test_user_count = conn.execute("SELECT COUNT(*) FROM users WHERE username = 'test'").fetchone()[0]
        if test_user_count == 0:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, created_at, inactive_at)
                VALUES (?, ?, ?, ?)
                """,
                ("test", generate_password_hash("test"), now_text(), "2026-04-08 17:00:00"),
            )
    migrate_legacy_presets()
    load_runtime_settings()


def current_count_status():
    if state["counting_active"] and not state["counting_paused"]:
        return "Running"
    if state["counting_paused"] and state["count_session_id"]:
        return "Paused"
    return "Idle"


def fetch_dashboard_totals():
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    with db_connect() as conn:
        today_total = conn.execute(
            "SELECT COALESCE(SUM(total_count), 0) FROM fish_sessions WHERE started_at LIKE ?",
            (f"{today_prefix}%",),
        ).fetchone()[0]
        all_time_total = conn.execute(
            "SELECT COALESCE(SUM(total_count), 0) FROM fish_sessions"
        ).fetchone()[0]
        history_rows = conn.execute("SELECT COUNT(*) FROM fish_sessions").fetchone()[0]
    return int(today_total or 0), int(all_time_total or 0), int(history_rows or 0)


def serialize_state():
    today_total, all_time_total, history_rows = fetch_dashboard_totals()
    detection_profile = fish_model_detection_profile()
    return {
        **state,
        "avg_brightness": round(float(state["avg_brightness"]), 1),
        "rx_fps": round(float(state["rx_fps"]), 2),
        "view_fps": round(float(state["view_fps"]), 2),
        "count_status": current_count_status(),
        "today_total": today_total,
        "all_time_total": all_time_total,
        "history_rows": history_rows,
        "presets_count": len(load_presets()),
        "fish_ruler_length_cm": round(float(state["fish_ruler_length_cm"]), 2),
        "fish_ruler_span_px": round(float(state["fish_ruler_span_px"]), 2),
        "fish_ruler_basis": state["fish_ruler_basis"],
        "fish_model": normalize_fish_model(state.get("fish_model")),
        "fish_model_label": fish_model_label(state.get("fish_model")),
        "fish_detector_backend": detection_profile.get("detector", "motion"),
        "fish_model_ready": bool(detection_profile.get("model_ready", True)),
        "fish_small_count": int(state["fish_small_count"]),
        "fish_medium_count": int(state["fish_medium_count"]),
        "fish_large_count": int(state["fish_large_count"]),
        "fish_small_max_cm": round(float(state["fish_small_max_cm"]), 2),
        "fish_medium_max_cm": round(float(state["fish_medium_max_cm"]), 2),
        "fish_large_reference_cm": round(float(state["fish_large_reference_cm"]), 2),
        "fish_size_calibrated": fish_size_calibration_ready(),
        "fish_size_summary": fish_size_summary_text(),
        "servo_auto_move_on_detect": bool(state.get("servo_auto_move_on_detect", False)),
        "servo1_open_angle": int(state.get("servo1_open_angle", 10)),
        "servo1_close_angle": int(state.get("servo1_close_angle", 90)),
        "servo1_open_ms": int(state.get("servo1_open_ms", 500)),
        "servo1_close_ms": int(state.get("servo1_close_ms", 500)),
        "servo2_open_angle": int(state.get("servo2_open_angle", 90)),
        "servo2_close_angle": int(state.get("servo2_close_angle", 90)),
        "servo2_open_ms": int(state.get("servo2_open_ms", 500)),
        "servo2_close_ms": int(state.get("servo2_close_ms", 500)),
        "servo3_open_angle": int(state.get("servo3_open_angle", 170)),
        "servo3_close_angle": int(state.get("servo3_close_angle", 90)),
        "servo3_open_ms": int(state.get("servo3_open_ms", 500)),
        "servo3_close_ms": int(state.get("servo3_close_ms", 500)),
        "arduino_port": state["arduino_port"],
        "arduino_baud": state["arduino_baud"],
        "arduino_auto_connect": state.get("arduino_auto_connect", False),
        "arduino_ok": state["arduino_ok"],
        "arduino_running": state["arduino_running"],
        "opencv_available": cv2 is not None and np is not None,
        "db_file": DB_FILE,
    }


def push_history():
    now_stamp = time.strftime("%H:%M:%S")
    with history_lock:
        history["t"].append(now_stamp)
        history["rx_fps"].append(round(state["rx_fps"], 2))
        history["view_fps"].append(round(state["view_fps"], 2))
        history["bytes"].append(int(state["last_bytes"]))
        history["brightness"].append(round(state["avg_brightness"], 2))
        history["count"].append(int(state["fish_total_count"]))


def looks_like_jpeg(data):
    return len(data) >= 4 and data[:2] == b"\xFF\xD8" and data[-2:] == b"\xFF\xD9"


def send_serial_command(cmd):
    try:
        ser = serial_conn["ser"]
        if ser is None or not ser.is_open:
            return False, "serial not connected"
        with serial_write_lock:
            if not str(cmd).endswith("\n"):
                cmd = str(cmd) + "\n"
            ser.write(cmd.encode("ascii"))
        return True, f"sent {cmd.strip()}"
    except Exception as exc:
        state["last_error"] = str(exc)
        return False, str(exc)

def send_arduino_command(cmd):
    try:
        ser = arduino_conn["ser"]
        if ser is None or not ser.is_open:
            return False, "arduino not connected"
        with arduino_write_lock:
            if not str(cmd).endswith("\n"):
                cmd = str(cmd) + "\n"
            ser.write(cmd.encode("ascii"))
        return True, f"sent {cmd.strip()} to arduino"
    except Exception as exc:
        state["last_error"] = str(exc)
        return False, str(exc)


def servo_angle_for_size(size_label):
    size_map = {
        "Small": int(state.get("servo_auto_small_angle", 10)),
        "Medium": int(state.get("servo_auto_medium_angle", 90)),
        "Large": int(state.get("servo_auto_large_angle", 170)),
    }
    return size_map.get(size_label)


def send_servo_for_size(size_label):
    if not state.get("servo_auto_move_on_detect"):
        return False, "auto servo movement disabled"
    servo_map = {
        "Small": "SERVO1",
        "Medium": "SERVO2",
        "Large": "SERVO3",
    }
    command = servo_map.get(size_label)
    if command is None:
        return False, "unknown size label"
    return send_arduino_command(command)


def send_repeated(cmd, count, delay=0.01):
    count = max(0, int(count))
    for _ in range(count):
        ok, _ = send_serial_command(cmd)
        if not ok:
            break
        time.sleep(delay)


def apply_relative_setting(name, target, current_value=None, persist=True, update_state=True):
    meta = SETTING_COMMANDS[name]
    target = clamp(int(target), meta["min"], meta["max"])
    current = int(state[name] if current_value is None else current_value)
    diff = target - current
    if diff > 0:
        send_repeated(meta["up"], diff)
    elif diff < 0:
        send_repeated(meta["down"], -diff)
    if update_state:
        state[name] = target
    if persist:
        persist_runtime_settings()
    return target


def apply_resolution(label, persist=True):
    if label not in RES_OPTIONS:
        return False, "invalid resolution"
    if state["serial_ok"]:
        ok, msg = send_serial_command(RES_OPTIONS[label])
        if not ok:
            return False, msg
    state["resolution"] = label
    reset_detector()
    if persist:
        persist_runtime_settings()
    return True, "resolution updated"


def apply_quality(label, persist=True):
    if label not in QUALITY_OPTIONS:
        return False, "invalid quality"
    if state["serial_ok"]:
        ok, msg = send_serial_command(QUALITY_OPTIONS[label])
        if not ok:
            return False, msg
    state["quality"] = label
    if persist:
        persist_runtime_settings()
    return True, "quality updated"


def apply_sharpness(label, persist=True):
    if label not in SHARP_OPTIONS:
        return False, "invalid sharpness"
    if state["serial_ok"]:
        ok, msg = send_serial_command(SHARP_OPTIONS[label])
        if not ok:
            return False, msg
    state["sharpness"] = label
    if persist:
        persist_runtime_settings()
    return True, "sharpness updated"


def sync_camera_from_state():
    if not state["serial_ok"]:
        return False, "serial not connected"
    ok, msg = send_serial_command("R")
    if not ok:
        return False, msg
    time.sleep(0.05)
    send_serial_command(RES_OPTIONS.get(state["resolution"], RES_OPTIONS["QQVGA"]))
    send_serial_command(QUALITY_OPTIONS.get(state["quality"], QUALITY_OPTIONS["Q20"]))
    send_serial_command(SHARP_OPTIONS.get(state["sharpness"], SHARP_OPTIONS["Sharp"]))
    apply_relative_setting("brightness", state["brightness"], current_value=1, persist=False, update_state=False)
    apply_relative_setting("contrast", state["contrast"], current_value=1, persist=False, update_state=False)
    apply_relative_setting("saturation", state["saturation"], current_value=0, persist=False, update_state=False)
    apply_relative_setting("denoise", state["denoise"], current_value=0, persist=False, update_state=False)
    return True, "camera synced"


def get_latest_analysis_frame():
    with raw_lock:
        if latest_raw_jpg is not None:
            return latest_raw_jpg
    with out_lock:
        return latest_out_jpg


def estimate_current_brightness():
    if cv2 is None or np is None:
        return float(state["avg_brightness"])
    payload = get_latest_analysis_frame()
    if not payload:
        return float(state["avg_brightness"])
    arr = np.frombuffer(payload, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        return float(state["avg_brightness"])
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean())
    state["avg_brightness"] = brightness
    return brightness


def auto_calibrate_settings():
    profile = AUTO_CALIBRATION_PROFILES.get(
        state["resolution"], AUTO_CALIBRATION_PROFILES["QQVGA"]
    )
    sample = estimate_current_brightness()

    brightness_target = state["brightness"]
    contrast_target = state["contrast"]
    if sample < profile["target_brightness"] - 25:
        brightness_target = min(BRIGHTNESS_MAX, state["brightness"] + 1)
        contrast_target = min(CONTRAST_MAX, state["contrast"] + 1)
    elif sample > profile["target_brightness"] + 25:
        brightness_target = max(BRIGHTNESS_MIN, state["brightness"] - 1)
        contrast_target = max(CONTRAST_MIN, state["contrast"] - 1)

    state["quality"] = profile["quality"]
    state["sharpness"] = profile["sharpness"]
    state["view_scale"] = profile["view_scale"]
    state["target_brightness"] = profile["target_brightness"]
    state["preview_boost"] = profile["preview_boost"]
    state["auto_lighting"] = True
    state["fish_min_area"] = profile["fish_min_area"]
    state["fish_threshold"] = profile["fish_threshold"]
    state["fish_line_y_frac"] = profile["fish_line_y_frac"]
    state["saturation"] = profile["saturation"]
    state["denoise"] = profile["denoise"]
    state["brightness"] = brightness_target
    state["contrast"] = contrast_target

    reset_detector()
    persist_runtime_settings()
    if state["serial_ok"]:
        sync_camera_from_state()
    return {
        "profile": profile["label"],
        "brightness_sample": round(sample, 1),
    }


def ensure_motion_detector():
    global bg_subtractor
    if bg_subtractor is None and cv2 is not None:
        bg_subtractor = cv2.createBackgroundSubtractorMOG2(
            history=120,
            varThreshold=max(5, state["fish_threshold"]),
            detectShadows=False,
        )


def ensure_yolo_model(model_path):
    global yolo_model, yolo_model_path
    if YOLO is None or not model_path or not os.path.exists(model_path):
        return None
    with detector_lock:
        if yolo_model is None or yolo_model_path != model_path:
            yolo_model = YOLO(model_path)
            yolo_model_path = model_path
    return yolo_model


def reset_detector():
    global bg_subtractor, tracks, next_track_id
    with detector_lock:
        bg_subtractor = None
        tracks = {}
        next_track_id = 1
        recent_count_events.clear()
    state["fish_live_objects"] = 0


def distance(p1, p2):
    return ((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2) ** 0.5


def classify_line_side(y_value, line_y, margin_px):
    if y_value < line_y - margin_px:
        return "above"
    if y_value > line_y + margin_px:
        return "below"
    return "near"


def build_detection(x, y, box_w, box_h, confidence=0.0, length_px=None):
    box_w = max(1, int(box_w))
    box_h = max(1, int(box_h))
    x = max(0, int(x))
    y = max(0, int(y))
    return {
        "bbox": (x, y, box_w, box_h),
        "centroid": (x + box_w // 2, y + box_h // 2),
        "confidence": float(confidence),
        "length_px": float(length_px if length_px is not None else max(box_w, box_h)),
    }


def apply_detection_size_label(detection, frame_shape):
    x, y, box_w, box_h = detection["bbox"]
    box_color = (34, 211, 153)
    caption = ""
    caption_short = ""
    size_label = ""
    if fish_size_calibration_ready():
        estimated_length_cm = estimate_fish_length_cm_for_frame(
            float(detection.get("length_px", max(box_w, box_h))),
            frame_shape[:2],
        )
        size_label, box_color = classify_fish_size(estimated_length_cm)
        if size_label:
            caption = f"{size_label} {estimated_length_cm:.1f} cm"
            caption_short = f"{size_label[0]} {estimated_length_cm:.1f}cm"
    detection["box_color"] = box_color
    detection["caption"] = caption
    detection["caption_short"] = caption_short
    detection["size_label"] = size_label if caption else ""
    return detection


def detect_fish_motion(frame, gray, profile):
    ensure_motion_detector()
    blur_k = max(1, int(state["fish_blur"]))
    if blur_k % 2 == 0:
        blur_k += 1
    proc = cv2.GaussianBlur(gray, (blur_k, blur_k), 0) if blur_k > 1 else gray

    fg = bg_subtractor.apply(proc)
    _, fg = cv2.threshold(
        fg, int(state["fish_threshold"]), 255, cv2.THRESH_BINARY
    )
    if int(state["fish_erode"]) > 0:
        fg = cv2.erode(fg, None, iterations=int(state["fish_erode"]))
    if int(state["fish_dilate"]) > 0:
        fg = cv2.dilate(fg, None, iterations=int(state["fish_dilate"]))

    contours, _ = cv2.findContours(
        fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    detections = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < int(state["fish_min_area"]):
            continue
        x, y, box_w, box_h = cv2.boundingRect(contour)
        rect = cv2.minAreaRect(contour)
        contour_length_px = max(rect[1]) if rect and rect[1] else max(box_w, box_h)
        detections.append(build_detection(x, y, box_w, box_h, length_px=contour_length_px))
    return detections


def detect_fish_yolo(frame, gray, profile):
    model = ensure_yolo_model(profile.get("model_path", ""))
    if model is None:
        return []

    infer_frame = frame
    if profile.get("grayscale_input") and cv2 is not None:
        infer_frame = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    results = model.predict(
        infer_frame,
        conf=float(profile.get("confidence", 0.25)),
        imgsz=int(profile.get("imgsz", 192)),
        verbose=False,
        device="cpu",
    )
    detections = []
    if not results:
        return detections

    boxes = getattr(results[0], "boxes", None)
    if boxes is None:
        return detections

    frame_h, frame_w = frame.shape[:2]
    for box in boxes:
        cls_id = int(box.cls[0]) if box.cls is not None else 0
        if not profile.get("class_agnostic") and cls_id != 0:
            continue
        x1, y1, x2, y2 = [int(round(value)) for value in box.xyxy[0].tolist()]
        x1 = clamp(x1, 0, frame_w - 1)
        y1 = clamp(y1, 0, frame_h - 1)
        x2 = clamp(x2, x1 + 1, frame_w)
        y2 = clamp(y2, y1 + 1, frame_h)
        box_w = max(1, x2 - x1)
        box_h = max(1, y2 - y1)
        if box_w * box_h < int(state["fish_min_area"]):
            continue
        confidence = float(box.conf[0]) if box.conf is not None else 0.0
        detections.append(build_detection(x1, y1, box_w, box_h, confidence=confidence))
    return detections


def detect_fish_objects(frame, gray):
    profile = fish_model_detection_profile()
    detector_name = profile.get("detector", "motion")
    if detector_name == "yolo_local":
        try:
            detections = detect_fish_yolo(frame, gray, profile)
            return detections, profile
        except Exception as exc:
            profile = dict(profile)
            profile["detector"] = profile.get("fallback_detector", "motion")
            profile["model_ready"] = False
            state["last_error"] = f"model inference failed: {exc}"
    return detect_fish_motion(frame, gray, profile), profile


def get_overlay_style(frame_shape):
    frame_h = int(frame_shape[0]) if frame_shape and len(frame_shape) >= 1 else 120
    frame_w = int(frame_shape[1]) if frame_shape and len(frame_shape) >= 2 else 160
    min_dim = max(1, min(frame_w, frame_h))
    base_scale = max(0.24, min(0.48, min_dim / 260.0))
    caption_scale = max(0.22, min(0.40, min_dim / 320.0))
    return {
        "margin": max(4, int(round(min_dim * 0.04))),
        "line_gap": max(2, int(round(min_dim * 0.02))),
        "font_scale": base_scale,
        "caption_scale": caption_scale,
        "thickness": 1 if min_dim < 220 else 2,
        "min_scale": 0.20,
    }


def fit_text_scale(text, max_width, base_scale, thickness, min_scale=0.20):
    max_width = max(10, int(max_width))
    scale = float(base_scale)
    while scale > min_scale:
        (text_w, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
        if text_w <= max_width:
            return scale
        scale = round(scale - 0.02, 3)
    return float(min_scale)


def trim_text_to_width(text, max_width, scale, thickness):
    if not text:
        return text
    candidate = text
    while len(candidate) > 4:
        (text_w, _), _ = cv2.getTextSize(candidate, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
        if text_w <= max_width:
            return candidate
        candidate = candidate[:-4].rstrip() + "..."
    return candidate


def prepare_text_variant(candidates, max_width, base_scale, thickness, min_scale=0.20):
    for candidate in candidates:
        if not candidate:
            continue
        scale = fit_text_scale(candidate, max_width, base_scale, thickness, min_scale=min_scale)
        fitted = trim_text_to_width(candidate, max_width, scale, thickness)
        (text_w, text_h), baseline = cv2.getTextSize(
            fitted, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness
        )
        if text_w <= max_width:
            return fitted, scale, text_w, text_h, baseline
    return "", float(min_scale), 0, 0, 0


def draw_overlay_text_block(frame, text_rows, color=(255, 255, 255)):
    if cv2 is None:
        return
    style = get_overlay_style(frame.shape[:2])
    frame_h, frame_w = frame.shape[:2]
    margin = style["margin"]
    thickness = style["thickness"]
    y_cursor = margin
    max_width = max(20, frame_w - (margin * 2))

    for candidates in text_rows:
        text, scale, text_w, text_h, baseline = prepare_text_variant(
            candidates,
            max_width=max_width,
            base_scale=style["font_scale"],
            thickness=thickness,
            min_scale=style["min_scale"],
        )
        if not text:
            continue
        top = max(0, y_cursor)
        bottom = min(frame_h - 1, y_cursor + text_h + baseline + 4)
        right = min(frame_w - 1, margin + text_w + 6)
        cv2.rectangle(frame, (0, top), (right, bottom), (0, 0, 0), -1)
        cv2.putText(
            frame,
            text,
            (margin, y_cursor + text_h),
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            color,
            thickness,
            cv2.LINE_AA,
        )
        y_cursor = bottom + style["line_gap"]


def annotate_detections(frame, detections):
    if cv2 is None:
        return
    style = get_overlay_style(frame.shape[:2])
    frame_h, frame_w = frame.shape[:2]
    for detection in detections:
        x, y, box_w, box_h = detection["bbox"]
        box_color = detection.get("box_color", (34, 211, 153))
        cv2.rectangle(frame, (x, y), (x + box_w, y + box_h), box_color, 1)
        text, scale, text_w, text_h, baseline = prepare_text_variant(
            [detection.get("caption", ""), detection.get("caption_short", "")],
            max_width=max(18, min(frame_w - x - style["margin"], max(box_w, 32))),
            base_scale=style["caption_scale"],
            thickness=1,
            min_scale=style["min_scale"],
        )
        if text:
            text_bottom = y - 4
            if text_bottom - text_h - baseline - 4 < 0:
                text_bottom = min(frame_h - 2, y + box_h + text_h + baseline + 4)
            text_top = max(0, text_bottom - text_h - baseline - 4)
            text_right = min(frame_w - 1, x + text_w + 4)
            cv2.rectangle(frame, (x, text_top), (text_right, text_bottom), (0, 0, 0), -1)
            cv2.putText(
                frame,
                text,
                (x + 2, text_bottom - baseline - 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                box_color,
                1,
                cv2.LINE_AA,
            )


def prune_recent_count_events(max_age_seconds):
    cutoff = time.time() - float(max_age_seconds)
    while recent_count_events and recent_count_events[0]["ts"] < cutoff:
        recent_count_events.popleft()


def is_duplicate_count(centroid, profile, frame_shape):
    prune_recent_count_events(profile.get("count_dedupe_seconds", 0.35))
    max_distance = scale_profile_px(profile.get("count_dedupe_distance_px", 18), frame_shape)
    for event in recent_count_events:
        if distance(event["centroid"], centroid) <= max_distance:
            return True
    return False


def remember_count_event(centroid):
    recent_count_events.append({"ts": time.time(), "centroid": centroid})


def increment_size_counter(size_label):
    size_key_map = {
        "Small": "fish_small_count",
        "Medium": "fish_medium_count",
        "Large": "fish_large_count",
    }
    target_key = size_key_map.get(size_label)
    if target_key:
        with state_lock:
            state[target_key] = int(state.get(target_key, 0)) + 1


def update_tracks(detections, line_y, frame_shape, profile):
    global tracks, next_track_id

    used = set()
    match_distance_px = scale_profile_px(profile.get("track_match_px", 60), frame_shape)
    line_margin_px = scale_profile_px(profile.get("line_margin_px", 4), frame_shape)
    min_crossing_distance_px = scale_profile_px(
        profile.get("min_crossing_distance_px", 8), frame_shape
    )
    min_hits_to_count = max(1, int(profile.get("min_hits_to_count", 2)))
    track_max_lost = max(1, int(profile.get("track_max_lost", 10)))

    for track_id in list(tracks.keys()):
        best_idx = -1
        best_distance = 1e9
        track = tracks[track_id]

        for idx, detection in enumerate(detections):
            if idx in used:
                continue
            detection_distance = distance(track["centroid"], detection["centroid"])
            dynamic_limit = max(
                match_distance_px,
                int(max(track["bbox"][2], track["bbox"][3], detection["bbox"][2], detection["bbox"][3]) * 0.75),
            )
            if detection_distance <= dynamic_limit and detection_distance < best_distance:
                best_distance = detection_distance
                best_idx = idx

        if best_idx >= 0:
            detection = detections[best_idx]
            new_y = detection["centroid"][1]
            new_side = classify_line_side(new_y, line_y, line_margin_px)

            track["centroid"] = detection["centroid"]
            track["bbox"] = detection["bbox"]
            track["lost"] = 0
            track["hits"] += 1
            track["min_y"] = min(track["min_y"], new_y)
            track["max_y"] = max(track["max_y"], new_y)
            if new_side in ("above", "below"):
                if track["entry_side"] is None:
                    track["entry_side"] = new_side
                    track["entry_y"] = new_y
                track["current_side"] = new_side

            detection["track_id"] = track_id
            detection["counted"] = track["counted"]

            travel_y = abs(new_y - track["entry_y"]) if track["entry_y"] is not None else abs(track["max_y"] - track["min_y"])
            crossed_line = (
                not track["counted"]
                and track["entry_side"] in ("above", "below")
                and new_side in ("above", "below")
                and new_side != track["entry_side"]
                and track["hits"] >= min_hits_to_count
                and travel_y >= min_crossing_distance_px
            )
            if crossed_line:
                track["counted"] = True
                if not is_duplicate_count(detection["centroid"], profile, frame_shape):
                    remember_count_event(detection["centroid"])
                    if state["counting_active"] and not state["counting_paused"]:
                        with state_lock:
                            state["fish_total_count"] += 1
                            state["last_count_at"] = now_text()
                        size_label = detection.get("size_label", "")
                        increment_size_counter(size_label)
                        if size_label:
                            send_servo_for_size(size_label)
                        update_session_snapshot(status="active", ended_at=None)
                        log_session_event("counted")
                detection["counted"] = True

            used.add(best_idx)
        else:
            track["lost"] += 1

    for idx, detection in enumerate(detections):
        if idx in used:
            continue
        side = classify_line_side(detection["centroid"][1], line_y, line_margin_px)
        entry_side = side if side in ("above", "below") else None
        entry_y = detection["centroid"][1] if entry_side else None
        tracks[next_track_id] = {
            "centroid": detection["centroid"],
            "bbox": detection["bbox"],
            "lost": 0,
            "counted": False,
            "hits": 1,
            "entry_side": entry_side,
            "entry_y": entry_y,
            "current_side": side,
            "min_y": detection["centroid"][1],
            "max_y": detection["centroid"][1],
        }
        detection["track_id"] = next_track_id
        detection["counted"] = False
        next_track_id += 1

    for track_id in list(tracks.keys()):
        if tracks[track_id]["lost"] > track_max_lost:
            del tracks[track_id]

    state["fish_live_objects"] = len(tracks)
    if state["count_session_id"]:
        state["fish_peak_live_objects"] = max(
            int(state["fish_peak_live_objects"]),
            int(state["fish_live_objects"]),
        )


def update_session_snapshot(status=None, ended_at=None):
    if not state["count_session_id"]:
        return
    stamp = now_text()
    with db_connect() as conn:
        conn.execute(
            """
            UPDATE fish_sessions
            SET updated_at = ?,
                ended_at = ?,
                status = ?,
                total_count = ?,
                peak_live_objects = ?,
                small_count = ?,
                medium_count = ?,
                large_count = ?,
                resolution = ?,
                quality = ?,
                fish_model = ?,
                frame_bytes = ?,
                avg_brightness = ?,
                detection_enabled = ?
            WHERE id = ?
            """,
            (
                stamp,
                ended_at,
                status or current_count_status().lower(),
                int(state["fish_total_count"]),
                int(state["fish_peak_live_objects"]),
                int(state["fish_small_count"]),
                int(state["fish_medium_count"]),
                int(state["fish_large_count"]),
                state["resolution"],
                state["quality"],
                state["fish_model"],
                int(state["last_bytes"]),
                float(state["avg_brightness"]),
                1 if state["fish_detect"] else 0,
                int(state["count_session_id"]),
            ),
        )


def log_session_event(event_type):
    if not state["count_session_id"]:
        return
    with db_connect() as conn:
        conn.execute(
            """
            INSERT INTO fish_events
            (session_id, event_type, count_value, live_objects, frame_bytes, avg_brightness, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(state["count_session_id"]),
                event_type,
                int(state["fish_total_count"]),
                int(state["fish_live_objects"]),
                int(state["last_bytes"]),
                float(state["avg_brightness"]),
                now_text(),
            ),
        )


def finalize_paused_session():
    if not state["count_session_id"] or not state["counting_paused"]:
        return
    end_stamp = state["count_paused_at"] or now_text()
    update_session_snapshot(status="completed", ended_at=end_stamp)
    log_session_event("completed")
    state["count_session_id"] = None
    state["counting_active"] = False
    state["counting_paused"] = False
    state["count_started_at"] = ""
    state["count_paused_at"] = ""


def save_pos_sale(items, unit_type, size, quantity, unit_price, total_amount, currency="PHP", payment_mode="cash"):
    try:
        items_json = json.dumps(items, ensure_ascii=False)
        stamp = now_text()
        with db_connect() as conn:
            conn.execute(
                """
                INSERT INTO pos_sales (created_at, items_json, unit_type, size, quantity, unit_price, total_amount, currency, payment_mode)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (stamp, items_json, unit_type, size, float(quantity), float(unit_price), float(total_amount), currency, payment_mode),
            )
        return True, "POS sale saved"
    except Exception as exc:
        state["last_error"] = str(exc)
        return False, str(exc)


def pos_sales_totals():
    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    with db_connect() as conn:
        overall_total = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM pos_sales").fetchone()[0] or 0.0
        today_total = conn.execute(
            "SELECT COALESCE(SUM(total_amount), 0) FROM pos_sales WHERE created_at LIKE ?",
            (f"{today}%",),
        ).fetchone()[0] or 0.0
        month_total = conn.execute(
            "SELECT COALESCE(SUM(total_amount), 0) FROM pos_sales WHERE created_at LIKE ?",
            (f"{month}%",),
        ).fetchone()[0] or 0.0
    return {
        "overall_total": float(overall_total),
        "today_total": float(today_total),
        "month_total": float(month_total),
    }


def load_pos_sales(page=1, per_page=30):
    page = max(1, int(page))
    per_page = max(5, min(100, int(per_page)))
    offset = (page - 1) * per_page
    with db_connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM pos_sales").fetchone()[0]
        rows = conn.execute(
            """
            SELECT id, created_at, items_json, unit_type, size, quantity, unit_price, total_amount, currency, payment_mode
            FROM pos_sales
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (per_page, offset),
        ).fetchall()

    items = []
    for row in rows:
        items.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "items": json.loads(row["items_json"] or "[]"),
                "unit_type": row["unit_type"],
                "size": row["size"],
                "quantity": row["quantity"],
                "unit_price": row["unit_price"],
                "total_amount": row["total_amount"],
                "currency": row["currency"],
                "payment_mode": row["payment_mode"],
            }
        )
    return {
        "items": items,
        "page": page,
        "per_page": per_page,
        "total": int(total or 0),
        "has_more": offset + len(items) < int(total or 0),
    }


def delete_pos_sale(pos_id):
    try:
        with db_connect() as conn:
            cursor = conn.execute("DELETE FROM pos_sales WHERE id = ?", (int(pos_id),))
        return cursor.rowcount > 0, "pos sale deleted" if cursor.rowcount > 0 else "not found"
    except Exception as exc:
        return False, str(exc)


def save_count_session():
    if not state["count_session_id"]:
        return False, "no count session to save"

    end_stamp = state["count_paused_at"] or now_text()

    if state["counting_active"] and not state["counting_paused"]:
        return False, "counting is already running"

    finalize_paused_session()
    state["fish_total_count"] = 0
    state["fish_live_objects"] = 0
    state["fish_peak_live_objects"] = 0
    state["fish_small_count"] = 0
    state["fish_medium_count"] = 0
    state["fish_large_count"] = 0
    state["counting_active"] = True
    state["counting_paused"] = False
    state["count_started_at"] = now_text()
    state["count_paused_at"] = ""
    state["last_count_at"] = ""
    state["fish_detect"] = True
    reset_detector()

    stamp = now_text()
    with db_connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO fish_sessions
            (started_at, updated_at, ended_at, status, total_count, peak_live_objects,
             small_count, medium_count, large_count,
             resolution, quality, fish_model, frame_bytes, avg_brightness, detection_enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stamp,
                stamp,
                None,
                "active",
                0,
                0,
                0,
                0,
                0,
                state["resolution"],
                state["quality"],
                state["fish_model"],
                int(state["last_bytes"]),
                float(state["avg_brightness"]),
                1,
            ),
        )
        state["count_session_id"] = cursor.lastrowid
    log_session_event("start")
    persist_runtime_settings()
    return True, "counting started"


def stop_counting():
    if not state["counting_active"] or not state["count_session_id"]:
        return False, "no active count session"
    state["counting_active"] = False
    state["counting_paused"] = True
    state["count_paused_at"] = now_text()
    update_session_snapshot(status="paused", ended_at=state["count_paused_at"])
    log_session_event("paused")
    return True, "counting paused and saved"


def resume_counting():
    if not state["count_session_id"] or not state["counting_paused"]:
        return False, "no paused session to resume"
    state["counting_paused"] = False
    state["counting_active"] = True
    state["count_paused_at"] = ""
    state["fish_detect"] = True
    update_session_snapshot(status="active", ended_at=None)
    log_session_event("resumed")
    persist_runtime_settings()
    return True, "counting resumed"


def reset_fish_count():
    with state_lock:
        state["fish_total_count"] = 0
        state["fish_live_objects"] = 0
        state["fish_peak_live_objects"] = 0
        state["fish_small_count"] = 0
        state["fish_medium_count"] = 0
        state["fish_large_count"] = 0
        state["last_count_at"] = ""
    reset_detector()
    if state["count_session_id"]:
        update_session_snapshot(status=current_count_status().lower(), ended_at=None)
        log_session_event("reset_count")


def reset_stats():
    state["good_frames"] = 0
    state["bad_frames"] = 0
    state["dropped_frames"] = 0
    state["rx_fps"] = 0.0
    state["view_fps"] = 0.0
    state["last_bytes"] = 0
    state["last_error"] = ""
    with history_lock:
        for key in history:
            history[key].clear()


def apply_preset_payload(payload):
    state["brightness"] = clamp(int(payload.get("brightness", 1)), BRIGHTNESS_MIN, BRIGHTNESS_MAX)
    state["contrast"] = clamp(int(payload.get("contrast", 1)), CONTRAST_MIN, CONTRAST_MAX)
    state["saturation"] = clamp(int(payload.get("saturation", 0)), SATURATION_MIN, SATURATION_MAX)
    state["denoise"] = clamp(int(payload.get("denoise", 0)), DENOISE_MIN, DENOISE_MAX)
    state["grayscale"] = bool(payload.get("grayscale", False))
    state["view_scale"] = clamp(int(payload.get("view_scale", 3)), 1, 4)
    state["target_brightness"] = float(payload.get("target_brightness", 118))
    state["auto_lighting"] = bool(payload.get("auto_lighting", False))
    state["resolution"] = payload.get("resolution", state["resolution"])
    state["quality"] = payload.get("quality", state["quality"])
    state["sharpness"] = payload.get("sharpness", state["sharpness"])
    state["preview_boost"] = bool(payload.get("preview_boost", False))
    state["fish_detect"] = bool(payload.get("fish_detect", False))
    state["fish_min_area"] = max(50, int(payload.get("fish_min_area", 180)))
    state["fish_threshold"] = max(5, int(payload.get("fish_threshold", 28)))
    state["fish_line_y_frac"] = clamp(float(payload.get("fish_line_y_frac", 0.55)), 0.10, 0.90)
    state["fish_ruler_length_cm"] = max(0.0, float(payload.get("fish_ruler_length_cm", 0.0)))
    state["fish_ruler_span_px"] = max(0.0, float(payload.get("fish_ruler_span_px", 0.0)))
    state["fish_ruler_span_norm"] = max(0.0, float(payload.get("fish_ruler_span_norm", 0.0)))
    state["fish_ruler_resolution"] = str(
        payload.get("fish_ruler_resolution", state.get("fish_ruler_resolution", state["resolution"]))
    )
    state["fish_ruler_basis"] = normalize_ruler_basis(
        payload.get("fish_ruler_basis", state.get("fish_ruler_basis", FISH_RULER_BASIS_LEGACY))
    )
    state["fish_model"] = normalize_fish_model(
        payload.get("fish_model", state.get("fish_model", DEFAULT_FISH_MODEL))
    )
    state["fish_small_max_cm"] = max(0.1, float(payload.get("fish_small_max_cm", 3.0)))
    state["fish_medium_max_cm"] = max(
        state["fish_small_max_cm"] + 0.1, float(payload.get("fish_medium_max_cm", 6.0))
    )
    state["fish_large_reference_cm"] = max(
        0.0, float(payload.get("fish_large_reference_cm", 0.0))
    )
    persist_runtime_settings()
    reset_detector()
    if state["serial_ok"]:
        sync_camera_from_state()


def get_device_info_payload():
    detection_profile = fish_model_detection_profile()
    db_size = os.path.getsize(DB_FILE) if os.path.exists(DB_FILE) else 0
    ports = []
    if list_ports is not None:
        try:
            for port in list_ports.comports():
                ports.append(
                    {
                        "device": port.device,
                        "description": port.description,
                        "hwid": port.hwid,
                    }
                )
        except Exception:
            ports = []
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "opencv_version": getattr(cv2, "__version__", "Unavailable") if cv2 else "Unavailable",
        "numpy_version": getattr(np, "__version__", "Unavailable") if np else "Unavailable",
        "database_file": DB_FILE,
        "database_size": db_size,
        "serial_connected": state["serial_ok"],
        "serial_running": state["serial_running"],
        "port": state["port"],
        "baud": state["baud"],
        "cwd": BASE_DIR,
        "available_ports": ports,
        "last_error": state["last_error"],
        "count_status": current_count_status(),
        "frame_bytes": state["last_bytes"],
        "resolution": state["resolution"],
        "quality": state["quality"],
        "fish_model": state["fish_model"],
        "fish_model_label": fish_model_label(state["fish_model"]),
        "fish_detector_backend": detection_profile.get("detector", "motion"),
        "fish_model_ready": bool(detection_profile.get("model_ready", True)),
    }

def serial_reader():
    global latest_raw_jpg, latest_raw_seq

    state["serial_running"] = True
    state["serial_ok"] = False
    state["last_error"] = ""

    try:
        if serial is None:
            raise RuntimeError("pyserial is not installed")
        ser = serial.Serial(state["port"], int(state["baud"]), timeout=SER_TIMEOUT)
        ser.dtr = False
        ser.rts = False
        time.sleep(0.8)
        ser.reset_input_buffer()

        serial_conn["ser"] = ser
        state["serial_ok"] = True
        sync_camera_from_state()

        buf = bytearray()
        rx_count = 0
        last_fps_t = time.time()
        last_hist_t = time.time()

        while not serial_stop.is_set():
            chunk = ser.read(32768)
            if chunk:
                buf.extend(chunk)

            if len(buf) > 600000:
                del buf[:-2]

            while True:
                idx = buf.find(MAGIC)
                if idx < 0:
                    if len(buf) > 16384:
                        del buf[:-2]
                    break

                if idx > 0:
                    del buf[:idx]

                if len(buf) < 6:
                    break

                frame_len = struct.unpack_from("<I", buf, 2)[0]
                if frame_len <= 0 or frame_len > MAX_FRAME:
                    state["bad_frames"] += 1
                    del buf[:2]
                    continue

                total_len = 6 + frame_len
                if len(buf) < total_len:
                    break

                payload = bytes(buf[6:total_len])
                del buf[:total_len]

                if not looks_like_jpeg(payload):
                    state["bad_frames"] += 1
                    continue

                with raw_condition:
                    if latest_raw_jpg is not None:
                        state["dropped_frames"] += 1
                    latest_raw_jpg = payload
                    latest_raw_seq += 1
                    raw_condition.notify_all()

                state["good_frames"] += 1
                state["last_bytes"] = len(payload)
                rx_count += 1

            now_time = time.time()
            if now_time - last_fps_t >= 1.0:
                state["rx_fps"] = rx_count / (now_time - last_fps_t)
                rx_count = 0
                last_fps_t = now_time

            if now_time - last_hist_t >= 1.0:
                push_history()
                last_hist_t = now_time

    except Exception as exc:
        state["last_error"] = str(exc)
        state["serial_ok"] = False
    finally:
        try:
            ser = serial_conn["ser"]
            if ser and ser.is_open:
                ser.close()
        except Exception:
            pass
        serial_conn["ser"] = None
        state["serial_ok"] = False
        state["serial_running"] = False


def processor_loop():
    global latest_out_jpg, latest_out_seq, last_auto_adjust_ts, last_brightness_sample_ts

    view_count = 0
    last_view_t = time.time()
    last_seen_seq = 0

    while True:
        if state["paused"]:
            time.sleep(0.05)
            continue

        with raw_condition:
            raw_condition.wait_for(lambda: latest_raw_seq != last_seen_seq, timeout=0.5)
            if latest_raw_seq == last_seen_seq or latest_raw_jpg is None:
                continue
            payload = latest_raw_jpg
            last_seen_seq = latest_raw_seq

        out_jpg = payload
        need_decode = (
            state["grayscale"]
            or state["preview_boost"]
            or state["auto_lighting"]
            or state["fish_detect"]
        )
        sample_brightness = time.time() - last_brightness_sample_ts >= 1.0

        if (need_decode or sample_brightness) and cv2 is not None and np is not None:
            arr = np.frombuffer(payload, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is not None:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                brightness_value = float(gray.mean())
                state["avg_brightness"] = brightness_value
                last_brightness_sample_ts = time.time()

                if state["preview_boost"] and brightness_value < 55:
                    frame = cv2.convertScaleAbs(frame, alpha=1.18, beta=24)
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                if state["auto_lighting"]:
                    now_time = time.time()
                    if now_time - last_auto_adjust_ts > 0.8:
                        diff = state["target_brightness"] - brightness_value
                        if diff > 18:
                            apply_relative_setting("brightness", state["brightness"] + 1)
                        elif diff < -18:
                            apply_relative_setting("brightness", state["brightness"] - 1)
                        elif diff > 10:
                            apply_relative_setting("contrast", state["contrast"] + 1)
                        elif diff < -10:
                            apply_relative_setting("contrast", state["contrast"] - 1)
                        last_auto_adjust_ts = now_time

                if state["fish_detect"]:
                    height, width = frame.shape[:2]
                    line_y = int(height * float(state["fish_line_y_frac"]))
                    detections, profile = detect_fish_objects(frame, gray)
                    for detection in detections:
                        apply_detection_size_label(detection, frame.shape[:2])
                    update_tracks(detections, line_y, frame.shape[:2], profile)
                    annotate_detections(frame, detections)
                    cv2.line(frame, (0, line_y), (width, line_y), (245, 158, 11), 1)
                    draw_overlay_text_block(
                        frame,
                        [
                            [
                                f"Count {state['fish_total_count']}  Live {state['fish_live_objects']}",
                                f"C {state['fish_total_count']}  L {state['fish_live_objects']}",
                            ],
                            [
                                f"{fish_model_label(state['fish_model'])} {profile.get('detector', 'motion').upper()}",
                                profile.get('detector', 'motion').upper(),
                            ],
                        ],
                    )

                if need_decode:
                    out = gray if state["grayscale"] else frame
                    ok, enc = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
                    if ok:
                        out_jpg = enc.tobytes()
            else:
                state["bad_frames"] += 1

        with out_condition:
            latest_out_jpg = out_jpg
            latest_out_seq += 1
            out_condition.notify_all()

        view_count += 1
        now_time = time.time()
        if now_time - last_view_t >= 1.0:
            state["view_fps"] = view_count / (now_time - last_view_t)
            view_count = 0
            last_view_t = now_time

def arduino_reader():
    state["arduino_running"] = True
    state["arduino_ok"] = False
    try:
        if serial is None:
            raise RuntimeError("pyserial is not installed")
        ser = serial.Serial(state["arduino_port"], int(state["arduino_baud"]), timeout=0.1)
        ser.dtr = False
        ser.rts = False
        time.sleep(0.8)
        ser.reset_input_buffer()
        arduino_conn["ser"] = ser
        state["arduino_ok"] = True
        
        while not arduino_stop.is_set():
            if ser.in_waiting:
                ser.read(ser.in_waiting)
            else:
                time.sleep(0.05)
    except Exception as exc:
        state["last_error"] = str(exc)
        state["arduino_ok"] = False
    finally:
        try:
            ser = arduino_conn["ser"]
            if ser and ser.is_open:
                ser.close()
        except Exception:
            pass
        arduino_conn["ser"] = None
        state["arduino_ok"] = False
        state["arduino_running"] = False

def start_arduino(port=None, baud=None):
    global arduino_thread
    if serial is None:
        return False, "pyserial not installed"
    if state["arduino_running"]:
        return False, "arduino already running"
    if port: state["arduino_port"] = port
    if baud: state["arduino_baud"] = int(baud)
    arduino_stop.clear()
    arduino_thread = threading.Thread(target=arduino_reader, daemon=True)
    arduino_thread.start()
    persist_runtime_settings()
    return True, "arduino starting"

def stop_arduino(wait=True):
    arduino_stop.set()
    return True, "arduino stopping"

def save_arduino_settings(port=None, baud=None, auto_connect=None, connect_now=False):
    state["arduino_port"] = str(port if port is not None else state["arduino_port"]).strip()
    try:
        state["arduino_baud"] = int(baud if baud is not None else state["arduino_baud"])
    except ValueError:
        return False, "invalid baud rate"
    state["arduino_auto_connect"] = bool(auto_connect if auto_connect is not None else state.get("arduino_auto_connect", False))
    persist_runtime_settings()
    
    if connect_now:
        stop_arduino(wait=True)
        time.sleep(0.5)
        return start_arduino()
    return True, "arduino settings saved"


def start_serial(port=None, baud=None):
    global serial_thread, latest_raw_jpg, latest_raw_seq, latest_out_jpg, latest_out_seq

    if serial is None:
        state["last_error"] = "pyserial is not installed"
        return False, state["last_error"]

    if state["serial_running"]:
        return False, "serial already running"

    if port:
        state["port"] = port
    if baud:
        state["baud"] = int(baud)

    reset_stats()
    with raw_condition:
        latest_raw_jpg = None
        latest_raw_seq = 0
    with out_condition:
        latest_out_jpg = None
        latest_out_seq = 0

    serial_stop.clear()
    serial_thread = threading.Thread(target=serial_reader, daemon=True)
    serial_thread.start()
    persist_runtime_settings()
    return True, "serial starting"


def stop_serial(wait=True):
    serial_stop.set()
    ser = serial_conn["ser"]
    try:
        if ser and ser.is_open:
            ser.close()
    except Exception:
        pass
    if wait and wait_for_serial_stop():
        return True, "serial disconnected"
    return True, "serial stopping"


def get_output_frame(timeout=1.0, last_seen=0):
    with out_condition:
        out_condition.wait_for(lambda: latest_out_seq != last_seen or state["paused"], timeout=timeout)
        if state["paused"] or latest_out_jpg is None or latest_out_seq == last_seen:
            return None, last_seen
        return latest_out_jpg, latest_out_seq


def get_snapshot_frame():
    with out_lock:
        return latest_out_jpg


def ensure_background_threads():
    global process_thread
    if process_thread and process_thread.is_alive():
        return
    process_thread = threading.Thread(target=processor_loop, daemon=True)
    process_thread.start()
