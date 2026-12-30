"""GridForce: interface web (Streamlit).

Correr localmente:  streamlit run app.py
"""
from __future__ import annotations

import datetime as dt
import io
import json

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import importlib

import sys as _sys

# Recarregar o motor a cada execução: depois de uma atualização no GitHub o Streamlit Cloud
# pode manter a versão antiga dos módulos em memória. A ordem conta: primeiro os módulos de que
# os outros dependem (dados, tarifas), depois os que os importam.
for _name in ["gridforce.data.pvgis", "gridforce.data.omie", "gridforce.data.entsoe", "gridforce.data.load",
              "gridforce.tariffs", "gridforce.i18n", "gridforce.version", "gridforce.finance", "gridforce.dispatch",
              "gridforce.project", "gridforce.presets", "gridforce.sensitivity", "gridforce.spread", "gridforce.library", "gridforce.report"]:
    if _name in _sys.modules:
        importlib.reload(_sys.modules[_name])
    else:
        importlib.import_module(_name)
from gridforce.project import ProjectConfig, Variant, run_project, to_excel
from gridforce.report import to_docx
from gridforce.data.pvgis import MOUNTING_DEFAULT, MOUNTINGS
from gridforce.data.load import PV_UNIT_DEFAULT, PV_UNITS, load_template_xlsx, normalize_load, parse_load_file, parse_pv_file
from gridforce.presets import PV_SOURCES, CAPEX_MODES, capex_mode, config_from_dict, portfolio_excel, portfolio_table, scenario_comparison
from gridforce.project import compare as compare_variants
from gridforce.project import bess_market_alloc, bess_market_groups, bess_market_split, pv_split, pv_ss_split
from gridforce.project import curtail_caption
from gridforce.report import MARKET_COLORS
from gridforce import sensitivity as sens
from gridforce import spread as spr
from gridforce.data.omie import day_ahead_prices
from gridforce.project import CACHE
from gridforce import library as lib
from gridforce.version import VERSION, DATE as VERSION_DATE
from gridforce.i18n import EN, T, TA, TD, TF, TP, set_lang, translate_xlsx

st.set_page_config(page_title="GridForce", page_icon="⚡", layout="wide")

# Identidade visual Enforce (Manual de Normas Gráficas, 02/07/2026):
# verde principal #AEC000, verde médio #5C8831, verde escuro #2B4D22, preto #000000
BRAND = {"primary": "#AEC000", "accent": "#5C8831", "dark": "#2B4D22", "bg": "#0B0F0A", "panel": "#151C13",
         "text": "#EEF2EA", "grid": "#25311F"}
SERIES = ["#AEC000", "#5C8831", "#E3EC8A", "#9AA79A", "#F2C14E", "#4FB3A5", "#D9DED5", "#E07A5F"]
px.defaults.template = "plotly_dark"
px.defaults.color_discrete_sequence = SERIES

st.markdown(f"""
<style>
  .stApp {{ background: radial-gradient(1100px 520px at 0% -10%, {BRAND['dark']} 0%, {BRAND['bg']} 58%); }}
  h1 {{ color: {BRAND['text']}; font-weight: 900; letter-spacing: .3px; }}
  h1 span.gf {{ color: {BRAND['primary']}; }}
  [data-testid="stMetric"] {{ background: {BRAND['panel']}; border: 1px solid {BRAND['dark']};
        border-left: 4px solid {BRAND['primary']}; border-radius: 10px; padding: 14px 18px; }}
  [data-testid="stMetricValue"] {{ color: {BRAND['primary']}; }}
  .stTabs [aria-selected="true"] {{ color: {BRAND['primary']} !important; }}
  .stButton > button[kind="primary"], .stDownloadButton > button {{ background: {BRAND['primary']}; border: 0; color: #000; font-weight: 700; }}
  .stButton > button[kind="primary"]:hover {{ background: {BRAND['accent']}; color: #fff; }}
</style>
""", unsafe_allow_html=True)


# Uma cor diferente para cada fonte de valor (famílias: mercado verde, PPA amarelo, aFRR azuis, mFRR roxos, tarifas cinzentos)
STREAM_COLORS = {
    "Mercado diário - venda (export)": "#5C8831", "Mercado diário - compra (import)": "#2B4D22",
    "Mercado intradiário - venda (export)": "#AEC000", "Mercado intradiário - compra (import)": "#E3EC8A",
    "Venda PV a preço fixo (PPA)": "#F2C14E",
    "aFRR subir - capacidade": "#2E86AB", "aFRR descer - capacidade": "#7FC8F8",
    "aFRR subir - ativação": "#1B4F72", "aFRR descer - ativação": "#A9D6E5",
    "mFRR subir - capacidade": "#5B3E99", "mFRR descer - capacidade": "#B08FE0",
    "mFRR subir - ativação": "#8E6CCF", "mFRR descer - ativação": "#D4B8F0",
    "aFRR descer (PV) - capacidade": "#4FB3A5", "aFRR descer (PV) - ativação": "#B5E3DC",
    "mFRR descer (PV) - capacidade": "#C77DBA", "mFRR descer (PV) - ativação": "#EBC6E4",
    "PV não vendido (ativação a descer)": "#E8A87C",
    "Tarifas de acesso - energia e potência em ponta": "#9AA79A", "Tarifas de acesso - potência contratada": "#E07A5F",
}


