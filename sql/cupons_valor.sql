-- Valor de cada cupom (uma linha por cupom/comanda) a partir de 2026-01-01.
-- Mesmas fontes e filtros da consulta de cupons (sql/cupons.sql, a do coletor do ERP), trocando a
-- contagem pelo valor da comanda. Usada pelo filtro "Valor do cupom" e pelo gráfico de cupons por
-- faixa de valor. extract.py roda cada ramo separadamente e grava data/cupons_valor.parquet.
--
-- Alinhada em 2026-12-04 ao dashboard da Ação Copo 15 Anos (sp_dashboard_copo15):
--   Espetto / Mané ... comandas da bd_vendas_v3 (loja, dia, tipo de venda, controle); valor = CONSUMO da
--                      comanda = SUM(valLiquido) - SUM(valAcrescimo), sem taxa de serviço — a base da regra
--                      "comanda acima de R$ 250" daquele dashboard. Por isso a soma dos cupons não fecha
--                      com o faturamento (que inclui taxa de serviço e desconta cortesias).
--   Villa Lobos ...... vw_faturamento_villa_lobos_cupom, SUM(VALOR) por COMANDAS (1 cupom = 1 comanda).
--   Península ........ BD_VENDAS.TOT_CUPON somado por comanda (NUM_LANCTO); nos dias em que a BD_VENDAS
--                      não tem dados, soma de BD_PRODUTOS.TOTAL da comanda.
--   Bendito / Buteco . BD_tc_V2 (como a contagem de cupons do ERP), valLiquido somado por controle.
--   PRODUTOS SW (Espetto, sistema antigo) ... soma de valorTotal por movimentoId.
--   DESCONTOS (Buteco, sistema antigo) ...... Recebido.
--   bd_vendas (Sirène) ...................... VlrTotal (uma linha por venda; o NrCupom se repete no dia
--                                             entre turnos/caixas, mas são vendas distintas).
--
-- Colunas: LOJA, DATA, VALOR, MARCA

SELECT l.lojas AS 'LOJA', CAST(v.dataVenda AS DATE) AS 'DATA', SUM(v.valLiquido) - SUM(v.valAcrescimo) AS 'VALOR', 'ESPETTO' AS 'MARCA'
FROM bd_espetto_2025.dbo.bd_vendas_v3 v
JOIN bd_espetto_2025.dbo.BD_LOJAS_DEGUST l ON l.id = v.codLoja
WHERE v.cancelada = 'N' AND v.dataVenda >= '2025-01-01'
GROUP BY l.lojas, CAST(v.dataVenda AS DATE), v.tipoVenda, v.controle

union all

SELECT l.lojas AS 'LOJA', CAST(v.dataVenda AS DATE) AS 'DATA', SUM(v.valLiquido) - SUM(v.valAcrescimo) AS 'VALOR', 'MANÉ' AS 'MARCA'
FROM bd_mane_2025.dbo.bd_vendas_v3 v
JOIN bd_mane_2025.dbo.BD_LOJAS_DEGUST l ON l.id = v.codLoja
WHERE v.cancelada = 'N' AND v.dataVenda >= '2025-01-01'
GROUP BY l.lojas, CAST(v.dataVenda AS DATE), v.tipoVenda, v.controle

union all

SELECT l.lojas AS 'LOJA', CAST(p.dataVenda AS DATE) AS 'DATA', SUM(p.valLiquido) AS 'VALOR', 'BENDITO' AS 'MARCA'
FROM bd_bendito_2025.dbo.BD_tc_V2 p
JOIN bd_bendito_2025.dbo.BD_LOJAS_DEGUST l ON l.id = p.codLoja
WHERE p.cancelada = 'N' AND p.dataVenda >= '2025-01-01'
GROUP BY l.lojas, CAST(p.dataVenda AS DATE), p.tipoVenda, p.controle

union all

