"""Tradução da interface (português -> inglês).

O português é a língua de origem: os ficheiros de projeto, os nomes internos e as chaves dos
resultados ficam sempre em português. Só o que se mostra no ecrã (e nos Excel descarregados)
é traduzido, por isso trocar de língua não altera nenhum projeto guardado.
"""
from __future__ import annotations

import io
import re

import pandas as pd

LANG = "pt"


def set_lang(lang: str) -> None:
    global LANG
    LANG = "en" if str(lang).lower().startswith("en") else "pt"


def T(s):
    """Traduz um texto (ou devolve-o como está se não houver tradução ou se a língua for português)."""
    if not isinstance(s, str):
        return s
    if LANG == "pt":
        return PT.get(s, s)
    if s in EN:
        return EN[s]
    # "Nome: detalhe" (ex.: chaves de auditoria com o nome da variante)
    if ": " in s:
        a, b = s.split(": ", 1)
        if a in EN:
            return f"{EN[a]}: {b}"
    # "Fator ±20%" do gráfico de sensibilidades
    m = re.match(r"^(.*) (±\d+%)$", s)
    if m and m.group(1) in EN:
        return f"{EN[m.group(1)]} {m.group(2)}"
    # nomes de folhas Excel "Anual X" / "Despacho X"
    for pt, en in (("Anual ", "Annual "), ("Despacho ", "Dispatch ")):
        if s.startswith(pt):
            return en + s[len(pt):]
    # "Preços de 11/2025 a 10/2026"
    m = re.match(r"^(\d\d/\d{4}) a (\d\d/\d{4})$", s)
    if m:
        return f"{m.group(1)} to {m.group(2)}"
    return s


# Partes dos valores da auditoria e dos avisos de dados, que o motor escreve sempre em português
_AUDIT = [
    (r"^(\d{4}-\d\d-\d\d) a (\d{4}-\d\d-\d\d) \((\d+) intervalos de 15 min\)$", r"\1 to \2 (\3 intervals of 15 min)"),
    (r"^(ERSE TAR \d+), nível ", r"\1, voltage level "),
    (r"^sem tarifas$", "no tariffs"),
    (r"^perfeita \(limite superior económico\), janelas de (\d+) dias?$", r"perfect (economic upper bound), \1-day windows"),
    (r"^perfeita \(limite superior económico\), dia a dia$", "perfect (economic upper bound), day by day"),
    (r"^Ficheiro carregado: (.*) MWh/ano para (.*), escalado pelo kWp de cada variante$",
     r"Uploaded file: \1 MWh/year for \2, scaled by the kWp of each variant"),
    (r"A ENTSO-E não respondeu; usados os preços (.*?) guardados de (\S+) a (\S+), alinhados por semana\.",
     r"ENTSO-E did not respond; stored \1 prices from \2 to \3 were used, aligned by week."),
]


def TA(s):
    """Traduz um valor da auditoria da execução ou um aviso de dados (texto com números e datas no meio)."""
    if LANG == "pt" or not isinstance(s, str):
        return s
    m = re.match(r"^PVGIS, (.*), perdas (\S+%)$", s)
    if m:
        return f"PVGIS, {T(m.group(1))}, losses {m.group(2)}"
    for pat, rep in _AUDIT:
        s = re.sub(pat, rep, s)
    return T(s)


def TP(msg: str) -> str:
    """Mensagens de progresso do motor ("Variante: ano 2029")."""
    return msg if LANG == "pt" else msg.replace(": ano ", ": year ").replace("Preços de ", "Prices ").replace(
        "Cenários concluídos", "Scenarios done")


def TF(fmt: dict) -> dict:
    """Traduz as chaves de um dicionário de formatos de colunas."""
    return {T(k): v for k, v in fmt.items()}


def TD(df):
    """Cópia de uma tabela com colunas e índice traduzidos."""
    if LANG == "pt":
        return df
    out = df.copy()
    out.columns = [T(c) for c in out.columns]
    if not pd.api.types.is_numeric_dtype(out.index):
        out.index = [T(i) if isinstance(i, str) else i for i in out.index]
    return out


def translate_xlsx(data: bytes) -> bytes:
    """Traduz os textos e os nomes das folhas de um Excel gerado pela GridForce."""
    if LANG == "pt":
        return data
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    for ws in wb.worksheets:
        ws.title = T(ws.title)[:31]
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    c.value = TA(c.value)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# Nomes mostrados em português diferentes do valor guardado nos projetos (o valor guardado não muda,
# para os projetos antigos continuarem a abrir)
PT = {
    "Perfil tipo de centro comercial": "Perfil tipo C&I",
    "Carregar diagrama de carga (CSV)": "Carregar diagrama de carga (Excel ou CSV)",
}

