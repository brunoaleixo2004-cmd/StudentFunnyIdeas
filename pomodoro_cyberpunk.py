"""
Cyberpunk Pomodoro - Sistema de estudo com interface futurista + Spotify.

Requisitos:
    pip install customtkinter spotipy

Spotify (opcional):
    1. https://developer.spotify.com/dashboard -> Create app
    2. Redirect URI: http://127.0.0.1:8888/callback
    3. Cola Client ID + Client Secret no painel Spotify da app.

Executar:
    python pomodoro_cyberpunk.py
"""

import os
import sys
import time
import json
import threading
import webbrowser
import customtkinter as ctk
from tkinter import font as tkfont

# ---------- Spotify (lazy import) ----------
try:
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth
    SPOTIPY_AVAILABLE = True
except Exception:
    SPOTIPY_AVAILABLE = False


# ---------- Som suave ----------
def play_soft_tone(freq=520, dur=90):
    """Beep curto, grave e discreto. Não bloqueia a UI."""
    def _worker():
        try:
            if sys.platform.startswith("win"):
                import winsound
                winsound.Beep(int(freq), int(dur))
            elif sys.platform == "darwin":
                # macOS: som de sistema baixinho
                os.system("afplay /System/Library/Sounds/Tink.aiff >/dev/null 2>&1 &")
            else:
                # Linux fallback discreto
                print("\a", end="", flush=True)
        except Exception:
            pass
    threading.Thread(target=_worker, daemon=True).start()


# ---------- Paleta Cyberpunk ----------
COLOR_BG          = "#05060a"
COLOR_PANEL       = "#0b0f1a"
COLOR_PANEL_ALT   = "#10162a"
COLOR_BORDER      = "#1a2240"
COLOR_CYAN        = "#00ffff"
COLOR_MAGENTA     = "#ff00ff"
COLOR_PURPLE      = "#8a2be2"
COLOR_GREEN       = "#39ff14"
COLOR_DIM         = "#5566aa"
COLOR_TEXT        = "#d8e6ff"
COLOR_DANGER      = "#ff2e63"
COLOR_SPOTIFY     = "#1db954"


def pick_mono_font(size, weight="normal"):
    candidates = ["Orbitron", "Share Tech Mono", "OCR A Extended",
                  "Consolas", "Courier New", "Menlo", "monospace"]
    available = set(tkfont.families())
    for c in candidates:
        if c in available:
            return ctk.CTkFont(family=c, size=size, weight=weight)
    return ctk.CTkFont(family="Consolas", size=size, weight=weight)


STATS_FILE = os.path.join(os.path.expanduser("~"), ".cyberpunk_pomodoro.json")
SPOTIFY_CACHE = os.path.join(os.path.expanduser("~"), ".cyberpunk_pomodoro_spotify_cache")
SPOTIFY_SCOPE = "user-read-playback-state user-modify-playback-state user-read-currently-playing"
SPOTIFY_REDIRECT = "http://127.0.0.1:8888/callback"


def load_stats():
    try:
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("total_seconds", 0)
    d.setdefault("total_cycles", 0)
    d.setdefault("xp", 0)
    d.setdefault("level", 1)
    d.setdefault("spotify_client_id", "")
    d.setdefault("spotify_client_secret", "")
    return d


def save_stats(stats):
    try:
        with open(STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f)
    except Exception:
        pass


