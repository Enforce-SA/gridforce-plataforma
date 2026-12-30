# Histórico de versões da GridForce

Cada versão publicada em Produção tem um número (maior.menor.correção), a data e a descrição das alterações.
As alterações são primeiro publicadas e testadas no ambiente de Qualidade.

## 0.14.2 (2026-12-30)
- Auditoria da execução: a linha "Previsão" passa a indicar o horizonte do despacho escolhido ("dia a dia" ou "janelas de 7 dias"). Até aqui dizia sempre "janelas de 7 dias". Os resultados não mudam.

## 0.14.1 (2026-12-30)
- Versão inglesa do relatório Word: passam a sair em inglês a nota por baixo das tabelas "Battery scheduling by market", o título dos cenários P90 / P50 / P10, as unidades da tabela de preços por ano e os valores da auditoria da execução (também na aplicação e no Excel). O texto em português e os resultados não mudam.

## 0.14.0 (2026-12-14)
- Produção PV de ficheiro externo (sugestão do Henrique): no separador 2, novo campo "Origem da produção PV" com "PVGIS (calculada pela GridForce)", como até aqui, ou "Ficheiro de produção (PVsol, PVsyst...)". Serve para sistemas complexos (várias orientações, sombreamentos) simulados noutra ferramenta. Aceita o CSV exportado (separador ; , ou tabulação, vírgula decimal, linhas de título no topo) ou um modelo Excel que se descarrega ali mesmo, com valores horários (8 760) ou de 15 min (35 040).
- Indica-se a unidade dos valores (kWh por intervalo por omissão, ou kW, W, Wh, MWh) e a potência de pico do sistema simulado (kWp). A produção é escalada para o kWp de cada variante e não volta a ser cortada pelo rácio DC/AC, porque já vem em AC. A aplicação mostra a produção anual e a produção específica (kWh/kWp) e avisa se estiver fora do habitual (sinal de unidade errada). Os campos montagem, inclinação, azimute e perdas ficam desativados.
- A produção carregada fica gravada no projeto da biblioteca, como o diagrama de carga, e aparece no relatório Word (origem, produção do ficheiro, produção específica) e na auditoria da execução.
- Correção: o diagrama de carga carregado passa a ser aplicado pela data do calendário (1 de janeiro a 31 de dezembro, como diz o modelo), tal como o PV e os preços. Até aqui era aplicado por posição a partir do início do período de preços (1 de outubro), o que desfasava o consumo 9 meses em relação ao PV e aos preços. Se o ficheiro tiver datas e não começar a 1 de janeiro, os valores são colocados nas datas certas. Os resultados de projetos com diagrama de carga carregado mudam.
- Os CSV com linhas de título no topo com menos colunas do que os dados (como os do PVsol) deixam de dar erro.

## 0.13.10 (2026-12-14)
- Destino da produção PV: quando há PV cortado (curtailment), a aplicação e o relatório Word explicam porquê, com o número de horas e a energia cortada no 1.º ano. Sem limite de injeção, o otimizador só corta a injeção nas horas em que o preço de venda no mercado diário é negativo (já descontada a comissão de venda), porque injetar custaria dinheiro; em todas as outras horas o excedente é vendido no mercado ou carrega a bateria.

## 0.13.9 (2026-12-10)
- Preços aFRR e mFRR (ENTSO-E): quando a ENTSO-E está em baixo ou muito lenta, a simulação já não fica parada em "A preparar dados de mercado e PV...". Cada pedido espera no máximo 60 segundos (3 tentativas) e, ao primeiro sinal de falha, deixa de insistir nas restantes semanas. Nesse caso usa os últimos preços guardados (alinhados por semana, mesmo dia da semana e hora) e mostra um aviso, que também fica na auditoria da execução. Sem preços guardados, a simulação pára com uma mensagem clara.
- Alojamento no Azure: os dados descarregados (OMIE, PVGIS, ENTSO-E) podem ficar numa pasta persistente (variável GRIDFORCE_CACHE), para não se perderem quando a aplicação reinicia.

## 0.13.8 (2026-12-03)
- Biblioteca de projetos: depois de "Guardar projeto na biblioteca" ou "Gravar como...", o projeto aparece logo na lista "Projetos da biblioteca a abrir", sem ter de atualizar a página. A página volta a ler a lista depois de gravar, e os projetos gravados ou apagados há pouco entram logo na lista, mesmo quando o GitHub ainda devolve a lista antiga (pode demorar até cerca de 1 minuto).