EN = {
    # ambientes e versões
    "Palavra-passe": "Password", "Palavra-passe errada.": "Wrong password.",
    "AMBIENTE DE QUALIDADE (testes). Os resultados e projetos daqui não são os de Produção.":
        "QUALITY ENVIRONMENT (testing). Results and projects here are not the Production ones.",
    "Qualidade": "Quality", "Produção": "Production", "Histórico de versões": "Version history",
    # cabeçalho e biblioteca
    "Dimensionamento e simulação de PV e baterias em Portugal: autoconsumo, mercados diário e intradiário OMIE e serviços de sistema (aFRR, mFRR).":
        "Sizing and simulation of PV and batteries in Portugal: self-consumption, OMIE day-ahead and intraday markets and balancing services (aFRR, mFRR).",
    "Biblioteca de projetos": "Project library",
    "Projetos guardados e partilhados com a equipa. Não se perdem ao atualizar a página.":
        "Projects saved and shared with the team. They are kept when the page is refreshed.",
    "A biblioteca partilhada ainda não está ligada: os projetos guardados aqui só duram até a aplicação reiniciar.":
        "The shared library is not connected yet: projects saved here only last until the app restarts.",
    "Não foi possível ler a biblioteca: {e}": "Could not read the library: {e}",
    "A chave de acesso à biblioteca expira dentro de {d} dias. Crie uma nova no GitHub (GridForce biblioteca, Regenerate token) e atualize-a nos Secrets do Streamlit.":
        "The library access key expires in {d} days. Create a new one on GitHub (GridForce biblioteca, Regenerate token) and update it in the Streamlit Secrets.",
    "Projetos da biblioteca a abrir": "Library projects to open",
    "Selecionar todos": "Select all",
    "{fn}: não foi possível abrir ({e})": "{fn}: could not open ({e})",
    "Ou carregar ficheiros de projeto (.json) do computador": "Or upload project files (.json) from your computer",
    "{fn}: ficheiro inválido ({e})": "{fn}: invalid file ({e})",
    "Guardar {n} ficheiro(s) carregado(s) na biblioteca": "Save {n} uploaded file(s) to the library",
    "Guardado na biblioteca.": "Saved to the library.",
    "Não foi possível guardar: {e}": "Could not save: {e}",
    "Apagar da biblioteca": "Delete from library",
    "Apaga os projetos selecionados acima. Não se pode desfazer.": "Deletes the projects selected above. This cannot be undone.",
    "Apagar {n} projeto(s)": "Delete {n} project(s)",
    "Projeto a mostrar nos separadores": "Project shown in the tabs",
    "{n} projeto(s) carregado(s). Os separadores mostram: {p}.": "{n} project(s) loaded. The tabs show: {p}.",
    "Correr os {n} projetos": "Run the {n} projects",
    "A preparar...": "Preparing...",
    "{nm}: a simulação falhou ({e})": "{nm}: the simulation failed ({e})",
    "Concluído": "Done",
    "Resultados no separador 5.": "Results in tab 5.",
    # separadores
    "1. Local e consumo": "1. Site and load", "2. PV e bateria": "2. PV and battery",
    "3. Mercados, tarifas e finanças": "3. Markets, tariffs and finance", "4. Variantes": "4. Variants",
    "5. Resultados": "5. Results",
    "Passos do projeto": "Project steps",
    # separador 1
    "Nome do projeto": "Project name", "Latitude": "Latitude", "Longitude": "Longitude",
    "Consumo do local": "Site load", "Perfil tipo de centro comercial": "Typical C&I profile",
    "Carregar diagrama de carga (CSV)": "Upload load profile (Excel or CSV)",
    "Sem consumo (parque de produção e armazenamento)": "No load (generation and storage park)",
    "Consumo anual (MWh)": "Annual consumption (MWh)",
    # modelo do diagrama de carga
    "Para evitar erros de formato, descarregue o modelo Excel, preencha a coluna amarela e carregue-o aqui. Também aceita CSV.":
        "To avoid format errors, download the Excel template, fill in the yellow column and upload it here. CSV is also accepted.",
    "Modelo horário (8 760 h)": "Hourly template (8,760 h)",
    "Modelo quarto-horário (35 040 x 15 min)": "Quarter-hourly template (35,040 x 15 min)",
    "GridForce_modelo_consumo_horario": "GridForce_load_template_hourly",
    "GridForce_modelo_consumo_15min": "GridForce_load_template_15min",
    "Excel (modelo) ou CSV com uma coluna de potência em kW (8 760 horas ou 35 040 quartos de hora)":
        "Excel (template) or CSV with one power column in kW (8,760 hours or 35,040 quarter-hours)",
    "hora": "hour", "quarto de hora": "quarter-hour", "Instruções": "Instructions",
    "Data": "Date", "Intervalo": "Interval", "Potência média (kW)": "Average power (kW)",
    "Escreva um número igual ou superior a 0 (potência média em kW).": "Enter a number of 0 or more (average power in kW).",
    "Consumo anual resultante (MWh):": "Resulting annual consumption (MWh):",
    "GridForce: modelo de diagrama de carga": "GridForce: load profile template",
    "1. Na folha Consumo, preencha só a coluna amarela, uma linha por {per} ({n} linhas, de 1 de janeiro a 31 de dezembro). A data e o intervalo já estão escritos: não apague nem acrescente linhas.":
        "1. In the Consumption sheet, fill in only the yellow column, one row per {per} ({n} rows, 1 January to 31 December). Date and interval are already filled in: do not delete or add rows.",
    "2. O valor é a potência média consumida no intervalo, em kW. Num ficheiro horário é igual aos kWh dessa hora. Num ficheiro de 15 min é igual aos kWh do quarto de hora x 4.":
        "2. The value is the average power consumed in the interval, in kW. In an hourly file it equals the kWh of that hour. In a 15-min file it equals the kWh of the quarter-hour x 4.",
    "3. Pode colar os valores a partir de outro Excel (Colar especial > Valores). Vírgula ou ponto decimal são indiferentes. Não use valores negativos.":
        "3. You can paste values from another workbook (Paste special > Values). Decimal comma or point both work. Do not use negative values.",
    "4. O ano do modelo é só indicativo: os valores são aplicados a todos os anos da simulação. A mudança de hora pode ser ignorada.":
        "4. The template year is only indicative: the values are applied to every simulation year. Daylight saving changes can be ignored.",
    "5. Grave como .xlsx e carregue o ficheiro no separador 1 da GridForce (Carregar diagrama de carga). A aplicação confirma o número de intervalos, o consumo anual e a ponta, e avisa se houver valores vazios ou negativos.":
        "5. Save as .xlsx and upload the file in GridForce tab 1 (Upload load profile). The app confirms the number of intervals, annual consumption and peak, and warns about empty or negative values.",
    "O ficheiro está vazio.": "The file is empty.",
    "Não encontrei nenhuma coluna com números no ficheiro. Se usou o modelo, confirme que preencheu a coluna de consumo.":
        "No numeric column found in the file. If you used the template, check that the consumption column is filled in.",
    "Não consegui abrir o ficheiro Excel. Confirme que é um .xlsx sem palavra-passe.":
        "Could not open the Excel file. Check that it is an .xlsx without a password.",
    "CSV com uma coluna de potência em kW (35 040 linhas de 15 min ou 8 760 horárias)":
        "CSV with one power column in kW (35,040 rows of 15 min or 8,760 hourly)",
    "A usar o diagrama de carga guardado no projeto ({x} MWh/ano).": "Using the load profile saved in the project ({x} MWh/year).",
    "{n} intervalos, {e} MWh/ano, ponta {p} kW": "{n} intervals, {e} MWh/year, peak {p} kW",
    # produção PV de ficheiro externo (PVsol, PVsyst...)
    "Origem da produção PV": "PV production source",
    "PVGIS (calculada pela GridForce)": "PVGIS (calculated by GridForce)",
    "Ficheiro de produção (PVsol, PVsyst...)": "Production file (PVsol, PVsyst...)",
    "PVGIS: a GridForce calcula a produção para a localização, montagem, inclinação e azimute indicados. Ficheiro: para sistemas complexos (várias orientações, sombreamentos), carregue a produção horária ou de 15 min calculada no PVsol, PVsyst ou outra ferramenta.":
        "PVGIS: GridForce calculates production for the given location, mounting, tilt and azimuth. File: for complex systems (several orientations, shading), upload the hourly or 15-min production calculated in PVsol, PVsyst or another tool.",
    "Produção AC do sistema (depois de todas as perdas e do inversor), uma linha por hora (8 760) ou por quarto de hora (35 040), de 1 de janeiro a 31 de dezembro. Aceita o CSV exportado pela ferramenta ou o modelo Excel.":
        "AC production of the system (after all losses and the inverter), one row per hour (8,760) or per quarter-hour (35,040), from 1 January to 31 December. Accepts the CSV exported by the tool or the Excel template.",
    "Modelo PV horário (8 760 h)": "Hourly PV template (8,760 h)",
    "Modelo PV quarto-horário (35 040 x 15 min)": "Quarter-hourly PV template (35,040 x 15 min)",
    "GridForce_modelo_producao_PV_horario": "GridForce_PV_production_template_hourly",
    "GridForce_modelo_producao_PV_15min": "GridForce_PV_production_template_15min",
    "Unidade dos valores do ficheiro": "Unit of the file values",
    "kWh por intervalo": "kWh per interval", "kW (potência média)": "kW (average power)",
    "Wh por intervalo": "Wh per interval", "W (potência média)": "W (average power)",
    "MWh por intervalo": "MWh per interval",
    "O PVsol e o PVsyst exportam normalmente energia por intervalo (kWh). Num ficheiro horário, kWh e kW dão o mesmo; num de 15 min, kWh x 4 = kW.":
        "PVsol and PVsyst usually export energy per interval (kWh). In an hourly file kWh and kW are the same; in a 15-min file kWh x 4 = kW.",
    "Potência PV do ficheiro (kWp)": "PV capacity of the file (kWp)",
    "Potência de pico do sistema simulado no PVsol. A produção é dividida por este valor e multiplicada pelo kWp de cada variante, por isso pode comparar variantes com outra potência. 0 = a maior potência PV das variantes.":
        "Peak capacity of the system simulated in PVsol. Production is divided by this value and multiplied by the kWp of each variant, so variants with other capacities can be compared. 0 = the largest PV capacity of the variants.",
    "Excel ou CSV com a produção PV (8 760 horas ou 35 040 quartos de hora)":
        "Excel or CSV with PV production (8,760 hours or 35,040 quarter-hours)",
    "A usar a produção PV guardada no projeto ({x} MWh/ano).": "Using the PV production saved in the project ({x} MWh/year).",
    "{n} valores de {s} min, {e} MWh/ano, máximo {p} kW": "{n} values of {s} min, {e} MWh/year, maximum {p} kW",
    "Produção específica: {y} kWh/kWp por ano.": "Specific yield: {y} kWh/kWp per year.",
    "A produção específica está fora do habitual em Portugal (cerca de 1 300 a 2 100 kWh/kWp). Confirme a unidade dos valores e a potência de pico.":
        "The specific yield is outside the usual range in Portugal (about 1,300 to 2,100 kWh/kWp). Check the unit of the values and the peak capacity.",
    "Com produção de ficheiro, só serve para mostrar a potência AC: a produção carregada já vem limitada pelo inversor.":
        "With a production file this is only used to show the AC power: the uploaded production is already limited by the inverter.",
    "Produção do ficheiro: {e} MWh/ano para {k} kWp ({y} kWh/kWp). Cada variante usa esta produção x (kWp da variante / {k} kWp).":
        "File production: {e} MWh/year for {k} kWp ({y} kWh/kWp). Each variant uses this production x (variant kWp / {k} kWp).",
    "Ficheiro de produção PV (separador 2)": "PV production file (tab 2)",
    "Falta a potência de pico (kWp) do sistema simulado no ficheiro de produção PV.":
        "The peak capacity (kWp) of the system simulated in the PV production file is missing.",
    "Não encontrei nenhuma coluna com números no ficheiro de produção PV.": "No numeric column found in the PV production file.",
    "Produção (kWh)": "Production (kWh)",
    "Escreva um número igual ou superior a 0 (energia produzida no intervalo, em kWh).":
        "Enter a number of 0 or more (energy produced in the interval, in kWh).",
    "Produção anual resultante (MWh):": "Resulting annual production (MWh):",
    "GridForce: modelo de produção PV": "GridForce: PV production template",
    "1. Na folha Produção PV, preencha só a coluna amarela com a energia AC produzida pelo sistema em cada {per} ({n} linhas, de 1 de janeiro a 31 de dezembro), tal como sai do PVsol, PVsyst ou outra ferramenta.":
        "1. In the PV production sheet, fill in only the yellow column with the AC energy produced by the system in each {per} ({n} rows, 1 January to 31 December), as exported by PVsol, PVsyst or another tool.",
    "2. Os valores são kWh por intervalo. Na GridForce pode escolher outra unidade (kW, W, Wh, MWh) ao carregar o ficheiro.":
        "2. Values are kWh per interval. In GridForce you can choose another unit (kW, W, Wh, MWh) when uploading the file.",
    "3. Indique na GridForce a potência de pico (kWp) do sistema simulado: a produção é escalada para o kWp de cada variante.":
        "3. Enter in GridForce the peak capacity (kWp) of the simulated system: production is scaled to the kWp of each variant.",
    "4. Também pode carregar diretamente o CSV exportado pela ferramenta: a GridForce usa a última coluna com números e, se a primeira coluna tiver datas, coloca os valores nas datas certas.":
        "4. You can also upload the CSV exported by the tool directly: GridForce uses the last numeric column and, if the first column has dates, places the values on the right dates.",
    "Produção PV": "PV production", "Produção do ficheiro": "File production",
    "Produção específica (kWh/kWp)": "Specific yield (kWh/kWp)",
    "Produção fotovoltaica carregada de um ficheiro calculado noutra ferramenta (ex.: PVsol), escalada pela potência de pico de cada variante.":
        "PV production uploaded from a file calculated in another tool (e.g. PVsol), scaled by the peak capacity of each variant.",
    "Limite de importação (kW, 0 = sem limite)": "Import limit (kW, 0 = no limit)",
    "Limite de injeção na rede (kW, 0 = sem limite)": "Export limit (kW, 0 = no limit)",
    # separador 2
    "PV": "PV", "Inclinação (°)": "Tilt (°)", "Azimute (°, 180 = sul)": "Azimuth (°, 180 = south)",
    "Perdas do sistema (%)": "System losses (%)", "Rácio DC/AC do inversor": "Inverter DC/AC ratio",
    "Degradação anual (%)": "Annual degradation (%)", "Capex PV (EUR/kWp)": "PV capex (EUR/kWp)",
    "Opex PV (EUR/kWp/ano)": "PV opex (EUR/kWp/year)", "Bateria": "Battery",
    "Eficiência round-trip (%)": "Round-trip efficiency (%)", "Janela de SOC (%)": "SOC window (%)",
    "Perda de capacidade anual (%)": "Annual capacity loss (%)",
    "Custo de desgaste (EUR/MWh descarregado)": "Wear cost (EUR/MWh discharged)",
    "Máximo de ciclos por dia (0 = sem limite)": "Maximum cycles per day (0 = no limit)",
    "Média por semana, contando também a energia das ativações aFRR/mFRR. Garantias típicas: 1 a 2 ciclos por dia.":
        "Weekly average, including aFRR/mFRR activation energy. Typical warranties: 1 to 2 cycles per day.",
    "Capex bateria (EUR/kWh)": "Battery capex (EUR/kWh)", "Opex bateria (EUR/kWh/ano)": "Battery opex (EUR/kWh/year)",
    "Mais parâmetros da bateria": "More battery parameters",
    "Eficiência de carga (%, 0 = usar a round-trip)": "Charge efficiency (%, 0 = use round-trip)",
    "Eficiência de descarga (%, 0 = usar a round-trip)": "Discharge efficiency (%, 0 = use round-trip)",
    "Disponibilidade técnica (%)": "Technical availability (%)",
    "Consumos auxiliares (kW por MW de bateria)": "Auxiliary consumption (kW per MW of battery)",
    "AVAC, controlo, transformador. Típico: 5 a 15 kW/MW.": "HVAC, controls, transformer. Typical: 5 to 15 kW/MW.",
    "Degradação, fim de vida e substituições": "Degradation, end of life and replacements",
    "Linear (% por ano)": "Linear (% per year)", "Por ciclos e calendário": "Cycles and calendar",
    "Modelo de degradação": "Degradation model",
    "Linear usa a 'Perda de capacidade anual'. Por ciclos soma a perda de calendário e a perda por ciclo equivalente, com os ciclos que a simulação faz.":
        "Linear uses the 'Annual capacity loss'. Cycles and calendar adds the calendar loss and the loss per equivalent cycle, using the cycles from the simulation.",
    "Perda por calendário (%/ano)": "Calendar loss (%/year)",
    "Perda por ciclo equivalente (%)": "Loss per equivalent cycle (%)",
    "Fim de vida (% da capacidade inicial)": "End of life (% of initial capacity)",
    "Repor capacidade no fim de vida (augmentation)": "Restore capacity at end of life (augmentation)",
    "Custo da reposição (EUR por kWh reposto)": "Augmentation cost (EUR per kWh restored)",
    "Ano de substituição do PCS (0 = não)": "PCS replacement year (0 = none)",
    "Custo da substituição do PCS (EUR/kW)": "PCS replacement cost (EUR/kW)",
    # separador 3
    "Mercados": "Markets", "Preços OMIE: últimos 12 meses até": "OMIE prices: 12 months up to",
    "Arbitragem no mercado diário (carregar da rede para vender)": "Day-ahead arbitrage (charge from the grid to sell)",
    "Banda de regulação secundária (aFRR)": "Secondary reserve (aFRR)",
    "Precisa da chave ENTSO-E (variável ENTSOE_TOKEN).": "Needs the ENTSO-E key (ENTSOE_TOKEN variable).",
    "Taxa de ativação aFRR (%)": "aFRR activation rate (%)", "Duração mínima da reserva (h)": "Minimum reserve duration (h)",
    "Ofertas aceites (%)": "Accepted bids (%)",
    "Percentagem das horas em que a oferta de reserva é aceite. A GridCog usa 50%.":
        "Share of hours in which the reserve bid is accepted. GridCog uses 50%.",
    "Ajuste dos preços de capacidade aFRR (%)": "aFRR capacity price adjustment (%)",
    "100% = preços da ENTSO-E dos últimos 12 meses. Ex.: 300% para usar preços 3 vezes maiores.":
        "100% = ENTSO-E prices of the last 12 months. E.g. 300% to use prices 3 times higher.",
    "Mercado intradiário contínuo": "Continuous intraday market",
    "A bateria compra e vende ao melhor preço entre o diário e o intradiário (OMIE).":
        "The battery buys and sells at the better price of day-ahead and intraday (OMIE).",
    "Vantagem do intradiário capturada (%)": "Intraday advantage captured (%)",
    "Com previsão perfeita, escolher sempre o melhor mercado sobrestima o ganho.":
        "With perfect foresight, always picking the best market overstates the gain.",
    "Reserva de substituição manual (mFRR)": "Manual frequency restoration reserve (mFRR)",
    "Só energia ativada, a preços da ENTSO-E. Precisa da chave ENTSOE_TOKEN.":
        "Activated energy only, at ENTSO-E prices. Needs the ENTSOE_TOKEN key.",
    "Ativação mFRR a subir (%)": "mFRR upward activation (%)", "Ativação mFRR a descer (%)": "mFRR downward activation (%)",
    "Tarifas": "Tariffs", "Nível de tensão (tarifa de acesso ERSE)": "Voltage level (ERSE network tariff)",
    "Sem tarifas de acesso": "No network tariffs",
    "Outros custos na compra (EUR/MWh)": "Other purchase costs (EUR/MWh)",
    "Margem do comercializador, CIEG, imposto especial de consumo, etc.": "Supplier margin, CIEG, excise duty, etc.",
    "Comissão na venda (EUR/MWh)": "Sales fee (EUR/MWh)", "Venda da energia PV injetada": "Sale of exported PV energy",
    "Mercado diário OMIE": "OMIE day-ahead market", "Preço fixo (PPA)": "Fixed price (PPA)",
    "Com preço fixo, a energia PV injetada diretamente é paga a esse preço; a bateria continua a vender no mercado.":
        "With a fixed price, PV energy exported directly is paid at that price; the battery still sells in the market.",
    "Preço fixo no 1.º ano (EUR/MWh)": "Fixed price in year 1 (EUR/MWh)",
    "Aumento anual do preço fixo (EUR/MWh por ano)": "Annual increase of the fixed price (EUR/MWh per year)",
    "Finanças": "Finance", "Ano de início": "Start year", "Duração (anos)": "Lifetime (years)",
    "Taxa de desconto (%)": "Discount rate (%)",
    "Modo rápido (simula 1.º e último ano e interpola)": "Fast mode (simulates first and last year and interpolates)",
    "Horizonte do despacho": "Dispatch horizon", "Semana (previsão perfeita)": "Week (perfect foresight)",
    "Dia a dia (mais realista)": "Day by day (more realistic)",
    "Dia a dia: a bateria só conhece os preços do dia seguinte, como no mercado diário real, e volta ao estado de carga inicial no fim de cada dia.":
        "Day by day: the battery only knows the next day's prices, as in the real day-ahead market, and returns to its initial state of charge at the end of each day.",
    "Outros custos do projeto": "Other project costs", "Capex adicional (EUR)": "Additional capex (EUR)",
    "Licenciamento, ligação à rede, desenvolvimento...": "Permitting, grid connection, development...",
    "O&M no 1.º ano (EUR/ano)": "O&M in year 1 (EUR/year)", "Crescimento anual do O&M (%)": "Annual O&M growth (%)",
    "Seguro no 1.º ano (EUR/ano)": "Insurance in year 1 (EUR/year)",
    "Variação anual do seguro (% do valor inicial)": "Annual insurance change (% of initial value)",
    "Linear. Ex.: -2 reduz o seguro 2% do valor inicial por ano.": "Linear. E.g. -2 lowers insurance by 2% of the initial value per year.",
    "Comissão do agregador/BSP (% das receitas de serviços de sistema)": "Aggregator/BSP fee (% of balancing revenue)",
    "Escalada anual dos preços de mercado (%)": "Annual market price escalation (%)",
    "Quebra anual dos preços de serviços de sistema (%)": "Annual decline of balancing service prices (%)",
    "Quebra anual dos preços de serviços de sistema": "Annual decline of balancing service prices",
    "Descida composta, por ano, dos preços de aFRR e mFRR (capacidade e ativação), por exemplo pela entrada de mais baterias nestes mercados. Soma-se à escalada anual: com 3% de escalada e 5% de quebra, os serviços de sistema descem cerca de 2% por ano. O 1.º ano fica com os preços atuais.":
        "Compound yearly decline of aFRR and mFRR prices (capacity and activation), e.g. as more batteries enter these markets. It adds to the annual escalation: with 3% escalation and 5% decline, balancing services fall about 2% per year. Year 1 keeps current prices.",
    "Aplica-se a mercados, serviços de sistema e tarifas. O preço fixo (PPA) tem o seu próprio aumento.":
        "Applies to markets, balancing services and tariffs. The fixed price (PPA) has its own increase.",
    "Valor residual no fim (% do capex)": "Residual value at the end (% of capex)",
    "Financiamento e impostos": "Financing and taxes",
    "Com imposto e dívida a zero, o caso é antes de impostos e só com capital próprio (como a GridCog).":
        "With tax and debt at zero, the case is pre-tax and all-equity (as in GridCog).",
    "Imposto sobre lucros, IRC + derrama (%)": "Corporate income tax, IRC + municipal surcharge (%)",
    "Amortização fiscal do capex (anos)": "Tax depreciation of capex (years)", "Dívida (% do capex)": "Debt (% of capex)",
    "Taxa de juro da dívida (%)": "Debt interest rate (%)", "Prazo da dívida (anos)": "Debt tenor (years)",
    "Reembolso": "Repayment", "Prestação constante (anuidade)": "Constant instalment (annuity)",
    "Amortização constante": "Constant principal",
    "DSCR mínimo exigido (0 = sem limite)": "Minimum required DSCR (0 = no limit)",
    "Se definido, a dívida é reduzida até cada ano ter pelo menos este DSCR.":
        "If set, the debt is reduced until every year has at least this DSCR.",
    "Custo do capital próprio (%)": "Cost of equity (%)",
    # separador 4 e botões
    "Cada linha é uma variante a comparar. Adiciona ou apaga linhas à vontade. Se preencheres o capex total, substitui o cálculo por EUR/kWp e EUR/kWh.":
        "Each row is a variant to compare. Add or delete rows freely. If you fill in the total capex, it replaces the EUR/kWp and EUR/kWh calculation.",
    "Variante": "Variant", "Variante ": "Variant ", "Variante  ": "Variant  ", "Capex total (EUR)": "Total capex (EUR)",
    "Correr simulação": "Run simulation", "Guardar projeto na biblioteca": "Save project to library",
    "Guardado como {fn}. Se já existia com este nome, foi substituído.": "Saved as {fn}. If it already existed with this name, it was replaced.",
    "Descarregar projeto (.json)": "Download project (.json)",
    "A preparar dados de mercado e PV...": "Preparing market and PV data...", "Aviso: {a}": "Warning: {a}", "A simulação falhou: {e}": "The simulation failed: {e}",
    # resultados
    "Carteira de projetos": "Project portfolio", "Projeto": "Project", "Capex total": "Total capex",
    "VAL total (NPV)": "Total NPV", "Ganho total 1.º ano": "Total year-1 gain",
    "Descarregar carteira (Excel)": "Download portfolio (Excel)",
    "Para ver gráficos e despacho de um projeto, escolhe-o em cima e carrega em Correr simulação.":
        "To see charts and dispatch for a project, pick it above and press Run simulation.",
    "Preenche os separadores 1 a 4 e carrega em **Correr simulação**.": "Fill in tabs 1 to 4 and press **Run simulation**.",
    "Melhor variante (maior VAL / NPV)": "Best variant (highest NPV)", "VAL (NPV)": "NPV",
    "Valor Atual Líquido, em inglês Net Present Value (NPV), à taxa de desconto do separador 3.":
        "Net Present Value at the discount rate in tab 3.",
    "TIR (IRR)": "IRR", "Payback": "Payback", "anos": "years", "n.d.": "n/a",
    "Resumo das variantes": "Variant summary", "Value stack, 1.º ano, face à base": "Value stack, year 1, vs baseline",
    "Fonte de valor": "Value stream", "Cashflow descontado acumulado": "Cumulative discounted cashflow",
    "Despacho num dia": "Dispatch on one day", "Dia": "Day", "Consumo": "Load", "PV usado": "PV used",
    "Bateria (+descarga / -carga)": "Battery (+discharge / -charge)",
    "Rede, mercado (+import / -export)": "Grid, market (+import / -export)",
    "Rede, PV a preço fixo": "Grid, PV at fixed price", "Reserva aFRR subir": "aFRR upward reserve",
    "Preço OMIE (EUR/MWh)": "OMIE price (EUR/MWh)", "Contas anuais": "Annual accounts",
    "Riscos e sensibilidades": "Risks and sensitivities",
    "Cada fator varia sozinho, com o despacho do caso base. Os outros ficam como no caso base.":
        "Each factor varies on its own, with the base-case dispatch. The others stay as in the base case.",
    "Variação de receitas e opex (%)": "Revenue and opex variation (%)", "Variação do capex (%)": "Capex variation (%)",
    "Fator a descer": "Factor down", "Fator a subir": "Factor up",
    "**Cenários com preços de anos anteriores (P90 / P50 / P10)**": "**Scenarios with prices from previous years (P90 / P50 / P10)**",
    "Simula o 1.º ano com os preços de cada um dos últimos anos e sorteia, para cada ano do projeto, um desses anos. P90 é o valor excedido em 90% dos casos (o mais prudente).":
        "Simulates year 1 with the prices of each of the last years and draws, for each project year, one of those years. P90 is the value exceeded in 90% of cases (the most prudent).",
    "Anos de preços a usar": "Price years to use", "Correr cenários de preços": "Run price scenarios",
    "A simular anos de preços...": "Simulating price years...", "Os cenários falharam: {e}": "The scenarios failed: {e}",
    "Sem dados para {x}": "No data for {x}", "Casos": "Cases",
    "Auditoria da execução": "Run audit", "Valor": "Value", "Energia no 1.º ano": "Energy in year 1", "Base": "Baseline",
    "Descarregar investment case (Excel)": "Download investment case (Excel)",
    # métricas
    "PV (kWp)": "PV (kWp)", "BESS (kWh)": "BESS (kWh)", "BESS (kW)": "BESS (kW)",
    "Capex (EUR)": "Capex (EUR)", "Opex (EUR/ano)": "Opex (EUR/year)", "VAL (EUR)": "NPV (EUR)", "TIR": "IRR",
    "Payback (anos)": "Payback (years)", "Ganho 1.º ano face à base (EUR)": "Year-1 gain vs baseline (EUR)",
    "Autoconsumo PV (%)": "PV self-consumption (%)", "Importação 1.º ano (MWh)": "Year-1 import (MWh)",
    "EBITDA 1.º ano (EUR)": "Year-1 EBITDA (EUR)",
    "Ganho 1.º ano por MW de bateria (EUR/MW)": "Year-1 gain per MW of battery (EUR/MW)",
    "Ciclos por dia (1.º ano)": "Cycles per day (year 1)", "LCOS (EUR/MWh descarregado)": "LCOS (EUR/MWh discharged)",
    "Estado de saúde no fim (%)": "End-of-life state of health (%)",
    "Augmentation e substituições (EUR)": "Augmentation and replacements (EUR)",
    "Custo nivelado do PV e bateria (EUR/MWh PV)": "Levelised cost of PV and battery (EUR/MWh PV)",
    "TIR do projeto após impostos": "Project IRR after tax",
    "VAL do projeto após impostos (EUR)": "Project NPV after tax (EUR)", "Dívida (EUR)": "Debt (EUR)",
    "TIR do acionista": "Equity IRR", "VAL do acionista (EUR)": "Equity NPV (EUR)",
    "DSCR mínimo": "Minimum DSCR", "DSCR médio": "Average DSCR",
    # contas anuais
    "Receitas líquidas face à base": "Net revenue vs baseline", "Opex": "Opex", "EBITDA": "EBITDA", "Capex": "Capex",
    "Augmentation e substituições": "Augmentation and replacements", "Valor residual": "Residual value",
    "Estado de saúde da bateria (%)": "Battery state of health (%)", "Ciclos equivalentes no ano": "Equivalent cycles in year",
    "Cashflow": "Cashflow", "Imposto (IRC)": "Income tax", "Juros": "Interest",
    "Amortização da dívida": "Debt principal", "DSCR": "DSCR", "Cashflow do acionista": "Equity cashflow",
    # fontes de valor
    "Mercado diário - venda (export)": "Day-ahead - sale (export)", "Mercado diário - compra (import)": "Day-ahead - purchase (import)",
    "Mercado intradiário - venda (export)": "Intraday - sale (export)",
    "Mercado intradiário - compra (import)": "Intraday - purchase (import)",
    "Venda PV a preço fixo (PPA)": "PV sale at fixed price (PPA)",
    "Tarifas de acesso - energia e potência em ponta": "Network tariffs - energy and peak power",
    "Tarifas de acesso - potência contratada": "Network tariffs - contracted power",
    "aFRR subir - capacidade": "aFRR up - capacity", "aFRR descer - capacidade": "aFRR down - capacity",
    "aFRR subir - ativação": "aFRR up - activation", "aFRR descer - ativação": "aFRR down - activation",
    "mFRR subir - ativação": "mFRR up - activation", "mFRR descer - ativação": "mFRR down - activation",
    "Preço de capacidade mFRR a subir (EUR/MW/h)": "mFRR up capacity price (EUR/MW/h)",
    "Preço de capacidade mFRR a descer (EUR/MW/h)": "mFRR down capacity price (EUR/MW/h)",
    "Preço de capacidade mFRR a subir / descer (EUR/MW/h)": "mFRR up / down capacity price (EUR/MW/h)",
    "Fica a 0 porque em Portugal não existe banda mFRR a descer: os leilões da ERSE (produto BmFRR) só contratam banda a subir. A mFRR a descer continua a ser valorizada pela energia ativada. Preencher só se vier a existir um produto de banda a descer (ex.: mercado diário de banda mFRR, em implementação pela REN).":
        "Left at 0 because Portugal has no downward mFRR band: ERSE auctions (BmFRR product) only procure upward band. Downward mFRR is still valued through activated energy. Fill in only if a downward band product appears (e.g. the daily mFRR band market REN is implementing).",
    "Banda mFRR (só a subir) contratada pela REN em leilões mensais e trimestrais da ERSE. 36 EUR/MW/h = média de ago. a nov. de 2026 (custo da banda / 330 MW). A banda oferecida fica constante em cada semana. 0 = só energia ativada.":
        "mFRR band (upward only) procured by REN in ERSE monthly and quarterly auctions. 36 EUR/MW/h = Aug-Nov 2026 average (band cost / 330 MW). The offered band is kept constant within each week. 0 = activated energy only.",
    "Energia ativada a preços da ENTSO-E (precisa da chave ENTSOE_TOKEN) e, se indicado, preço de capacidade.":
        "Activated energy at ENTSO-E prices (needs the ENTSOE_TOKEN key) and, if entered, a capacity price.",
    # energia
    "Consumo (MWh)": "Load (MWh)", "PV disponível (MWh)": "PV available (MWh)", "PV usado (MWh)": "PV used (MWh)",
    "PV cortado (MWh)": "PV curtailed (MWh)", "PV direto para consumo (MWh)": "PV direct to load (MWh)",
    "Importação (MWh)": "Import (MWh)", "Exportação (MWh)": "Export (MWh)",
    "Exportação PV a preço fixo (MWh)": "PV export at fixed price (MWh)",
    "Carga bateria (MWh)": "Battery charge (MWh)", "Descarga bateria (MWh)": "Battery discharge (MWh)",
    "aFRR subir médio (MW)": "Average aFRR up (MW)", "aFRR descer médio (MW)": "Average aFRR down (MW)",
    "mFRR subir médio (MW)": "Average mFRR up (MW)", "mFRR descer médio (MW)": "Average mFRR down (MW)",
    # sensibilidades
    "Fator": "Factor", "VAL com fator a descer (EUR)": "NPV with factor down (EUR)",
    "VAL com fator a subir (EUR)": "NPV with factor up (EUR)", "TIR com fator a descer": "IRR with factor down",
    "TIR com fator a subir": "IRR with factor up", "Capex": "Capex", "Opex": "Opex",
    "Preços de energia (diário e intradiário)": "Energy prices (day-ahead and intraday)", "Preço do PPA": "PPA price",
    "Capacidade aFRR (saturação do mercado)": "aFRR capacity (market saturation)",
    "Ativações aFRR e mFRR": "aFRR and mFRR activations",
    "Preços": "Prices", "VAL se todos os anos fossem assim (EUR)": "NPV if every year were like this (EUR)",
    # auditoria
    "Versão do motor": "Engine version", "Data da execução": "Run date", "Período de preços": "Price period",
    "Hash preços mercado diário": "Day-ahead prices hash", "Hash preços intradiário": "Intraday prices hash",
    "Hash preços aFRR capacidade subir": "aFRR up capacity prices hash",
    "Hash preços mFRR ativação subir": "mFRR up activation prices hash", "Tarifas de acesso": "Network tariffs",
    "Previsão": "Foresight", "Balanço de energia, maior erro (kW)": "Energy balance, largest error (kW)",
    "Limites respeitados": "Limits respected",
    # Excel
    "Pressupostos": "Assumptions", "Resumo": "Summary", "Ano": "Year", "Cashflows por fonte": "Cashflows by stream",
    "Cashflows projeto": "Project cashflows", "Auditoria": "Audit", "Energia 1.º ano": "Energy year 1",
    "Base (sem ativos)": "Baseline (no assets)", "Carteira": "Portfolio", "Fontes de valor": "Value streams",
}

