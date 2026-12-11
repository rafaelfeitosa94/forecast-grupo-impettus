# Forecast · Grupo Impettus

Dashboard de **análise preditiva** de vendas do Grupo Impettus (Mané, Espetto Carioca, Buteco Seu Rufino,
Momento Bendito e Sirène): faturamento, TC, cupons e produtos, com **realizado, projeção e ano −1**,
uma aba dedicada a **Amstel e Praya** e uma aba de **Apresentação** com os insights dessas duas marcas.

- Capa com login (usuário `mkt`; senha nas variáveis de ambiente).
- Filtros na **sidebar** (mostrar/ocultar): Marca, Loja e Produto (multiselect com busca), Data (período
  de/até + slider + **estações do ano**) e Valor do cupom (faixa de/até + slider).
- Tema **claro e escuro**; identidade visual (logo, cores, tipografia e grafismo) da marca filtrada, a partir
  dos manuais de marca. A Mané usa no dashboard a mesma tipografia formal do Espetto (Anton + Work Sans).

## Abas

| Aba | O que mostra | Filtros que valem |
|---|---|---|
| Visão geral | Faturamento, TC e cupons: projeção, atual, ano −1 e faixa provável; ticket médio; evolução diária/semanal; marcas; lojas; destaques | todos |
| Produtos | Quantidade, valor, projeção de quantidade e de valor, ano −1, **volume adicional projetado**, **% de crescimento** e **evolução esperada** (sparkline) de cada produto; exportação CSV | marca, loja, data, produto |
| Amstel & Praya | Análise individual de todos os itens com "AMSTEL" e com "PRAYA" na descrição: totais, evolução semanal, formatos (chopp/caneca, long neck, 600 ml, lata, balde), produtos e lojas | marca, loja, data, produto |
| Apresentação | Slides com os insights de Amstel e Praya (manchete, números, narrativa automática e gráficos); botão de tela cheia | **somente data e marca** |

### Estações (atalhos de data)

Verão 2025/26 (21/12/2025–19/03/2026), **Outono 2026** (20/03–20/06), **Inverno 2026** (21/06–21/09),
**Primavera 2026** (22/09–20/12) e **Verão 2026/27** (21/12/2026–19/03/2027). Também há "últimos 30 dias",
"próximos 30/90 dias" e "ano 2026". O período padrão é a estação em curso.

## Definições

- **Atual** = realizado no período até o último dia completo com dados.
- **Projeção** = atual + previsão para os dias restantes do período (fechamento do período). Período já
  encerrado: projeção = atual.
- **Ano −1** = as mesmas datas 52 semanas antes (364 dias: mesmo dia da semana). A base começa em
  01/01/2025, então só períodos a partir de 2026 têm ano −1 completo.
- **Volume adicional projetado** = projeção − ano −1. **Crescimento** = projeção ÷ ano −1 − 1.
- **Valor do cupom**: o filtro mantém só os cupons com valor na faixa. Cupons = cupons × participação dos
  cupons da faixa; TC idem; faturamento = faturamento × participação do valor da faixa (por loja e dia).
  Na projeção usa-se a participação das últimas 8 semanas de cada loja. Lojas sem valor por cupom saem
  do recorte (o dashboard avisa). Não se aplica a produtos (a venda de produtos não tem o cupom).

## Fonte dos dados (a mesma do ERP)

As queries são as do **coletor do ERP** (o que roda no SRVTESTE, `erpimpettus/apps/coletor-pdv/sql/`), as
mesmas do dashboard de Ticket Médio:

| Arquivo | Uso |
|---|---|
| `sql/faturamento.sql` | `vendas.sql` do coletor: faturamento e TC das vendas por loja/dia |
| `sql/cupons.sql` | `cupons.sql` do coletor: cupons (comandas) por loja/dia |
| `sql/tc_pag.sql` | `tc_pag.sql` do coletor: TC P/ PAG |
| `sql/cupons_valor.sql` | valor de cada cupom (filtro Valor do cupom), a partir de 2025 |
| `sql/produtos.sql` | query de produtos do B.I., agrupada por **dia** (sem hora), loja e produto |

