from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Tuple, Optional, List
import math
import pandas as pd

from .helpers import ask_bid_map, price_levels

@dataclass
class Params:
    DeltaMin: int = 50
    DeltaAbsMin: int = 250
    ImbalanceRatioPct: float = 150.0  # 150% => 1.5
    PriceRange: int = 3               # niveles consecutivos por cluster
    TickSize: float = 0.25

def default_params(tick_size: float) -> Params:
    p = Params()
    p.TickSize = float(tick_size)
    return p

@dataclass
class HypothesesResult:
    vela_pos_neg: bool
    delta_coincide: bool
    poc_posicion: bool
    absorciones_validas: bool
    imbalances: bool
    subasta_cerrada: bool
    es_long: bool

    def score(self) -> int:
        # Suma base de 4 hipótesis
        base = int(self.vela_pos_neg) + int(self.delta_coincide) + int(self.poc_posicion) + int(self.absorciones_validas)
        if base < 4:
            return base
        # Solo si base >= 4, suman extras
        extras = int(self.imbalances) + int(self.subasta_cerrada)
        return base + extras

def _cluster_delta_acumulado(ask_bid_by_price: Dict[float, Tuple[int, int]],
                             start_price: float, end_price: float,
                             price_range: int, tick: float) -> Optional[float]:
    """Suma el delta (ask-bid) en un cluster de 'price_range' niveles que empieza en 'start_price'.
       Retorna None si el cluster excede 'end_price' (rango inferior/superior según orientación).
    """
    prices = []
    for i in range(price_range):
        p = start_price + i * tick
        prices.append(p)
    if prices[-1] > end_price + 1e-9:
        return None
    delta_sum = 0.0
    for p in prices:
        pair = ask_bid_by_price.get(round(p, 10))
        if pair is None:
            continue
        a, b = pair
        delta_sum += (a - b)
    return delta_sum

def _tiene_cluster_con_delta_extremo(ask_bid_by_price: Dict[float, Tuple[int, int]],
                                     precio_inicio: float, precio_fin: float,
                                     buscar_negativo: bool, delta_threshold: int,
                                     price_range: int, tick: float) -> bool:
    """Chequea si existe un cluster contiguo de 'price_range' con delta acumulado
       <= -threshold (si buscar_negativo) o >= threshold en el rango [inicio, fin].
    """
    if precio_fin < precio_inicio:
        precio_inicio, precio_fin = precio_fin, precio_inicio
    p = precio_inicio
    while p <= precio_fin + 1e-9:
        suma = _cluster_delta_acumulado(ask_bid_by_price, p, precio_fin, price_range, tick)
        if suma is not None:
            if buscar_negativo and suma <= -abs(delta_threshold):
                return True
            if not buscar_negativo and suma >= abs(delta_threshold):
                return True
        p = round(p + tick, 10)
    return False

def _tiene_absorciones_validas(ask_bid_by_price: Dict[float, Tuple[int, int]],
                               open_: float, high: float, low: float, close: float,
                               vela_positiva: bool, delta_abs_min: int,
                               price_range: int, tick: float) -> bool:
    """Reglas:
       - Vela positiva: absorción vendedora (delta negativo) en lower wick [low, min(open,close)]
                        y NO absorción compradora (delta positivo) en upper wick [max(open,close), high]
       - Vela negativa: absorción compradora en upper wick y NO absorción vendedora en lower wick.
    """
    cuerpo_inf = min(open_, close)
    cuerpo_sup = max(open_, close)

    if vela_positiva:
        # Absorción vendedora (delta negativo) en lower wick
        tiene_sell_abs = _tiene_cluster_con_delta_extremo(
            ask_bid_by_price, low, cuerpo_inf, True, delta_abs_min, price_range, tick
        )
        if not tiene_sell_abs:
            return False
        # No debe haber absorción compradora en upper wick
        tiene_buy_abs = _tiene_cluster_con_delta_extremo(
            ask_bid_by_price, cuerpo_sup, high, False, delta_abs_min, price_range, tick
        )
        if tiene_buy_abs:
            return False
        return True
    else:
        # Absorción compradora en upper wick
        tiene_buy_abs = _tiene_cluster_con_delta_extremo(
            ask_bid_by_price, cuerpo_sup, high, False, delta_abs_min, price_range, tick
        )
        if not tiene_buy_abs:
            return False
        # No debe haber absorción vendedora en lower wick
        tiene_sell_abs = _tiene_cluster_con_delta_extremo(
            ask_bid_by_price, low, cuerpo_inf, True, delta_abs_min, price_range, tick
        )
        if tiene_sell_abs:
            return False
        return True