# Relatório Word (gridforce/report.py)
EN.update({
    "RELATÓRIO DA SOLUÇÃO": "SOLUTION REPORT", "Índice": "Contents", "Localização": "Location",
    "Data do relatório": "Report date", "Preços de mercado": "Market prices", "Versão": "Version",
    "1. Resumo do projeto": "1. Project summary", "2. Energia": "2. Energy", "3. Análise comercial": "3. Commercial analysis",
    "4. Riscos e sensibilidades": "4. Risks and sensitivities", "5. Comparação de variantes": "5. Variant comparison",
    "Anexo: pressupostos e auditoria": "Appendix: assumptions and audit",
    "Os resultados vêm de uma simulação com previsão perfeita de preços (limite superior económico). "
    "Os valores \"face à base\" comparam o projeto com o mesmo local sem os novos ativos.":
        "Results come from a simulation with perfect price foresight (economic upper bound). "
        "Values \"vs baseline\" compare the project with the same site without the new assets.",
    "Este relatório apresenta a variante {v} do projeto {p}. No 1.º ano, o projeto melhora o resultado "
    "do local em {g} face à situação sem os novos ativos. Com um investimento de {c}, o VAL a {r} é de "
    "{n} e a TIR é de {i}.":
        "This report presents variant {v} of project {p}. In year 1 the project improves the site's result by {g} "
        "compared with the situation without the new assets. With an investment of {c}, the NPV at {r} is {n} "
        "and the IRR is {i}.",
    "Indicadores do projeto": "Project metrics", "Indicador": "Metric", "Taxa de desconto": "Discount rate",
    "Payback": "Payback", "Duração do projeto": "Project duration", "ano": "year", "por ano": "per year",
    "Indicadores de energia (1.º ano)": "Energy metrics (year 1)", "Independência da rede": "Grid independence",
    "Produção específica (kWh/kWp)": "Specific yield (kWh/kWp)", "Ativos": "Assets",
    "Sistema fotovoltaico": "Solar PV system", "Potência de pico (kWp)": "Peak power (kWp)",
    "Potência do inversor (kW AC)": "Inverter power (kW AC)", "Inclinação / azimute": "Tilt / azimuth",
    "Perdas do sistema": "System losses", "Degradação anual": "Annual degradation", "Venda do excedente": "Surplus sale",
    "Energia (kWh)": "Energy (kWh)", "Potência (kW)": "Power (kW)", "Duração (h)": "Duration (h)",
    "Eficiência de ida e volta": "Round-trip efficiency", "Estado de carga mínimo / máximo": "Minimum / maximum state of charge",
    "Degradação": "Degradation", "Por ciclos e calendário": "By cycles and calendar",
    "Limite de ciclos por dia": "Cycle limit per day", "sem limite": "no limit", "Mercados": "Markets",
    "Arbitragem no mercado diário": "Day-ahead arbitrage", "Mercado intradiário": "Intraday market",
    "aFRR": "aFRR", "mFRR": "mFRR",
    "Balanço de energia do 1.º ano": "Year-1 energy balance", "Grandeza": "Quantity", "Variação": "Change",
    "Perfil mensal de energia": "Monthly energy profile", "Energia por mês no 1.º ano, em MWh.": "Energy per month in year 1, in MWh.",
    "Perfil diário médio": "Average daily profile",
    "Potência média em cada hora do dia ao longo do 1.º ano, em kW.": "Average power at each hour of the day over year 1, in kW.",
    "Importação": "Import", "Exportação": "Export", "Dias úteis": "Weekdays", "Fins de semana": "Weekends", "Hora": "Hour",
    "kW (média)": "kW (average)", "Rede (+importação / -exportação)": "Grid (+import / -export)",
    "EUR no 1.º ano, face à base": "EUR in year 1, vs baseline",
    "Value stack do 1.º ano": "Year-1 value stack", "Fonte de valor (EUR)": "Value stream (EUR)", "Total": "Total",
    "Receitas com sinal positivo e custos com sinal negativo, em EUR, no 1.º ano.":
        "Revenues are positive and costs negative, in EUR, in year 1.",
    "Contributo de cada fonte de valor para o ganho do 1.º ano face à base.":
        "Contribution of each value stream to the year-1 gain vs baseline.",
    "Cashflow do projeto face à base, descontado à taxa de {r} e acumulado, para todas as variantes. "
    "A variante deste relatório está assinalada com ◄.":
        "Project cashflow vs baseline, discounted at {r} and cumulated, for all variants. "
        "The variant in this report is marked with ◄.",
    "Custos de investimento e de operação": "Investment and operating costs", "Componente": "Component",
    "Quantidade": "Units", "Preço unitário": "Unit price", "Capex total da variante (valor indicado)": "Variant total capex (as entered)",
    "Outros custos de investimento": "Other investment costs", "Custo anual": "Annual cost", "Opex PV": "PV opex",
    "Opex bateria": "Battery opex", "O&M fixo": "Fixed O&M", "Seguro": "Insurance", "Opex do 1.º ano": "Year-1 opex",
    "Reposição de capacidade e substituições ao longo do projeto: {x}.":
        "Capacity augmentation and replacements over the project: {x}.",
    "Valores em EUR, face à base. O ano {y} é o do investimento.": "Values in EUR, vs baseline. Year {y} is the investment year.",
    "Taxa de juro": "Interest rate", "Prazo": "Tenor", "Tipo de reembolso": "Repayment type",
    "Prestação constante": "Annuity (constant instalment)", "Amortização constante": "Constant principal",
    "Taxa de IRC": "Corporate tax rate", "Amortização fiscal": "Tax depreciation",
    "Cada fator varia sozinho, com o despacho do caso base. Os outros ficam como no caso base. VAL do caso base: {n}.":
        "Each factor varies on its own, with the base-case dispatch. The others stay as in the base case. Base-case NPV: {n}.",
    "VAL a descer (EUR)": "NPV, factor down (EUR)", "VAL a subir (EUR)": "NPV, factor up (EUR)",
    "TIR a descer": "IRR, factor down", "TIR a subir": "IRR, factor up", "Cenário": "Scenario",
    "Os cenários de preços P90 / P50 / P10 entram no relatório quando são corridos na aplicação antes de o descarregar.":
        "The P90 / P50 / P10 price scenarios are included when they are run in the app before downloading the report.",
    "Ganho 1.º ano (EUR)": "Year-1 gain (EUR)",
    "Pressupostos de modelação": "Modelling assumptions", "Diagrama de carga carregado": "Uploaded load profile",
    "Sem consumo": "No consumption", "Limite de importação (kW)": "Import limit (kW)",
    "Limite de exportação (kW)": "Export limit (kW)", "Período de preços": "Price period",
    "Semana (7 dias)": "Week (7 days)", "Dia a dia": "Day by day", "Previsão de preços": "Price forecast",
    "Perfeita (limite superior económico)": "Perfect (economic upper bound)", "Escalada anual de preços": "Annual price escalation",
    "Valor residual": "Residual value", "Simulação": "Simulation",
    "Rápida (1.º e último ano, restantes interpolados)": "Fast (first and last year, others interpolated)",
    "Completa (todos os anos)": "Full (every year)", "Taxa de ativação aFRR": "aFRR activation rate",
    "Horas com oferta aceite aFRR": "aFRR hours with accepted bid", "Ajuste dos preços de capacidade aFRR": "aFRR capacity price adjustment",
    "Ativação mFRR a subir / descer": "mFRR activation up / down", "Comissão do agregador (BSP)": "Aggregator (BSP) fee",
    "Verificação": "Check", "Sim": "Yes", "Não": "No", "Notas": "Notes",
    "O despacho da bateria é otimizado com previsão perfeita dos preços, por isso os ganhos de mercado são um "
    "limite superior. Na operação real, com previsões, ficam tipicamente abaixo.":
        "Battery dispatch is optimised with perfect price foresight, so market gains are an upper bound. "
        "In real operation, with forecasts, they are typically lower.",
    "Os preços de mercado vêm do OMIE (diário e intradiário) e da ENTSO-E (aFRR e mFRR) para o período indicado, "
    "e repetem-se nos anos seguintes com a escalada definida.":
        "Market prices come from OMIE (day-ahead and intraday) and ENTSO-E (aFRR and mFRR) for the stated period, "
        "and are repeated in later years with the chosen escalation.",
    "Produção fotovoltaica estimada com dados PVGIS (Comissão Europeia) para a localização do projeto.":
        "PV production estimated with PVGIS data (European Commission) for the project location.",
    "Descarregar relatório (Word)": "Download report (Word)", "Variante do relatório": "Report variant",
    "A preparar o relatório...": "Preparing the report...", "Relatório e exportação": "Report and export",
    "relatorio": "report", "Guia rápido": "Quick guide", "Descarregar guia (Word)": "Download guide (Word)",
    "GridForce_guia_rapido": "GridForce_quick_guide",
    "Novo projeto": "New project",
    "Limpa os separadores 1 a 4 para começar um projeto do zero. Os projetos da biblioteca não são alterados.":
        "Clears tabs 1 to 4 to start a project from scratch. Library projects are not changed.",
    "Projeto novo. Preenche os campos vazios (nome, localização, consumo, custos e variantes). "
    "Os outros campos têm valores típicos: confirma-os antes de correr.":
        "New project. Fill in the empty fields (name, location, consumption, costs and variants). "
        "The other fields hold typical values: check them before running.",
    "Falta preencher: {x}.": "Still to fill in: {x}.", "Variantes (separador 4)": "Variants (tab 4)",
    "Diagrama de carga (CSV)": "Load profile (CSV)",
    "O relatório Word inclui os cenários P90 / P50 / P10 se os correres antes para a mesma variante.":
        "The Word report includes the P90 / P50 / P10 scenarios if you run them first for the same variant.",
})