## 0.13.7 (2026-12-03)
- PV em serviços de sistema: novo campo "Participação do PV em serviços de sistema" (separador Mercados), com "Não participa" (por omissão, como até aqui), "Automática (otimizada)" ou "Imposta" com a % da produção PV oferecida em serviços de sistema. Substitui o campo da 0.13.6 "% da produção PV para carregar a bateria".
- O PV oferece reserva a descer (aFRR e mFRR): quando ativada, reduz a produção. Recebe a banda aFRR, paga a energia ativada a descer e perde a venda dessa energia (PPA ou mercado); tudo aparece em linhas próprias do value stack. O PV não oferece reserva a subir, porque teria de produzir abaixo do possível.
- Nova tabela "Participação do PV em serviços de sistema" (% da produção PV em SS e só em mercados de energia / PPA) no relatório Word e na aplicação, onde o destino do PV passa a ter secção própria também para variantes só com PV.

## 0.13.6 (2026-12-03)
- Afetação imposta da bateria e do PV (separador Mercados, "Afetação da bateria e do PV"). Por omissão continua automática (o otimizador decide). Em "Imposta" indica-se a % da potência da bateria reservada para serviços de sistema (banda a subir aFRR + mFRR igual a essa % em todos os quartos de hora; carga e descarga nos mercados de energia limitadas ao resto) e a % da produção PV que carrega a bateria (em cada janela de otimização; o resto vai para o consumo e para a rede). Fica gravado no projeto.
- "Programação da bateria por mercado" passa a contar a banda oferecida (bloqueia a potência mesmo quando a oferta aFRR não é aceite), para bater certo com a afetação imposta. Os indicadores mostram a % da potência da bateria; a % da potência programada continua na tabela.
- Nova tabela "Destino da produção PV" (consumo, bateria, PPA, mercado, cortado) no relatório Word e na aplicação. O relatório indica se a afetação é automática ou imposta.

## 0.13.5 (2026-12-03)
- Novo cálculo do spread do mercado diário nos resultados (secção "Spread do mercado diário"): em cada dia, média dos preços das N horas mais caras menos média das N horas mais baratas, com preços de 15 minutos. Segue a definição do indicador diário de spread que o OMIE publica desde agosto de 2026 (base dos futuros de spread do OMIP): durações de 1, 2 e 4 horas (também 3, 6 e 8) e dois métodos, horas não consecutivas ou bloco contínuo.
- Zona Portugal ou Espanha (os preços espanhóis passam a ser lidos do mesmo ficheiro do OMIE), até 4 anos de histórico, com indicadores (média, P10/P90, mínimo e máximo, valor teórico por MW com 1 ciclo por dia), gráfico diário com média móvel de 30 dias, gráfico e tabela mensais, tabela por ano civil e descarga em Excel.
- Com uma simulação feita, compara mês a mês o spread realizado pela bateria (preço médio de descarga menos preço médio de carga no mercado diário) com o spread teórico para a duração da bateria, e a percentagem captada.

## 0.13.4 (2026-12-03)
- Nova secção "Programação da bateria por mercado" no relatório Word (PT/EN) e nos resultados da aplicação: percentagem da potência da bateria programada em serviços de sistema (aFRR, mFRR), em mercados de energia (diário e intradiário), no consumo do local e na carga com PV, e quanto tempo fica sem programação, no 1.º ano.
- Conta-se a potência atribuída a cada mercado em cada quarto de hora (MW·h): primeiro a carga e a descarga programadas, depois a banda de reserva adjudicada (aFRR só nas horas com oferta aceite). A tabela mostra também a energia descarregada e carregada por mercado, incluindo a energia ativada nas reservas, e um gráfico mensal com a repartição.

## 0.13.3 (2026-12-03)
- Novo campo "Quebra anual dos preços de serviços de sistema (%)", junto à escalada anual dos preços (0% por omissão). Reduz todos os anos, de forma composta, os preços de aFRR e mFRR (capacidade e ativação), para refletir a descida esperada com a entrada de mais baterias nestes mercados. Soma-se à escalada: com 3% de escalada e 5% de quebra, os serviços de sistema descem cerca de 2% por ano. O 1.º ano fica com os preços atuais.
- A quebra aparece no value stack anual, no cashflow, nas sensibilidades, na tabela "Preços aplicados por ano" e no relatório Word, e fica gravada no projeto. Projetos já gravados abrem com 0% (mesmos resultados).
- O despacho da bateria de cada ano não é re-otimizado com os preços mais baixos (como nas sensibilidades), por isso o resultado fica do lado prudente.

