"""Modelo de projeto e execução de uma simulação completa (todas as variantes).

É a camada que a interface web e os scripts usam: recebe a configuração do
projeto, prepara as séries (preços, PV, consumo, tarifas), corre o despacho
por variante e ano, e devolve métricas, cashflows e séries para gráficos.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field, replace
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from .data.load import map_year_profile, normalize_load, shopping_centre
from .data.omie import day_ahead_prices
from .data.pvgis import MOUNTINGS, map_to_index, pv_profile_per_kwp
from .dispatch import Battery, Markets, Site, simulate_year

DT_H = 0.25  # h, passo da simulação
from .finance import financing, annual_energy, annual_streams, investment_case
from .tariffs import TAR_2026, contracted_power_cost, import_adder_eur_mwh

_BUNDLED_CACHE = Path(__file__).resolve().parent.parent / "cache"
# No Azure, GRIDFORCE_CACHE aponta para uma pasta persistente (/home/...), para os dados descarregados
# não se perderem a cada reinício; os ficheiros que vêm com a aplicação são copiados para lá.
CACHE = Path(os.environ.get("GRIDFORCE_CACHE") or _BUNDLED_CACHE)
if CACHE != _BUNDLED_CACHE:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        for _f in _BUNDLED_CACHE.glob("*.csv"):
            if not (CACHE / _f.name).exists():
                shutil.copy2(_f, CACHE / _f.name)
    except OSError:
        CACHE = _BUNDLED_CACHE
from .version import VERSION as _V, DATE as _D
ENGINE_VERSION = f"GridForce {_V} ({_D})"


@dataclass
class Variant:
    name: str
    pv_kwp: float
    bess_kwh: float
    bess_kw: float
    capex_eur: float | None = None    # capex total da variante (substitui o cálculo por kWp/kWh)


@dataclass
class ProjectConfig:
    name: str = "Novo projeto"
    scenario: str = ""                        # cenário a que o projeto pertence (ex.: Investment Grade), para comparar
    lat: float = 38.96
    lon: float = -9.33
    # consumo
    annual_load_mwh: float = 4666.4
    load_kw: np.ndarray | None = None         # série medida de 15 min (opcional, 1 ano)
    # ligação e tarifas
    voltage_level: str | None = "MT"          # MAT, AT, MT, BTE ou None (sem tarifas de acesso)
    import_limit_kw: float = 1e6
    export_limit_kw: float = 1e6
    extra_import_eur_mwh: float = 0.0         # margem do comercializador, CIEG, IEC...
    export_fee_eur_mwh: float = 0.0
    # venda da energia PV injetada a preço fixo (PPA); None = tudo a preço OMIE
    ppa_price_eur_mwh: float | None = None
    ppa_escalation_eur_mwh_yr: float = 0.0    # aumento linear por ano (ex.: 45,9 -> 46,8 -> ...)
    # PV
    pv_tilt: float = 10.0
    pv_azimuth: float = 180.0
    pv_mounting: str = "Fixo"           # ver data.pvgis.MOUNTINGS
    pv_loss_pct: float = 14.0
    # produção PV calculada noutra ferramenta (PVsol, PVsyst...): kW AC por quarto de hora a partir de 1 de janeiro,
    # para um sistema de pv_profile_kwp; None = PVGIS. Escala-se por kWp para cada variante, sem corte pelo inversor.
    pv_kw_profile: np.ndarray | None = None
    pv_profile_kwp: float = 0.0               # potência de pico do sistema do ficheiro (0 = maior kWp das variantes)
    pv_dc_ac_ratio: float = 1.2
    pv_degradation_yr: float = 0.005
    pv_capex_eur_kwp: float = 900.0
    pv_opex_eur_kwp_yr: float = 0.0
    # bateria
    bess_rte: float = 0.88
    bess_soc_min: float = 0.05
    bess_soc_max: float = 0.95
    bess_degradation_yr: float = 0.02
    bess_wear_eur_mwh: float = 5.0
    bess_max_cycles_day: float | None = None  # limite de ciclos completos por dia (média na janela)
    bess_capex_eur_kwh: float = 509.05
    bess_eta_charge: float | None = None      # eficiências separadas (ex.: 0,92/0,92); None = raiz da RTE
    bess_eta_discharge: float | None = None
    bess_deg_mode: str = "linear"             # "linear" (% por ano) ou "ciclos" (calendário + ciclos equivalentes)
    bess_cal_fade_yr: float = 0.01            # perda por calendário (fração por ano)
    bess_cycle_fade_per_efc: float = 0.000033 # perda por ciclo equivalente (0,0033% por ciclo)
    bess_eol_pct: float = 0.70                # fim de vida (estado de saúde mínimo)
    bess_augment: bool = False                # repor a capacidade quando chega ao fim de vida
    bess_augment_eur_kwh: float = 150.0       # custo da reposição por kWh reposto
    pcs_replace_year: int = 0                 # ano de substituição do PCS (0 = não)
    pcs_replace_eur_kw: float = 0.0
    bess_availability: float = 1.0            # disponibilidade técnica (reduz potência e energia médias)
    bess_aux_kw_per_mw: float = 0.0           # consumos auxiliares (kW por MW de bateria), sempre ligados
    bess_opex_eur_kwh_yr: float = 0.0
    # custos do projeto (além dos custos por kWp/kWh)
    other_capex_eur: float = 0.0              # outros custos de investimento (desenvolvimento, etc.)
    licensing_capex_eur: float = 0.0          # licenciamento e ligação à rede (separado do equipamento)
    emission_factor_g_kwh: float = 470.0      # fator de emissões da rede (g CO2/kWh), para as emissões evitadas
    om_eur_yr: float = 0.0                    # O&M fixo no 1.º ano
    om_escalation_yr: float = 0.0             # crescimento composto anual do O&M
    insurance_eur_yr: float = 0.0             # seguro no 1.º ano
    insurance_change_yr: float = 0.0          # variação linear anual, em % do valor inicial (ex.: -0.0212)
    bsp_fee_pct: float = 0.0                  # comissão do agregador/BSP sobre receitas de serviços de sistema
    price_escalation_yr: float = 0.0          # escalada anual dos preços de mercado e tarifas (composta)
    ancillary_decline_yr: float = 0.0         # quebra anual dos preços de serviços de sistema (aFRR, mFRR), composta,
                                              # além da escalada (ex.: mais baterias nos MSS fazem descer os preços)
    residual_value_pct: float = 0.0           # valor residual no fim do projeto, em % do capex
    # mercados
    arbitrage: bool = True
    afrr: bool = False
    afrr_act_rate: float = 0.10
    afrr_duration_h: float = 1.0
    afrr_acceptance: float = 1.0              # fração das horas com oferta aceite (GridCog: 0,5)
    afrr_cap_scale: float = 1.0               # ajuste dos preços de capacidade aFRR (1 = ENTSO-E)
    intraday: bool = False                    # bateria também negoceia no intradiário contínuo
    intraday_capture: float = 0.25            # fração da vantagem do intradiário que se assume capturada
    mfrr: bool = False                        # reserva mFRR (só energia ativada)
    mfrr_up_act_rate: float = 0.40
    mfrr_dn_act_rate: float = 0.49
    mfrr_duration_h: float = 0.25
    mfrr_up_cap_eur_mw_h: float = 36.0         # banda mFRR a subir: leilões ERSE/REN, 2.º sem. 2026 ~36 EUR/MW/h
    mfrr_dn_cap_eur_mw_h: float = 0.0
    pv_bess_share: float | None = None        # % da produção PV imposta para carregar a bateria (None = automática; sem campo na app)
    pv_ss: str | float | None = None          # PV em serviços de sistema (reserva a descer): None = não participa, "auto", ou fração imposta
    bess_ss_share: float | None = None        # % da potência da bateria imposta para serviços de sistema (None = automática)
    prices_start: dt.date = dt.date(2025, 10, 1)
    prices_end: dt.date = dt.date(2026, 9, 30)
    # financeiro
    start_year: int = 2026
    years: int = 16
    discount_rate: float = 0.08
    fast: bool = True                         # simula 1.º e último ano e interpola os restantes
    # financiamento e impostos (Fase D); com tudo a zero o caso é antes de impostos e só com capital próprio
    tax_rate: float = 0.0                     # IRC + derrama
    dep_years: int = 15                       # amortização fiscal linear do capex
    debt_pct: float = 0.0                     # dívida em % do capex
    debt_rate: float = 0.05
    debt_tenor: int = 10
    debt_kind: str = "anuidade"               # "anuidade" ou "constante"
    min_dscr: float | None = None             # se definido, reduz a dívida para cumprir este DSCR mínimo
    equity_rate: float | None = None          # taxa para o VAL do acionista (por omissão a taxa de desconto)
    # janela de preços de serviços de sistema, se diferente da dos preços de energia (usado nos cenários
    # de anos anteriores: a ENTSO-E não tem séries completas e coerentes para os anos antigos)
    ancillary_window: tuple | None = None
    horizon_days: int = 7                     # horizonte de otimização do despacho (7 = semana com previsão perfeita, 1 = dia a dia)
    variants: list[Variant] = field(default_factory=list)


@dataclass
class VariantResult:
    variant: Variant
    metrics: dict
    yearly_streams: pd.DataFrame          # ano x fonte de valor (EUR)
    cashflows: pd.Series                  # cashflow do projeto vs base (EUR)
    energy_y1: dict
    dispatch_y1: pd.DataFrame
    annual: pd.DataFrame | None = None    # receitas, opex, EBITDA, capex, valor residual, cashflow por ano
    parts: dict | None = None             # peças do cashflow, para sensibilidades sem voltar a simular
    capex_parts: dict | None = None       # capex por componente (equipamento, licenciamento, outros)
    flows_y1: dict | None = None          # fluxos de energia entre ativos no 1.º ano (MWh)
    emissions: pd.DataFrame | None = None # emissões evitadas por ano face à base (t CO2)


@dataclass
class ProjectResult:
    config: ProjectConfig
    baseline_streams: dict
    baseline_energy: dict
    variants: list[VariantResult]
    audit: dict | None = None
    rates: pd.DataFrame | None = None     # preços e custos aplicados em cada ano (auditoria)


def pv_reference_kwp(cfg: ProjectConfig) -> float:
    """kWp do sistema a que corresponde o ficheiro de produção PV (por omissão, o maior das variantes)."""
    if cfg.pv_profile_kwp and cfg.pv_profile_kwp > 0:
        return float(cfg.pv_profile_kwp)
    return max([float(v.pv_kwp or 0.0) for v in cfg.variants] or [0.0])


def _inputs(cfg: ProjectConfig):
    da = day_ahead_prices(cfg.prices_start, cfg.prices_end, cache_dir=CACHE)
    idx = da.index
    if cfg.pv_kw_profile is not None:
        ref = pv_reference_kwp(cfg)
        if ref <= 0:
            raise ValueError("Falta a potência de pico (kWp) do sistema simulado no ficheiro de produção PV.")
        pv1 = map_year_profile(normalize_load(cfg.pv_kw_profile), idx) / ref
    else:
        pv1 = map_to_index(pv_profile_per_kwp(cfg.lat, cfg.lon, cfg.pv_tilt, cfg.pv_azimuth,
                                              loss_pct=cfg.pv_loss_pct, tracking=MOUNTINGS.get(cfg.pv_mounting, 0),
                                              cache_dir=CACHE), idx)
    if cfg.load_kw is not None:
        # ano tipo de 1 de janeiro a 31 de dezembro, aplicado pela data do calendário (como o PV e os preços)
        load = map_year_profile(normalize_load(cfg.load_kw), idx)
    elif cfg.annual_load_mwh <= 0:  # parque sem consumo (só produção e armazenamento)
        load = np.zeros(len(idx))
    else:
        load = shopping_centre(idx, cfg.annual_load_mwh)
    anc_idx = idx
    if cfg.ancillary_window and (cfg.afrr or cfg.mfrr):
        anc_idx = day_ahead_prices(*cfg.ancillary_window, cache_dir=CACHE).index

    def fit(df_):  # alinha por posição quando os serviços de sistema vêm de outro ano
        if df_ is None or anc_idx is idx:
            return df_
        return pd.DataFrame({c: np.resize(df_[c].values, len(idx)) for c in df_.columns}, index=idx)
    from .data import entsoe as _entsoe
    _entsoe.LAST_NOTES.clear()
    afrr = None
    if cfg.afrr:
        from .data.entsoe import afrr_prices
        afrr = fit(afrr_prices(anc_idx, cache_dir=CACHE))
    idp = None
    if cfg.intraday:
        from .data.omie import intraday_prices
        idp = intraday_prices(cfg.prices_start, cfg.prices_end, cache_dir=CACHE).reindex(idx).values
    mf = None
    if cfg.mfrr:
        from .data.entsoe import mfrr_prices
        mf = fit(mfrr_prices(anc_idx, cache_dir=CACHE))
    mkt = Markets(day_ahead=da.values,
                  intraday=idp, intraday_capture=cfg.intraday_capture,
                  mfrr_up_act_price=None if mf is None else mf.up_act.values * (1 - cfg.bsp_fee_pct),
                  mfrr_dn_act_price=None if mf is None else mf.dn_act.values,
                  mfrr_up_act_rate=cfg.mfrr_up_act_rate, mfrr_dn_act_rate=cfg.mfrr_dn_act_rate,
                  mfrr_duration_h=cfg.mfrr_duration_h, enable_mfrr=mf is not None,
                  mfrr_up_cap=cfg.mfrr_up_cap_eur_mw_h * (1 - cfg.bsp_fee_pct),
                  mfrr_dn_cap=cfg.mfrr_dn_cap_eur_mw_h * (1 - cfg.bsp_fee_pct),
                  afrr_up_cap=None if afrr is None else afrr.up_cap.values * cfg.afrr_cap_scale * (1 - cfg.bsp_fee_pct),
                  afrr_dn_cap=None if afrr is None else afrr.dn_cap.values * cfg.afrr_cap_scale * (1 - cfg.bsp_fee_pct),
                  afrr_up_act_price=None if afrr is None else afrr.up_act.values * (1 - cfg.bsp_fee_pct),
                  afrr_dn_act_price=None if afrr is None else afrr.dn_act.values,
                  afrr_up_act_rate=cfg.afrr_act_rate, afrr_dn_act_rate=cfg.afrr_act_rate,
                  afrr_acceptance=cfg.afrr_acceptance,
                  reserve_duration_h=cfg.afrr_duration_h,
                  enable_afrr=afrr is not None, enable_arbitrage=cfg.arbitrage,
                  ss_share=cfg.bess_ss_share, pv_bess_share=cfg.pv_bess_share,
                  pv_ss=cfg.pv_ss)
    tar = TAR_2026.get(cfg.voltage_level) if cfg.voltage_level else None
    adder = (import_adder_eur_mwh(idx, tar) if tar else np.zeros(len(idx))) + cfg.extra_import_eur_mwh
    site = Site(import_limit_kw=cfg.import_limit_kw, export_limit_kw=cfg.export_limit_kw,
                import_adder_eur_mwh=adder, export_fee_eur_mwh=cfg.export_fee_eur_mwh,
                ppa_price_eur_mwh=cfg.ppa_price_eur_mwh)
    return idx, pv1, load, mkt, site, tar


ANCILLARY_PREFIXES = ("aFRR", "mFRR")


def ancillary_factor(cfg: ProjectConfig) -> np.ndarray:
    """Fator anual dos preços de serviços de sistema: (1 - quebra) ** ano, com o 1.º ano = 1."""
    d = float(getattr(cfg, "ancillary_decline_yr", 0.0) or 0.0)
    return (1 - d) ** np.arange(cfg.years)


def run_project(cfg: ProjectConfig, progress=None) -> ProjectResult:
    idx, pv1, load, mkt, site, tar = _inputs(cfg)

    def streams(df):
        st = annual_streams(df, export_fee=cfg.export_fee_eur_mwh,
                            act_up=mkt.afrr_up_act_rate, act_dn=mkt.afrr_dn_act_rate,
                            acceptance=mkt.afrr_acceptance)
        st["Tarifas de acesso - potência contratada"] = -contracted_power_cost(df.imp.values, tar) if tar else 0.0
        return st

    base = simulate_year(idx, load, np.zeros_like(load), mkt, None, site)
    base_st = streams(base.df)
    base_net = sum(base_st.values())

    results = []
    total_steps = len(cfg.variants) * (2 if cfg.fast and cfg.bess_deg_mode != "ciclos" else
                                       (cfg.years // 5 + 2 if cfg.fast else cfg.years))
    done = 0
    for v in cfg.variants:
        cyc_mode = cfg.bess_deg_mode == "ciclos" and v.bess_kwh > 0 and v.bess_kw > 0
        if cyc_mode:
            sim_years = sorted(set(range(0, cfg.years, 5 if cfg.fast else 1)) | {cfg.years - 1})
        else:
            sim_years = [0, cfg.years - 1] if cfg.fast and cfg.years > 1 else list(range(cfg.years))
        per_year, d1 = {}, None
        soh, efc_yr = 1.0, 0.0
        soh_path, efc_path = [], []
        repl = np.zeros(cfg.years)        # augmentation e substituições (EUR, positivos = custo)
        aug_prev = False
        for y in range(cfg.years):
            if not cyc_mode:
                soh = max(1 - cfg.bess_degradation_yr * y, 0.05)   # perda de capacidade linear (como a GridCog)
            soh_path.append(soh)
            # em modo ciclos simula também o ano em que a bateria chega ao fim de vida e o ano a seguir
            # à reposição, para a interpolação não esconder o "dente de serra" da capacidade
            near_eol = cyc_mode and efc_yr and soh - (cfg.bess_cal_fade_yr + cfg.bess_cycle_fade_per_efc * efc_yr) < cfg.bess_eol_pct
            if y in sim_years or aug_prev or near_eol:
                pv = pv1 * v.pv_kwp * (1 - cfg.pv_degradation_yr) ** y
                if cfg.pv_kw_profile is None:   # o ficheiro externo já vem em AC, cortado pelo inversor
                    pv = np.minimum(pv, v.pv_kwp / cfg.pv_dc_ac_ratio)
                bat = None
                if v.bess_kwh > 0 and v.bess_kw > 0:
                    av = cfg.bess_availability
                    bat = Battery(v.bess_kwh * soh * av, v.bess_kw * av, rte=cfg.bess_rte,
                                  soc_min=cfg.bess_soc_min, soc_max=cfg.bess_soc_max,
                                  degradation_eur_mwh=cfg.bess_wear_eur_mwh,
                                  max_cycles_per_day=cfg.bess_max_cycles_day or None,
                                  eta_charge=cfg.bess_eta_charge, eta_discharge=cfg.bess_eta_discharge)
                site_y = site
                if cfg.ppa_price_eur_mwh is not None:
                    site_y = replace(site, ppa_price_eur_mwh=cfg.ppa_price_eur_mwh + cfg.ppa_escalation_eur_mwh_yr * y)
                load_v = load + (cfg.bess_aux_kw_per_mw * v.bess_kw / 1000.0 if bat is not None else 0.0)
                res = simulate_year(idx, load_v, pv, mkt, bat, site_y, window_days=cfg.horizon_days)
                per_year[y] = streams(res.df)
                if bat is not None:
                    dd = res.df
                    thr = float((dd.dis + dd.rup * mkt.afrr_up_act_rate * mkt.afrr_acceptance
                                 + dd.mup * mkt.mfrr_up_act_rate).sum() * 0.25)       # kWh descarregados
                    efc_yr = thr / v.bess_kwh                                            # ciclos equivalentes
                if y == 0:
                    d1 = res.df
                done += 1
                if progress:
                    progress(min(done / total_steps, 1.0), f"{v.name}: ano {cfg.start_year + y}")
            efc_path.append(efc_yr)
            aug_prev = False
            if cyc_mode:
                soh -= cfg.bess_cal_fade_yr + cfg.bess_cycle_fade_per_efc * efc_yr
                if soh < cfg.bess_eol_pct and y < cfg.years - 1:
                    if cfg.bess_augment:
                        repl[y] += (1 - soh) * v.bess_kwh * cfg.bess_augment_eur_kwh
                        soh = 1.0
                        aug_prev = True
                    soh = max(soh, 0.05)
            if cfg.pcs_replace_year and y + 1 == cfg.pcs_replace_year and v.bess_kw:
                repl[y] += cfg.pcs_replace_eur_kw * v.bess_kw
        ys = pd.DataFrame(per_year).T.sort_index()
        ys = ys.reindex(range(cfg.years)).interpolate(method="index")
        ys.index = [cfg.start_year + i for i in ys.index]
        esc = (1 + cfg.price_escalation_yr) ** np.arange(cfg.years)
        anc = ancillary_factor(cfg)
        ppa_col = "Venda PV a preço fixo (PPA)"
        # a quebra dos serviços de sistema aplica-se às receitas com o despacho de cada ano simulado
        # (não volta a otimizar a bateria; como nas sensibilidades, fica do lado prudente)
        col_f = {c_: (1.0 if c_ == ppa_col else esc * (anc if c_.startswith(ANCILLARY_PREFIXES) else 1.0))
                 for c_ in ys.columns}
        for c_ in ys.columns:
            ys[c_] = ys[c_].values * col_f[c_]
        base_y = pd.DataFrame({c_: base_st.get(c_, 0.0) * np.broadcast_to(col_f[c_], (cfg.years,))
                               for c_ in ys.columns}, index=ys.index)
        if ppa_col in base_y:
            base_y[ppa_col] = 0.0
        net_vs_base = (ys.sum(axis=1).values - base_y.sum(axis=1).values).tolist()
        capex_equip = (v.capex_eur if v.capex_eur is not None
                       else v.pv_kwp * cfg.pv_capex_eur_kwp + v.bess_kwh * cfg.bess_capex_eur_kwh)
        capex = capex_equip + cfg.licensing_capex_eur + cfg.other_capex_eur
        capex_parts = {"Equipamento (PV e bateria)": capex_equip,
                       "Licenciamento e ligação à rede": cfg.licensing_capex_eur,
                       "Outros custos de investimento": cfg.other_capex_eur}
        yrs = np.arange(cfg.years)
        opex_y = (v.pv_kwp * cfg.pv_opex_eur_kwp_yr + v.bess_kwh * cfg.bess_opex_eur_kwh_yr
                  + cfg.om_eur_yr * (1 + cfg.om_escalation_yr) ** yrs
                  + np.maximum(cfg.insurance_eur_yr * (1 + cfg.insurance_change_yr * yrs), 0.0))
        opex = float(opex_y[0])
        residual = cfg.residual_value_pct * capex
        net_res = list(net_vs_base)
        net_res[-1] += residual
        ic = investment_case(net_res, capex, opex_y + repl, cfg.discount_rate, cfg.start_year)
        yrs_lbl = [cfg.start_year + i for i in range(cfg.years)]
        annual = pd.DataFrame({
            "Receitas líquidas face à base": net_vs_base, "Opex": -opex_y,
            "EBITDA": np.array(net_vs_base) - opex_y, "Valor residual": [0.0] * (cfg.years - 1) + [residual],
            "Estado de saúde da bateria (%)": [100 * x for x in soh_path] if v.bess_kwh else [None] * cfg.years,
            "Ciclos equivalentes no ano": efc_path if v.bess_kwh else [None] * cfg.years,
        }, index=yrs_lbl)
        annual.loc[cfg.start_year - 1] = {"Receitas líquidas face à base": 0.0, "Opex": 0.0, "EBITDA": 0.0,
                                          "Valor residual": 0.0}
        annual = annual.sort_index()
        annual.insert(3, "Capex", [-capex] + [0.0] * cfg.years)
        annual.insert(4, "Augmentation e substituições", [0.0] + list(-repl))
        annual["Cashflow"] = (annual["EBITDA"] + annual["Capex"] + annual["Augmentation e substituições"]
                              + annual["Valor residual"])
        fin = None
        if cfg.tax_rate > 0 or cfg.debt_pct > 0:
            fin = financing(np.array(net_vs_base) - opex_y - repl, capex, residual, cfg.discount_rate,
                            debt_pct=cfg.debt_pct, debt_rate=cfg.debt_rate, debt_tenor=cfg.debt_tenor,
                            debt_kind=cfg.debt_kind, min_dscr=cfg.min_dscr, tax_rate=cfg.tax_rate,
                            dep_years=cfg.dep_years, equity_rate=cfg.equity_rate)
            annual["Imposto (IRC)"] = [0.0] + list(-fin["tax"])
            annual["Juros"] = [0.0] + list(-fin["interest"])
            annual["Amortização da dívida"] = [fin["debt"]] + list(-fin["principal"])
            annual["DSCR"] = [None] + [None if np.isnan(x) else x for x in fin["dscr"]]
            annual["Cashflow do acionista"] = fin["equity_cf"]
        disc_f = 1 / (1 + cfg.discount_rate) ** np.arange(1, cfg.years + 1)
        e1 = annual_energy(d1)
        flows = energy_flows(d1)
        emis = _emissions(cfg, e1, annual_energy(base.df))
        # energia descarregada (direta + ativações a subir) ao longo da vida, aproximada pelo 1.º ano
        # com a perda de capacidade linear
        fade = np.array(soh_path)
        dis1 = float((d1.dis + d1.rup * mkt.afrr_up_act_rate * mkt.afrr_acceptance
                      + d1.mup * mkt.mfrr_up_act_rate).sum() * 0.25 / 1000)
        pv1_mwh = e1["PV usado (MWh)"]
        pv_fade = (1 - cfg.pv_degradation_yr) ** np.arange(cfg.years)
        pv_opex_disc = float((opex_y * disc_f).sum())
        pv_opex_disc += float((repl * disc_f).sum())
        lcos = (capex + pv_opex_disc) / float((dis1 * fade * disc_f).sum()) if (v.bess_kwh and not v.pv_kwp and dis1) else None
        lcoe = (capex + pv_opex_disc) / float((pv1_mwh * pv_fade * disc_f).sum()) if (v.pv_kwp and pv1_mwh) else None
        metrics = {
            "Variante": v.name, "PV (kWp)": v.pv_kwp, "BESS (kWh)": v.bess_kwh, "BESS (kW)": v.bess_kw,
            "Capex (EUR)": capex, "Opex (EUR/ano)": opex, "VAL (EUR)": ic["npv"], "TIR": ic["irr"],
            "Payback (anos)": ic["payback_years"], "Ganho 1.º ano face à base (EUR)": net_vs_base[0],
            "Autoconsumo PV (%)": 100 * (e1["PV usado (MWh)"] - e1["Exportação (MWh)"]) / max(e1["PV disponível (MWh)"], 1e-9)
            if v.pv_kwp and e1["Consumo (MWh)"] > 0 else None,
            "Importação 1.º ano (MWh)": e1["Importação (MWh)"],
            "EBITDA 1.º ano (EUR)": float(annual.loc[cfg.start_year, "EBITDA"]),
            "Ganho 1.º ano por MW de bateria (EUR/MW)": net_vs_base[0] / (v.bess_kw / 1000) if v.bess_kw else None,
            "Ciclos por dia (1.º ano)": dis1 * 1000 / v.bess_kwh / 365 if v.bess_kwh else None,
            "LCOS (EUR/MWh descarregado)": lcos,
            "Estado de saúde no fim (%)": 100 * soh_path[-1] if v.bess_kwh else None,
            "Augmentation e substituições (EUR)": float(repl.sum()),
            "Custo nivelado do PV e bateria (EUR/MWh PV)": lcoe,
            "Emissões evitadas 1.º ano (t CO2)": float(emis.iloc[0, -1]),
        }
        if fin:
            metrics.update({
                "TIR do projeto após impostos": fin["project_irr_after_tax"],
                "VAL do projeto após impostos (EUR)": fin["project_npv_after_tax"],
                "Dívida (EUR)": fin["debt"], "TIR do acionista": fin["equity_irr"],
                "VAL do acionista (EUR)": fin["equity_npv"],
                "DSCR mínimo": fin["min_dscr"], "DSCR médio": fin["avg_dscr"],
            })
        delta = ys - base_y
        parts = dict(delta=delta, capex=capex, opex_y=np.asarray(opex_y, dtype=float), repl=repl,
                     residual=residual, discount_rate=cfg.discount_rate, start_year=cfg.start_year)
        results.append(VariantResult(v, metrics, ys, ic["cashflows"], e1, d1, annual, parts,
                                     capex_parts=capex_parts, flows_y1=flows, emissions=emis))
    return ProjectResult(cfg, base_st, annual_energy(base.df), results, audit=_audit(cfg, idx, mkt, results),
                         rates=rates_table(cfg, mkt, site, tar))


def energy_flows(df: pd.DataFrame) -> dict:
    """Fluxos de energia entre ativos no ano (MWh), repartidos em cada intervalo de 15 min.

    O PV abastece primeiro o consumo, depois a bateria e o resto vai para a rede; a bateria descarrega
    primeiro para o consumo e o resto vai para a rede; a rede cobre o consumo e a carga em falta."""
    mwh = 0.25 / 1000
    pv, load, ch, dis = (df[c].values.astype(float) for c in ("pv", "load", "ch", "dis"))
    pl = np.minimum(pv, load)
    pb = _pv_to_bess(df, pv, pl, ch)
    pg = pv - pl - pb
    bl = np.minimum(dis, load - pl)
    bg = dis - bl
    gl = np.maximum(load - pl - bl, 0.0)
    gb = ch - pb
    return {k: float(v.sum() * mwh) for k, v in {
        "PV → consumo": pl, "PV → bateria": pb, "PV → rede": pg, "Bateria → consumo": bl,
        "Bateria → rede": bg, "Rede → consumo": gl, "Rede → bateria": gb}.items()}


BESS_MARKETS = ["Mercado diário", "Mercado intradiário", "aFRR", "mFRR", "Consumo do local", "Carga com PV",
                "Sem programação"]
BESS_GROUPS = {"Mercado diário": "Mercados de energia", "Mercado intradiário": "Mercados de energia",
               "aFRR": "Serviços de sistema", "mFRR": "Serviços de sistema",
               "Consumo do local": "Consumo do local", "Carga com PV": "Carga com PV"}


def _pv_to_bess(df, pv, pl, ch):
    """PV que carrega a bateria: o do despacho quando a afetação do PV é imposta; senão o PV que sobra
    do consumo carrega primeiro a bateria."""
    if "pvb" in df and float(df["pvb"].sum()) > 0:
        return np.minimum(df["pvb"].values.astype(float), np.minimum(pv - pl, ch))
    return np.minimum(pv - pl, ch)


def bess_market_alloc(df: pd.DataFrame, cfg: ProjectConfig, bess_kw: float) -> pd.DataFrame:
    """Potência da bateria (kW) atribuída a cada mercado em cada quarto de hora do 1.º ano.

    A energia programada (carga + descarga) conta primeiro: a descarga para o consumo é "Consumo do
    local", a carga a partir do PV é "Carga com PV" e as compras/vendas à rede são do mercado diário ou
    do intradiário, conforme o preço que o despacho usou (intradiário quando é melhor que o diário).
    A potência que sobra pode estar reservada para serviços de sistema: conta a banda oferecida
    (aFRR e mFRR, no sentido com mais reserva), que fica bloqueada mesmo nas horas em que a oferta aFRR
    não é aceite. O resto é potência sem programação."""
    P = bess_kw * cfg.bess_availability
    ch, dis, load, pv = (df[c].values.astype(float) for c in ("ch", "dis", "load", "pv"))
    pl = np.minimum(pv, load)
    pb = _pv_to_bess(df, pv, pl, ch)                # carga com PV
    gb = ch - pb                                    # carga com energia da rede
    bl = np.minimum(dis, np.maximum(load - pl, 0))  # descarga para o consumo
    bg = dis - bl                                   # descarga para a rede
    da = df["da_price"].values.astype(float)
    sell_id = df["sell"].values > da + 1e-9
    buy_id = df["buy"].values < da - 1e-9
    md = np.where(sell_id, 0, bg) + np.where(buy_id, 0, gb)
    mi = np.where(sell_id, bg, 0) + np.where(buy_id, gb, 0)
    en = ch + dis
    scale = np.where(en > P, P / np.maximum(en, 1e-9), 1.0)   # carga e descarga em simultâneo (raro)
    a_up, a_dn = df["rup"].values.astype(float), df["rdn"].values.astype(float)   # banda oferecida (bloqueia a potência)
    m_up, m_dn = df["mup"].values.astype(float), df["mdn"].values.astype(float)
    tot = np.maximum(a_up + m_up, a_dn + m_dn)
    res = np.minimum(tot, np.maximum(P - en, 0.0))
    a_w, m_w = np.maximum(a_up, a_dn), np.maximum(m_up, m_dn)
    a_sh = np.where(a_w + m_w > 0, a_w / np.maximum(a_w + m_w, 1e-9), 0.0)
    out = pd.DataFrame({"Mercado diário": md * scale, "Mercado intradiário": mi * scale,
                        "aFRR": res * a_sh, "mFRR": res * (1 - a_sh),
                        "Consumo do local": bl * scale, "Carga com PV": pb * scale}, index=df.index)
    out["Sem programação"] = np.maximum(P - out.sum(axis=1).values, 0.0)
    return out


def bess_market_split(df: pd.DataFrame, cfg: ProjectConfig, bess_kw: float) -> pd.DataFrame | None:
    """Repartição da programação da bateria por mercado no 1.º ano.

    Colunas: MW·h atribuídos, % do tempo x potência disponível, % da potência programada (sem a parte
    sem programação) e energia descarregada e carregada (MWh), incluindo as ativações de reserva."""
    if not bess_kw or df is None or "ch" not in df:
        return None
    al = bess_market_alloc(df, cfg, bess_kw)
    mwh = al.sum() * DT_H / 1000
    tot = float(mwh.sum())
    prog = float(mwh.drop("Sem programação").sum())
    if tot <= 0:
        return None
    ch, dis, load, pv = (df[c].values.astype(float) for c in ("ch", "dis", "load", "pv"))
    pl = np.minimum(pv, load)
    pb = _pv_to_bess(df, pv, pl, ch)
    bl = np.minimum(dis, np.maximum(load - pl, 0))
    da = df["da_price"].values.astype(float)
    sell_id = df["sell"].values > da + 1e-9
    buy_id = df["buy"].values < da - 1e-9
    bg, gb = dis - bl, ch - pb
    k = DT_H / 1000
    acc = cfg.afrr_acceptance
    mu = float(df["mfrr_a_up"].iloc[0]) if "mfrr_a_up" in df else cfg.mfrr_up_act_rate
    mdn = float(df["mfrr_a_dn"].iloc[0]) if "mfrr_a_dn" in df else cfg.mfrr_dn_act_rate
    dis_e = {"Mercado diário": bg[~sell_id].sum() * k, "Mercado intradiário": bg[sell_id].sum() * k,
             "aFRR": df["rup"].sum() * acc * cfg.afrr_act_rate * k, "mFRR": df["mup"].sum() * mu * k,
             "Consumo do local": bl.sum() * k, "Carga com PV": 0.0, "Sem programação": 0.0}
    ch_e = {"Mercado diário": gb[~buy_id].sum() * k, "Mercado intradiário": gb[buy_id].sum() * k,
            "aFRR": df["rdn"].sum() * acc * cfg.afrr_act_rate * k, "mFRR": df["mdn"].sum() * mdn * k,
            "Consumo do local": 0.0, "Carga com PV": pb.sum() * k, "Sem programação": 0.0}
    out = pd.DataFrame({
        "MW·h no 1.º ano": mwh,
        "% do tempo x potência": 100 * mwh / tot,
        "% da programação": [100 * mwh[i] / prog if prog > 0 and i != "Sem programação" else None for i in mwh.index],
        "Energia descarregada (MWh)": pd.Series(dis_e),
        "Energia carregada (MWh)": pd.Series(ch_e),
    }).loc[BESS_MARKETS]
    keep = (out["MW·h no 1.º ano"] > 1e-3) | (out["Energia descarregada (MWh)"] > 1e-3) | (out["Energia carregada (MWh)"] > 1e-3)
    keep["Sem programação"] = True
    return out[keep]


def pv_split(df: pd.DataFrame, cfg: ProjectConfig) -> pd.DataFrame | None:
    """Destino da produção PV no 1.º ano (MWh e % da produção disponível)."""
    if df is None or "pv_avail" not in df or float(df["pv_avail"].sum()) <= 0:
        return None
    k = DT_H / 1000
    pv, load, ch, avail = (df[c].values.astype(float) for c in ("pv", "load", "ch", "pv_avail"))
    pl = np.minimum(pv, load)
    pb = _pv_to_bess(df, pv, pl, ch)
    pg = np.maximum(pv - pl - pb, 0.0)
    ppa = df["xpv"].values.astype(float) if "xpv" in df else np.zeros_like(pv)
    ppa = np.minimum(ppa, pg)
    d = {"Consumo do local": pl.sum() * k, "Carga da bateria": pb.sum() * k,
         "Rede - preço fixo (PPA)": ppa.sum() * k, "Rede - mercado": (pg - ppa).sum() * k,
         "Cortado (curtailment)": np.maximum(avail - pv, 0).sum() * k}
    out = pd.DataFrame({"MWh no 1.º ano": pd.Series(d)})
    out["% da produção PV"] = 100 * out["MWh no 1.º ano"] / max(float(avail.sum() * k), 1e-9)
    return out[out["MWh no 1.º ano"] > 1e-3]


def curtail_info(df: pd.DataFrame) -> dict | None:
    """Corte de PV no 1.º ano: horas com corte e parte cortada em horas de preço de venda negativo."""
    if df is None or "pv_avail" not in df:
        return None
    cut = np.maximum(df["pv_avail"].values.astype(float) - df["pv"].values.astype(float), 0.0)
    m = cut > 1e-3
    if not m.any():
        return None
    price = (df["pv_lost_price"] if "pv_lost_price" in df else df["sell"]).values.astype(float)
    neg = m & (price < 0)
    return {"mwh": float(cut.sum() * DT_H / 1000), "hours": float(m.sum() * DT_H),
            "neg_share": float(cut[neg].sum() / cut.sum()), "neg_hours": float(neg.sum() * DT_H)}


CURTAIL_NEG = ("O PV é cortado em {h} horas do 1.º ano ({mwh} MWh), todas com preço de venda negativo no mercado "
               "diário (já descontada a comissão de venda). Injetar nessas horas custaria dinheiro, por isso o otimizador "
               "corta a injeção. Nas restantes horas o excedente é vendido no mercado (linha \"Rede - mercado\") ou "
               "carrega a bateria.")
CURTAIL_MIX = ("O PV é cortado em {h} horas do 1.º ano ({mwh} MWh); {p} dessa energia é cortada em horas com preço de "
               "venda negativo. O resto deve-se ao limite de injeção na rede ou à reserva a descer do PV.")


def curtail_caption(df: pd.DataFrame, tr=lambda x: x) -> str | None:
    """Explicação do corte de PV para a aplicação e o relatório (tr = função de tradução)."""
    ci = curtail_info(df)
    if ci is None:
        return None
    h, mwh = f"{ci['hours']:,.0f}".replace(",", " "), f"{ci['mwh']:,.0f}".replace(",", " ")
    if ci["neg_share"] >= 0.99:
        return tr(CURTAIL_NEG).format(h=h, mwh=mwh)
    return tr(CURTAIL_MIX).format(h=h, mwh=mwh, p=f"{ci['neg_share'] * 100:.0f}%")


def pv_ss_split(df: pd.DataFrame, cfg: ProjectConfig) -> pd.DataFrame | None:
    """Participação do PV em serviços de sistema no 1.º ano: potência PV (MW·h) oferecida como banda a
    descer em aFRR e mFRR, só nos mercados de energia (ou PPA) e cortada, em % da produção disponível."""
    if df is None or "prd" not in df or float(df["pv_avail"].sum()) <= 0:
        return None
    k = DT_H / 1000
    avail = float(df["pv_avail"].sum() * k)
    pv = float(df["pv"].sum() * k)
    a, m = float(df["prd"].sum() * k), float(df["pmd"].sum() * k)
    acc = cfg.afrr_acceptance
    rows = {"aFRR a descer": (a, a * acc * cfg.afrr_act_rate),
            "mFRR a descer": (m, m * cfg.mfrr_dn_act_rate),
            "Só mercados de energia / PPA": (max(pv - a - m, 0.0), 0.0),
            "Cortado (curtailment)": (max(avail - pv, 0.0), 0.0)}
    out = pd.DataFrame(rows, index=["MW·h no 1.º ano", "Energia ativada a descer (MWh)"]).T
    out.insert(1, "% da produção PV", 100 * out["MW·h no 1.º ano"] / max(avail, 1e-9))
    return out[(out["MW·h no 1.º ano"] > 1e-3) | (out.index == "Só mercados de energia / PPA")]


def bess_market_groups(split: pd.DataFrame) -> pd.DataFrame:
    """Resumo por grupo: serviços de sistema, mercados de energia, consumo do local e carga com PV."""
    g = split.drop("Sem programação", errors="ignore")
    g = g.groupby(g.index.map(BESS_GROUPS), sort=False)[["MW·h no 1.º ano", "% do tempo x potência", "% da programação"]].sum()
    order = [x for x in ("Serviços de sistema", "Mercados de energia", "Consumo do local", "Carga com PV") if x in g.index]
    return g.loc[order]


def _emissions(cfg: ProjectConfig, e1: dict, eb: dict) -> pd.DataFrame:
    """Emissões evitadas face à base: menos energia comprada à rede e mais energia renovável injetada.

    Usa um fator médio de emissões da rede (g CO2/kWh = t CO2/MWh x 1000). As perdas da bateria
    contam como emissões (a energia perdida teve de ser produzida). Anos seguintes com a degradação do PV."""
    f = cfg.emission_factor_g_kwh / 1000.0
    net1 = (eb["Importação (MWh)"] - e1["Importação (MWh)"]) + (e1["Exportação (MWh)"] - eb["Exportação (MWh)"])
    fade = (1 - cfg.pv_degradation_yr) ** np.arange(cfg.years)
    net = net1 * fade
    return pd.DataFrame({"Energia da rede evitada (MWh)": net, "Emissões evitadas (t CO2)": net * f},
                        index=[cfg.start_year + i for i in range(cfg.years)])


def rates_table(cfg: ProjectConfig, mkt, site, tar) -> pd.DataFrame:
    """Preços médios e custos aplicados em cada ano do projeto (já com escalada, ajustes e comissões)."""
    def avg(a):
        if a is None:
            return None
        a = np.asarray(a, dtype=float)
        return float(np.nanmean(a)) if np.isfinite(a).any() else None
    yrs = np.arange(cfg.years)
    esc = (1 + cfg.price_escalation_yr) ** yrs
    rows = []

    anc = ancillary_factor(cfg)

    def add(item, unit, v0, path=None):
        if v0 is None and path is None:
            return
        vals = path if path is not None else v0 * esc * (anc if item.startswith(ANCILLARY_PREFIXES) else 1.0)
        rows.append({"Item": item, "Unidade": unit, **{cfg.start_year + i: float(x) for i, x in enumerate(vals)}})
    add("Mercado diário - preço médio", "EUR/MWh", avg(mkt.day_ahead))
    if mkt.intraday is not None:
        add("Mercado intradiário - preço médio", "EUR/MWh", avg(mkt.intraday))
    if cfg.ppa_price_eur_mwh is not None:
        add("Venda PV a preço fixo (PPA)", "EUR/MWh", None, cfg.ppa_price_eur_mwh + cfg.ppa_escalation_eur_mwh_yr * yrs)
    adder = np.broadcast_to(np.asarray(site.import_adder_eur_mwh, dtype=float), (len(mkt.day_ahead),))
    if np.any(adder):
        add("Tarifas e custos na compra - média", "EUR/MWh", avg(adder))
    if cfg.export_fee_eur_mwh:
        add("Comissão na venda", "EUR/MWh", None, np.full(cfg.years, cfg.export_fee_eur_mwh))
    if mkt.enable_afrr and mkt.afrr_up_cap is not None:
        add("aFRR subir - capacidade", "EUR/MW/h", avg(mkt.afrr_up_cap))
        add("aFRR descer - capacidade", "EUR/MW/h", avg(mkt.afrr_dn_cap))
        add("aFRR subir - ativação", "EUR/MWh", avg(mkt.afrr_up_act_price))
        add("aFRR descer - ativação (pago pelo agente)", "EUR/MWh", avg(mkt.afrr_dn_act_price))
    if mkt.enable_mfrr and mkt.mfrr_up_act_price is not None:
        add("mFRR subir - capacidade", "EUR/MW/h", mkt.mfrr_up_cap)
        add("mFRR descer - capacidade", "EUR/MW/h", mkt.mfrr_dn_cap)
        add("mFRR subir - ativação", "EUR/MWh", avg(mkt.mfrr_up_act_price))
        add("mFRR descer - ativação (pago pelo agente)", "EUR/MWh", avg(mkt.mfrr_dn_act_price))
    if cfg.om_eur_yr:
        om = cfg.om_eur_yr * (1 + cfg.om_escalation_yr) ** yrs
        add("O&M fixo", "EUR/ano", None, om)
        add("O&M fixo", "EUR/dia", None, om / 365)
    if cfg.insurance_eur_yr:
        ins = np.maximum(cfg.insurance_eur_yr * (1 + cfg.insurance_change_yr * yrs), 0.0)
        add("Seguro", "EUR/ano", None, ins)
        add("Seguro", "EUR/dia", None, ins / 365)
    if cfg.pv_opex_eur_kwp_yr:
        add("Opex PV", "EUR/kWp/ano", None, np.full(cfg.years, cfg.pv_opex_eur_kwp_yr))
    if cfg.bess_opex_eur_kwh_yr:
        add("Opex bateria", "EUR/kWh/ano", None, np.full(cfg.years, cfg.bess_opex_eur_kwh_yr))
    return pd.DataFrame(rows)


def compare(a: "VariantResult | None", b: "VariantResult | None", discount_rate: float) -> dict:
    """Cashflow relativo de A face a B (None = cenário base sem ativos, cujo cashflow é zero por definição)."""
    from .finance import irr
    ca = a.cashflows if a is not None else None
    cb = b.cashflows if b is not None else None
    ref = ca if ca is not None else cb
    ca = ca if ca is not None else ref * 0
    cb = cb if cb is not None else ref * 0
    cb = cb.reindex(ca.index).fillna(0.0)
    d = ca - cb
    disc = d / (1 + discount_rate) ** np.arange(len(d))
    tbl = pd.DataFrame({"Cashflow A": ca, "Cashflow B": cb, "Diferença (A - B)": d,
                        "Diferença acumulada": d.cumsum(), "Diferença descontada acumulada": disc.cumsum()})
    return {"table": tbl, "npv": float(disc.sum()), "irr": irr(d.values)}


def _pv_source(cfg: ProjectConfig) -> str:
    if cfg.pv_kw_profile is None:
        return f"PVGIS, {cfg.pv_mounting}, perdas {cfg.pv_loss_pct:g}%"
    ref = pv_reference_kwp(cfg)
    mwh = float(np.nansum(cfg.pv_kw_profile)) * DT_H / 1000 * (35040 / max(len(cfg.pv_kw_profile), 1))
    return (f"Ficheiro carregado: {mwh:,.1f} MWh/ano para {ref:,.1f} kWp "
            f"({mwh * 1000 / ref if ref else 0:,.0f} kWh/kWp), escalado pelo kWp de cada variante")


def _audit(cfg, idx, mkt, results) -> dict:
    """Informação para rastrear e validar a execução: versão, dados usados e verificações automáticas."""
    import hashlib

    def h(a):
        return hashlib.sha256(np.ascontiguousarray(np.nan_to_num(np.asarray(a, dtype=float))).tobytes()).hexdigest()[:16] \
            if a is not None else "-"
    out = {
        "Versão do motor": ENGINE_VERSION,
        "Data da execução": dt.datetime.now().isoformat(timespec="seconds"),
        "Período de preços": f"{cfg.prices_start} a {cfg.prices_end} ({len(idx)} intervalos de 15 min)",
        "Hash preços mercado diário": h(mkt.day_ahead),
        "Hash preços intradiário": h(mkt.intraday),
        "Hash preços aFRR capacidade subir": h(mkt.afrr_up_cap),
        "Hash preços mFRR ativação subir": h(mkt.mfrr_up_act_price),
        "Produção PV": _pv_source(cfg),
        "Tarifas de acesso": f"ERSE TAR 2026, nível {cfg.voltage_level}" if cfg.voltage_level else "sem tarifas",
        "Previsão": "perfeita (limite superior económico), "
                    + ("dia a dia" if cfg.horizon_days == 1 else f"janelas de {cfg.horizon_days} dias"),
    }
    from .data import entsoe as _entsoe
    if _entsoe.LAST_NOTES:
        out["Aviso dados"] = " ".join(dict.fromkeys(_entsoe.LAST_NOTES))
    for r in results:
        d = r.dispatch_y1
        bal = (d.pv + d.imp + d.dis - d.exp - d.xpv - d.ch - d.load).abs().max()
        out[f"Balanço de energia, maior erro (kW): {r.variant.name}"] = round(float(bal), 6)
        out[f"Limites respeitados: {r.variant.name}"] = bool(
            (d.imp <= cfg.import_limit_kw + 1e-6).all() and ((d.exp + d.xpv) <= cfg.export_limit_kw + 1e-6).all()
            and (d.pv <= d.pv_avail + 1e-6).all())
    return out


def to_excel(res: ProjectResult, path_or_buffer) -> None:
    cfg = asdict(res.config)
    cfg.pop("load_kw", None)
    cfg.pop("pv_kw_profile", None)
    cfg["variants"] = ", ".join(v.name for v in res.config.variants)
    with pd.ExcelWriter(path_or_buffer) as xw:
        pd.Series(cfg, name="Valor").to_frame().to_excel(xw, sheet_name="Pressupostos")
        pd.DataFrame([r.metrics for r in res.variants]).to_excel(xw, sheet_name="Resumo", index=False)
        rows = []
        for r in res.variants:
            for y, s in r.yearly_streams.iterrows():
                for k, val in s.items():
                    rows.append({"Variante": r.variant.name, "Ano": y, "Fonte de valor": k, "EUR": val})
        for k, val in res.baseline_streams.items():
            rows.append({"Variante": "Base (sem ativos)", "Ano": res.config.start_year, "Fonte de valor": k, "EUR": val})
        pd.DataFrame(rows).to_excel(xw, sheet_name="Cashflows por fonte", index=False)
        pd.DataFrame({r.variant.name: r.cashflows for r in res.variants}).to_excel(xw, sheet_name="Cashflows projeto")
        for r in res.variants:
            if r.annual is not None:
                r.annual.to_excel(xw, sheet_name=f"Anual {r.variant.name}"[:31])
        if res.audit:
            pd.Series(res.audit, name="Valor").to_frame().to_excel(xw, sheet_name="Auditoria")
        if res.rates is not None and len(res.rates):
            res.rates.to_excel(xw, sheet_name="Preços por ano", index=False)
        fl = {r.variant.name: r.flows_y1 for r in res.variants if r.flows_y1}
        if fl:
            pd.DataFrame(fl).to_excel(xw, sheet_name="Fluxos de energia 1.º ano")
        em = {r.variant.name: r.emissions["Emissões evitadas (t CO2)"] for r in res.variants if r.emissions is not None}
        if em:
            pd.DataFrame(em).to_excel(xw, sheet_name="Emissões evitadas")
        pd.DataFrame({"Base": res.baseline_energy, **{r.variant.name: r.energy_y1 for r in res.variants}}).to_excel(
            xw, sheet_name="Energia 1.º ano")
        for r in res.variants:
            d = r.dispatch_y1.copy()
            d.index = d.index.tz_localize(None)
            d.to_excel(xw, sheet_name=f"Despacho {r.variant.name}"[:31])