# Melhorias de 2026-11-23: licenciamento, O&M por dia, cenário base, cenários lado a lado, preços por ano, fluxos e emissões
EN.update({
    "Cenário (opcional)": "Scenario (optional)",
    "Ex.: Investment Grade ou Ultra Conservative. Ao correr vários projetos, os cenários aparecem lado a lado. "
    "Se ficar vazio, usa o texto entre parênteses no fim do nome do projeto.":
        "E.g. Investment Grade or Ultra Conservative. When several projects are run, scenarios are shown side by side. "
        "If left empty, the text in brackets at the end of the project name is used.",
    "Licenciamento e ligação à rede (EUR)": "Licensing and grid connection (EUR)",
    "Custo de investimento separado do equipamento: licenças, estudos, ramal e ligação à rede. Soma-se ao capex de cada variante.":
        "Investment cost separate from equipment: permits, studies, grid connection works. Added to each variant's capex.",
    "Outros custos de investimento: desenvolvimento, etc. Projetos antigos podem ter aqui o licenciamento e a "
    "ligação à rede (o resultado é o mesmo).":
        "Other investment costs: development, etc. Older projects may hold licensing and grid connection here "
        "(the result is the same).",
    "Unidade do O&M e do seguro": "O&M and insurance unit", "EUR/ano": "EUR/year", "EUR/dia": "EUR/day",
    "O&M no 1.º ano ({u})": "Year-1 O&M ({u})", "Seguro no 1.º ano ({u})": "Year-1 insurance ({u})",
    "Por ano: O&M {a} EUR, seguro {b} EUR.": "Per year: O&M {a} EUR, insurance {b} EUR.",
    "Fator de emissões da rede (g CO2/kWh)": "Grid emission factor (g CO2/kWh)",
    "Para calcular as emissões evitadas. A Enforce usa 470 g CO2/kWh para a indústria.":
        "Used for avoided emissions. Enforce uses 470 g CO2/kWh for industry.",
    "Para ver o valor da bateria, junta uma linha só com PV (BESS a 0) e compara-a com a de PV + bateria nos "
    "resultados, em \"Cenário base e valor incremental\".":
        "To see the battery's value, add a PV-only row (BESS at 0) and compare it with the PV + battery row in "
        "the results, under \"Baseline and incremental value\".",
    "Cenários lado a lado": "Scenarios side by side",
    "Para cada projeto conta a variante com maior VAL. A TIR do cenário é a dos cashflows de todos os parques somados.":
        "For each project the variant with the highest NPV counts. The scenario IRR is that of all parks' cashflows added up.",
    "Parque": "Park", "Parques": "Parks", "Cenário": "Scenario",
    "Emissões evitadas 1.º ano (t CO2)": "Year-1 avoided emissions (t CO2)",
    "Cenário base e valor incremental": "Baseline and incremental value",
    "O cenário base é o local sem PV nem bateria. Todos os resultados acima são o ganho face a esta base. Aqui "
    "podes comparar duas variantes entre si (ex.: PV + bateria face a só PV, para ver o valor da bateria) ou uma "
    "variante com a base.":
        "The baseline is the site without PV or battery. All results above are the gain over this baseline. Here you "
        "can compare two variants (e.g. PV + battery vs PV only, to see the battery's value) or a variant with the baseline.",
    "Base, 1.º ano (EUR)": "Baseline, year 1 (EUR)",
    "Neste projeto a base não tem custos nem receitas (sem consumo), por isso o valor face à base é o valor total dos ativos.":
        "In this project the baseline has no costs or revenues (no consumption), so the value vs baseline is the assets' total value.",
    "Cenário base (sem ativos)": "Baseline (no assets)", "Variante A": "Variant A", "Comparar com (B)": "Compare with (B)",
    "VAL de A face a B": "NPV of A vs B", "TIR incremental": "Incremental IRR", "Capex adicional de A": "Extra capex of A",
    "Ganho 1.º ano de A face a B": "Year-1 gain of A vs B", "**Cashflow relativo (A - B)**": "**Relative cashflow (A - B)**",
    "Diferença (A - B)": "Difference (A - B)", "Diferença descontada acumulada": "Cumulative discounted difference",
    "Diferença acumulada": "Cumulative difference", "Cashflow A": "Cashflow A", "Cashflow B": "Cashflow B",
    "**Value stack do 1.º ano: A - B**": "**Year-1 value stack: A - B**",
    "Cashflow relativo por ano": "Relative cashflow by year",
    "Preços aplicados por ano": "Rates applied by year",
    "Preços médios de mercado e custos usados em cada ano, já com escalada, ajuste aFRR e comissões. Serve para "
    "auditar os pressupostos.":
        "Average market prices and costs used each year, including escalation, aFRR adjustment and fees. For auditing the assumptions.",
    "Item": "Item", "Unidade": "Unit",
    "Mercado diário - preço médio": "Day-ahead market - average price",
    "Mercado intradiário - preço médio": "Intraday market - average price",
    "Tarifas e custos na compra - média": "Import tariffs and costs - average",
    "Comissão na venda": "Export fee",
    "aFRR descer - ativação (pago pelo agente)": "aFRR down - activation (paid by the agent)",
    "mFRR subir - capacidade": "mFRR up - capacity", "mFRR descer - capacidade": "mFRR down - capacity",
    "mFRR descer - ativação (pago pelo agente)": "mFRR down - activation (paid by the agent)",
    "EUR/kWp/ano": "EUR/kWp/year", "EUR/kWh/ano": "EUR/kWh/year",
    "Fluxos de energia entre ativos e emissões evitadas": "Inter-asset energy flows and avoided emissions",
    "Variante   ": "Variant", "MWh no 1.º ano": "MWh in year 1",
    "PV → consumo": "PV → load", "PV → bateria": "PV → battery", "PV → rede": "PV → grid",
    "Bateria → consumo": "Battery → load", "Bateria → rede": "Battery → grid", "Rede → consumo": "Grid → load",
    "Rede → bateria": "Grid → battery", "Rede": "Grid", "Consumo": "Load",
    "Emissões evitadas no 1.º ano": "Avoided emissions, year 1", "Emissões evitadas no projeto": "Avoided emissions, project life",
    "Face à base, com {f} g CO2/kWh.": "Vs baseline, at {f} g CO2/kWh.",
    "Fluxos de energia 1.º ano": "Energy flows year 1", "Emissões evitadas": "Avoided emissions",
    "Preços por ano": "Rates by year", "Cenários": "Scenarios", "Cenários por parque": "Scenarios by park",
    "Cashflows por cenário": "Cashflows by scenario",
    "Energia da rede evitada (MWh)": "Grid energy avoided (MWh)", "Emissões evitadas (t CO2)": "Avoided emissions (t CO2)",
    "Equipamento (PV e bateria)": "Equipment (PV and battery)", "Licenciamento e ligação à rede": "Licensing and grid connection",
    "Fluxos de energia entre ativos": "Inter-asset energy flows", "Fluxo": "Flow", "dias": "days", "dia": "day",
    "Emissões evitadas face à base: {a} t CO2 no 1.º ano e {b} t CO2 ao longo do projeto (fator da rede {f} g CO2/kWh).":
        "Avoided emissions vs baseline: {a} t CO2 in year 1 and {b} t CO2 over the project (grid factor {f} g CO2/kWh).",
    "Preços médios de mercado e custos aplicados, com escalada, ajustes e comissões. A tabela completa, ano a ano, "
    "está no Excel (folha Preços por ano).":
        "Average market prices and costs applied, with escalation, adjustments and fees. The full year-by-year table "
        "is in the Excel file (sheet Rates by year).",
})

