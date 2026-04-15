import math
import time
import tkinter as tk
from dataclasses import dataclass
from heapq import nsmallest
from tkinter import ttk


# ============================================================
# 84-Transducer Levitator GUI Simulator
# ============================================================
# This simulator provides:
# - A visual transducer hex-like array
# - Active/inactive color states
# - Basic control strategy switching
# - A clearly marked custom hook for decoder experiments
# ============================================================


@dataclass
class Transducer:
    idx: int
    x: float
    y: float
    phase_deg: float = 0.0
    duty: float = 0.5
    frequency_hz: float = 40000.0
    active: bool = False


@dataclass
class SyncFrame:
    active_mask: int
    phase_deg: list[float]
    duty: list[float]
    frequency_hz: float
    compute_time_us: float


class AppState:
    def __init__(self) -> None:
        self.object_x = 0.0
        self.object_y = 0.0
        self.active_radius = 95.0
        self.active_count = 16
        self.frequency_hz = 40000.0
        self.base_phase_deg = 0.0
        self.base_duty = 0.5
        self.strategy = "radius_decoder"
        self.target_update_s = 2.3e-6


def build_84_hex_like_layout(center_x: float, center_y: float, pitch: float) -> list[Transducer]:
    """
    Creates 84 points on a consistent staggered (triangular) lattice.
    Row counts are chosen to keep an overall hexagon-like footprint.
    """
    row_counts = [6, 8, 10, 12, 12, 12, 10, 8, 6]  # sum = 84
    n_rows = len(row_counts)
    mid_row = (n_rows - 1) / 2.0

    points: list[Transducer] = []
    row_spacing = pitch * (math.sqrt(3) / 2)

    idx = 0
    for r, count in enumerate(row_counts):
        y = center_y + (r - mid_row) * row_spacing

        # Keep row-to-row staggering independent of row width so the lattice
        # does not collapse into a square-grid look at top/bottom rows.
        stagger = (pitch * 0.5) if (r % 2 == 1) else 0.0
        x_start = center_x - ((count - 1) * pitch / 2.0) + stagger

        for c in range(count):
            x = x_start + c * pitch
            points.append(Transducer(idx=idx, x=x, y=y))
            idx += 1

    return points


# ===========================================================
# CUSTOM CONTROL HOOK AREA
# ===========================================================
def custom_decoder_logic(transducers: list[Transducer], state: AppState) -> set[int]:
    """
    Return a set of active transducer indices.s
    """
    ranked = sorted(
        transducers,
        key=lambda t: (t.x - state.object_x) ** 2 + (t.y - state.object_y) ** 2,
    )
    return {t.idx for t in ranked[: state.active_count]}


# ============================================================
# END CUSTOM CONTROL HOOK AREA
# ============================================================


