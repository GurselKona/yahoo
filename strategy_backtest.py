import pandas as pd
import numpy as np
import os
import glob
import warnings
warnings.filterwarnings('ignore')

OUTPUT_DIR = "./output"
RSI_PERIOD = 14
SMA_SHORT = 20
SMA_LONG = 50
RSI_ENTRY_THRESHOLD = 60
RSI_EXIT_THRESHOLD = 40
RSI_CONFIRM_DAYS = 2


def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def run_strategy(df):
    df = df.copy()
    df.sort_values("Date", inplace=True)
    df.reset_index(drop=True, inplace=True)

    df["SMA20"] = df["Close"].rolling(SMA_SHORT).mean()
    df["SMA50"] = df["Close"].rolling(SMA_LONG).mean()
    df["RSI"] = compute_rsi(df["Close"], RSI_PERIOD)

    df["RSI_above_60"] = df["RSI"] > RSI_ENTRY_THRESHOLD
    df["RSI_above_60_2d"] = df["RSI_above_60"] & df["RSI_above_60"].shift(1)
    df["SMA20_above_50"] = df["SMA20"] > df["SMA50"]

    position = 0  # 0 = out, 1 = in
    regime_active = False
    trades = []
    entry_price = None
    entry_date = None

    for i in range(SMA_LONG, len(df)):
        rsi_val = df.loc[i, "RSI"]
        rsi_triggered = df.loc[i, "RSI_above_60_2d"]
        sma_bull = df.loc[i, "SMA20_above_50"]
        price = df.loc[i, "Close"]
        date = df.loc[i, "Date"]

        if rsi_val < RSI_EXIT_THRESHOLD and regime_active:
            regime_active = False
            if position == 1:
                ret = (price - entry_price) / entry_price
                trades.append({
                    "entry_date": entry_date, "exit_date": date,
                    "entry_price": entry_price, "exit_price": price,
                    "return": ret, "exit_reason": "RSI<40"
                })
                position = 0
                entry_price = None
            continue

        if not regime_active and rsi_triggered and sma_bull:
            regime_active = True
            if position == 0:
                position = 1
                entry_price = price
                entry_date = date
            continue

        if regime_active and position == 0 and sma_bull:
            sma_prev = df.loc[i-1, "SMA20"] > df.loc[i-1, "SMA50"]
            if not sma_prev:
                position = 1
                entry_price = price
                entry_date = date
            continue

        if regime_active and position == 1 and not sma_bull:
            ret = (price - entry_price) / entry_price
            trades.append({
                "entry_date": entry_date, "exit_date": date,
                "entry_price": entry_price, "exit_price": price,
                "return": ret, "exit_reason": "SMA20<SMA50"
            })
            position = 0
            entry_price = None

    if position == 1:
        last_price = df.iloc[-1]["Close"]
        last_date = df.iloc[-1]["Date"]
        ret = (last_price - entry_price) / entry_price
        trades.append({
            "entry_date": entry_date, "exit_date": last_date,
            "entry_price": entry_price, "exit_price": last_price,
            "return": ret, "exit_reason": "still_open"
        })

    return trades, df


def calc_equity_curve(df, trades):
    df = df.copy()
    df["strategy_return"] = 0.0

    for t in trades:
        mask = (df["Date"] > t["entry_date"]) & (df["Date"] <= t["exit_date"])
        df.loc[mask, "strategy_return"] = df.loc[mask, "Close"].pct_change()
        first_day = df.index[df["Date"] > t["entry_date"]]
        if len(first_day) > 0:
            idx = first_day[0]
            df.loc[idx, "strategy_return"] = (df.loc[idx, "Close"] - t["entry_price"]) / t["entry_price"]

    df["equity"] = (1 + df["strategy_return"]).cumprod()
    df["bh_return"] = df["Close"].pct_change()
    df["bh_equity"] = (1 + df["bh_return"].fillna(0)).cumprod()
    return df


def calc_max_drawdown(equity_series):
    peak = equity_series.cummax()
    dd = (equity_series - peak) / peak
    return dd.min()