# Gravar como (2026-11-23)
EN.update({
    "Gravar como...": "Save as...",
    "Grava uma cópia com outro nome (nova versão ou projeto novo). O projeto original fica como estava.":
        "Saves a copy under another name (new version or new project). The original project stays as it was.",
    "Novo nome do projeto": "New project name", "Projeto": "Project",
    "Já existe um projeto com este nome: substituir": "A project with this name already exists: replace it",
    "Já existe um projeto com este nome. Escolhe outro nome ou confirma a substituição.":
        "A project with this name already exists. Choose another name or confirm the replacement.",
    "Gravar com este nome": "Save with this name",
    "Gravado como {fn}. Os separadores mostram agora este projeto.": "Saved as {fn}. The tabs now show this project.",
})

# Capex das variantes e potência de pico (2026-11-23)
EN.update({
    "Cada linha é uma variante a comparar. Adiciona ou apaga linhas à vontade. O capex do equipamento é opcional: se o "
    "preencheres, substitui o cálculo por EUR/kWp e EUR/kWh. O licenciamento, a ligação à rede e o capex adicional "
    "(separador 3) somam-se a este valor.":
        "Each row is a variant to compare. Add or delete rows freely. Equipment capex is optional: if you fill it in, it "
        "replaces the EUR/kWp and EUR/kWh calculation. Licensing, grid connection and additional capex (tab 3) are added to it.",
    "Capex do equipamento (EUR, opcional)": "Equipment capex (EUR, optional)",
    "PV e bateria. Se ficar vazio, é calculado com os EUR/kWp e EUR/kWh do separador 2.":
        "PV and battery. If empty, it is calculated with the EUR/kWp and EUR/kWh of tab 2.",
    "**Capex total usado na simulação**": "**Total capex used in the simulation**",
    "Capex do equipamento (EUR)": "Equipment capex (EUR)", "Origem": "Source",
    "indicado na tabela": "entered in the table", "calculado por EUR/kWp e EUR/kWh": "calculated from EUR/kWp and EUR/kWh",
    "Capex total do projeto (EUR)": "Total project capex (EUR)",
    "Potência de pico PV (kWp)": "PV peak power (kWp)", "Potência AC do inversor (kW)": "Inverter AC power (kW)",
    "A potência de pico é definida por variante, no separador 4. Potência AC = kWp / rácio DC/AC.":
        "Peak power is set per variant, in tab 4. AC power = kWp / DC/AC ratio.",
})
EN.update({
    "Atenção: {v} tem o capex do equipamento preenchido na tabela, por isso os valores de Capex PV (EUR/kWp) e Capex "
    "bateria (EUR/kWh) do separador 2 não estão a ser usados. Para usar os EUR/kWp e EUR/kWh, apaga o valor da coluna "
    "\"Capex do equipamento\".":
        "Note: {v} has equipment capex entered in the table, so the PV capex (EUR/kWp) and battery capex (EUR/kWh) of "
        "tab 2 are not used. To use EUR/kWp and EUR/kWh, clear the \"Equipment capex\" cell.",
    "Há variantes com o capex do equipamento indicado no separador 4: para essas, os EUR/kWp e EUR/kWh daqui não contam.":
        "Some variants have equipment capex entered in tab 4: for those, the EUR/kWp and EUR/kWh here are not used.",
})

