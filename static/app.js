const pageName = document.body.dataset.page;
let currentState = null;
let historyPage = 0;
let historyHasMore = true;
let historyLoading = false;
let historyObserver = null;
let confirmModalResolver = null;
let posOrderItems = [];
let posHistoryPage = 1;
let posHistoryHasMore = true;
let posHistoryLoading = false;
let posHistoryObserver = null;
let posSearchQuery = "";
let camLedIsOn = false;

let realtimeClockTimer = null;
const fishCalibrationInputIds = [
    "fish_ruler_length_cm_input",
    "fish_ruler_span_px_input",
    "fish_small_max_cm_input",
    "fish_medium_max_cm_input",
    "fish_large_reference_cm_input"
];
const fishMeasureConfig = {
    ruler: {
        label: "Ruler",
        inputId: "fish_ruler_span_px_input",
        help: "Click the start and end of the ruler in the preview."
    },
    small: {
        label: "Small Fish",
        inputId: "fish_small_max_cm_input",
        help: "Click nose to tail on a fish that should still count as Small."
    },
    medium: {
        label: "Medium Fish",
        inputId: "fish_medium_max_cm_input",
        help: "Click nose to tail on a fish that should still count as Medium."
    },
    large: {
        label: "Large Fish",
        inputId: "fish_large_reference_cm_input",
        help: "Click nose to tail on a Large fish sample for reference."
    }
};
const displayMonthNames = [
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "May",
    "June",
    "July",
    "Aug.",
    "Sept.",
    "Oct.",
    "Nov.",
    "Dec."
];
const fishCalibrationState = {
    mode: "",
    previewReady: false,
    points: [],
    lastPixels: 0,
    lastLengthCm: 0,
    lastStatusText: "",
    lastNoteText: ""
};

const toggleButtonMap = [
    { id: "toggle_detect_btn", stateKey: "fish_detect", label: "Detection" },
    { id: "toggle_preview_btn", stateKey: "preview_boost", label: "Preview Boost" },
    { id: "toggle_auto_light_btn", stateKey: "auto_lighting", label: "Auto Lighting" }
];

async function api(path, options = {}) {
    const requestOptions = {
        method: options.method || "GET",
        headers: {}
    };
    if (options.body !== undefined) {
        requestOptions.headers["Content-Type"] = "application/json";
        requestOptions.body = JSON.stringify(options.body);
    }
    const response = await fetch(path, requestOptions);
    let payload = {};
    try {
        payload = await response.json();
    } catch (error) {
        payload = {};
    }
    if (response.ok && Object.prototype.hasOwnProperty.call(payload, "ok") && payload.ok === false) {
        throw new Error(payload.error || payload.message || "Request failed");
    }
    if (!response.ok) {
        throw new Error(payload.error || payload.message || "Request failed");
    }
    return payload;
}

function byId(id) {
    return document.getElementById(id);
}

function setText(id, value) {
    const element = byId(id);
    if (element) {
        element.textContent = value;
    }
}

function debounce(fn, delay) {
    let timeout;
    return (...args) => {
        clearTimeout(timeout);
        timeout = window.setTimeout(() => fn(...args), delay);
    };
}

function setValueIfIdle(id, value) {
    const element = byId(id);
    if (element && document.activeElement !== element && element.dataset.localDirty !== "1") {
        element.value = value;
    }
}

function setCheckedIfIdle(id, value) {
    const element = byId(id);
    if (element && document.activeElement !== element) {
        element.checked = Boolean(value);
    }
}

function readInputValue(id, fallback) {
    const element = byId(id);
    if (!element) return fallback;
    if ("value" in element) return element.value;
    return fallback;
}

function readChecked(id, fallback = false) {
    const element = byId(id);
    if (!element) return fallback;
    return Boolean(element.checked);
}

function readNumberValue(id, fallback = 0) {
    const rawValue = readInputValue(id, fallback);
    const numericValue = Number(rawValue);
    return Number.isFinite(numericValue) ? numericValue : Number(fallback) || 0;
}

function markInputDirty(id) {
    const element = byId(id);
    if (element) {
        element.dataset.localDirty = "1";
        element.classList.add("is-dirty");
    }
}

function clearDirtyInputs(ids) {
    ids.forEach((id) => {
        const element = byId(id);
        if (element) {
            delete element.dataset.localDirty;
            element.classList.remove("is-dirty");
        }
    });
}

function clampNumber(value, minimum, maximum) {
    return Math.min(Math.max(value, minimum), maximum);
}

function formatPixels(value) {
    return `${Number(value || 0).toFixed(1)} px`;
}

function formatCentimeters(value) {
    if (!Number.isFinite(value) || value <= 0) return "-";
    return `${Number(value).toFixed(1)} cm`;
}

function parseDisplayTimestamp(value) {
    if (!value) return null;
    if (value instanceof Date) {
        return Number.isNaN(value.getTime()) ? null : value;
    }
    if (typeof value === "number") {
        const fromNumber = new Date(value);
        return Number.isNaN(fromNumber.getTime()) ? null : fromNumber;
    }

    const rawText = String(value).trim();
    if (!rawText) return null;

    const match = rawText.match(
        /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$/
    );
    if (match) {
        const [, year, month, day, hour = "0", minute = "0", second = "0"] = match;
        const parsedLocal = new Date(
            Number(year),
            Number(month) - 1,
            Number(day),
            Number(hour),
            Number(minute),
            Number(second)
        );
        return Number.isNaN(parsedLocal.getTime()) ? null : parsedLocal;
    }

    const fallbackParsed = new Date(rawText);
    return Number.isNaN(fallbackParsed.getTime()) ? null : fallbackParsed;
}

function formatDisplayDate(value) {
    const timestamp = parseDisplayTimestamp(value);
    if (!timestamp) return "-";
    const month = displayMonthNames[timestamp.getMonth()] || "";
    return `${month} ${timestamp.getDate()}, ${timestamp.getFullYear()}`;
}

function formatDisplayTime(value) {
    const timestamp = parseDisplayTimestamp(value);
    if (!timestamp) return "-";
    const minuteText = String(timestamp.getMinutes()).padStart(2, "0");
    const suffix = timestamp.getHours() >= 12 ? "pm" : "am";
    const hour12 = timestamp.getHours() % 12 || 12;
    return `${hour12}:${minuteText}${suffix}`;
}

function formatDisplayDateTime(value) {
    const timestamp = parseDisplayTimestamp(value);
    if (!timestamp) return "-";
    return `${formatDisplayDate(timestamp)}, ${formatDisplayTime(timestamp)}`;
}

function formatControlValue(control) {
    if (!control) return "";
    if (control.id === "fish_line_y_frac_slider") {
        return Number(control.value).toFixed(2);
    }
    return control.value;
}

function updateValueChipFor(control) {
    if (!control || !control.id) return;
    const chip = document.querySelector(`[data-value-for="${control.id}"]`);
    if (!chip) return;
    chip.textContent = formatControlValue(control);
}

function updateAllValueChips() {
    document.querySelectorAll("[data-value-for]").forEach((chip) => {
        const control = byId(chip.dataset.valueFor);
        if (control) {
            updateValueChipFor(control);
        }
    });
}

function pulseElement(id, className = "panel-pulse") {
    const element = byId(id);
    if (!element) return;
    element.classList.remove(className);
    void element.offsetWidth;
    element.classList.add(className);
    window.setTimeout(() => element.classList.remove(className), 950);
}

function flashButton(button) {
    if (!button) return;
    button.classList.remove("is-complete");
    void button.offsetWidth;
    button.classList.add("is-complete");
    window.setTimeout(() => button.classList.remove("is-complete"), 1200);
}

async function withBusyButton(button, busyText, task) {
    if (!button || button.dataset.busy === "1") return;
    const originalText = button.textContent;
    button.dataset.busy = "1";
    button.disabled = true;
    button.classList.add("is-busy");
    if (busyText) {
        button.textContent = busyText;
    }
    try {
        return await task();
    } finally {
        button.textContent = originalText;
        button.disabled = false;
        button.dataset.busy = "0";
        button.classList.remove("is-busy");
    }
}

function showBanner(message, type = "success") {
    const banner = byId("banner");
    if (!banner) return;
    banner.textContent = message;
    banner.className = `banner ${type}`;
    banner.classList.remove("hidden");
    window.requestAnimationFrame(() => banner.classList.add("is-visible"));

    window.clearTimeout(showBanner.hideTimer);
    window.clearTimeout(showBanner.cleanupTimer);
    showBanner.hideTimer = window.setTimeout(() => {
        banner.classList.remove("is-visible");
        showBanner.cleanupTimer = window.setTimeout(() => {
            banner.classList.add("hidden");
        }, 240);
    }, 2800);
}

