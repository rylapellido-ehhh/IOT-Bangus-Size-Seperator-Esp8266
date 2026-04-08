import os
from functools import wraps
from datetime import datetime

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

import fish_core as core


app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FISH_APP_SECRET", "fish-monitor-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["TEMPLATES_AUTO_RELOAD"] = True


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("user_id"):
            return view_func(*args, **kwargs)
        if request.path.startswith("/api/") or request.path == "/video_feed":
            return jsonify({"ok": False, "error": "authentication required"}), 401
        return redirect(url_for("login", next=request.path))

    return wrapped


@app.route("/")
def root():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = str(request.form.get("username", "")).strip()
        password = str(request.form.get("password", ""))
        with core.db_connect() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, inactive_at FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            if row["inactive_at"]:
                try:
                    inactive_dt = datetime.strptime(row["inactive_at"], "%Y-%m-%d %H:%M:%S")
                    if datetime.now() >= inactive_dt:
                        flash("This account has expired and is now inactive.", "error")
                        return redirect(url_for("login"))
                except ValueError:
                    pass

            session["user_id"] = row["id"]
            session["username"] = row["username"]
            flash("Login successful.", "success")
            next_page = request.args.get("next") or url_for("dashboard")
            return redirect(next_page)
        flash("Invalid username or password.", "error")

    return render_template(
        "login.html",
        page_name="login",
        title="Fish Monitor Login",
        subtitle="Secure access for the fish camera dashboard.",
    )


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        page_name="dashboard",
        title="Main Dashboard",
        subtitle="Live fish counting with the camera centered and quick controls around it.",
    )


@app.route("/settings")
@login_required
def settings_page():
    return render_template(
        "settings.html",
        page_name="settings",
        title="Settings",
        subtitle="Compact camera, detection, and auto-calibration controls.",
    )


@app.route("/history")
@login_required
def history_page():
    return render_template(
        "history.html",
        page_name="history",
        title="Fish History",
        subtitle="Saved sessions.",
    )


@app.route("/device-info")
@login_required
def device_info_page():
    return render_template(
        "device_info.html",
        page_name="device",
        title="Device Info",
        subtitle="Serial, software, and storage details for this fish monitoring setup.",
    )


@app.route("/pos")
@login_required
def pos_page():
    return render_template(
        "pos.html",
        page_name="pos",
        title="POS",
        subtitle="Point-of-sale style dashboard for quick sale and inventory tagging.",
    )


@app.route("/servo")
@login_required
def servo_page():
    return render_template(
        "servo.html",
        page_name="servo",
        title="Servo Calibration",
        subtitle="Control Arduino servo angle by size detection.",
    )


@app.route("/api/servo_command", methods=["POST"])
@login_required
def api_servo_command():
    data = request.get_json(force=True)
    command = str(data.get("command", "")).strip()
    angle = data.get("angle")
    delay_ms = int(data.get("delay_ms", 0))
    if not command and angle is None:
        return jsonify({"ok": False, "message": "Invalid servo command"}), 400

    if angle is not None:
        try:
            angle_val = int(angle)
            if angle_val < 0 or angle_val > 180:
                raise ValueError
        except Exception:
            return jsonify({"ok": False, "message": "Servo angle must be 0-180"}), 400
        command = f"SERVO:{angle_val}:{delay_ms}"

    ok, message = core.send_arduino_command(str(command))
    status_code = 200 if ok else 400
    return jsonify({"ok": ok, "message": message}), status_code


@app.route("/api/servo_auto", methods=["POST"])
@login_required
def api_servo_auto():
    data = request.get_json(force=True)
    enabled = bool(data.get("enabled", False))

    small_angle = int(data.get("small_angle", core.state.get("servo_auto_small_angle", 10)))
    medium_angle = int(data.get("medium_angle", core.state.get("servo_auto_medium_angle", 90)))
    large_angle = int(data.get("large_angle", core.state.get("servo_auto_large_angle", 170)))
    hold_ms = int(data.get("hold_ms", core.state.get("servo_auto_hold_ms", 500)))

    core.state["servo_auto_move_on_detect"] = enabled
    core.state["servo_auto_small_angle"] = small_angle
    core.state["servo_auto_medium_angle"] = medium_angle
    core.state["servo_auto_large_angle"] = large_angle
    core.state["servo_auto_hold_ms"] = hold_ms

    core.state["servo1_open_angle"] = small_angle
    core.state["servo2_open_angle"] = medium_angle
    core.state["servo3_open_angle"] = large_angle

    core.send_arduino_command(f"MAP1:{small_angle},90,{hold_ms},500")
    core.send_arduino_command(f"MAP2:{medium_angle},90,{hold_ms},500")
    core.send_arduino_command(f"MAP3:{large_angle},90,{hold_ms},500")

    core.persist_runtime_settings()

    return jsonify({
        "ok": True,
        "servo_auto_move_on_detect": core.state["servo_auto_move_on_detect"],
        "servo_auto_small_angle": core.state["servo_auto_small_angle"],
        "servo_auto_medium_angle": core.state["servo_auto_medium_angle"],
        "servo_auto_large_angle": core.state["servo_auto_large_angle"],
        "servo_auto_hold_ms": core.state["servo_auto_hold_ms"],
    })