# Modo do capex do equipamento (2026-11-23)
EN.update({
    "Capex do equipamento (PV e bateria)": "Equipment capex (PV and battery)",
    "Calculado por EUR/kWp e EUR/kWh": "Calculated from EUR/kWp and EUR/kWh",
    "Valor fixo por variante": "Fixed value per variant",
    "Calculado: kWp x EUR/kWp + kWh x EUR/kWh, com os valores deste separador. Valor fixo: escreves o capex do "
    "equipamento de cada variante no separador 4.":
        "Calculated: kWp x EUR/kWp + kWh x EUR/kWh, with the values in this tab. Fixed value: you enter each "
        "variant's equipment capex in tab 4.",
    "Não conta: o capex está como valor fixo por variante (separador 4).":
        "Not used: capex is set as a fixed value per variant (tab 4).",
    "Cada linha é uma variante a comparar. Adiciona ou apaga linhas à vontade.":
        "Each row is a variant to compare. Add or delete rows freely.",
    "Capex do equipamento: valor fixo por variante. Escreve-o na última coluna. Para usar EUR/kWp e EUR/kWh, muda a "
    "opção no separador 2. O licenciamento e o capex adicional (separador 3) somam-se.":
        "Equipment capex: fixed value per variant. Enter it in the last column. To use EUR/kWp and EUR/kWh, change the "
        "option in tab 2. Licensing and additional capex (tab 3) are added.",
    "Capex do equipamento calculado com os EUR/kWp e EUR/kWh do separador 2 (vê o quadro em baixo). Para escrever um "
    "valor fixo por variante, muda a opção no separador 2.":
        "Equipment capex calculated from the EUR/kWp and EUR/kWh of tab 2 (see the table below). To enter a fixed value "
        "per variant, change the option in tab 2.",
    "PV e bateria, por variante.": "PV and battery, per variant.",
    "Falta o capex do equipamento de: {v}.": "Equipment capex missing for: {v}.",
    "Capex do equipamento (separador 4)": "Equipment capex (tab 4)",
})
EN.update({
    "Com PPA, todo o PV injetado diretamente na rede é vendido ao preço fixo. \"Mercado diário - venda\" é a energia que "
    "a bateria descarrega e vende no mercado (carregada com PV ou com energia da rede), nas horas de preço mais alto.":
        "With a PPA, all PV fed directly into the grid is sold at the fixed price. \"Day-ahead - sale\" is the energy the "
        "battery discharges and sells on the market (charged from PV or from the grid), in the highest-price hours.",
})