function closeConfirmModal(confirmed = false) {
    const modal = byId("confirm_modal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.setAttribute("aria-hidden", "true");
    if (confirmModalResolver) {
        const resolver = confirmModalResolver;
        confirmModalResolver = null;
        resolver(Boolean(confirmed));
    }
}

function openConfirmModal({
    title = "Are you sure?",
    message = "Please confirm this action.",
    confirmLabel = "Confirm",
    confirmClass = "ghost danger"
} = {}) {
    const modal = byId("confirm_modal");
    const titleNode = byId("confirm_modal_title");
    const messageNode = byId("confirm_modal_message");
    const confirmButton = byId("confirm_modal_confirm");
    if (!modal || !titleNode || !messageNode || !confirmButton) {
        return Promise.resolve(window.confirm(message));
    }
    titleNode.textContent = title;
    messageNode.textContent = message;
    confirmButton.textContent = confirmLabel;
    confirmButton.className = confirmClass;
    modal.classList.remove("hidden");
    modal.setAttribute("aria-hidden", "false");
    return new Promise((resolve) => {
        confirmModalResolver = resolve;
    });
}

function bindConfirmModal() {
    const modal = byId("confirm_modal");
    if (!modal) return;
    byId("confirm_modal_cancel")?.addEventListener("click", () => closeConfirmModal(false));
    byId("confirm_modal_confirm")?.addEventListener("click", () => closeConfirmModal(true));
    modal.addEventListener("click", (event) => {
        if (event.target instanceof HTMLElement && event.target.dataset.modalClose === "1") {
            closeConfirmModal(false);
        }
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !modal.classList.contains("hidden")) {
            closeConfirmModal(false);
        }
    });
}

function setStatusPill(id, online, onlineText = "Connected", offlineText = "Disconnected") {
    const badge = byId(id);
    if (!badge) return;
    badge.textContent = online ? onlineText : offlineText;
    badge.className = `status-pill ${online ? "online" : "offline"}`;
}

function serialStatus(ok) {
    const dot = byId("serial_status_dot");
    const text = byId("serial_status_text");
    const topStatus = document.querySelector(".top-status");
    if (dot && text) {
        dot.className = `status-dot ${ok ? "online" : "offline"}`;
        text.textContent = ok ? "Serial connected" : "Serial disconnected";
    }
    if (topStatus) {
        topStatus.classList.toggle("online", Boolean(ok));
    }
}

function updateRealtimeClock() {
    const dateNode = byId("realtime_date");
    const timeNode = byId("realtime_time");
    if (!dateNode && !timeNode) return;
    const now = new Date();
    if (dateNode) {
        dateNode.textContent = formatDisplayDate(now);
    }
    if (timeNode) {
        timeNode.textContent = formatDisplayTime(now);
    }
}

function syncModeButtons() {
    document.querySelectorAll("[data-resolution]").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.resolution === currentState?.resolution);
    });
    document.querySelectorAll("[data-quality]").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.quality === currentState?.quality);
    });
    document.querySelectorAll("[data-sharpness]").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.sharpness === currentState?.sharpness);
    });
}

function syncToggleButtons() {
    toggleButtonMap.forEach(({ id, stateKey, label }) => {
        const button = byId(id);
        if (!button) return;
        if (!button.dataset.baseLabel) {
            button.dataset.baseLabel = label || button.textContent.trim();
        }
        const active = Boolean(currentState?.[stateKey]);
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
        button.textContent = `${button.dataset.baseLabel} ${active ? "On" : "Off"}`;
    });
}

function updateConnectionSummary() {
    if (!currentState) return;
    setText("saved_port_badge", currentState.port);
    setText("saved_baud_badge", currentState.baud);
    setText(
        "auto_connect_state_label",
        currentState.auto_connect ? "Auto-connect on" : "Manual connect"
    );

    setStatusPill("settings_connection_badge", currentState.serial_ok, "Connected", "Disconnected");

    const note = byId("settings_connection_note");
    if (note) {
        if (currentState.serial_ok) {
            note.textContent = `Live on ${currentState.port} at ${currentState.baud} baud.`;
        } else if (currentState.auto_connect) {
            note.textContent = `Auto-connect is saved for the next app launch on ${currentState.port}.`;
        } else {
            note.textContent = "Save the profile to keep this port and baud, then enable startup auto-connect if needed.";
        }
    }
}

async function refreshState() {
    if (pageName === "login") return;
    try {
        currentState = await api("/api/stats");
        serialStatus(currentState.serial_ok);
        updateCommonState();
        if (pageName === "dashboard") updateDashboard();
        if (pageName === "settings") updateSettings();
        if (pageName === "history") updateHistorySummary();
        if (pageName === "device") updateDeviceRuntimeSummary(currentState);
        if (pageName === "pos") updatePosPage();
        if (pageName === "servo") {
            updateArduinoSummary();
            updateServoSettings();
        }
    } catch (error) {
        serialStatus(false);
    }
}

function updateCommonState() {
    if (!currentState) return;
    setText("port_readout", currentState.port);
    setText("baud_readout", currentState.baud);
    setText("dropped_frames", currentState.dropped_frames);
    setText("last_error", currentState.last_error || "-");
    setValueIfIdle("port_input", currentState.port);
    setValueIfIdle("baud_input", currentState.baud);
    setCheckedIfIdle("auto_connect_toggle", currentState.auto_connect);
    setStatusPill("sidebar_serial_badge", currentState.serial_ok, "Online", "Offline");
    setText("sidebar_port_value", currentState.port);

    setText("sidebar_baud_value", currentState.baud);
    setText("sidebar_profile_value", `${currentState.resolution} / ${currentState.quality}`);
    updateConnectionSummary();
}

function updateDashboard() {
    setText("today_total", currentState.today_total);
    setText("all_time_total", currentState.all_time_total);
    setText("rx_fps", currentState.rx_fps.toFixed(1));
    setText("view_fps", currentState.view_fps.toFixed(1));
    setText("fish_total_count", currentState.fish_total_count);
    setText("count_status", currentState.count_status);
    setText("count_started_at", formatDisplayDateTime(currentState.count_started_at));
    setText("last_count_at", formatDisplayDateTime(currentState.last_count_at));
    setText("fish_live_objects", currentState.fish_live_objects);
    setText("fish_small_count", currentState.fish_small_count);
    setText("fish_medium_count", currentState.fish_medium_count);
    setText("fish_large_count", currentState.fish_large_count);
    setText(
        "fish_size_counter_note",
        currentState.fish_size_calibrated
            ? `Active ranges: ${currentState.fish_size_summary}`
            : "Size labels need calibration."
    );
    setText("preview_summary", `Preview Boost ${currentState.preview_boost ? "ON" : "OFF"}`);
    setText("camera_mode_summary", `Paused ${currentState.paused ? "ON" : "OFF"}`);
    setText("resolution_pill", currentState.resolution);
    setText("quality_pill", currentState.quality);
    setText("fish_model_pill", currentState.fish_model_label || "Generic Fish");
    setText("frame_bytes_pill", `${currentState.last_bytes} bytes`);
    setText("brightness_pill", `${currentState.avg_brightness.toFixed(1)} avg light`);
    syncModeButtons();
    syncToggleButtons();
}

function formatCurrency(value) {
    return Number(value).toFixed(2);
}

function updatePosSummary() {
    const list = byId("pos_order_list");
    const totalItems = posOrderItems.reduce((acc, item) => acc + item.quantity, 0);
    const totalAmount = posOrderItems.reduce((acc, item) => acc + item.quantity * item.unit_price, 0);

    if (list) {
        list.innerHTML = "";
        if (posOrderItems.length) {
            posOrderItems.forEach((item, index) => {
                const li = document.createElement("li");
                const typeLabel = item.unit_type ? `${item.unit_type}` : "each";
                const sizeLabel = item.size ? ` (${item.size})` : "";
                li.textContent = `${item.name}${sizeLabel} × ${item.quantity} ${typeLabel} @ ₱${formatCurrency(item.unit_price)} = ₱${formatCurrency(
                    item.total_price
                )}`;
                const removeBtn = document.createElement("button");
                removeBtn.textContent = "Remove";
                removeBtn.className = "ghost";
                removeBtn.type = "button";
                removeBtn.addEventListener("click", () => {
                    posOrderItems.splice(index, 1);
                    updatePosSummary();
                });
                li.appendChild(removeBtn);
                list.appendChild(li);
            });
        } else {
            const empty = document.createElement("li");
            empty.textContent = "No items in order.";
            list.appendChild(empty);
        }
    }

    setText("pos_order_line_count", posOrderItems.length);
    setText("pos_order_items_count", totalItems);
    setText("pos_total_amount", formatCurrency(totalAmount));
}

