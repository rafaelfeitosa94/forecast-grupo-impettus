-- Venda de produtos por loja/dia/produto — query enviada pelo B.I. (a mesma fonte do coletor do ERP,
-- erpimpettus/apps/coletor-pdv/sql/produto.sql), copiada como está.
-- extract.py divide a consulta nas linhas "UNION ALL", roda cada ramo separadamente envolvido numa subconsulta
-- que filtra TRY_CONVERT(date, DATA) >= 2025-01-01 e agrupa por DIA (ignorando a hora), loja, marca e produto.

select
	bd_bendito.dbo.LOJAS_BENDITO.LOJAS AS 'LOJA',
	bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#dtLancamento AS 'DATA',
	bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#codMaterialStr AS 'COD. PRODUTO',
	bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#descricao AS 'PRODUTO',
	sum(bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#quantidade) AS 'QUANTIDADE',
	sum(bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#valorTotal) AS 'VALOR',
	bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#modoVendaId as 'TIPO VENDA',
	'BENDITO' AS 'MARCA'
from
	bd_bendito.dbo.PRODUTOS_VENDIDOS
left join
	bd_bendito.dbo.LOJAS_BENDITO
	ON bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#loja = bd_bendito.dbo.LOJAS_BENDITO.ID
	where Content#data#cancelado = 'false'
	and Content#data#dtLancamento >= '2025-01-01'
	and bd_bendito.dbo.PRODUTOS_VENDIDOS.Content#data#quantidade >= '1'
	and Content#data#dtLancamento < '2025-03-24'
	and Content#data#valorUnitario > 1
	group by
		Content#data#dtLancamento,
		Content#data#codMaterialStr,
		Content#data#descricao,
		LOJAS, Content#data#modoVendaId

union all

select
	LOJAS as 'LOJA',
	DATA AS 'DATA',
	COD_PRODUTO as 'COD. PRODUTO',
	PRODUTO,
	QUANTIDADE,
	[VALOR TOTAL] AS VALOR,
	'3' AS 'TIPO VENDA',
	'BUTECO' AS 'MARCA'
from bd_buteco.dbo.PRODUTOS
where DATA >= '2025-01-01' and [VALOR TOTAL] > 1

union all

select
	[LOJAS PARA] as 'LOJA',
	ContentvendasdataVenda as 'DATA',
	ContentvendasitenscodProduto as 'COD. PRODUTO',
	ContentvendasitensdescricaoProduto AS 'PRODUTO',
	SUM(Contentvendasitensquantidade) AS 'QUANTIDADE',
	SUM(ContentvendasitensvalTotal) AS 'VALOR',
	'3' as 'TIPO VENDA',
	'MANÉ' as 'MARCA'
from bd_mane.dbo.MANE_PRODUTOS_VENDIDOS
left join bd_mane.dbo.LOJAS_MANE
on bd_mane.dbo.LOJAS_MANE.CNPJ = Contentvendascnpj
where Contentvendasitenscancelado = 'N'
AND ContentvendasdataVenda >= '2024-01-01'
AND ContentvendasdataVenda < '2024-12-31'
and bd_mane.dbo.MANE_PRODUTOS_VENDIDOS.Contentvendasitensquantidade >='1'
and ContentvendasitensvalUnitario > 1
GROUP BY
	[LOJAS PARA],
	ContentvendasdataVenda,
	ContentvendasitenscodProduto,
	ContentvendasitensdescricaoProduto

union all

select lojas as 'LOJA',
		dataVenda AS 'DATA',
		codProduto AS 'COD. PRODUTO',
		descricaoProduto AS 'PRODUTO',
		SUM(quantidade) AS 'QUANTIDADE',
		SUM(valTotal) AS 'VALOR',
		tipoVenda as 'TIPO VENDA',
		'ESPETTO' AS 'MARCA'
from bd_espetto_2025.dbo.BD_PRODUTOS_V2
left join bd_espetto_2025.dbo.BD_LOJAS_DEGUST
ON bd_espetto_2025.dbo.BD_LOJAS_DEGUST.id = bd_espetto_2025.dbo.BD_PRODUTOS_V2.codLoja
where cancelado = 'N' and dataVenda >= '2025-03-24' and quantidade >= 1 and valUnitario > 1
group by lojas,
		dataVenda,
		codProduto,
		descricaoProduto, tipoVenda

union all

select lojas as 'LOJA',
		dataVenda AS 'DATA',
		codProduto AS 'COD. PRODUTO',
		descricaoProduto AS 'PRODUTO',
		SUM(quantidade) AS 'QUANTIDADE',
		SUM(valTotal) AS 'VALOR',
		tipoVenda as 'TIPO VENDA',
		'MANÉ' AS 'MARCA'
from bd_mane_2025.dbo.BD_PRODUTOS_V2
left join bd_mane_2025.dbo.BD_LOJAS_DEGUST
ON bd_mane_2025.dbo.BD_LOJAS_DEGUST.id = bd_mane_2025.dbo.BD_PRODUTOS_V2.codLoja
where cancelado = 'N' and dataVenda >= '2025-01-01' and quantidade >= 1 and valUnitario > 1
group by lojas,
		dataVenda,
		codProduto,
		descricaoProduto, tipoVenda

union all

select lojas as 'LOJA',
		dataVenda AS 'DATA',
		codProduto AS 'COD. PRODUTO',
		descricaoProduto AS 'PRODUTO',
		SUM(quantidade) AS 'QUANTIDADE',
		SUM(valTotal) AS 'VALOR',
		tipoVenda as 'TIPO VENDA',
		'BENDITO' AS 'MARCA'
from bd_bendito_2025.dbo.BD_PRODUTOS_V2
left join bd_bendito_2025.dbo.BD_LOJAS_DEGUST
ON bd_bendito_2025.dbo.BD_LOJAS_DEGUST.id = bd_bendito_2025.dbo.BD_PRODUTOS_V2.codLoja
where cancelado = 'N' and dataVenda >= '2025-03-24' and quantidade >= 1 and valUnitario > 1
group by lojas,
		dataVenda,
		codProduto,
		descricaoProduto, tipoVenda

union all

select lojas as 'LOJA',
		dataVenda AS 'DATA',
		codProduto AS 'COD. PRODUTO',
		descricaoProduto AS 'PRODUTO',
		SUM(quantidade) AS 'QUANTIDADE',
		SUM(valTotal) AS 'VALOR',
		tipoVenda as 'TIPO VENDA',
		'BUTECO' AS 'MARCA'
from bd_buteco_2025.dbo.BD_PRODUTOS_V2
left join bd_buteco_2025.dbo.BD_LOJAS_DEGUST
ON bd_buteco_2025.dbo.BD_LOJAS_DEGUST.id = bd_buteco_2025.dbo.BD_PRODUTOS_V2.codLoja
where cancelado = 'N' and dataVenda >= '2025-03-24' and quantidade >= 1 and valUnitario > 1
group by lojas,
		dataVenda,
		codProduto,
		descricaoProduto, tipoVenda

union all

select * from prod_villa_lobbos_del

union all

select * from prod_villa_lobos_salao

union all

select * from produtos_peninsula

union all

select * from produtos_sirene