@app.route("/api/led_control", methods=["POST"])
@login_required
def api_led_control():
    data = request.get_json(force=True)
    action = str(data.get("action", "")).strip().upper()
    if action not in ("ON", "OFF"):
        return jsonify({"ok": False, "message": "Invalid LED action"}), 400

    cmd = f"LED:{action}"
    ok, message = core.send_arduino_command(cmd)
    status_code = 200 if ok else 400
    return jsonify({"ok": ok, "message": message}), status_code


@app.route("/video_feed")
@login_required
def video_feed():
    def generate():
        last_seen = 0
        while True:
            payload, last_seen = core.get_output_frame(timeout=1.0, last_seen=last_seen)
            if payload is None:
                continue
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + payload + b"\r\n"

    return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/snapshot.jpg")
@login_required
def snapshot():
    payload = core.get_snapshot_frame()
    if payload is None:
        return ("no image", 404)
    return Response(payload, mimetype="image/jpeg")


@app.route("/api/stats")
@login_required
def api_stats():
    return jsonify(core.serialize_state())


@app.route("/api/runtime_history")
@login_required
def api_runtime_history():
    with core.history_lock:
        return jsonify(
            {
                "t": list(core.history["t"]),
                "rx_fps": list(core.history["rx_fps"]),
                "view_fps": list(core.history["view_fps"]),
                "bytes": list(core.history["bytes"]),
                "brightness": list(core.history["brightness"]),
                "count": list(core.history["count"]),
            }
        )


@app.route("/api/connect_serial", methods=["POST"])
@login_required
def api_connect_serial():
    data = request.get_json(force=True)
    ok, message = core.save_connection_settings(
        str(data.get("port", core.state["port"])).strip(),
        data.get("baud", core.state["baud"]),
        auto_connect=core.state.get("auto_connect", False),
        connect_now=True,
    )
    return jsonify({"ok": ok, "message": message})


@app.route("/api/disconnect_serial", methods=["POST"])
@login_required
def api_disconnect_serial():
    ok, message = core.stop_serial()
    return jsonify({"ok": ok, "message": message})


@app.route("/api/save_connection_settings", methods=["POST"])
@login_required
def api_save_connection_settings():
    data = request.get_json(force=True)
    ok, message = core.save_connection_settings(
        str(data.get("port", core.state["port"])).strip(),
        data.get("baud", core.state["baud"]),
        auto_connect=data.get("auto_connect", core.state.get("auto_connect", False)),
        connect_now=bool(data.get("connect_now", False)),
    )
    status_code = 200 if ok else 400
    return (
        jsonify(
            {
                "ok": ok,
                "message": message,
                "port": core.state["port"],
                "baud": core.state["baud"],
                "auto_connect": core.state.get("auto_connect", False),
                "serial_connected": core.state["serial_ok"],
            }
        ),
        status_code,
    )

@app.route("/api/connect_arduino", methods=["POST"])
@login_required
def api_connect_arduino():
    data = request.get_json(force=True)
    ok, message = core.save_arduino_settings(
        str(data.get("port", core.state["arduino_port"])).strip(),
        data.get("baud", core.state["arduino_baud"]),
        auto_connect=core.state.get("arduino_auto_connect", False),
        connect_now=True,
    )
    return jsonify({"ok": ok, "message": message})

@app.route("/api/disconnect_arduino", methods=["POST"])
@login_required
def api_disconnect_arduino():
    ok, message = core.stop_arduino()
    return jsonify({"ok": ok, "message": message})

