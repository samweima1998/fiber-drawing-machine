import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

# ============================================================
# Configuration
# ============================================================

root = tk.Tk()
root.withdraw()
selected_file = filedialog.askopenfilename(
    title="Select a log file to plot",
    initialdir=Path(__file__).parent,
    filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
)
root.destroy()

if not selected_file:
    raise SystemExit("No log file selected.")

FILE = Path(selected_file)

# Background color for each status.
# Add/change statuses here if necessary.
STATUS_COLORS = {
    "Waiting for drawing temperature before contact": "#a0d6ff",
    "Taring": "#ffe082",
    "Approaching contact": "#a0ead3",
    "Extending after contact": "#fccc99",
    "Waiting for drawing temperature while in contact": "#dfc4fa",
    "Maintaining contact": "#cfe2f3",
    "Drawing": "#f8acac",
    "Stretching": "#f9cb9c",
    "Curing": "#e0a7d4",
}

# Axis compression: each status region gets a constant compression factor, with its
# width as a fraction of the total plot width clamped to the limits below.
MIN_STATUS_WIDTH_FRACTION = 0.015
MAX_STATUS_WIDTH_FRACTION = 0.30
NUM_CONTEXT_TICKS = 0                    # extra x-axis ticks spread across the full run


# ============================================================
# Read and parse the file
# ============================================================

timestamps = []
temperatures = []
forces = []
statuses = []

number = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
pattern = re.compile(
    r"^(\S+)\s+"
    rf"Current Temperature:\s*({number})\s+"
    rf"Current (Force|Pressure):\s*({number})\s+"
    r"Status:\s*(.*)$"
)

with open(FILE, "r", encoding="utf-8") as f:
    for line_number, line in enumerate(f, start=1):

        line = line.strip()

        if not line:
            continue

        match = pattern.match(line)

        if not match:
            print(f"Could not parse line {line_number}: {line}")
            continue

        timestamp = match.group(1)
        temperature = float(match.group(2))
        force = float(match.group(4))
        if match.group(3) == "Pressure":
            force *= 0.00980665
        status = match.group(5).strip()

        timestamps.append(pd.to_datetime(timestamp))
        temperatures.append(temperature)
        forces.append(force)
        statuses.append(status)


# ============================================================
# Create DataFrame
# ============================================================

df = pd.DataFrame({
    "time": timestamps,
    "temperature": temperatures,
    "force": forces,
    "status": statuses,
})

df = df.sort_values("time").reset_index(drop=True)

print(f"Loaded {len(df)} data points")
print(f"Time range: {df['time'].iloc[0]} → {df['time'].iloc[-1]}")
print("\nStatuses found:")
print(df["status"].value_counts())


# ============================================================
# Compress the x-axis: each status region is scaled by its own constant factor.
# Widths are proportional to real duration, clamped to [MIN, MAX] of the total width.
# ============================================================

df["t_sec"] = (df["time"] - df["time"].iloc[0]).dt.total_seconds()

status_change = df["status"].ne(df["status"].shift())
change_indices = df.index[status_change].tolist()
boundary_indices = sorted(set(change_indices) | {len(df) - 1})

t_sec = df["t_sec"].to_numpy()
segment_bounds = change_indices + [len(df)]
n_segments = len(change_indices)

segment_t_start = np.array([t_sec[segment_bounds[i]] for i in range(n_segments)])
segment_t_end = np.array([
    t_sec[segment_bounds[i + 1]] if segment_bounds[i + 1] < len(df) else t_sec[-1]
    for i in range(n_segments)
])
segment_durations = segment_t_end - segment_t_start


def allocate_widths(durations, lo, hi):
    """Widths summing to 1, proportional to durations, each clamped to [lo, hi]."""
    n = len(durations)
    if n * lo > 1 or n * hi < 1:
        # Limits cannot be satisfied simultaneously; fall back to equal widths.
        return np.full(n, 1.0 / n)
    positive = durations[durations > 0]
    if len(positive) == 0:
        return np.full(n, 1.0 / n)
    # clip(scale * duration) is monotonic in scale, so bisect for total width 1.
    scale_lo, scale_hi = 0.0, hi / positive.min()
    for _ in range(100):
        scale = (scale_lo + scale_hi) / 2
        if np.clip(scale * durations, lo, hi).sum() < 1:
            scale_lo = scale
        else:
            scale_hi = scale
    widths = np.clip(scale_hi * durations, lo, hi)
    return widths / widths.sum()


