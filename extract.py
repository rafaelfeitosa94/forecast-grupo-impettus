"""
Extração dos dados do Forecast Grupo Impettus.

Fontes (as mesmas do coletor do ERP que roda no SRVTESTE e do dashboard de Ticket Médio):
  sql/faturamento.sql  -> faturamento e TC das vendas por loja/dia   (vendas.sql do coletor)
  sql/cupons.sql       -> cupons (comandas) por loja/dia              (cupons.sql do coletor)
  sql/tc_pag.sql       -> "TC P/ PAG" (clientes pelos pagamentos)     (tc_pag.sql do coletor)
  sql/cupons_valor.sql -> valor de cada cupom (filtro "Valor do cupom")
  sql/produtos.sql     -> venda de produtos (query do B.I.), agrupada por DIA (sem hora)

Regras do ERP (Panorama):
  - TC (clientes) = em cada loja e dia, o MAIOR entre o TC das vendas e a TC P/ PAG;
  - dia sem venda (sem faturamento nem TC na consulta de vendas) não conta clientes nem cupons.

Cada consulta é dividida nas linhas "UNION ALL" e roda ramo a ramo (muito mais rápido no SQL Server
do que o UNION ALL inteiro). O resultado bruto de cada fonte fica em data/cache/*.parquet e a saída
compacta (numpy) em data/*.npz + data/meta.json, lidos pelo servidor (app.py).

Uso:
  python extract.py                  # coleta tudo
  python extract.py --cache          # só reconsolida a partir de data/cache (sem banco)
  python extract.py --fontes produtos,cupons_valor
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
import warnings
from datetime import date, datetime

import numpy as np
import pandas as pd
from dotenv import load_dotenv

warnings.filterwarnings("ignore", message=".*pandas only supports SQLAlchemy.*")

ROOT = os.path.dirname(os.path.abspath(__file__))
SQL_DIR = os.path.join(ROOT, "sql")
DATA_DIR = os.path.join(ROOT, "data")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
DATA_INICIO = "2025-01-01"          # piso do coletor do ERP; dá o "ano -1" de 2026
D0 = date(2025, 1, 1)               # dia 0 dos índices de dia (int16)

load_dotenv(os.path.join(ROOT, ".env"))

MARCAS = {
    "BENDITO": "Momento Bendito",
    "BUTECO": "Buteco Seu Rufino",
    "ESPETTO": "Espetto Carioca",
    "MANE": "Mané",
    "SIRENE": "Sirène",
}

FONTES = {  # nome -> coluna de data
    "faturamento": "DATA_HORA",
    "cupons": "DATA",
    "tc_pag": "DATA",
    "cupons_valor": "DATA",
    "produtos": "DATA",
}

_UNION_RE = re.compile(r"^\s*union\s+all\s*$", re.IGNORECASE | re.MULTILINE)


def conn_string() -> str:
    return (
        f"DRIVER={{{os.getenv('DB_DRIVER', 'ODBC Driver 17 for SQL Server')}}};"
        f"SERVER={os.getenv('DB_SERVER')};DATABASE={os.getenv('DB_NAME', 'master')};"
        f"UID={os.getenv('DB_USER')};PWD={os.getenv('DB_PASSWORD')};TrustServerCertificate=yes"
    )


def norm(s) -> str:
    """Maiúsculas, sem acento, sem espaços extras."""
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.upper().split())


def marca_key(s) -> str:
    k = norm(s)
    for key in MARCAS:
        if key in k:
            return key
    return k or "OUTRAS"


def strip_comments(sql: str) -> str:
    return "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))


def branches(name: str) -> list[str]:
    with open(os.path.join(SQL_DIR, f"{name}.sql"), encoding="utf-8") as f:
        sql = strip_comments(f.read())
    return [b.strip() for b in _UNION_RE.split(sql) if b.strip()]


def _fonte(b: str) -> str:
    m = re.search(r"\bfrom\s+((?:\[[^\]]*\]|\w+)(?:\.(?:\[[^\]]*\]|\w+))*)", b, re.IGNORECASE)
    return m.group(1).replace("[", "").replace("]", "") if m else b.strip().splitlines()[0][:50]


def log(msg: str):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# --------------------------------------------------------------------------- coleta

def _consulta(name: str, b: str) -> str:
    col = FONTES[name]
    if name == "produtos":
        # agrupa por DIA (ignora a hora), loja, marca e produto já no servidor: menos linhas trafegando
        d = f"TRY_CONVERT(date, q.[{col}])"
        return (f"SELECT q.[LOJA] AS LOJA, q.[MARCA] AS MARCA, q.[PRODUTO] AS PRODUTO, {d} AS DATA, "
                f"SUM(TRY_CONVERT(float, q.[QUANTIDADE])) AS QTD, SUM(TRY_CONVERT(float, q.[VALOR])) AS VALOR "
                f"FROM (\n{b}\n) q WHERE {d} >= '{DATA_INICIO}' "
                f"GROUP BY q.[LOJA], q.[MARCA], q.[PRODUTO], {d}")
    return f"SELECT * FROM (\n{b}\n) q WHERE TRY_CONVERT(date, q.[{col}]) >= '{DATA_INICIO}'"


def coletar(name: str, cn) -> pd.DataFrame:
    bs = branches(name)
    log(f"{name}: {len(bs)} ramos")
    parts = []
    for i, b in enumerate(bs, 1):
        fonte = _fonte(b)
        t = time.time()
        try:
            df = pd.read_sql(_consulta(name, b), cn)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"{name} ramo {i} ({fonte}) falhou: {str(e)[:400]}") from e
        df.columns = [norm(c) for c in df.columns]
        log(f"  {name} {i}/{len(bs)}: {len(df):,} linhas em {time.time() - t:.1f}s ({fonte})")
        parts.append(df)
    df = pd.concat(parts, ignore_index=True, sort=False)
    os.makedirs(CACHE_DIR, exist_ok=True)
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype(str)
    df.to_parquet(os.path.join(CACHE_DIR, f"{name}.parquet"), index=False)
    return df


def ler_cache(name: str) -> pd.DataFrame:
    return pd.read_parquet(os.path.join(CACHE_DIR, f"{name}.parquet"))


# --------------------------------------------------------------------------- consolidação

def _dia(s: pd.Series) -> pd.Series:
    d = pd.to_datetime(s.astype(str).str.slice(0, 10), errors="coerce", format="%Y-%m-%d").dt.normalize()
    return ((d - pd.Timestamp(D0)).dt.days)


def consolidar_kpi(fat, cup, tcp):
    fat = fat.copy()
    fat["DIA"] = _dia(fat["DATA_HORA"])
    if "LOJAS" in fat.columns:  # alguns ramos chamam a coluna de LOJAS
        fat["LOJA"] = fat["LOJA"].where(fat["LOJA"].notna(), fat["LOJAS"])
    fat["LOJA"] = fat["LOJA"].fillna("").astype(str).str.strip()
    fat = fat[~fat["LOJA"].isin(["", "None", "nan"])]
    fat["K_LOJA"] = fat["LOJA"].map(norm)
    fat["K_MARCA"] = fat["MARCA"].map(marca_key)
    fat["MUNICIPIO"] = fat["MUNICIPIO"].fillna("").astype(str).str.strip().str.upper().replace("NONE", "")
    fat["UF"] = fat["UF"].fillna("").astype(str).str.strip().str.upper().replace("NONE", "")
    fat["FATURAMENTO"] = pd.to_numeric(fat["FATURAMENTO"], errors="coerce").fillna(0.0)
    fat["TC"] = pd.to_numeric(fat["TC"], errors="coerce").fillna(0.0)
    fat = fat[fat["DIA"] >= 0]
    g = fat.groupby(["K_LOJA", "DIA"], as_index=False).agg(
        LOJA=("LOJA", "first"), K_MARCA=("K_MARCA", "first"),
        FATURAMENTO=("FATURAMENTO", "sum"), TC_VENDAS=("TC", "sum"))
    g = g[(g["FATURAMENTO"] != 0) | (g["TC_VENDAS"] != 0)]

    cup = cup.copy()
    cup["DIA"] = _dia(cup["DATA"])
    cup["K_LOJA"] = cup["LOJA"].fillna("").astype(str).str.strip().map(norm)
    cup["CUPONS"] = pd.to_numeric(cup["CUPONS"], errors="coerce").fillna(0.0)
    cup = cup.groupby(["K_LOJA", "DIA"], as_index=False)["CUPONS"].sum()

    tcp = tcp.copy()
    tcp["DIA"] = _dia(tcp["DATA"])
    tcp["K_LOJA"] = tcp["LOJA"].fillna("").astype(str).str.strip().map(norm)
    tcp["TC_PAG"] = pd.to_numeric(tcp["TC"], errors="coerce").fillna(0.0)
    tcp = tcp.groupby(["K_LOJA", "DIA"], as_index=False)["TC_PAG"].sum()

    df = g.merge(cup, on=["K_LOJA", "DIA"], how="left").merge(tcp, on=["K_LOJA", "DIA"], how="left")
    df[["CUPONS", "TC_PAG"]] = df[["CUPONS", "TC_PAG"]].fillna(0.0)
    df["TC"] = df[["TC_VENDAS", "TC_PAG"]].max(axis=1)

    info = (fat[fat["MUNICIPIO"] != ""].groupby("K_LOJA")[["MUNICIPIO", "UF"]]
            .agg(lambda s: s.mode().iloc[0] if not s.mode().empty else ""))
    return df, info


def build(fontes=None, usar_cache=False):
    t0 = time.time()
    fontes = fontes or list(FONTES)
    dfs = {}
    if not usar_cache:
        import pyodbc
        log("Conectando ao SQL Server…")
        cn = pyodbc.connect(conn_string(), timeout=30)
        for n in fontes:
            dfs[n] = coletar(n, cn)
        cn.close()
    for n in FONTES:
        if n not in dfs:
            dfs[n] = ler_cache(n)

    log("Consolidando indicadores por loja e dia…")
    kpi, info = consolidar_kpi(dfs["faturamento"], dfs["cupons"], dfs["tc_pag"])

    # ---- cadastro de lojas: as do faturamento + as que só aparecem em produtos/cupons
    lojas = {}  # K_LOJA -> dict
    for r in kpi.drop_duplicates("K_LOJA").itertuples(index=False):
        mun = info["MUNICIPIO"].get(r.K_LOJA, "") if len(info) else ""
        uf = info["UF"].get(r.K_LOJA, "") if len(info) else ""
        lojas[r.K_LOJA] = {"nome": r.LOJA, "marca": r.K_MARCA, "municipio": mun or "", "uf": uf or ""}

    # ---- produtos
    log("Consolidando produtos por loja, dia e produto…")
    pr = dfs["produtos"].copy()
    pr["DIA"] = _dia(pr["DATA"])
    pr["LOJA"] = pr["LOJA"].fillna("").astype(str).str.strip()
    pr["K_LOJA"] = pr["LOJA"].map(norm)
    pr["K_MARCA"] = pr["MARCA"].map(marca_key)
    pr["K_PROD"] = pr["PRODUTO"].map(norm)
    pr["QTD"] = pd.to_numeric(pr["QTD"], errors="coerce").fillna(0.0)
    pr["VALOR"] = pd.to_numeric(pr["VALOR"], errors="coerce").fillna(0.0)
    pr = pr[(pr["DIA"] >= 0) & ~pr["K_LOJA"].isin(["", "NONE", "NAN"]) & (pr["K_PROD"] != "")]
    for r in pr.drop_duplicates("K_LOJA").itertuples(index=False):
        if r.K_LOJA not in lojas:
            lojas[r.K_LOJA] = {"nome": str(r.LOJA).strip(), "marca": r.K_MARCA, "municipio": "", "uf": ""}
    pr = pr.groupby(["K_LOJA", "K_PROD", "DIA"], as_index=False).agg(QTD=("QTD", "sum"), VALOR=("VALOR", "sum"))

    # ---- valor por cupom
    log("Consolidando valor por cupom…")
    cv = dfs["cupons_valor"].copy()
    cv["DIA"] = _dia(cv["DATA"])
    cv["K_LOJA"] = cv["LOJA"].fillna("").astype(str).str.strip().map(norm)
    cv["VALOR"] = pd.to_numeric(cv["VALOR"], errors="coerce")
    cv = cv[(cv["DIA"] >= 0) & cv["VALOR"].notna() & cv["K_LOJA"].isin(lojas.keys())]

    # ---- índices
    k_lojas = sorted(lojas, key=lambda k: (lojas[k]["marca"], lojas[k]["nome"]))
    idx_loja = {k: i for i, k in enumerate(k_lojas)}
    k_prods = sorted(pr["K_PROD"].unique())
    idx_prod = {k: i for i, k in enumerate(k_prods)}

    os.makedirs(DATA_DIR, exist_ok=True)

    def salvar(nome, **arrs):
        tmp = os.path.join(DATA_DIR, nome + ".tmp.npz")
        np.savez_compressed(tmp, **arrs)
        os.replace(tmp, os.path.join(DATA_DIR, nome + ".npz"))

    salvar("kpi",
           loja=kpi["K_LOJA"].map(idx_loja).to_numpy("int16"), dia=kpi["DIA"].to_numpy("int16"),
           fat=kpi["FATURAMENTO"].to_numpy("float32"), tc=kpi["TC"].to_numpy("float32"),
           cup=kpi["CUPONS"].to_numpy("float32"))
    salvar("cupons",
           loja=cv["K_LOJA"].map(idx_loja).to_numpy("int16"), dia=cv["DIA"].to_numpy("int16"),
           valor=cv["VALOR"].to_numpy("float32"))
    salvar("produtos",
           loja=pr["K_LOJA"].map(idx_loja).to_numpy("int16"), dia=pr["DIA"].to_numpy("int16"),
           prod=pr["K_PROD"].map(idx_prod).to_numpy("int32"),
           qtd=pr["QTD"].to_numpy("float32"), val=pr["VALOR"].to_numpy("float32"))

    dia_max = int(max(kpi["DIA"].max(), pr["DIA"].max() if len(pr) else 0))
    meta = {
        "atualizado_em": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "d0": D0.isoformat(),
        "dia_max_dados": dia_max,
        "data_max_dados": (pd.Timestamp(D0) + pd.Timedelta(days=dia_max)).strftime("%Y-%m-%d"),
        "marcas": MARCAS,
        "lojas": [dict(lojas[k], chave=k) for k in k_lojas],
        "produtos": k_prods,
        "linhas": {"kpi": int(len(kpi)), "cupons": int(len(cv)), "produtos": int(len(pr))},
        "regras": {
            "fonte": "queries do coletor do ERP (vendas, cupons, tc_pag) + query de produtos do B.I.",
            "tc": "maior entre TC das vendas e TC P/ PAG, por loja/dia",
            "produtos": "agrupados por dia (sem hora), loja e descrição normalizada",
        },
    }
    with open(os.path.join(DATA_DIR, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    log(f"OK em {time.time() - t0:.0f}s — kpi {len(kpi):,} | cupons {len(cv):,} | produtos {len(pr):,} "
        f"| {len(k_lojas)} lojas | {len(k_prods):,} produtos | dados até {meta['data_max_dados']}")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true", help="não consulta o banco; usa data/cache")
    ap.add_argument("--fontes", help="lista separada por vírgula (as demais vêm do cache)")
    a = ap.parse_args()
    try:
        build(a.fontes.split(",") if a.fontes else None, usar_cache=a.cache)
    except Exception as e:  # noqa: BLE001
        print("ERRO:", e, file=sys.stderr)
        sys.exit(1)
