"""
╔══════════════════════════════════════════════════════════╗
║        NEXUS FOCUS — CYBERPUNK POMODORO SYSTEM           ║
║        Sistema de Controlo de Produtividade v2.0         ║
╚══════════════════════════════════════════════════════════╝
"""

import customtkinter as ctk
import tkinter as tk
from tkinter import font
import threading
import time
import math
import json
import os
import sys
from datetime import datetime, timedelta

# ─── COLOUR PALETTE ────────────────────────────────────────
COLOURS = {
    "bg_void":      "#050508",
    "bg_panel":     "#0a0a12",
    "bg_card":      "#0f0f1a",
    "bg_surface":   "#141425",
    "neon_cyan":    "#00ffff",
    "neon_pink":    "#ff00ff",
    "neon_purple":  "#8a2be2",
    "neon_green":   "#00ff88",
    "neon_amber":   "#ffaa00",
    "dim_cyan":     "#004444",
    "dim_pink":     "#440044",
    "dim_purple":   "#2a0a4a",
    "text_bright":  "#e0e8ff",
    "text_mid":     "#8090b0",
    "text_dim":     "#404060",
    "danger":       "#ff2244",
    "success":      "#00ff88",
}

# ─── XP SYSTEM ─────────────────────────────────────────────
XP_PER_CYCLE    = 100
XP_PER_LEVEL    = 500
LEVEL_NAMES     = [
    "RECRUIT", "OPERATIVE", "SPECIALIST", "AGENT",
    "ELITE", "COMMANDER", "LEGEND", "NEXUS"
]

# ─── SOUND (beep via terminal bell — no external deps) ──────
def beep(kind="study"):
    """Cross-platform audio cue using winsound / afplay / beep."""
    try:
        if sys.platform == "win32":
            import winsound
            freqs = {"study": 880, "pause": 440, "complete": 1200}
            winsound.Beep(freqs.get(kind, 880), 250)
        elif sys.platform == "darwin":
            os.system("afplay /System/Library/Sounds/Glass.aiff &>/dev/null &")
        else:
            os.system("paplay /usr/share/sounds/freedesktop/stereo/complete.oga &>/dev/null 2>&1 || echo -e '\a'")
    except Exception:
        print("\a", end="", flush=True)