segment_widths = allocate_widths(segment_durations, MIN_STATUS_WIDTH_FRACTION, MAX_STATUS_WIDTH_FRACTION)
segment_x_start = np.concatenate(([0.0], np.cumsum(segment_widths)[:-1]))

plot_x = np.zeros(len(df))
for i in range(n_segments):
    s, e = segment_bounds[i], segment_bounds[i + 1]
    if segment_durations[i] > 0:
        frac = (t_sec[s:e] - segment_t_start[i]) / segment_durations[i]
        plot_x[s:e] = segment_x_start[i] + frac * segment_widths[i]
    else:
        plot_x[s:e] = segment_x_start[i]
df["plot_x"] = plot_x


# ============================================================
# Plot
# ============================================================

fig, ax_temp = plt.subplots(figsize=(16, 8))
fig.canvas.get_default_filename = lambda: f"{FILE.stem}.{fig.canvas.get_default_filetype()}"

ax_force = ax_temp.twinx()


# ------------------------------------------------------------
# Temperature
# ------------------------------------------------------------

line_temp, = ax_temp.plot(
    df["plot_x"],
    df["temperature"],
    label="Temperature",
    linewidth=3,
    color="#ff0000"
)


# ------------------------------------------------------------
# Force
# ------------------------------------------------------------

line_force, = ax_force.plot(
    df["plot_x"],
    df["force"],
    label="Force",
    linewidth=3,
    color="#0000ff"
)


# ============================================================
# Background status regions
# ============================================================

for i in range(len(segment_bounds) - 1):

    start_idx = segment_bounds[i]
    end_idx = segment_bounds[i + 1]

    status = df.loc[start_idx, "status"]

    start_x = df.loc[start_idx, "plot_x"]

    if end_idx < len(df):
        end_x = df.loc[end_idx, "plot_x"]
    else:
        end_x = df["plot_x"].iloc[-1]

    color = STATUS_COLORS.get(str(status), "#eeeeee")

    ax_temp.axvspan(
        start_x,
        end_x,
        color=color,
        alpha=0.45,
        zorder=0,
    )


# ============================================================
# Axis labels
# ============================================================

ax_temp.set_xlabel("Time", fontsize=16)
ax_temp.set_ylabel("Temperature (°C)", fontsize=16)
ax_force.set_ylabel("Force (N)", fontsize=16)
ax_temp.tick_params(axis="both", which="both", labelsize=14, width=3)
ax_force.tick_params(axis="y", which="both", labelsize=14, width=3)

# ============================================================
# Time formatting (ticks placed on the compressed axis, labeled with real time)
# ============================================================

context_positions = np.linspace(df["plot_x"].iloc[0], df["plot_x"].iloc[-1], NUM_CONTEXT_TICKS)
context_indices = [int(np.argmin(np.abs(df["plot_x"].to_numpy() - pos))) for pos in context_positions]

# Every status change always gets a tick; context ticks are added only where there is room.
min_gap = 0.03 * (df["plot_x"].iloc[-1] - df["plot_x"].iloc[0])
tick_indices = list(boundary_indices)
boundary_xs = df.loc[boundary_indices, "plot_x"].to_numpy()
for idx in context_indices:
    if np.min(np.abs(boundary_xs - df.loc[idx, "plot_x"])) >= min_gap:
        tick_indices.append(idx)
tick_indices = sorted(set(tick_indices))

ax_temp.set_xticks(df.loc[tick_indices, "plot_x"].to_numpy())
ax_temp.set_xticklabels(df.loc[tick_indices, "time"].dt.strftime("%H:%M:%S"), rotation=45, ha="right")
ax_temp.set_xlim(df["plot_x"].iloc[0], df["plot_x"].iloc[-1])


# ============================================================
# Grid
# ============================================================

ax_temp.grid(
    True,
    which="major",
    axis="both",
    alpha=1,
)


# ============================================================
# Combined legend
# ============================================================

# Temperature + force
handles: list = [
    line_temp,
    line_force,
]

labels = [
    "Temperature",
    "Force",
]


# Add status patches to legend
unique_statuses = df["status"].unique()

for status in unique_statuses:

    color = STATUS_COLORS.get(str(status), "#eeeeee")

    handles.append(
        Patch(
            facecolor=color,
            edgecolor="none",
            alpha=1.0,
        )
    )

    labels.append(status)


ax_temp.legend(
    handles,
    labels,
    loc="upper right",
    fontsize=14,
)


