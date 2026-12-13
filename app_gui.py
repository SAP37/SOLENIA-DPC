import ctypes
import json
import os
import threading
import time
import tkinter as tk
import warnings
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw, ImageFont, ImageTk

import crypto_core
from crypto_core import (
    DEFAULT_ENCRYPTED_EXT,
    ENCRYPTED_EXT,
    SESSIONS,
    AlgoName,
    activer_authentification_repertoire,
    debloquer_repertoire_avec_cle,
    etat_authentification,
    verifier_acces_repertoire,
)
from telemetry_store import load_telemetry, record_operation

warnings.filterwarnings("ignore", message="Tight layout not applied.*")

APP_TITLE = "SOLENIA - DataProtection"
APP_USER_MODEL_ID = "SOLENIA.DataProtection.App.1"
BIBLE_QUOTE = (
    "« Garde ton cœur plus que toute autre chose, "
    "car de lui viennent les sources de la vie. » — Proverbes 4:23"
)

PROJECT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PROJECT_DIR / "assets"
BG_CANDIDATES = [
    ASSETS_DIR / "bg_solenia.png",
    ASSETS_DIR / "bg_solenia.jpg",
    ASSETS_DIR / "bg_solenia.jpeg",
]

# Répertoires masqués manuellement du dashboard (introuvables / supprimés / renommés)
HIDDEN_FILE = Path(crypto_core.PROGRAM_ROOT) / ".log" / "dashboard_hidden.json"

# Délais d'inactivité avant reverrouillage automatique d'un répertoire
SESSION_CHOICES: dict[str, int] = {
    "1 min": 60,
    "2 min": 120,
    "5 min": 300,
    "10 min": 600,
    "15 min": 900,
    "30 min": 1800,
}
SESSION_DEFAULT_LABEL = "5 min"

THEMES = {
    "Blanc": {
        "mode": "light",
        "bg_main": "#F1F5F9",
        "card_bg": "#FFFFFF",
        "border_color": "#CBD5E1",
        "text_main": "#0F172A",
        "text_muted": "#475569",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "grad_bottom": "#93C5FD",
        "grad_top": "#EFF6FF",
        "chart_bg": "#FFFFFF",
        "chart_fg": "#0F172A",
        "grid_color": "#E2E8F0",
        "tree_bg": "#FFFFFF",
        "tree_fg": "#0F172A",
        "tree_header_bg": "#E2E8F0",
        "tree_sel_bg": "#DBEAFE",
        "tree_sel_fg": "#0F172A",
    },
    "Noir": {
        "mode": "dark",
        "bg_main": "#090D14",
        "card_bg": "#111827",
        "border_color": "#1F2937",
        "text_main": "#F9FAFB",
        "text_muted": "#9CA3AF",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "grad_bottom": "#1E293B",
        "grad_top": "#070A10",
        "chart_bg": "#111827",
        "chart_fg": "#F9FAFB",
        "grid_color": "#263244",
        "tree_bg": "#0F1622",
        "tree_fg": "#E5E7EB",
        "tree_header_bg": "#1E293B",
        "tree_sel_bg": "#1D4ED8",
        "tree_sel_fg": "#FFFFFF",
    },
    "Bleu-Violet": {
        "mode": "dark",
        "bg_main": "#0E0B1E",
        "card_bg": "#171330",
        "border_color": "#2B2454",
        "text_main": "#F5F3FF",
        "text_muted": "#C4B5FD",
        "accent": "#7C3AED",
        "accent_hover": "#6D28D9",
        "grad_bottom": "#4F46E5",
        "grad_top": "#170F2E",
        "chart_bg": "#171330",
        "chart_fg": "#F5F3FF",
        "grid_color": "#312A5E",
        "tree_bg": "#120E26",
        "tree_fg": "#EDE9FE",
        "tree_header_bg": "#251E4A",
        "tree_sel_bg": "#6D28D9",
        "tree_sel_fg": "#FFFFFF",
    },
    "Dégradé Bas → Haut": {
        "mode": "dark",
        "bg_main": "#09111E",
        "card_bg": "#111D30",
        "border_color": "#1E304D",
        "text_main": "#F8FAFC",
        "text_muted": "#CBD5E1",
        "accent": "#6366F1",
        "accent_hover": "#4F46E5",
        "grad_bottom": "#2563EB",
        "grad_top": "#070B14",
        "chart_bg": "#111D30",
        "chart_fg": "#F8FAFC",
        "grid_color": "#293B59",
        "tree_bg": "#0D1726",
        "tree_fg": "#E2E8F0",
        "tree_header_bg": "#1B2C47",
        "tree_sel_bg": "#2563EB",
        "tree_sel_fg": "#FFFFFF",
    },
}


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    return (int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _norm(path: str | Path) -> str:
    """Normalise un chemin pour les comparaisons (casse Windows, séparateurs)."""
    return os.path.normcase(os.path.normpath(str(path)))


def _set_windows_app_id() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass


def _load_s_font(font_size: int) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, font_size)
            except Exception:
                pass
    return ImageFont.load_default()