## 0.13.2 (2026-12-02)
- mFRR: a banda (capacidade) passa a ser valorizada. A ENTSO-E e a página de Serviços de Sistema da REN não publicam o preço da banda mFRR, que é contratada pela REN em leilões mensais e trimestrais convocados pela ERSE (produto específico BmFRR, só a subir). Novo campo "Preço de capacidade mFRR a subir (EUR/MW/h)" com valor por omissão de 36 EUR/MW/h: média de agosto a novembro de 2026, calculada a partir do custo mensal da banda mFRR publicado pela REN e dos 330 MW leiloados (180 MW trimestrais + 150 MW mensais; preços de reserva da ERSE de 10 e 8 EUR/MW por quarto de hora). Existe também o campo "a descer", com 0 por omissão e uma ajuda a explicar porquê: em Portugal não há banda mFRR a descer (a mFRR a descer é valorizada só pela energia ativada).
- Como os contratos são por um valor fixo de MW em todos os quartos de hora, a banda mFRR oferecida pela bateria fica constante em cada janela de otimização (semana ou dia).
- A capacidade aparece no value stack (linhas "mFRR subir/descer - capacidade"), na tabela "Preços aplicados por ano" (com escalada e comissão do agregador) e no relatório Word.

## 0.13.1 (2026-11-26)
- Gráficos de resultados: a legenda passa a ficar por baixo do gráfico, com o espaço ajustado ao número de entradas, e deixa de se sobrepor às barras quando há muitas fontes de valor (value stack, cashflow descontado, despacho num dia, sensibilidades e cashflow relativo).
- Relatório Word: as legendas dos gráficos (energia mensal, perfil diário, cashflow descontado e sensibilidades) também passam para baixo do gráfico. O gráfico da carteira de projetos segue a mesma regra.
- Cores do value stack mais distintas: o intradiário passa a verde-lima (venda) e lima claro (compra), para não se confundir com o mercado diário. As caixas da legenda deixam de parecer só contorno (mFRR).

## 0.13.0 (2026-11-24)
- Modelo Excel do diagrama de carga para descarregar no passo 1 (ao escolher "Carregar diagrama de carga"): um horário (8 760 horas) e um quarto-horário (35 040 intervalos de 15 min), com data e hora já preenchidas, coluna amarela para a potência média em kW, validação contra valores negativos e uma folha de instruções com o consumo anual resultante. Também em inglês.
- O carregamento passa a aceitar o Excel (.xlsx) diretamente, além do CSV, sem problemas de separadores ou de vírgula decimal.
- Mensagens claras ao carregar: modelo por preencher, linhas finais em falta, valores vazios (preenchidos por interpolação) e valores negativos.

## 0.12.1 (2026-11-24)
- Menu de navegação destacado: os 5 passos (Local e consumo, PV e bateria, Mercados, Variantes, Resultados) passam a estar numa coluna à esquerda, sempre visível ao descer a página, com o passo atual a verde. Os valores preenchidos mantêm-se ao mudar de passo. Em ecrãs estreitos (telemóvel) o menu fica em cima, em botões.

## 0.12.0 (2026-11-24)
- Bateria definida por potência (kW) e duração (h): a capacidade de armazenamento (kWh/MWh) passa a ser calculada como potência x horas. Os campos estão no separador 2 (lado da bateria) e na tabela de variantes do separador 4, sempre sincronizados. Projetos já gravados mantêm a mesma capacidade e os mesmos resultados (a duração é deduzida de kWh / kW).

## 0.11.3 (2026-11-24)
- Diagrama de carga (CSV): leitura corrigida para ficheiros com ponto e vírgula e vírgula decimal (formato português do Excel). Antes, nesses ficheiros, só a parte decimal era lida e as horas com valor inteiro ficavam vazias.
- Aceita cabeçalho ou não, colunas de data/hora antes do valor, dados horários, de 30 min ou de 15 min, e os dias de mudança de hora (8 759 ou 8 761 horas).
- Intervalos vazios passam a ser preenchidos por interpolação, com um aviso a dizer quantos eram, em vez de impedirem a simulação.

## 0.11.2 (2026-11-24)
- Relatório Word: deixa de haver páginas em branco entre secções (quando uma tabela enchia a página, o espaço a seguir passava sozinho para a página seguinte), e as notas por baixo das tabelas e gráficos ficam na mesma página que eles.

## 0.11.1 (2026-11-24)
- Correção: depois da atualização para a 0.11.0 a aplicação podia não arrancar (erro ao importar o PVGIS). A aplicação passa a recarregar os módulos pela ordem certa.

## 0.11.0 (2026-11-24)
- Montagem PV: fixo ou com seguidor (1 eixo horizontal N-S a rodar E-O, 1 eixo inclinado, 2 eixos). O perfil de produção vem do PVGIS para o tipo escolhido. Projetos já gravados continuam como fixo.