def calc_metrics(trades, df_with_equity):
    trade_df = pd.DataFrame(trades) if trades else pd.DataFrame()
    n_trades = len(trade_df)

    start_date = df_with_equity["Date"].iloc[SMA_LONG]
    end_date = df_with_equity["Date"].iloc[-1]
    total_days = (end_date - start_date).days
    years = total_days / 365.25

    final_equity = df_with_equity["equity"].iloc[-1]
    total_return = final_equity - 1
    ann_return = final_equity ** (1 / years) - 1 if years > 0 else 0

    bh_final = df_with_equity["bh_equity"].iloc[-1]
    bh_total = bh_final - 1
    bh_ann = bh_final ** (1 / years) - 1 if years > 0 else 0

    max_dd = calc_max_drawdown(df_with_equity["equity"].dropna())
    bh_max_dd = calc_max_drawdown(df_with_equity["bh_equity"].dropna())

    daily_ret = df_with_equity["strategy_return"].dropna()
    sharpe = (daily_ret.mean() / daily_ret.std()) * np.sqrt(252) if daily_ret.std() > 0 else 0

    bh_daily = df_with_equity["bh_return"].dropna()
    bh_sharpe = (bh_daily.mean() / bh_daily.std()) * np.sqrt(252) if bh_daily.std() > 0 else 0

    if n_trades > 0:
        wins = trade_df[trade_df["return"] > 0]
        win_rate = len(wins) / n_trades
        avg_return = trade_df["return"].mean()
        avg_win = wins["return"].mean() if len(wins) > 0 else 0
        losses = trade_df[trade_df["return"] <= 0]
        avg_loss = losses["return"].mean() if len(losses) > 0 else 0
        profit_factor = (wins["return"].sum() / abs(losses["return"].sum())) if len(losses) > 0 and losses["return"].sum() != 0 else float('inf')

        holding_days = []
        for _, t in trade_df.iterrows():
            d = (t["exit_date"] - t["entry_date"]).days
            holding_days.append(d)
        avg_holding = np.mean(holding_days)
    else:
        win_rate = avg_return = avg_win = avg_loss = profit_factor = avg_holding = 0

    in_market_days = (df_with_equity["strategy_return"] != 0).sum()
    total_trading_days = len(df_with_equity) - SMA_LONG
    exposure = in_market_days / total_trading_days if total_trading_days > 0 else 0

    return {
        "n_trades": n_trades,
        "total_return_pct": total_return * 100,
        "ann_return_pct": ann_return * 100,
        "max_drawdown_pct": max_dd * 100,
        "sharpe": sharpe,
        "win_rate_pct": win_rate * 100,
        "avg_trade_return_pct": avg_return * 100,
        "avg_win_pct": avg_win * 100,
        "avg_loss_pct": avg_loss * 100,
        "profit_factor": profit_factor,
        "avg_holding_days": avg_holding,
        "exposure_pct": exposure * 100,
        "bh_total_return_pct": bh_total * 100,
        "bh_ann_return_pct": bh_ann * 100,
        "bh_max_drawdown_pct": bh_max_dd * 100,
        "bh_sharpe": bh_sharpe,
    }


