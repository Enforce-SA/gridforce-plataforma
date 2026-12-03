"""Spread do mercado diário entre as N horas mais caras e as N horas mais baratas de cada dia.

Segue a definição do indicador diário de spread publicado pelo OMIE desde agosto de 2026 (base dos futuros
de spread anunciados pelo OMIP), para Portugal e Espanha:
    spread do dia = média dos N h mais caras - média dos N h mais baratas, em EUR/MWh,
com preços quarto-horários (N = 1, 2 ou 4 horas = 4, 8 ou 16 quartos de hora) e dois métodos:
  - "não consecutivos": os quartos de hora mais caros e mais baratos do dia, em qualquer ordem;
  - "consecutivos": o bloco contínuo de N horas com média mais alta e o bloco contínuo com média mais baixa.
Antes de 1/10/2025 o mercado diário era horário (cada hora vale 4 quartos de hora iguais), por isso o mesmo
cálculo dá o spread das N horas.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

METHODS = ["Não consecutivos", "Consecutivos"]
COLS = ["Média das horas mais caras (EUR/MWh)", "Média das horas mais baratas (EUR/MWh)", "Spread (EUR/MWh)"]


def _day(vals: np.ndarray, k: int, consecutive: bool) -> tuple[float, float]:
    v = vals[~np.isnan(vals)]
    if len(v) == 0:
        return np.nan, np.nan
    k = max(1, min(k, len(v)))
    if consecutive:
        m = np.convolve(v, np.ones(k) / k, mode="valid")  # médias de todos os blocos contínuos de k períodos
        return float(m.max()), float(m.min())
    s = np.sort(v)
    return float(s[-k:].mean()), float(s[:k].mean())


def daily_spread(prices: pd.Series, hours: float = 4, method: str = METHODS[0]) -> pd.DataFrame:
    """Spread diário. prices: série de 15 min (ou horária) em hora local, EUR/MWh."""
    step_h = pd.Series(prices.index).diff().median() / pd.Timedelta(hours=1)
    k = int(round(hours / step_h)) if step_h and step_h > 0 else int(hours * 4)
    cons = method == METHODS[1]
    rows = {}
    for day, g in prices.groupby(prices.index.date):
        hi, lo = _day(g.to_numpy(dtype=float), k, cons)
        rows[pd.Timestamp(day)] = (hi, lo, hi - lo)
    df = pd.DataFrame.from_dict(rows, orient="index", columns=COLS)
    df.index.name = "Dia"
    return df


def monthly_summary(daily: pd.DataFrame) -> pd.DataFrame:
    s = daily[COLS[2]]
    g = s.groupby(s.index.to_period("M"))
    out = pd.DataFrame({
        "Spread médio (EUR/MWh)": g.mean(), "Spread mínimo (EUR/MWh)": g.min(),
        "Spread máximo (EUR/MWh)": g.max(), "Dias": g.count(),
        "Média das horas mais caras (EUR/MWh)": daily[COLS[0]].groupby(s.index.to_period("M")).mean(),
        "Média das horas mais baratas (EUR/MWh)": daily[COLS[1]].groupby(s.index.to_period("M")).mean(),
    })
    out.index = out.index.astype(str)
    out.index.name = "Mês"
    return out


def stats(daily: pd.DataFrame) -> dict:
    s = daily[COLS[2]].dropna()
    if s.empty:
        return {}
    return {"Spread médio (EUR/MWh)": s.mean(), "Mediana (EUR/MWh)": s.median(), "P10 (EUR/MWh)": s.quantile(0.1),
            "P90 (EUR/MWh)": s.quantile(0.9), "Mínimo (EUR/MWh)": s.min(), "Máximo (EUR/MWh)": s.max(),
            "Spread acumulado (EUR/MWh por MW·dia, soma)": s.sum(), "Dias": int(s.count())}


def battery_capture(dispatch: pd.DataFrame, hours_step: float = 0.25) -> pd.DataFrame:
    """Spread realizado pela bateria por mês no mercado diário: preço médio (ponderado pela energia) a que
    descarrega menos o preço médio a que carrega. Usa o preço do mercado diário (da_price) do despacho."""
    d = dispatch
    p = d["da_price"]
    m = (d.index.tz_localize(None) if d.index.tz is not None else d.index).to_period("M")
    dis = d["dis"] * hours_step / 1000  # MWh
    ch = d["ch"] * hours_step / 1000
    g_dis, g_ch = dis.groupby(m).sum(), ch.groupby(m).sum()
    p_dis = (dis * p).groupby(m).sum() / g_dis.replace(0, np.nan)
    p_ch = (ch * p).groupby(m).sum() / g_ch.replace(0, np.nan)
    out = pd.DataFrame({"Preço médio de descarga (EUR/MWh)": p_dis, "Preço médio de carga (EUR/MWh)": p_ch,
                        "Spread realizado (EUR/MWh)": p_dis - p_ch, "Energia descarregada (MWh)": g_dis})
    out.index = out.index.astype(str)
    out.index.name = "Mês"
    return out