function posAddOrderItem(name, quantity, unitPrice, unitType = "each", size = "") {
    name = String(name || "Fish").trim();
    if (!name) {
        showBanner("Item name cannot be empty.", "error");
        return false;
    }
    quantity = Number(quantity) || 0;
    unitPrice = Number(unitPrice) || 0;

    if (!(quantity > 0)) {
        showBanner("Quantity must be greater than 0.", "error");
        return false;
    }
    if (!(unitPrice > 0)) {
        showBanner("Unit price must be greater than 0.", "error");
        return false;
    }

    unitType = String(unitType || "each").trim();
    size = String(size || "").trim();

    posOrderItems.push({
        name,
        quantity,
        unit_price: unitPrice,
        unit_type: unitType,
        size,
        total_price: Number((quantity * unitPrice).toFixed(2)),
    });
    updatePosSummary();
    return true;
}

function updatePosLiveFishSummary() {
    const liveSummary = byId("pos_live_count_summary");
    if (!liveSummary || !currentState) return;
    liveSummary.textContent = `Live count: ${currentState.fish_total_count} total (S:${currentState.fish_small_count} M:${currentState.fish_medium_count} L:${currentState.fish_large_count})`;
    setText("pos_live_total", currentState.fish_total_count);
    setText("pos_live_size", `S:${currentState.fish_small_count} M:${currentState.fish_medium_count} L:${currentState.fish_large_count}`);
}

function formatPosUuid(id) {
    return `#${String(id || 0).padStart(5, "0")}`;
}

function setPosHistoryStatus(text) {
    setText("pos_history_status", text);
}

async function loadPosSales(reset = false) {
    const tbody = byId("pos_history_rows");
    if (!tbody) return;
    if (reset) {
        posHistoryPage = 1;
        posHistoryHasMore = true;
        tbody.innerHTML = "";
    }
    if (posHistoryLoading || !posHistoryHasMore) return;
    posHistoryLoading = true;
    setPosHistoryStatus("Loading...");

    try {
        const url = new URL("/api/pos_sales", window.location.origin);
        url.searchParams.set("page", posHistoryPage);
        url.searchParams.set("per_page", 10);
        if (posSearchQuery) url.searchParams.set("search", posSearchQuery);

        const payload = await api(url.pathname + "?" + url.searchParams.toString());
        if (reset) {
            tbody.innerHTML = "";
        }

        payload.items.forEach((item) => {
            const row = document.createElement("tr");
            row.innerHTML = `
                <td>${formatPosUuid(item.id)}</td>
                <td>${formatDisplayDateTime(item.created_at)}</td>
                <td>${item.payment_mode || "-"}</td>
                <td>${item.unit_type || "-"}</td>
                <td>${(item.items || []).length}</td>
                <td>₱${Number(item.total_amount || 0).toFixed(2)}</td>
                <td class="actions-cell">
                    <button class="ghost" data-pos-view="${item.id}">View</button>
                    <button class="ghost danger" data-pos-delete="${item.id}">Delete</button>
                </td>
            `;
            tbody.appendChild(row);
        });

        tbody.querySelectorAll("[data-pos-view]").forEach((button) => {
            if (button.dataset.boundView === "1") return;
            button.dataset.boundView = "1";
            button.addEventListener("click", async () => {
                const itemId = Number(button.dataset.posView);
                const selected = payload.items.find((item) => Number(item.id) === itemId);
                if (!selected) return;
                const lines = selected.items.map((it, idx) => `  ${idx + 1}. ${it.name} x ${it.quantity} ${it.unit_type || ""} @ ₱${Number(it.unit_price).toFixed(2)} = ₱${Number(it.total_price).toFixed(2)}`);
                const content = `UUID: ${formatPosUuid(selected.id)}\nDate: ${formatDisplayDateTime(selected.created_at)}\nMode: ${selected.payment_mode || "-"}\nUnit: ${selected.unit_type || "-"}\nSize: ${selected.size || "-"}\nTotal: ₱${Number(selected.total_amount || 0).toFixed(2)}\n\nItems:\n${lines.join("\n")}`;
                const modal = byId("pos_order_modal");
                const modalContent = byId("pos_order_modal_content");
                if (modal && modalContent) {
                    modalContent.textContent = content;
                    modal.classList.remove("hidden");
                    modal.setAttribute("aria-hidden", "false");
                }
            });
        });

        tbody.querySelectorAll("[data-pos-delete]").forEach((button) => {
            if (button.dataset.boundDelete === "1") return;
            button.dataset.boundDelete = "1";
            button.addEventListener("click", async () => {
                const saleId = Number(button.dataset.posDelete);
                const confirmed = await openConfirmModal({
                    title: "Delete POS Sale?",
                    message: `Remove sale ${formatPosUuid(saleId)} from history?`,
                    confirmLabel: "Delete"
                });
                if (!confirmed) return;
                await withBusyButton(button, "Deleting...", async () => {
                    const result = await api("/api/delete_pos_sale", { method: "POST", body: { pos_id: saleId } });
                    if (result.ok) {
                        showBanner("Sale deleted", "success");
                        await loadPosSales(true);
                    } else {
                        showBanner(result.message || "Delete failed", "error");
                    }
                });
            });
        });

        posHistoryPage += 1;
        posHistoryHasMore = payload.has_more;
        
        // Calculate totals and sync income cards
        const totalsResponse = await api("/api/pos_sales_totals");
        if (totalsResponse && totalsResponse.ok) {
            updatePosIncome({
                overall: Number(totalsResponse.overall_total || 0),
                today: Number(totalsResponse.today_total || 0),
                month: Number(totalsResponse.month_total || 0),
            });
        } else {
            const allRows = byId("pos_history_rows")?.querySelectorAll("tr") || [];
            const totalIncome = Array.from(allRows).reduce((acc, row) => {
                const amountCell = row.querySelector("td:nth-child(6)");
                if (amountCell) {
                    const amount = parseFloat(amountCell.textContent.replace("₱", "").trim());
                    return acc + (isNaN(amount) ? 0 : amount);
                }
                return acc;
            }, 0);
            updatePosIncome({overall: totalIncome, today: 0, month: 0});
        }
        
        const loadMore = byId("pos_history_load_more_btn");
        if (loadMore) loadMore.disabled = !posHistoryHasMore;
        setPosHistoryStatus(posHistoryHasMore ? `Page ${posHistoryPage - 1} loaded` : "All loaded");
    } catch (error) {
        showBanner(error.message || "Error loading POS history", "error");
        setPosHistoryStatus("Error loading history");
    } finally {
        posHistoryLoading = false;
    }
}

function initPosHistoryObserver() {
    const sentinel = byId("pos_history_sentinel");
    if (!sentinel) return;
    if (posHistoryObserver) {
        posHistoryObserver.disconnect();
    }
    posHistoryObserver = new IntersectionObserver(async (entries) => {
        if (entries[0].isIntersecting && posHistoryHasMore) {
            await loadPosSales();
        }
    }, { rootMargin: "150px" });
    posHistoryObserver.observe(sentinel);
}

function bindPosModal() {
    const modal = byId("pos_order_modal");
    const close = byId("pos_order_modal_close");
    if (!modal || !close) return;
    close.addEventListener("click", () => {
        modal.classList.add("hidden");
        modal.setAttribute("aria-hidden", "true");
    });
    modal.querySelectorAll("[data-modal-close]").forEach((item) => {
        item.addEventListener("click", () => {
            modal.classList.add("hidden");
            modal.setAttribute("aria-hidden", "true");
        });
    });
}

function updatePosIncome(snapshot = {}) {
    let overall = 0;
    let today = 0;
    let month = 0;

    if (Array.isArray(snapshot)) {
        overall = snapshot.reduce((acc, item) => acc + (Number(item.total_amount) || 0), 0);
    } else if (snapshot && typeof snapshot === "object") {
        overall = Number(snapshot.overall || snapshot.total || 0);
        today = Number(snapshot.today || 0);
        month = Number(snapshot.month || 0);
    }

    setText("pos_total_income", `₱${formatCurrency(overall)}`);
    setText("pos_today_income", `₱${formatCurrency(today)}`);
    setText("pos_month_income", `₱${formatCurrency(month)}`);
}

function updatePosPage() {
    updatePosSummary();
}

function updateServoStatus(dirty = false) {
    // Update status labels if they exist
    const statusText = dirty ? "Unsaved changes..." : "Saved & Configured";
    ["servo1_status", "servo2_status", "servo3_status"].forEach((id) => {
        const el = byId(id);
        if (!el) return;
        el.textContent = statusText;
        el.classList.toggle("is-dirty-text", dirty);
    });
}

