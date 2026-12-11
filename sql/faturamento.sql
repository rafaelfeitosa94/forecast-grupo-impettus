-- Faturamento e TC (total de clientes) por loja/dia/tipo de venda.
-- Cópia, sem alterações, da query de vendas do coletor do ERP (erpimpettus/apps/coletor-pdv/sql/vendas.sql,
-- aba 'vendas' do arquitetura_banco_pdv.xlsx) — a mesma fonte do Panorama do ERP e do faturamento do
-- dashboard da Ação Copo 15 Anos. Mantida igual para os três projetos mostrarem os mesmos números.
-- extract.py divide esta consulta nas linhas "UNION ALL", roda cada ramo separadamente com o filtro
-- DATA_HORA >= 2026-01-01 e agrega por loja/dia (soma faturamento e TC dos tipos de venda).
-- (Rodar o UNION ALL inteiro de uma vez leva ~11 min no servidor; ramo a ramo é bem mais rápido.)
-- Atualizado em 2026-12-04 a partir do coletor do ERP.


SELECT * from vw_faturamento_bendito
UNION ALL
-- Consulta 1: Tabela VENDAS de bd_bendito
SELECT
    bd_bendito.dbo.LOJAS_BENDITO.LOJAS AS 'LOJA',
    bd_bendito.dbo.VENDAS.Column1#dataContabil AS 'DATA_HORA',
    (Column1#vlTotalRecebido - Column1#vlAcrescimo - Column1#vlTrocoDinheiro) AS 'FATURAMENTO',
    YEAR(bd_bendito.dbo.VENDAS.Column1#dataContabil) AS 'ANO',
    MONTH(bd_bendito.dbo.VENDAS.Column1#dataContabil) AS 'MES',
    CAST('BENDITO' AS VARCHAR(20)) AS 'MARCA',
    Column1#numPessoas AS 'TC',
    bd_bendito.dbo.LOJAS_BENDITO.MUNICÍPIO AS 'MUNICÍPIO',
bd_bendito.dbo.VENDAS.Column1#modoVendaId AS 'TIPO VENDA',
bd_bendito.dbo.LOJAS_BENDITO.UF
FROM 
    bd_bendito.dbo.VENDAS
LEFT JOIN 
    bd_bendito.dbo.LOJAS_BENDITO ON bd_bendito.dbo.VENDAS.Column1#loja = bd_bendito.dbo.LOJAS_BENDITO.ID
WHERE 
    Column1#cancelado = 'false' and Column1#dataContabil between '2022-01-02' and '2025-03-24'
UNION ALL
-- Consulta 2: Tabela TC_HORA de bd_buteco
select * from dbo.buteco_novo
union all
SELECT 
    FATURAMENTO.LOJA, 
    CONVERT(DATE, FATURAMENTO.DATA) AS DATA_HORA,
    SUM(FATURAMENTO.[Grande Total]) AS FATURAMENTO,
    YEAR(FATURAMENTO.DATA) AS ANO,
    MONTH(FATURAMENTO.DATA) AS MES,
    CAST('BUTECO' AS VARCHAR(20)) AS 'MARCA', 
    COALESCE(TOTAL_CLIENTES.TC, 0) AS TC, -- Garante que valores nulos sejam tratados como 0
    LOJAS_BUTECO.MUNICÍPIO AS MUNICÍPIO,
'3' AS 'TIPO VENDA',
LOJAS_BUTECO.UF
FROM 
    bd_buteco.dbo.FATURAMENTO
LEFT JOIN 
    bd_buteco.dbo.LOJAS_BUTECO 
    ON FATURAMENTO.LOJA = LOJAS_BUTECO.LOJA
LEFT JOIN (
    SELECT 
        LOJAS,
        CONVERT(DATE, DATA) AS DATA_HORA,
        SUM(TC) AS TC
    FROM 
        bd_buteco.dbo.TOTAL_CLIENTES
    GROUP BY 
        LOJAS,
        CONVERT(DATE, DATA)
) AS TOTAL_CLIENTES
    ON FATURAMENTO.LOJA = TOTAL_CLIENTES.LOJAS
    AND CONVERT(DATE, FATURAMENTO.DATA) = TOTAL_CLIENTES.DATA_HORA
WHERE 
    FATURAMENTO.LOJA IN ('BUT NITERÓI', 'BUT COLLAB ENGENHÃO')  -- Filtro de lojas
GROUP BY  
    FATURAMENTO.LOJA,  
    CONVERT(DATE, FATURAMENTO.DATA),  
    YEAR(FATURAMENTO.DATA),  
    MONTH(FATURAMENTO.DATA),  
    LOJAS_BUTECO.MUNICÍPIO,  
    TOTAL_CLIENTES.TC,
LOJAS_BUTECO.UF
UNION ALL
SELECT DISTINCT
    P.LOJA AS 'LOJA',
    P.DATA AS 'DATA_HORA',
    P.[Faturamento Bruto] 'FATURAMENTO',
    YEAR(P.DATA) AS 'ANO',
    MONTH(P.DATA) AS 'MES',
    CAST('ESPETTO' AS VARCHAR(20)) AS 'MARCA',
    P.[TOTAL CLIENTES] AS 'TC',
    L.MUNICÍPIO AS 'MUNICÍPIO',
'3' AS 'TIPO VENDA',
L.UF
FROM 
    bd_espetto.dbo.[BD VENDAS] P
LEFT JOIN 
    bd_espetto.dbo.BD_LOJAS L ON P.LOJA = L.LOJAS
WHERE 
    P.DATA >= '2022-01-01' and p.LOJA = 'ESP AEROPORTO SALVADOR'
UNION ALL
-- Consulta 3: Tabela BD VENDAS de bd_espetto
SELECT DISTINCT
    P.LOJA AS 'LOJA',
    P.DATA AS 'DATA_HORA',
    P.[Faturamento Bruto] - P.DELIVERY AS 'FATURAMENTO',
    YEAR(P.DATA) AS 'ANO',
    MONTH(P.DATA) AS 'MES',
    CAST('ESPETTO' AS VARCHAR(20)) AS 'MARCA',
    P.[TOTAL CLIENTES] AS 'TC',
    L.MUNICÍPIO AS 'MUNICÍPIO',
'3' AS 'TIPO VENDA',
L.UF
FROM 
    bd_espetto.dbo.[BD VENDAS] P
LEFT JOIN 
    bd_espetto.dbo.BD_LOJAS L ON P.LOJA = L.LOJAS
WHERE 
    P.DATA >= '2022-01-01' and p.LOJA <> 'ESP VALQUEIRE LOUNGE' and P.LOJA <> 'ESP PENINSULA'
union all 
SELECT DISTINCT
    P.LOJA AS 'LOJA',
    P.DATA AS 'DATA_HORA',
    P.DELIVERY AS 'FATURAMENTO',
    YEAR(P.DATA) AS 'ANO',
    MONTH(P.DATA) AS 'MES',
    CAST('ESPETTO' AS VARCHAR(20)) AS 'MARCA',
    P.[CLIENTES DELIVERY] AS 'TC',
    L.MUNICÍPIO AS 'MUNICÍPIO',
'2' AS 'TIPO VENDA',
L.UF
FROM 
    bd_espetto.dbo.[BD VENDAS] P
LEFT JOIN 
    bd_espetto.dbo.BD_LOJAS L ON P.LOJA = L.LOJAS
WHERE 
    P.DATA >= '2022-01-01' and p.LOJA <> 'ESP VALQUEIRE LOUNGE' and P.LOJA <> 'ESP PENINSULA'
UNION ALL
SELECT
    MTC.[LOJAS PARA] AS 'LOJA',
    MV.PersonalizarvendasdataVenda AS 'DATA_HORA',
    sum(mv.PersonalizarvendasvalLiquido) AS 'FATURAMENTO',
    YEAR(mv.PersonalizarvendasdataVenda) AS 'ANO',
    MONTH(mv.PersonalizarvendasdataVenda) AS 'MES',
    CAST('MANÉ' AS VARCHAR(20)) AS 'MARCA',
    ml.Column1tcLoja AS 'TC',
    MTC.MUNICÍPIO AS 'MUNICÍPIO',
'3' AS 'TIPO VENDA',
MTC.UF
FROM 
    bd_mane.dbo.MANE_VENDAS MV
LEFT JOIN 
    bd_mane.dbo.LOJAS_MANE MTC
    ON mv.Personalizarvendascnpj = MTC.CNPJ
LEFT JOIN
bd_mane.dbo.MANE_MOVIMENTACAO_LOJA ml
ON MTC.CNPJ = ml.Personalizar
AND MV.PersonalizarvendasdataVenda = ml.Column1dataMovimentacao
AND ml.codloja = MV.PersonalizarvendascodLoja
WHERE 
    mv.Personalizarvendascancelada = 'n' 
    AND mv.PersonalizarvendasdataVenda >= '2022-01-01' and mv.PersonalizarvendasdataVenda < '2025-03-31' and PersonalizarvendascodFranqueador = '1271'
group by 
MTC.[LOJAS PARA],
MV.PersonalizarvendasdataVenda,
ml.Column1tcLoja,
MTC.MUNICÍPIO,
MTC.UF
UNION ALL
select * from mane_2025_mais1
union ALL
SELECT * from vw_faturamento_espetto_CORRIGIDA3
UNION ALL 
SELECT bd_espetto_2025.DBO.BD_LOJAS_DEGUST.lojas AS 'LOJAS',
bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.dataVenda as 'DATA_HORA',
bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.valLiquido as 'FATURAMENTO',
year(bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.dataVenda) as 'ANO',
MONTH(bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.dataVenda) as 'MES',
'ESPETTO' AS 'MARCA',
bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.qtdClientes as 'TC',
'RIO DE JANEIRO' AS MUNICÍPIO,
bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.tipoVenda as 'TIPO VENDA',
'RJ' AS 'UF'
FROM bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE
JOIN bd_espetto_2025.DBO.BD_LOJAS_DEGUST
ON bd_espetto_2025.DBO.BD_LOJAS_DEGUST.id = bd_espetto_2025.DBO.BD_PENINSULA_VALQUEIRE.codLoja
where bd_espetto_2025.DBO.BD_LOJAS_DEGUST.lojas <> 'ESP PENINSULA'
UNION ALL 
SELECT * FROM vw_faturamento_buteco_CORRIGIDA3
UNION ALL
select * from vendas_sirene
union all
select * from villa_lobos_salao
union all
select * from faturamento_peninsula