EN.update({
    "Montagem PV": "PV mounting", "Fixo": "Fixed",
    "Seguidor de 1 eixo horizontal (eixo N-S, roda E-O)": "Single-axis tracker, horizontal (N-S axis, tracks E-W)",
    "Seguidor de 1 eixo inclinado (eixo N-S)": "Single-axis tracker, inclined (N-S axis)",
    "Seguidor de 2 eixos": "Dual-axis tracker",
    "Fixo ou com seguidor. O perfil de produção vem do PVGIS para o tipo escolhido. "
    "Nos seguidores o azimute não conta; no de eixo horizontal e no de 2 eixos a "
    "inclinação também não; no de eixo inclinado a inclinação é a do eixo. "
    "O PVGIS não considera backtracking nem sombreamento entre filas.":
        "Fixed or tracking. The production profile comes from PVGIS for the chosen type. "
        "For trackers the azimuth is ignored; for the horizontal-axis and dual-axis trackers the tilt is ignored too; "
        "for the inclined-axis tracker the tilt is the axis tilt. PVGIS does not model backtracking or row-to-row shading.",
    "BESS (h)": "BESS (h)", "Duração da bateria em horas à potência nominal.": "Battery duration in hours at rated power.",
    "Capacidade de armazenamento = potência (kW) x duração (h). Calculada.":
        "Storage capacity = power (kW) x duration (h). Calculated.",
    "Potência da bateria (kW)": "Battery power (kW)", "Duração (h)": "Duration (h)",
    "Capacidade de armazenamento": "Storage capacity",
    "Capacidade = potência x duração. O tamanho da bateria é de cada variante: também se pode mudar "
    "na tabela do separador 4 (põe 0 kW para uma variante só com PV).":
        "Capacity = power x duration. The battery size belongs to each variant: it can also be changed in the "
        "table in tab 4 (set 0 kW for a PV-only variant).",
})

EN.update({
    "Programação da bateria por mercado": "Battery scheduling by market",
    "Mercado diário": "Day-ahead market", "Carga com PV": "Charging from PV", "Sem programação": "Unscheduled",
    "Serviços de sistema": "Ancillary services", "Mercados de energia": "Energy markets",
    "MW·h no 1.º ano": "MW·h in year 1", "% do tempo x potência": "% of time x power",
    "% da programação": "% of scheduled", "Energia descarregada (MWh)": "Energy discharged (MWh)",
    "Energia carregada (MWh)": "Energy charged (MWh)", "Mercado": "Market", "Grupo": "Group",
    "MW·h": "MW·h", "% do tempo": "% of time", "MWh descarregados": "MWh discharged", "MWh carregados": "MWh charged",
    "% da potência da bateria": "% of battery power", "Sem programação (% do tempo)": "Unscheduled (% of time)", "Variante    ": "Variant",
    "Percentagem da potência programada (MW·h) no 1.º ano.": "Share of scheduled power (MW·h) in year 1.",
    "Percentagem do tempo x potência em que a bateria não tem programação.":
        "Share of time x power in which the battery has no schedule.",
    "No 1.º ano, {ss} da potência programada da bateria fica em serviços de sistema e {md} em "
    "mercados de energia (diário e intradiário). A bateria fica sem programação {idle} do tempo.":
        "In year 1, {ss} of the battery's scheduled power goes to ancillary services and {md} to energy markets "
        "(day-ahead and intraday). The battery is unscheduled {idle} of the time.",
    "Potência da bateria atribuída a cada mercado em cada quarto de hora, somada no 1.º ano (MW·h). "
    "A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar reservada "
    "para serviços de sistema (banda adjudicada: aFRR só nas horas com oferta aceite). "
    "\"% do tempo\" é sobre toda a potência disponível; \"% da programação\" exclui a parte sem "
    "programação. A energia carregada com PV é depois vendida no mercado. As MWh descarregadas e "
    "carregadas incluem a energia ativada nas reservas.":
        "Battery power allocated to each market in every quarter-hour, summed over year 1 (MW·h). "
        "Scheduled charging and discharging count first; the remaining power can be reserved for ancillary "
        "services (awarded band: aFRR only in hours with an accepted bid). \"% of time\" is over all available "
        "power; \"% of scheduled\" excludes the unscheduled part. Energy charged from PV is later sold on the "
        "market. MWh discharged and charged include the energy activated in reserves.",
    "Repartição mensal da potência da bateria por mercado no 1.º ano.":
        "Monthly split of battery power by market in year 1.",
    "A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar "
    "reservada para serviços de sistema (banda adjudicada: aFRR só nas horas com oferta "
    "aceite). A energia carregada com PV é depois vendida no mercado.":
        "Scheduled charging and discharging count first; the remaining power can be reserved for ancillary "
        "services (awarded band: aFRR only in hours with an accepted bid). Energy charged from PV is later sold "
        "on the market.",
})

# Spread do mercado diário (v0.13.5)
EN.update({
    "Spread do mercado diário (horas mais caras vs mais baratas)": "Day-ahead spread (most expensive vs cheapest hours)",
    "Spread de cada dia = média dos preços das N horas mais caras menos média das N horas mais baratas "
    "do mercado diário OMIE, com preços de 15 minutos. É a definição do indicador diário de spread que o "
    "OMIE publica desde agosto de 2026 para Portugal e Espanha (durações de 1, 2 e 4 horas), base dos "
    "futuros de spread do OMIP. Mostra o valor teórico que uma bateria de N horas pode captar com um "
    "ciclo por dia, antes de perdas.":
        "Daily spread = average price of the N most expensive hours minus average price of the N cheapest hours "
        "of the OMIE day-ahead market, using 15-minute prices. This is the definition of the daily spread index "
        "OMIE has published since August 2026 for Portugal and Spain (1, 2 and 4 hour durations), the basis of "
        "OMIP's spread futures. It shows the theoretical value an N-hour battery can capture with one cycle a "
        "day, before losses.",
    "Calcular o spread do mercado diário": "Calculate the day-ahead spread",
    "Zona do mercado diário": "Day-ahead zone", "Portugal": "Portugal", "Espanha": "Spain",
    "Horas mais caras / mais baratas (N)": "Most expensive / cheapest hours (N)",
    "O OMIE publica o indicador para 1, 2 e 4 horas. Use a duração da bateria.":
        "OMIE publishes the index for 1, 2 and 4 hours. Use the battery duration.",
    "Escolha das horas": "Hour selection", "Não consecutivos": "Non-consecutive", "Consecutivos": "Consecutive",
    "Não consecutivos: os quartos de hora mais caros e mais baratos do dia, em qualquer "
    "ordem. Consecutivos: o bloco contínuo de N horas mais caro e o mais barato.":
        "Non-consecutive: the day's most expensive and cheapest quarter-hours, in any order. Consecutive: the "
        "most expensive and the cheapest continuous block of N hours.",
    "Anos de histórico": "Years of history",
    "Períodos de 12 meses que terminam na data dos preços OMIE do passo 3.":
        "12-month periods ending on the OMIE price date of step 3.",
    "A obter os preços do mercado diário...": "Fetching day-ahead prices...",
    "Não foi possível obter os preços do OMIE: {e}": "Could not fetch OMIE prices: {e}",
    "Spread médio": "Average spread", "P10 / P90": "P10 / P90", "Mínimo / máximo": "Min / max",
    "Valor teórico por MW (1 ciclo/dia)": "Theoretical value per MW (1 cycle/day)",
    "Spread médio x N horas x 365 dias, por MW de potência, sem perdas nem limites de "
    "ciclos. Serve de teto para a arbitragem no mercado diário.":
        "Average spread x N hours x 365 days, per MW of power, with no losses or cycle limits. A ceiling for "
        "day-ahead arbitrage.",
    "Spread diário": "Daily spread", "Média móvel de 30 dias": "30-day moving average",
    "Spread médio do mês": "Monthly average spread", "Máximo": "Maximum", "Mínimo": "Minimum",
    "**Por mês**": "**By month**", "**Por ano civil**": "**By calendar year**",
    "Anos incompletos mostram só os dias carregados (coluna Dias).":
        "Incomplete years only show the loaded days (Days column).",
    "Spread médio (EUR/MWh)": "Average spread (EUR/MWh)", "Spread mínimo (EUR/MWh)": "Minimum spread (EUR/MWh)",
    "Spread máximo (EUR/MWh)": "Maximum spread (EUR/MWh)", "Mediana (EUR/MWh)": "Median (EUR/MWh)",
    "Dias": "Days", "Mês": "Month", "Dia": "Day", "Diário": "Daily", "Mensal": "Monthly", "Anual": "Annual",
    "Spread (EUR/MWh)": "Spread (EUR/MWh)",
    "Média das horas mais caras (EUR/MWh)": "Average of most expensive hours (EUR/MWh)",
    "Média das horas mais baratas (EUR/MWh)": "Average of cheapest hours (EUR/MWh)",
    "**Bateria: spread realizado face ao spread teórico** (simulação atual, mercado diário PT)":
        "**Battery: realised vs theoretical spread** (current simulation, PT day-ahead)",
    "Variante com bateria": "Variant with battery",
    "Spread teórico com N = duração da bateria ({h:.1f} h). Spread realizado = preço médio do "
    "mercado diário nas descargas menos preço médio nas cargas, ponderados pela energia. Fica "
    "abaixo do teórico por causa do limite de ciclos, do estado de carga, das reservas (aFRR/mFRR) "
    "e do PV a carregar a bateria.":
        "Theoretical spread with N = battery duration ({h:.1f} h). Realised spread = energy-weighted average "
        "day-ahead price when discharging minus when charging. It is below the theoretical value because of the "
        "cycle limit, state of charge, reserves (aFRR/mFRR) and PV charging the battery.",
    "Preço médio de descarga (EUR/MWh)": "Average discharge price (EUR/MWh)",
    "Preço médio de carga (EUR/MWh)": "Average charge price (EUR/MWh)",
    "Spread realizado (EUR/MWh)": "Realised spread (EUR/MWh)", "Energia descarregada (MWh)": "Energy discharged (MWh)",
    "Spread teórico (EUR/MWh)": "Theoretical spread (EUR/MWh)", "Captura (%)": "Capture (%)",
    "Spread teórico": "Theoretical spread", "Spread realizado pela bateria": "Spread realised by the battery",
    "A comparação com a bateria usa a zona Portugal (a da simulação).":
        "The battery comparison uses the Portugal zone (the simulation's).",
    "Descarregar spread (Excel)": "Download spread (Excel)",
})