Lojas fora da query de produtos (ESP Jundiaí, ESP Aeroporto Salvador, ESP Santos, ESP São Francisco,
MAN Vila Isabel) têm faturamento/TC/cupons, mas não produtos. Regras do Panorama do ERP: **TC = maior entre o TC das vendas e a TC P/ PAG** (loja/dia); dia sem venda não
conta clientes nem cupons. Nada antes de 01/01/2025 (piso do coletor). Produtos são agrupados pela
descrição normalizada (maiúsculas, sem acento).

## De-para Amstel e Praya

A aba **Amstel & Praya** e a **Apresentação** (com os logos `web/assets/amstel_logo.png` e `praya_logo.png`, ambos 512 × 512) somam os produtos do PDV por item padronizado, usando `depara_amstel_praya.csv` (uma linha por marca + produto; separador `;`).

| Marca | Itens |
|---|---|
| Mané | 600 ml, Long neck, Caneca, Tulipa (garotinho e chopp promocional entram em Tulipa) |
| Buteco | 600 ml, Long neck, Caneca, Caldereta (garotinho e chopp 300 ml entram em Caldereta; 500 ml em Caneca) |
| Espetto | 600 ml, Long neck, Caneca, Tulipa (copo 300/400 ml e garotinho em Tulipa; copo 500 ml em Caneca) |
| Sirène | 600 ml, Long neck, Chopp, Litrão (Pilsen 1 litro); o growler de 1 L conta como 2 canecas |

- **unidades**: baldes são desmembrados. Um balde de 4 × 600 ml vale 4 unidades de 600 ml, e um balde de long neck soma em Long neck. Um balde sem quantidade no nome recebe a quantidade de outro balde de mesmo preço.
- **fator_valor**: num combo com comida (espetão, tábua, petisqueira), só a parte da bebida entra no valor, calculada pelo preço médio do item na marca.
- O **Amstel Vibes** fica fora da análise (item `Excluir`).
- Ao passar o mouse sobre um item, aparece em quais lojas ele vende e quanto cada uma representa.
- No Buteco, o que não é 600 ml, long neck, caneca ou caldereta fica **fora da análise** (item `Excluir`): o chopp liberado, que é uma ação, e o combo Hora do Rufino.
- Pode editar o CSV à mão. `python depara.py` só acrescenta produtos novos e mantém as linhas editadas; `python depara.py --refazer` regera o arquivo pelas regras. O `publicar.py` roda esse passo sozinho.

A **1ª venda** de cada produto e de cada item é a data da primeira venda nas lojas do recorte. A base começa em 01/01/2025, então essa data aparece como "início da base".

## Projeção: Prophet

`forecast.py` usa o **Prophet** (Meta), feito para séries de negócio com horizontes médios e longos:
tendência com mudanças de inclinação, **sazonalidade semanal** (fim de semana), **feriados do Brasil**
(+ réveillon, véspera de Natal, Dia dos Namorados, carnaval com janela) e **sazonalidade anual**, que
liga sozinha quando a base tiver 2 anos completos (jan/2027). Com menos de 2 anos ela piorava a
projeção — o modelo copiava picos atípicos do único ano disponível (ex.: dezembro/2025). Backtest por
estação (modelo treinado sem o período e comparado ao realizado, faturamento do grupo): Outono 2026
+1,6%, Inverno 2026 +1,4%, Primavera 2026 −5,3%, últimas 8 semanas −3,9% → **erro médio 3,1%** (com a
sazonalidade anual forçada: 6,4%). Modo multiplicativo (os efeitos escalam com o tamanho da loja).

- **Faturamento, TC e cupons**: um modelo por loja e indicador (as projeções somam para qualquer filtro de
  marca/loja), com faixa de 80%. Lojas com menos de 120 dias usam a média por dia da semana das últimas
  8 semanas; lojas sem venda há mais de 21 dias ficam sem projeção.