# ============================================================
# Title
# ============================================================

ax_temp.set_title(
    "Temperature and Force vs Time", fontsize=16, pad=20
)


# ============================================================
# Click-to-label points on the curves
# ============================================================

PICK_PIXEL_RADIUS = 15
CLICK_MAX_PIXEL_MOVEMENT = 5

point_lines = [
    (line_temp, ax_temp, "°C"),
    (line_force, ax_force, "N"),
]

click_annotations = []
annotation_axes = {}
press_pos = None
drag_state = {"annotation": None, "ax": None, "grab_offset": None, "start_mouse": None, "moved": False}


def toolbar_is_active():
    toolbar = getattr(fig.canvas, "toolbar", None)
    return bool(toolbar and toolbar.mode)


def on_press(event):

    global press_pos

    if event.button != 1 or event.x is None or event.y is None:
        return

    press_pos = (event.x, event.y)

    for ann in reversed(click_annotations):
        if ann.get_window_extent().contains(event.x, event.y):
            ax = annotation_axes[ann]
            text_pixel = ax.transData.transform(ann.xyann)
            drag_state.update({
                "annotation": ann,
                "ax": ax,
                "grab_offset": (event.x - text_pixel[0], event.y - text_pixel[1]),
                "start_mouse": (event.x, event.y),
                "moved": False,
            })
            return


def on_motion(event):

    ann = drag_state["annotation"]

    if ann is None or event.x is None or event.y is None:
        return

    dx = event.x - drag_state["start_mouse"][0]
    dy = event.y - drag_state["start_mouse"][1]

    if abs(dx) > CLICK_MAX_PIXEL_MOVEMENT or abs(dy) > CLICK_MAX_PIXEL_MOVEMENT:
        drag_state["moved"] = True

    ax = drag_state["ax"]
    new_pixel = (event.x - drag_state["grab_offset"][0], event.y - drag_state["grab_offset"][1])
    ann.xyann = tuple(ax.transData.inverted().transform(new_pixel))
    fig.canvas.draw_idle()


def on_release(event):

    global press_pos

    ann = drag_state["annotation"]

    if ann is not None:
        if not drag_state["moved"]:
            ann.remove()
            click_annotations.remove(ann)
            del annotation_axes[ann]
            fig.canvas.draw_idle()
        drag_state["annotation"] = None
        press_pos = None
        return

    if event.button != 1 or press_pos is None:
        press_pos = None
        return

    moved_dist = np.hypot(event.x - press_pos[0], event.y - press_pos[1])
    press_pos = None

    if moved_dist > CLICK_MAX_PIXEL_MOVEMENT or toolbar_is_active():
        return

    best_distance = float("inf")
    best = None

    for line, ax, unit in point_lines:
        xdata = np.asarray(line.get_xdata(), dtype=float)
        ydata = np.asarray(line.get_ydata(), dtype=float)
        pixels = ax.transData.transform(np.column_stack([xdata, ydata]))
        distances = np.hypot(pixels[:, 0] - event.x, pixels[:, 1] - event.y)
        idx = int(np.argmin(distances))

        if distances[idx] < best_distance:
            best_distance = float(distances[idx])
            best = (ax, unit, float(xdata[idx]), float(ydata[idx]))

    if best is None or best_distance > PICK_PIXEL_RADIUS:
        return

    ax, unit, x_val, y_val = best

    time_idx = int(np.argmin(np.abs(df["plot_x"].to_numpy(dtype=float) - x_val)))
    time_val = pd.Timestamp(df["time"].iloc[time_idx])
    label = f"{time_val.strftime('%H:%M:%S')}\n{y_val:.2f}{unit}"
    xy_pixel = ax.transData.transform((x_val, y_val))
    text_data = tuple(ax.transData.inverted().transform((xy_pixel[0] + 15, xy_pixel[1] + 15)))

    ann = ax.annotate(
        label,
        xy=(x_val, y_val),
        xytext=text_data,
        textcoords="data",
        fontsize=16,
        bbox=dict(boxstyle="round", fc="lightyellow", ec="gray", alpha=0.9),
        arrowprops=dict(arrowstyle="->"),
    )
    click_annotations.append(ann)
    annotation_axes[ann] = ax
    fig.canvas.draw_idle()


fig.canvas.mpl_connect("button_press_event", on_press)
fig.canvas.mpl_connect("motion_notify_event", on_motion)
fig.canvas.mpl_connect("button_release_event", on_release)


plt.tight_layout()
plt.show()