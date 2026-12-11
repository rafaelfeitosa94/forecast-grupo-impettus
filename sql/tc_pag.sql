-- "TC P/ PAG": clientes contados pelos pagamentos (cada pagamento = 1 cliente), por loja/dia/tipo de venda.
-- Cópia, sem alterações, da query do coletor do ERP (erpimpettus/apps/coletor-pdv/sql/tc_pag.sql, versão de
-- 03/12/2026, com a view tc_hora_villa_lobos_salao no fim). Corrige o TC lançado errado à mão no PDV:
-- extract.py soma os tipos de venda por loja/dia e usa, em cada loja e dia, o MAIOR entre o TC da consulta de
-- faturamento e este (regra dos Clientes (TC) do Panorama do ERP e do dashboard da Ação Copo 15 Anos).
-- Loja/dia sem linha aqui fica só com o TC do faturamento.
-- extract.py divide esta consulta nas linhas "UNION ALL" e roda cada ramo com o filtro DATA >= 2026-01-01.


select lojas as LOJA,
		dataVenda AS DATA,
		COUNT(controle) as TC,
		tipoVenda AS 'TIPO DE VENDA',
		'MANÉ' AS MARCA

from bd_MANE_2025.dbo.BD_PAGAMENTOS_V2
join bd_MANE_2025.dbo.BD_LOJAS_DEGUST
on bd_MANE_2025.dbo.BD_LOJAS_DEGUST.id = bd_MANE_2025.dbo.BD_PAGAMENTOS_V2.codLoja

WHERE cancelada = 'N' and receita <> 'cortesia' and receita <> '(IFOOD) OUTROS'

GROUP BY lojas,
		dataVenda,
		tipoVenda

UNION ALL

select lojas as LOJA,
		dataVenda AS DATA,
		COUNT(controle) as TC,
		tipoVenda AS 'TIPO DE VENDA',
		'BENDITO' AS MARCA

from bd_bendito_2025.dbo.BD_PAGAMENTOS_V2
join bd_bendito_2025.dbo.BD_LOJAS_DEGUST
on bd_bendito_2025.dbo.BD_LOJAS_DEGUST.id = bd_bendito_2025.dbo.BD_PAGAMENTOS_V2.codLoja

WHERE cancelada = 'N' and receita <> 'cortesia' and receita <> '(IFOOD) OUTROS'

GROUP BY lojas,
		dataVenda,
		tipoVenda

UNION ALL

select lojas as LOJA,
		dataVenda AS DATA,
		COUNT(controle) as TC,
		tipoVenda AS 'TIPO DE VENDA',
		'ESPETTO' AS MARCA

from bd_espetto_2025.dbo.BD_PAGAMENTOS_V2
join bd_espetto_2025.dbo.BD_LOJAS_DEGUST
on bd_espetto_2025.dbo.BD_LOJAS_DEGUST.id = bd_espetto_2025.dbo.BD_PAGAMENTOS_V2.codLoja

WHERE cancelada = 'N' and receita <> 'cortesia' and receita <> '(IFOOD) OUTROS'

GROUP BY lojas,
		dataVenda,
		tipoVenda

union all

select lojas as LOJA,
		dataVenda AS DATA,
		COUNT(controle) as TC,
		tipoVenda AS 'TIPO DE VENDA',
		'BUTECO' AS MARCA

from bd_buteco_2025.dbo.BD_PAGAMENTOS_V2
join bd_buteco_2025.dbo.BD_LOJAS_DEGUST
on bd_buteco_2025.dbo.BD_LOJAS_DEGUST.id = bd_buteco_2025.dbo.BD_PAGAMENTOS_V2.codLoja

WHERE cancelada = 'N' and receita <> 'cortesia' and receita <> '(IFOOD) OUTROS'

GROUP BY lojas,
		dataVenda,
		tipoVenda

UNION ALL

select l.lojas as LOJA,
		P.DataPagto as DATA,
		count (p.NrCupom) as TC,
		CASE
			WHEN P.NomeProdutoCartao in ('ifood') then 2
			else 3
		end as [TIPO DE VENDA],
		'SÌRENE' as MARCA

from bd_sirene_2025.dbo.BD_PAGAMENTOS p
left join bd_sirene_2025.dbo.BD_LOJAS_CLOUDFY l
on l.nome_loja = p.Filial


GROUP BY l.lojas, p.DataPagto, NomeProdutoCartao

union all

select * from tc_hora_villa_lobos_salao