function updateServoSettings() {
    if (!currentState) return;
    setValueIfIdle("servo1_open_angle", currentState.servo1_open_angle);
    setValueIfIdle("servo1_close_angle", currentState.servo1_close_angle);
    setValueIfIdle("servo1_open_ms", currentState.servo1_open_ms);
    setValueIfIdle("servo1_close_ms", currentState.servo1_close_ms);

    setValueIfIdle("servo2_open_angle", currentState.servo2_open_angle);
    setValueIfIdle("servo2_close_angle", currentState.servo2_close_angle);
    setValueIfIdle("servo2_open_ms", currentState.servo2_open_ms);
    setValueIfIdle("servo2_close_ms", currentState.servo2_close_ms);

    setValueIfIdle("servo3_open_angle", currentState.servo3_open_angle);
    setValueIfIdle("servo3_close_angle", currentState.servo3_close_angle);
    setValueIfIdle("servo3_open_ms", currentState.servo3_open_ms);
    setValueIfIdle("servo3_close_ms", currentState.servo3_close_ms);

    setCheckedIfIdle("servo_auto_move_detect", currentState.servo_auto_move_on_detect);
}

function updateArduinoSummary() {
    if (!currentState) return;
    setValueIfIdle("arduino_port_input", currentState.arduino_port);
    setValueIfIdle("arduino_baud_input", currentState.arduino_baud);
    setCheckedIfIdle("arduino_auto_connect_toggle", currentState.arduino_auto_connect);
    setStatusPill("arduino_status_badge", currentState.arduino_ok, "Connected", "Disconnected");

    const note = byId("arduino_connection_note");
    if (note) {
        if (currentState.arduino_ok) {
            note.textContent = `Arduino is live on ${currentState.arduino_port} at ${currentState.arduino_baud} baud.`;
        } else if (currentState.arduino_auto_connect) {
            note.textContent = `Auto-connect is saved for the next app launch on ${currentState.arduino_port}.`;
        } else {
            note.textContent = "Save the profile to keep this port and baud, then enable startup auto-connect if needed.";
        }
    }
}

function bindServoPage() {
    const autoDetect = byId("servo_auto_move_detect");
    const servoInputIds = [
        "servo1_open_angle", "servo1_close_angle", "servo1_open_ms", "servo1_close_ms",
        "servo2_open_angle", "servo2_close_angle", "servo2_open_ms", "servo2_close_ms",
        "servo3_open_angle", "servo3_close_angle", "servo3_open_ms", "servo3_close_ms"
    ];

    async function saveToServer() {
        try {
            const payload = {
                enabled: readChecked("servo_auto_move_detect", false),
                servo1_open_angle: readNumberValue("servo1_open_angle", 10),
                servo1_close_angle: readNumberValue("servo1_close_angle", 90),
                servo1_open_ms: readNumberValue("servo1_open_ms", 500),
                servo1_close_ms: readNumberValue("servo1_close_ms", 500),
                servo2_open_angle: readNumberValue("servo2_open_angle", 90),
                servo2_close_angle: readNumberValue("servo2_close_angle", 90),
                servo2_open_ms: readNumberValue("servo2_open_ms", 500),
                servo2_close_ms: readNumberValue("servo2_close_ms", 500),
                servo3_open_angle: readNumberValue("servo3_open_angle", 170),
                servo3_close_angle: readNumberValue("servo3_close_angle", 90),
                servo3_open_ms: readNumberValue("servo3_open_ms", 500),
                servo3_close_ms: readNumberValue("servo3_close_ms", 500),
            };
            const result = await api("/api/servo_auto", { method: "POST", body: payload });
            if (result.ok) {
                showBanner("Servo calibration saved to device", "success");
                clearDirtyInputs(servoInputIds);
                updateServoStatus(false);
            } else {
                showBanner(result.message || "Could not save servo calibration", "error");
            }
        } catch (err) {
            showBanner(err.message || "Could not save servo calibration", "error");
        }
    }

    servoInputIds.forEach((id) => {
        const el = byId(id);
        if (el) {
            el.addEventListener("input", () => {
                markInputDirty(id);
                updateServoStatus(true);
            });
        }
    });

    if (autoDetect) autoDetect.addEventListener("change", saveToServer);

    const saveBtn = byId("servo_save_btn");
    if (saveBtn) {
        saveBtn.addEventListener("click", async (event) => {
            event.preventDefault();
            await withBusyButton(saveBtn, "Saving...", saveToServer);
        });
    }

    const restoreBtn = byId("servo_restore_btn");
    if (restoreBtn) {
        restoreBtn.addEventListener("click", async (event) => {
            event.preventDefault();
            if (byId("servo1_open_angle")) byId("servo1_open_angle").value = 10;
            if (byId("servo1_close_angle")) byId("servo1_close_angle").value = 90;
            if (byId("servo1_open_ms")) byId("servo1_open_ms").value = 500;
            if (byId("servo1_close_ms")) byId("servo1_close_ms").value = 500;

            if (byId("servo2_open_angle")) byId("servo2_open_angle").value = 90;
            if (byId("servo2_close_angle")) byId("servo2_close_angle").value = 90;
            if (byId("servo2_open_ms")) byId("servo2_open_ms").value = 500;
            if (byId("servo2_close_ms")) byId("servo2_close_ms").value = 500;

            if (byId("servo3_open_angle")) byId("servo3_open_angle").value = 170;
            if (byId("servo3_close_angle")) byId("servo3_close_angle").value = 90;
            if (byId("servo3_open_ms")) byId("servo3_open_ms").value = 500;
            if (byId("servo3_close_ms")) byId("servo3_close_ms").value = 500;

            await saveToServer();
            showBanner("Servo calibration restored to defaults.", "success");
        });
    }

    // Pass the delay_ms as a parameter since the global input was removed
    const sendServoCommand = async (angle, ms) => {
        try {
            const result = await api("/api/servo_command", {
                angle: angle,
                delay_ms: ms
            });
            if (result.ok) {
                showBanner(`Servo moved to ${angle}°`, "success");
            } else {
                showBanner(result.message || "Servo command failed", "error");
            }
        } catch (error) {
            showBanner(error.message || "Servo command failed", "error");
        }
    };

    // Grab the new HTML button IDs
    const testServo1 = byId("servo_test_servo1");
    const testServo2 = byId("servo_test_servo2");
    const testServo3 = byId("servo_test_servo3");
    const testCenter = byId("servo_test_center");

    // Bind them using the mapped "open" angles and delays
    if (testServo1) {
        testServo1.addEventListener("click", async (event) => {
            await withBusyButton(event.currentTarget, "Testing...", async () => 
                await sendServoCommand(readNumberValue("servo1_open_angle", 10), readNumberValue("servo1_open_ms", 500))
            );
        });
    }
    if (testServo2) {
        testServo2.addEventListener("click", async (event) => {
            await withBusyButton(event.currentTarget, "Testing...", async () => 
                await sendServoCommand(readNumberValue("servo2_open_angle", 90), readNumberValue("servo2_open_ms", 500))
            );
        });
    }
    if (testServo3) {
        testServo3.addEventListener("click", async (event) => {
            await withBusyButton(event.currentTarget, "Testing...", async () => 
                await sendServoCommand(readNumberValue("servo3_open_angle", 170), readNumberValue("servo3_open_ms", 500))
            );
        });
    }
    if (testCenter) {
        testCenter.addEventListener("click", async (event) => {
            await withBusyButton(event.currentTarget, "Centering...", async () => await sendServoCommand(90, 500));
        });
    }

    const ledToggleButton = byId("servo_led_toggle");
    if (ledToggleButton) {
        ledToggleButton.textContent = camLedIsOn ? "LED: ON (toggle)" : "LED: OFF (toggle)";
        ledToggleButton.addEventListener("click", async (event) => {
            await withBusyButton(event.currentTarget, "Switching...", async () => {
                if (camLedIsOn) {
                    const result = await postAction("/api/led_control", { action: "OFF" }, "Servo LED off");
                    if (result && result.ok) {
                        camLedIsOn = false;
                        ledToggleButton.textContent = "LED: OFF (toggle)";
                    }
                } else {
                    const result = await postAction("/api/led_control", { action: "ON" }, "Servo LED on");
                    if (result && result.ok) {
                        camLedIsOn = true;
                        ledToggleButton.textContent = "LED: ON (toggle)";
                    }
                }
            });
        });
    }
    
    bindClick("arduino_save_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Saving...", async () => {
            await postAction("/api/save_arduino_settings", {
                port: String(readInputValue("arduino_port_input", currentState?.arduino_port || "COM7")).trim(),
                baud: Number(readInputValue("arduino_baud_input", currentState?.arduino_baud || 115200)),
                auto_connect: readChecked("arduino_auto_connect_toggle", currentState?.arduino_auto_connect || false),
                connect_now: true
            });
            flashButton(button);
        });
    });

    bindClick("arduino_connect_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Connecting...", async () => {
            await postAction("/api/connect_arduino", {
                port: String(readInputValue("arduino_port_input", currentState?.arduino_port || "COM7")).trim(),
                baud: Number(readInputValue("arduino_baud_input", currentState?.arduino_baud || 115200))
            });
            flashButton(button);
        });
    });

    bindClick("arduino_disconnect_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Disconnecting...", async () => {
            await postAction("/api/disconnect_arduino", {}, "Arduino disconnected");
            flashButton(button);
        });
    });

    updateServoSettings();
    updateArduinoSummary();
    updateServoStatus(false);
}