def main():
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, "*_1d_2010-01-01_*.csv")))
    print(f"Toplam {len(files)} hisse bulundu.\n")

    all_results = []

    for f in files:
        ticker = os.path.basename(f).split("_")[0]
        df = pd.read_csv(f, parse_dates=["Date"])
        df = df.dropna(subset=["Close"])

        if len(df) < SMA_LONG + 20:
            print(f"{ticker}: Yetersiz veri, atlandı.")
            continue

        trades, df_ind = run_strategy(df)
        df_eq = calc_equity_curve(df_ind, trades)
        metrics = calc_metrics(trades, df_eq)
        metrics["ticker"] = ticker
        all_results.append(metrics)

        print(f"{'='*60}")
        print(f" {ticker}")
        print(f"{'='*60}")
        print(f"  İşlem sayısı        : {metrics['n_trades']}")
        print(f"  Toplam getiri       : {metrics['total_return_pct']:+.2f}%")
        print(f"  Yıllık getiri       : {metrics['ann_return_pct']:+.2f}%")
        print(f"  Maks düşüş          : {metrics['max_drawdown_pct']:.2f}%")
        print(f"  Sharpe oranı        : {metrics['sharpe']:.2f}")
        print(f"  Kazanma oranı       : {metrics['win_rate_pct']:.1f}%")
        print(f"  Ort. işlem getirisi : {metrics['avg_trade_return_pct']:+.2f}%")
        print(f"  Ort. kazanç         : {metrics['avg_win_pct']:+.2f}%")
        print(f"  Ort. kayıp          : {metrics['avg_loss_pct']:.2f}%")
        print(f"  Profit factor       : {metrics['profit_factor']:.2f}")
        print(f"  Ort. tutma süresi   : {metrics['avg_holding_days']:.0f} gün")
        print(f"  Piyasa maruziyeti   : {metrics['exposure_pct']:.1f}%")
        print(f"  --- Al-Tut karşılaştırma ---")
        print(f"  Al-Tut toplam       : {metrics['bh_total_return_pct']:+.2f}%")
        print(f"  Al-Tut yıllık       : {metrics['bh_ann_return_pct']:+.2f}%")
        print(f"  Al-Tut maks düşüş   : {metrics['bh_max_drawdown_pct']:.2f}%")
        print(f"  Al-Tut Sharpe       : {metrics['bh_sharpe']:.2f}")
        print()

    if not all_results:
        print("Hiç sonuç üretilemedi.")
        return

    result_df = pd.DataFrame(all_results)

    print(f"\n{'='*60}")
    print(f" PORTFÖY ÖZET (TÜM HİSSELER ORTALAMASI)")
    print(f"{'='*60}")
    print(f"  Hisse sayısı        : {len(result_df)}")
    print(f"  Ort. işlem sayısı   : {result_df['n_trades'].mean():.1f}")
    print(f"  Ort. toplam getiri  : {result_df['total_return_pct'].mean():+.2f}%")
    print(f"  Ort. yıllık getiri  : {result_df['ann_return_pct'].mean():+.2f}%")
    print(f"  Ort. maks düşüş     : {result_df['max_drawdown_pct'].mean():.2f}%")
    print(f"  Ort. Sharpe         : {result_df['sharpe'].mean():.2f}")
    print(f"  Ort. kazanma oranı  : {result_df['win_rate_pct'].mean():.1f}%")
    print(f"  Ort. profit factor  : {result_df['profit_factor'].replace([np.inf], np.nan).mean():.2f}")
    print(f"  Ort. piyasa maruz.  : {result_df['exposure_pct'].mean():.1f}%")
    print(f"  --- Al-Tut karşılaştırma ---")
    print(f"  Ort. al-tut toplam  : {result_df['bh_total_return_pct'].mean():+.2f}%")
    print(f"  Ort. al-tut yıllık  : {result_df['bh_ann_return_pct'].mean():+.2f}%")
    print(f"  Ort. al-tut maks düş: {result_df['bh_max_drawdown_pct'].mean():.2f}%")
    print(f"  Ort. al-tut Sharpe  : {result_df['bh_sharpe'].mean():.2f}")

    beat_count = (result_df["ann_return_pct"] > result_df["bh_ann_return_pct"]).sum()
    print(f"\n  Al-tut'u yenen hisse: {beat_count}/{len(result_df)}")

    better_dd = (result_df["max_drawdown_pct"] > result_df["bh_max_drawdown_pct"]).sum()
    print(f"  Daha az düşüş yaşayan: {better_dd}/{len(result_df)}")

    print(f"\n{'='*60}")
    print(f" EN İYİ 5 HİSSE (Yıllık Getiriye Göre)")
    print(f"{'='*60}")
    top5 = result_df.nlargest(5, "ann_return_pct")
    for _, row in top5.iterrows():
        print(f"  {row['ticker']:12s} Yıllık: {row['ann_return_pct']:+.2f}%  Sharpe: {row['sharpe']:.2f}  MaksDD: {row['max_drawdown_pct']:.2f}%")

    print(f"\n{'='*60}")
    print(f" EN KÖTÜ 5 HİSSE (Yıllık Getiriye Göre)")
    print(f"{'='*60}")
    bottom5 = result_df.nsmallest(5, "ann_return_pct")
    for _, row in bottom5.iterrows():
        print(f"  {row['ticker']:12s} Yıllık: {row['ann_return_pct']:+.2f}%  Sharpe: {row['sharpe']:.2f}  MaksDD: {row['max_drawdown_pct']:.2f}%")

    result_df.to_csv("strategy_results.csv", index=False)
    print(f"\nDetaylı sonuçlar 'strategy_results.csv' dosyasına kaydedildi.")


if __name__ == "__main__":
    main()
