#!/usr/bin/env python3
"""
Yahoo Finance Veri Çekme Aracı — Grafik Arayüz
Gereksinimler: yfinance, pandas, matplotlib (tkinter Python ile birlikte gelir)
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
import threading

import yfinance as yf
import pandas as pd
import matplotlib.dates as mdates
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

# ── Sabitler ──────────────────────────────────────────────────────────────────
INTERVALS = [
    ("1m",  "1 Dakika"),
    ("2m",  "2 Dakika"),
    ("5m",  "5 Dakika"),
    ("15m", "15 Dakika"),
    ("30m", "30 Dakika"),
    ("60m", "1 Saat"),
    ("1d",  "1 Gün"),
    ("1wk", "1 Hafta"),
    ("1mo", "1 Ay"),
]

INTRADAY_LIMITS = {"1m": 7, "2m": 60, "5m": 60, "15m": 60, "30m": 60, "60m": 730}

DATE_PRESETS_INTRADAY = [("Son 1 gün", 1), ("Son 3 gün", 3), ("Son 7 gün", 7), ("Son 30 gün", 30)]
DATE_PRESETS_DAILY    = [("Son 1 ay", 30), ("Son 3 ay", 90), ("Son 6 ay", 180), ("Son 1 yıl", 365), ("Son 5 yıl", 1825)]

# ── Renk paleti (Catppuccin Mocha) ────────────────────────────────────────────
C = {
    "bg":       "#1e1e2e",
    "surface":  "#181825",
    "overlay":  "#313244",
    "muted":    "#45475a",
    "fg":       "#cdd6f4",
    "subtext":  "#7f849c",
    "accent":   "#89b4fa",
    "teal":     "#94e2d5",
    "green":    "#a6e3a1",
    "red":      "#f38ba8",
    "yellow":   "#f9e2af",
}


class YahooFinanceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Yahoo Finance Veri Çekme Aracı")
        self.geometry("1280x820")
        self.minsize(960, 640)
        self.configure(bg=C["bg"])

        self.df              = None
        self.current_ticker  = tk.StringVar()
        self.start_date      = tk.StringVar()
        self.end_date        = tk.StringVar()
        self._presets_data   = DATE_PRESETS_DAILY

        end   = datetime.today()
        start = end - timedelta(days=365)
        self.start_date.set(start.strftime("%Y-%m-%d"))
        self.end_date.set(end.strftime("%Y-%m-%d"))

        self._apply_style()
        self._build_ui()

    # ── Stil ──────────────────────────────────────────────────────────────────
    def _apply_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")

        s.configure("TFrame",          background=C["bg"])
        s.configure("TLabel",          background=C["bg"],      foreground=C["fg"],     font=("Helvetica", 10))
        s.configure("TButton",         background=C["accent"],  foreground=C["surface"], font=("Helvetica", 10, "bold"), padding=6, relief="flat")
        s.map("TButton",               background=[("active", C["teal"])])
        s.configure("Danger.TButton",  background=C["red"],     foreground=C["surface"], font=("Helvetica", 10, "bold"), padding=6, relief="flat")
        s.configure("TEntry",          fieldbackground=C["overlay"], foreground=C["fg"], insertcolor=C["fg"])
        s.configure("TCombobox",       fieldbackground=C["overlay"], background=C["overlay"], foreground=C["fg"])
        s.map("TCombobox",             fieldbackground=[("readonly", C["overlay"])], foreground=[("readonly", C["fg"])])
        s.configure("Treeview",        background=C["overlay"],  foreground=C["fg"],    fieldbackground=C["overlay"], rowheight=22)
        s.configure("Treeview.Heading",background=C["muted"],    foreground=C["fg"],    font=("Helvetica", 9, "bold"))
        s.map("Treeview",              background=[("selected", C["accent"])], foreground=[("selected", C["surface"])])
        s.configure("TNotebook",       background=C["bg"])
        s.configure("TNotebook.Tab",   background=C["muted"],   foreground=C["fg"],     padding=[10, 4])
        s.map("TNotebook.Tab",         background=[("selected", C["accent"])], foreground=[("selected", C["surface"])])
        s.configure("TPanedwindow",    background=C["bg"])
        s.configure("TSeparator",      background=C["muted"])

    # ── Arayüz ────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Kontrol paneli
        ctrl = ttk.Frame(self, padding=(10, 8))
        ctrl.pack(fill="x", side="top")

        # Satır 1: Ticker + arama
        ttk.Label(ctrl, text="Ticker:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        ticker_entry = ttk.Entry(ctrl, textvariable=self.current_ticker, width=14, font=("Helvetica", 11))
        ticker_entry.grid(row=0, column=1, padx=(0, 4))
        ticker_entry.bind("<Return>", lambda _: self._fetch())

        ttk.Button(ctrl, text="Ara", command=self._search_ticker).grid(row=0, column=2, padx=(0, 16))

        ttk.Label(ctrl, text="Granülerite:").grid(row=0, column=3, sticky="w", padx=(0, 4))
        interval_labels = [f"{label}  [{iv}]" for iv, label in INTERVALS]
        self._interval_combo = ttk.Combobox(ctrl, values=interval_labels, state="readonly", width=20)
        self._interval_combo.set("1 Gün  [1d]")
        self._interval_combo.grid(row=0, column=4, padx=(0, 16))
        self._interval_combo.bind("<<ComboboxSelected>>", self._on_interval_change)

        ttk.Label(ctrl, text="Dönem:").grid(row=0, column=5, sticky="w", padx=(0, 4))
        self._preset_combo = ttk.Combobox(ctrl, state="readonly", width=14)
        self._preset_combo.grid(row=0, column=6, padx=(0, 16))
        self._preset_combo.bind("<<ComboboxSelected>>", self._on_preset_change)
        self._update_presets("1d")

        ttk.Label(ctrl, text="Başlangıç:").grid(row=0, column=7, sticky="w", padx=(0, 4))
        ttk.Entry(ctrl, textvariable=self.start_date, width=12).grid(row=0, column=8, padx=(0, 4))
        ttk.Label(ctrl, text="Bitiş:").grid(row=0, column=9, sticky="w", padx=(0, 4))
        ttk.Entry(ctrl, textvariable=self.end_date, width=12).grid(row=0, column=10, padx=(0, 16))

        ttk.Button(ctrl, text="  Veri Çek  ", command=self._fetch).grid(row=0, column=11, padx=(0, 6))
        ttk.Button(ctrl, text="CSV Kaydet",  command=self._save_csv).grid(row=0, column=12)

        # Durum çubuğu
        self._status_var = tk.StringVar(value="Ticker girin ve 'Veri Çek' butonuna basın.")
        tk.Label(self, textvariable=self._status_var, anchor="w",
                 bg=C["overlay"], fg=C["green"], font=("Helvetica", 9), padx=10, pady=3
                 ).pack(fill="x", side="bottom")

        # Ana bölme: grafik (üst) + sekmeler (alt)
        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(fill="both", expand=True, padx=6, pady=(2, 4))

        # Grafik
        chart_frame = ttk.Frame(paned)
        paned.add(chart_frame, weight=3)

        self._fig = Figure(figsize=(12, 4), facecolor=C["bg"])
        self._ax  = self._fig.add_subplot(111)
        self._reset_axes()

        self._canvas = FigureCanvasTkAgg(self._fig, master=chart_frame)
        self._canvas.get_tk_widget().pack(fill="both", expand=True)

        # Sekmeler: tablo + istatistik
        tab_frame = ttk.Frame(paned)
        paned.add(tab_frame, weight=2)

        notebook = ttk.Notebook(tab_frame)
        notebook.pack(fill="both", expand=True)

        # Tablo sekmesi
        table_tab = ttk.Frame(notebook)
        notebook.add(table_tab, text="  Veri Tablosu  ")

        cols = ("Tarih", "Açılış", "Yüksek", "Düşük", "Kapanış", "Düz. Kapanış", "Hacim")
        self._tree = ttk.Treeview(table_tab, columns=cols, show="headings", height=8)
        for col in cols:
            self._tree.heading(col, text=col)
            self._tree.column(col, width=140, anchor="center")

        vsb = ttk.Scrollbar(table_tab, orient="vertical",   command=self._tree.yview)
        hsb = ttk.Scrollbar(table_tab, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        self._tree.pack(fill="both", expand=True)

        # İstatistik sekmesi
        stats_tab = ttk.Frame(notebook)
        notebook.add(stats_tab, text="  İstatistikler  ")

        self._stats_text = tk.Text(stats_tab, bg=C["surface"], fg=C["fg"],
                                   font=("Courier", 10), state="disabled", wrap="none")
        ssb = ttk.Scrollbar(stats_tab, orient="vertical", command=self._stats_text.yview)
        self._stats_text.configure(yscrollcommand=ssb.set)
        ssb.pack(side="right", fill="y")
        self._stats_text.pack(fill="both", expand=True)

    # ── Yardımcılar ───────────────────────────────────────────────────────────
    def _reset_axes(self):
        self._ax.clear()
        self._ax.set_facecolor(C["surface"])
        self._ax.tick_params(colors=C["subtext"], labelsize=8)
        for sp in self._ax.spines.values():
            sp.set_edgecolor(C["muted"])
        self._ax.set_title("Grafik burada görünecek", color=C["subtext"], fontsize=10)
        self._fig.tight_layout()

    def _get_selected_interval(self) -> str:
        sel = self._interval_combo.get()
        for iv, label in INTERVALS:
            if f"{label}  [{iv}]" == sel:
                return iv
        return "1d"

    def _update_presets(self, interval: str):
        is_intra = interval in INTRADAY_LIMITS
        presets  = DATE_PRESETS_INTRADAY if is_intra else DATE_PRESETS_DAILY
        self._presets_data = presets
        self._preset_combo["values"] = [p[0] for p in presets] + ["Özel"]
        self._preset_combo.set(presets[-1][0])
        self._apply_preset(presets[-1][1])

    def _apply_preset(self, days: int):
        end   = datetime.today()
        start = end - timedelta(days=days)
        self.start_date.set(start.strftime("%Y-%m-%d"))
        self.end_date.set(end.strftime("%Y-%m-%d"))

    def _on_interval_change(self, _=None):
        self._update_presets(self._get_selected_interval())

    def _on_preset_change(self, _=None):
        sel = self._preset_combo.get()
        if sel == "Özel":
            return
        for label, days in self._presets_data:
            if label == sel:
                self._apply_preset(days)
                break

    def _set_status(self, msg: str, color: str = C["green"]):
        self._status_var.set(msg)
        # renk güncellemek için label referansı gerekirdi; durum çubuğu sabit yeşil

    # ── Ticker arama ──────────────────────────────────────────────────────────
    def _search_ticker(self):
        query = self.current_ticker.get().strip()
        if not query:
            messagebox.showwarning("Uyarı", "Ticker alanı boş olamaz.")
            return
        self._set_status("Aranıyor…")

        def do():
            try:
                results = yf.Search(query, max_results=10, enable_fuzzy_query=True)
                quotes  = [q for q in results.quotes if q.get("symbol")]
            except Exception as e:
                self.after(0, lambda: self._set_status(f"Arama hatası: {e}"))
                return
            self.after(0, lambda: self._show_suggestions(quotes))

        threading.Thread(target=do, daemon=True).start()

    def _show_suggestions(self, quotes: list):
        if not quotes:
            messagebox.showinfo("Sonuç Yok", "Eşleşen ticker bulunamadı.")
            self._set_status("Hazır.")
            return

        win = tk.Toplevel(self)
        win.title("Ticker Önerileri")
        win.configure(bg=C["bg"])
        win.resizable(False, False)
        win.grab_set()

        ttk.Label(win, text="Bir ticker seçin:", font=("Helvetica", 11, "bold")).pack(pady=(10, 4), padx=14)

        frame = ttk.Frame(win, padding=(12, 0, 12, 4))
        frame.pack(fill="both", expand=True)

        cols = ("Sembol", "İsim", "Borsa", "Tür")
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=min(len(quotes), 10))
        tree.heading("Sembol", text="Sembol")
        tree.heading("İsim",   text="İsim")
        tree.heading("Borsa",  text="Borsa")
        tree.heading("Tür",    text="Tür")
        tree.column("Sembol", width=90,  anchor="center")
        tree.column("İsim",   width=210, anchor="w")
        tree.column("Borsa",  width=100, anchor="center")
        tree.column("Tür",    width=80,  anchor="center")

        for q in quotes:
            name = q.get("shortname") or q.get("longname") or ""
            exch = q.get("exchDisp") or q.get("exchange") or ""
            qtype = q.get("quoteType") or ""
            tree.insert("", "end", values=(q["symbol"], name, exch, qtype))

        tree.pack(fill="both", expand=True)

        def select():
            sel = tree.selection()
            if sel:
                symbol = tree.item(sel[0])["values"][0]
                self.current_ticker.set(symbol)
                win.destroy()
                self._set_status(f"{symbol} seçildi.")

        tree.bind("<Double-1>", lambda _: select())

        btn_frame = ttk.Frame(win, padding=(12, 6))
        btn_frame.pack()
        ttk.Button(btn_frame, text="Seç",    command=select).pack(side="left", padx=4)
        ttk.Button(btn_frame, text="İptal",  command=win.destroy).pack(side="left", padx=4)

    # ── Veri çekme ────────────────────────────────────────────────────────────
    def _fetch(self):
        ticker   = self.current_ticker.get().strip().upper()
        interval = self._get_selected_interval()
        start    = self.start_date.get().strip()
        end      = self.end_date.get().strip()

        if not ticker:
            messagebox.showwarning("Uyarı", "Ticker kodu boş olamaz.")
            return

        self._set_status(f"'{ticker}' için veri çekiliyor…")

        def do():
            try:
                obj = yf.Ticker(ticker)
                df  = obj.history(start=start, end=end, interval=interval, auto_adjust=False)
                if df.empty:
                    self.after(0, lambda: self._set_status(f"'{ticker}' için veri bulunamadı."))
                    return
                df.index = pd.to_datetime(df.index)
                if df.index.tz is not None:
                    df.index = df.index.tz_convert("UTC").tz_localize(None)
                keep = [c for c in ("Open", "High", "Low", "Close", "Adj Close", "Volume") if c in df.columns]
                df   = df[keep].round(4)
                self.after(0, lambda: self._update_ui(df, ticker, interval))
            except Exception as e:
                self.after(0, lambda: self._set_status(f"Hata: {e}"))

        threading.Thread(target=do, daemon=True).start()

    # ── UI güncelleme ─────────────────────────────────────────────────────────
    def _update_ui(self, df: pd.DataFrame, ticker: str, interval: str):
        self.df = df
        self._update_chart(df, ticker, interval)
        self._update_table(df, interval)
        self._update_stats(df)
        n = len(df)
        self._set_status(
            f"'{ticker}'  |  {interval}  |  {n} satır  |  "
            f"{self.start_date.get()} → {self.end_date.get()}"
        )

    def _update_chart(self, df: pd.DataFrame, ticker: str, interval: str):
        self._ax.clear()
        self._ax.set_facecolor(C["surface"])

        closes = df["Close"]
        dates  = df.index
        trend_color = C["green"] if closes.iloc[-1] >= closes.iloc[0] else C["red"]

        self._ax.plot(dates, closes, color=trend_color, linewidth=1.3)
        self._ax.fill_between(dates, closes, closes.min(), alpha=0.12, color=trend_color)

        # Hacim ikincil eksen
        if "Volume" in df.columns:
            ax2 = self._ax.twinx()
            ax2.bar(dates, df["Volume"], color=C["muted"], alpha=0.25, width=0.6)
            ax2.set_ylabel("Hacim", color=C["subtext"], fontsize=8)
            ax2.tick_params(colors=C["subtext"], labelsize=7)
            ax2.set_facecolor(C["surface"])
            for sp in ax2.spines.values():
                sp.set_edgecolor(C["muted"])

        self._ax.set_title(f"{ticker}  [{interval}]  — Kapanış", color=C["fg"], fontsize=11)
        self._ax.tick_params(colors=C["subtext"], labelsize=8)
        date_fmt = "%H:%M" if "m" in interval and interval != "1mo" else "%Y-%m-%d"
        self._ax.xaxis.set_major_formatter(mdates.DateFormatter(date_fmt))
        self._ax.set_ylabel("Fiyat", color=C["subtext"], fontsize=8)
        self._ax.grid(True, color=C["muted"], linewidth=0.4, alpha=0.6)
        for sp in self._ax.spines.values():
            sp.set_edgecolor(C["muted"])
        self._fig.autofmt_xdate(rotation=28, ha="right")
        self._fig.tight_layout()
        self._canvas.draw()

    def _update_table(self, df: pd.DataFrame, interval: str):
        self._tree.delete(*self._tree.get_children())
        date_fmt = "%Y-%m-%d %H:%M" if "m" in interval and interval != "1mo" else "%Y-%m-%d"
        for ts, row in df.tail(300).iterrows():
            vals = [ts.strftime(date_fmt)]
            for col in ("Open", "High", "Low", "Close", "Adj Close"):
                vals.append(f"{row[col]:,.4f}" if col in row else "")
            vals.append(f"{int(row['Volume']):,}" if "Volume" in row else "")
            self._tree.insert("", 0, values=vals)  # en yeni üstte

    def _update_stats(self, df: pd.DataFrame):
        stats = df.describe().round(4).to_string()
        self._stats_text.configure(state="normal")
        self._stats_text.delete("1.0", "end")
        self._stats_text.insert("1.0", stats)
        self._stats_text.configure(state="disabled")

    # ── CSV kaydet ────────────────────────────────────────────────────────────
    def _save_csv(self):
        if self.df is None:
            messagebox.showwarning("Uyarı", "Önce veri çekin.")
            return
        default_name = (
            f"{self.current_ticker.get()}_{self._get_selected_interval()}"
            f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        fpath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV dosyası", "*.csv"), ("Tüm dosyalar", "*.*")],
            initialfile=default_name,
        )
        if fpath:
            self.df.to_csv(fpath)
            self._set_status(f"Kaydedildi: {fpath}")


if __name__ == "__main__":
    app = YahooFinanceApp()
    app.mainloop()