## 0.10.0 (2026-11-23)
- Licenciamento e ligação à rede como custo de investimento separado do equipamento.
- O&M e seguro em EUR/ano ou EUR/dia.
- Capex do equipamento: escolha explícita entre "calculado por EUR/kWp e EUR/kWh" e "valor fixo por variante"; quadro "Capex total usado na simulação" no separador 4.
- Separador 2 mostra a potência de pico PV (kWp) e a potência AC do inversor.
- Cenário base e valor incremental: comparar uma variante com a base ou com outra variante (VAL e TIR incrementais, cashflow relativo).
- Campo Cenário e "Cenários lado a lado" ao correr vários projetos (ex.: Investment Grade e Ultra Conservative).
- Tabela de preços aplicados por ano (mercados, PPA, aFRR/mFRR, O&M, seguro), também no Excel e no relatório.
- Fluxos de energia entre ativos e emissões evitadas (fator da rede 470 g CO2/kWh por omissão).
- "Gravar como..." para gravar uma nova versão ou um projeto novo sem substituir o original.
- Value stack com uma cor por fonte de valor e nota sobre a venda em mercado com PPA.

## 0.9.1 (2026-11-20)
- Botão "Novo projeto": limpa os campos próprios do projeto nos separadores 1 a 4 e mantém valores típicos nos restantes; avisa o que falta preencher antes de correr.
- Ao abrir outro projeto, todos os campos passam a mostrar os valores desse projeto, e mudar de língua já não apaga o que se escreveu.

## 0.9.0 (2026-11-20)
- Relatório Word da variante escolhida, em português ou inglês: resumo, energia (balanço, perfis mensal e diário), análise comercial (value stack, cashflow, custos, contas anuais, financiamento), sensibilidades e cenários P90/P50/P10, comparação de variantes, pressupostos e auditoria.
- Guia rápido para quem testa, dentro da aplicação e em Word, em português e inglês.

## 0.8.1 (2026-11-19)
- Contentor Docker e publicação automática da imagem, para alojamento próprio no Azure.
- "Perfil tipo de centro comercial" passa a chamar-se "Perfil tipo C&I" (os projetos guardados continuam a abrir).

## 0.8.0 (2026-11-19)
- Biblioteca de projetos partilhada (repositório privado), com guardar, abrir, apagar e "Selecionar todos".
- Botões "Guardar projeto na biblioteca" e "Descarregar projeto (.json)", incluindo diagrama de carga.
- Interface e Excel em inglês (seletor Português / English).
- VAL e TIR identificados também como NPV e IRR.
- Aviso 30 dias antes de a chave da biblioteca expirar.
- Ambientes de Qualidade e Produção, número de versão visível e este histórico.

## 0.7.0 (2026-11-19)
- Sensibilidades (tornado) de capex, opex, preços de energia, PPA, capacidade aFRR e ativações.
- Cenários P90/P50/P10 com preços OMIE de anos anteriores (Monte Carlo).
- Horizonte de despacho dia a dia (mais realista) ou semanal.
- Financiamento: dívida (anuidade ou amortização constante), DSCR mínimo, IRC com prejuízos reportados, TIR e VAL do acionista.
- Dados: anos OMIE fechados lidos dos ficheiros anuais; pedidos ENTSO-E mais robustos; cache de preços públicos.

## 0.6.0 (2026-11-19)
- Bateria: eficiências de carga e descarga, disponibilidade, consumos auxiliares.
- Degradação por ciclos e calendário, fim de vida, augmentation e substituição do PCS.
- Comissão do agregador/BSP, escalada de preços, valor residual, EBITDA, LCOS, contas anuais e auditoria da execução.
- Ajuste manual dos preços de capacidade aFRR.

## 0.5.0 (2026-11-19)
- Mercado intradiário contínuo (OMIE) e reserva mFRR (ativação, ENTSO-E).
- Limite de ciclos por dia da bateria.

## 0.4.0 (2026-11-19)
- aFRR com preços ENTSO-E e taxa de ofertas aceites.
- Abrir vários projetos .json e correr a carteira de uma vez; legendas dos gráficos corrigidas.

## 0.3.0 (2026-11-19)
- Parques sem consumo, venda PV a preço fixo (PPA), capex adicional, O&M e seguro.
- Abrir projeto a partir de ficheiro .json.

## 0.2.0 (2026-11-18)
- Identidade visual Enforce e tema escuro.

## 0.1.0 (2026-11-18)
- Primeira versão: motor de simulação PV + bateria (OMIE, PVGIS, tarifas ERSE) e interface Streamlit.
