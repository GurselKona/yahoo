import pandas as pd
import numpy as np
import os
import glob
import warnings
warnings.filterwarnings('ignore')

OUTPUT_DIR = "./output"
RSI_PERIOD = 14
RSI_ENTRY = 60
RSI_EXIT = 40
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
    df["RSI"] = compute_rsi(df["Close"], RSI_PERIOD)
    df["RSI_above_60"] = df["RSI"] > RSI_ENTRY
    df["RSI_above_60_2d"] = df["RSI_above_60"] & df["RSI_above_60"].shift(1)

    position = 0
    trades = []
    entry_price = None
    entry_date = None
    start = RSI_PERIOD + 2

    for i in range(start, len(df)):
        rsi = df.loc[i, "RSI"]
        price = df.loc[i, "Close"]
        date = df.loc[i, "Date"]

        if position == 0 and df.loc[i, "RSI_above_60_2d"]:
            position = 1
            entry_price = price
            entry_date = date

        elif position == 1 and rsi < RSI_EXIT:
            ret = (price - entry_price) / entry_price
            trades.append({
                "entry_date": entry_date, "exit_date": date,
                "entry_price": entry_price, "exit_price": price,
                "return": ret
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
    start = RSI_PERIOD + 2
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
    return df, start


def calc_max_drawdown(eq):
    peak = eq.cummax()
    return ((eq - peak) / peak).min()


def calc_metrics(trades, df, start):
    trade_df = pd.DataFrame(trades) if trades else pd.DataFrame()
    n = len(trade_df)

    s_date = df["Date"].iloc[start]
    e_date = df["Date"].iloc[-1]
    years = (e_date - s_date).days / 365.25

    feq = df["equity"].iloc[-1]
    total_ret = feq - 1
    ann_ret = feq ** (1/years) - 1 if years > 0 else 0

    bfeq = df["bh_equity"].iloc[-1]
    bh_total = bfeq - 1
    bh_ann = bfeq ** (1/years) - 1 if years > 0 else 0

    mdd = calc_max_drawdown(df["equity"].dropna())
    bh_mdd = calc_max_drawdown(df["bh_equity"].dropna())

    dr = df["strategy_return"].dropna()
    sharpe = (dr.mean() / dr.std()) * np.sqrt(252) if dr.std() > 0 else 0

    bdr = df["bh_return"].dropna()
    bh_sharpe = (bdr.mean() / bdr.std()) * np.sqrt(252) if bdr.std() > 0 else 0

    if n > 0:
        wins = trade_df[trade_df["return"] > 0]
        win_rate = len(wins) / n
        avg_ret = trade_df["return"].mean()
        avg_win = wins["return"].mean() if len(wins) > 0 else 0
        losses = trade_df[trade_df["return"] <= 0]
        avg_loss = losses["return"].mean() if len(losses) > 0 else 0
        pf = (wins["return"].sum() / abs(losses["return"].sum())) if len(losses) > 0 and losses["return"].sum() != 0 else float('inf')
        hold = [(t["exit_date"] - t["entry_date"]).days for _, t in trade_df.iterrows()]
        avg_hold = np.mean(hold)
    else:
        win_rate = avg_ret = avg_win = avg_loss = pf = avg_hold = 0

    in_mkt = (df["strategy_return"] != 0).sum()
    total_td = len(df) - start
    exposure = in_mkt / total_td if total_td > 0 else 0

    return {
        "n_trades": n, "total_return_pct": total_ret*100, "ann_return_pct": ann_ret*100,
        "max_drawdown_pct": mdd*100, "sharpe": sharpe, "win_rate_pct": win_rate*100,
        "avg_trade_return_pct": avg_ret*100, "avg_win_pct": avg_win*100,
        "avg_loss_pct": avg_loss*100, "profit_factor": pf, "avg_holding_days": avg_hold,
        "exposure_pct": exposure*100,
        "bh_total_return_pct": bh_total*100, "bh_ann_return_pct": bh_ann*100,
        "bh_max_drawdown_pct": bh_mdd*100, "bh_sharpe": bh_sharpe,
    }


def main():
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, "*_1d_2010-01-01_*.csv")))
    print(f"Toplam {len(files)} hisse bulundu.\n")
    all_results = []

    for f in files:
        ticker = os.path.basename(f).split("_")[0]
        df = pd.read_csv(f, parse_dates=["Date"]).dropna(subset=["Close"])
        if len(df) < 60:
            continue

        trades, df_ind = run_strategy(df)
        df_eq, start = calc_equity_curve(df_ind, trades)
        m = calc_metrics(trades, df_eq, start)
        m["ticker"] = ticker
        all_results.append(m)

        print(f"{'='*60}")
        print(f" {ticker}")
        print(f"{'='*60}")
        print(f"  Islem sayisi        : {m['n_trades']}")
        print(f"  Toplam getiri       : {m['total_return_pct']:+.2f}%")
        print(f"  Yillik getiri       : {m['ann_return_pct']:+.2f}%")
        print(f"  Maks dusus          : {m['max_drawdown_pct']:.2f}%")
        print(f"  Sharpe orani        : {m['sharpe']:.2f}")
        print(f"  Kazanma orani       : {m['win_rate_pct']:.1f}%")
        print(f"  Ort. islem getirisi : {m['avg_trade_return_pct']:+.2f}%")
        print(f"  Ort. kazanc         : {m['avg_win_pct']:+.2f}%")
        print(f"  Ort. kayip          : {m['avg_loss_pct']:.2f}%")
        print(f"  Profit factor       : {m['profit_factor']:.2f}")
        print(f"  Ort. tutma suresi   : {m['avg_holding_days']:.0f} gun")
        print(f"  Piyasa maruziyeti   : {m['exposure_pct']:.1f}%")
        print(f"  --- Al-Tut ---")
        print(f"  Al-Tut yillik       : {m['bh_ann_return_pct']:+.2f}%")
        print(f"  Al-Tut maks dusus   : {m['bh_max_drawdown_pct']:.2f}%")
        print(f"  Al-Tut Sharpe       : {m['bh_sharpe']:.2f}")
        print()

    if not all_results:
        return

    rdf = pd.DataFrame(all_results)

    print(f"\n{'='*60}")
    print(f" PORTFOY OZET — SADECE RSI STRATEJISI")
    print(f"{'='*60}")
    print(f"  Hisse sayisi        : {len(rdf)}")
    print(f"  Ort. islem sayisi   : {rdf['n_trades'].mean():.1f}")
    print(f"  Ort. toplam getiri  : {rdf['total_return_pct'].mean():+.2f}%")
    print(f"  Ort. yillik getiri  : {rdf['ann_return_pct'].mean():+.2f}%")
    print(f"  Ort. maks dusus     : {rdf['max_drawdown_pct'].mean():.2f}%")
    print(f"  Ort. Sharpe         : {rdf['sharpe'].mean():.2f}")
    print(f"  Ort. kazanma orani  : {rdf['win_rate_pct'].mean():.1f}%")
    print(f"  Ort. profit factor  : {rdf['profit_factor'].replace([np.inf], np.nan).mean():.2f}")
    print(f"  Ort. piyasa maruz.  : {rdf['exposure_pct'].mean():.1f}%")
    print(f"  --- Al-Tut ---")
    print(f"  Ort. al-tut yillik  : {rdf['bh_ann_return_pct'].mean():+.2f}%")
    print(f"  Ort. al-tut maks dus: {rdf['bh_max_drawdown_pct'].mean():.2f}%")
    print(f"  Ort. al-tut Sharpe  : {rdf['bh_sharpe'].mean():.2f}")

    beat = (rdf["ann_return_pct"] > rdf["bh_ann_return_pct"]).sum()
    print(f"\n  Al-tut'u yenen      : {beat}/{len(rdf)}")
    less_dd = (rdf["max_drawdown_pct"] > rdf["bh_max_drawdown_pct"]).sum()
    print(f"  Daha az dusus       : {less_dd}/{len(rdf)}")

    print(f"\n{'='*60}")
    print(f" EN IYI 5")
    print(f"{'='*60}")
    for _, r in rdf.nlargest(5, "ann_return_pct").iterrows():
        print(f"  {r['ticker']:12s} Yillik: {r['ann_return_pct']:+.2f}%  Sharpe: {r['sharpe']:.2f}  MaksDD: {r['max_drawdown_pct']:.2f}%")

    print(f"\n{'='*60}")
    print(f" EN KOTU 5")
    print(f"{'='*60}")
    for _, r in rdf.nsmallest(5, "ann_return_pct").iterrows():
        print(f"  {r['ticker']:12s} Yillik: {r['ann_return_pct']:+.2f}%  Sharpe: {r['sharpe']:.2f}  MaksDD: {r['max_drawdown_pct']:.2f}%")

    rdf.to_csv("strategy_rsi_only_results.csv", index=False)
    print(f"\nSonuclar 'strategy_rsi_only_results.csv' dosyasina kaydedildi.")


if __name__ == "__main__":
    main()