class RealTimeController:
    """
    Fast frame generator that computes all 84 channels and commits in one pass.
    """

    def __init__(self, transducers: list[Transducer]) -> None:
        self.transducers = transducers
        self.n = len(transducers)
        self.x = [t.x for t in transducers]
        self.y = [t.y for t in transducers]

    def _active_mask(self, state: AppState) -> int:
        strategy = state.strategy

        if strategy == "radius_decoder":
            mask = 0
            r2 = state.active_radius * state.active_radius
            ox = state.object_x
            oy = state.object_y
            for i in range(self.n):
                dx = self.x[i] - ox
                dy = self.y[i] - oy
                if dx * dx + dy * dy <= r2:
                    mask |= 1 << i
            return mask

        if strategy == "nearest_n":
            ox = state.object_x
            oy = state.object_y
            k = max(1, min(state.active_count, self.n))
            nearest = nsmallest(
                k,
                ((self._dist2(i, ox, oy), i) for i in range(self.n)),
                key=lambda p: p[0],
            )
            mask = 0
            for _d, i in nearest:
                mask |= 1 << i
            return mask

        if strategy == "custom_hook":
            active_ids = custom_decoder_logic(self.transducers, state)
            mask = 0
            for idx in active_ids:
                if 0 <= idx < self.n:
                    mask |= 1 << idx
            return mask

        return 0

    def _dist2(self, i: int, ox: float, oy: float) -> float:
        dx = self.x[i] - ox
        dy = self.y[i] - oy
        return dx * dx + dy * dy

    def generate_frame(self, state: AppState) -> SyncFrame:
        start_ns = time.perf_counter_ns()

        mask = self._active_mask(state)
        phase = [0.0] * self.n
        duty = [0.0] * self.n

        ox = state.object_x
        oy = state.object_y
        base_phase = state.base_phase_deg
        base_duty = state.base_duty

        for i in range(self.n):
            active = (mask >> i) & 1
            duty[i] = base_duty if active else 0.0
            angle = math.degrees(math.atan2(self.y[i] - oy, self.x[i] - ox))
            phase[i] = (base_phase + angle) % 360.0

        elapsed_us = (time.perf_counter_ns() - start_ns) / 1000.0
        return SyncFrame(
            active_mask=mask,
            phase_deg=phase,
            duty=duty,
            frequency_hz=state.frequency_hz,
            compute_time_us=elapsed_us,
        )

    def commit_frame(self, frame: SyncFrame) -> None:
        # Single-pass write keeps all channels aligned to one computed frame.
        for i, t in enumerate(self.transducers):
            t.active = ((frame.active_mask >> i) & 1) == 1
            t.phase_deg = frame.phase_deg[i]
            t.duty = frame.duty[i]
            t.frequency_hz = frame.frequency_hz

    def benchmark(self, state: AppState, iterations: int = 5000) -> dict[str, float]:
        total_us = 0.0
        min_us = float("inf")
        max_us = 0.0

        for _ in range(iterations):
            frame = self.generate_frame(state)
            dt = frame.compute_time_us
            total_us += dt
            if dt < min_us:
                min_us = dt
            if dt > max_us:
                max_us = dt

        mean_us = total_us / iterations if iterations > 0 else 0.0
        max_rate_hz = (1_000_000.0 / mean_us) if mean_us > 0 else 0.0
        target_us = state.target_update_s * 1_000_000.0

        return {
            "mean_us": mean_us,
            "min_us": min_us,
            "max_us": max_us,
            "max_rate_hz": max_rate_hz,
            "target_us": target_us,
            "meets_target": 1.0 if mean_us > 0 and mean_us <= target_us else 0.0,
        }


class TransducerGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("84-Transducer Levitator Array Simulator")

        self.state = AppState()
        self.canvas_w = 980
        self.canvas_h = 760
        self.transducer_radius = 13.0
        # Tangent packing: nearest-neighbor spacing equals one diameter.
        self.pitch = self.transducer_radius * 2.0
        self.transducers = build_84_hex_like_layout(self.canvas_w * 0.5, self.canvas_h * 0.5, self.pitch)
        self.controller = RealTimeController(self.transducers)
        self.last_frame_us = 0.0

        self._build_ui()
        self._update_from_controls()

    def _build_ui(self) -> None:
        wrapper = ttk.Frame(self.root, padding=10)
        wrapper.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(wrapper)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        right = ttk.Frame(wrapper, width=320)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        self.canvas = tk.Canvas(left, width=self.canvas_w, height=self.canvas_h, bg="#0F172A", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_click)

        ttk.Label(right, text="Control Strategy", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 4))

        self.strategy_var = tk.StringVar(value=self.state.strategy)
        strategy_box = ttk.Combobox(
            right,
            textvariable=self.strategy_var,
            state="readonly",
            values=["radius_decoder", "nearest_n", "custom_hook"],
        )
        strategy_box.pack(fill=tk.X, pady=(0, 10))
        strategy_box.bind("<<ComboboxSelected>>", lambda _e: self._update_from_controls())

        self.radius_var = tk.DoubleVar(value=self.state.active_radius)
        self._slider(right, "Active Radius", self.radius_var, 20, 220)

        self.count_var = tk.IntVar(value=self.state.active_count)
        self._slider(right, "Active Count", self.count_var, 1, 40)

        self.freq_var = tk.DoubleVar(value=self.state.frequency_hz)
        self._slider(right, "Frequency (Hz)", self.freq_var, 37000, 45000)

        self.phase_var = tk.DoubleVar(value=self.state.base_phase_deg)
        self._slider(right, "Base Phase (deg)", self.phase_var, 0, 360)

        self.duty_var = tk.DoubleVar(value=self.state.base_duty)
        self._slider(right, "Duty Cycle", self.duty_var, 0.05, 1.0, resolution=0.01)

        ttk.Button(right, text="Apply / Refresh", command=self._update_from_controls).pack(fill=tk.X, pady=(8, 12))

        ttk.Separator(right).pack(fill=tk.X, pady=8)
        ttk.Label(right, text="Realtime Metrics", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.performance_var = tk.StringVar(value="Frame compute: -- us")
        ttk.Label(right, textvariable=self.performance_var, wraplength=300, justify=tk.LEFT).pack(anchor="w", pady=(4, 0))
        ttk.Button(right, text="Benchmark 5000 Frames", command=self._run_benchmark).pack(fill=tk.X, pady=(8, 6))
        self.benchmark_var = tk.StringVar(value="Benchmark: not run")
        ttk.Label(right, textvariable=self.benchmark_var, wraplength=300, justify=tk.LEFT).pack(anchor="w")

        ttk.Separator(right).pack(fill=tk.X, pady=8)
        ttk.Label(right, text="Tips", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            right,
            text=(
                "- Click or drag on the plot to move the target object.\n"
                "- Active transducers are orange; inactive are slate.\n"
                "- GUI refresh rate is not realtime hardware rate."
            ),
            justify=tk.LEFT,
            wraplength=300,
        ).pack(anchor="w", pady=(4, 0))

    def _slider(self, parent: ttk.Frame, label: str, var, lo: float, hi: float, resolution: float = 1.0) -> None:
        ttk.Label(parent, text=label).pack(anchor="w")
        scale = tk.Scale(
            parent,
            orient=tk.HORIZONTAL,
            from_=lo,
            to=hi,
            resolution=resolution,
            variable=var,
            showvalue=True,
            command=lambda _v: self._update_from_controls(),
        )
        scale.pack(fill=tk.X, pady=(0, 8))

    def _on_canvas_click(self, event) -> None:
        self.state.object_x = float(event.x)
        self.state.object_y = float(event.y)
        self._update_from_controls()

    def _update_from_controls(self) -> None:
        self.state.strategy = self.strategy_var.get()
        self.state.active_radius = float(self.radius_var.get())
        self.state.active_count = int(self.count_var.get())
        self.state.frequency_hz = float(self.freq_var.get())
        self.state.base_phase_deg = float(self.phase_var.get())
        self.state.base_duty = float(self.duty_var.get())

        frame = self.controller.generate_frame(self.state)
        self.controller.commit_frame(frame)
        self.last_frame_us = frame.compute_time_us
        self.performance_var.set(
            f"Frame compute: {self.last_frame_us:.2f} us | Theoretical max: {1_000_000.0 / self.last_frame_us:.0f} Hz"
            if self.last_frame_us > 0
            else "Frame compute: -- us"
        )

        self._draw()

    def _run_benchmark(self) -> None:
        stats = self.controller.benchmark(self.state, iterations=5000)
        meets = "YES" if stats["meets_target"] >= 1.0 else "NO"
        self.benchmark_var.set(
            (
                f"mean={stats['mean_us']:.2f} us, min={stats['min_us']:.2f} us, "
                f"max={stats['max_us']:.2f} us, est max={stats['max_rate_hz']:.0f} Hz, "
                f"target={stats['target_us']:.2f} us, meets target: {meets}"
            )
        )

    def _draw(self) -> None:
        self.canvas.delete("all")

        # Draw transducers.
        r = self.transducer_radius
        for t in self.transducers:
            fill = "#F97316" if t.active else "#334155"
            outline = "#FDBA74" if t.active else "#475569"
            self.canvas.create_oval(t.x - r, t.y - r, t.x + r, t.y + r, fill=fill, outline=outline, width=1)

        # Draw guiding circle after transducers so it remains visible.
        self.canvas.create_oval(
            self.state.object_x - self.state.active_radius,
            self.state.object_y - self.state.active_radius,
            self.state.object_x + self.state.active_radius,
            self.state.object_y + self.state.active_radius,
            outline="#22D3EE",
            width=1,
            dash=(4, 4),
        )

        # Draw object location.
        orb_r = 9
        self.canvas.create_oval(
            self.state.object_x - orb_r,
            self.state.object_y - orb_r,
            self.state.object_x + orb_r,
            self.state.object_y + orb_r,
            fill="#38BDF8",
            outline="#E0F2FE",
            width=2,
        )

        active_count = sum(1 for t in self.transducers if t.active)
        self.canvas.create_text(
            14,
            14,
            text=f"Active: {active_count}/84 | Strategy: {self.state.strategy}",
            fill="#E2E8F0",
            anchor="nw",
            font=("Consolas", 11, "bold"),
        )


def main() -> None:
    root = tk.Tk()
    app = TransducerGUI(root)
    # Start object in the center after widgets exist.
    app.state.object_x = app.canvas_w * 0.5
    app.state.object_y = app.canvas_h * 0.5
    app._update_from_controls()
    root.mainloop()


if __name__ == "__main__":
    main()
