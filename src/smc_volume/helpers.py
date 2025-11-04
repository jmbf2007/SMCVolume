from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Tuple, Optional, List

Number = float

@dataclass
class CandleOF:
    """Representa una vela con datos de Order Flow."""
    time: object
    open: Number
    high: Number
    low: Number
    close: Number
    mvc: Number   # precio del cluster máximo (POC)
    volume: Number
    delta: Number
    ask: List[int]  # desde high -> low (inclusive)
    bid: List[int]  # desde high -> low (inclusive)

def price_levels(high: Number, low: Number, tick: Number) -> List[Number]:
    """Genera los niveles de precio de High a Low (inclusive) respetando el tick."""
    if tick <= 0:
        raise ValueError("Tick debe ser > 0")
    n = int(round((high - low) / tick)) + 1
    # Evitamos acumulación de flotantes cuantizando por tick
    return [round(high - i * tick, 10) for i in range(n)]

def ask_bid_map(
    high: Number,
    low: Number,
    tick: Number,
    ask: List[int],
    bid: List[int]
) -> Dict[Number, Tuple[int, int]]:
    """Mapea precio -> (ask, bid) asumiendo listas de High a Low (inclusive).
       Si hay discrepancia en longitudes, se recorta al mínimo.
    """
    levels = price_levels(high, low, tick)
    m = min(len(levels), len(ask), len(bid))
    return {levels[i]: (int(ask[i]), int(bid[i])) for i in range(m)}

def midpoint(low: Number, high: Number) -> Number:
    """Calcula el punto medio entre High y Low."""
    return low + (high - low) / 2.0

def get_pair(m: Dict[Number, Tuple[int, int]], price: Number) -> Optional[Tuple[int, int]]:
    """Devuelve (ask,bid) para un precio dado, o None si no existe."""
    return m.get(price, None)
