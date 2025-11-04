from __future__ import annotations
import pandas as pd

def naive_entry_exit(
    df: pd.DataFrame,
    take_profit_ticks: int = 8,
    stop_loss_ticks: int = 6,
    tick: float = 0.25
) -> pd.DataFrame:
    """Ejemplo de backtest muy simple a modo de placeholder.
       Entra en la vela siguiente a la señal:
         - signal==1: compra al open_next; TP = open_next + tp*tick; SL = open_next - sl*tick
         - signal==-1: venta al open_next; TP = open_next - tp*tick; SL = open_next + sl*tick
       Sale en la primera ocurrencia (intra-bar) si High/Low toca TP/SL (asumiendo recorrido OHLC clásico).
       Devuelve df con columnas: entry_price, tp_price, sl_price, exit_price, pnl_ticks, outcome.
    """
    out = df.copy()
    out["entry_price"] = None
    out["tp_price"] = None
    out["sl_price"] = None
    out["exit_price"] = None
    out["pnl_ticks"] = 0.0
    out["outcome"] = None

    for i in range(len(out) - 1):
        sig = out.at[i, "signal"] if "signal" in out.columns else 0
        if sig == 0:
            continue
        j = i + 1  # siguiente vela
        o = float(out.at[j, "Open"])
        h = float(out.at[j, "High"])
        l = float(out.at[j, "Low"])

        if sig == 1:
            entry = o
            tp = o + take_profit_ticks * tick
            sl = o - stop_loss_ticks * tick
            # asunción simple de recorrido: primero High o Low según orientación
            hit_tp = h >= tp
            hit_sl = l <= sl
            if hit_tp and hit_sl:
                # Ambiguo: priorizar SL o TP según preferencia; aquí priorizamos SL (peor caso)
                exit_price = sl
                outcome = "SL-first"
            elif hit_tp:
                exit_price = tp
                outcome = "TP"
            elif hit_sl:
                exit_price = sl
                outcome = "SL"
            else:
                exit_price = float(out.at[j, "Close"])
                outcome = "EOD"
            pnl_ticks = (exit_price - entry) / tick
        else:  # corto
            entry = o
            tp = o - take_profit_ticks * tick
            sl = o + stop_loss_ticks * tick
            hit_tp = l <= tp
            hit_sl = h >= sl
            if hit_tp and hit_sl:
                exit_price = sl
                outcome = "SL-first"
            elif hit_tp:
                exit_price = tp
                outcome = "TP"
            elif hit_sl:
                exit_price = sl
                outcome = "SL"
            else:
                exit_price = float(out.at[j, "Close"])
                outcome = "EOD"
            pnl_ticks = (entry - exit_price) / tick

        out.at[j, "entry_price"] = entry
        out.at[j, "tp_price"] = tp
        out.at[j, "sl_price"] = sl
        out.at[j, "exit_price"] = exit_price
        out.at[j, "pnl_ticks"] = pnl_ticks
        out.at[j, "outcome"] = outcome

    return out