# ═══════════════════════════════════════════════════════════
#   MAIN APPLICATION
# ═══════════════════════════════════════════════════════════
class NexusFocusApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # ── Window setup ──────────────────────────────────
        self.title("NEXUS FOCUS // PRODUCTIVITY OS v2.0")
        self.geometry("1100x760")
        self.minsize(960, 700)
        self.configure(fg_color=COLOURS["bg_void"])
        ctk.set_appearance_mode("dark")

        # ── State ─────────────────────────────────────────
        self.study_minutes   = tk.IntVar(value=25)
        self.break_minutes   = tk.IntVar(value=5)
        self.is_running      = False
        self.is_study_mode   = True
        self.deep_focus_on   = False
        self.timer_seconds   = self.study_minutes.get() * 60
        self.total_seconds   = self.timer_seconds
        self.cycles_done     = 0
        self.xp_total        = 0
        self.level           = 0
        self.total_study_sec = 0
        self._timer_thread   = None
        self._stop_event     = threading.Event()
        self._pulse_angle    = 0.0
        self._glow_cycle     = 0

        # ── Fonts ─────────────────────────────────────────
        available = list(font.families())
        mono_candidates = ["JetBrains Mono", "Fira Code", "Cascadia Code",
                           "Consolas", "Courier New", "monospace"]
        self._mono = next((f for f in mono_candidates if f in available), "Courier New")

        self._build_ui()
        self._animate()

    # ════════════════════════════════════════════════════
    #   UI CONSTRUCTION
    # ════════════════════════════════════════════════════
    def _build_ui(self):
        # ── Top header bar ────────────────────────────────
        self._build_header()

        # ── Main content: left panel + centre + right panel
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        content.columnconfigure(0, weight=0)
        content.columnconfigure(1, weight=1)
        content.columnconfigure(2, weight=0)
        content.rowconfigure(0, weight=1)

        self._build_left_panel(content)
        self._build_centre_panel(content)
        self._build_right_panel(content)

    # ── HEADER ────────────────────────────────────────────
    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=COLOURS["bg_panel"],
                           corner_radius=0, height=54)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        # Left: logo
        logo_frame = ctk.CTkFrame(hdr, fg_color="transparent")
        logo_frame.pack(side="left", padx=20)

        ctk.CTkLabel(logo_frame, text="◈ NEXUS",
                     font=(self._mono, 20, "bold"),
                     text_color=COLOURS["neon_cyan"]).pack(side="left")
        ctk.CTkLabel(logo_frame, text=" FOCUS",
                     font=(self._mono, 20, "bold"),
                     text_color=COLOURS["neon_pink"]).pack(side="left")
        ctk.CTkLabel(logo_frame, text=" // PRODUCTIVITY OS v2.0",
                     font=(self._mono, 10),
                     text_color=COLOURS["text_dim"]).pack(side="left", padx=(4, 0))

        # Right: clock
        self._clock_lbl = ctk.CTkLabel(hdr, text="",
                                        font=(self._mono, 13),
                                        text_color=COLOURS["text_mid"])
        self._clock_lbl.pack(side="right", padx=20)
        self._tick_clock()

    # ── LEFT PANEL (config + XP) ───────────────────────────
    def _build_left_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=COLOURS["bg_panel"],
                             corner_radius=12, width=240)
        panel.grid(row=0, column=0, sticky="ns", padx=(0, 12), pady=4)
        panel.pack_propagate(False)
        panel.grid_propagate(False)

        self._section_label(panel, "⚙  CONFIGURATION")

        # Study time
        self._config_row(panel, "STUDY DURATION",
                         self.study_minutes, 5, 90, "min")
        # Break time
        self._config_row(panel, "BREAK DURATION",
                         self.break_minutes, 1, 30, "min")

        sep = ctk.CTkFrame(panel, fg_color=COLOURS["dim_purple"], height=1)
        sep.pack(fill="x", padx=14, pady=12)

        self._section_label(panel, "◈  OPERATIVE STATUS")

        # Level badge
        self._level_badge = ctk.CTkLabel(panel, text="",
                                          font=(self._mono, 22, "bold"),
                                          text_color=COLOURS["neon_purple"])
        self._level_badge.pack(pady=(4, 0))

        self._level_name_lbl = ctk.CTkLabel(panel, text="",
                                              font=(self._mono, 9),
                                              text_color=COLOURS["text_mid"])
        self._level_name_lbl.pack()

        # XP bar label
        xp_row = ctk.CTkFrame(panel, fg_color="transparent")
        xp_row.pack(fill="x", padx=14, pady=(8, 2))
        ctk.CTkLabel(xp_row, text="XP", font=(self._mono, 9),
                     text_color=COLOURS["neon_purple"]).pack(side="left")
        self._xp_count_lbl = ctk.CTkLabel(xp_row, text="0 / 500",
                                            font=(self._mono, 9),
                                            text_color=COLOURS["text_mid"])
        self._xp_count_lbl.pack(side="right")

        # XP progress bar
        self._xp_bar = ctk.CTkProgressBar(panel, width=212,
                                            progress_color=COLOURS["neon_purple"],
                                            fg_color=COLOURS["bg_surface"],
                                            corner_radius=3, height=8)
        self._xp_bar.set(0)
        self._xp_bar.pack(padx=14, pady=(0, 12))

        sep2 = ctk.CTkFrame(panel, fg_color=COLOURS["dim_purple"], height=1)
        sep2.pack(fill="x", padx=14, pady=8)

        self._section_label(panel, "◫  DEEP FOCUS MODE")

        self._deep_btn = ctk.CTkButton(
            panel, text="⚡ ACTIVATE DEEP FOCUS",
            font=(self._mono, 10, "bold"),
            fg_color=COLOURS["dim_purple"],
            hover_color=COLOURS["neon_purple"],
            text_color=COLOURS["neon_purple"],
            border_color=COLOURS["neon_purple"],
            border_width=1,
            corner_radius=6, height=34,
            command=self._toggle_deep_focus)
        self._deep_btn.pack(padx=14, fill="x", pady=(4, 14))

        self._update_xp_panel()

    def _config_row(self, parent, label_text, var, from_, to, unit):
        ctk.CTkLabel(parent, text=label_text,
                     font=(self._mono, 9),
                     text_color=COLOURS["text_mid"]).pack(padx=14, anchor="w", pady=(8, 0))

        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(2, 0))

        val_lbl = ctk.CTkLabel(row, text=f"{var.get():02d} {unit}",
                                font=(self._mono, 16, "bold"),
                                text_color=COLOURS["neon_cyan"])
        val_lbl.pack(side="right")

        slider = ctk.CTkSlider(row, from_=from_, to=to, variable=var,
                                progress_color=COLOURS["neon_cyan"],
                                button_color=COLOURS["neon_cyan"],
                                button_hover_color=COLOURS["text_bright"],
                                fg_color=COLOURS["bg_surface"],
                                height=14)
        slider.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def on_change(_):
            val_lbl.configure(text=f"{var.get():02d} {unit}")
            if not self.is_running:
                self._reset_timer()

        slider.configure(command=on_change)

    def _section_label(self, parent, text):
        ctk.CTkLabel(parent, text=text,
                     font=(self._mono, 9, "bold"),
                     text_color=COLOURS["neon_pink"]).pack(
            anchor="w", padx=14, pady=(16, 4))

    # ── CENTRE PANEL (timer + controls) ───────────────────
    def _build_centre_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=COLOURS["bg_panel"],
                             corner_radius=12)
        panel.grid(row=0, column=1, sticky="nsew", padx=0, pady=4)

        # Mode label
        self._mode_lbl = ctk.CTkLabel(panel, text="",
                                       font=(self._mono, 11, "bold"),
                                       text_color=COLOURS["neon_pink"])
        self._mode_lbl.pack(pady=(28, 0))

        # Canvas for circular arc + timer text
        self._canvas = tk.Canvas(panel, width=300, height=300,
                                  bg=COLOURS["bg_panel"],
                                  highlightthickness=0)
        self._canvas.pack(pady=(8, 0))
        self._draw_ring(1.0)

        # Digital timer label (large)
        self._timer_lbl = ctk.CTkLabel(panel, text="25:00",
                                         font=(self._mono, 72, "bold"),
                                         text_color=COLOURS["neon_cyan"])
        self._timer_lbl.pack(pady=(4, 0))

        # Sub-label: cycle info
        self._sub_lbl = ctk.CTkLabel(panel, text="READY TO INITIATE",
                                       font=(self._mono, 11),
                                       text_color=COLOURS["text_mid"])
        self._sub_lbl.pack(pady=(0, 12))

        # Progress bar (linear)
        self._progress = ctk.CTkProgressBar(panel, width=320, height=10,
                                             progress_color=COLOURS["neon_cyan"],
                                             fg_color=COLOURS["bg_surface"],
                                             corner_radius=5)
        self._progress.set(1.0)
        self._progress.pack(pady=(0, 20))

        # Control buttons
        btn_row = ctk.CTkFrame(panel, fg_color="transparent")
        btn_row.pack(pady=4)

        self._start_btn = self._cyber_btn(btn_row, "▶  START",
                                           COLOURS["neon_cyan"],
                                           COLOURS["dim_cyan"],
                                           self._start_timer)
        self._start_btn.grid(row=0, column=0, padx=8)

        self._stop_btn = self._cyber_btn(btn_row, "◼  STOP",
                                          COLOURS["neon_pink"],
                                          COLOURS["dim_pink"],
                                          self._stop_timer)
        self._stop_btn.grid(row=0, column=1, padx=8)

        self._reset_btn = self._cyber_btn(btn_row, "↺  RESET",
                                           COLOURS["neon_purple"],
                                           COLOURS["dim_purple"],
                                           self._reset_timer)
        self._reset_btn.grid(row=0, column=2, padx=8)

        self._update_mode_display()

    def _cyber_btn(self, parent, text, neon, dim, cmd):
        return ctk.CTkButton(
            parent, text=text,
            font=(self._mono, 11, "bold"),
            fg_color=dim, hover_color=neon,
            text_color=neon,
            border_color=neon, border_width=1,
            corner_radius=8, width=120, height=42,
            command=cmd)

    # ── RIGHT PANEL (stats) ────────────────────────────────
    def _build_right_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=COLOURS["bg_panel"],
                             corner_radius=12, width=240)
        panel.grid(row=0, column=2, sticky="ns", padx=(12, 0), pady=4)
        panel.pack_propagate(False)
        panel.grid_propagate(False)

        self._section_label(panel, "📊  MISSION STATS")

        stats = [
            ("CYCLES COMPLETE",  "cycles"),
            ("TOTAL STUDY TIME", "study_time"),
            ("SESSION STARTED",  "session"),
            ("CURRENT STREAK",   "streak"),
        ]
        self._stat_lbls = {}
        for title, key in stats:
            ctk.CTkLabel(panel, text=title,
                         font=(self._mono, 8),
                         text_color=COLOURS["text_dim"]).pack(
                anchor="w", padx=14, pady=(14, 0))
            lbl = ctk.CTkLabel(panel, text="—",
                               font=(self._mono, 18, "bold"),
                               text_color=COLOURS["neon_green"])
            lbl.pack(anchor="w", padx=14)
            self._stat_lbls[key] = lbl

        # Session start
        self._stat_lbls["session"].configure(
            text=datetime.now().strftime("%H:%M"))
        self._streak = 0

        sep = ctk.CTkFrame(panel, fg_color=COLOURS["dim_purple"], height=1)
        sep.pack(fill="x", padx=14, pady=16)

        self._section_label(panel, "⏱  CYCLE LOG")

        self._log_frame = ctk.CTkScrollableFrame(
            panel, fg_color=COLOURS["bg_surface"],
            corner_radius=8, height=200)
        self._log_frame.pack(fill="both", expand=True, padx=10, pady=(0, 14))

        self._update_stats()

    # ════════════════════════════════════════════════════
    #   DRAWING & ANIMATION
    # ════════════════════════════════════════════════════
    def _draw_ring(self, fraction, colour=None):
        """Draw arc ring on canvas."""
        self._canvas.delete("ring")
        cx, cy, r = 150, 150, 120
        if colour is None:
            colour = COLOURS["neon_cyan"] if self.is_study_mode else COLOURS["neon_pink"]
        dim = COLOURS["dim_cyan"] if self.is_study_mode else COLOURS["dim_pink"]

        # Background ring
        self._canvas.create_arc(cx - r, cy - r, cx + r, cy + r,
                                  start=90, extent=-360,
                                  outline=dim, width=10,
                                  style="arc", tags="ring")
        # Progress arc
        if fraction > 0:
            extent = -fraction * 360
            self._canvas.create_arc(cx - r, cy - r, cx + r, cy + r,
                                     start=90, extent=extent,
                                     outline=colour, width=10,
                                     style="arc", tags="ring")
        # Glow dot at leading edge
        angle_rad = math.radians(90 - fraction * 360)
        gx = cx + r * math.cos(angle_rad)
        gy = cy - r * math.sin(angle_rad)
        for radius, alpha in [(12, 0.15), (7, 0.3), (4, 1.0)]:
            self._canvas.create_oval(
                gx - radius, gy - radius, gx + radius, gy + radius,
                fill=colour, outline="", tags="ring")

    def _animate(self):
        """60 fps animation loop — pulses glow on ring edge."""
        if self.is_running:
            self._glow_cycle += 0.12
        self._draw_ring(self._get_fraction())
        self.after(50, self._animate)

    def _get_fraction(self):
        if self.total_seconds == 0:
            return 0
        return max(0.0, min(1.0, self.timer_seconds / self.total_seconds))

    # ════════════════════════════════════════════════════
    #   TIMER LOGIC
    # ════════════════════════════════════════════════════
    def _start_timer(self):
        if self.is_running:
            return
        self.is_running = True
        self._stop_event.clear()
        threading.Thread(target=self._run_timer, daemon=True).start()
        threading.Thread(target=lambda: beep("study" if self.is_study_mode else "pause"),
                         daemon=True).start()
        self._start_btn.configure(fg_color=COLOURS["dim_cyan"],
                                   text_color=COLOURS["text_dim"])

    def _stop_timer(self):
        if not self.is_running:
            return
        self.is_running = False
        self._stop_event.set()
        self._start_btn.configure(fg_color=COLOURS["dim_cyan"],
                                   text_color=COLOURS["neon_cyan"])
        self._sub_lbl.configure(text="— PAUSED —")

    def _reset_timer(self):
        self._stop_timer()
        self.is_study_mode = True
        self.timer_seconds = self.study_minutes.get() * 60
        self.total_seconds = self.timer_seconds
        self._update_display()
        self._update_mode_display()
        self._sub_lbl.configure(text="READY TO INITIATE")
        self._start_btn.configure(text="▶  START",
                                   fg_color=COLOURS["dim_cyan"],
                                   text_color=COLOURS["neon_cyan"])

    def _run_timer(self):
        while not self._stop_event.is_set() and self.timer_seconds > 0:
            time.sleep(1)
            if self._stop_event.is_set():
                break
            self.timer_seconds -= 1
            if self.is_study_mode:
                self.total_study_sec += 1
            self.after(0, self._update_display)

        if not self._stop_event.is_set() and self.timer_seconds == 0:
            self.after(0, self._on_timer_done)

    def _on_timer_done(self):
        self.is_running = False
        if self.is_study_mode:
            # Completed a study block
            self.cycles_done += 1
            self.xp_total += XP_PER_CYCLE
            self._streak += 1
            self._check_level_up()
            self._add_log_entry()
            threading.Thread(target=lambda: beep("complete"), daemon=True).start()
            self._flash_screen()
            self.is_study_mode = False
            self.timer_seconds = self.break_minutes.get() * 60
        else:
            threading.Thread(target=lambda: beep("study"), daemon=True).start()
            self.is_study_mode = True
            dur = 50 if self.deep_focus_on else self.study_minutes.get()
            self.timer_seconds = dur * 60

        self.total_seconds = self.timer_seconds
        self._update_mode_display()
        self._update_display()
        self._update_xp_panel()
        self._update_stats()
        # Auto-start next session
        self._start_timer()

    def _check_level_up(self):
        new_level = min(self.xp_total // XP_PER_LEVEL, len(LEVEL_NAMES) - 1)
        if new_level > self.level:
            self.level = new_level
            self._flash_levelup()

    # ════════════════════════════════════════════════════
    #   DISPLAY UPDATES
    # ════════════════════════════════════════════════════
    def _update_display(self):
        m, s = divmod(self.timer_seconds, 60)
        self._timer_lbl.configure(text=f"{m:02d}:{s:02d}")
        frac = self._get_fraction()
        self._progress.set(frac)

        # Colour shift as time runs low
        if frac < 0.20 and self.is_study_mode:
            self._timer_lbl.configure(text_color=COLOURS["danger"])
        else:
            colour = COLOURS["neon_cyan"] if self.is_study_mode else COLOURS["neon_pink"]
            self._timer_lbl.configure(text_color=colour)

        # Remaining sub-label
        remaining = f"{m:02d}m {s:02d}s REMAINING"
        self._sub_lbl.configure(text=remaining)

    def _update_mode_display(self):
        if self.is_study_mode:
            self._mode_lbl.configure(
                text="◈  STUDY PROTOCOL ACTIVE",
                text_color=COLOURS["neon_cyan"])
            self._progress.configure(progress_color=COLOURS["neon_cyan"])
        else:
            self._mode_lbl.configure(
                text="◫  RECOVERY PROTOCOL ACTIVE",
                text_color=COLOURS["neon_pink"])
            self._progress.configure(progress_color=COLOURS["neon_pink"])

        # Reset timer display
        m = (50 if (self.deep_focus_on and self.is_study_mode)
             else self.study_minutes.get() if self.is_study_mode
             else self.break_minutes.get())
        self._timer_lbl.configure(text=f"{m:02d}:00")
        self._update_display()

    def _update_xp_panel(self):
        xp_in_level = self.xp_total % XP_PER_LEVEL
        frac = xp_in_level / XP_PER_LEVEL
        self._xp_bar.set(frac)
        lvl_name = LEVEL_NAMES[min(self.level, len(LEVEL_NAMES) - 1)]
        self._level_badge.configure(text=f"LVL {self.level:02d}")
        self._level_name_lbl.configure(text=f"[ {lvl_name} ]")
        self._xp_count_lbl.configure(
            text=f"{xp_in_level} / {XP_PER_LEVEL}")

    def _update_stats(self):
        self._stat_lbls["cycles"].configure(
            text=f"{self.cycles_done:04d}")
        h, rem = divmod(self.total_study_sec, 3600)
        m, s = divmod(rem, 60)
        if h > 0:
            self._stat_lbls["study_time"].configure(text=f"{h}h {m:02d}m")
        else:
            self._stat_lbls["study_time"].configure(text=f"{m:02d}m {s:02d}s")
        self._stat_lbls["streak"].configure(
            text=f"{self._streak:03d} 🔥")

    def _add_log_entry(self):
        ts = datetime.now().strftime("%H:%M")
        row = ctk.CTkFrame(self._log_frame, fg_color=COLOURS["bg_card"],
                           corner_radius=4)
        row.pack(fill="x", pady=2, padx=2)
        ctk.CTkLabel(row,
                     text=f"[{ts}] CYCLE #{self.cycles_done:03d}",
                     font=(self._mono, 9),
                     text_color=COLOURS["neon_green"]).pack(
            anchor="w", padx=6, pady=2)
        ctk.CTkLabel(row,
                     text=f"+{XP_PER_CYCLE} XP  ◈  {self.study_minutes.get()} min",
                     font=(self._mono, 8),
                     text_color=COLOURS["text_mid"]).pack(
            anchor="w", padx=6, pady=(0, 3))

    # ════════════════════════════════════════════════════
    #   DEEP FOCUS MODE
    # ════════════════════════════════════════════════════
    def _toggle_deep_focus(self):
        self.deep_focus_on = not self.deep_focus_on
        if self.deep_focus_on:
            self._deep_btn.configure(
                text="⚡ DEEP FOCUS: ON",
                fg_color=COLOURS["neon_purple"],
                text_color=COLOURS["bg_void"])
            self._mode_lbl.configure(
                text="◈  DEEP FOCUS — 50 MIN PROTOCOL",
                text_color=COLOURS["neon_amber"])
            self._timer_lbl.configure(text="50:00",
                                       text_color=COLOURS["neon_amber"])
            self._progress.configure(progress_color=COLOURS["neon_amber"])
            if not self.is_running:
                self.timer_seconds = 50 * 60
                self.total_seconds = self.timer_seconds
                self._update_display()
        else:
            self._deep_btn.configure(
                text="⚡ ACTIVATE DEEP FOCUS",
                fg_color=COLOURS["dim_purple"],
                text_color=COLOURS["neon_purple"])
            self._update_mode_display()

    # ════════════════════════════════════════════════════
    #   VISUAL FX
    # ════════════════════════════════════════════════════
    def _flash_screen(self):
        """Brief green flash when a cycle completes."""
        self.configure(fg_color=COLOURS["dim_cyan"])
        self.after(120, lambda: self.configure(fg_color=COLOURS["bg_void"]))

    def _flash_levelup(self):
        """Purple flash on level up."""
        for i in range(3):
            self.after(i * 200,
                       lambda: self.configure(fg_color=COLOURS["dim_purple"]))
            self.after(i * 200 + 100,
                       lambda: self.configure(fg_color=COLOURS["bg_void"]))

    def _tick_clock(self):
        now = datetime.now().strftime("[ %H:%M:%S ]  %a %d %b %Y")
        self._clock_lbl.configure(text=now)
        self.after(1000, self._tick_clock)


# ═══════════════════════════════════════════════════════════
#   DEPENDENCY CHECK + ENTRY POINT
# ═══════════════════════════════════════════════════════════
def check_deps():
    try:
        import customtkinter
        return True
    except ImportError:
        print("=" * 60)
        print("  DEPENDENCY MISSING: customtkinter")
        print("  Install with:  pip install customtkinter")
        print("=" * 60)
        return False


if __name__ == "__main__":
    if not check_deps():
        sys.exit(1)

    app = NexusFocusApp()
    app.mainloop()