@app.route("/api/save_arduino_settings", methods=["POST"])
@login_required
def api_save_arduino_settings():
    data = request.get_json(force=True)
    ok, message = core.save_arduino_settings(
        str(data.get("port", core.state["arduino_port"])).strip(),
        data.get("baud", core.state["arduino_baud"]),
        auto_connect=data.get("auto_connect", core.state.get("arduino_auto_connect", False)),
        connect_now=bool(data.get("connect_now", False)),
    )
    status_code = 200 if ok else 400
    return (
        jsonify({
            "ok": ok,
            "message": message,
            "arduino_port": core.state["arduino_port"],
            "arduino_baud": core.state["arduino_baud"],
            "arduino_auto_connect": core.state.get("arduino_auto_connect", False),
            "arduino_connected": core.state["arduino_ok"],
        }), status_code
    )

@app.route("/api/set_resolution", methods=["POST"])
@login_required
def api_set_resolution():
    data = request.get_json(force=True)
    ok, message = core.apply_resolution(str(data.get("resolution", "")).strip())
    return jsonify({"ok": ok, "message": message, "resolution": core.state["resolution"]})


@app.route("/api/set_quality", methods=["POST"])
@login_required
def api_set_quality():
    data = request.get_json(force=True)
    ok, message = core.apply_quality(str(data.get("quality", "")).strip())
    return jsonify({"ok": ok, "message": message, "quality": core.state["quality"]})


@app.route("/api/set_sharpness", methods=["POST"])
@login_required
def api_set_sharpness():
    data = request.get_json(force=True)
    ok, message = core.apply_sharpness(str(data.get("sharpness", "")).strip())
    return jsonify({"ok": ok, "message": message, "sharpness": core.state["sharpness"]})


@app.route("/api/set_setting", methods=["POST"])
@login_required
def api_set_setting():
    data = request.get_json(force=True)
    name = str(data.get("name", "")).strip()
    if name not in core.SETTING_COMMANDS:
        return jsonify({"ok": False, "error": "invalid setting"}), 400
    value = int(data.get("value", 0))
    core.apply_relative_setting(name, value)
    return jsonify({"ok": True, name: core.state[name]})


@app.route("/api/set_scale", methods=["POST"])
@login_required
def api_set_scale():
    data = request.get_json(force=True)
    core.state["view_scale"] = core.clamp(int(data.get("view_scale", 3)), 1, 4)
    core.persist_runtime_settings()
    return jsonify({"ok": True, "view_scale": core.state["view_scale"]})


@app.route("/api/set_grayscale", methods=["POST"])
@login_required
def api_set_grayscale():
    data = request.get_json(force=True)
    core.state["grayscale"] = bool(data.get("grayscale", False))
    core.persist_runtime_settings()
    return jsonify({"ok": True, "grayscale": core.state["grayscale"]})


@app.route("/api/set_paused", methods=["POST"])
@login_required
def api_set_paused():
    data = request.get_json(force=True)
    core.state["paused"] = bool(data.get("paused", False))
    core.persist_runtime_settings()
    return jsonify({"ok": True, "paused": core.state["paused"]})


@app.route("/api/set_preview_boost", methods=["POST"])
@login_required
def api_set_preview_boost():
    data = request.get_json(force=True)
    core.state["preview_boost"] = bool(data.get("enabled", False))
    core.persist_runtime_settings()
    return jsonify({"ok": True, "preview_boost": core.state["preview_boost"]})


@app.route("/api/set_auto_lighting", methods=["POST"])
@login_required
def api_set_auto_lighting():
    data = request.get_json(force=True)
    core.state["auto_lighting"] = bool(data.get("enabled", False))
    core.persist_runtime_settings()
    return jsonify({"ok": True, "auto_lighting": core.state["auto_lighting"]})


@app.route("/api/set_target_brightness", methods=["POST"])
@login_required
def api_set_target_brightness():
    data = request.get_json(force=True)
    core.state["target_brightness"] = core.clamp(float(data.get("value", 118)), 70.0, 180.0)
    core.persist_runtime_settings()
    return jsonify({"ok": True, "target_brightness": core.state["target_brightness"]})


@app.route("/api/set_fish_detect", methods=["POST"])
@login_required
def api_set_fish_detect():
    data = request.get_json(force=True)
    core.state["fish_detect"] = bool(data.get("enabled", False))
    core.reset_detector()
    core.persist_runtime_settings()
    return jsonify({"ok": True, "fish_detect": core.state["fish_detect"]})


@app.route("/api/set_fish_setting", methods=["POST"])
@login_required
def api_set_fish_setting():
    data = request.get_json(force=True)
    name = str(data.get("name", "")).strip()
    value = data.get("value")
    if name not in ("fish_min_area", "fish_threshold", "fish_line_y_frac"):
        return jsonify({"ok": False, "error": "invalid fish setting"}), 400
    if name == "fish_line_y_frac":
        core.state[name] = core.clamp(float(value), 0.10, 0.90)
    else:
        core.state[name] = int(value)
    core.reset_detector()
    core.persist_runtime_settings()
    return jsonify({"ok": True, name: core.state[name]})