function clearPosOrder() {
    posOrderItems = [];
    updatePosSummary();
}

function bindPosEvents() {
    const addButton = byId("pos_add_button");
    if (addButton) {
        addButton.addEventListener("click", () => {
            const itemName = readInputValue("pos_item_input", "Fish");
            const unitType = readInputValue("pos_unit_type", "each");
            const paymentMode = readInputValue("pos_payment_mode", "cash");
            const size = readInputValue("pos_size_select", "");
            const quantity = Number(readInputValue("pos_qty_input", 1));
            const price = Number(readInputValue("pos_price_input", "0"));

            if (!(quantity > 0)) {
                showBanner("Quantity must be greater than 0.", "error");
                return;
            }
            if (!(price > 0)) {
                showBanner("Price must be greater than 0.", "error");
                return;
            }

            const result = posAddOrderItem(itemName, quantity, price, unitType, size);
            if (result) {
                byId("pos_item_input").value = "";
                byId("pos_qty_input").value = "1";
                byId("pos_price_input").value = "0.00";
                byId("pos_size_select").value = "";
                byId("pos_item_input").focus();
            }
            if (paymentMode) {
                byId("pos_payment_mode").value = paymentMode;
            }
        });
    }

    const addFishCountButton = byId("pos_add_fish_count_button");
    if (addFishCountButton) {
        addFishCountButton.addEventListener("click", () => {
            if (!currentState) return;
            const fishCount = currentState.fish_total_count || 0;
            const fishPrice = Number(readInputValue("pos_price_input", "0"));
            if (fishCount <= 0) {
                showBanner("No fish count available to add.", "error");
                return;
            }
            posAddOrderItem("Live Fish", fishCount, fishPrice);
        });
    }

    const clearButton = byId("pos_clear_button");
    if (clearButton) {
        clearButton.addEventListener("click", () => {
            clearPosOrder();
        });
    }

    const checkoutButton = byId("pos_checkout_button");
    if (checkoutButton) {
        checkoutButton.addEventListener("click", async () => {
            if (!posOrderItems.length) {
                showBanner("Add items before checkout.", "error");
                return;
            }

            const invalidItem = posOrderItems.find((item) => !item.name || !(item.quantity > 0) || !(item.unit_price > 0));
            if (invalidItem) {
                showBanner("All items must have a valid name, quantity, and unit price.", "error");
                return;
            }

            await withBusyButton(checkoutButton, "Saving...", async () => {
                try {
                    const totalAmount = posOrderItems.reduce((acc, item) => acc + item.total_price, 0);
                    const totalQuantity = posOrderItems.reduce((acc, item) => acc + item.quantity, 0);
                    const paymentMode = readInputValue("pos_payment_mode", "cash");
                    const info = await api("/api/pos_sale", {
                        method: "POST",
                        body: {
                            items: posOrderItems,
                            unit_type: posOrderItems[0]?.unit_type || "each",
                            size: posOrderItems[0]?.size || "",
                            payment_mode: paymentMode,
                            quantity: totalQuantity,
                            unit_price: posOrderItems[0]?.unit_price || 0,
                            total_amount: totalAmount,
                            currency: "PHP",
                        },
                    });
                    if (info && info.ok) {
                        showBanner("Checkout complete and saved.", "success");
                        clearPosOrder();
                        await loadPosSales(true);
                    } else {
                        showBanner(info.message || "Checkout failed.", "error");
                    }
                } catch (error) {
                    showBanner(error.message || "Checkout error.", "error");
                }
            });
        });
    }

    const searchInput = byId("pos_search_input");
    if (searchInput) {
        searchInput.addEventListener("input", debounce(async (event) => {
            posSearchQuery = String(event.target.value || "").trim();
            await loadPosSales(true);
        }, 250));
    }

    const loadMoreBtn = byId("pos_history_load_more_btn");
    if (loadMoreBtn) {
        loadMoreBtn.addEventListener("click", async () => {
            await loadPosSales();
        });
    }

    bindPosModal();
}

function updateSettings() {
    setValueIfIdle("brightness_slider", currentState.brightness);
    setValueIfIdle("contrast_slider", currentState.contrast);
    setValueIfIdle("saturation_slider", currentState.saturation);
    setValueIfIdle("denoise_slider", currentState.denoise);
    setValueIfIdle("target_brightness_slider", Math.round(currentState.target_brightness));
    setValueIfIdle("fish_min_area_slider", currentState.fish_min_area);
    setValueIfIdle("fish_threshold_slider", currentState.fish_threshold);
    setValueIfIdle("fish_line_y_frac_slider", currentState.fish_line_y_frac);
    setValueIfIdle("view_scale_select", String(currentState.view_scale));
    setValueIfIdle("grayscale_select", currentState.grayscale ? "1" : "0");
    setValueIfIdle("fish_model_select", currentState.fish_model);
    setValueIfIdle("fish_ruler_length_cm_input", currentState.fish_ruler_length_cm);
    setValueIfIdle("fish_ruler_span_px_input", currentState.fish_ruler_span_px);
    setValueIfIdle("fish_small_max_cm_input", currentState.fish_small_max_cm);
    setValueIfIdle("fish_medium_max_cm_input", currentState.fish_medium_max_cm);
    setValueIfIdle("fish_large_reference_cm_input", currentState.fish_large_reference_cm);
    setText("settings_serial_state_card", currentState.serial_ok ? "Connected" : "Disconnected");
    setText("settings_serial_detail", `${currentState.port} at ${currentState.baud} baud`);
    setText("settings_profile_card", `${currentState.resolution} / ${currentState.quality}`);
    setText("settings_sharpness_detail", `${currentState.sharpness} sharpness`);
    setText("settings_resolution_pill", currentState.resolution);
    setText("settings_quality_pill", currentState.quality);
    setText("settings_sharpness_pill", currentState.sharpness);
    setText("settings_detect_pill", `Detection ${currentState.fish_detect ? "On" : "Off"}`);
    setText("settings_auto_light_pill", `Auto light ${currentState.auto_lighting ? "On" : "Off"}`);
    setText("settings_preview_pill", `Preview boost ${currentState.preview_boost ? "On" : "Off"}`);
    setText("settings_fish_model_pill", currentState.fish_model_label || "Generic Fish");
    setText(
        "fish_model_note",
        currentState.fish_model === "my_model_fish"
            ? (
                currentState.fish_model_ready
                    ? `My Fish Model is active and using the local YOLO detector path for belt counting.`
                    : "My Fish Model is active, but the local model is not ready, so detection is falling back to motion tracking."
            )
            : currentState.fish_model === "test_anything"
            ? (
                currentState.fish_model_ready
                    ? `Test Anything is active and will count detected objects from the YOLO general detector.`
                    : "Test Anything is active, but the YOLO test model is not ready, so detection is falling back to motion tracking."
            )
            : "Choose the fish model saved with this runtime profile, presets, and session history."
    );
    setText(
        "fish_size_calibration_pill",
        currentState.fish_size_calibrated ? "Calibration saved" : "Calibration off"
    );
    setText("fish_size_small_pill", `Small <= ${Number(currentState.fish_small_max_cm).toFixed(1)} cm`);
    setText("fish_size_medium_pill", `Medium <= ${Number(currentState.fish_medium_max_cm).toFixed(1)} cm`);
    setText("fish_size_large_pill", `Large > ${Number(currentState.fish_medium_max_cm).toFixed(1)} cm`);
    setText(
        "fish_size_large_sample_pill",
        Number(currentState.fish_large_reference_cm) > Number(currentState.fish_medium_max_cm)
            ? `Large sample ${Number(currentState.fish_large_reference_cm).toFixed(1)} cm`
            : "Large sample not set"
    );
    setText(
        "fish_size_note",
        currentState.fish_size_calibrated
            ? `Saved belt scale: ${Number(currentState.fish_ruler_length_cm).toFixed(1)} cm ruler = ${Number(currentState.fish_ruler_span_px).toFixed(1)} px at ${currentState.fish_ruler_resolution}. Keep the ruler and fish on the same conveyor lane. ${currentState.fish_size_summary}.`
            : "Example: if 10 cm on a ruler placed on the belt covers 82 pixels in the current frame, enter 10 and 82. Re-save calibration after changing camera angle, height, zoom, or resolution."
    );

    const automationFeatures = [];
    if (currentState.auto_connect) automationFeatures.push("startup connect");
    if (currentState.auto_lighting) automationFeatures.push("auto light");
    if (currentState.fish_detect) automationFeatures.push("detection");
    if (currentState.fish_size_calibrated) automationFeatures.push("size labels");
    setText("settings_automation_card", automationFeatures.length ? "Enabled" : "Manual");
    setText(
        "settings_automation_detail",
        automationFeatures.length ? automationFeatures.join(", ") : "No assist features enabled"
    );
    setText("settings_preset_total", `${currentState.presets_count} saved`);
    updateAllValueChips();
    syncModeButtons();
    syncToggleButtons();
}