def _legend_below(fig, height=420, width_guess=560, top=30):
    """Legenda por baixo do gráfico, com espaço reservado conforme o número de entradas.

    Nunca se sobrepõe às barras ou linhas: a área do gráfico mantém a altura pedida e a figura
    cresce o necessário para caber a legenda (estimada para uma coluna estreita, como no telemóvel).
    """
    names = list(dict.fromkeys(t.name for t in fig.data if t.name and t.showlegend is not False))
    if not names:
        return fig
    col_w = 44 + 7 * max(len(str(n)) for n in names)
    cols = max(1, int(width_guess // col_w))
    rows = -(-len(names) // cols)
    axis_h = 66 if fig.layout.xaxis.title.text else 56
    bottom = axis_h + rows * 21 + 12
    plot_h = height - top
    fig.update_layout(height=height + bottom, margin=dict(t=top, b=bottom),
                      legend=dict(orientation="h", yref="paper", y=-axis_h / plot_h, yanchor="top",
                                  x=0, xanchor="left", title=dict(text="")))
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    return fig


def _style(fig):
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", colorway=SERIES,
                      font=dict(color=BRAND["text"]))
    fig.update_xaxes(gridcolor=BRAND["grid"])
    fig.update_yaxes(gridcolor=BRAND["grid"])
    return fig

from pathlib import Path

_LANGS = {"pt": "Português", "en": "English"}
_lang0 = st.query_params.get("lang", "pt")
_c_logo, _c_lang = st.columns([5, 1])
with _c_lang:
    _lang = st.radio("Língua / Language", list(_LANGS), index=list(_LANGS).index(_lang0) if _lang0 in _LANGS else 0,
                     format_func=_LANGS.get, horizontal=True, label_visibility="collapsed", key="lang")
set_lang(_lang)
if st.query_params.get("lang") != _lang:
    st.query_params["lang"] = _lang
_logo = Path(__file__).parent / "assets" / "enforce_logo.png"
if _logo.exists():
    with _c_logo:
        st.image(str(_logo), width=220)
def _secret(name, default=None):
    import os
    v = os.environ.get(name)
    if v:
        return v
    try:
        return st.secrets.get(name, default)
    except Exception:  # noqa: BLE001
        return default


QA = str(_secret("GRIDFORCE_ENV", "producao")).lower().startswith(("q", "test"))

# Palavra-passe opcional (usada no ambiente de Qualidade, se a app for pública)
_pw = _secret("APP_PASSWORD")
if _pw and not st.session_state.get("auth_ok"):
    _typed = st.text_input(T("Palavra-passe"), type="password")
    if _typed == _pw:
        st.session_state["auth_ok"] = True
        st.rerun()
    if _typed:
        st.error(T("Palavra-passe errada."))
    st.stop()

st.markdown('<h1>Grid<span class="gf">Force</span></h1>', unsafe_allow_html=True)
if QA:
    st.warning(T("AMBIENTE DE QUALIDADE (testes). Os resultados e projetos daqui não são os de Produção."), icon="🧪")
st.caption(T("Dimensionamento e simulação de PV e baterias em Portugal: autoconsumo, mercados diário e intradiário OMIE e serviços de sistema (aFRR, mFRR)."))

with st.expander("📘 " + T("Guia rápido"), expanded=False):
    from gridforce.report import guide_docx, guide_markdown
    _gmd = guide_markdown()
    st.markdown(_gmd)
    _gb = io.BytesIO()
    guide_docx(_gb, _gmd)
    st.download_button(T("Descarregar guia (Word)"), _gb.getvalue(), file_name=T("GridForce_guia_rapido") + ".docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")

DEFAULT_VARIANTS = pd.DataFrame([
    {"Variante": "PV 700 kW + 2 MWh", "PV (kWp)": 700, "BESS (kWh)": 2000, "BESS (kW)": 1000, "Capex total (EUR)": None},
    {"Variante": "PV 1 MW + 2 MWh", "PV (kWp)": 1000, "BESS (kWh)": 2000, "BESS (kW)": 1000, "Capex total (EUR)": None},
    {"Variante": "PV 2 MW + 2 MWh", "PV (kWp)": 2000, "BESS (kWh)": 2000, "BESS (kW)": 1000, "Capex total (EUR)": None},
    {"Variante": "Só PV 1 MW", "PV (kWp)": 1000, "BESS (kWh)": 0, "BESS (kW)": 0, "Capex total (EUR)": None},
]).astype({"Capex total (EUR)": float})

@st.cache_data(show_spinner=False)
def _load_template(step_min: int, lang: str) -> bytes:
    """Modelo Excel do diagrama de carga (horário ou de 15 min), na língua escolhida."""
    per = T("hora") if step_min == 60 else T("quarto de hora")
    n = 8760 if step_min == 60 else 35040
    lab = {
        "sheet": "Consumption" if lang == "en" else "Consumo", "sheet_help": T("Instruções"), "date": T("Data"), "hour": T("Intervalo"),
        "value": T("Potência média (kW)"),
        "dv_error": T("Escreva um número igual ou superior a 0 (potência média em kW)."),
        "total": T("Consumo anual resultante (MWh):"),
        "help_title": T("GridForce: modelo de diagrama de carga"),
        "help": [
            T("1. Na folha Consumo, preencha só a coluna amarela, uma linha por {per} ({n} linhas, de 1 de janeiro "
              "a 31 de dezembro). A data e o intervalo já estão escritos: não apague nem acrescente linhas.").format(
                per=per, n=f"{n:,}".replace(",", " ")),
            T("2. O valor é a potência média consumida no intervalo, em kW. Num ficheiro horário é igual aos kWh "
              "dessa hora. Num ficheiro de 15 min é igual aos kWh do quarto de hora x 4."),
            T("3. Pode colar os valores a partir de outro Excel (Colar especial > Valores). Vírgula ou ponto decimal "
              "são indiferentes. Não use valores negativos."),
            T("4. O ano do modelo é só indicativo: os valores são aplicados a todos os anos da simulação. A mudança "
              "de hora pode ser ignorada."),
            T("5. Grave como .xlsx e carregue o ficheiro no separador 1 da GridForce (Carregar diagrama de carga). "
              "A aplicação confirma o número de intervalos, o consumo anual e a ponta, e avisa se houver valores "
              "vazios ou negativos."),
        ],
    }
    return load_template_xlsx(lab, step_min)


@st.cache_data(show_spinner=False)
def _pv_template(step_min: int, lang: str) -> bytes:
    """Modelo Excel da produção PV (horário ou de 15 min), em kWh por intervalo."""
    per = T("hora") if step_min == 60 else T("quarto de hora")
    n = 8760 if step_min == 60 else 35040
    lab = {
        "sheet": "PV production" if lang == "en" else "Produção PV", "sheet_help": T("Instruções"), "date": T("Data"),
        "hour": T("Intervalo"), "value": T("Produção (kWh)"),
        "dv_error": T("Escreva um número igual ou superior a 0 (energia produzida no intervalo, em kWh)."),
        "total": T("Produção anual resultante (MWh):"),
        "help_title": T("GridForce: modelo de produção PV"),
        "help": [
            T("1. Na folha Produção PV, preencha só a coluna amarela com a energia AC produzida pelo sistema em cada "
              "{per} ({n} linhas, de 1 de janeiro a 31 de dezembro), tal como sai do PVsol, PVsyst ou outra "
              "ferramenta.").format(per=per, n=f"{n:,}".replace(",", " ")),
            T("2. Os valores são kWh por intervalo. Na GridForce pode escolher outra unidade (kW, W, Wh, MWh) ao "
              "carregar o ficheiro."),
            T("3. Indique na GridForce a potência de pico (kWp) do sistema simulado: a produção é escalada para o "
              "kWp de cada variante."),
            T("4. Também pode carregar diretamente o CSV exportado pela ferramenta: a GridForce usa a última coluna "
              "com números e, se a primeira coluna tiver datas, coloca os valores nas datas certas."),
        ],
    }
    return load_template_xlsx(lab, step_min)


LOAD_MODES = ["Perfil tipo de centro comercial", "Carregar diagrama de carga (CSV)",
              "Sem consumo (parque de produção e armazenamento)"]
LEVELS = ["MT", "BTE", "AT", "MAT", "Sem tarifas de acesso"]
SALES = ["Mercado diário OMIE", "Preço fixo (PPA)"]

# Campos que ficam vazios num projeto novo (são próprios de cada projeto); os restantes ficam com valores típicos
NEW_BLANK = {"Nome do projeto": "", "Latitude": None, "Longitude": None, "Consumo anual (MWh)": None,
             "Capex PV (EUR/kWp)": None, "Capex bateria (EUR/kWh)": None, "Preço fixo no 1.º ano (EUR/MWh)": None}


def _new_project():
    n = st.session_state.get("new_n", 0) + 1
    st.session_state["new_n"] = n
    st.session_state["lib_sel"] = []
    st.session_state["preset"], st.session_state["preset_id"] = {"_novo": True}, f"novo{n}"
    for k in ("result", "portfolio", "price_years", "mc_last", "rep_key", "rep_doc"):
        st.session_state.pop(k, None)


with st.expander(T("Biblioteca de projetos"), expanded=False):
    if lib.is_shared():
        st.caption(T("Projetos guardados e partilhados com a equipa. Não se perdem ao atualizar a página."))
    else:
        st.warning(T("A biblioteca partilhada ainda não está ligada: os projetos guardados aqui só duram até "
                   "a aplicação reiniciar."))
    loaded = {}
    try:
        lib_files = lib.list_projects()
    except Exception as e:  # noqa: BLE001
        lib_files = []
        st.error(T("Não foi possível ler a biblioteca: {e}").format(e=e))
    _d = lib.days_to_expiry()
    if _d is not None and _d <= 30:
        st.warning(T("A chave de acesso à biblioteca expira dentro de {d} dias. Crie uma nova no GitHub "
                     "(GridForce biblioteca, Regenerate token) e atualize-a nos Secrets do Streamlit.").format(d=_d))
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    with c1:
        sel = st.multiselect(T("Projetos da biblioteca a abrir"), lib_files, key="lib_sel",
                             format_func=lambda x: x[:-5].replace("_", " "))
    with c2:
        if lib_files and st.button(T("Selecionar todos"), width="stretch"):
            st.session_state["lib_sel"] = lib_files
            st.rerun()
    for fn in sel:
        try:
            d = lib.load_project(fn)
            loaded[d.get("Nome do projeto", fn[:-5])] = (d, f"lib_{fn}")
        except Exception as e:  # noqa: BLE001
            st.error(T("{fn}: não foi possível abrir ({e})").format(fn=fn, e=e))
    ups = st.file_uploader(T("Ou carregar ficheiros de projeto (.json) do computador"), type=["json"],
                           key=f"preset_files_{st.session_state.get('new_n', 0)}", accept_multiple_files=True)
    up_dicts = []
    for u in ups or []:
        try:
            d = json.loads(u.getvalue().decode("utf-8"))
            up_dicts.append(d)
            loaded[d.get("Nome do projeto", u.name)] = (d, getattr(u, "file_id", u.name))
        except Exception as e:  # noqa: BLE001
            st.error(T("{fn}: ficheiro inválido ({e})").format(fn=u.name, e=e))
    if up_dicts and st.button(T("Guardar {n} ficheiro(s) carregado(s) na biblioteca").format(n=len(up_dicts))):
        try:
            for d in up_dicts:
                lib.save_project(d)
            st.success(T("Guardado na biblioteca."))
            st.rerun()
        except Exception as e:  # noqa: BLE001
            st.error(T("Não foi possível guardar: {e}").format(e=e))
    if sel:
        with st.popover(T("Apagar da biblioteca")):
            st.write(T("Apaga os projetos selecionados acima. Não se pode desfazer."))
            if st.button(T("Apagar {n} projeto(s)").format(n=len(sel)), type="primary"):
                for fn in sel:
                    lib.delete_project(fn)
                st.session_state["lib_sel"] = []
                st.rerun()
    if loaded:
        pick = st.selectbox(T("Projeto a mostrar nos separadores"), list(loaded), key="preset_pick")
        st.session_state["preset"], st.session_state["preset_id"] = loaded[pick][0], f"{loaded[pick][1]}_{pick}"
        st.success(T("{n} projeto(s) carregado(s). Os separadores mostram: {p}.").format(n=len(loaded), p=pick))
        if len(loaded) > 1 and st.button(T("Correr os {n} projetos").format(n=len(loaded)), type="primary"):
            bar = st.progress(0.0, T("A preparar..."))
            out = []
            for i, (nm, (d, _)) in enumerate(loaded.items()):
                try:
                    out.append(run_project(config_from_dict(d), progress=lambda f, t, i=i, nm=nm: bar.progress(
                        (i + f) / len(loaded), f"{nm}: {TP(t)}")))
                except Exception as e:  # noqa: BLE001
                    st.error(T("{nm}: a simulação falhou ({e})").format(nm=nm, e=e))
            bar.progress(1.0, T("Concluído"))
            st.session_state["portfolio"] = out
            st.info(T("Resultados no separador 5."))
PRESET = st.session_state.get("preset", {})
PRESET_ID = st.session_state.get("preset_id", "base")


NEW = bool(PRESET.get("_novo"))


def P(key, default):
    if NEW and key in NEW_BLANK:
        return NEW_BLANK[key]
    v = PRESET.get(key, default)
    if isinstance(default, float) and not isinstance(v, bool):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default
    if isinstance(default, int) and not isinstance(default, bool):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default
    return v


VCOLS = ["Variante", "PV (kWp)", "BESS (kW)", "BESS (h)", "BESS (kWh)", "Capex total (EUR)"]
VNUM = ["PV (kWp)", "BESS (kW)", "BESS (h)", "BESS (kWh)", "Capex total (EUR)"]


def _variants_default():
    if NEW:
        df = pd.DataFrame(columns=VCOLS)
    elif "Variantes" in PRESET:
        df = pd.DataFrame(PRESET["Variantes"])
    else:
        df = DEFAULT_VARIANTS.copy()
    for c in VCOLS:
        if c not in df:
            df[c] = None
    df = df.astype({c: float for c in VNUM})
    # Projetos antigos não têm a duração: deriva-se de kWh / kW (a capacidade gravada fica igual, mesmos resultados)
    _h = df["BESS (kWh)"] / df["BESS (kW)"].where(df["BESS (kW)"] > 0)
    df["BESS (h)"] = df["BESS (h)"].fillna(_h).fillna(0.0)
    return df.reset_index(drop=True)


# A tabela de variantes é guardada aqui (uma por projeto aberto). A tabela do separador 4 e os campos de potência e
# duração da bateria do separador 2 escrevem todos nela; a capacidade (kWh) é sempre potência x horas.
_VK, _VVER = f"vbase_{PRESET_ID}", f"vver_{PRESET_ID}"
if _VK not in st.session_state:
    st.session_state[_VK], st.session_state[_VVER] = _variants_default(), 0


def _vnum(x):
    try:
        return 0.0 if x is None or pd.isna(x) else float(x)
    except (TypeError, ValueError):
        return 0.0


def _vbump(df):
    df = df.reset_index(drop=True)
    st.session_state[_VK] = df
    st.session_state[_VVER] = st.session_state[_VVER] + 1


def _on_variants_edit(key):
    ed = st.session_state.get(key) or {}
    df = st.session_state[_VK].copy()
    for i, ch in (ed.get("edited_rows") or {}).items():
        for c, v in ch.items():
            if c in df.columns:
                df.at[int(i), c] = v
        if "BESS (kW)" in ch or "BESS (h)" in ch:
            df.at[int(i), "BESS (kWh)"] = _vnum(df.at[int(i), "BESS (kW)"]) * _vnum(df.at[int(i), "BESS (h)"])
    dels = sorted(int(i) for i in (ed.get("deleted_rows") or []))
    if dels:
        df = df.drop(index=dels)
    for r in ed.get("added_rows") or []:
        r = {c: r.get(c) for c in VCOLS}
        if r["Variante"] is None or str(r["Variante"]).strip() == "":
            r["Variante"] = T("Variante") + f" {len(df) + 1}"
        for c in ("PV (kWp)", "BESS (kW)", "BESS (h)"):
            r[c] = _vnum(r[c])
        r["BESS (kWh)"] = _vnum(r.get("BESS (kW)")) * _vnum(r.get("BESS (h)"))
        df = pd.concat([df, pd.DataFrame([r]).astype({c: float for c in VNUM})], ignore_index=True)
    _vbump(df)


def _on_bess_field(i, col, key):
    df = st.session_state[_VK].copy()
    df.at[i, col] = st.session_state[key]
    df.at[i, "BESS (kWh)"] = _vnum(df.at[i, "BESS (kW)"]) * _vnum(df.at[i, "BESS (h)"])
    _vbump(df)


st.button("➕ " + T("Novo projeto"), on_click=_new_project,
          help=T("Limpa os separadores 1 a 4 para começar um projeto do zero. Os projetos da biblioteca não são alterados."))
if NEW:
    st.info(T("Projeto novo. Preenche os campos vazios (nome, localização, consumo, custos e variantes). "
              "Os outros campos têm valores típicos: confirma-os antes de correr."))

# Cada campo dos separadores 1 a 4 tem uma chave ligada ao projeto aberto: ao abrir outro projeto ou começar um novo,
# todos os campos voltam aos valores desse projeto (e mudar de língua já não apaga o que se escreveu).
_REV = {v: k for k, v in EN.items()}
_WIDGETS = ("text_input", "number_input", "checkbox", "radio", "selectbox", "slider", "date_input")
_ORIG = {w: getattr(st, w) for w in _WIDGETS}


def _keyed(fn):
    def wrapper(label, *a, **k):
        k.setdefault("key", f"{PRESET_ID}|{_REV.get(label, label)}")
        return fn(label, *a, **k)
    return wrapper


for _w in _WIDGETS:
    setattr(st, _w, _keyed(_ORIG[_w]))

# Menu de passos numa coluna à esquerda (os 5 separadores continuam a ser st.tabs, por isso todos os campos
# mantêm os valores ao mudar de passo; só a apresentação muda). Em ecrãs estreitos volta a ficar em cima.
st.markdown(f"""
<style>
  @media (min-width: 900px) {{
    .stTabs > div[data-orientation] {{ display: grid; grid-template-columns: 250px minmax(0, 1fr);
        column-gap: 28px; align-items: start; }}
    .stTabs > div[data-orientation] > [role="tablist"] {{ grid-column: 1; grid-row: 1 / span 10;
        position: sticky; top: 4.5rem; flex-direction: column; align-items: stretch; gap: 8px;
        overflow: visible; padding: 14px 12px; border-radius: 12px;
        background: rgba(174, 192, 0, 0.06); border: 1px solid rgba(174, 192, 0, 0.35); }}
    .stTabs > div[data-orientation] > [role="tablist"]::before {{ content: "{T('Passos do projeto')}";
        font-size: .78rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
        opacity: .7; padding: 0 6px 4px 6px; }}
    .stTabs > div[data-orientation] > [role="tabpanel"] {{ grid-column: 2; min-width: 0; }}
    .stTabs [role="tablist"] > [role="tab"] {{ width: 100%; justify-content: flex-start; text-align: left;
        white-space: normal; height: auto; min-height: 46px; padding: 10px 14px; margin: 0;
        border-radius: 9px; border: 1px solid rgba(128, 128, 128, 0.30); border-left: 5px solid rgba(128, 128, 128, 0.45);
        background: rgba(128, 128, 128, 0.08); transition: background .15s, border-color .15s; }}
    .stTabs [role="tablist"] > [role="tab"] p {{ font-size: 1rem; font-weight: 600; }}
    .stTabs [role="tablist"] > [role="tab"]:hover {{ border-color: {BRAND['primary']}; background: rgba(174, 192, 0, 0.14); }}
    .stTabs [role="tablist"] > [role="tab"][aria-selected="true"] {{ background: {BRAND['primary']};
        border-color: {BRAND['primary']}; border-left-color: {BRAND['dark']}; }}
    .stTabs [role="tablist"] > [role="tab"][aria-selected="true"] p {{ color: #000 !important; font-weight: 800; }}
    .stTabs [role="tablist"] .react-aria-SelectionIndicator {{ display: none; }}
  }}
  @media (max-width: 899px) {{
    .stTabs [role="tablist"] {{ flex-wrap: wrap; gap: 6px; }}
    .stTabs [role="tablist"] > [role="tab"] {{ border: 1px solid rgba(128, 128, 128, 0.35); border-radius: 8px; padding: 6px 10px; }}
    .stTabs [role="tablist"] > [role="tab"][aria-selected="true"] {{ background: {BRAND['primary']}; }}
    .stTabs [role="tablist"] > [role="tab"][aria-selected="true"] p {{ color: #000 !important; }}
  }}
</style>
""", unsafe_allow_html=True)

tab_site, tab_tech, tab_mkt, tab_var, tab_res = st.tabs(
    [T(x) for x in ["1. Local e consumo", "2. PV e bateria", "3. Mercados, tarifas e finanças", "4. Variantes", "5. Resultados"]])

with tab_site:
    c1, c2 = st.columns(2)
    with c1:
        name = st.text_input(T("Nome do projeto"), P("Nome do projeto", "Shopping Centre"))
        scenario = st.text_input(T("Cenário (opcional)"), P("Cenário", ""),
                                 help=T("Ex.: Investment Grade ou Ultra Conservative. Ao correr vários projetos, os "
                                      "cenários aparecem lado a lado. Se ficar vazio, usa o texto entre parênteses "
                                      "no fim do nome do projeto."))
        lat = st.number_input(T("Latitude"), value=P("Latitude", 38.96), format="%.4f")
        lon = st.number_input(T("Longitude"), value=P("Longitude", -9.33), format="%.4f")
    with c2:
        load_mode = st.radio(T("Consumo do local"), LOAD_MODES, format_func=T, index=LOAD_MODES.index(P("Consumo do local", LOAD_MODES[0])))
        load_kw = None
        annual = st.number_input(T("Consumo anual (MWh)"), value=P("Consumo anual (MWh)", 4666.4), min_value=0.0,
                                 disabled=load_mode != "Perfil tipo de centro comercial")
        if load_mode.startswith("Sem consumo"):
            annual = 0.0
        elif load_mode != "Perfil tipo de centro comercial":
            st.caption(T("Para evitar erros de formato, descarregue o modelo Excel, preencha a coluna amarela e "
                         "carregue-o aqui. Também aceita CSV."))
            _d1, _d2 = st.columns(2)
            with _d1:
                st.download_button(T("Modelo horário (8 760 h)"), _load_template(60, _lang),
                                   file_name=T("GridForce_modelo_consumo_horario") + ".xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   use_container_width=True)
            with _d2:
                st.download_button(T("Modelo quarto-horário (35 040 x 15 min)"), _load_template(15, _lang),
                                   file_name=T("GridForce_modelo_consumo_15min") + ".xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   use_container_width=True)
            f = st.file_uploader(T("Excel (modelo) ou CSV com uma coluna de potência em kW (8 760 horas ou 35 040 "
                                   "quartos de hora)"), type=["xlsx", "csv"])
            if f is None and PRESET.get("Diagrama de carga (kW)"):
                _notes = []
                load_kw = normalize_load(PRESET["Diagrama de carga (kW)"], _notes)
                st.info(T("A usar o diagrama de carga guardado no projeto ({x} MWh/ano).").format(x=f"{load_kw.sum() * 0.25 / 1000:,.1f}"))
                for _n in _notes:
                    st.warning(T(_n))
            if f is not None:
                try:
                    vals, _notes = parse_load_file(f.name, f.getvalue())
                except ValueError as e:
                    st.error(T(str(e)))
                    st.stop()
                for _n in _notes:
                    st.warning(T(_n))
                load_kw = vals
                st.success(T("{n} intervalos, {e} MWh/ano, ponta {p} kW").format(n=f"{len(vals):,}", e=f"{vals.sum() * 0.25 / 1000:,.1f}", p=f"{vals.max():,.0f}"))
    c3, c4 = st.columns(2)
    with c3:
        imp_lim = st.number_input(T("Limite de importação (kW, 0 = sem limite)"), value=P("Limite de importação (kW, 0 = sem limite)", 0.0), min_value=0.0)
    with c4:
        exp_lim = st.number_input(T("Limite de injeção na rede (kW, 0 = sem limite)"), value=P("Limite de injeção na rede (kW, 0 = sem limite)", 0.0), min_value=0.0)

with tab_tech:
    capex_m = st.radio(T("Capex do equipamento (PV e bateria)"), CAPEX_MODES, format_func=T, horizontal=True,
                       index=CAPEX_MODES.index(capex_mode(PRESET)) if not NEW else 0,
                       help=T("Calculado: kWp x EUR/kWp + kWh x EUR/kWh, com os valores deste separador. "
                            "Valor fixo: escreves o capex do equipamento de cada variante no separador 4."))
    FIXED = capex_m == CAPEX_MODES[1]
    c1, c2 = st.columns(2)
    with c1:
        st.subheader(T("PV"))
        _src0 = P("Origem da produção PV", PV_SOURCES[0])
        pv_src = st.radio(T("Origem da produção PV"), PV_SOURCES, format_func=T,
                          index=PV_SOURCES.index(_src0) if _src0 in PV_SOURCES else 0,
                          help=T("PVGIS: a GridForce calcula a produção para a localização, montagem, inclinação e "
                                 "azimute indicados. Ficheiro: para sistemas complexos (várias orientações, "
                                 "sombreamentos), carregue a produção horária ou de 15 min calculada no PVsol, "
                                 "PVsyst ou outra ferramenta."))
        PV_FILE = pv_src == PV_SOURCES[1]
        pv_prof, pv_ref_kwp, pv_unit = None, 0.0, PV_UNIT_DEFAULT
        if PV_FILE:
            st.caption(T("Produção AC do sistema (depois de todas as perdas e do inversor), uma linha por hora "
                         "(8 760) ou por quarto de hora (35 040), de 1 de janeiro a 31 de dezembro. Aceita o CSV "
                         "exportado pela ferramenta ou o modelo Excel."))
            _p1, _p2 = st.columns(2)
            with _p1:
                st.download_button(T("Modelo PV horário (8 760 h)"), _pv_template(60, _lang),
                                   file_name=T("GridForce_modelo_producao_PV_horario") + ".xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   use_container_width=True)
            with _p2:
                st.download_button(T("Modelo PV quarto-horário (35 040 x 15 min)"), _pv_template(15, _lang),
                                   file_name=T("GridForce_modelo_producao_PV_15min") + ".xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   use_container_width=True)
            _u0 = P("Unidade do ficheiro PV", PV_UNIT_DEFAULT)
            pv_unit = st.selectbox(T("Unidade dos valores do ficheiro"), list(PV_UNITS), format_func=T,
                                   index=list(PV_UNITS).index(_u0) if _u0 in PV_UNITS else 0,
                                   help=T("O PVsol e o PVsyst exportam normalmente energia por intervalo (kWh). "
                                          "Num ficheiro horário, kWh e kW dão o mesmo; num de 15 min, kWh x 4 = kW."))
            pv_ref_kwp = st.number_input(T("Potência PV do ficheiro (kWp)"), value=P("Potência PV do ficheiro (kWp)", 0.0),
                                         min_value=0.0,
                                         help=T("Potência de pico do sistema simulado no PVsol. A produção é dividida "
                                                "por este valor e multiplicada pelo kWp de cada variante, por isso "
                                                "pode comparar variantes com outra potência. 0 = a maior potência PV "
                                                "das variantes."))
            fpv = st.file_uploader(T("Excel ou CSV com a produção PV (8 760 horas ou 35 040 quartos de hora)"),
                                   type=["xlsx", "csv"], key=f"{PRESET_ID}|pv_file")
            if fpv is None and PRESET.get("Produção PV do ficheiro (kW)"):
                _notes = []
                pv_prof = normalize_load(PRESET["Produção PV do ficheiro (kW)"], _notes)
                st.info(T("A usar a produção PV guardada no projeto ({x} MWh/ano).").format(
                    x=f"{pv_prof.sum() * 0.25 / 1000:,.1f}"))
                for _n in _notes:
                    st.warning(T(_n))
            if fpv is not None:
                try:
                    pv_prof, _notes, _step = parse_pv_file(fpv.name, fpv.getvalue(), pv_unit)
                except ValueError as e:
                    st.error(T(str(e)))
                    st.stop()
                for _n in _notes:
                    st.warning(T(_n))
                st.success(T("{n} valores de {s} min, {e} MWh/ano, máximo {p} kW").format(
                    n=f"{(8760 * 60 // _step):,}", s=_step, e=f"{pv_prof.sum() * 0.25 / 1000:,.1f}",
                    p=f"{pv_prof.max():,.0f}"))
            if pv_prof is not None and pv_ref_kwp > 0:
                _yld = pv_prof.sum() * 0.25 / pv_ref_kwp
                st.caption(T("Produção específica: {y} kWh/kWp por ano.").format(y=f"{_yld:,.0f}"))
                if not 700 <= _yld <= 2600:
                    st.warning(T("A produção específica está fora do habitual em Portugal (cerca de 1 300 a 2 100 "
                                 "kWh/kWp). Confirme a unidade dos valores e a potência de pico."))
        _mnt0 = P("Montagem PV", MOUNTING_DEFAULT)
        mounting = st.selectbox(T("Montagem PV"), list(MOUNTINGS), format_func=T, disabled=PV_FILE,
                                index=list(MOUNTINGS).index(_mnt0) if _mnt0 in MOUNTINGS else 0,
                                help=T("Fixo ou com seguidor. O perfil de produção vem do PVGIS para o tipo escolhido. "
                                       "Nos seguidores o azimute não conta; no de eixo horizontal e no de 2 eixos a "
                                       "inclinação também não; no de eixo inclinado a inclinação é a do eixo. "
                                       "O PVGIS não considera backtracking nem sombreamento entre filas."))
        _trk = mounting != MOUNTING_DEFAULT
        tilt = st.number_input(T("Inclinação (°)"), value=P("Inclinação (°)", 10.0),
                               disabled=PV_FILE or MOUNTINGS[mounting] in (1, 2))
        az = st.number_input(T("Azimute (°, 180 = sul)"), value=P("Azimute (°, 180 = sul)", 180.0), disabled=PV_FILE or _trk)
        loss = st.number_input(T("Perdas do sistema (%)"), value=P("Perdas do sistema (%)", 14.0), disabled=PV_FILE)
        dcac = st.number_input(T("Rácio DC/AC do inversor"), value=P("Rácio DC/AC do inversor", 1.2), min_value=0.5,
                               help=T("Com produção de ficheiro, só serve para mostrar a potência AC: a produção "
                                      "carregada já vem limitada pelo inversor.") if PV_FILE else None)
        pv_peak_slot = st.container()   # preenchido depois do separador 4 (a potência de pico vem das variantes)
        pv_deg = st.number_input(T("Degradação anual (%)"), value=P("Degradação anual (%)", 0.5)) / 100
        pv_capex = st.number_input(T("Capex PV (EUR/kWp)"), value=P("Capex PV (EUR/kWp)", 900.0), disabled=FIXED,
                                   help=T("Não conta: o capex está como valor fixo por variante (separador 4).") if FIXED else None)
        pv_opex = st.number_input(T("Opex PV (EUR/kWp/ano)"), value=P("Opex PV (EUR/kWp/ano)", 0.0))
    with c2:
        st.subheader(T("Bateria"))
        bess_size_slot = st.container()   # preenchido depois do separador 4 (o tamanho da bateria é por variante)
        rte = st.number_input(T("Eficiência round-trip (%)"), value=P("Eficiência round-trip (%)", 88.0)) / 100
        soc_min, soc_max = st.slider(T("Janela de SOC (%)"), 0, 100, tuple(P("Janela de SOC (%)", (5, 95))))
        b_deg = st.number_input(T("Perda de capacidade anual (%)"), value=P("Perda de capacidade anual (%)", 2.0)) / 100
        wear = st.number_input(T("Custo de desgaste (EUR/MWh descarregado)"), value=P("Custo de desgaste (EUR/MWh descarregado)", 5.0))
        max_cyc = st.number_input(T("Máximo de ciclos por dia (0 = sem limite)"), value=P("Máximo de ciclos por dia (0 = sem limite)", 2.0),
                                  min_value=0.0, help=T("Média por semana, contando também a energia das ativações aFRR/mFRR. "
                                                      "Garantias típicas: 1 a 2 ciclos por dia."))
        b_capex = st.number_input(T("Capex bateria (EUR/kWh)"), value=P("Capex bateria (EUR/kWh)", 509.05), disabled=FIXED,
                                  help=T("Não conta: o capex está como valor fixo por variante (separador 4).") if FIXED else None)
        b_opex = st.number_input(T("Opex bateria (EUR/kWh/ano)"), value=P("Opex bateria (EUR/kWh/ano)", 0.0))
        with st.expander(T("Mais parâmetros da bateria")):
            eta_c = st.number_input(T("Eficiência de carga (%, 0 = usar a round-trip)"), value=P("Eficiência de carga (%)", 0.0),
                                    min_value=0.0, max_value=100.0) / 100
            eta_d = st.number_input(T("Eficiência de descarga (%, 0 = usar a round-trip)"), value=P("Eficiência de descarga (%)", 0.0),
                                    min_value=0.0, max_value=100.0) / 100
            avail = st.number_input(T("Disponibilidade técnica (%)"), value=P("Disponibilidade técnica (%)", 100.0),
                                    min_value=0.0, max_value=100.0) / 100
            aux = st.number_input(T("Consumos auxiliares (kW por MW de bateria)"), value=P("Consumos auxiliares (kW por MW)", 0.0),
                                  min_value=0.0, help=T("AVAC, controlo, transformador. Típico: 5 a 15 kW/MW."))
        with st.expander(T("Degradação, fim de vida e substituições")):
            DEG = ["Linear (% por ano)", "Por ciclos e calendário"]
            deg_mode = st.radio(T("Modelo de degradação"), DEG, format_func=T, index=DEG.index(P("Modelo de degradação", DEG[0])),
                                help=T("Linear usa a 'Perda de capacidade anual'. Por ciclos soma a perda de calendário "
                                     "e a perda por ciclo equivalente, com os ciclos que a simulação faz."))
            cal = st.number_input(T("Perda por calendário (%/ano)"), value=P("Perda por calendário (%/ano)", 1.0),
                                  disabled=deg_mode == DEG[0]) / 100
            cyc = st.number_input(T("Perda por ciclo equivalente (%)"), value=P("Perda por ciclo equivalente (%)", 0.0033),
                                  format="%.4f", disabled=deg_mode == DEG[0]) / 100
            eol = st.number_input(T("Fim de vida (% da capacidade inicial)"), value=P("Fim de vida (%)", 70.0),
                                  disabled=deg_mode == DEG[0]) / 100
            aug = st.checkbox(T("Repor capacidade no fim de vida (augmentation)"), P("Augmentation", False),
                              disabled=deg_mode == DEG[0])
            aug_cost = st.number_input(T("Custo da reposição (EUR por kWh reposto)"), value=P("Custo da reposição (EUR/kWh)", 150.0),
                                       disabled=not aug or deg_mode == DEG[0])
            pcs_y = st.number_input(T("Ano de substituição do PCS (0 = não)"), value=P("Ano de substituição do PCS", 0), step=1,
                                    min_value=0)
            pcs_c = st.number_input(T("Custo da substituição do PCS (EUR/kW)"), value=P("Custo da substituição do PCS (EUR/kW)", 0.0))

with tab_mkt:
    c1, c2, c3 = st.columns(3)
    with c1:
        st.subheader(T("Mercados"))
        p_end = st.date_input(T("Preços OMIE: últimos 12 meses até"), dt.date.fromisoformat(P("Preços OMIE: últimos 12 meses até", "2026-09-30")))
        arbitrage = st.checkbox(T("Arbitragem no mercado diário (carregar da rede para vender)"), P("Arbitragem", True))
        afrr = st.checkbox(T("Banda de regulação secundária (aFRR)"), P("aFRR", False),
                           help=T("Precisa da chave ENTSO-E (variável ENTSOE_TOKEN)."))
        act = st.number_input(T("Taxa de ativação aFRR (%)"), value=P("Taxa de ativação aFRR (%)", 10.0)) / 100
        dur = st.number_input(T("Duração mínima da reserva (h)"), value=P("Duração mínima da reserva (h)", 1.0))
        acc = st.number_input(T("Ofertas aceites (%)"), value=P("Ofertas aceites (%)", 100.0), min_value=0.0, max_value=100.0,
                              help=T("Percentagem das horas em que a oferta de reserva é aceite. A GridCog usa 50%.")) / 100
        cap_scale = st.number_input(T("Ajuste dos preços de capacidade aFRR (%)"),
                                    value=P("Ajuste dos preços de capacidade aFRR (%)", 100.0), min_value=0.0,
                                    help=T("100% = preços da ENTSO-E dos últimos 12 meses. Ex.: 300% para usar preços 3 vezes maiores.")) / 100
        intra = st.checkbox(T("Mercado intradiário contínuo"), P("Intradiário", False),
                            help=T("A bateria compra e vende ao melhor preço entre o diário e o intradiário (OMIE)."))
        capt = st.number_input(T("Vantagem do intradiário capturada (%)"), value=P("Vantagem do intradiário capturada (%)", 25.0),
                               min_value=0.0, max_value=100.0, disabled=not intra,
                               help=T("Com previsão perfeita, escolher sempre o melhor mercado sobrestima o ganho.")) / 100
        mfrr = st.checkbox(T("Reserva de substituição manual (mFRR)"), P("mFRR", False),
                           help=T("Energia ativada a preços da ENTSO-E (precisa da chave ENTSOE_TOKEN) e, se indicado, preço de capacidade."))
        m_up = st.number_input(T("Ativação mFRR a subir (%)"), value=P("Ativação mFRR a subir (%)", 40.0), disabled=not mfrr) / 100
        m_dn = st.number_input(T("Ativação mFRR a descer (%)"), value=P("Ativação mFRR a descer (%)", 49.0), disabled=not mfrr) / 100
        _mcap_help = T("Banda mFRR (só a subir) contratada pela REN em leilões mensais e trimestrais da ERSE. 36 EUR/MW/h = média de ago. a nov. de 2026 (custo da banda / 330 MW). A banda oferecida fica constante em cada semana. 0 = só energia ativada.")
        m_cap_up = st.number_input(T("Preço de capacidade mFRR a subir (EUR/MW/h)"), min_value=0.0, disabled=not mfrr,
                                   value=P("Preço de capacidade mFRR a subir (EUR/MW/h)", 36.0), help=_mcap_help)
        m_cap_dn = st.number_input(T("Preço de capacidade mFRR a descer (EUR/MW/h)"), min_value=0.0, disabled=not mfrr,
                                   value=P("Preço de capacidade mFRR a descer (EUR/MW/h)", 0.0),
                                   help=T("Fica a 0 porque em Portugal não existe banda mFRR a descer: os leilões da ERSE (produto BmFRR) só contratam banda a subir. A mFRR a descer continua a ser valorizada pela energia ativada. Preencher só se vier a existir um produto de banda a descer (ex.: mercado diário de banda mFRR, em implementação pela REN)."))
        st.subheader(T("Afetação da bateria e do PV"))
        ALLOC = ["Automática (otimizada)", "Imposta"]
        ss_mode = st.selectbox(T("Afetação da bateria"), ALLOC, format_func=T,
                               index=ALLOC.index(P("Afetação da bateria", ALLOC[0])) if P("Afetação da bateria", ALLOC[0]) in ALLOC else 0,
                               help=T("Automática: o otimizador decide, em cada quarto de hora, quanto da bateria vai para serviços de sistema e para os mercados de energia. Imposta: fixa a percentagem da potência da bateria reservada para serviços de sistema (aFRR + mFRR); o resto fica para o mercado diário, o intradiário e o consumo."))
        ss_pct = st.number_input(T("Potência da bateria para serviços de sistema (%)"), min_value=0.0, max_value=100.0,
                                 value=float(P("Potência da bateria para serviços de sistema (%)", 50.0)),
                                 disabled=ss_mode == ALLOC[0],
                                 help=T("Banda a subir oferecida em aFRR + mFRR = esta % da potência, em todos os quartos de hora (a descer fica até esta %). A carga e a descarga nos mercados de energia ficam limitadas ao resto da potência. Precisa de aFRR ou mFRR ligados."))
        if ss_mode != ALLOC[0] and not (afrr or mfrr):
            st.warning(T("A afetação imposta só se aplica com aFRR ou mFRR ligados."))
        PVSS = ["Não participa", "Automática (otimizada)", "Imposta"]
        _pvss0 = P("Participação do PV em serviços de sistema", PVSS[0])
        pv_mode = st.selectbox(T("Participação do PV em serviços de sistema"), PVSS, format_func=T,
                               index=PVSS.index(_pvss0) if _pvss0 in PVSS else 0,
                               help=T("O PV pode oferecer reserva a descer (aFRR e mFRR): quando ativada, reduz a produção. Recebe a banda (aFRR) e paga a energia ativada a descer, e perde a venda dessa energia (PPA ou mercado). Não participa: como até aqui. Automática: o otimizador decide a banda em cada quarto de hora. Imposta: banda a descer = esta % da produção PV. Precisa de aFRR ou mFRR ligados."))
        pv_pct = st.number_input(T("Potência PV em serviços de sistema (%)"), min_value=0.0, max_value=100.0,
                                 value=float(P("Potência PV em serviços de sistema (%)", 20.0)),
                                 disabled=pv_mode != "Imposta",
                                 help=T("Percentagem da produção PV oferecida como banda a descer em aFRR + mFRR, em cada quarto de hora. O resto da potência PV fica só nos mercados de energia (ou PPA)."))
        if pv_mode != PVSS[0] and not (afrr or mfrr):
            st.warning(T("A participação do PV em serviços de sistema só se aplica com aFRR ou mFRR ligados."))
    with c2:
        st.subheader(T("Tarifas"))
        lvl = st.selectbox(T("Nível de tensão (tarifa de acesso ERSE)"), LEVELS, format_func=T, index=LEVELS.index(P("Nível de tensão", "MT")))
        extra = st.number_input(T("Outros custos na compra (EUR/MWh)"), value=P("Outros custos na compra (EUR/MWh)", 0.0),
                                help=T("Margem do comercializador, CIEG, imposto especial de consumo, etc."))
        fee = st.number_input(T("Comissão na venda (EUR/MWh)"), value=P("Comissão na venda (EUR/MWh)", 0.0))
        sale = st.radio(T("Venda da energia PV injetada"), SALES, format_func=T, index=SALES.index(P("Venda da energia PV injetada", SALES[0])),
                        help=T("Com preço fixo, a energia PV injetada diretamente é paga a esse preço; a bateria "
                             "continua a vender no mercado."))
        ppa = st.number_input(T("Preço fixo no 1.º ano (EUR/MWh)"), value=P("Preço fixo no 1.º ano (EUR/MWh)", 45.9), disabled=sale != "Preço fixo (PPA)")
        ppa_esc = st.number_input(T("Aumento anual do preço fixo (EUR/MWh por ano)"), value=P("Aumento anual do preço fixo (EUR/MWh por ano)", 0.9),
                                  disabled=sale != "Preço fixo (PPA)")
    with c3:
        st.subheader(T("Finanças"))
        start_year = st.number_input(T("Ano de início"), value=P("Ano de início", 2026), step=1)
        years = st.number_input(T("Duração (anos)"), value=P("Duração (anos)", 16), step=1, min_value=1)
        disc = st.number_input(T("Taxa de desconto (%)"), value=P("Taxa de desconto (%)", 8.0)) / 100
        fast = st.checkbox(T("Modo rápido (simula 1.º e último ano e interpola)"), P("Modo rápido", True))
        HOR = ["Semana (previsão perfeita)", "Dia a dia (mais realista)"]
        hor = st.selectbox(T("Horizonte do despacho"), HOR, format_func=T, index=HOR.index(P("Horizonte do despacho", HOR[0])),
                           help=T("Dia a dia: a bateria só conhece os preços do dia seguinte, como no mercado diário real, "
                                "e volta ao estado de carga inicial no fim de cada dia."))
        st.subheader(T("Outros custos do projeto"))
        lic_capex = st.number_input(T("Licenciamento e ligação à rede (EUR)"),
                                    value=P("Licenciamento e ligação à rede (EUR)", 0.0), min_value=0.0,
                                    help=T("Custo de investimento separado do equipamento: licenças, estudos, "
                                         "ramal e ligação à rede. Soma-se ao capex de cada variante."))
        other_capex = st.number_input(T("Capex adicional (EUR)"), value=P("Capex adicional (EUR)", 0.0), min_value=0.0,
                                      help=T("Outros custos de investimento: desenvolvimento, etc. Projetos antigos "
                                           "podem ter aqui o licenciamento e a ligação à rede (o resultado é o mesmo)."))
        UNITS = ["EUR/ano", "EUR/dia"]
        unit = st.radio(T("Unidade do O&M e do seguro"), UNITS, format_func=T, horizontal=True,
                        index=UNITS.index(P("Unidade do O&M e seguro", "EUR/ano")) if P("Unidade do O&M e seguro", "EUR/ano") in UNITS else 0)
        _k = 365.0 if unit == "EUR/dia" else 1.0
        for _u in UNITS:  # o campo da outra unidade volta a ser criado a partir do valor anual atual
            if _u != unit:
                st.session_state.pop(f"{PRESET_ID}|O&M no 1.º ano (EUR/ano)|{_u}", None)
                st.session_state.pop(f"{PRESET_ID}|Seguro no 1.º ano (EUR/ano)|{_u}", None)
        _om_last = st.session_state.get(f"{PRESET_ID}|om_annual", P("O&M no 1.º ano (EUR/ano)", 0.0))
        _ins_last = st.session_state.get(f"{PRESET_ID}|ins_annual", P("Seguro no 1.º ano (EUR/ano)", 0.0))
        om = st.number_input(T("O&M no 1.º ano ({u})").format(u=T(unit)), value=round(float(_om_last or 0.0) / _k, 3),
                             min_value=0.0, key=f"{PRESET_ID}|O&M no 1.º ano (EUR/ano)|{unit}") * _k
        om_esc = st.number_input(T("Crescimento anual do O&M (%)"), value=P("Crescimento anual do O&M (%)", 2.0)) / 100
        ins = st.number_input(T("Seguro no 1.º ano ({u})").format(u=T(unit)), value=round(float(_ins_last or 0.0) / _k, 3),
                              min_value=0.0, key=f"{PRESET_ID}|Seguro no 1.º ano (EUR/ano)|{unit}") * _k
        st.session_state[f"{PRESET_ID}|om_annual"], st.session_state[f"{PRESET_ID}|ins_annual"] = om, ins
        if unit == "EUR/dia" and (om or ins):
            st.caption(T("Por ano: O&M {a} EUR, seguro {b} EUR.").format(a=f"{om:,.0f}", b=f"{ins:,.0f}"))
        ins_chg = st.number_input(T("Variação anual do seguro (% do valor inicial)"), value=P("Variação anual do seguro (% do valor inicial)", 0.0),
                                  help=T("Linear. Ex.: -2 reduz o seguro 2% do valor inicial por ano.")) / 100
        bsp_fee = st.number_input(T("Comissão do agregador/BSP (% das receitas de serviços de sistema)"),
                                  value=P("Comissão do agregador/BSP (%)", 0.0), min_value=0.0, max_value=100.0) / 100
        esc = st.number_input(T("Escalada anual dos preços de mercado (%)"), value=P("Escalada anual dos preços (%)", 0.0),
                              help=T("Aplica-se a mercados, serviços de sistema e tarifas. O preço fixo (PPA) tem o seu próprio aumento.")) / 100
        anc_dec = st.number_input(T("Quebra anual dos preços de serviços de sistema (%)"),
                                  value=P("Quebra anual dos preços de serviços de sistema (%)", 0.0),
                                  min_value=0.0, max_value=50.0, step=0.5,
                                  help=T("Descida composta, por ano, dos preços de aFRR e mFRR (capacidade e ativação), "
                                         "por exemplo pela entrada de mais baterias nestes mercados. Soma-se à escalada "
                                         "anual: com 3% de escalada e 5% de quebra, os serviços de sistema descem cerca "
                                         "de 2% por ano. O 1.º ano fica com os preços atuais.")) / 100
        resid = st.number_input(T("Valor residual no fim (% do capex)"), value=P("Valor residual (% do capex)", 0.0),
                                min_value=0.0, max_value=100.0) / 100
        emf = st.number_input(T("Fator de emissões da rede (g CO2/kWh)"), value=P("Fator de emissões da rede (g CO2/kWh)", 470.0),
                              min_value=0.0, help=T("Para calcular as emissões evitadas. A Enforce usa 470 g CO2/kWh "
                                                  "para a indústria."))
        with st.expander(T("Financiamento e impostos")):
            st.caption(T("Com imposto e dívida a zero, o caso é antes de impostos e só com capital próprio (como a GridCog)."))
            tax = st.number_input(T("Imposto sobre lucros, IRC + derrama (%)"), value=P("Imposto sobre lucros (%)", 0.0),
                                  min_value=0.0, max_value=60.0) / 100
            dep_y = st.number_input(T("Amortização fiscal do capex (anos)"), value=P("Amortização fiscal (anos)", 15), min_value=1, step=1)
            debt_pct = st.number_input(T("Dívida (% do capex)"), value=P("Dívida (% do capex)", 0.0), min_value=0.0, max_value=100.0) / 100
            debt_rate = st.number_input(T("Taxa de juro da dívida (%)"), value=P("Taxa de juro da dívida (%)", 5.0), min_value=0.0) / 100
            debt_ten = st.number_input(T("Prazo da dívida (anos)"), value=P("Prazo da dívida (anos)", 10), min_value=1, step=1)
            KINDS = ["Prestação constante (anuidade)", "Amortização constante"]
            debt_kind = st.selectbox(T("Reembolso"), KINDS, format_func=T, index=KINDS.index(P("Reembolso", KINDS[0])))
            dscr_min = st.number_input(T("DSCR mínimo exigido (0 = sem limite)"), value=P("DSCR mínimo", 0.0), min_value=0.0,
                                       help=T("Se definido, a dívida é reduzida até cada ano ter pelo menos este DSCR."))
            eq_rate = st.number_input(T("Custo do capital próprio (%)"), value=P("Custo do capital próprio (%)", 10.0), min_value=0.0) / 100

with tab_var:
    st.write(T("Cada linha é uma variante a comparar. Adiciona ou apaga linhas à vontade."))
    if FIXED:
        st.info(T("Capex do equipamento: valor fixo por variante. Escreve-o na última coluna. Para usar EUR/kWp e "
                  "EUR/kWh, muda a opção no separador 2. O licenciamento e o capex adicional (separador 3) somam-se."))
    else:
        st.info(T("Capex do equipamento calculado com os EUR/kWp e EUR/kWh do separador 2 (vê o quadro em baixo). "
                  "Para escrever um valor fixo por variante, muda a opção no separador 2."))
    st.caption(T("Para ver o valor da bateria, junta uma linha só com PV (BESS a 0) e compara-a com a de PV + bateria "
               "nos resultados, em \"Cenário base e valor incremental\"."))
    _vcols = ["Variante", "PV (kWp)", "BESS (kW)", "BESS (h)", "BESS (kWh)"]
    _ek = f"variants_{PRESET_ID}_{st.session_state[_VVER]}"
    st.data_editor(st.session_state[_VK], num_rows="dynamic", width="stretch",
                   key=_ek, on_change=_on_variants_edit, args=(_ek,),
                   column_order=_vcols + (["Capex total (EUR)"] if FIXED else []),
                   disabled=["BESS (kWh)"],
                   column_config={**{c: st.column_config.Column(T(c)) for c in ("Variante", "PV (kWp)", "BESS (kW)")},
                                  "BESS (h)": st.column_config.NumberColumn(
                                      T("BESS (h)"), min_value=0.0, format="%.2f",
                                      help=T("Duração da bateria em horas à potência nominal.")),
                                  "BESS (kWh)": st.column_config.NumberColumn(
                                      T("BESS (kWh)"), format="%.0f",
                                      help=T("Capacidade de armazenamento = potência (kW) x duração (h). Calculada.")),
                                  "Capex total (EUR)": st.column_config.NumberColumn(
                                      T("Capex do equipamento (EUR)"), format="%.0f",
                                      help=T("PV e bateria, por variante."))})
    variants_df = st.session_state[_VK]
    _vv = variants_df.dropna(subset=["Variante"])
    if not _vv.empty:
        _n = _vnum
        _rows = []
        for _, _r in _vv.iterrows():
            _eq_in = _r.get("Capex total (EUR)") if FIXED else None
            _eq = _n(_eq_in) if _eq_in is not None and not pd.isna(_eq_in) else \
                _n(_r.get("PV (kWp)")) * (pv_capex or 0.0) + _n(_r.get("BESS (kWh)")) * (b_capex or 0.0)
            _rows.append({"Variante": _r["Variante"],
                          "Capex do equipamento (EUR)": _eq,
                          "Origem": "indicado na tabela" if _eq_in is not None and not pd.isna(_eq_in) else "calculado por EUR/kWp e EUR/kWh",
                          "Licenciamento e ligação à rede (EUR)": lic_capex or 0.0,
                          "Capex adicional (EUR)": other_capex or 0.0,
                          "Capex total do projeto (EUR)": _eq + (lic_capex or 0.0) + (other_capex or 0.0)})
        st.markdown(T("**Capex total usado na simulação**"))
        _ct = pd.DataFrame(_rows)
        _ct["Origem"] = _ct["Origem"].map(T)
        st.dataframe(TD(_ct).style.format({T(c): "{:,.0f}" for c in _ct.columns if c.endswith("(EUR)")}),
                     width="stretch", hide_index=True)
        _miss = [str(_r["Variante"]) for _, _r in _vv.iterrows()
                 if FIXED and (_r.get("Capex total (EUR)") is None or pd.isna(_r.get("Capex total (EUR)")))]
        if _miss:
            st.warning(T("Falta o capex do equipamento de: {v}.").format(v=", ".join(_miss)))
with pv_peak_slot:
    _vv = variants_df.dropna(subset=["Variante"])
    for _i, (_, _r) in enumerate(_vv.iterrows()):
        try:
            _kwp = float(_r.get("PV (kWp)") or 0.0)
        except (TypeError, ValueError):
            _kwp = 0.0
        if pd.isna(_kwp):
            _kwp = 0.0
        _ca, _cb = st.columns(2)
        _lbl = f" · {_r['Variante']}" if len(_vv) > 1 else ""
        _ca.number_input(T("Potência de pico PV (kWp)") + _lbl, value=_kwp, disabled=True, format="%.1f",
                         key=f"{PRESET_ID}|kwp_{_i}_{_r['Variante']}_{_kwp}")
        _cb.number_input(T("Potência AC do inversor (kW)") + _lbl, value=_kwp / dcac if dcac else 0.0, disabled=True,
                         format="%.1f", key=f"{PRESET_ID}|kwac_{_i}_{_r['Variante']}_{_kwp}_{dcac}")
    st.caption(T("A potência de pico é definida por variante, no separador 4. Potência AC = kWp / rácio DC/AC."))
    if PV_FILE and pv_prof is not None:
        _ref = pv_ref_kwp or max([_vnum(x) or 0.0 for x in _vv["PV (kWp)"]] or [0.0])
        if _ref > 0:
            st.info(T("Produção do ficheiro: {e} MWh/ano para {k} kWp ({y} kWh/kWp). Cada variante usa esta produção "
                      "x (kWp da variante / {k} kWp).").format(e=f"{pv_prof.sum() * 0.25 / 1000:,.1f}", k=f"{_ref:,.1f}",
                                                                y=f"{pv_prof.sum() * 0.25 / _ref:,.0f}"))
with bess_size_slot:
    _vv = variants_df.dropna(subset=["Variante"])
    _ver = st.session_state[_VVER]
    for _i, _r in _vv.iterrows():
        _kw, _h, _kwh = _vnum(_r.get("BESS (kW)")), _vnum(_r.get("BESS (h)")), _vnum(_r.get("BESS (kWh)"))
        _lbl = ""
        if len(_vv) > 1:
            st.markdown(f"**{_r['Variante']}**")
        _ca, _cb, _cc = st.columns(3)
        _k1, _k2 = f"{PRESET_ID}|bkw_{_ver}_{_i}", f"{PRESET_ID}|bh_{_ver}_{_i}"
        _ca.number_input(T("Potência da bateria (kW)") + _lbl, value=_kw, min_value=0.0, step=100.0, format="%.0f",
                         key=_k1, on_change=_on_bess_field, args=(_i, "BESS (kW)", _k1))
        _cb.number_input(T("Duração (h)") + _lbl, value=_h, min_value=0.0, step=0.5, format="%.2f",
                         key=_k2, on_change=_on_bess_field, args=(_i, "BESS (h)", _k2))
        _cap = f"{_kwh:,.0f} kWh = {_kwh / 1000:,.2f} MWh"
        _cc.text_input(T("Capacidade de armazenamento") + _lbl, value=_cap, disabled=True,
                       key=f"{PRESET_ID}|bkwh_{_ver}_{_i}_{_kwh}")
    st.caption(T("Capacidade = potência x duração. O tamanho da bateria é de cada variante: também se pode mudar "
                 "na tabela do separador 4 (põe 0 kW para uma variante só com PV)."))
for _w in _WIDGETS:
    setattr(st, _w, _ORIG[_w])

def _current_project() -> dict:
    vdf = variants_df.dropna(subset=["Variante"]).copy()
    vdf = vdf.astype(object).where(pd.notna(vdf), None)
    d = {
        "Nome do projeto": name, "Latitude": lat, "Longitude": lon, "Consumo do local": load_mode,
        "Consumo anual (MWh)": annual,
        "Limite de importação (kW, 0 = sem limite)": imp_lim, "Limite de injeção na rede (kW, 0 = sem limite)": exp_lim,
        "Origem da produção PV": pv_src, "Unidade do ficheiro PV": pv_unit, "Potência PV do ficheiro (kWp)": pv_ref_kwp,
        "Montagem PV": mounting, "Inclinação (°)": tilt, "Azimute (°, 180 = sul)": az, "Perdas do sistema (%)": loss,
        "Modo do capex": capex_m, "Rácio DC/AC do inversor": dcac, "Degradação anual (%)": pv_deg * 100, "Capex PV (EUR/kWp)": pv_capex,
        "Opex PV (EUR/kWp/ano)": pv_opex, "Eficiência round-trip (%)": rte * 100, "Janela de SOC (%)": [soc_min, soc_max],
        "Perda de capacidade anual (%)": b_deg * 100, "Custo de desgaste (EUR/MWh descarregado)": wear,
        "Máximo de ciclos por dia (0 = sem limite)": max_cyc, "Capex bateria (EUR/kWh)": b_capex,
        "Opex bateria (EUR/kWh/ano)": b_opex, "Eficiência de carga (%)": eta_c * 100 if eta_c else 0.0,
        "Eficiência de descarga (%)": eta_d * 100 if eta_d else 0.0, "Disponibilidade técnica (%)": avail * 100,
        "Consumos auxiliares (kW por MW)": aux, "Modelo de degradação": deg_mode,
        "Perda por calendário (%/ano)": cal * 100, "Perda por ciclo equivalente (%)": cyc * 100,
        "Fim de vida (%)": eol * 100, "Augmentation": aug, "Custo da reposição (EUR/kWh)": aug_cost,
        "Ano de substituição do PCS": int(pcs_y), "Custo da substituição do PCS (EUR/kW)": pcs_c,
        "Preços OMIE: últimos 12 meses até": p_end.isoformat(), "Arbitragem": arbitrage, "aFRR": afrr,
        "Taxa de ativação aFRR (%)": act * 100, "Duração mínima da reserva (h)": dur, "Ofertas aceites (%)": acc * 100,
        "Ajuste dos preços de capacidade aFRR (%)": cap_scale * 100, "Intradiário": intra,
        "Vantagem do intradiário capturada (%)": capt * 100, "mFRR": mfrr, "Ativação mFRR a subir (%)": m_up * 100,
        "Ativação mFRR a descer (%)": m_dn * 100, "Preço de capacidade mFRR a subir (EUR/MW/h)": m_cap_up,
        "Preço de capacidade mFRR a descer (EUR/MW/h)": m_cap_dn, "Afetação da bateria": ss_mode,
        "Potência da bateria para serviços de sistema (%)": ss_pct, "Participação do PV em serviços de sistema": pv_mode,
        "Potência PV em serviços de sistema (%)": pv_pct, "Nível de tensão": lvl, "Outros custos na compra (EUR/MWh)": extra,
        "Comissão na venda (EUR/MWh)": fee, "Venda da energia PV injetada": sale, "Preço fixo no 1.º ano (EUR/MWh)": ppa,
        "Aumento anual do preço fixo (EUR/MWh por ano)": ppa_esc, "Ano de início": int(start_year),
        "Duração (anos)": int(years), "Taxa de desconto (%)": disc * 100, "Modo rápido": fast,
        "Horizonte do despacho": hor, "Capex adicional (EUR)": other_capex, "O&M no 1.º ano (EUR/ano)": om,
        "Licenciamento e ligação à rede (EUR)": lic_capex, "Unidade do O&M e seguro": unit,
        "Fator de emissões da rede (g CO2/kWh)": emf, "Cenário": scenario,
        "Crescimento anual do O&M (%)": om_esc * 100, "Seguro no 1.º ano (EUR/ano)": ins,
        "Variação anual do seguro (% do valor inicial)": ins_chg * 100, "Comissão do agregador/BSP (%)": bsp_fee * 100,
        "Escalada anual dos preços (%)": esc * 100, "Quebra anual dos preços de serviços de sistema (%)": anc_dec * 100, "Valor residual (% do capex)": resid * 100,
        "Imposto sobre lucros (%)": tax * 100, "Amortização fiscal (anos)": int(dep_y),
        "Dívida (% do capex)": debt_pct * 100, "Taxa de juro da dívida (%)": debt_rate * 100,
        "Prazo da dívida (anos)": int(debt_ten), "Reembolso": debt_kind, "DSCR mínimo": dscr_min,
        "Custo do capital próprio (%)": eq_rate * 100,
        "Variantes": vdf.to_dict("records"),
    }
    if load_kw is not None:
        d["Diagrama de carga (kW)"] = [round(float(x), 3) for x in load_kw]
    if PV_FILE and pv_prof is not None:
        d["Produção PV do ficheiro (kW)"] = [round(float(x), 3) for x in pv_prof]
    return {k: (round(v, 10) if isinstance(v, float) else v) for k, v in d.items()}


c_run, c_save, c_dl = st.columns([1, 1, 1])
with c_run:
    run = st.button(T("Correr simulação"), type="primary")
with c_save:
    if st.button(T("Guardar projeto na biblioteca")):
        try:
            fn = lib.save_project(_current_project())
            st.session_state["save_msg"] = fn
            st.rerun()  # a lista da biblioteca (mais acima na página) passa logo a mostrar o projeto
        except Exception as e:  # noqa: BLE001
            st.error(T("Não foi possível guardar: {e}").format(e=e))
    _fn_saved = st.session_state.pop("save_msg", None)
    if _fn_saved:
        st.success(T("Guardado como {fn}. Se já existia com este nome, foi substituído.").format(fn=_fn_saved[:-5].replace('_', ' ')))
    with st.popover(T("Gravar como...")):
        st.caption(T("Grava uma cópia com outro nome (nova versão ou projeto novo). O projeto original fica como estava."))
        _base = (name or "").strip() or T("Projeto")
        _sugg, _i = f"{_base} v2", 2
        while lib.safe_name(_sugg) in lib_files:
            _i += 1
            _sugg = f"{_base} v{_i}"
        new_name = st.text_input(T("Novo nome do projeto"), _sugg, key=f"saveas_name_{PRESET_ID}")
        _exists = bool(new_name.strip()) and lib.safe_name(new_name.strip()) in lib_files
        _over = st.checkbox(T("Já existe um projeto com este nome: substituir"), key=f"saveas_over_{PRESET_ID}") if _exists else True
        if _exists and not _over:
            st.warning(T("Já existe um projeto com este nome. Escolhe outro nome ou confirma a substituição."))

        def _save_as(d, new):
            try:
                d = dict(d, **{"Nome do projeto": new})
                fn = lib.save_project(d)
                st.session_state["saveas_msg"] = ("ok", fn)
                st.session_state["lib_sel"] = [fn]
                st.session_state.pop("preset_pick", None)
                st.session_state["preset"], st.session_state["preset_id"] = d, f"lib_{fn}_{new}_{dt.datetime.now():%H%M%S}"
                for k in ("result", "rep_key", "rep_doc"):
                    st.session_state.pop(k, None)
            except Exception as e:  # noqa: BLE001
                st.session_state["saveas_msg"] = ("err", str(e))
        st.button(T("Gravar com este nome"), type="primary", disabled=not new_name.strip() or not _over,
                  on_click=_save_as, args=(_current_project(), new_name.strip()))
    _msg = st.session_state.pop("saveas_msg", None)
    if _msg and _msg[0] == "ok":
        st.success(T("Gravado como {fn}. Os separadores mostram agora este projeto.").format(fn=_msg[1][:-5].replace('_', ' ')))
    elif _msg:
        st.error(T("Não foi possível guardar: {e}").format(e=_msg[1]))
with c_dl:
    st.download_button(T("Descarregar projeto (.json)"), json.dumps(_current_project(), ensure_ascii=False, indent=2),
                       file_name=lib.safe_name(name), mime="application/json")

_missing = []
if run:
    for _lbl, _val in [("Nome do projeto", name.strip()), ("Latitude", lat), ("Longitude", lon)]:
        if _val in (None, ""):
            _missing.append(T(_lbl))
    if load_mode == "Perfil tipo de centro comercial" and annual is None:
        _missing.append(T("Consumo anual (MWh)"))
    if load_mode == "Carregar diagrama de carga (CSV)" and load_kw is None:
        _missing.append(T("Diagrama de carga (CSV)"))
    if PV_FILE and pv_prof is None:
        _missing.append(T("Ficheiro de produção PV (separador 2)"))
    if sale == "Preço fixo (PPA)" and ppa is None:
        _missing.append(T("Preço fixo no 1.º ano (EUR/MWh)"))
    _vd = variants_df.dropna(subset=["Variante"])
    if _vd.empty:
        _missing.append(T("Variantes (separador 4)"))
    else:
        _no_total = _vd["Capex total (EUR)"].isna() if FIXED else pd.Series(True, index=_vd.index)
        if FIXED and _no_total.any():
            _missing.append(T("Capex do equipamento (separador 4)"))
        if not FIXED and pv_capex is None and (_no_total & (_vd["PV (kWp)"].fillna(0) > 0)).any():
            _missing.append(T("Capex PV (EUR/kWp)"))
        if not FIXED and b_capex is None and (_no_total & (_vd["BESS (kWh)"].fillna(0) > 0)).any():
            _missing.append(T("Capex bateria (EUR/kWh)"))
    if _missing:
        st.error(T("Falta preencher: {x}.").format(x=", ".join(_missing)))
        run = False
if run:
    def _num(x, default=0.0):
        try:
            return default if x is None or pd.isna(x) or str(x).strip() == "" else float(x)
        except (TypeError, ValueError):
            return default
    vs = [Variant(str(r["Variante"]), _num(r.get("PV (kWp)")), _num(r.get("BESS (kWh)")), _num(r.get("BESS (kW)")),
                  capex_eur=_num(r.get("Capex total (EUR)"), None) if FIXED else None)
          for _, r in variants_df.dropna(subset=["Variante"]).iterrows()]
    cfg = ProjectConfig(
        name=name, scenario=scenario, lat=lat, lon=lon, annual_load_mwh=annual or 0.0, load_kw=load_kw,
        voltage_level=None if lvl.startswith("Sem") else lvl,
        import_limit_kw=imp_lim or 1e6, export_limit_kw=exp_lim or 1e6,
        extra_import_eur_mwh=extra, export_fee_eur_mwh=fee,
        ppa_price_eur_mwh=ppa if sale == "Preço fixo (PPA)" else None, ppa_escalation_eur_mwh_yr=ppa_esc,
        other_capex_eur=other_capex, licensing_capex_eur=lic_capex, emission_factor_g_kwh=emf, om_eur_yr=om, om_escalation_yr=om_esc, insurance_eur_yr=ins,
        insurance_change_yr=ins_chg,
        pv_tilt=tilt, pv_azimuth=az, pv_mounting=mounting, pv_loss_pct=loss, pv_kw_profile=pv_prof if PV_FILE else None,
        pv_profile_kwp=pv_ref_kwp, pv_dc_ac_ratio=dcac, pv_degradation_yr=pv_deg,
        pv_capex_eur_kwp=pv_capex if pv_capex is not None else 0.0, pv_opex_eur_kwp_yr=pv_opex,
        bess_rte=rte, bess_soc_min=soc_min / 100, bess_soc_max=soc_max / 100, bess_degradation_yr=b_deg,
        bess_wear_eur_mwh=wear, bess_max_cycles_day=max_cyc or None, bess_capex_eur_kwh=b_capex if b_capex is not None else 0.0, bess_opex_eur_kwh_yr=b_opex,
        bess_eta_charge=eta_c or None, bess_eta_discharge=eta_d or None, bess_availability=avail,
        bess_aux_kw_per_mw=aux, bess_deg_mode="ciclos" if deg_mode.startswith("Por ciclos") else "linear",
        bess_cal_fade_yr=cal, bess_cycle_fade_per_efc=cyc, bess_eol_pct=eol, bess_augment=aug,
        bess_augment_eur_kwh=aug_cost, pcs_replace_year=int(pcs_y), pcs_replace_eur_kw=pcs_c, bsp_fee_pct=bsp_fee, price_escalation_yr=esc, ancillary_decline_yr=anc_dec, residual_value_pct=resid,
        arbitrage=arbitrage, afrr=afrr, afrr_act_rate=act, afrr_duration_h=dur, afrr_acceptance=acc, afrr_cap_scale=cap_scale,
        intraday=intra, intraday_capture=capt, mfrr=mfrr, mfrr_up_act_rate=m_up, mfrr_dn_act_rate=m_dn,
        mfrr_up_cap_eur_mw_h=m_cap_up, mfrr_dn_cap_eur_mw_h=m_cap_dn,
        bess_ss_share=ss_pct / 100 if ss_mode == "Imposta" else None,
        pv_ss=pv_pct / 100 if pv_mode == "Imposta" else ("auto" if pv_mode.startswith("Autom") else None),
        prices_start=(pd.Timestamp(p_end) - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date(), prices_end=p_end,
        start_year=int(start_year), years=int(years), discount_rate=disc, fast=fast,
        horizon_days=1 if hor.startswith("Dia") else 7,
        tax_rate=tax, dep_years=int(dep_y), debt_pct=debt_pct, debt_rate=debt_rate, debt_tenor=int(debt_ten),
        debt_kind="anuidade" if debt_kind.startswith("Prest") else "constante", min_dscr=dscr_min or None,
        equity_rate=eq_rate, variants=vs)
    bar = st.progress(0.0, T("A preparar dados de mercado e PV..."))
    try:
        st.session_state["result"] = run_project(cfg, progress=lambda f, t: bar.progress(f, TP(t)))
        bar.progress(1.0, T("Concluído"))
        _aviso = (st.session_state["result"].audit or {}).get("Aviso dados")
        if _aviso:
            st.warning(T("Aviso: {a}").format(a=TA(_aviso)))
    except Exception as e:  # noqa: BLE001
        bar.empty()
        st.error(T("A simulação falhou: {e}").format(e=e))

with tab_res:
    port = st.session_state.get("portfolio")
    if port:
        st.subheader(T("Carteira de projetos"))
        pt = portfolio_table(port)
        cols = ["Projeto", "Variante", "Capex (EUR)", "Opex (EUR/ano)", "Ganho 1.º ano face à base (EUR)",
                "VAL (EUR)", "TIR", "Payback (anos)"]
        st.dataframe(TD(pt[cols]).style.format(TF({
            "Capex (EUR)": "{:,.0f}", "Opex (EUR/ano)": "{:,.0f}", "Ganho 1.º ano face à base (EUR)": "{:,.0f}",
            "VAL (EUR)": "{:,.0f}", "TIR": lambda x: T("n.d.") if pd.isna(x) else f"{x * 100:.1f}%",
            "Payback (anos)": lambda x: T("n.d.") if pd.isna(x) else f"{x:.1f}"})), width="stretch", hide_index=True)
        k1, k2, k3 = st.columns(3)
        k1.metric(T("Capex total"), f"{pt['Capex (EUR)'].sum():,.0f} EUR")
        k2.metric(T("VAL total (NPV)"), f"{pt['VAL (EUR)'].sum():,.0f} EUR")
        k3.metric(T("Ganho total 1.º ano"), f"{pt['Ganho 1.º ano face à base (EUR)'].sum():,.0f} EUR")
        pbuf = io.BytesIO()
        portfolio_excel(port, pbuf)
        sc = scenario_comparison(port)
        if not sc["totals"].empty and len(sc["totals"]) > 1:
            st.subheader(T("Cenários lado a lado"))
            st.caption(T("Para cada projeto conta a variante com maior VAL. A TIR do cenário é a dos cashflows "
                       "de todos os parques somados."))
            st.dataframe(TD(sc["totals"]).style.format(TF({
                "Capex (EUR)": "{:,.0f}", "Ganho 1.º ano face à base (EUR)": "{:,.0f}", "EBITDA 1.º ano (EUR)": "{:,.0f}",
                "VAL (EUR)": "{:,.0f}", "TIR": lambda x: T("n.d.") if x is None or pd.isna(x) else f"{x * 100:.1f}%",
                "Emissões evitadas 1.º ano (t CO2)": "{:,.0f}"})), width="stretch", hide_index=True)
            pp = sc["per_park"]
            c1, c2 = st.columns(2)
            with c1:
                wide = pp.pivot_table(index="Parque", columns="Cenário", values="VAL (EUR)", aggfunc="first", sort=False)
                wide_t = pp.pivot_table(index="Parque", columns="Cenário", values="TIR", aggfunc="first", sort=False)
                both = pd.concat({T("VAL (EUR)"): wide, T("TIR"): wide_t}, axis=1)
                both.columns = [f"{a} · {b}" for a, b in both.columns]
                _pf = lambda x: "" if x is None or pd.isna(x) else f"{x * 100:.1f}%"
                _ef = lambda x: "" if x is None or pd.isna(x) else f"{x:,.0f}"
                st.dataframe(both.style.format({c: (_pf if c.startswith(T("TIR")) else _ef) for c in both.columns}),
                             width="stretch")
            with c2:
                fig = px.bar(pp, x="Parque", y="VAL (EUR)", color="Cenário", barmode="group",
                             labels={"Parque": T("Parque"), "VAL (EUR)": T("VAL (EUR)"), "Cenário": T("Cenário")})
                _legend_below(fig, height=340)
                st.plotly_chart(_style(fig), width="stretch")
        st.download_button(T("Descarregar carteira (Excel)"), translate_xlsx(pbuf.getvalue()), file_name="GridForce_carteira.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.divider()
    res = st.session_state.get("result")
    if res is None and port:
        st.caption(T("Para ver gráficos e despacho de um projeto, escolhe-o em cima e carrega em Correr simulação."))
    elif res is None:
        st.info(T("Preenche os separadores 1 a 4 e carrega em **Correr simulação**."))
    else:
        summ = pd.DataFrame([r.metrics for r in res.variants])
        best = summ.loc[summ["VAL (EUR)"].idxmax()]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(T("Melhor variante (maior VAL / NPV)"), best["Variante"])
        k2.metric(T("VAL (NPV)"), f"{best['VAL (EUR)']:,.0f} EUR",
                  help=T("Valor Atual Líquido, em inglês Net Present Value (NPV), à taxa de desconto do separador 3."))
        k3.metric(T("TIR (IRR)"), T("n.d.") if pd.isna(best["TIR"]) else f"{best['TIR'] * 100:.1f}%")
        k4.metric(T("Payback"), T("n.d.") if pd.isna(best["Payback (anos)"]) else f"{best['Payback (anos)']:.1f} {T('anos')}")

        st.subheader(T("Resumo das variantes"))
        st.dataframe(TD(summ).style.format(TF({
            "PV (kWp)": "{:,.0f}", "BESS (kWh)": "{:,.0f}", "BESS (kW)": "{:,.0f}",
            "Capex (EUR)": "{:,.0f}", "Opex (EUR/ano)": "{:,.0f}", "VAL (EUR)": "{:,.0f}",
            "TIR": lambda x: T("n.d.") if pd.isna(x) else f"{x * 100:.1f}%",
            "Payback (anos)": lambda x: T("n.d.") if pd.isna(x) else f"{x:.1f}",
            "Ganho 1.º ano face à base (EUR)": "{:,.0f}", "Autoconsumo PV (%)": lambda x: "" if pd.isna(x) else f"{x:.0f}%",
            "Importação 1.º ano (MWh)": "{:,.0f}", "EBITDA 1.º ano (EUR)": "{:,.0f}",
            "Ganho 1.º ano por MW de bateria (EUR/MW)": lambda x: "" if pd.isna(x) else f"{x:,.0f}",
            "Ciclos por dia (1.º ano)": lambda x: "" if pd.isna(x) else f"{x:.2f}",
            "LCOS (EUR/MWh descarregado)": lambda x: "" if pd.isna(x) else f"{x:,.1f}",
            "Estado de saúde no fim (%)": lambda x: "" if pd.isna(x) else f"{x:.0f}%",
            "Augmentation e substituições (EUR)": "{:,.0f}",
            "Custo nivelado do PV e bateria (EUR/MWh PV)": lambda x: "" if pd.isna(x) else f"{x:,.1f}",
            "TIR do projeto após impostos": lambda x: T("n.d.") if pd.isna(x) else f"{x * 100:.1f}%",
            "TIR do acionista": lambda x: T("n.d.") if pd.isna(x) else f"{x * 100:.1f}%",
            "VAL do projeto após impostos (EUR)": "{:,.0f}", "VAL do acionista (EUR)": "{:,.0f}", "Dívida (EUR)": "{:,.0f}",
            "DSCR mínimo": lambda x: "" if pd.isna(x) else f"{x:.2f}", "DSCR médio": lambda x: "" if pd.isna(x) else f"{x:.2f}"})),
            width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader(T("Value stack, 1.º ano, face à base"))
            rows = []
            for r in res.variants:
                for k, v in r.yearly_streams.iloc[0].items():
                    delta = v - res.baseline_streams.get(k, 0.0)
                    if abs(delta) > 1:
                        rows.append({T("Variante"): r.variant.name, T("Fonte de valor"): T(k), "EUR": delta})
            fig = px.bar(pd.DataFrame(rows), x=T("Variante"), y="EUR", color=T("Fonte de valor"), barmode="relative",
                         color_discrete_map={T(k): c for k, c in STREAM_COLORS.items()})
            _legend_below(fig, height=440)
            st.plotly_chart(_style(fig), width="stretch")
            if res.config.ppa_price_eur_mwh is not None:
                st.caption(T("Com PPA, todo o PV injetado diretamente na rede é vendido ao preço fixo. \"Mercado diário - "
                           "venda\" é a energia que a bateria descarrega e vende no mercado (carregada com PV ou com "
                           "energia da rede), nas horas de preço mais alto."))
        with c2:
            st.subheader(T("Cashflow descontado acumulado"))
            fig = go.Figure()
            for r in res.variants:
                cf = r.cashflows
                disc_cf = cf / (1 + res.config.discount_rate) ** np.arange(len(cf))
                fig.add_trace(go.Scatter(x=cf.index, y=disc_cf.cumsum(), mode="lines", name=r.variant.name))
            fig.add_hline(y=0, line_dash="dot")
            fig.update_layout(yaxis_title="EUR")
            _legend_below(fig, height=440)
            st.plotly_chart(_style(fig), width="stretch")

        st.subheader(T("Despacho num dia"))
        c1, c2 = st.columns([1, 3])
        with c1:
            vname = st.selectbox(T("Variante"), [r.variant.name for r in res.variants])
            r = next(x for x in res.variants if x.variant.name == vname)
            days = sorted({d.date() for d in r.dispatch_y1.index})
            day = st.select_slider(T("Dia"), options=days, value=days[len(days) // 2])
        with c2:
            d = r.dispatch_y1[r.dispatch_y1.index.date == day]
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=d.index, y=d.load, name=T("Consumo"), line=dict(color=BRAND["text"], width=2)))
            fig.add_trace(go.Bar(x=d.index, y=d.pv, name=T("PV usado")))
            fig.add_trace(go.Bar(x=d.index, y=d.dis - d.ch, name=T("Bateria (+descarga / -carga)")))
            fig.add_trace(go.Bar(x=d.index, y=d.imp - d.exp, name=T("Rede, mercado (+import / -export)")))
            if d.xpv.sum() > 0:
                fig.add_trace(go.Bar(x=d.index, y=-d.xpv, name=T("Rede, PV a preço fixo")))
            if d.rup.sum() + d.rdn.sum() > 0:
                fig.add_trace(go.Scatter(x=d.index, y=d.rup, name=T("Reserva aFRR subir"), line=dict(dash="dot")))
            fig.add_trace(go.Scatter(x=d.index, y=d.da_price, name=T("Preço OMIE (EUR/MWh)"), yaxis="y2",
                                     line=dict(color="#F2C14E")))
            fig.update_layout(barmode="relative", yaxis_title="kW",
                              yaxis2=dict(overlaying="y", side="right", title="EUR/MWh"))
            _legend_below(fig, height=420, width_guess=760)
            st.plotly_chart(_style(fig), width="stretch")

        st.subheader(T("Contas anuais"))
        vname_a = st.selectbox(T("Variante "), [x.variant.name for x in res.variants], key="annual_pick")
        ra = next(x for x in res.variants if x.variant.name == vname_a)
        if ra.annual is not None:
            fmt_a = {c: ("{:.2f}" if c == "DSCR" else "{:.0f}" if c.startswith("Estado") else
                         "{:.0f}" if c.startswith("Ciclos") else "{:,.0f}") for c in ra.annual.columns}
            st.dataframe(TD(ra.annual).style.format(TF(fmt_a), na_rep=""), width="stretch")
        st.subheader(T("Riscos e sensibilidades"))
        st.caption(T("Cada fator varia sozinho, com o despacho do caso base. Os outros ficam como no caso base."))
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            vname_s = st.selectbox(T("Variante  "), [x.variant.name for x in res.variants], key="sens_pick")
        with c2:
            s_pct = st.number_input(T("Variação de receitas e opex (%)"), value=20.0, min_value=1.0, max_value=90.0) / 100
        with c3:
            c_pct = st.number_input(T("Variação do capex (%)"), value=10.0, min_value=1.0, max_value=90.0) / 100
        rs = next(x for x in res.variants if x.variant.name == vname_s)
        if rs.parts is not None:
            tor = sens.tornado(rs.parts, s_pct, c_pct)
            b0 = tor.attrs["base_npv"]
            fig = go.Figure()
            fig.add_trace(go.Bar(y=[T(f_) for f_ in tor["Fator"]], x=tor["VAL com fator a descer (EUR)"] - b0, base=b0, orientation="h",
                                 name=T("Fator a descer"), marker_color="#E4572E"))
            fig.add_trace(go.Bar(y=[T(f_) for f_ in tor["Fator"]], x=tor["VAL com fator a subir (EUR)"] - b0, base=b0, orientation="h",
                                 name=T("Fator a subir"), marker_color="#2E86AB"))
            fig.update_layout(barmode="overlay", margin=dict(l=10),
                              xaxis_title=T("VAL (EUR)"), yaxis=dict(autorange="reversed"))
            _legend_below(fig, height=90 + 45 * len(tor), width_guess=760)
            fig.add_vline(x=b0, line_dash="dot")
            st.plotly_chart(_style(fig), width="stretch")
            _tor = tor.drop(columns=["Amplitude (EUR)"]).assign(Fator=lambda x: x["Fator"].map(T))
            st.dataframe(TD(_tor).style.format(TF({
                "VAL com fator a descer (EUR)": "{:,.0f}", "VAL com fator a subir (EUR)": "{:,.0f}",
                "TIR com fator a descer": lambda x: "" if x is None or pd.isna(x) else f"{x:.1%}",
                "TIR com fator a subir": lambda x: "" if x is None or pd.isna(x) else f"{x:.1%}"})),
                width="stretch", hide_index=True)

            st.markdown(T("**Cenários com preços de anos anteriores (P90 / P50 / P10)**"))
            st.caption(T("Simula o 1.º ano com os preços de cada um dos últimos anos e sorteia, para cada ano do projeto, "
                       "um desses anos. P90 é o valor excedido em 90% dos casos (o mais prudente)."))
            c1, c2 = st.columns([1, 2])
            with c1:
                n_hist = st.number_input(T("Anos de preços a usar"), value=3, min_value=2, max_value=6, step=1)
                go_hist = st.button(T("Correr cenários de preços"))
            key_h = (id(res), int(n_hist))
            if go_hist:
                bar_h = st.progress(0.0, T("A simular anos de preços..."))
                try:
                    st.session_state["price_years"] = (key_h, sens.run_price_years(
                        res.config, int(n_hist), progress=lambda f, t: bar_h.progress(f, TP(t))))
                except Exception as e:  # noqa: BLE001
                    st.error(T("Os cenários falharam: {e}").format(e=e))
                bar_h.empty()
            ph = st.session_state.get("price_years")
            if ph and ph[0] == key_h:
                py = ph[1]
                for f_ in py["failed"]:
                    st.warning(T("Sem dados para {x}").format(x=f_))
                mc = sens.monte_carlo(rs.parts, vname_s, py)
                st.session_state["mc_last"] = (id(res), vname_s, mc)
                if mc:
                    m1, m2, m3 = st.columns(3)
                    for col_, p_ in zip((m1, m2, m3), ("P90", "P50", "P10")):
                        t_ = mc[f"{p_} TIR"]
                        col_.metric(f"{p_} {T('VAL (NPV)')}", f"{mc[f'{p_} VAL (EUR)']:,.0f} EUR",
                                    help=None)
                        col_.caption(f"{T('TIR')} {t_:.1%}" if t_ is not None else f"{T('TIR')} {T('n.d.')}")
                    st.dataframe(TD(mc["por_ano"].assign(Preços=lambda x: x["Preços"].map(T))).style.format(TF({
                        "Ganho 1.º ano face à base (EUR)": "{:,.0f}", "VAL se todos os anos fossem assim (EUR)": "{:,.0f}",
                        "TIR": lambda x: "" if x is None or pd.isna(x) else f"{x:.1%}"})), width="stretch", hide_index=True)
                    fig = px.histogram(x=mc["npvs"], nbins=40, labels={"x": T("VAL (EUR)")})
                    fig.update_layout(height=300, yaxis_title=T("Casos"), margin=dict(t=30))
                    st.plotly_chart(_style(fig), width="stretch")

        if res.audit:
            with st.expander(T("Auditoria da execução")):
                st.table(TD(pd.Series(res.audit, name=T("Valor")).astype(str).map(TA).to_frame()))

        st.subheader(T("Energia no 1.º ano"))
        en = pd.DataFrame({T("Base"): res.baseline_energy, **{x.variant.name: x.energy_y1 for x in res.variants}})
        st.dataframe(TD(en).style.format("{:,.1f}"), width="stretch")

        # ---------------------------------------------- cenário base e valor incremental
        st.subheader(T("Cenário base e valor incremental"))
        st.caption(T("O cenário base é o local sem PV nem bateria. Todos os resultados acima são o ganho face a "
                   "esta base. Aqui podes comparar duas variantes entre si (ex.: PV + bateria face a só PV, para "
                   "ver o valor da bateria) ou uma variante com a base."))
        _bs = {k: v for k, v in res.baseline_streams.items() if abs(v) > 0.5}
        if _bs:
            st.dataframe(TD(pd.Series(_bs, name=T("Base, 1.º ano (EUR)")).rename(index=T).to_frame()).style.format("{:,.0f}"),
                         width="stretch")
        else:
            st.caption(T("Neste projeto a base não tem custos nem receitas (sem consumo), por isso o valor face à base "
                       "é o valor total dos ativos."))
        _BASE = T("Cenário base (sem ativos)")
        _vn = [x.variant.name for x in res.variants]
        c1, c2 = st.columns(2)
        with c1:
            a_name = st.selectbox(T("Variante A"), _vn, index=_vn.index(best["Variante"]), key="cmp_a")
        with c2:
            _opts_b = [_BASE] + [n for n in _vn if n != a_name]
            b_name = st.selectbox(T("Comparar com (B)"), _opts_b, key="cmp_b")
        ra_ = next(x for x in res.variants if x.variant.name == a_name)
        rb_ = None if b_name == _BASE else next(x for x in res.variants if x.variant.name == b_name)
        cmpr = compare_variants(ra_, rb_, res.config.discount_rate)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(T("VAL de A face a B"), f"{cmpr['npv']:,.0f} EUR")
        m2.metric(T("TIR incremental"), T("n.d.") if cmpr["irr"] is None else f"{cmpr['irr'] * 100:.1f}%")
        _cb = rb_.metrics["Capex (EUR)"] if rb_ else 0.0
        _gb = rb_.metrics["Ganho 1.º ano face à base (EUR)"] if rb_ else 0.0
        m3.metric(T("Capex adicional de A"), f"{ra_.metrics['Capex (EUR)'] - _cb:,.0f} EUR")
        m4.metric(T("Ganho 1.º ano de A face a B"), f"{ra_.metrics['Ganho 1.º ano face à base (EUR)'] - _gb:,.0f} EUR")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(T("**Cashflow relativo (A - B)**"))
            tb = cmpr["table"]
            fig = go.Figure()
            fig.add_trace(go.Bar(x=tb.index, y=tb["Diferença (A - B)"], name=T("Diferença (A - B)")))
            fig.add_trace(go.Scatter(x=tb.index, y=tb["Diferença descontada acumulada"], mode="lines",
                                     name=T("Diferença descontada acumulada")))
            fig.add_hline(y=0, line_dash="dot")
            fig.update_layout(yaxis_title="EUR")
            _legend_below(fig, height=340)
            st.plotly_chart(_style(fig), width="stretch")
        with c2:
            st.markdown(T("**Value stack do 1.º ano: A - B**"))
            sb = rb_.yearly_streams.iloc[0] if rb_ else pd.Series(res.baseline_streams)
            dd = (ra_.yearly_streams.iloc[0] - sb.reindex(ra_.yearly_streams.columns).fillna(0.0))
            dd = dd[dd.abs() > 1]
            fig = px.bar(x=dd.values, y=[T(k) for k in dd.index], orientation="h", labels={"x": "EUR", "y": ""})
            fig.update_layout(height=380, margin=dict(t=60))
            st.plotly_chart(_style(fig), width="stretch")
        with st.expander(T("Cashflow relativo por ano")):
            st.dataframe(TD(cmpr["table"]).style.format("{:,.0f}"), width="stretch")

        # ---------------------------------------------- preços aplicados
        if res.rates is not None and len(res.rates):
            st.subheader(T("Preços aplicados por ano"))
            st.caption(T("Preços médios de mercado e custos usados em cada ano, já com escalada, ajuste aFRR e "
                       "comissões. Serve para auditar os pressupostos."))
            rt = res.rates.copy()
            rt["Item"] = rt["Item"].map(T)
            rt["Unidade"] = rt["Unidade"].map(T)
            ycols = [c for c in rt.columns if not isinstance(c, str)]
            rt.columns = [str(c) for c in rt.columns]
            _rf = lambda x: "" if x is None or pd.isna(x) else (f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}")
            st.dataframe(TD(rt).style.format({str(c): _rf for c in ycols}), width="stretch", hide_index=True,
                         height=36 * (len(rt) + 1) + 4)

        # ---------------------------------------------- fluxos de energia e emissões
        st.subheader(T("Fluxos de energia entre ativos e emissões evitadas"))
        c1, c2 = st.columns([1, 2])
        with c1:
            vname_f = st.selectbox(T("Variante   "), _vn, index=_vn.index(best["Variante"]), key="flow_pick")
            rf = next(x for x in res.variants if x.variant.name == vname_f)
            if rf.flows_y1:
                st.dataframe(TD(pd.Series(rf.flows_y1, name=T("MWh no 1.º ano")).rename(index=T).to_frame())
                             .style.format("{:,.0f}"), width="stretch")
            if rf.emissions is not None:
                em = rf.emissions["Emissões evitadas (t CO2)"]
                st.metric(T("Emissões evitadas no 1.º ano"), f"{em.iloc[0]:,.0f} t CO2")
                st.metric(T("Emissões evitadas no projeto"), f"{em.sum():,.0f} t CO2")
                st.caption(T("Face à base, com {f} g CO2/kWh.").format(f=f"{res.config.emission_factor_g_kwh:,.0f}"))
        with c2:
            if rf.flows_y1:
                nodes = [T("PV"), T("Bateria"), T("Rede"), T("Consumo"), T("Bateria"), T("Rede")]
                # origens: 0 PV, 1 Bateria, 2 Rede; destinos: 3 Consumo, 4 Bateria, 5 Rede
                links = {"PV → consumo": (0, 3), "PV → bateria": (0, 4), "PV → rede": (0, 5),
                         "Bateria → consumo": (1, 3), "Bateria → rede": (1, 5), "Rede → consumo": (2, 3),
                         "Rede → bateria": (2, 4)}
                src, tgt, val = [], [], []
                for k, (a_, b_) in links.items():
                    if rf.flows_y1.get(k, 0) > 0.5:
                        src.append(a_); tgt.append(b_); val.append(rf.flows_y1[k])
                if val:
                    fig = go.Figure(go.Sankey(
                        node=dict(label=nodes, pad=18, thickness=18,
                                  color=["#AEC000", "#4FB3A5", "#9AA79A", "#EEF2EA", "#4FB3A5", "#9AA79A"]),
                        link=dict(source=src, target=tgt, value=val, color="rgba(174,192,0,0.35)"),
                        valueformat=",.0f", valuesuffix=" MWh"))
                    fig.update_layout(height=380, margin=dict(t=20, b=20))
                    st.plotly_chart(_style(fig), width="stretch")

        # ---------------------------------------------- programação da bateria por mercado
        _bv = [x for x in res.variants if x.variant.bess_kwh > 0 and x.variant.bess_kw > 0]
        if _bv:
            st.subheader(T("Programação da bateria por mercado"))
            _bn = [x.variant.name for x in _bv]
            vname_m = st.selectbox(T("Variante    "), _bn, index=_bn.index(best["Variante"]) if best["Variante"] in _bn else 0,
                                   key="mkt_pick")
            rm = next(x for x in _bv if x.variant.name == vname_m)
            spl = bess_market_split(rm.dispatch_y1, res.config, rm.variant.bess_kw)
            if spl is not None:
                grp = bess_market_groups(spl)
                gcols = st.columns(len(grp) + 1)
                for col_, (g_, x_) in zip(gcols, grp.iterrows()):
                    col_.metric(T(g_), f"{x_['% do tempo x potência']:,.1f}%",
                                help=T("Percentagem da potência da bateria (MW·h) no 1.º ano. Sobre a potência programada: {p}.").format(
                                    p=f"{x_['% da programação']:,.1f}%"))
                gcols[-1].metric(T("Sem programação"), f"{spl.loc['Sem programação', '% do tempo x potência']:,.1f}%",
                                 help=T("Percentagem do tempo x potência em que a bateria não tem programação."))
                c1, c2 = st.columns([1, 1])
                with c1:
                    st.dataframe(TD(spl.rename(index=T)), width="stretch",
                                 column_config={T("MW·h no 1.º ano"): st.column_config.NumberColumn(format="%.0f"),
                                                T("% do tempo x potência"): st.column_config.NumberColumn(format="%.1f%%"),
                                                T("% da programação"): st.column_config.NumberColumn(format="%.1f%%"),
                                                T("Energia descarregada (MWh)"): st.column_config.NumberColumn(format="%.0f"),
                                                T("Energia carregada (MWh)"): st.column_config.NumberColumn(format="%.0f")})
                    st.caption(T("A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar "
                                 "reservada para serviços de sistema (banda oferecida em aFRR e mFRR, que fica bloqueada "
                                 "mesmo quando a oferta não é aceite). A energia carregada com PV é depois vendida no mercado."))
                    st.caption(T("Afetação imposta: {p} da potência da bateria reservada para serviços de sistema; "
                                 "o resto fica para os mercados de energia e o consumo.").format(p=f"{res.config.bess_ss_share:.0%}")
                               if res.config.bess_ss_share is not None else
                               T("Afetação automática: o otimizador decide a repartição em cada quarto de hora."))

                with c2:
                    al = bess_market_alloc(rm.dispatch_y1, res.config, rm.variant.bess_kw)
                    al.index = al.index.tz_localize(None) if al.index.tz is not None else al.index
                    mm = al.resample("MS").sum()
                    mm = 100 * mm.div(mm.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
                    fig = go.Figure()
                    for c_ in mm.columns:
                        if mm[c_].sum() > 0.05:
                            fig.add_bar(x=mm.index.strftime("%m/%y"), y=mm[c_], name=T(c_),
                                        marker_color=MARKET_COLORS.get(c_))
                    fig.update_layout(barmode="stack", yaxis_title=T("% da potência da bateria"), yaxis_range=[0, 100])
                    _legend_below(fig, height=360)
                    st.plotly_chart(_style(fig), width="stretch")

        # ---------------------------------------------- produção PV: destino e serviços de sistema
        _pvv = [x for x in res.variants if x.variant.pv_kwp > 0]
        if _pvv:
            st.subheader(T("Produção PV: destino e serviços de sistema"))
            _pn = [x.variant.name for x in _pvv]
            vname_p = st.selectbox(T("Variante     "), _pn, index=_pn.index(best["Variante"]) if best["Variante"] in _pn else 0,
                                   key="pv_pick")
            rp = next(x for x in _pvv if x.variant.name == vname_p)
            c1, c2 = st.columns([1, 1])
            pvs = pv_split(rp.dispatch_y1, res.config)
            if pvs is not None:
                with c1:
                    st.markdown("**" + T("Destino da produção PV") + "**")
                    st.dataframe(TD(pvs.rename(index=T)), width="stretch",
                                 column_config={T("MWh no 1.º ano"): st.column_config.NumberColumn(format="%.0f"),
                                                T("% da produção PV"): st.column_config.NumberColumn(format="%.1f%%")})
                    _cc = curtail_caption(rp.dispatch_y1, T)
                    if _cc:
                        st.caption(_cc)
            pss = pv_ss_split(rp.dispatch_y1, res.config) if res.config.pv_ss is not None else None
            with c2:
                st.markdown("**" + T("Participação do PV em serviços de sistema") + "**")
                if pss is not None and (res.config.afrr or res.config.mfrr):
                    st.dataframe(TD(pss.rename(index=T)), width="stretch",
                                 column_config={T("MW·h no 1.º ano"): st.column_config.NumberColumn(format="%.0f"),
                                                T("% da produção PV"): st.column_config.NumberColumn(format="%.1f%%"),
                                                T("Energia ativada a descer (MWh)"): st.column_config.NumberColumn(format="%.0f")})
                    st.caption(T("O PV oferece banda a descer: quando ativada, reduz a produção. O PV não oferece reserva a subir."))
                else:
                    st.caption(T("O PV não participa em serviços de sistema (ver separador Mercados)."))

        st.subheader(T("Relatório e exportação"))
        _names = [x.variant.name for x in res.variants]
        c1, c2, c3 = st.columns([2, 1, 1], vertical_alignment="bottom")
        with c1:
            vname_r = st.selectbox(T("Variante do relatório"), _names, index=_names.index(best["Variante"]), key="rep_pick")
        _mc = st.session_state.get("mc_last")
        _mc = _mc[2] if _mc and _mc[0] == id(res) and _mc[1] == vname_r else None
        _rk = (id(res), vname_r, _lang, id(_mc) if _mc else None, s_pct, c_pct)
        if st.session_state.get("rep_key") != _rk:
            with st.spinner(T("A preparar o relatório...")):
                _rb = io.BytesIO()
                to_docx(res, vname_r, _rb, price_scen=_mc, sens_pct=s_pct, capex_pct=c_pct)
            st.session_state["rep_key"], st.session_state["rep_doc"] = _rk, _rb.getvalue()
        with c2:
            st.download_button(T("Descarregar relatório (Word)"), st.session_state["rep_doc"],
                               file_name=lib.safe_name(f"{res.config.name} {vname_r} {T('relatorio')}")[:-5] + ".docx",
                               mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        buf = io.BytesIO()
        to_excel(res, buf)
        with c3:
            st.download_button(T("Descarregar investment case (Excel)"), translate_xlsx(buf.getvalue()),
                               file_name=f"{res.config.name}_investment_case.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.caption(T("O relatório Word inclui os cenários P90 / P50 / P10 se os correres antes para a mesma variante."))

with tab_res:
    st.divider()
    st.subheader(T("Spread do mercado diário (horas mais caras vs mais baratas)"))
    st.caption(T("Spread de cada dia = média dos preços das N horas mais caras menos média das N horas mais baratas "
                 "do mercado diário OMIE, com preços de 15 minutos. É a definição do indicador diário de spread que o "
                 "OMIE publica desde agosto de 2026 para Portugal e Espanha (durações de 1, 2 e 4 horas), base dos "
                 "futuros de spread do OMIP. Mostra o valor teórico que uma bateria de N horas pode captar com um "
                 "ciclo por dia, antes de perdas."))
    _sp_on = st.toggle(T("Calcular o spread do mercado diário"), value=st.session_state.get("_sp_on", False))
    st.session_state["_sp_on"] = _sp_on
    if _sp_on:
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            sp_zone = st.radio(T("Zona do mercado diário"), ["PT", "ES"], horizontal=True,
                               format_func=lambda z: T("Portugal") if z == "PT" else T("Espanha"))
        with s2:
            sp_h = st.selectbox(T("Horas mais caras / mais baratas (N)"), [1, 2, 3, 4, 6, 8], index=3,
                                help=T("O OMIE publica o indicador para 1, 2 e 4 horas. Use a duração da bateria."))
        with s3:
            sp_m = st.radio(T("Escolha das horas"), spr.METHODS, format_func=T,
                            help=T("Não consecutivos: os quartos de hora mais caros e mais baratos do dia, em qualquer "
                                   "ordem. Consecutivos: o bloco contínuo de N horas mais caro e o mais barato."))
        with s4:
            sp_y = st.number_input(T("Anos de histórico"), min_value=1, max_value=4, value=1, step=1,
                                   help=T("Períodos de 12 meses que terminam na data dos preços OMIE do passo 3."))

        @st.cache_data(show_spinner=False)
        def _sp_prices(zone, start, end):
            return day_ahead_prices(start, end, cache_dir=CACHE, zone=zone)

        _parts = []
        try:
            with st.spinner(T("A obter os preços do mercado diário...")):
                for _k in range(int(sp_y)):
                    _e = (pd.Timestamp(p_end) - pd.DateOffset(years=_k)).date()
                    _s = (pd.Timestamp(_e) - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date()
                    _parts.append(_sp_prices(sp_zone, _s, _e))
        except Exception as e:  # noqa: BLE001
            st.error(T("Não foi possível obter os preços do OMIE: {e}").format(e=e))
        if _parts:
            _pr = pd.concat(_parts[::-1]).sort_index()
            _pr = _pr[~_pr.index.duplicated()]
            sp_d = spr.daily_spread(_pr, hours=sp_h, method=sp_m)
            sp_st = spr.stats(sp_d)
            k1, k2, k3, k4 = st.columns(4)
            k1.metric(T("Spread médio"), f"{sp_st['Spread médio (EUR/MWh)']:,.1f} EUR/MWh")
            k2.metric(T("P10 / P90"), f"{sp_st['P10 (EUR/MWh)']:,.0f} / {sp_st['P90 (EUR/MWh)']:,.0f}")
            k3.metric(T("Mínimo / máximo"), f"{sp_st['Mínimo (EUR/MWh)']:,.0f} / {sp_st['Máximo (EUR/MWh)']:,.0f}")
            k4.metric(T("Valor teórico por MW (1 ciclo/dia)"),
                      f"{sp_st['Spread médio (EUR/MWh)'] * sp_h * 365:,.0f} EUR/MW/{T('ano')}",
                      help=T("Spread médio x N horas x 365 dias, por MW de potência, sem perdas nem limites de "
                             "ciclos. Serve de teto para a arbitragem no mercado diário."))
            c1, c2 = st.columns(2)
            with c1:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=sp_d.index, y=sp_d[spr.COLS[2]], name=T("Spread diário"),
                                         line=dict(color=BRAND["accent"], width=1)))
                fig.add_trace(go.Scatter(x=sp_d.index, y=sp_d[spr.COLS[2]].rolling(30, min_periods=1).mean(),
                                         name=T("Média móvel de 30 dias"), line=dict(color=BRAND["primary"], width=3)))
                fig.update_layout(yaxis_title="EUR/MWh")
                _legend_below(fig, height=360)
                st.plotly_chart(_style(fig), width="stretch")
            sp_mo = spr.monthly_summary(sp_d)
            with c2:
                fig = go.Figure()
                fig.add_trace(go.Bar(x=sp_mo.index, y=sp_mo["Spread médio (EUR/MWh)"], name=T("Spread médio do mês"),
                                     marker_color=BRAND["primary"]))
                fig.add_trace(go.Scatter(x=sp_mo.index, y=sp_mo["Spread máximo (EUR/MWh)"], name=T("Máximo"),
                                         mode="markers", marker=dict(color="#F2C14E")))
                fig.add_trace(go.Scatter(x=sp_mo.index, y=sp_mo["Spread mínimo (EUR/MWh)"], name=T("Mínimo"),
                                         mode="markers", marker=dict(color="#9AA79A")))
                fig.update_layout(yaxis_title="EUR/MWh")
                _legend_below(fig, height=360)
                st.plotly_chart(_style(fig), width="stretch")
            sp_yr = sp_d[spr.COLS[2]].groupby(sp_d.index.year).agg(["mean", "median", "min", "max", "count"])
            sp_yr.columns = ["Spread médio (EUR/MWh)", "Mediana (EUR/MWh)", "Spread mínimo (EUR/MWh)",
                             "Spread máximo (EUR/MWh)", "Dias"]
            sp_yr.index.name = "Ano"
            _f1 = {c: "{:,.1f}" for c in sp_mo.columns if c != "Dias"}
            c1, c2 = st.columns([3, 2])
            with c1:
                st.markdown(T("**Por mês**"))
                st.dataframe(TD(sp_mo).style.format(TF(_f1)), width="stretch")
            with c2:
                st.markdown(T("**Por ano civil**"))
                st.dataframe(TD(sp_yr).style.format(TF({c: "{:,.1f}" for c in sp_yr.columns if c != "Dias"})),
                             width="stretch")
                st.caption(T("Anos incompletos mostram só os dias carregados (coluna Dias)."))

            _res = st.session_state.get("result")
            _bat = [x for x in (_res.variants if _res else []) if x.variant.bess_kw > 0 and x.variant.bess_kwh > 0]
            if _bat and sp_zone == "PT":
                st.markdown(T("**Bateria: spread realizado face ao spread teórico** (simulação atual, mercado diário PT)"))
                _vn = st.selectbox(T("Variante com bateria"), [x.variant.name for x in _bat], key="sp_var")
                _rv = next(x for x in _bat if x.variant.name == _vn)
                _dur = _rv.variant.bess_kwh / _rv.variant.bess_kw
                _th = spr.monthly_summary(spr.daily_spread(_rv.dispatch_y1["da_price"], hours=_dur, method=sp_m))
                _cap = spr.battery_capture(_rv.dispatch_y1)
                cmp_ = _cap.join(_th[["Spread médio (EUR/MWh)"]].rename(
                    columns={"Spread médio (EUR/MWh)": "Spread teórico (EUR/MWh)"}), how="outer")
                cmp_["Captura (%)"] = cmp_["Spread realizado (EUR/MWh)"] / cmp_["Spread teórico (EUR/MWh)"] * 100
                st.caption(T("Spread teórico com N = duração da bateria ({h:.1f} h). Spread realizado = preço médio do "
                             "mercado diário nas descargas menos preço médio nas cargas, ponderados pela energia. Fica "
                             "abaixo do teórico por causa do limite de ciclos, do estado de carga, das reservas (aFRR/mFRR) "
                             "e do PV a carregar a bateria.").format(h=_dur))
                st.dataframe(TD(cmp_).style.format(TF({c: ("{:,.0f}" if c in ("Energia descarregada (MWh)", "Captura (%)")
                                                         else "{:,.1f}") for c in cmp_.columns}), na_rep=""),
                             width="stretch")
                fig = go.Figure()
                fig.add_trace(go.Bar(x=cmp_.index, y=cmp_["Spread teórico (EUR/MWh)"], name=T("Spread teórico"),
                                     marker_color=BRAND["dark"]))
                fig.add_trace(go.Bar(x=cmp_.index, y=cmp_["Spread realizado (EUR/MWh)"], name=T("Spread realizado pela bateria"),
                                     marker_color=BRAND["primary"]))
                fig.update_layout(barmode="group", yaxis_title="EUR/MWh")
                _legend_below(fig, height=340)
                st.plotly_chart(_style(fig), width="stretch")
            elif _bat:
                st.caption(T("A comparação com a bateria usa a zona Portugal (a da simulação)."))

            _xb = io.BytesIO()
            with pd.ExcelWriter(_xb, engine="openpyxl") as _w:
                sp_d.to_excel(_w, sheet_name="Diário")
                sp_mo.to_excel(_w, sheet_name="Mensal")
                sp_yr.to_excel(_w, sheet_name="Anual")
            st.download_button(T("Descarregar spread (Excel)"), translate_xlsx(_xb.getvalue()),
                               file_name=f"GridForce_spread_{sp_zone}_{sp_h}h.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

st.divider()
_cv1, _cv2 = st.columns([1, 3])
with _cv1:
    st.caption(f"GridForce v{VERSION} ({VERSION_DATE}) · {T('Qualidade') if QA else T('Produção')}")
with _cv2:
    with st.expander(T("Histórico de versões")):
        _cl = Path(__file__).parent / "CHANGELOG.md"
        if _cl.exists():
            st.markdown(_cl.read_text(encoding="utf-8").split("\n", 1)[1])