# ============================================================
class PomodoroApp(ctk.CTk):
    XP_PER_CYCLE = 25
    XP_PER_LEVEL = 100

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("◣ CYBER//POMODORO v1.1 ◢")
        self.geometry("1180x720")
        self.minsize(1040, 660)
        self.configure(fg_color=COLOR_BG)

        # Fontes
        self.font_digital = pick_mono_font(96, "bold")
        self.font_h1      = pick_mono_font(20, "bold")
        self.font_h2      = pick_mono_font(14, "bold")
        self.font_body    = pick_mono_font(12)
        self.font_small   = pick_mono_font(10)
        self.font_btn     = pick_mono_font(13, "bold")

        # Estado
        self.study_min = ctk.IntVar(value=25)
        self.break_min = ctk.IntVar(value=5)
        self.is_running = False
        self.is_paused_mode = False
        self.remaining = self.study_min.get() * 60
        self.total_for_phase = self.remaining
        self.after_id = None
        self.cycles_session = 0
        self.deep_focus = False
        self.session_seconds_studied = 0

        self.stats = load_stats()

        # Spotify
        self.sp = None
        self.spotify_auto_pause = ctk.BooleanVar(value=True)
        self._spotify_poll_id = None

        self._build_ui()
        self._refresh_timer_label()
        self._refresh_stats_panel()
        self._refresh_xp_panel()

        # tenta auto-login se tiver credenciais e cache
        if SPOTIPY_AVAILABLE and self.stats["spotify_client_id"] and os.path.exists(SPOTIFY_CACHE):
            self.after(300, lambda: self.connect_spotify(silent=True))

    # ---------- UI ----------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        self.main_panel = ctk.CTkFrame(
            self, fg_color=COLOR_PANEL, border_color=COLOR_CYAN,
            border_width=2, corner_radius=14,
        )
        self.main_panel.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        self.main_panel.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self.main_panel, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 8))
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text="◣ CYBER // POMODORO ◢",
                     text_color=COLOR_MAGENTA, font=self.font_h1)\
            .grid(row=0, column=0, sticky="w")
        self.mode_label = ctk.CTkLabel(header, text="● STUDY MODE",
                                       text_color=COLOR_CYAN, font=self.font_h2)
        self.mode_label.grid(row=0, column=2, sticky="e")

        self.timer_label = ctk.CTkLabel(self.main_panel, text="25:00",
                                        text_color=COLOR_CYAN, font=self.font_digital)
        self.timer_label.grid(row=1, column=0, pady=(20, 0))

        self.phase_sub = ctk.CTkLabel(self.main_panel,
                                      text="> ready to engage focus protocol",
                                      text_color=COLOR_DIM, font=self.font_body)
        self.phase_sub.grid(row=2, column=0, pady=(0, 16))

        self.progress = ctk.CTkProgressBar(
            self.main_panel, height=14, corner_radius=4,
            progress_color=COLOR_CYAN, fg_color=COLOR_PANEL_ALT,
            border_color=COLOR_CYAN, border_width=1,
        )
        self.progress.grid(row=3, column=0, sticky="ew", padx=40, pady=(6, 18))
        self.progress.set(0)

        cfg = ctk.CTkFrame(self.main_panel, fg_color=COLOR_PANEL_ALT,
                           corner_radius=10, border_color=COLOR_BORDER, border_width=1)
        cfg.grid(row=4, column=0, sticky="ew", padx=40, pady=(0, 14))
        cfg.grid_columnconfigure((0, 1), weight=1)
        self._build_time_input(cfg, "STUDY (min)", self.study_min, 0, COLOR_CYAN)
        self._build_time_input(cfg, "BREAK (min)", self.break_min, 1, COLOR_MAGENTA)

        btns = ctk.CTkFrame(self.main_panel, fg_color="transparent")
        btns.grid(row=5, column=0, pady=(4, 14))
        self.start_btn = self._neon_button(btns, "▶  START", COLOR_GREEN, self.start)
        self.start_btn.grid(row=0, column=0, padx=8)
        self.stop_btn = self._neon_button(btns, "■  STOP", COLOR_DANGER, self.stop)
        self.stop_btn.grid(row=0, column=1, padx=8)
        self.reset_btn = self._neon_button(btns, "↻  RESET", COLOR_PURPLE, self.reset)
        self.reset_btn.grid(row=0, column=2, padx=8)
        self.deep_btn = self._neon_button(btns, "◈  DEEP FOCUS", COLOR_MAGENTA, self.toggle_deep_focus)
        self.deep_btn.grid(row=0, column=3, padx=8)

        # Painel Spotify (dentro do main)
        self._build_spotify_panel()

        # Painel lateral
        self._build_side_panel()

    def _build_time_input(self, parent, label, var, col, color):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.grid(row=0, column=col, padx=14, pady=12, sticky="ew")
        wrap.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(wrap, text=label, text_color=color, font=self.font_h2)\
            .grid(row=0, column=0, sticky="w")
        row = ctk.CTkFrame(wrap, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=(6, 0))

        def dec():
            if var.get() > 1:
                var.set(var.get() - 1)
                if not self.is_running: self._sync_remaining()
        def inc():
            if var.get() < 180:
                var.set(var.get() + 1)
                if not self.is_running: self._sync_remaining()

        ctk.CTkButton(row, text="−", width=36, height=32,
                      fg_color=COLOR_PANEL, hover_color=COLOR_BORDER,
                      border_color=color, border_width=1, text_color=color,
                      font=self.font_btn, command=dec).pack(side="left")
        ctk.CTkLabel(row, textvariable=var, width=60, text_color=COLOR_TEXT,
                     font=pick_mono_font(20, "bold")).pack(side="left", padx=8)
        ctk.CTkButton(row, text="+", width=36, height=32,
                      fg_color=COLOR_PANEL, hover_color=COLOR_BORDER,
                      border_color=color, border_width=1, text_color=color,
                      font=self.font_btn, command=inc).pack(side="left")

    def _neon_button(self, parent, text, color, cmd, width=140, height=42):
        return ctk.CTkButton(
            parent, text=text, command=cmd,
            font=self.font_btn, width=width, height=height,
            fg_color=COLOR_PANEL_ALT, hover_color=color,
            text_color=color, border_color=color, border_width=2,
            corner_radius=8,
        )

    def _build_spotify_panel(self):
        self.spotify_frame = ctk.CTkFrame(
            self.main_panel, fg_color=COLOR_PANEL_ALT,
            border_color=COLOR_SPOTIFY, border_width=1, corner_radius=10,
        )
        self.spotify_frame.grid(row=6, column=0, sticky="ew", padx=40, pady=(0, 22))
        self.spotify_frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self.spotify_frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text="♪ SPOTIFY LINK",
                     text_color=COLOR_SPOTIFY, font=self.font_h2)\
            .grid(row=0, column=0, sticky="w")
        self.sp_status = ctk.CTkLabel(header, text="○ offline",
                                      text_color=COLOR_DIM, font=self.font_small)
        self.sp_status.grid(row=0, column=2, sticky="e")

        self.sp_track = ctk.CTkLabel(
            self.spotify_frame,
            text="not connected — paste credentials below" if SPOTIPY_AVAILABLE
                 else "spotipy not installed: pip install spotipy",
            text_color=COLOR_TEXT, font=self.font_body, anchor="w",
        )
        self.sp_track.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))

        # Credenciais (mostra só se ainda não há)
        self.cred_frame = ctk.CTkFrame(self.spotify_frame, fg_color="transparent")
        self.cred_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 8))
        self.cred_frame.grid_columnconfigure((0, 1), weight=1)

        self.cid_entry = ctk.CTkEntry(self.cred_frame, placeholder_text="Client ID",
                                      fg_color=COLOR_BG, border_color=COLOR_BORDER,
                                      text_color=COLOR_TEXT, font=self.font_body)
        self.cid_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.csec_entry = ctk.CTkEntry(self.cred_frame, placeholder_text="Client Secret",
                                       fg_color=COLOR_BG, border_color=COLOR_BORDER,
                                       text_color=COLOR_TEXT, font=self.font_body, show="•")
        self.csec_entry.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        if self.stats["spotify_client_id"]:
            self.cid_entry.insert(0, self.stats["spotify_client_id"])
        if self.stats["spotify_client_secret"]:
            self.csec_entry.insert(0, self.stats["spotify_client_secret"])

        # Controles
        controls = ctk.CTkFrame(self.spotify_frame, fg_color="transparent")
        controls.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 12))

        self.sp_connect_btn = self._neon_button(
            controls, "CONNECT", COLOR_SPOTIFY,
            lambda: self.connect_spotify(silent=False), width=110, height=34,
        )
        self.sp_connect_btn.grid(row=0, column=0, padx=(0, 8))

        self.sp_prev = self._neon_button(controls, "⏮", COLOR_SPOTIFY,
                                         self.spotify_prev, width=46, height=34)
        self.sp_prev.grid(row=0, column=1, padx=4)
        self.sp_play = self._neon_button(controls, "⏯", COLOR_SPOTIFY,
                                         self.spotify_toggle, width=46, height=34)
        self.sp_play.grid(row=0, column=2, padx=4)
        self.sp_next = self._neon_button(controls, "⏭", COLOR_SPOTIFY,
                                         self.spotify_next, width=46, height=34)
        self.sp_next.grid(row=0, column=3, padx=4)

        self.sp_auto_chk = ctk.CTkCheckBox(
            controls, text="auto-pause on break", variable=self.spotify_auto_pause,
            text_color=COLOR_DIM, font=self.font_small,
            fg_color=COLOR_SPOTIFY, hover_color=COLOR_SPOTIFY,
            border_color=COLOR_SPOTIFY, checkmark_color=COLOR_BG,
        )
        self.sp_auto_chk.grid(row=0, column=4, padx=(16, 0))

    def _build_side_panel(self):
        self.side = ctk.CTkFrame(self, fg_color=COLOR_PANEL,
                                 border_color=COLOR_MAGENTA, border_width=2, corner_radius=14)
        self.side.grid(row=0, column=1, sticky="nsew", padx=(0, 16), pady=16)
        self.side.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.side, text="◢ SYSTEM STATS ◣",
                     text_color=COLOR_MAGENTA, font=self.font_h1)\
            .grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 4))

        self.cycle_card = self._stat_card(self.side, "CURRENT CYCLES", "0", COLOR_CYAN)
        self.cycle_card["frame"].grid(row=1, column=0, sticky="ew", padx=18, pady=8)
        self.total_card = self._stat_card(self.side, "TOTAL CYCLES (ALL TIME)", "0", COLOR_MAGENTA)
        self.total_card["frame"].grid(row=2, column=0, sticky="ew", padx=18, pady=8)
        self.time_card = self._stat_card(self.side, "TIME STUDIED (ALL TIME)", "00h 00m", COLOR_PURPLE)
        self.time_card["frame"].grid(row=3, column=0, sticky="ew", padx=18, pady=8)

        xp_frame = ctk.CTkFrame(self.side, fg_color=COLOR_PANEL_ALT,
                                border_color=COLOR_BORDER, border_width=1, corner_radius=10)
        xp_frame.grid(row=4, column=0, sticky="ew", padx=18, pady=(14, 8))
        xp_frame.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(xp_frame, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        head.grid_columnconfigure(0, weight=1)
        self.level_label = ctk.CTkLabel(head, text="LVL 01",
                                        text_color=COLOR_GREEN, font=self.font_h2)
        self.level_label.grid(row=0, column=0, sticky="w")
        self.xp_label = ctk.CTkLabel(head, text="0 / 100 XP",
                                     text_color=COLOR_DIM, font=self.font_small)
        self.xp_label.grid(row=0, column=1, sticky="e")
        self.xp_bar = ctk.CTkProgressBar(xp_frame, height=10, progress_color=COLOR_GREEN,
                                         fg_color=COLOR_BG, border_color=COLOR_GREEN, border_width=1)
        self.xp_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self.xp_bar.set(0)

        ctk.CTkLabel(self.side, text="// EVENT LOG",
                     text_color=COLOR_CYAN, font=self.font_h2)\
            .grid(row=5, column=0, sticky="w", padx=22, pady=(8, 4))
        self.log_box = ctk.CTkTextbox(self.side, height=160, fg_color=COLOR_BG,
                                      text_color=COLOR_GREEN, font=pick_mono_font(11),
                                      border_color=COLOR_BORDER, border_width=1, corner_radius=8)
        self.log_box.grid(row=6, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self.side.grid_rowconfigure(6, weight=1)
        self.log("system online. awaiting input.")

    def _stat_card(self, parent, title, value, color):
        f = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT,
                         border_color=COLOR_BORDER, border_width=1, corner_radius=10)
        f.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(f, text=title, text_color=COLOR_DIM, font=self.font_small)\
            .grid(row=0, column=0, sticky="w", padx=12, pady=(8, 0))
        lbl = ctk.CTkLabel(f, text=value, text_color=color,
                           font=pick_mono_font(22, "bold"))
        lbl.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 10))
        return {"frame": f, "value": lbl}

    # ---------- Pomodoro ----------
    def _sync_remaining(self):
        minutes = self.break_min.get() if self.is_paused_mode else self.study_min.get()
        self.remaining = minutes * 60
        self.total_for_phase = self.remaining
        self.progress.set(0)
        self._refresh_timer_label()

    def start(self):
        if self.is_running: return
        self.is_running = True
        if self.remaining <= 0: self._sync_remaining()
        self.log(("break" if self.is_paused_mode else "study") + " phase started.")
        play_soft_tone(520, 80)
        self._tick()

    def stop(self):
        if not self.is_running: return
        self.is_running = False
        if self.after_id:
            self.after_cancel(self.after_id)
            self.after_id = None
        self.log("timer paused.")

    def reset(self):
        self.stop()
        self.is_paused_mode = False
        self._update_mode_visuals()
        self._sync_remaining()
        self.log("timer reset.")

    def toggle_deep_focus(self):
        self.deep_focus = not self.deep_focus
        if self.deep_focus:
            self.study_min.set(50)
            self.break_min.set(10)
            self.side.grid_remove()
            self.grid_columnconfigure(0, weight=1)
            self.grid_columnconfigure(1, weight=0)
            self.deep_btn.configure(text="◈  EXIT DEEP", text_color=COLOR_GREEN,
                                    border_color=COLOR_GREEN, hover_color=COLOR_GREEN)
            self.main_panel.configure(border_color=COLOR_MAGENTA)
            self.log("deep focus engaged.")
        else:
            self.side.grid()
            self.grid_columnconfigure(0, weight=3)
            self.grid_columnconfigure(1, weight=2)
            self.deep_btn.configure(text="◈  DEEP FOCUS", text_color=COLOR_MAGENTA,
                                    border_color=COLOR_MAGENTA, hover_color=COLOR_MAGENTA)
            self.main_panel.configure(border_color=COLOR_CYAN)
            self.log("deep focus disengaged.")
        if not self.is_running: self._sync_remaining()

    def _tick(self):
        if not self.is_running: return
        self._refresh_timer_label()
        pct = 1 - (self.remaining / self.total_for_phase) if self.total_for_phase else 0
        self.progress.set(max(0, min(1, pct)))
        if not self.is_paused_mode:
            self.session_seconds_studied += 1
        if self.remaining <= 0:
            self._phase_complete()
            return
        self.remaining -= 1
        self.after_id = self.after(1000, self._tick)

    def _phase_complete(self):
        self.is_running = False
        # som suave único
        play_soft_tone(480, 110)

        if not self.is_paused_mode:
            self.cycles_session += 1
            self.stats["total_cycles"] += 1
            self.stats["total_seconds"] += self.total_for_phase
            self._add_xp(self.XP_PER_CYCLE)
            save_stats(self.stats)
            self.log(f"cycle #{self.cycles_session} complete. +{self.XP_PER_CYCLE} XP")
            self.is_paused_mode = True
            if self.spotify_auto_pause.get():
                self._spotify_safe(lambda: self.sp.pause_playback(), "auto-pause")
        else:
            self.log("break finished. back to work.")
            self.is_paused_mode = False
            if self.spotify_auto_pause.get():
                self._spotify_safe(lambda: self.sp.start_playback(), "auto-resume")

        self._update_mode_visuals()
        self._sync_remaining()
        self._refresh_stats_panel()
        self.after(800, self.start)

    def _refresh_timer_label(self):
        m, s = divmod(max(0, self.remaining), 60)
        self.timer_label.configure(text=f"{m:02d}:{s:02d}")

    def _update_mode_visuals(self):
        if self.is_paused_mode:
            self.mode_label.configure(text="● BREAK MODE", text_color=COLOR_MAGENTA)
            self.timer_label.configure(text_color=COLOR_MAGENTA)
            self.progress.configure(progress_color=COLOR_MAGENTA, border_color=COLOR_MAGENTA)
            self.phase_sub.configure(text="> rest cycle :: recharging neural buffers")
        else:
            self.mode_label.configure(text="● STUDY MODE", text_color=COLOR_CYAN)
            self.timer_label.configure(text_color=COLOR_CYAN)
            self.progress.configure(progress_color=COLOR_CYAN, border_color=COLOR_CYAN)
            self.phase_sub.configure(text="> focus protocol active :: do not disengage")

    def _refresh_stats_panel(self):
        self.cycle_card["value"].configure(text=str(self.cycles_session))
        self.total_card["value"].configure(text=str(self.stats["total_cycles"]))
        total_min = self.stats["total_seconds"] // 60
        h, m = divmod(total_min, 60)
        self.time_card["value"].configure(text=f"{h:02d}h {m:02d}m")

    def _refresh_xp_panel(self):
        xp = self.stats["xp"]; lvl = self.stats["level"]
        self.level_label.configure(text=f"LVL {lvl:02d}")
        self.xp_label.configure(text=f"{xp} / {self.XP_PER_LEVEL} XP")
        self.xp_bar.set(xp / self.XP_PER_LEVEL)

    def _add_xp(self, amount):
        self.stats["xp"] += amount
        while self.stats["xp"] >= self.XP_PER_LEVEL:
            self.stats["xp"] -= self.XP_PER_LEVEL
            self.stats["level"] += 1
            self.log(f"⚡ LEVEL UP! now level {self.stats['level']}")
            play_soft_tone(660, 100)
        self._refresh_xp_panel()

    def log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")

    # ---------- Spotify ----------
    def connect_spotify(self, silent=False):
        if not SPOTIPY_AVAILABLE:
            self.log("spotipy not installed. run: pip install spotipy")
            return
        cid = self.cid_entry.get().strip()
        csec = self.csec_entry.get().strip()
        if not cid or not csec:
            self.log("provide Client ID and Client Secret.")
            return
        self.stats["spotify_client_id"] = cid
        self.stats["spotify_client_secret"] = csec
        save_stats(self.stats)

        self.sp_status.configure(text="… connecting", text_color=COLOR_DIM)

        def _do():
            try:
                auth = SpotifyOAuth(
                    client_id=cid, client_secret=csec,
                    redirect_uri=SPOTIFY_REDIRECT, scope=SPOTIFY_SCOPE,
                    cache_path=SPOTIFY_CACHE, open_browser=True,
                )
                # se já houver cache válida não abre browser
                token = auth.get_cached_token()
                if not token and not silent:
                    self.after(0, lambda: self.log("opening browser for spotify auth…"))
                self.sp = spotipy.Spotify(auth_manager=auth)
                me = self.sp.current_user()
                self.after(0, lambda: self._on_spotify_connected(me))
            except Exception as e:
                err = str(e)
                self.after(0, lambda: self._on_spotify_error(err))
        threading.Thread(target=_do, daemon=True).start()

    def _on_spotify_connected(self, me):
        name = me.get("display_name") or me.get("id", "user")
        self.sp_status.configure(text=f"● {name}", text_color=COLOR_SPOTIFY)
        self.log(f"spotify connected as {name}.")
        self.cred_frame.grid_remove()
        self._poll_spotify()

    def _on_spotify_error(self, err):
        self.sp = None
        self.sp_status.configure(text="○ error", text_color=COLOR_DANGER)
        short = err if len(err) < 120 else err[:117] + "..."
        self.log(f"spotify error: {short}")

    def _spotify_safe(self, fn, label=""):
        if not self.sp: return
        def _do():
            try: fn()
            except Exception as e:
                self.after(0, lambda: self.log(f"spotify {label} failed: {e}"))
        threading.Thread(target=_do, daemon=True).start()

    def spotify_toggle(self):
        if not self.sp: return
        def _do():
            try:
                cur = self.sp.current_playback()
                if cur and cur.get("is_playing"):
                    self.sp.pause_playback()
                else:
                    self.sp.start_playback()
            except Exception as e:
                self.after(0, lambda: self.log(f"spotify toggle failed: {e}"))
        threading.Thread(target=_do, daemon=True).start()

    def spotify_next(self): self._spotify_safe(lambda: self.sp.next_track(), "next")
    def spotify_prev(self): self._spotify_safe(lambda: self.sp.previous_track(), "prev")

    def _poll_spotify(self):
        if not self.sp: return
        def _do():
            try:
                cur = self.sp.current_playback()
                if cur and cur.get("item"):
                    item = cur["item"]
                    name = item.get("name", "?")
                    artists = ", ".join(a["name"] for a in item.get("artists", []))
                    icon = "▶" if cur.get("is_playing") else "❚❚"
                    text = f"{icon}  {name} — {artists}"
                else:
                    text = "— nothing playing —"
                self.after(0, lambda: self.sp_track.configure(text=text))
            except Exception:
                pass
        threading.Thread(target=_do, daemon=True).start()
        self._spotify_poll_id = self.after(5000, self._poll_spotify)


def main():
    PomodoroApp().mainloop()


if __name__ == "__main__":
    main()