SELECT l.lojas AS 'LOJA', CAST(p.dataVenda AS DATE) AS 'DATA', SUM(p.valLiquido) AS 'VALOR', 'BUTECO' AS 'MARCA'
FROM bd_buteco_2025.dbo.BD_tc_V2 p
JOIN bd_buteco_2025.dbo.BD_LOJAS_DEGUST l ON l.id = p.codLoja
WHERE p.cancelada = 'N' AND p.dataVenda >= '2025-01-01'
GROUP BY l.lojas, CAST(p.dataVenda AS DATE), p.tipoVenda, p.controle

union all

SELECT L.LOJAS AS 'LOJA', CONVERT(DATE, P.data) AS 'DATA', SUM(TRY_CONVERT(float, REPLACE(P.valorTotal, ',', '.'))) AS 'VALOR', 'ESPETTO' AS 'MARCA'
FROM bd_espetto.dbo.[PRODUTOS SW] P
JOIN bd_espetto.dbo.BD_LOJAS L ON L.[LOJA ID] = P.lojaId
WHERE P.cancelado = 'false' AND P.data >= '2025-01-01'
GROUP BY L.LOJAS, CONVERT(DATE, P.data), P.movimentoId

union all

SELECT LOJA AS 'LOJA', CAST([Data Recebimento] AS DATE) AS 'DATA', [Recebido] AS 'VALOR', 'BUTECO' AS 'MARCA'
FROM bd_buteco.dbo.DESCONTOS
WHERE [Data Recebimento] >= '2025-01-01'

union all

SELECT l.lojas AS 'LOJA', CAST(v.DataMovimento AS DATE) AS 'DATA', v.VlrTotal AS 'VALOR', 'SÌRENE' AS 'MARCA'
FROM bd_sirene_2025.dbo.bd_vendas v
LEFT JOIN bd_sirene_2025.dbo.BD_LOJAS_CLOUDFY l ON l.id = v.NrEmpresa
WHERE v.DescSituacao = 'Finalizado' AND v.DataMovimento >= '2025-01-01'

union all

-- Villa Lobos (Zig): 1 cupom = 1 comanda da view, como a contagem de cupons do ERP e o dashboard dos copos.
SELECT LOJA AS 'LOJA', DATA AS 'DATA', SUM(VALOR) AS 'VALOR', 'ESPETTO' AS 'MARCA'
FROM vw_faturamento_villa_lobos_cupom
WHERE DATA > '2026-01-22'
GROUP BY LOJA, DATA, COMANDAS

union all

-- Península (PDV próprio; DATA em texto dd/mm/aaaa; comanda = NUM_LANCTO): TOT_CUPON da BD_VENDAS por comanda…
SELECT 'ESP PENÍNSULA' AS 'LOJA', TRY_CONVERT(DATE, DATA, 103) AS 'DATA', SUM(TOT_CUPON) AS 'VALOR', 'ESPETTO' AS 'MARCA'
FROM bd_peninsula_frest.dbo.BD_VENDAS
WHERE TRY_CONVERT(DATE, DATA, 103) >= '2025-01-01'
GROUP BY TRY_CONVERT(DATE, DATA, 103), NUM_LANCTO

union all

-- …e, nos dias em que a BD_VENDAS não tem dados, a soma dos produtos (BD_PRODUTOS.TOTAL) de cada comanda.
-- NOT EXISTS, e não NOT IN: com NOT IN sobre TRY_CONVERT (que pode dar NULL) o SQL Server 2014 relê a
-- BD_VENDAS a cada linha da BD_PRODUTOS (as duas sem índice) — 25 min para o mesmo resultado que sai em ~3 s.
SELECT 'ESP PENÍNSULA' AS 'LOJA', TRY_CONVERT(DATE, p.DATA, 103) AS 'DATA', SUM(p.TOTAL) AS 'VALOR', 'ESPETTO' AS 'MARCA'
FROM bd_peninsula_frest.dbo.BD_PRODUTOS p
WHERE TRY_CONVERT(DATE, p.DATA, 103) >= '2025-01-01'
  AND NOT EXISTS (
      SELECT 1 FROM bd_peninsula_frest.dbo.BD_VENDAS v
      WHERE TRY_CONVERT(DATE, v.DATA, 103) = TRY_CONVERT(DATE, p.DATA, 103))
GROUP BY TRY_CONVERT(DATE, p.DATA, 103), p.NUM_LANCTO
