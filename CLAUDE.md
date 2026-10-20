# Yahoo Finance Veri Çekme Araçları

## Proje Yapısı

- `yahoo_finance.py` — Terminal tabanlı tekli veri çekme aracı (interaktif CLI)
- `yahoo_finance_ui.py` — Tkinter GUI ile tekli veri çekme aracı (grafik + tablo + istatistik)
- `batch_fetch.py` — Excel'den toplu tarihsel fiyat çekme scripti
- `input.xlsx` — `batch_fetch.py` için varsayılan girdi dosyası (başlıksız: A=Ticker, B=Başlangıç, C=Bitiş)

## Önemli Kurallar

- Tüm fiyat verileri **düzeltilmemiş (nominal)** olarak çekilmeli: `auto_adjust=False`
- Adj Close sütunu referans olarak ayrıca tutulur ama asıl veriler nominal Open/High/Low/Close değerleridir
- Zaman dilimi dönüşümü: UTC'ye çevrilip tz bilgisi kaldırılır

## Bağımlılıklar

- yfinance, pandas, matplotlib, openpyxl (Excel okuma için)
- tkinter (Python ile birlikte gelir)

## Kullanım

```bash
# GUI
python yahoo_finance_ui.py

# Terminal (interaktif)
python yahoo_finance.py

# Toplu çekme (input.xlsx'ten okur, ./output/ klasörüne yazar)
python batch_fetch.py
python batch_fetch.py --interval 1wk --output-dir ./veriler
```