EN.update({
    "Afetação da bateria e do PV": "Battery and PV allocation", "Afetação da bateria": "Battery allocation",
    "Afetação do PV": "PV allocation", "Automática (otimizada)": "Automatic (optimised)", "Imposta": "Fixed by user",
    "imposta": "fixed by user",
    "Potência da bateria para serviços de sistema (%)": "Battery power for ancillary services (%)",
    "Potência da bateria para serviços de sistema": "Battery power for ancillary services",
    "Produção PV para carregar a bateria (%)": "PV output to charge the battery (%)",
    "Produção PV para carregar a bateria": "PV output to charge the battery",
    "Automática: o otimizador decide, em cada quarto de hora, quanto da bateria vai para serviços de sistema e para os mercados de energia. Imposta: fixa a percentagem da potência da bateria reservada para serviços de sistema (aFRR + mFRR); o resto fica para o mercado diário, o intradiário e o consumo.":
        "Automatic: the optimiser decides, every quarter-hour, how much of the battery goes to ancillary services and to energy markets. Fixed: sets the share of battery power reserved for ancillary services (aFRR + mFRR); the rest is left for day-ahead, intraday and site load.",
    "Banda a subir oferecida em aFRR + mFRR = esta % da potência, em todos os quartos de hora (a descer fica até esta %). A carga e a descarga nos mercados de energia ficam limitadas ao resto da potência. Precisa de aFRR ou mFRR ligados.":
        "Upward band offered in aFRR + mFRR = this % of power in every quarter-hour (downward up to this %). Charging and discharging in energy markets are limited to the remaining power. Needs aFRR or mFRR switched on.",
    "A afetação imposta só se aplica com aFRR ou mFRR ligados.": "The fixed allocation only applies with aFRR or mFRR switched on.",
    "Automática: o otimizador decide quanto PV carrega a bateria. Imposta: fixa a percentagem da produção PV que carrega a bateria (em cada semana ou dia de otimização); o resto vai para o consumo e para a rede (PPA ou mercado).":
        "Automatic: the optimiser decides how much PV charges the battery. Fixed: sets the share of PV output that charges the battery (in each optimisation week or day); the rest goes to site load and to the grid (PPA or market).",
    "Percentagem da produção PV disponível que vai para a bateria. Se a bateria não tiver espaço, fica abaixo e o relatório mostra o valor real.":
        "Share of available PV output that goes to the battery. If the battery has no room it ends up lower, and the report shows the actual value.",
    "A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar reservada "
    "para serviços de sistema (banda oferecida em aFRR e mFRR, que fica bloqueada mesmo quando a oferta não é aceite). "
    "\"% do tempo\" é sobre toda a potência disponível; \"% da programação\" exclui a parte sem "
    "programação. A energia carregada com PV é depois vendida no mercado. As MWh descarregadas e "
    "carregadas incluem a energia ativada nas reservas.":
        "Scheduled charging and discharging count first; the remaining power can be reserved for ancillary services "
        "(band offered in aFRR and mFRR, which stays blocked even when the bid is not accepted). \"% of time\" is over all "
        "available power; \"% of scheduled\" excludes the unscheduled part. Energy charged from PV is later sold on the "
        "market. MWh discharged and charged include the energy activated in reserves.",
    "A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar "
    "reservada para serviços de sistema (banda oferecida em aFRR e mFRR, que fica bloqueada "
    "mesmo quando a oferta não é aceite). A energia carregada com PV é depois vendida no mercado.":
        "Scheduled charging and discharging count first; the remaining power can be reserved for ancillary services "
        "(band offered in aFRR and mFRR, which stays blocked even when the bid is not accepted). Energy charged from PV "
        "is later sold on the market.",
    "Afetação imposta: {p} da potência da bateria reservada para serviços de sistema; "
    "o resto fica para os mercados de energia e o consumo.":
        "Fixed allocation: {p} of battery power reserved for ancillary services; the rest is left for energy markets and site load.",
    "Afetação automática: o otimizador decide a repartição em cada quarto de hora.":
        "Automatic allocation: the optimiser decides the split every quarter-hour.",
    "Percentagem da potência da bateria (MW·h) no 1.º ano. Sobre a potência programada: {p}.":
        "Share of battery power (MW·h) in year 1. Over scheduled power: {p}.",
    "No 1.º ano, {ss} da potência da bateria fica em serviços de sistema e {md} em mercados de energia "
    "(diário e intradiário), ou seja {ssp} e {mdp} da potência programada. "
    "A bateria fica sem programação {idle} do tempo.":
        "In year 1, {ss} of battery power goes to ancillary services and {md} to energy markets (day-ahead and "
        "intraday), i.e. {ssp} and {mdp} of scheduled power. The battery is unscheduled {idle} of the time.",
    "Destino da produção PV": "Where PV output goes", "Destino": "Destination",
    "Afetação imposta: {p} da produção PV para carregar a bateria.": "Fixed allocation: {p} of PV output to charge the battery.",
    "Carga da bateria": "Battery charging", "Rede - preço fixo (PPA)": "Grid - fixed price (PPA)",
    "Rede - mercado": "Grid - market", "Cortado (curtailment)": "Curtailed", "% da produção PV": "% of PV output",
    "Produção PV disponível no 1.º ano repartida pelo destino da energia.": "Available PV output in year 1 split by destination.",
})

EN.update({
    "Participação do PV em serviços de sistema": "PV participation in ancillary services",
    "Não participa": "Does not participate", "Potência PV em serviços de sistema (%)": "PV power in ancillary services (%)",
    "O PV pode oferecer reserva a descer (aFRR e mFRR): quando ativada, reduz a produção. Recebe a banda (aFRR) e paga a energia ativada a descer, e perde a venda dessa energia (PPA ou mercado). Não participa: como até aqui. Automática: o otimizador decide a banda em cada quarto de hora. Imposta: banda a descer = esta % da produção PV. Precisa de aFRR ou mFRR ligados.":
        "PV can offer downward reserve (aFRR and mFRR): when activated it reduces output. It is paid for the band (aFRR), pays for the downward energy activated and loses the sale of that energy (PPA or market). Does not participate: as before. Automatic: the optimiser decides the band every quarter-hour. Fixed: downward band = this % of PV output. Needs aFRR or mFRR switched on.",
    "Percentagem da produção PV oferecida como banda a descer em aFRR + mFRR, em cada quarto de hora. O resto da potência PV fica só nos mercados de energia (ou PPA).":
        "Share of PV output offered as downward band in aFRR + mFRR, every quarter-hour. The rest of the PV power stays only in energy markets (or PPA).",
    "A participação do PV em serviços de sistema só se aplica com aFRR ou mFRR ligados.":
        "PV participation in ancillary services only applies with aFRR or mFRR switched on.",
    "aFRR descer (PV) - capacidade": "aFRR down (PV) - capacity", "aFRR descer (PV) - ativação": "aFRR down (PV) - activation",
    "mFRR descer (PV) - capacidade": "mFRR down (PV) - capacity", "mFRR descer (PV) - ativação": "mFRR down (PV) - activation",
    "PV não vendido (ativação a descer)": "PV not sold (downward activation)",
    "aFRR a descer": "aFRR down", "mFRR a descer": "mFRR down", "Só mercados de energia / PPA": "Energy markets / PPA only",
    "Energia ativada a descer (MWh)": "Downward energy activated (MWh)", "Participação": "Participation",
    "No 1.º ano, {ss} da potência PV fica em serviços de sistema (reserva a descer) e {md} só em "
    "mercados de energia ou PPA.":
        "In year 1, {ss} of PV power goes to ancillary services (downward reserve) and {md} only to energy markets or PPA.",
    "Afetação imposta: {p} da produção PV.": "Fixed allocation: {p} of PV output.",
    "Afetação automática: o otimizador decide a banda em cada quarto de hora.":
        "Automatic allocation: the optimiser decides the band every quarter-hour.",
    "O PV oferece banda a descer: quando ativada, reduz a produção. Recebe a banda aFRR, paga a "
    "energia ativada a descer e deixa de vender essa energia (linhas \"(PV)\" e \"PV não vendido\" "
    "no value stack). O PV não oferece reserva a subir, porque teria de produzir abaixo do possível.":
        "PV offers downward band: when activated it reduces output. It is paid for the aFRR band, pays for the downward "
        "energy activated and stops selling that energy (\"(PV)\" and \"PV not sold\" lines in the value stack). PV does "
        "not offer upward reserve, as it would have to produce below its potential.",
    "Produção PV: destino e serviços de sistema": "PV output: destination and ancillary services", "Variante     ": "Variant",
    "O PV oferece banda a descer: quando ativada, reduz a produção. O PV não oferece reserva a subir.":
        "PV offers downward band: when activated it reduces output. PV does not offer upward reserve.",
    "O PV é cortado em {h} horas do 1.º ano ({mwh} MWh), todas com preço de venda negativo no mercado diário (já "
    "descontada a comissão de venda). Injetar nessas horas custaria dinheiro, por isso o otimizador corta a injeção. "
    "Nas restantes horas o excedente é vendido no mercado (linha \"Rede - mercado\") ou carrega a bateria.":
        "PV is curtailed in {h} hours of year 1 ({mwh} MWh), all with a negative day-ahead sale price (net of the sale "
        "fee). Injecting in those hours would cost money, so the optimiser curtails export. In all other hours the "
        "surplus is sold on the market (\"Grid - market\" row) or charges the battery.",
    "O PV é cortado em {h} horas do 1.º ano ({mwh} MWh); {p} dessa energia é cortada em horas com preço de venda "
    "negativo. O resto deve-se ao limite de injeção na rede ou à reserva a descer do PV.":
        "PV is curtailed in {h} hours of year 1 ({mwh} MWh); {p} of that energy is curtailed in hours with a negative "
        "sale price. The rest is due to the grid export limit or the PV down reserve.",
    "O PV não participa em serviços de sistema (ver separador Mercados).":
        "PV does not take part in ancillary services (see the Markets tab).",
})

# v0.14.1: textos do relatório Word que saíam em português na versão inglesa
EN.update({
    "Potência da bateria atribuída a cada mercado em cada quarto de hora, somada no 1.º ano (MW·h). "
    "A carga e a descarga programadas contam primeiro; a potência que sobra pode ficar reservada "
    "para serviços de sistema (banda oferecida em aFRR e mFRR, que fica bloqueada mesmo quando a oferta não é aceite). "
    "\"% do tempo\" é sobre toda a potência disponível; \"% da programação\" exclui a parte sem "
    "programação. A energia carregada com PV é depois vendida no mercado. As MWh descarregadas e "
    "carregadas incluem a energia ativada nas reservas.":
        "Battery power allocated to each market in every quarter-hour, summed over year 1 (MW·h). "
        "Scheduled charging and discharging count first; the remaining power can be reserved for ancillary "
        "services (band offered in aFRR and mFRR, which stays blocked even when the bid is not accepted). "
        "\"% of time\" is over all available power; \"% of scheduled\" excludes the unscheduled part. Energy "
        "charged from PV is later sold on the market. MWh discharged and charged include the energy activated "
        "in reserves.",
    "Cenários com preços de anos anteriores (P90 / P50 / P10)":
        "Scenarios with prices from previous years (P90 / P50 / P10)",
    "Aviso dados": "Data warning",
})
