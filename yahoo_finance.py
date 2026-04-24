#!/usr/bin/env python3
"""
Yahoo Finance veri çekme aracı
Kullanım: python3 yahoo_finance.py
"""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import sys
import os


INTERVALS = {
    "1":  ("1m",  "1 Dakika"),
    "2":  ("2m",  "2 Dakika"),
    "3":  ("5m",  "5 Dakika"),
    "4":  ("15m", "15 Dakika"),
    "5":  ("30m", "30 Dakika"),
    "6":  ("60m", "1 Saat"),
    "7":  ("1d",  "1 Gün"),
    "8":  ("1wk", "1 Hafta"),
    "9":  ("1mo", "1 Ay"),
}

# İntraday veriler için maksimum geçmiş sınırları (yfinance limitleri)
INTRADAY_LIMITS = {
    "1m":  7,
    "2m":  60,
    "5m":  60,
    "15m": 60,
    "30m": 60,
    "60m": 730,
    "90m": 60,
}


def clear():
    os.system("clear" if os.name != "nt" else "cls")


def print_header():
    print("=" * 55)
    print("        Yahoo Finance Veri Çekme Aracı")
    print("=" * 55)


def select_interval():
    print("\nGranülerite seçin:")
    for key, (interval, label) in INTERVALS.items():
        print(f"  {key}) {label:12s}  [{interval}]")
    while True:
        choice = input("\nSeçiminiz (1-9): ").strip()
        if choice in INTERVALS:
            return INTERVALS[choice][0]
        print("Geçersiz seçim, tekrar deneyin.")


def get_date_range(interval: str):
    limit_days = INTRADAY_LIMITS.get(interval)

    print("\nTarih aralığı seçin:")
    if limit_days:
        print(f"  ('{interval}' için maksimum {limit_days} gün geriye gidilebilir)")
        presets = [
            ("1", "Son 1 gün",    1),
            ("2", "Son 3 gün",    3),
            ("3", "Son 7 gün",    7),
            ("4", "Son 30 gün",  30),
        ]
    else:
        presets = [
            ("1", "Son 1 ay",     30),
            ("2", "Son 3 ay",     90),
            ("3", "Son 6 ay",    180),
            ("4", "Son 1 yıl",   365),
            ("5", "Son 5 yıl",  1825),
        ]
    presets.append((str(len(presets) + 1), "Özel tarih aralığı", None))

    for key, label, _ in presets:
        print(f"  {key}) {label}")

    while True:
        choice = input(f"\nSeçiminiz (1-{len(presets)}): ").strip()
        matched = [p for p in presets if p[0] == choice]
        if not matched:
            print("Geçersiz seçim.")
            continue

        _, label, days = matched[0]

        if days is not None:
            if limit_days and days > limit_days:
                print(f"Uyarı: '{interval}' için maksimum {limit_days} gün. {limit_days} gün uygulanıyor.")
                days = limit_days
            end   = datetime.today()
            start = end - timedelta(days=days)
            return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

        # Özel tarih
        fmt = "%Y-%m-%d"
        while True:
            try:
                start_str = input("Başlangıç tarihi (YYYY-MM-DD): ").strip()
                end_str   = input("Bitiş tarihi   (YYYY-MM-DD): ").strip()
                start_dt  = datetime.strptime(start_str, fmt)
                end_dt    = datetime.strptime(end_str, fmt)
                if start_dt >= end_dt:
                    print("Başlangıç tarihi bitiş tarihinden önce olmalı.")
                    continue
                if limit_days and (end_dt - start_dt).days > limit_days:
                    print(f"Uyarı: '{interval}' için en fazla {limit_days} günlük aralık desteklenir.")
                    continue
                return start_str, end_str
            except ValueError:
                print("Geçersiz tarih formatı. YYYY-MM-DD kullanın.")


def search_ticker(query: str) -> list[dict]:
    try:
        results = yf.Search(query, max_results=8, enable_fuzzy_query=True)
        quotes = results.quotes
        return [q for q in quotes if q.get("symbol")]
    except Exception:
        return []


def prompt_ticker_with_suggestions(initial: str) -> str:
    ticker = initial
    while True:
        suggestions = search_ticker(ticker)
        if not suggestions:
            print(f"\nHiçbir öneri bulunamadı: '{ticker}'")
        else:
            print(f"\n'{ticker}' için öneriler:")
            for i, q in enumerate(suggestions, 1):
                name = q.get("shortname") or q.get("longname") or ""
                exch = q.get("exchDisp") or q.get("exchange") or ""
                print(f"  {i}) {q['symbol']:<12} {name:<30} [{exch}]")
            print(f"  0) Farklı bir ticker gir")

        choice = input("\nSeçim yapın (numara) veya yeni ticker girin: ").strip()
        if choice.isdigit():
            idx = int(choice)
            if idx == 0:
                ticker = input("Yeni ticker kodu: ").strip().upper()
                if ticker:
                    return ticker
            elif 1 <= idx <= len(suggestions):
                return suggestions[idx - 1]["symbol"]
        elif choice:
            return choice.upper()


def fetch_data(ticker: str, interval: str, start: str, end: str) -> pd.DataFrame:
    print(f"\n'{ticker}' için veri çekiliyor ({interval}, {start} → {end})...")
    tk   = yf.Ticker(ticker)
    df   = tk.history(start=start, end=end, interval=interval)
    if df.empty:
        return df
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    keep = ["Open", "High", "Low", "Close", "Volume"]
    df   = df[[c for c in keep if c in df.columns]]
    df   = df.round(4)
    return df


def save_csv(df: pd.DataFrame, ticker: str, interval: str):
    fname = f"{ticker}_{interval}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    fpath = os.path.join(os.path.dirname(__file__), fname)
    df.to_csv(fpath)
    print(f"\nKaydedildi: {fpath}")


def display_summary(df: pd.DataFrame, ticker: str, interval: str):
    print(f"\n{'='*55}")
    print(f"  {ticker}  |  Granülerite: {interval}  |  {len(df)} satır")
    print(f"{'='*55}")

    try:
        from tabulate import tabulate
        preview = df.tail(10).copy()
        preview.index = preview.index.strftime("%Y-%m-%d %H:%M" if "m" in interval and interval != "1mo" else "%Y-%m-%d")
        print(tabulate(preview, headers="keys", tablefmt="rounded_outline", floatfmt=".4f"))
    except Exception:
        print(df.tail(10).to_string())

    print(f"\nÖzet istatistikler:")
    print(df.describe().round(4).to_string())


def main():
    clear()
    print_header()

    ticker = input("\nTicker kodu girin (ör. AAPL, TSLA, BTC-USD, EURUSD=X): ").strip().upper()
    if not ticker:
        print("Ticker kodu boş olamaz.")
        sys.exit(1)

    interval   = select_interval()
    start, end = get_date_range(interval)
    df         = fetch_data(ticker, interval, start, end)

    while df.empty:
        print(f"\nVeri bulunamadı: '{ticker}'")
        ticker = prompt_ticker_with_suggestions(ticker)
        df     = fetch_data(ticker, interval, start, end)

    display_summary(df, ticker, interval)

    save = input("\nCSV olarak kaydetmek ister misiniz? (e/h): ").strip().lower()
    if save == "e":
        save_csv(df, ticker, interval)


if __name__ == "__main__":
    main()