function updateDeviceRuntimeSummary(data) {
    if (!data) return;
    const serialConnected = Boolean(data.serial_connected ?? data.serial_ok);
    setStatusPill("device_serial_badge", serialConnected, "Connected", "Disconnected");
    setText("device_port_value", data.port || "-");
    setText("device_baud_value", data.baud || "-");
    setText(
        "device_profile_value",
        data.resolution && data.quality ? `${data.resolution} / ${data.quality}` : "-"
    );

    setText("device_count_status_value", data.count_status || "-");
    setText("device_last_error", data.last_error || "-");

    const frameBytes = data.frame_bytes ?? data.last_bytes;
    setText("device_frame_bytes_value", Number.isFinite(frameBytes) ? `${frameBytes} bytes` : "-");

    const runtimeNote = byId("device_runtime_note");
    if (runtimeNote) {
        if (serialConnected) {
            runtimeNote.textContent = `Connected on ${data.port} and ready for ${data.resolution || "camera"} capture.`;
        } else if (data.last_error) {
            runtimeNote.textContent = `Serial is disconnected. Last error: ${data.last_error}`;
        } else {
            runtimeNote.textContent = "Serial is currently disconnected, but runtime information is still available.";
        }
    }
}

function updateHistorySummary() {
    setText("history_rows_total", currentState.history_rows);
    setText("today_total_history", currentState.today_total);
    setText("all_time_history", currentState.all_time_total);
    setText("count_status_history", currentState.count_status);
}

function syncFishMeasureButtons() {
    document.querySelectorAll(".measure-btn").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.measureTarget === fishCalibrationState.mode);
    });
}

function setFishMeasurementMessage(statusText, noteText) {
    fishCalibrationState.lastStatusText = statusText;
    fishCalibrationState.lastNoteText = noteText;
    setText("fish_size_measure_status", statusText);
    setText("fish_size_measure_note", noteText);
}

function updateFishMeasurementPrompt() {
    if (!fishCalibrationState.mode) {
        setFishMeasurementMessage(
            fishCalibrationState.previewReady
                ? "Choose a measurement, then click two points."
                : "Refresh a frame, choose a mode, then click two points.",
            "Use a still frame for accurate clicks. Two clicks place the start and end points for the selected size."
        );
        return;
    }

    const config = fishMeasureConfig[fishCalibrationState.mode];
    if (!config) return;
    if (!fishCalibrationState.previewReady) {
        setFishMeasurementMessage(
            `${config.label}: preview needed`,
            "Refresh the camera frame first so your clicks land on the latest image."
        );
        return;
    }
    if (!fishCalibrationState.points.length) {
        setFishMeasurementMessage(`${config.label}: click the start point.`, config.help);
        return;
    }
    if (fishCalibrationState.points.length === 1) {
        setFishMeasurementMessage(
            `${config.label}: click the end point.`,
            `Start point placed. ${config.help}`
        );
        return;
    }
    if (fishCalibrationState.lastStatusText && fishCalibrationState.lastNoteText) {
        setFishMeasurementMessage(fishCalibrationState.lastStatusText, fishCalibrationState.lastNoteText);
        return;
    }
    setFishMeasurementMessage(`${config.label} measured.`, config.help);
}

function renderFishPreviewOverlay() {
    const overlay = byId("fish_size_preview_overlay");
    const line = byId("fish_preview_line");
    const pointA = byId("fish_preview_point_a");
    const pointB = byId("fish_preview_point_b");
    if (!overlay || !line || !pointA || !pointB) return;

    if (!fishCalibrationState.points.length) {
        overlay.classList.remove("is-active");
        line.style.opacity = "0";
        pointA.style.opacity = "0";
        pointB.style.opacity = "0";
        return;
    }

    const start = fishCalibrationState.points[0];
    const end = fishCalibrationState.points[1] || fishCalibrationState.points[0];
    overlay.classList.add("is-active");
    line.setAttribute("x1", start.xPct.toFixed(2));
    line.setAttribute("y1", start.yPct.toFixed(2));
    line.setAttribute("x2", end.xPct.toFixed(2));
    line.setAttribute("y2", end.yPct.toFixed(2));
    line.style.opacity = fishCalibrationState.points.length > 1 ? "1" : "0";
    pointA.setAttribute("cx", start.xPct.toFixed(2));
    pointA.setAttribute("cy", start.yPct.toFixed(2));
    pointA.style.opacity = "1";
    pointB.setAttribute("cx", end.xPct.toFixed(2));
    pointB.setAttribute("cy", end.yPct.toFixed(2));
    pointB.style.opacity = fishCalibrationState.points.length > 1 ? "1" : "0";
}

function clearFishCalibrationPoints() {
    fishCalibrationState.points = [];
    fishCalibrationState.lastPixels = 0;
    fishCalibrationState.lastLengthCm = 0;
    fishCalibrationState.lastStatusText = "";
    fishCalibrationState.lastNoteText = "";
    setText("fish_size_last_pixels", "0.0 px");
    setText("fish_size_last_length", "-");
    renderFishPreviewOverlay();
    updateFishMeasurementPrompt();
}

function setFishCalibrationMode(mode) {
    fishCalibrationState.mode = fishMeasureConfig[mode] ? mode : "";
    fishCalibrationState.points = [];
    fishCalibrationState.lastPixels = 0;
    fishCalibrationState.lastLengthCm = 0;
    fishCalibrationState.lastStatusText = "";
    fishCalibrationState.lastNoteText = "";
    setText("fish_size_last_pixels", "0.0 px");
    setText("fish_size_last_length", "-");
    syncFishMeasureButtons();
    renderFishPreviewOverlay();
    updateFishMeasurementPrompt();
}

function refreshFishSizePreview() {
    const image = byId("fish_size_preview_img");
    const emptyState = byId("fish_size_preview_empty");
    if (!image || !emptyState) return;

    fishCalibrationState.previewReady = false;
    image.classList.remove("is-visible");
    emptyState.classList.remove("hidden");
    emptyState.textContent = "Loading camera frame...";
    updateFishMeasurementPrompt();

    image.onload = () => {
        fishCalibrationState.previewReady = true;
        image.classList.add("is-visible");
        emptyState.classList.add("hidden");
        updateFishMeasurementPrompt();
    };
    image.onerror = () => {
        fishCalibrationState.previewReady = false;
        image.classList.remove("is-visible");
        emptyState.classList.remove("hidden");
        emptyState.textContent = "No camera frame is available yet. Connect the camera and refresh the frame again.";
        updateFishMeasurementPrompt();
    };
    image.src = `/snapshot.jpg?ts=${Date.now()}`;
}

function applyMeasuredCalibrationValue(inputId, value) {
    const input = byId(inputId);
    if (!input) return;
    input.value = Number(value).toFixed(1);
    markInputDirty(inputId);
}