def _tiene_imbalance(ask_bid_by_price: Dict[float, Tuple[int, int]],
                     high: float, low: float, vela_positiva: bool,
                     imbalance_ratio_pct: float, tick: float) -> bool:
    """Recorre niveles High -> Low chequeando:
       - Largos: ask_i / bid_{i-1} >= ratio
       - Cortos: bid_{i-1} / ask_i >= ratio
    """
    if high == low:
        return False
    ratio = imbalance_ratio_pct / 100.0
    levels = price_levels(high, low, tick)  # High -> Low
    for i in range(len(levels) - 1):
        p = levels[i]
        p_next = levels[i + 1]  # p - tick
        pair_curr = ask_bid_by_price.get(round(p, 10))
        pair_next = ask_bid_by_price.get(round(p_next, 10))
        if pair_curr is None or pair_next is None:
            continue
        ask_i, _ = pair_curr
        _, bid_next = pair_next

        if vela_positiva and bid_next > 0:
            if (ask_i / bid_next) >= ratio:
                return True
        if not vela_positiva and ask_i > 0:
            if (bid_next / ask_i) >= ratio:
                return True
    return False

def _subasta_bien_cerrada(ask_bid_by_price: Dict[float, Tuple[int, int]],
                          high: float, low: float, vela_positiva: bool) -> bool:
    """Para largos: Ask en Low == 0. Para cortos: Bid en High == 0."""
    if vela_positiva:
        pair = ask_bid_by_price.get(round(low, 10))
        if pair is None:
            return False
        ask_low, _ = pair
        return ask_low == 0
    else:
        pair = ask_bid_by_price.get(round(high, 10))
        if pair is None:
            return False
        _, bid_high = pair
        return bid_high == 0

def evaluar_hipotesis_row(row, p: Params) -> HypothesesResult:
    # Mapa precio -> (ask, bid)
    ab = ask_bid_map(row["High"], row["Low"], p.TickSize, row["Ask"], row["Bid"])

    # Vela positiva/negativa (Close vs midpoint del rango H-L)
    mid = row["Low"] + (row["High"] - row["Low"]) / 2.0
    vela_pos = row["Close"] > mid
    vela_neg = row["Close"] < mid
    vela_pos_neg = bool(vela_pos or vela_neg)
    es_long = bool(vela_pos)

    # Delta coincide con el sentido y supera umbral
    delta = float(row.get("Delta", 0.0))
    delta_ok = (vela_pos and delta > p.DeltaMin) or (vela_neg and delta < -p.DeltaMin)

    # POC/MVC respecto al cierre
    poc = float(row["MVC"])
    poc_ok = (vela_pos and row["Close"] > poc) or (vela_neg and row["Close"] < poc)

    # Absorciones
    absor_ok = _tiene_absorciones_validas(
        ab, float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"]),
        vela_pos, p.DeltaAbsMin, p.PriceRange, p.TickSize
    )

    # Imbalances
    imb_ok = _tiene_imbalance(ab, float(row["High"]), float(row["Low"]), vela_pos, p.ImbalanceRatioPct, p.TickSize)

    # Subasta
    subasta_ok = _subasta_bien_cerrada(ab, float(row["High"]), float(row["Low"]), vela_pos)

    return HypothesesResult(
        vela_pos_neg=vela_pos_neg,
        delta_coincide=delta_ok,
        poc_posicion=poc_ok,
        absorciones_validas=absor_ok,
        imbalances=imb_ok,
        subasta_cerrada=subasta_ok,
        es_long=es_long,
    )

def compute_signals(df: pd.DataFrame, p: Params) -> pd.DataFrame:
    """Devuelve un DataFrame con columnas booleanas por hipótesis, score y señal:
       signal = 1 (largo), -1 (corto), 0 (sin señal)
    """
    out = df.copy()
    cols = ["H_pos_neg", "H_delta", "H_poc", "H_absor", "H_imb", "H_subasta", "score", "signal"]
    for c in cols:
        if c in out.columns:
            out = out.drop(columns=[c])

    res = df.apply(lambda r: evaluar_hipotesis_row(r, p), axis=1)

    out["H_pos_neg"] = res.map(lambda x: x.vela_pos_neg)
    out["H_delta"]   = res.map(lambda x: x.delta_coincide)
    out["H_poc"]     = res.map(lambda x: x.poc_posicion)
    out["H_absor"]   = res.map(lambda x: x.absorciones_validas)
    out["H_imb"]     = res.map(lambda x: x.imbalances)
    out["H_subasta"] = res.map(lambda x: x.subasta_cerrada)
    out["score"]     = res.map(lambda x: x.score())

    # Señal: solo si score >= 4. Tipo según es_long
    out["signal"] = 0
    mask = out["score"] >= 4
    out.loc[mask & res.map(lambda x: x.es_long), "signal"] = 1
    out.loc[mask & (~res.map(lambda x: x.es_long)), "signal"] = -1
    return out