- **Produtos**: Prophet para os ~450 produtos de maior valor e para todos os Amstel/Praya (série do grupo); os
  de baixo giro usam a média semanal recente. A quantidade é distribuída entre as lojas pela participação de
  cada uma nas últimas 8 semanas; valor = quantidade × preço médio recente da loja.
- **Validação**: a cada rodada o backtest por estação é refeito e aparece no dashboard (nota do gráfico).
- Horizonte: até 31/03/2027 (cobre o Verão 2026/27).

O Prophet roda **só na máquina da coleta**; o Vercel recebe as projeções prontas (`data/previsao.npz`) e
apenas soma/filtra com numpy.

## Rodar localmente

```powershell
pip install -r requirements-local.txt
copy .env.exemplo .env        # preencha o SQL Server e a senha do dashboard
python publicar.py --sem-enviar   # coleta (até ~15 min) + projeções (~5 min)
.\iniciar.bat                     # http://localhost:8060
```

`python extract.py --cache` reconsolida a partir de `data/cache/` sem ir ao banco.

## Publicar no GitHub + Vercel

1. Crie um repositório **privado** no GitHub (os dados de venda vão junto do código) e, nesta pasta:
   ```powershell
   git remote add origin https://github.com/<usuario>/forecast-grupo-impettus.git
   git push -u origin main
   ```
2. No Vercel: *Add New → Project → Import* o repositório (o preset FastAPI é detectado pelo `vercel.json`).
3. Em *Settings → Environment Variables* cadastre `DASH_LOGIN=mkt`, `DASH_SENHA` e `DASH_SECRET` (texto
   aleatório longo) e faça *Redeploy*.
4. Para atualizar à mão: `python publicar.py` (coleta, projeta, faz commit dos dados e `git push`; o Vercel
   publica sozinho).

### Atualização diária automática (D-1)

O SQL Server só responde na rede da empresa, então a rotina roda no **Agendador de Tarefas do Windows** de uma
máquina dessa rede, não no GitHub.

- **Tarefa:** `Forecast Grupo Impettus - atualizacao D-1`, todo dia às **06:30**, depois da rodada das 23:59 do
  coletor do ERP. Roda `atualizar_diario.ps1`, que chama o `publicar.py`, e os dados vão até ontem.
- **Se o computador estiver desligado às 06:30**, a tarefa roda assim que ele for ligado. Se falhar (por
  exemplo, fora da rede), tenta de novo 2 vezes, a cada 30 minutos.
- **Só roda com o usuário logado**, para usar a credencial do GitHub salva no Windows.
- **Log:** `data\logs\publicar_AAAA-MM-DD_HHmm.log` (ficam os últimos 30).
- **Rodar agora:** `Start-ScheduledTask -TaskName 'Forecast Grupo Impettus - atualizacao D-1'`
- **Ver o resultado:** `Get-ScheduledTaskInfo -TaskName 'Forecast Grupo Impettus - atualizacao D-1'`
  (`LastTaskResult` 0 = ok)
- **Levar para outra máquina** (por exemplo o SRVTESTE, que fica sempre ligado):
  1. Clone o repositório.
  2. Copie o `.env`.
  3. Instale `requirements-local.txt`.
  4. Recrie a tarefa apontando para o `atualizar_diario.ps1` daquela pasta.

## Estrutura

| Caminho | O que é |
|---|---|
| `extract.py` | coleta ramo a ramo (UNION ALL) e grava `data/kpi.npz`, `cupons.npz`, `produtos.npz`, `meta.json` |
| `forecast.py` | projeções Prophet → `data/previsao.npz` |
| `publicar.py` | extract + forecast + commit/push dos dados |
| `app.py` | FastAPI: capa/login (cookie assinado), `/api/meta`, `/api/painel`, `/api/foco`, `/api/apresentacao` |
| `web/` | `index.html`, `login.html`, `style.css`, `app.js`, `themes.js` (tokens por marca) e `assets/` (logos e grafismos dos manuais) |