def _build_solenia_square_logo(size: int = 256) -> Image.Image:
    """Anneau carré bleu à bords arrondis avec un 'S' centré."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.08)
    stroke_w = max(4, int(size * 0.14))
    radius = max(6, int(size * 0.22))

    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        outline="#1D78E6",
        width=stroke_w,
    )

    font_size = int(size * 0.46)
    font = _load_s_font(font_size)
    bbox = draw.textbbox((0, 0), "S", font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1]

    draw.text((tx, ty), "S", fill="#FFFFFF", font=font)
    return img


class SoleniaApp(ctk.CTk):
    def __init__(self) -> None:
        _set_windows_app_id()
        super().__init__()

        self.title(APP_TITLE)
        self.geometry("1220x860")
        self.minsize(980, 680)
        self.resizable(True, True)

        self._window_icon_photo: ImageTk.PhotoImage | None = None
        self._apply_solution_logo()

        self.current_theme_name = "Bleu-Violet"
        self.target_mode = tk.StringVar(value="dir")
        self.algo_var = tk.StringVar(value="aes-gcm")
        self.password_var = tk.StringVar(value="")
        self.show_pwd_var = tk.BooleanVar(value=False)
        self.auto_encrypt_var = tk.BooleanVar(value=False)
        self.theme_var = tk.StringVar(value=self.current_theme_name)
        self.session_var = tk.StringVar(value=SESSION_DEFAULT_LABEL)

        # Un verrou PAR répertoire : des opérations sur des répertoires différents
        # peuvent s'exécuter en parallèle sans se bloquer mutuellement.
        self._dir_locks: dict[str, threading.Lock] = {}
        self._dir_locks_guard = threading.Lock()

        # Répertoires masqués du dashboard (introuvables / renommés / supprimés)
        self._hidden: set[str] = self._load_hidden()

        SESSIONS.delai = float(SESSION_CHOICES[SESSION_DEFAULT_LABEL])

        self._bg_pil: Image.Image | None = None
        self._bg_photo: ImageTk.PhotoImage | None = None
        for cand in BG_CANDIDATES:
            if cand.exists():
                try:
                    self._bg_pil = Image.open(cand).convert("RGBA")
                    break
                except Exception:
                    pass

        self._build_ui()
        self.apply_theme(self.current_theme_name)
        self.refresh_dashboard()
        self._update_controls()
        self._start_auto_encrypt_watcher()
        self.after(1000, self._tick)

    # ------------------------------------------------------------------
    # Icône
    # ------------------------------------------------------------------
    def _apply_solution_logo(self) -> None:
        """Applique l'anneau carré bleu avec 'S' sur la fenêtre et la barre des tâches Windows."""
        logo_pil = _build_solenia_square_logo(256)

        if os.name == "nt":
            try:
                cache_dir = Path(crypto_core.PROGRAM_ROOT) / ".log"
                cache_dir.mkdir(parents=True, exist_ok=True)
                ico_path = cache_dir / "solenia_s_logo.ico"
                logo_pil.save(
                    ico_path,
                    format="ICO",
                    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)],
                )
                self.iconbitmap(default=str(ico_path))
                self.after(150, lambda p=str(ico_path): self._reapply_ico(p))
            except Exception:
                pass

        try:
            self._window_icon_photo = ImageTk.PhotoImage(logo_pil)
            self.wm_iconphoto(True, self._window_icon_photo)
        except Exception:
            pass

    def _reapply_ico(self, ico_path: str) -> None:
        try:
            if self.winfo_exists():
                self.iconbitmap(default=ico_path)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Répertoires masqués du dashboard
    # ------------------------------------------------------------------
    def _load_hidden(self) -> set[str]:
        try:
            if HIDDEN_FILE.exists():
                data = json.loads(HIDDEN_FILE.read_text(encoding="utf-8"))
                return {_norm(p) for p in data}
        except Exception:
            pass
        return set()

    def _save_hidden(self) -> None:
        try:
            HIDDEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            HIDDEN_FILE.write_text(json.dumps(sorted(self._hidden), indent=2), encoding="utf-8")
        except Exception:
            pass

    def _hide_path(self, path: str) -> None:
        self._hidden.add(_norm(path))
        self._save_hidden()

    def _unhide_path(self, path: str) -> None:
        key = _norm(path)
        if key in self._hidden:
            self._hidden.discard(key)
            self._save_hidden()

    # ------------------------------------------------------------------
    # Verrous par répertoire
    # ------------------------------------------------------------------
    def _get_dir_lock(self, target: str | Path) -> threading.Lock:
        try:
            key = _norm(Path(target).resolve())
        except Exception:
            key = _norm(target)
        with self._dir_locks_guard:
            lock = self._dir_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._dir_locks[key] = lock
            return lock

    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.root_container = ctk.CTkFrame(self, corner_radius=0, border_width=0)
        self.root_container.pack(fill="both", expand=True)

        self.bg_canvas = tk.Canvas(self.root_container, highlightthickness=0, bd=0)
        self.bg_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bg_canvas.bind("<Configure>", self._redraw_background)

        self.main_scroll = ctk.CTkScrollableFrame(
            self.root_container,
            fg_color="transparent",
            corner_radius=0,
            border_width=0,
        )
        self.main_scroll.place(relx=0.015, rely=0.015, relwidth=0.97, relheight=0.942)

        self.header_card = ctk.CTkFrame(
            self.main_scroll, corner_radius=12, border_width=1
        )
        self.header_card.pack(fill="x", pady=(0, 14))

        self.grad_canvas = tk.Canvas(
            self.header_card, height=120, highlightthickness=0, bd=0
        )
        self.grad_canvas.pack(fill="x", expand=True)
        self.grad_canvas.bind("<Configure>", self._redraw_header_gradient)

        self.status_bar = ctk.CTkFrame(
            self.root_container, height=28, corner_radius=0, border_width=0
        )
        self.status_bar.place(relx=0, rely=0.962, relwidth=1, relheight=0.038)
        self.status_label = ctk.CTkLabel(
            self.status_bar,
            text=f"Prêt — SOLENIA - DataProtection (auto : {DEFAULT_ENCRYPTED_EXT} ; support : .solenia & .enc)",
            anchor="w",
            padx=14,
        )
        self.status_label.pack(side="left", fill="x", expand=True)

        self.body_grid = ctk.CTkFrame(
            self.main_scroll, fg_color="transparent", border_width=0
        )
        self.body_grid.pack(fill="both", expand=True)
        self.body_grid.grid_columnconfigure(0, weight=6, minsize=390)
        self.body_grid.grid_columnconfigure(1, weight=7, minsize=460)
        self.body_grid.grid_rowconfigure(0, weight=1)

        # --- COLONNE GAUCHE ---
        self.left_card = ctk.CTkFrame(
            self.body_grid, corner_radius=12, border_width=1
        )
        self.left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=2)

        ctk.CTkLabel(
            self.left_card,
            text="Contrôle & Chiffrement",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(anchor="w", padx=18, pady=(16, 10))

        mode_row = ctk.CTkFrame(self.left_card, fg_color="transparent")
        mode_row.pack(fill="x", padx=18, pady=(2, 10))
        ctk.CTkLabel(mode_row, text="Cible :", font=ctk.CTkFont(weight="bold")).pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkRadioButton(
            mode_row,
            text="Répertoire",
            variable=self.target_mode,
            value="dir",
            command=self._update_controls,
        ).pack(side="left", padx=(0, 16))
        ctk.CTkRadioButton(
            mode_row,
            text="Fichier unique",
            variable=self.target_mode,
            value="file",
            command=self._update_controls,
        ).pack(side="left")

        path_row = ctk.CTkFrame(self.left_card, fg_color="transparent")
        path_row.pack(fill="x", padx=18, pady=(0, 12))
        path_row.grid_columnconfigure(0, weight=1)

        self.path_entry = ctk.CTkEntry(
            path_row,
            height=34,
            placeholder_text="Sélectionnez un répertoire ou un fichier...",
        )
        self.path_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.path_entry.bind("<KeyRelease>", lambda _e: self._update_controls())
        self.browse_btn = ctk.CTkButton(
            path_row,
            text="Parcourir...",
            height=34,
            width=112,
            command=self.browse_target,
        )
        self.browse_btn.grid(row=0, column=1)

        algo_row = ctk.CTkFrame(self.left_card, fg_color="transparent")
        algo_row.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(algo_row, text="Algorithme :", font=ctk.CTkFont(weight="bold")).pack(
            side="left", padx=(0, 12)
        )
        self.algo_seg = ctk.CTkSegmentedButton(
            algo_row,
            height=32,
            values=["aes-gcm", "chacha20"],
            variable=self.algo_var,
        )
        self.algo_seg.pack(side="left", fill="x", expand=True)

        # --- Session d'accès (par répertoire) ---
        session_row = ctk.CTkFrame(self.left_card, fg_color="transparent")
        session_row.pack(fill="x", padx=18, pady=(0, 6))
        ctk.CTkLabel(
            session_row, text="Reverrouillage auto :", font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(0, 10))
        self.session_menu = ctk.CTkOptionMenu(
            session_row,
            values=list(SESSION_CHOICES.keys()),
            variable=self.session_var,
            width=90,
            command=self.on_session_timeout_changed,
        )
        self.session_menu.pack(side="left")
        self.btn_lock = ctk.CTkButton(
            session_row,
            text="Verrouiller",
            width=100,
            height=30,
            fg_color="#475569",
            hover_color="#334155",
            command=self.on_lock_now,
        )
        self.btn_lock.pack(side="right")

        self.auth_state_label = ctk.CTkLabel(
            self.left_card,
            text="Sélectionnez un répertoire pour voir son état d'accès.",
            anchor="w",
            justify="left",
            wraplength=430,
        )
        self.auth_state_label.pack(fill="x", padx=18, pady=(0, 12))

        pwd_row = ctk.CTkFrame(self.left_card, fg_color="transparent")
        pwd_row.pack(fill="x", padx=18, pady=(0, 12))
        pwd_row.grid_columnconfigure(0, weight=1)

        self.pwd_entry = ctk.CTkEntry(
            pwd_row,
            height=34,
            placeholder_text="Mot de passe de chiffrement",
            textvariable=self.password_var,
            show="*",
        )
        self.pwd_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkCheckBox(
            pwd_row,
            text="Voir",
            variable=self.show_pwd_var,
            width=64,
            command=self.toggle_password,
        ).grid(row=0, column=1)

        ctk.CTkCheckBox(
            self.left_card,
            text=f"Chiffrement automatique des nouveaux fichiers ({DEFAULT_ENCRYPTED_EXT})",
            variable=self.auto_encrypt_var,
        ).pack(anchor="w", padx=18, pady=(2, 16))

        actions_box = ctk.CTkFrame(self.left_card, fg_color="transparent")
        actions_box.pack(fill="x", padx=18, pady=(0, 14))
        actions_box.grid_columnconfigure(0, weight=1)
        actions_box.grid_columnconfigure(1, weight=1)

        self.btn_encrypt = ctk.CTkButton(
            actions_box,
            text="Chiffrer / Verrouiller",
            height=36,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.on_encrypt,
        )
        self.btn_encrypt.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))

        self.btn_decrypt = ctk.CTkButton(
            actions_box,
            text="Déchiffrer / Déverrouiller",
            height=36,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.on_decrypt,
        )
        self.btn_decrypt.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        self.btn_auth = ctk.CTkButton(
            actions_box,
            text="Activer l'authentification",
            height=36,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self.on_auth_dir,
        )
        self.btn_auth.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))

        self.btn_test = ctk.CTkButton(
            actions_box,
            text="S'authentifier (répertoire)",
            height=36,
            fg_color="#4338CA",
            hover_color="#3730A3",
            command=self.on_test_dir,
        )
        self.btn_test.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        self.btn_key = ctk.CTkButton(
            actions_box,
            text="Débloquer via Clé (.key)",
            height=36,
            fg_color="#D97706",
            hover_color="#B45309",
            command=self.on_unlock_key,
        )
        self.btn_key.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 6))

        bottom_left = ctk.CTkFrame(self.left_card, fg_color="transparent")
        bottom_left.pack(fill="x", padx=18, pady=(8, 16))
        ctk.CTkButton(
            bottom_left,
            text="Actualiser Dashboard",
            height=34,
            width=165,
            command=self.refresh_dashboard,
        ).pack(side="left")
        ctk.CTkButton(
            bottom_left,
            text="Quitter",
            height=34,
            width=105,
            fg_color="#991B1B",
            hover_color="#7F1D1D",
            command=self.destroy,
        ).pack(side="right")

        # --- COLONNE DROITE ---
        self.right_card = ctk.CTkFrame(
            self.body_grid, corner_radius=12, border_width=1
        )
        self.right_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=2)

        dash_top = ctk.CTkFrame(self.right_card, fg_color="transparent")
        dash_top.pack(fill="x", padx=18, pady=(16, 10))
        ctk.CTkLabel(
            dash_top,
            text="Dashboard — Répertoires & Fichiers Protégés",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(side="left")

        kpi_row = ctk.CTkFrame(self.right_card, fg_color="transparent")
        kpi_row.pack(fill="x", padx=18, pady=(0, 12))
        for i in range(4):
            kpi_row.grid_columnconfigure(i, weight=1)

        self.kpi_boxes: list[ctk.CTkFrame] = []
        self.kpi_enc_dirs = self._make_kpi(kpi_row, 0, "Rép. Chiffrés", "0")
        self.kpi_dec_dirs = self._make_kpi(kpi_row, 1, "Rép. Déchiffrés", "0")
        self.kpi_enc_files = self._make_kpi(kpi_row, 2, "Fichiers Chiffrés", "0")
        self.kpi_dec_files = self._make_kpi(kpi_row, 3, "Fichiers Déchiffrés", "0")

        table_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        table_frame.pack(fill="x", padx=18, pady=(0, 6))

        self.tree = ttk.Treeview(
            table_frame,
            columns=("dir", "files", "status", "access"),
            show="headings",
            height=6,
            selectmode="browse",
        )
        self.tree.heading("dir", text="Répertoire (cliquer pour sélectionner)")
        self.tree.heading("files", text="Nb Fichiers")
        self.tree.heading("status", text="État")
        self.tree.heading("access", text="Accès")
        self.tree.column("dir", width=290, anchor="w")
        self.tree.column("files", width=80, anchor="center")
        self.tree.column("status", width=90, anchor="center")
        self.tree.column("access", width=80, anchor="center")
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        tree_btns = ctk.CTkFrame(self.right_card, fg_color="transparent")
        tree_btns.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkButton(
            tree_btns,
            text="Retirer la ligne sélectionnée",
            height=28,
            width=180,
            fg_color="#475569",
            hover_color="#334155",
            command=self.on_remove_selected,
        ).pack(side="left")
        ctk.CTkButton(
            tree_btns,
            text="Nettoyer les introuvables",
            height=28,
            width=170,
            fg_color="#475569",
            hover_color="#334155",
            command=self.on_clean_missing,
        ).pack(side="right")

        charts_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        charts_frame.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        charts_frame.grid_columnconfigure(0, weight=1)
        charts_frame.grid_columnconfigure(1, weight=1)
        charts_frame.grid_rowconfigure(0, weight=1)

        self.fig_monthly = Figure(figsize=(4.6, 2.7), dpi=100)
        self.ax_monthly = self.fig_monthly.add_subplot(111)
        self.canvas_monthly = FigureCanvasTkAgg(self.fig_monthly, master=charts_frame)
        self.canvas_monthly.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.fig_totals = Figure(figsize=(4.6, 2.7), dpi=100)
        self.ax_totals = self.fig_totals.add_subplot(111)
        self.canvas_totals = FigureCanvasTkAgg(self.fig_totals, master=charts_frame)
        self.canvas_totals.get_tk_widget().grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    def _make_kpi(
        self, parent: ctk.CTkFrame, col: int, title: str, initial: str
    ) -> ctk.CTkLabel:
        box = ctk.CTkFrame(parent, corner_radius=10, border_width=1)
        box.grid(row=0, column=col, sticky="ew", padx=4)
        self.kpi_boxes.append(box)
        ctk.CTkLabel(box, text=title, font=ctk.CTkFont(size=11)).pack(pady=(8, 0))
        val_lbl = ctk.CTkLabel(
            box, text=initial, font=ctk.CTkFont(size=16, weight="bold")
        )
        val_lbl.pack(pady=(0, 8))
        return val_lbl

    def _apply_scroll_and_tree_theme(self, cfg: dict) -> None:
        """Élimine toute bande blanche autour de CTkScrollableFrame et stylise le Treeview."""
        bg_main = cfg["bg_main"]
        border = cfg["border_color"]

        try:
            self.main_scroll._parent_canvas.configure(
                bg=bg_main, highlightthickness=0, bd=0
            )
            self.main_scroll._parent_frame.configure(fg_color=bg_main)
        except Exception:
            pass

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Treeview",
            background=cfg["tree_bg"],
            foreground=cfg["tree_fg"],
            fieldbackground=cfg["tree_bg"],
            bordercolor=border,
            lightcolor=border,
            darkcolor=border,
            rowheight=24,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=cfg["tree_header_bg"],
            foreground=cfg["text_main"],
            bordercolor=border,
            lightcolor=border,
            darkcolor=border,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview.Heading",
            background=[("active", cfg["accent"])],
            foreground=[("active", "#FFFFFF")],
        )
        style.map(
            "Treeview",
            background=[("selected", cfg["tree_sel_bg"])],
            foreground=[("selected", cfg["tree_sel_fg"])],
        )
        # Lignes dont le répertoire n'existe plus : rouge
        self.tree.tag_configure("missing", foreground="#EF4444")

    def _redraw_header_gradient(self, event: tk.Event | None = None) -> None:
        c = self.grad_canvas
        w = max(c.winfo_width(), 400)
        h = max(c.winfo_height(), 120)
        c.delete("all")

        t_cfg = THEMES[self.current_theme_name]
        c_bot = hex_to_rgb(t_cfg["grad_bottom"])
        c_top = hex_to_rgb(t_cfg["grad_top"])

        for y in range(h):
            ratio = (h - 1 - y) / max(1, h - 1)
            r = int(c_bot[0] + ratio * (c_top[0] - c_bot[0]))
            g = int(c_bot[1] + ratio * (c_top[1] - c_bot[1]))
            b = int(c_bot[2] + ratio * (c_top[2] - c_bot[2]))
            c.create_line(0, y, w, y, fill=rgb_to_hex((r, g, b)))

        fg = t_cfg["text_main"]
        muted = t_cfg["text_muted"]

        c.create_text(
            22,
            28,
            text=APP_TITLE,
            anchor="w",
            fill=fg,
            font=("Segoe UI", 20, "bold"),
        )
        c.create_text(
            22,
            63,
            text=BIBLE_QUOTE,
            anchor="w",
            fill=muted,
            font=("Segoe UI", 10, "italic"),
        )
        c.create_text(
            22,
            92,
            text=f"Dégradé actif : Bas → Haut  |  Auto : {DEFAULT_ENCRYPTED_EXT}  |  Formats : .solenia & .enc",
            anchor="w",
            fill=muted,
            font=("Segoe UI", 9),
        )

        if not hasattr(self, "theme_menu"):
            self.theme_menu = ctk.CTkOptionMenu(
                c,
                values=list(THEMES.keys()),
                variable=self.theme_var,
                command=self.apply_theme,
                width=175,
            )
        self.theme_menu.place(x=max(22, w - 198), y=24)

    def _redraw_background(self, event: tk.Event | None = None) -> None:
        c = self.bg_canvas
        w = max(c.winfo_width(), 1)
        h = max(c.winfo_height(), 1)
        c.delete("bg_img")
        if self._bg_pil is not None:
            resized = self._bg_pil.resize((w, h), Image.Resampling.LANCZOS)
            self._bg_photo = ImageTk.PhotoImage(resized)
            c.create_image(0, 0, anchor="nw", image=self._bg_photo, tags="bg_img")

    def apply_theme(self, theme_name: str) -> None:
        self.current_theme_name = theme_name
        cfg = THEMES[theme_name]
        ctk.set_appearance_mode(cfg["mode"])

        self.configure(fg_color=cfg["bg_main"])
        self.bg_canvas.configure(bg=cfg["bg_main"])
        self.root_container.configure(fg_color=cfg["bg_main"])
        self.header_card.configure(fg_color=cfg["card_bg"], border_color=cfg["border_color"])
        self.left_card.configure(fg_color=cfg["card_bg"], border_color=cfg["border_color"])
        self.right_card.configure(fg_color=cfg["card_bg"], border_color=cfg["border_color"])
        self.status_bar.configure(fg_color=cfg["card_bg"])
        self.status_label.configure(text_color=cfg["text_muted"])

        for box in self.kpi_boxes:
            box.configure(fg_color=cfg["bg_main"], border_color=cfg["border_color"])

        self._apply_scroll_and_tree_theme(cfg)
        self._redraw_header_gradient()
        self.refresh_dashboard()

    # ------------------------------------------------------------------
    # Utilitaires UI
    # ------------------------------------------------------------------
    def toggle_password(self) -> None:
        self.pwd_entry.configure(show="" if self.show_pwd_var.get() else "*")

    def _set_status(self, msg: str) -> None:
        clean = str(msg).strip() or "Opération effectuée."
        self.status_label.configure(text=clean)

    def _show_error(self, msg: str) -> None:
        clean = str(msg).strip()
        if not clean or clean.lower() == "none":
            clean = "Erreur inattendue (vérifiez les paramètres ou le mot de passe)."
        self._set_status(f"Erreur : {clean}")
        messagebox.showerror(APP_TITLE, clean)

    def browse_target(self) -> None:
        if self.target_mode.get() == "dir":
            chosen = filedialog.askdirectory(title="Choisir un répertoire")
        else:
            chosen = filedialog.askopenfilename(title="Choisir un fichier")
        if chosen:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, chosen)
            self._on_target_changed(prompt=True)

    # ------------------------------------------------------------------
    # Sessions d'authentification (par répertoire) & état des boutons
    # ------------------------------------------------------------------
    def _current_dossier(self) -> Path | None:
        """Répertoire concerné par la cible courante (le parent si la cible est un fichier)."""
        raw = self.path_entry.get().strip()
        if not raw:
            return None
        p = Path(raw)
        try:
            if self.target_mode.get() == "dir":
                return p if p.is_dir() else None
            return p.parent if p.is_file() else None
        except OSError:
            return None

    def _on_target_changed(self, prompt: bool = False) -> None:
        self._update_controls()
        if prompt:
            self.after(100, self._prompt_auth_if_needed)

    def _prompt_auth_if_needed(self) -> None:
        d = self._current_dossier()
        if d is None:
            return
        etat = etat_authentification(d)
        if etat == "active" and not SESSIONS.est_actif(d):
            self._ensure_authenticated(d)
        elif etat == "bloque":
            self._set_status(
                f"Répertoire '{d.name}' BLOQUÉ — utilisez « Débloquer via Clé (.key) »."
            )
        self._update_controls()

    def _ensure_authenticated(self, dossier: Path) -> bool:
        """
        Garantit que le répertoire est accessible.
        - Pas d'authentification activée  -> OK.
        - Session ouverte et valide       -> OK (et prolongée).
        - Sinon on demande le mot de passe UNE fois ; la session reste ouverte
          jusqu'à expiration d'inactivité ou fermeture de l'application.
        """
        etat = etat_authentification(dossier)
        if etat == "aucune":
            return True
        if etat == "bloque":
            messagebox.showerror(
                "Répertoire bloqué",
                f"Le répertoire '{dossier.name}' est bloqué.\n\n"
                f"Utilisez 'Débloquer via Clé (.key)' avec votre clé "
                f"(dupliquée sur le Bureau ; à conserver sur USB).",
            )
            return False
        if SESSIONS.est_actif(dossier):
            SESSIONS.toucher(dossier)
            return True

        mdp = simpledialog.askstring(
            "Authentification requise",
            f"Ce répertoire est protégé. Saisissez le mot de passe d'accès pour '{dossier.name}' :",
            show="*",
            parent=self,
        )
        if mdp is None:
            return False

        ok, msg, bloque = verifier_acces_repertoire(dossier, mdp)
        self._set_status(msg)
        self._update_controls()
        self.refresh_dashboard()
        if ok:
            return True
        if bloque:
            messagebox.showerror(
                "Répertoire bloqué (5 échecs en 1 min)",
                f"{msg}\n\nUtilisez 'Débloquer via Clé (.key)' avec votre clé "
                f"(dupliquée sur le Bureau ; à conserver sur USB).",
            )
        else:
            messagebox.showwarning("Accès refusé", msg)
        return False

    def _update_controls(self) -> None:
        """Active / grise les boutons selon l'état d'authentification du répertoire courant."""
        d = self._current_dossier()
        green, amber, red, muted = "#16A34A", "#D97706", "#EF4444", "#94A3B8"

        if d is None:
            self.auth_state_label.configure(
                text="Sélectionnez un répertoire (ou un fichier) pour voir son état d'accès.",
                text_color=muted,
            )
            for b in (self.btn_encrypt, self.btn_decrypt, self.btn_auth, self.btn_test, self.btn_lock):
                b.configure(state="normal")
            self.btn_auth.configure(text="Activer l'authentification")
            return

        etat = etat_authentification(d)

        if etat == "aucune":
            self.auth_state_label.configure(
                text=f"« {d.name} » : aucune authentification activée.",
                text_color=muted,
            )
            ops, auth_state, test_state = "normal", "normal", "disabled"
            self.btn_auth.configure(text="Activer l'authentification")
            lock_state = "disabled"
        elif etat == "bloque":
            self.auth_state_label.configure(
                text=f"BLOQUÉ — « {d.name} » : 5 échecs en 1 min. Utilisez la clé (.key).",
                text_color=red,
            )
            ops, auth_state, test_state = "disabled", "disabled", "disabled"
            self.btn_auth.configure(text="Modifier l'authentification")
            lock_state = "disabled"
        elif SESSIONS.est_actif(d):
            reste = int(SESSIONS.temps_restant(d))
            self.auth_state_label.configure(
                text=(
                    f"Session ouverte — « {d.name} » : reverrouillage dans "
                    f"{reste // 60:02d}:{reste % 60:02d} (inactivité)."
                ),
                text_color=green,
            )
            ops, auth_state, test_state = "normal", "normal", "normal"
            self.btn_auth.configure(text="Modifier l'authentification")
            lock_state = "normal"
        else:
            self.auth_state_label.configure(
                text=f"Protégé — « {d.name} » : authentification requise pour chiffrer / déchiffrer.",
                text_color=amber,
            )
            ops, auth_state, test_state = "disabled", "disabled", "normal"
            self.btn_auth.configure(text="Modifier l'authentification")
            lock_state = "disabled"

        self.btn_encrypt.configure(state=ops)
        self.btn_decrypt.configure(state=ops)
        self.btn_auth.configure(state=auth_state)
        self.btn_test.configure(state=test_state)
        self.btn_lock.configure(state=lock_state)

    def _tick(self) -> None:
        """Boucle 1 s : expire les sessions inactives et rafraîchit l'état des boutons."""
        try:
            if not self.winfo_exists():
                return
            expirees = SESSIONS.purger_expirees()
            if expirees:
                self._set_status(
                    "Session expirée (inactivité) : répertoire(s) reverrouillé(s) — authentification requise."
                )
                self.refresh_dashboard()
            self._update_controls()
        except Exception:
            pass
        try:
            self.after(1000, self._tick)
        except Exception:
            pass

    def on_session_timeout_changed(self, choice: str) -> None:
        SESSIONS.delai = float(SESSION_CHOICES.get(choice, 300))
        self._set_status(f"Reverrouillage automatique après {choice} d'inactivité.")

    def on_lock_now(self) -> None:
        d = self._current_dossier()
        if d is None:
            return
        SESSIONS.fermer(d)
        self._set_status(f"Répertoire '{d.name}' reverrouillé.")
        self._update_controls()
        self.refresh_dashboard()

    # ------------------------------------------------------------------
    # Dashboard : sélection, lignes introuvables
    # ------------------------------------------------------------------
    def on_tree_select(self, _event: tk.Event | None = None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        values = self.tree.item(sel[0], "values")
        if not values:
            return
        path = str(values[0])

        # Même cible que celle déjà chargée : rien à faire
        if _norm(path) == _norm(self.path_entry.get().strip() or "\0"):
            return

        if not os.path.exists(path):
            retirer = messagebox.askyesno(
                "Répertoire introuvable",
                f"Ce chemin n'existe plus à cet emplacement :\n\n{path}\n\n"
                f"Il a probablement été supprimé, déplacé ou renommé.\n\n"
                f"Voulez-vous le retirer du dashboard ?",
                icon="warning",
            )
            if retirer:
                self._hide_path(path)
                self.refresh_dashboard()
            return

        self.target_mode.set("dir" if os.path.isdir(path) else "file")
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, path)
        self._set_status(f"Cible sélectionnée depuis le dashboard : {path}")
        self._on_target_changed(prompt=True)

    def on_remove_selected(self) -> None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionnez d'abord une ligne du tableau.")
            return
        path = str(self.tree.item(sel[0], "values")[0])
        if messagebox.askyesno(
            APP_TITLE,
            f"Retirer cette ligne du dashboard ?\n\n{path}\n\n"
            f"(Les fichiers ne sont pas touchés ; la ligne réapparaîtra si une opération "
            f"est refaite sur ce chemin.)",
        ):
            self._hide_path(path)
            self.refresh_dashboard()

    def on_clean_missing(self) -> None:
        data = load_telemetry()
        manquants = [
            p for p in data.get("directories", {}) if not os.path.exists(p) and _norm(p) not in self._hidden
        ]
        if not manquants:
            messagebox.showinfo(APP_TITLE, "Aucun répertoire introuvable dans le dashboard.")
            return
        liste = "\n".join(f"• {p}" for p in manquants[:12])
        if len(manquants) > 12:
            liste += f"\n… et {len(manquants) - 12} autre(s)"
        if messagebox.askyesno(
            "Nettoyer le dashboard",
            f"{len(manquants)} chemin(s) introuvable(s) (supprimés, déplacés ou renommés) :\n\n"
            f"{liste}\n\nLes retirer du dashboard ?",
        ):
            for p in manquants:
                self._hide_path(p)
            self.refresh_dashboard()
            self._set_status(f"{len(manquants)} entrée(s) introuvable(s) retirée(s) du dashboard.")

    @staticmethod
    def _access_label(path: str) -> str:
        try:
            p = Path(path)
            d = p if p.is_dir() else p.parent
            etat = etat_authentification(d)
            if etat == "aucune":
                return "—"
            if etat == "bloque":
                return "Bloqué"
            return "Ouvert" if SESSIONS.est_actif(d) else "Protégé"
        except Exception:
            return "—"

    def refresh_dashboard(self) -> None:
        data = load_telemetry()
        totals = data.get("totals", {})

        self.kpi_enc_dirs.configure(text=str(totals.get("enc_dirs", 0)))
        self.kpi_dec_dirs.configure(text=str(totals.get("dec_dirs", 0)))
        self.kpi_enc_files.configure(text=str(totals.get("enc_files", 0)))
        self.kpi_dec_files.configure(text=str(totals.get("dec_files", 0)))

        current = _norm(self.path_entry.get().strip() or "\0")

        for row_id in self.tree.get_children():
            self.tree.delete(row_id)

        dirs_map = data.get("directories", {})
        for d_path, info in dirs_map.items():
            if _norm(d_path) in self._hidden:
                continue
            exists = os.path.exists(d_path)
            if not exists:
                status_label = "Introuvable"
                access = "—"
                tags: tuple[str, ...] = ("missing",)
            else:
                status_label = "Chiffré" if info.get("status") == "encrypted" else "Déchiffré"
                access = self._access_label(d_path)
                tags = ()
            iid = self.tree.insert(
                "",
                "end",
                values=(d_path, info.get("files_count", 0), status_label, access),
                tags=tags,
            )
            if _norm(d_path) == current:
                self.tree.selection_set(iid)

        self._render_charts(data)

    def _render_charts(self, data: dict) -> None:
        cfg = THEMES[self.current_theme_name]
        bg = cfg["chart_bg"]
        fg = cfg["chart_fg"]
        grid = cfg["grid_color"]

        monthly = data.get("monthly", {})
        months = sorted(monthly.keys())[-6:]
        enc_dirs_m = [monthly[m].get("enc_dirs", 0) for m in months]
        dec_dirs_m = [monthly[m].get("dec_dirs", 0) for m in months]

        self.ax_monthly.clear()
        self.fig_monthly.patch.set_facecolor(bg)
        self.ax_monthly.set_facecolor(bg)
        self.ax_monthly.tick_params(colors=fg, labelsize=8)
        self.ax_monthly.grid(True, axis="y", color=grid, linestyle="--", alpha=0.6)

        if months:
            x = range(len(months))
            w = 0.36
            self.ax_monthly.bar(
                [i - w / 2 for i in x],
                enc_dirs_m,
                width=w,
                label="Rép. chiffrés",
                color="#2563EB",
            )
            self.ax_monthly.bar(
                [i + w / 2 for i in x],
                dec_dirs_m,
                width=w,
                label="Rép. déchiffrés",
                color="#16A34A",
            )
            self.ax_monthly.set_xticks(list(x))
            self.ax_monthly.set_xticklabels(months, rotation=20, ha="right")
            self.ax_monthly.legend(
                fontsize=7, facecolor=bg, edgecolor=grid, labelcolor=fg
            )
        else:
            self.ax_monthly.text(
                0.5,
                0.5,
                "Aucune donnée mensuelle",
                ha="center",
                va="center",
                color=fg,
                fontsize=9,
            )

        self.ax_monthly.set_title(
            "Répertoires / Mois", color=fg, fontsize=10, fontweight="bold"
        )
        self.fig_monthly.subplots_adjust(left=0.16, right=0.96, top=0.84, bottom=0.22)
        self.canvas_monthly.draw()

        totals = data.get("totals", {})
        labels = ["Chiffrés", "Déchiffrés"]
        vals = [totals.get("enc_files", 0), totals.get("dec_files", 0)]

        self.ax_totals.clear()
        self.fig_totals.patch.set_facecolor(bg)
        self.ax_totals.set_facecolor(bg)
        self.ax_totals.tick_params(colors=fg, labelsize=8)
        self.ax_totals.grid(True, axis="y", color=grid, linestyle="--", alpha=0.6)

        self.ax_totals.bar(labels, vals, width=0.45, color=["#7C3AED", "#10B981"])
        self.ax_totals.set_title(
            "Fichiers Chiffrés / Déchiffrés", color=fg, fontsize=10, fontweight="bold"
        )
        self.fig_totals.subplots_adjust(left=0.16, right=0.96, top=0.84, bottom=0.20)
        self.canvas_totals.draw()

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate_inputs(self, need_password: bool = True) -> tuple[str, bool, str] | None:
        target = self.path_entry.get().strip()
        is_dir = self.target_mode.get() == "dir"
        pwd = self.password_var.get()

        if not target or not os.path.exists(target):
            messagebox.showwarning(
                APP_TITLE,
                "Veuillez sélectionner un répertoire ou un fichier existant.\n\n"
                "(S'il vient du dashboard, il a peut-être été supprimé, déplacé ou renommé.)",
            )
            return None
        if need_password and not pwd:
            messagebox.showwarning(APP_TITLE, "Veuillez saisir le mot de passe de chiffrement.")
            return None
        return target, is_dir, pwd

    def _disable_auto_encrypt_for_target(self, target: str, is_dir: bool) -> None:
        if self.auto_encrypt_var.get():
            self.auto_encrypt_var.set(False)
        if is_dir and target:
            marker = Path(target) / ".solenia_auto_encrypt"
            try:
                if marker.exists():
                    marker.unlink()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Auto-chiffrement (watcher)
    # ------------------------------------------------------------------
    def _start_auto_encrypt_watcher(self) -> None:
        def watcher() -> None:
            while True:
                time.sleep(1.5)
                try:
                    if not self.winfo_exists():
                        break
                    if not self.auto_encrypt_var.get() or self.target_mode.get() != "dir":
                        continue
                    target = self.path_entry.get().strip()
                    pwd = self.password_var.get()
                    algo: AlgoName = self.algo_var.get()  # type: ignore
                    if not (target and pwd and os.path.isdir(target)):
                        continue

                    dossier = Path(target)
                    # Un répertoire protégé non authentifié (ou session expirée) n'est PAS traité.
                    if not crypto_core.acces_autorise(dossier):
                        continue

                    lock = self._get_dir_lock(target)
                    if not lock.acquire(blocking=False):
                        continue
                    try:
                        nb = crypto_core.encrypt_new_files_in_dir(
                            target, pwd, algo, extension=DEFAULT_ENCRYPTED_EXT
                        )
                    finally:
                        lock.release()

                    if nb > 0:
                        SESSIONS.toucher(dossier)
                        record_operation(target, True, "encrypt", nb)
                        self._unhide_path(target)
                        self.after(0, self.refresh_dashboard)
                        self.after(
                            0,
                            lambda n=nb: self._set_status(
                                f"Auto-chiffrement ({DEFAULT_ENCRYPTED_EXT}) : {n} nouveau(x) fichier(s) protégé(s)."
                            ),
                        )
                except Exception:
                    continue

        threading.Thread(target=watcher, daemon=True).start()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def on_encrypt(self) -> None:
        valid = self._validate_inputs(need_password=True)
        if not valid:
            return
        target, is_dir, pwd = valid
        dossier = Path(target) if is_dir else Path(target).parent
        if not self._ensure_authenticated(dossier):
            return

        algo: AlgoName = self.algo_var.get()  # type: ignore
        auto_enc = self.auto_encrypt_var.get()

        try:
            nb_enc, nb_clair = crypto_core.analyser_cible(Path(target), is_dir)
        except Exception as exc:
            self._show_error(crypto_core.format_error_detail(exc, "Analyse de la cible"))
            return

        ancien_mdp: str | None = None
        rekey = False

        if nb_enc > 0:
            # --- La cible contient déjà des fichiers chiffrés ---
            detail = f"{nb_enc} fichier(s) déjà chiffré(s)"
            if nb_clair:
                detail += f" et {nb_clair} fichier(s) en clair"
            if not messagebox.askyesno(
                "Cible déjà chiffrée",
                f"Cette cible contient déjà {detail}.\n\n"
                f"Pour appliquer le mot de passe saisi, SOLENIA doit d'abord réinitialiser le "
                f"chiffrement existant : les fichiers sont déchiffrés avec l'ANCIEN mot de passe, "
                f"puis rechiffrés avec le NOUVEAU.\n\n"
                f"Si l'ancien mot de passe est faux, rien ne sera modifié.\n\n"
                f"Voulez-vous continuer ?",
                icon="warning",
            ):
                return

            ancien_mdp = simpledialog.askstring(
                "Ancien mot de passe de chiffrement",
                "Saisissez l'ANCIEN mot de passe de chiffrement de cette cible.\n"
                "(Le mot de passe saisi dans le champ principal sera le NOUVEAU.)",
                show="*",
                parent=self,
            )
            if not ancien_mdp:
                return

            if ancien_mdp == pwd:
                try:
                    ok = crypto_core.verifier_mot_de_passe_chiffrement(target, ancien_mdp, is_dir)
                except Exception as exc:
                    self._show_error(crypto_core.format_error_detail(exc, "Vérification"))
                    return
                if not ok:
                    messagebox.showerror(
                        APP_TITLE,
                        "Ce mot de passe ne correspond pas au chiffrement actuel de la cible.",
                    )
                    return
                if nb_clair == 0:
                    messagebox.showinfo(
                        APP_TITLE,
                        "L'ancien et le nouveau mot de passe sont identiques et tous les fichiers "
                        "sont déjà chiffrés : aucune modification nécessaire.",
                    )
                    return
                # Sinon : seuls les fichiers en clair seront chiffrés (même mot de passe)
            else:
                rekey = True
        else:
            # --- Premier chiffrement : demande de confirmation ---
            if nb_clair == 0:
                messagebox.showinfo(APP_TITLE, "Aucun fichier à chiffrer dans cette cible.")
                return
            if not messagebox.askyesno(
                "Confirmer le chiffrement",
                f"Vous allez chiffrer {nb_clair} fichier(s) avec « {algo} ».\n\n"
                f"Les fichiers originaux seront SUPPRIMÉS après chiffrement.\n"
                f"Sans le mot de passe, les données seront IRRÉCUPÉRABLES.\n\n"
                f"Êtes-vous sûr de vouloir continuer ?",
                icon="warning",
            ):
                return

        def worker() -> None:
            lock = self._get_dir_lock(target)
            with lock:
                self.after(
                    0,
                    lambda: self._set_status(
                        "Réinitialisation du chiffrement et chiffrement en cours..."
                        if rekey
                        else f"Chiffrement ({DEFAULT_ENCRYPTED_EXT}) en cours..."
                    ),
                )
                try:
                    SESSIONS.toucher(dossier)
                    nb_rekey = 0
                    nb_new = 0
                    if rekey:
                        nb_rekey = crypto_core.changer_mot_de_passe_chiffrement(
                            target, ancien_mdp or "", pwd, algo, is_dir
                        )
                    if nb_clair > 0:
                        nb_new = crypto_core.encrypt_target(
                            target,
                            password=pwd,
                            algo=algo,
                            is_dir=is_dir,
                            auto_encrypt=auto_enc,
                            extension=DEFAULT_ENCRYPTED_EXT,
                        )
                    SESSIONS.toucher(dossier)

                    if nb_new > 0:
                        record_operation(target, is_dir, "encrypt", nb_new)
                    self._unhide_path(target)

                    parts = []
                    if nb_rekey:
                        parts.append(f"{nb_rekey} fichier(s) rechiffré(s) avec le nouveau mot de passe")
                    if nb_new:
                        parts.append(f"{nb_new} fichier(s) chiffré(s)")
                    summary = " ; ".join(parts) if parts else "Aucune modification."

                    self.after(0, self.refresh_dashboard)
                    self.after(0, lambda: self._set_status(f"Chiffrement terminé — {summary}"))
                    self.after(
                        0,
                        lambda: messagebox.showinfo(APP_TITLE, f"Chiffrement terminé.\n\n{summary}"),
                    )
                except Exception as exc:
                    err_msg = crypto_core.format_error_detail(exc, "Chiffrement")
                    self.after(0, lambda m=err_msg: self._show_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def on_decrypt(self) -> None:
        target_raw = self.path_entry.get().strip()
        is_dir = self.target_mode.get() == "dir"

        self._disable_auto_encrypt_for_target(target_raw, is_dir)

        valid = self._validate_inputs(need_password=True)
        if not valid:
            return
        target, is_dir, pwd = valid
        dossier = Path(target) if is_dir else Path(target).parent
        if not self._ensure_authenticated(dossier):
            return

        algo: AlgoName = self.algo_var.get()  # type: ignore

        try:
            nb_enc, _ = crypto_core.analyser_cible(Path(target), is_dir)
        except Exception as exc:
            self._show_error(crypto_core.format_error_detail(exc, "Analyse de la cible"))
            return
        if nb_enc == 0:
            messagebox.showinfo(APP_TITLE, "Aucun fichier chiffré (.solenia / .enc) dans cette cible.")
            return

        def worker() -> None:
            lock = self._get_dir_lock(target)
            with lock:
                self.after(
                    0,
                    lambda: self._set_status(
                        "Chiffrement automatique désactivé — Déchiffrement (.solenia / .enc) en cours..."
                    ),
                )
                try:
                    SESSIONS.toucher(dossier)
                    nb = crypto_core.decrypt_target(
                        target, password=pwd, algo=algo, is_dir=is_dir
                    )
                    SESSIONS.toucher(dossier)
                    record_operation(target, is_dir, "decrypt", nb)
                    self._unhide_path(target)
                    self.after(0, self.refresh_dashboard)
                    self.after(
                        0,
                        lambda: self._set_status(f"Déchiffrement terminé ({nb} fichier(s))."),
                    )
                    self.after(
                        0,
                        lambda: messagebox.showinfo(
                            APP_TITLE, f"Déchiffrement terminé ({nb} fichier(s))."
                        ),
                    )
                except Exception as exc:
                    err_msg = crypto_core.format_error_detail(exc, "Déchiffrement")
                    self.after(0, lambda m=err_msg: self._show_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def on_auth_dir(self) -> None:
        dossier = Path(self.path_entry.get().strip())
        mdp = self.password_var.get()
        algo: AlgoName = self.algo_var.get()  # type: ignore

        if not dossier.is_dir():
            messagebox.showwarning(APP_TITLE, "Choisissez un répertoire valide.")
            return

        # Un répertoire déjà protégé exige une session ouverte avant toute modification
        if etat_authentification(dossier) != "aucune" and not SESSIONS.est_actif(dossier):
            messagebox.showwarning(
                APP_TITLE,
                "Ce répertoire est protégé : authentifiez-vous d'abord "
                "(bouton « S'authentifier (répertoire) »).",
            )
            return

        if len(mdp) < 4:
            messagebox.showwarning(
                APP_TITLE,
                "Définissez un mot de passe d'authentification (4 caractères minimum) "
                "dans le champ mot de passe.",
            )
            return

        if etat_authentification(dossier) != "aucune":
            if not messagebox.askyesno(
                "Modifier l'authentification",
                f"Le répertoire '{dossier.name}' est déjà protégé.\n\n"
                f"Le mot de passe saisi remplacera l'ancien mot de passe d'accès et une NOUVELLE "
                f"clé de déblocage sera générée (l'ancienne ne fonctionnera plus).\n\nContinuer ?",
                icon="warning",
            ):
                return

        try:
            res = activer_authentification_repertoire(dossier, mdp, algo)
            self._set_status(
                "Authentification activée (vault dans log/authentication). Clé dupliquée sur le Bureau."
            )
            self._update_controls()
            self.refresh_dashboard()
            messagebox.showinfo(
                "Authentification activée + Clé générée",
                f"Authentification activée sur '{dossier.name}' ({algo}).\n"
                f"Vault stocké dans : {res['guard_path']}\n\n"
                f"Clé dupliquée sur le Bureau :\n{res['desktop_key_path']}\n\n"
                f"RECOMMANDATION : Conservez cette clé sur une clé USB externe et non uniquement "
                f"sur le PC pour débloquer le répertoire après 5 échecs en 1 minute.",
            )
        except Exception as exc:
            self._show_error(crypto_core.format_error_detail(exc, "Auth Répertoire"))

    def on_test_dir(self) -> None:
        dossier = Path(self.path_entry.get().strip())
        if not dossier.is_dir():
            messagebox.showwarning(APP_TITLE, "Choisissez un répertoire valide.")
            return

        etat = etat_authentification(dossier)
        if etat == "aucune":
            messagebox.showinfo(APP_TITLE, "Aucune authentification n'est activée sur ce répertoire.")
            return
        if etat != "bloque" and SESSIONS.est_actif(dossier):
            SESSIONS.toucher(dossier)
            messagebox.showinfo("Accès accordé", "Ce répertoire est déjà authentifié (session ouverte).")
            return

        try:
            if self._ensure_authenticated(dossier):
                messagebox.showinfo(
                    "Accès accordé",
                    "Authentification réussie. La session reste ouverte jusqu'à expiration "
                    "d'inactivité ou fermeture de l'application.",
                )
        except Exception as exc:
            self._show_error(crypto_core.format_error_detail(exc, "Authentification Répertoire"))

    def on_unlock_key(self) -> None:
        dossier = Path(self.path_entry.get().strip())
        if not dossier.is_dir():
            messagebox.showwarning(APP_TITLE, "Choisissez le répertoire bloqué.")
            return

        cle_path = filedialog.askopenfilename(
            title="Sélectionner la clé de déblocage (.key)",
            initialdir=str(Path.home() / "Desktop"),
            filetypes=[("Clé de déblocage", "*.key"), ("Tous les fichiers", "*.*")],
        )
        if not cle_path:
            return

        try:
            ok, msg = debloquer_repertoire_avec_cle(dossier, Path(cle_path))
            self._set_status(msg)
            self._update_controls()
            self.refresh_dashboard()
            if ok:
                messagebox.showinfo("Répertoire débloqué", msg)
            else:
                messagebox.showerror("Échec du déblocage", msg)
        except Exception as exc:
            self._show_error(crypto_core.format_error_detail(exc, "Déblocage .key"))


if __name__ == "__main__":
    app = SoleniaApp()
    app.mainloop()