function applyFishMeasurement() {
    const config = fishMeasureConfig[fishCalibrationState.mode];
    if (!config || fishCalibrationState.points.length < 2) return;

    const [start, end] = fishCalibrationState.points;
    const pixelSpan = Math.hypot(end.xPx - start.xPx, end.yPx - start.yPx);
    fishCalibrationState.lastPixels = pixelSpan;
    setText("fish_size_last_pixels", formatPixels(pixelSpan));

    if (fishCalibrationState.mode === "ruler") {
        applyMeasuredCalibrationValue(config.inputId, pixelSpan);
        fishCalibrationState.lastLengthCm = 0;
        setText("fish_size_last_length", formatPixels(pixelSpan));
        setFishMeasurementMessage(
            "Ruler measured.",
            `Ruler span captured at ${formatPixels(pixelSpan)}. Enter the real ruler length in centimeters, then measure your Small, Medium, and Large fish samples.`
        );
        return;
    }

    const rulerLengthCm = readNumberValue("fish_ruler_length_cm_input", 0);
    const rulerSpanPx = readNumberValue("fish_ruler_span_px_input", 0);
    if (rulerLengthCm <= 0 || rulerSpanPx <= 0) {
        fishCalibrationState.lastLengthCm = 0;
        setText("fish_size_last_length", "Need ruler");
        setFishMeasurementMessage(
            `${config.label} measured in pixels.`,
            `Measured ${formatPixels(pixelSpan)}. Measure the ruler first, or enter the ruler length and span before saving fish sizes.`
        );
        return;
    }

    const lengthCm = (pixelSpan / rulerSpanPx) * rulerLengthCm;
    fishCalibrationState.lastLengthCm = lengthCm;
    setText("fish_size_last_length", formatCentimeters(lengthCm));
    applyMeasuredCalibrationValue(config.inputId, lengthCm);

    let note = `${config.label} captured at ${formatCentimeters(lengthCm)} from ${formatPixels(pixelSpan)}. Save when the range looks right.`;
    if (fishCalibrationState.mode === "small") {
        const mediumValue = readNumberValue("fish_medium_max_cm_input", 0);
        if (mediumValue > 0 && lengthCm >= mediumValue) {
            note += " Medium must stay larger than Small before saving.";
        }
    }
    if (fishCalibrationState.mode === "medium") {
        const smallValue = readNumberValue("fish_small_max_cm_input", 0);
        if (smallValue > 0 && lengthCm <= smallValue) {
            note += " Medium should be larger than Small before saving.";
        }
    }
    if (fishCalibrationState.mode === "large") {
        const mediumValue = readNumberValue("fish_medium_max_cm_input", 0);
        if (mediumValue > 0 && lengthCm <= mediumValue) {
            note += " This Large sample should be bigger than the Medium max before saving.";
        }
    }

    setFishMeasurementMessage(`${config.label} measured.`, note);
}

function handleFishPreviewClick(event) {
    const image = event.currentTarget;
    if (!fishCalibrationState.previewReady || !image.naturalWidth || !image.naturalHeight) {
        showBanner("Refresh the calibration frame first.", "error");
        return;
    }
    if (!fishCalibrationState.mode) {
        showBanner("Choose Measure Ruler, Small, Medium, or Large first.", "error");
        return;
    }

    const rect = image.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const xRatio = clampNumber((event.clientX - rect.left) / rect.width, 0, 1);
    const yRatio = clampNumber((event.clientY - rect.top) / rect.height, 0, 1);
    const point = {
        xPct: xRatio * 100,
        yPct: yRatio * 100,
        xPx: xRatio * image.naturalWidth,
        yPx: yRatio * image.naturalHeight
    };

    if (fishCalibrationState.points.length >= 2) {
        fishCalibrationState.points = [point];
    } else {
        fishCalibrationState.points.push(point);
    }

    renderFishPreviewOverlay();
    if (fishCalibrationState.points.length === 2) {
        applyFishMeasurement();
    } else {
        updateFishMeasurementPrompt();
    }
}

function bindFishCalibrationTool() {
    fishCalibrationInputIds.forEach((id) => {
        const input = byId(id);
        if (!input) return;
        input.addEventListener("input", () => markInputDirty(id));
    });

    document.querySelectorAll(".measure-btn").forEach((button) => {
        button.addEventListener("click", () => {
            setFishCalibrationMode(button.dataset.measureTarget);
        });
    });

    bindClick("refresh_fish_size_preview_btn", () => {
        refreshFishSizePreview();
    });
    bindClick("clear_fish_size_points_btn", () => {
        clearFishCalibrationPoints();
    });

    const previewImage = byId("fish_size_preview_img");
    if (previewImage) {
        previewImage.addEventListener("click", handleFishPreviewClick);
    }

    syncFishMeasureButtons();
    renderFishPreviewOverlay();
    updateFishMeasurementPrompt();
    refreshFishSizePreview();
}

async function postAction(path, body, successMessage) {
    try {
        const result = await api(path, { method: "POST", body });
        if (successMessage) showBanner(successMessage, "success");
        else if (result.message) showBanner(result.message, "success");
        await refreshState();
        return result;
    } catch (error) {
        showBanner(error.message, "error");
        throw error;
    }
}

function bindClick(id, handler) {
    const element = byId(id);
    if (element) {
        element.addEventListener("click", handler);
    }
}

function bindCommonButtons() {
    bindClick("save_connection_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Saving...", async () => {
            await postAction("/api/save_connection_settings", {
                port: String(readInputValue("port_input", currentState?.port || "COM6")).trim(),
                baud: Number(readInputValue("baud_input", currentState?.baud || 2000000)),
                auto_connect: readChecked("auto_connect_toggle", currentState?.auto_connect || false),
                connect_now: true
            });
            pulseElement("connection_save_panel");
            flashButton(button);
        });
    });

    bindClick("connect_serial_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Connecting...", async () => {
            await postAction("/api/connect_serial", {
                port: String(readInputValue("port_input", currentState?.port || "COM6")).trim(),
                baud: Number(readInputValue("baud_input", currentState?.baud || 2000000))
            });
            flashButton(button);
        });
    });

    bindClick("disconnect_serial_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Disconnecting...", async () => {
            await postAction("/api/disconnect_serial", {}, "Serial disconnected");
            flashButton(button);
        });
    });

    bindClick("toggle_detect_btn", async () => {
        await postAction("/api/set_fish_detect", { enabled: !currentState?.fish_detect });
    });
    bindClick("auto_calibrate_btn", async () => {
        const result = await postAction("/api/auto_calibrate", {});
        showBanner(`Auto calibrated: ${result.profile}`, "success");
    });
    bindClick("snapshot_btn", () => {
        window.open(`/snapshot.jpg?ts=${Date.now()}`, "_blank");
    });
    bindClick("start_count_btn", async () => {
        await postAction("/api/start_count", {});
    });
    bindClick("stop_count_btn", async () => {
        await postAction("/api/stop_count", {});
    });
    bindClick("resume_count_btn", async () => {
        await postAction("/api/resume_count", {});
    });
    bindClick("save_count_btn", async () => {
        await postAction("/api/save_count", {}, "Count saved to database");
    });
    bindClick("toggle_preview_btn", async () => {
        await postAction("/api/set_preview_boost", { enabled: !currentState?.preview_boost });
    });
    bindClick("toggle_auto_light_btn", async () => {
        await postAction("/api/set_auto_lighting", { enabled: !currentState?.auto_lighting });
    });
    const camLedToggleButton = byId("cam_led_toggle_btn");
    if (camLedToggleButton) {
        camLedToggleButton.textContent = camLedIsOn ? "LED: ON (toggle)" : "LED: OFF (toggle)";
    }

    bindClick("cam_led_toggle_btn", async () => {
        if (camLedIsOn) {
            const result = await postAction("/api/led_control", { action: "OFF" }, "Camera LED turned off");
            if (result && result.ok) {
                camLedIsOn = false;
                if (camLedToggleButton) camLedToggleButton.textContent = "LED: OFF (toggle)";
            }
        } else {
            const result = await postAction("/api/led_control", { action: "ON" }, "Camera LED turned on");
            if (result && result.ok) {
                camLedIsOn = true;
                if (camLedToggleButton) camLedToggleButton.textContent = "LED: ON (toggle)";
            }
        }
    });
    bindClick("reset_fish_count_btn", async () => {
        await postAction("/api/reset_fish_count", {}, "Fish count reset");
    });
    bindClick("save_fish_size_btn", async (event) => {
        const button = event.currentTarget;
        await withBusyButton(button, "Saving...", async () => {
            try {
                await api("/api/save_fish_size_calibration", {
                    method: "POST",
                    body: {
                        ruler_length_cm: readNumberValue("fish_ruler_length_cm_input", currentState?.fish_ruler_length_cm || 0),
                        ruler_span_px: readNumberValue("fish_ruler_span_px_input", currentState?.fish_ruler_span_px || 0),
                        small_max_cm: readNumberValue("fish_small_max_cm_input", currentState?.fish_small_max_cm || 0),
                        medium_max_cm: readNumberValue("fish_medium_max_cm_input", currentState?.fish_medium_max_cm || 0),
                        large_reference_cm: readNumberValue("fish_large_reference_cm_input", currentState?.fish_large_reference_cm || 0)
                    }
                });
                clearDirtyInputs(fishCalibrationInputIds);
                showBanner("Fish size calibration saved", "success");
                await refreshState();
                pulseElement("fish_size_calibration_panel");
                flashButton(button);
            } catch (error) {
                showBanner(error.message, "error");
                throw error;
            }
        });
    });
    bindClick("save_preset_btn", async () => {
        const name = (byId("preset_name_input")?.value || "").trim();
        if (!name) return showBanner("Enter a preset name first.", "error");
        await postAction("/api/save_preset", { name }, "Preset saved");
        await loadPresets();
    });
    bindClick("load_preset_btn", async () => {
        const name = byId("preset_list")?.value || "";
        if (!name) return;
        await postAction("/api/load_preset", { name }, "Preset loaded");
    });
    bindClick("delete_preset_btn", async () => {
        const name = byId("preset_list")?.value || "";
        if (!name) return;
        const confirmed = await openConfirmModal({
            title: "Delete Preset?",
            message: `Delete preset "${name}"? This cannot be undone.`,
            confirmLabel: "Delete"
        });
        if (!confirmed) return;
        await postAction("/api/delete_preset", { name }, "Preset deleted");
        await loadPresets();
    });
    bindClick("history_load_more_btn", async () => {
        await loadFishHistory();
    });
}

