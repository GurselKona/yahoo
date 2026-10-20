#!/usr/bin/env python3
"""
Toplu Tarihsel Fiyat Çekme
Excel dosyasından ticker, başlangıç ve bitiş tarihlerini okur,
her ticker için düzeltilmemiş (nominal) fiyatları çeker ve ayrı CSV'lere kaydeder.

Excel formatı:
  A sütunu: Ticker (örn. AAPL, MSFT, THYAO.IS)
  B sütunu: Başlangıç tarihi (örn. 2020-01-01)
  C sütunu: Bitiş tarihi (örn. 2024-12-31)

Kullanım:
  python batch_fetch.py input.xlsx
  python batch_fetch.py input.xlsx --output-dir ./veriler --interval 1d
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import yfinance as yf


DEFAULT_EXCEL = Path(__file__).parent / "input.xlsx"


def parse_args():
    parser = argparse.ArgumentParser(description="Excel'den toplu tarihsel fiyat çekme")
    parser.add_argument("excel", nargs="?", default=str(DEFAULT_EXCEL),
                        help="Ticker listesini içeren Excel dosyası (varsayılan: input.xlsx)")
    parser.add_argument("--output-dir", "-o", default="./output",
                        help="CSV dosyalarının kaydedileceği klasör (varsayılan: ./output)")
    parser.add_argument("--interval", "-i", default="1d",
                        choices=["1m","2m","5m","15m","30m","60m","1d","1wk","1mo"],
                        help="Veri aralığı (varsayılan: 1d)")
    parser.add_argument("--sheet", "-s", default=0,
                        help="Excel sayfa adı veya indeksi (varsayılan: 0)")
    return parser.parse_args()


def main():
    args = parse_args()

    excel_path = Path(args.excel)
    if not excel_path.exists():
        print(f"HATA: '{excel_path}' dosyası bulunamadı.")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    df_input = pd.read_excel(excel_path, sheet_name=args.sheet, header=None)

    if df_input.shape[1] < 3:
        print("HATA: Excel dosyasında en az 3 sütun olmalı (Ticker, Başlangıç, Bitiş).")
        sys.exit(1)

    df_input.columns = ["Ticker", "Start", "End"] + list(df_input.columns[3:])
    df_input["Ticker"] = df_input["Ticker"].astype(str).str.strip().str.upper()
    df_input["Start"] = pd.to_datetime(df_input["Start"], dayfirst=True).dt.strftime("%Y-%m-%d")
    df_input["End"] = pd.to_datetime(df_input["End"], dayfirst=True).dt.strftime("%Y-%m-%d")

    total = len(df_input)
    success = 0
    failed = []

    print(f"{'='*60}")
    print(f"  Toplu Veri Çekme — {total} ticker")
    print(f"  Aralık: {args.interval}  |  Çıktı: {output_dir.resolve()}")
    print(f"{'='*60}\n")

    for idx, row in df_input.iterrows():
        ticker = row["Ticker"]
        start = row["Start"]
        end = row["End"]

        print(f"[{idx+1}/{total}] {ticker}  ({start} → {end}) ... ", end="", flush=True)

        try:
            obj = yf.Ticker(ticker)
            data = obj.history(start=start, end=end, interval=args.interval, auto_adjust=False)

            if data.empty:
                print("VERİ YOK")
                failed.append((ticker, "Veri bulunamadı"))
                continue

            if data.index.tz is not None:
                data.index = data.index.tz_convert("UTC").tz_localize(None)

            keep = [c for c in ("Open", "High", "Low", "Close", "Adj Close", "Volume") if c in data.columns]
            data = data[keep].round(4)

            filename = f"{ticker}_{args.interval}_{start}_{end}.csv"
            filepath = output_dir / filename
            data.to_csv(filepath)

            print(f"OK — {len(data)} satır")
            success += 1

        except Exception as e:
            print(f"HATA: {e}")
            failed.append((ticker, str(e)))

    print(f"\n{'='*60}")
    print(f"  Tamamlandı: {success}/{total} başarılı")
    if failed:
        print(f"  Başarısız ({len(failed)}):")
        for t, reason in failed:
            print(f"    - {t}: {reason}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