@app.route("/api/set_fish_model", methods=["POST"])
@login_required
def api_set_fish_model():
    data = request.get_json(force=True)
    ok, message = core.set_fish_model(data.get("fish_model", ""))
    status_code = 200 if ok else 400
    return (
        jsonify(
            {
                "ok": ok,
                "message": message,
                "fish_model": core.state["fish_model"],
                "fish_model_label": core.fish_model_label(core.state["fish_model"]),
            }
        ),
        status_code,
    )


@app.route("/api/save_fish_size_calibration", methods=["POST"])
@login_required
def api_save_fish_size_calibration():
    data = request.get_json(force=True)
    ok, message = core.save_fish_size_calibration(
        data.get("ruler_length_cm"),
        data.get("ruler_span_px"),
        data.get("small_max_cm"),
        data.get("medium_max_cm"),
        data.get("large_reference_cm"),
    )
    status_code = 200 if ok else 400
    return (
        jsonify(
            {
                "ok": ok,
                "message": message,
                "fish_size_calibrated": core.fish_size_calibration_ready(),
                "fish_size_summary": core.fish_size_summary_text(),
            }
        ),
        status_code,
    )


@app.route("/api/reset_fish_count", methods=["POST"])
@login_required
def api_reset_fish_count():
    core.reset_fish_count()
    return jsonify({"ok": True})


@app.route("/api/reset_stats", methods=["POST"])
@login_required
def api_reset_stats():
    core.reset_stats()
    return jsonify({"ok": True})


@app.route("/api/auto_calibrate", methods=["POST"])
@login_required
def api_auto_calibrate():
    result = core.auto_calibrate_settings()
    return jsonify({"ok": True, **result})


@app.route("/api/start_count", methods=["POST"])
@login_required
def api_start_count():
    ok, message = core.start_counting()
    return jsonify({"ok": ok, "message": message})


@app.route("/api/stop_count", methods=["POST"])
@login_required
def api_stop_count():
    ok, message = core.stop_counting()
    return jsonify({"ok": ok, "message": message})


@app.route("/api/resume_count", methods=["POST"])
@login_required
def api_resume_count():
    ok, message = core.resume_counting()
    return jsonify({"ok": ok, "message": message})


@app.route("/api/save_count", methods=["POST"])
@login_required
def api_save_count():
    ok, message = core.save_count_session()
    return jsonify({"ok": ok, "message": message})


@app.route("/api/pos_sale", methods=["POST"])
@login_required
def api_pos_sale():
    try:
        data = request.get_json(force=True)
        items = data.get("items", [])
        unit_type = str(data.get("unit_type", "each")).strip()
        size = str(data.get("size", "")).strip() or None
        quantity = data.get("quantity", 0)
        total_amount = data.get("total_amount", 0)
        currency = str(data.get("currency", "PHP")).strip().upper()
        payment_mode = str(data.get("payment_mode", "cash")).strip().lower()

        # Validate items list exists
        if not items or not isinstance(items, list):
            return jsonify({"ok": False, "message": "No items in order."}), 400

        # Validate each item
        for idx, item in enumerate(items):
            name = item.get("name", "").strip()
            qty = item.get("quantity", 0)
            price = item.get("unit_price", 0)
            
            if not name:
                return jsonify({"ok": False, "message": f"Item {idx + 1}: name is missing."}), 400
            if not qty or float(qty) <= 0:
                return jsonify({"ok": False, "message": f"Item {idx + 1}: quantity must be > 0."}), 400
            if not price or float(price) <= 0:
                return jsonify({"ok": False, "message": f"Item {idx + 1}: price must be > 0."}), 400

        # Validate totals
        total_qty = float(quantity) if quantity else 0
        total_amt = float(total_amount) if total_amount else 0
        
        if total_qty <= 0:
            return jsonify({"ok": False, "message": "Total quantity must be > 0."}), 400
        if total_amt <= 0:
            return jsonify({"ok": False, "message": "Total amount must be > 0."}), 400

        # Save to database
        ok, message = core.save_pos_sale(items, unit_type, size, total_qty, 0, total_amt, currency, payment_mode)
        status_code = 200 if ok else 400
        return jsonify({"ok": ok, "message": message}), status_code
    
    except Exception as exc:
        return jsonify({"ok": False, "message": f"Server error: {str(exc)}"}), 500