function bindLogoutConfirmation() {
    const logoutForm = byId("logout_form");
    if (!logoutForm) return;
    logoutForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const confirmed = await openConfirmModal({
            title: "Logout?",
            message: "Are you sure you want to log out of Fish Monitor?",
            confirmLabel: "Logout"
        });
        if (confirmed) {
            logoutForm.submit();
        }
    });
}

function bindModeButtons() {
    document.querySelectorAll("[data-resolution]").forEach((button) => {
        button.addEventListener("click", async () => {
            await postAction("/api/set_resolution", { resolution: button.dataset.resolution });
        });
    });
    document.querySelectorAll("[data-quality]").forEach((button) => {
        button.addEventListener("click", async () => {
            await postAction("/api/set_quality", { quality: button.dataset.quality });
        });
    });
    document.querySelectorAll("[data-sharpness]").forEach((button) => {
        button.addEventListener("click", async () => {
            await postAction("/api/set_sharpness", { sharpness: button.dataset.sharpness });
        });
    });
}

function bindSliderGroup() {
    document
        .querySelectorAll("[data-setting], [data-fish-setting], #target_brightness_slider")
        .forEach((control) => {
            control.addEventListener("input", () => updateValueChipFor(control));
        });

    document.querySelectorAll("[data-setting]").forEach((slider) => {
        slider.addEventListener("change", async () => {
            await postAction("/api/set_setting", {
                name: slider.dataset.setting,
                value: Number(slider.value)
            });
        });
    });

    document.querySelectorAll("[data-fish-setting]").forEach((slider) => {
        slider.addEventListener("change", async () => {
            await postAction("/api/set_fish_setting", {
                name: slider.dataset.fishSetting,
                value: Number(slider.value)
            });
        });
    });

    const targetBrightness = byId("target_brightness_slider");
    if (targetBrightness) {
        targetBrightness.addEventListener("change", async () => {
            await postAction("/api/set_target_brightness", { value: Number(targetBrightness.value) });
        });
    }

    const viewScale = byId("view_scale_select");
    if (viewScale) {
        viewScale.addEventListener("change", async () => {
            await postAction("/api/set_scale", { view_scale: Number(viewScale.value) });
        });
    }

    const grayscale = byId("grayscale_select");
    if (grayscale) {
        grayscale.addEventListener("change", async () => {
            await postAction("/api/set_grayscale", { grayscale: grayscale.value === "1" });
        });
    }

    const fishModel = byId("fish_model_select");
    if (fishModel) {
        fishModel.addEventListener("change", async () => {
            await postAction(
                "/api/set_fish_model",
                { fish_model: fishModel.value },
                "Fish model updated"
            );
        });
    }
}

async function loadPresets() {
    const select = byId("preset_list");
    if (!select) return;

    const previousValue = select.value;
    const payload = await api("/api/presets");
    select.innerHTML = "";

    if (!payload.presets.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "No presets saved yet";
        select.appendChild(option);
        return;
    }

    payload.presets.forEach((name) => {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        select.appendChild(option);
    });

    if (payload.presets.includes(previousValue)) {
        select.value = previousValue;
    }
}

async function loadFishHistory(reset = false) {
    const tbody = byId("history_rows");
    if (!tbody) return;
    if (reset) {
        historyPage = 0;
        historyHasMore = true;
        tbody.innerHTML = "";
    }
    if (historyLoading || !historyHasMore) return;
    historyLoading = true;
    try {
        const nextPage = historyPage + 1;
        const payload = await api(`/api/fish_history?page=${nextPage}&per_page=12`);
        payload.items.forEach((item) => {
            const row = document.createElement("tr");
            row.innerHTML = `
                <td>${item.id}</td>
                <td>${formatDisplayDateTime(item.started_at)}</td>
                <td>${item.status}</td>
                <td>${item.fish_model_label || "Generic Fish"}</td>
                <td>${item.total_count}</td>
                <td>${item.small_count}</td>
                <td>${item.medium_count}</td>
                <td>${item.large_count}</td>
                <td>${item.resolution}</td>
                <td>${item.quality}</td>
                <td>${item.duration}</td>
                <td>${formatDisplayDateTime(item.updated_at)}</td>
                <td class="actions-cell">
                    <button
                        class="ghost danger history-action-btn"
                        type="button"
                        data-history-delete="${item.id}"
                        ${item.id === currentState?.count_session_id ? "disabled" : ""}
                    >
                        Delete
                    </button>
                </td>
            `;
            tbody.appendChild(row);
        });
        tbody.querySelectorAll("[data-history-delete]").forEach((button) => {
            if (button.dataset.boundDelete === "1") return;
            button.dataset.boundDelete = "1";
            button.addEventListener("click", async () => {
                const sessionId = Number(button.dataset.historyDelete);
                const confirmed = await openConfirmModal({
                    title: "Delete History Row?",
                    message: `Delete session #${sessionId}? This also removes its saved fish events.`,
                    confirmLabel: "Delete"
                });
                if (!confirmed) return;
                await withBusyButton(button, "Deleting...", async () => {
                    await postAction(
                        "/api/delete_fish_session",
                        { session_id: sessionId },
                        "History row deleted"
                    );
                    await loadFishHistory(true);
                });
            });
        });
        historyPage = payload.page;
        historyHasMore = payload.has_more;
        setText("history_status", historyHasMore ? `Page ${historyPage} loaded` : "All history loaded");
        const loadMore = byId("history_load_more_btn");
        if (loadMore) loadMore.disabled = !historyHasMore;
    } catch (error) {
        showBanner(error.message, "error");
    } finally {
        historyLoading = false;
    }
}

function initHistoryObserver() {
    const sentinel = byId("history_sentinel");
    if (!sentinel || historyObserver) return;
    historyObserver = new IntersectionObserver(async (entries) => {
        if (entries[0].isIntersecting) {
            await loadFishHistory();
        }
    }, { rootMargin: "200px" });
    historyObserver.observe(sentinel);
}

async function loadDeviceInfo() {
    const payload = await api("/api/device_info");
    updateDeviceRuntimeSummary(payload);
    setText("device_platform", payload.platform);
    setText("python_version", payload.python_version);
    setText("opencv_version", payload.opencv_version);
    setText("numpy_version", payload.numpy_version);
    setText("database_file", payload.database_file);
    setText("database_size", `${payload.database_size} bytes`);
    setText("device_cwd", payload.cwd);
    setText("device_last_error", payload.last_error || "-");
    const tbody = byId("device_ports_rows");
    const emptyState = byId("device_ports_empty");
    const tableWrap = byId("device_ports_table_wrap");
    if (tbody) {
        tbody.innerHTML = "";
        if (payload.available_ports.length) {
            payload.available_ports.forEach((port) => {
                const row = document.createElement("tr");
                row.innerHTML = `<td>${port.device}</td><td>${port.description}</td><td>${port.hwid}</td>`;
                tbody.appendChild(row);
            });
            if (emptyState) emptyState.classList.add("hidden");
            if (tableWrap) tableWrap.classList.remove("hidden");
        } else {
            if (emptyState) emptyState.classList.remove("hidden");
            if (tableWrap) tableWrap.classList.add("hidden");
        }
    }
}

async function init() {
    bindConfirmModal();
    bindLogoutConfirmation();
    bindCommonButtons();
    bindModeButtons();
    bindSliderGroup();
    updateRealtimeClock();
    if (realtimeClockTimer !== null) {
        window.clearInterval(realtimeClockTimer);
    }
    realtimeClockTimer = window.setInterval(updateRealtimeClock, 1000);
    window.requestAnimationFrame(() => document.body.classList.add("app-ready"));

    if (pageName !== "login") {
        await refreshState();
        window.setInterval(refreshState, 1000);
    }
    if (pageName === "settings") {
        bindFishCalibrationTool();
        await loadPresets();
    }
    if (pageName === "history") {
        await loadFishHistory(true);
        initHistoryObserver();
    }
    if (pageName === "device") {
        await loadDeviceInfo();
    }
    if (pageName === "pos") {
        bindPosEvents();
        updatePosPage();
        await loadPosSales(true);
        initPosHistoryObserver();
    }
    if (pageName === "servo") {
        bindServoPage();
        updateServoStatus();
    }
}

window.addEventListener("load", init);