@app.route("/api/pos_sales")
@login_required
def api_pos_sales():
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 30))
    search = str(request.args.get("search", "")).strip().lower()
    payload = core.load_pos_sales(page=page, per_page=per_page)
    if search:
        payload["items"] = [
            item
            for item in payload["items"]
            if search in str(item.get("id", "")).lower()
            or search in str(item.get("unit_type", "")).lower()
            or search in str(item.get("size", "")).lower()
        ]
    return jsonify(payload)


@app.route("/api/pos_sales_totals")
@login_required
def api_pos_sales_totals():
    try:
        totals = core.pos_sales_totals()
        return jsonify({
            "ok": True,
            "overall_total": totals.get("overall_total", 0.0),
            "today_total": totals.get("today_total", 0.0),
            "month_total": totals.get("month_total", 0.0),
        })
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


@app.route("/api/delete_pos_sale", methods=["POST"])
@login_required
def api_delete_pos_sale():
    data = request.get_json(force=True)
    pos_id = data.get("pos_id")
    ok, message = core.delete_pos_sale(pos_id)
    status_code = 200 if ok else 400
    return jsonify({"ok": ok, "message": message}), status_code


@app.route("/api/presets")
@login_required
def api_presets():
    return jsonify({"presets": sorted(core.load_presets().keys())})


@app.route("/api/save_preset", methods=["POST"])
@login_required
def api_save_preset():
    data = request.get_json(force=True)
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "missing preset name"}), 400
    core.save_preset_record(name, core.camera_preset_payload())
    return jsonify({"ok": True, "message": "preset saved"})


@app.route("/api/load_preset", methods=["POST"])
@login_required
def api_load_preset():
    data = request.get_json(force=True)
    name = str(data.get("name", "")).strip()
    presets = core.load_presets()
    if name not in presets:
        return jsonify({"ok": False, "error": "preset not found"}), 404
    core.apply_preset_payload(presets[name])
    return jsonify({"ok": True, "message": "preset loaded"})


@app.route("/api/delete_preset", methods=["POST"])
@login_required
def api_delete_preset():
    data = request.get_json(force=True)
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "missing preset name"}), 400
    core.delete_preset_record(name)
    return jsonify({"ok": True, "message": "preset deleted"})


@app.route("/api/delete_fish_session", methods=["POST"])
@login_required
def api_delete_fish_session():
    data = request.get_json(force=True)
    ok, message = core.delete_fish_session(data.get("session_id"))
    status_code = 200 if ok else 400
    return jsonify({"ok": ok, "message": message}), status_code


@app.route("/api/fish_history")
@login_required
def api_fish_history():
    page = max(1, int(request.args.get("page", 1)))
    per_page = core.clamp(int(request.args.get("per_page", 12)), 5, 50)
    offset = (page - 1) * per_page

    with core.db_connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM fish_sessions").fetchone()[0]
        rows = conn.execute(
            """
            SELECT id, started_at, updated_at, ended_at, status, total_count,
                   peak_live_objects, small_count, medium_count, large_count,
                   resolution, quality, fish_model, frame_bytes, avg_brightness
            FROM fish_sessions
            ORDER BY updated_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (per_page, offset),
        ).fetchall()

    items = []
    for row in rows:
        items.append(
            {
                "id": row["id"],
                "started_at": row["started_at"],
                "updated_at": row["updated_at"],
                "ended_at": row["ended_at"] or "-",
                "status": row["status"].title(),
                "total_count": row["total_count"],
                "peak_live_objects": row["peak_live_objects"],
                "small_count": row["small_count"],
                "medium_count": row["medium_count"],
                "large_count": row["large_count"],
                "resolution": row["resolution"],
                "quality": row["quality"],
                "fish_model": row["fish_model"],
                "fish_model_label": core.fish_model_label(row["fish_model"]),
                "frame_bytes": row["frame_bytes"],
                "avg_brightness": round(float(row["avg_brightness"]), 1),
                "duration": core.format_duration(row["started_at"], row["ended_at"]),
            }
        )

    return jsonify(
        {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": int(total or 0),
            "has_more": offset + len(items) < int(total or 0),
        }
    )


@app.route("/api/device_info")
@login_required
def api_device_info():
    return jsonify(core.get_device_info_payload())


core.init_db()
core.ensure_background_threads()
core.restore_auto_connection()


def run():
    print("Open http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, threaded=True, use_reloader=False)


if __name__ == "__main__":
    run()
