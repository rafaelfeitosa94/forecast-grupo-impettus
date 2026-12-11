"""
Servidor do Forecast Grupo Impettus (FastAPI + numpy).

  python -m uvicorn app:app --port 8060

Rotas (todas exigem login, exceto a tela de login e os arquivos estáticos dela):
  GET  /                 dashboard (web/index.html)
  GET  /login            capa com login e senha
  POST /api/login        {usuario, senha, lembrar}  ·  POST /api/logout  ·  GET /api/me
  GET  /api/meta         lojas, marcas, produtos, datas, estações, modelo
  POST /api/painel       visão geral: faturamento, TC, cupons (atual, projeção, ano -1) + produtos
  POST /api/foco         análise individual Amstel e Praya (todos os filtros)
  POST /api/apresentacao insights Amstel e Praya (somente filtros de data e marca)

Os dados (data/*.npz e data/meta.json) são gerados por extract.py + forecast.py na máquina que
alcança o SQL Server e versionados junto do código; o Vercel só lê.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
from datetime import date, timedelta

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import depara

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "web")
DATA_DIR = os.path.join(ROOT, "data")
try:  # local: credenciais do .env; no Vercel vêm das Environment Variables
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except ImportError:
    pass
D0 = date(2025, 1, 1)
ANO = 364   # "ano -1" = mesmo dia da semana do ano anterior (52 semanas atrás)

app = FastAPI(title="Forecast — Grupo Impettus")
app.add_middleware(GZipMiddleware, minimum_size=1000)

# =====================================================================================
# Autenticação: capa com login/senha; sessão em cookie assinado (HMAC-SHA256)
# =====================================================================================
AUTH_LOGIN = os.getenv("DASH_LOGIN", "mkt")
AUTH_SENHA = os.getenv("DASH_SENHA", "321")
AUTH_SECRET = (os.getenv("DASH_SECRET")
               or hashlib.sha256(f"forecast-impettus|{AUTH_LOGIN}|{AUTH_SENHA}".encode()).hexdigest()).encode()
COOKIE = "fc_sessao"
SESSAO_S, SESSAO_LEMBRAR_S = 12 * 3600, 30 * 86400
_ABERTAS = {"/login", "/api/login", "/style.css", "/themes.js", "/favicon.ico", "/favicon.png"}
_PREFIXOS_ABERTOS = ("/assets/",)
_tentativas: dict[str, list[float]] = {}


def _assinar(d: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(AUTH_SECRET, d.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def _criar_token(usuario: str, validade: int) -> str:
    corpo = base64.urlsafe_b64encode(f"{usuario}|{int(time.time()) + validade}".encode()).decode().rstrip("=")
    return f"{corpo}.{_assinar(corpo)}"


def _usuario(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    corpo, ass = token.rsplit(".", 1)
    if not hmac.compare_digest(ass, _assinar(corpo)):
        return None
    try:
        u, exp = base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)).decode().split("|")
        return u if int(exp) >= time.time() else None
    except Exception:  # noqa: BLE001
        return None


@app.middleware("http")
async def exigir_login(request: Request, call_next):
    path = request.url.path
    if path in _ABERTAS or path.startswith(_PREFIXOS_ABERTOS) or _usuario(request.cookies.get(COOKIE)):
        resp = await call_next(request)
        if path == "/" or path.endswith((".html", ".js", ".css")):
            resp.headers["Cache-Control"] = "no-cache"
        return resp
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Faça login para continuar."}, status_code=401)
    return RedirectResponse("/login", status_code=302)


class LoginPedido(BaseModel):
    usuario: str = ""
    senha: str = ""
    lembrar: bool = False


@app.get("/login")
def tela_login(request: Request):
    if _usuario(request.cookies.get(COOKIE)):
        return RedirectResponse("/", status_code=302)
    return FileResponse(os.path.join(WEB_DIR, "login.html"), media_type="text/html",
                        headers={"Cache-Control": "no-store"})


@app.post("/api/login")
def login(p: LoginPedido, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    agora = time.time()
    falhas = [t for t in _tentativas.get(ip, []) if agora - t < 300]
    _tentativas[ip] = falhas
    if len(falhas) >= 8:
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.")
    ok = (hmac.compare_digest(p.usuario.strip().lower().encode(), AUTH_LOGIN.lower().encode())
          and hmac.compare_digest(p.senha.encode(), AUTH_SENHA.encode()))
    if not ok:
        falhas.append(agora)
        time.sleep(0.5)
        raise HTTPException(401, "Usuário ou senha inválidos.")
    _tentativas.pop(ip, None)
    validade = SESSAO_LEMBRAR_S if p.lembrar else SESSAO_S
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, _criar_token(AUTH_LOGIN, validade), max_age=validade, httponly=True,
                        samesite="lax", path="/", secure=https)
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    return {"usuario": _usuario(request.cookies.get(COOKIE))}


# =====================================================================================
# Dados (carregados uma vez por processo)
# =====================================================================================
_DB: dict = {}
_lock = threading.Lock()

FAMILIAS = {
    "AMSTEL": {"nome": "Amstel", "re": re.compile(r"AMSTEL")},
    "PRAYA": {"nome": "Praya", "re": re.compile(r"PRAYA")},
}
_N = r"(?<!\d)"
FORMATOS = [
    ("Balde / combo", r"BALDE|COMBO|KIT|TORRE|LEVE \d|PAGUE \d|DUPLA|\bX\d|\+|ESPET|TABUA|PETISQ|HORA DO"),
    ("Chopp", r"CANECA|CHOPP|CHOPE|\bCHOP\b|TULIPA|GAROTINHO|CALDERETA|COPO|COPAO|ZERO GRAU|LITRO|GROWLER|REFIL"),
    ("Long neck", r"\bLN\b|LONG|" + _N + r"355|" + _N + r"330|" + _N + r"275"),
    ("Garrafa 600 ml", r"600|GARRAFA"),
    ("Lata", r"LATA|" + _N + r"350|" + _N + r"269|" + _N + r"473"),
]
FORMATOS = [(n, re.compile(r)) for n, r in FORMATOS]


def formato(nome: str) -> str:
    # chopp em "garotinho/tulipa/caneca" vem antes de garrafa; balde antes de tudo
    for n, r in FORMATOS:
        if r.search(nome):
            return n
    return "Outros"


def _carregar():
    with _lock:
        if _DB:
            return _DB
        meta = json.load(open(os.path.join(DATA_DIR, "meta.json"), encoding="utf-8"))
        k = dict(np.load(os.path.join(DATA_DIR, "kpi.npz")))
        c = dict(np.load(os.path.join(DATA_DIR, "cupons.npz")))
        p = dict(np.load(os.path.join(DATA_DIR, "produtos.npz")))
        f = dict(np.load(os.path.join(DATA_DIR, "previsao.npz")))
        L, P = len(meta["lojas"]), len(meta["produtos"])
        corte = meta["modelo"]["dia_corte"]
        nd = int(max(meta["dia_max_dados"], corte)) + 1

        marcas = sorted({l["marca"] for l in meta["lojas"]})
        loja_marca = np.array([marcas.index(l["marca"]) for l in meta["lojas"]], dtype=np.int16)

        # matrizes loja × dia dos indicadores realizados (só até o corte)
        def mat(v):
            m = np.zeros((L, nd), dtype=np.float64)
            ok = k["dia"] <= corte
            np.add.at(m, (k["loja"][ok], k["dia"][ok]), v[ok])
            return m
        kpi = np.stack([mat(k["fat"]), mat(k["tc"]), mat(k["cup"])])  # (3, L, nd)

        # cupons: totais por loja/dia (para o filtro de valor)
        cv_key = c["loja"].astype(np.int64) * nd + c["dia"]
        cv_ok = c["dia"] < nd
        cnt_tot = np.bincount(cv_key[cv_ok], minlength=L * nd).reshape(L, nd)
        val_tot = np.bincount(cv_key[cv_ok], weights=c["valor"][cv_ok], minlength=L * nd).reshape(L, nd)

        # produto -> marcas (bitmask) e valor dos últimos 365 dias (ordenação da lista)
        pm = np.zeros(P, dtype=np.int32)
        np.bitwise_or.at(pm, p["prod"], (1 << loja_marca[p["loja"]]).astype(np.int32))
        rec = p["dia"] > corte - 365
        v365 = np.bincount(p["prod"][rec], weights=p["val"][rec], minlength=P)

        nomes = meta["produtos"]
        fam = {}
        for key, d in FAMILIAS.items():
            fam[key] = np.array([bool(d["re"].search(n)) for n in nomes])
        fmt = np.array([formato(n) for n in nomes], dtype=object)

        # de-para Amstel/Praya por (produto, marca): item padronizado, unidades por venda, parte do valor
        M = len(marcas)
        dp_item = np.full((P, M), -1, dtype=np.int16)
        dp_u = np.zeros((P, M), dtype=np.float64)
        dp_fv = np.zeros((P, M), dtype=np.float64)
        pares, preco = depara.pares_dos_dados(meta, p)
        linhas = {(l["marca"], l["produto"]): l for l in depara.regras(pares, preco)}
        linhas.update(depara.ler_csv())
        idx_prod = {n: i for i, n in enumerate(nomes)}
        for (mk, prod), l in linhas.items():
            if prod in idx_prod and mk in marcas and depara.familia(prod):
                i, j = idx_prod[prod], marcas.index(mk)
                if l["item"] == depara.EXCLUIR:          # fora da análise
                    dp_item[i, j] = -2
                    continue
                dp_item[i, j] = depara.ITENS.index(l["item"])
                dp_u[i, j] = float(l["unidades"])
                dp_fv[i, j] = float(l["fator_valor"])
        # produto vendido numa marca sem linha no de-para (não deveria acontecer): regra direta
        for key in FAMILIAS:
            for i in np.where(fam[key])[0]:
                for j in range(M):
                    if dp_item[i, j] == -1:
                        it = depara.item(nomes[i], marcas[j])
                        if it == depara.EXCLUIR:
                            dp_item[i, j] = -2
                            continue
                        dp_item[i, j] = depara.ITENS.index(it)
                        dp_u[i, j] = depara.unidades(nomes[i]) or 1
                        dp_fv[i, j] = 1.0
        # produto excluído em todas as marcas onde vende: sai da família (e da tabela de produtos)
        vend = np.zeros((P, M), dtype=bool)
        vend[p["prod"], loja_marca[p["loja"]]] = True
        for key in FAMILIAS:
            fora = (vend & (dp_item == -2)).any(1) & ~(vend & (dp_item >= 0)).any(1)
            fam[key] &= ~fora
        # primeiro dia de venda de cada produto em cada loja (32767 = nunca)
        prim = np.full((P, L), 32767, dtype=np.int16)
        np.minimum.at(prim, (p["prod"], p["loja"]), p["dia"].astype(np.int16))

        _DB.update(meta=meta, L=L, P=P, nd=nd, corte=corte, H=f["kpi"].shape[2], marcas=marcas,
                   loja_marca=loja_marca, kpi=kpi, cv=c, cv_key=cv_key, cnt_tot=cnt_tot, val_tot=val_tot,
                   p=p, prev=f, pm=pm, v365=v365, fam=fam, fmt=fmt, nomes=np.array(nomes, dtype=object),
                   dp_item=dp_item, dp_u=dp_u, dp_fv=dp_fv, prim=prim)
        return _DB


def dstr(d: int) -> str:
    return (D0 + timedelta(days=int(d))).isoformat()


def dint(s: str) -> int:
    return (date.fromisoformat(s[:10]) - D0).days


# =====================================================================================
# Filtros
# =====================================================================================
class Filtros(BaseModel):
    marcas: list[str] = []
    lojas: list[str] = []          # chaves (nome normalizado)
    de: str | None = None
    ate: str | None = None
    produtos: list[str] = []       # nomes normalizados
    cupom_min: float | None = None
    cupom_max: float | None = None


class Ctx:
    """Recorte pronto: lojas, período, fatores do filtro de valor do cupom."""

    def __init__(self, f: Filtros, usar_lojas=True, usar_produtos=True, usar_cupom=True):
        db = _carregar()
        self.db = db
        meta = db["meta"]
        corte, H = db["corte"], db["H"]
        self.corte = corte
        fim_h = corte + H
        a = dint(f.de) if f.de else corte - 89
        b = dint(f.ate) if f.ate else corte
        a, b = max(0, min(a, fim_h)), max(0, min(b, fim_h))
        if b < a:
            a, b = b, a
        self.a, self.b = a, b
        lojas = meta["lojas"]
        m = np.ones(db["L"], dtype=bool)
        if f.marcas:
            m &= np.array([l["marca"] in f.marcas for l in lojas])
        if usar_lojas and f.lojas:
            sel = set(f.lojas)
            m &= np.array([l["chave"] in sel for l in lojas])
        self.lojas = m
        self.prods = None
        if usar_produtos and f.produtos:
            idx = {n: i for i, n in enumerate(meta["produtos"])}
            ids = [idx[n] for n in f.produtos if n in idx]
            if ids:
                self.prods = np.zeros(db["P"], dtype=bool)
                self.prods[ids] = True
        # filtro de valor do cupom -> fator por loja/dia (contagem e valor) e fator recente por loja (projeção)
        self.cupom = usar_cupom and (f.cupom_min is not None or f.cupom_max is not None)
        self.aviso_cupom = []
        if self.cupom:
            c = db["cv"]
            lo = -np.inf if f.cupom_min is None else f.cupom_min
            hi = np.inf if f.cupom_max is None else f.cupom_max
            dentro = (c["valor"] >= lo) & (c["valor"] <= hi) & (c["dia"] < db["nd"])
            L, nd = db["L"], db["nd"]
            cnt_in = np.bincount(db["cv_key"][dentro], minlength=L * nd).reshape(L, nd)
            val_in = np.bincount(db["cv_key"][dentro], weights=c["valor"][dentro], minlength=L * nd).reshape(L, nd)
            with np.errstate(invalid="ignore", divide="ignore"):
                self.r_cnt = np.where(db["cnt_tot"] > 0, cnt_in / db["cnt_tot"], 0.0)
                self.r_val = np.where(db["val_tot"] > 0, val_in / db["val_tot"], 0.0)
                j = slice(max(0, corte - 55), corte + 1)
                ct, vt = db["cnt_tot"][:, j].sum(1), db["val_tot"][:, j].sum(1)
                self.f_cnt = np.where(ct > 0, cnt_in[:, j].sum(1) / ct, 0.0)
                self.f_val = np.where(vt > 0, val_in[:, j].sum(1) / vt, 0.0)
            sem = (db["cnt_tot"].sum(1) == 0) & m
            self.aviso_cupom = [lojas[i]["nome"] for i in np.where(sem)[0]]

    # ---- indicadores (fat, tc, cup) ----------------------------------------------
    def kpi_real(self, a, b, lojas=None):
        """(3, nlojas_sel, n_dias) realizados entre a..b (dias < 0 ou > corte = 0)."""
        db = self.db
        lm = self.lojas if lojas is None else lojas
        n = b - a + 1
        out = np.zeros((3, int(lm.sum()), max(n, 0)))
        lo, hi = max(a, 0), min(b, self.corte)
        if n <= 0 or hi < lo:
            return out
        blk = db["kpi"][:, lm, lo:hi + 1].copy()
        if self.cupom:
            blk[0] *= self.r_val[lm, lo:hi + 1]
            blk[1] *= self.r_cnt[lm, lo:hi + 1]
            blk[2] *= self.r_cnt[lm, lo:hi + 1]
        out[:, :, lo - a:hi - a + 1] = blk
        return out

    def kpi_prev(self, a, b, qual="kpi", lojas=None):
        """(3, nlojas_sel, n_dias) projetados entre a..b (só dias > corte)."""
        db = self.db
        lm = self.lojas if lojas is None else lojas
        n = b - a + 1
        out = np.zeros((3, int(lm.sum()), max(n, 0)))
        lo, hi = max(a, self.corte + 1), min(b, self.corte + db["H"])
        if n <= 0 or hi < lo:
            return out
        i0, i1 = lo - self.corte - 1, hi - self.corte
        blk = db["prev"][qual][:, lm, i0:i1].astype(np.float64)
        if self.cupom:
            blk[0] *= self.f_val[lm][:, None]
            blk[1] *= self.f_cnt[lm][:, None]
            blk[2] *= self.f_cnt[lm][:, None]
        out[:, :, lo - a:hi - a + 1] = blk
        return out

    # ---- produtos ------------------------------------------------------------------
    def prod_real(self, a, b, prods=None):
        """qtd e valor por produto (vetores P) realizados entre a..b + máscara das linhas."""
        db = self.db
        p = db["p"]
        lo, hi = max(a, 0), min(b, self.corte)
        P = db["P"]
        if hi < lo:
            return np.zeros(P), np.zeros(P)
        m = (p["dia"] >= lo) & (p["dia"] <= hi) & self.lojas[p["loja"]]
        pm = prods if prods is not None else self.prods
        if pm is not None:
            m &= pm[p["prod"]]
        return (np.bincount(p["prod"][m], weights=p["qtd"][m], minlength=P),
                np.bincount(p["prod"][m], weights=p["val"][m], minlength=P))

    def fatores_prod(self):
        """Por produto: soma da participação das lojas do recorte e soma participação × preço."""
        db = self.db
        f = db["prev"]
        ok = self.lojas[f["par_loja"]]
        P = db["P"]
        sh = np.bincount(f["par_prod"][ok], weights=f["par_share"][ok], minlength=P)
        shp = np.bincount(f["par_prod"][ok], weights=(f["par_share"] * f["par_preco"])[ok], minlength=P)
        return sh, shp

    def prod_prev_diario(self, a, b, ids):
        """(len(ids), n) quantidades projetadas por dia para os produtos `ids` (0 nos dias <= corte)."""
        db = self.db
        n = b - a + 1
        out = np.zeros((len(ids), max(n, 0)))
        lo, hi = max(a, self.corte + 1), min(b, self.corte + db["H"])
        if hi < lo or not len(ids):
            return out
        out[:, lo - a:hi - a + 1] = db["prev"]["prod"][ids, lo - self.corte - 1:hi - self.corte]
        return out

    def prod_prev(self, a, b):
        """qtd e valor projetados por produto (vetores P) entre a..b."""
        db = self.db
        lo, hi = max(a, self.corte + 1), min(b, self.corte + db["H"])
        P = db["P"]
        if hi < lo:
            return np.zeros(P), np.zeros(P)
        tot = db["prev"]["prod"][:, lo - self.corte - 1:hi - self.corte].sum(1).astype(np.float64)
        sh, shp = self.fatores_prod()
        q, v = tot * sh, tot * shp
        if self.prods is not None:
            q, v = q * self.prods, v * self.prods
        return q, v


def _r(x, nd=2):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), nd)


def _cresc(novo, base):
    return None if not base else round((novo / base - 1) * 100, 1)


def _lista(v, nd=2, mascara=None):
    out = [round(float(x), nd) for x in v]
    if mascara is not None:
        out = [x if ok else None for x, ok in zip(out, mascara)]
    return out


# =====================================================================================
# Rotas de dados
# =====================================================================================
ESTACOES = [
    {"id": "verao25", "nome": "Verão 2025/26", "de": "2025-12-21", "ate": "2026-03-19"},
    {"id": "outono26", "nome": "Outono 2026", "de": "2026-03-20", "ate": "2026-06-20"},
    {"id": "inverno26", "nome": "Inverno 2026", "de": "2026-06-21", "ate": "2026-09-21"},
    {"id": "primavera26", "nome": "Primavera 2026", "de": "2026-09-22", "ate": "2026-12-20"},
    {"id": "verao26", "nome": "Verão 2026/27", "de": "2026-12-21", "ate": "2027-03-19"},
]


@app.get("/api/meta")
def api_meta():
    db = _carregar()
    meta = db["meta"]
    ordem = np.argsort(-db["v365"])
    produtos = [[db["nomes"][i], int(db["pm"][i]), round(float(db["v365"][i]))] for i in ordem if db["pm"][i]]
    return {
        "atualizado_em": meta["atualizado_em"],
        "data_min": D0.isoformat(),
        "data_corte": dstr(db["corte"]),
        "data_max": dstr(db["corte"] + db["H"]),
        "marcas": db["marcas"],
        "marcas_nome": meta["marcas"],
        "lojas": [{"chave": l["chave"], "nome": l["nome"], "marca": l["marca"],
                   "metodo": meta.get("metodo_loja", [""] * db["L"])[i]} for i, l in enumerate(meta["lojas"])],
        "produtos": produtos,     # [nome, bitmask de marcas (ordem de `marcas`), valor 365 dias]
        "estacoes": ESTACOES,
        "modelo": meta["modelo"],
    }


def _bloco_kpi(ctx: Ctx):
    a, b, corte = ctx.a, ctx.b, ctx.corte
    real = ctx.kpi_real(a, b)                    # (3, l, n)
    prev = ctx.kpi_prev(a, b)
    plo = ctx.kpi_prev(a, b, "kpi_lo")
    phi = ctx.kpi_prev(a, b, "kpi_hi")
    ano1 = ctx.kpi_real(a - ANO, b - ANO)
    n = b - a + 1
    dias = np.arange(a, b + 1)
    passado = dias <= corte
    futuro = (dias > corte) & (dias <= corte + ctx.db["H"])
    tem_ano1 = (dias - ANO) >= 0
    hi_trecho = min(b, corte)
    nomes = ("faturamento", "tc", "cupons")
    kpis = {}
    for i, nm in enumerate(nomes):
        atual = float(real[i].sum())
        restante = float(prev[i].sum())
        projecao = atual + restante
        a1 = float(ano1[i].sum()) if tem_ano1.any() else None
        a1_trecho = float(ano1[i][:, :max(0, hi_trecho - a + 1)].sum()) if hi_trecho >= a and tem_ano1.any() else None
        kpis[nm] = {
            "atual": _r(atual), "projecao": _r(projecao), "restante": _r(restante),
            "faixa": [_r(atual + plo[i].sum()), _r(atual + phi[i].sum())],
            "ano1": _r(a1), "ano1_trecho": _r(a1_trecho),
            "cresc_proj": _cresc(projecao, a1), "cresc_atual": _cresc(atual, a1_trecho),
            "adicional": _r(projecao - a1) if a1 is not None else None,
        }
    # ticket médio projetado
    for k in ("atual", "projecao", "ano1"):
        f, t, c = kpis["faturamento"][k], kpis["tc"][k], kpis["cupons"][k]
        kpis.setdefault("tm_tc", {})[k] = _r(f / t) if f and t else None
        kpis.setdefault("tm_cupom", {})[k] = _r(f / c) if f and c else None
    serie = {"datas": [dstr(d) for d in dias]}
    for i, nm in enumerate(nomes):
        serie[nm] = {
            "atual": _lista(real[i].sum(0), 2, passado),
            "prev": _lista(prev[i].sum(0), 2, futuro),
            "lo": _lista(plo[i].sum(0), 2, futuro),
            "hi": _lista(phi[i].sum(0), 2, futuro),
            "ano1": _lista(ano1[i].sum(0), 2, tem_ano1),
        }
    # por marca e por loja
    db = ctx.db
    idx = np.where(ctx.lojas)[0]
    tot_l = real.sum(2) + prev.sum(2)          # (3, l)
    a1_l = ano1.sum(2)
    at_l = real.sum(2)
    # loja comparável: vendeu em >= 80% dos dias realizados agora e nas mesmas datas do ano -1
    nr = int(passado.sum())
    dv_at = (real[0][:, :nr] > 0).sum(1)
    dv_a1 = (ano1[0][:, :nr] > 0).sum(1)
    comparavel = (dv_at >= 0.8 * nr) & (dv_a1 >= 0.8 * nr) if nr else np.zeros(len(at_l[0]), dtype=bool)
    lojas = []
    for j, li in enumerate(idx):
        if tot_l[0, j] == 0 and a1_l[0, j] == 0:
            continue
        lj = db["meta"]["lojas"][li]
        lojas.append({"loja": lj["nome"], "marca": lj["marca"],
                      "fat_atual": _r(at_l[0, j]), "fat_proj": _r(tot_l[0, j]), "fat_ano1": _r(a1_l[0, j]),
                      "tc_proj": _r(tot_l[1, j], 0), "tc_ano1": _r(a1_l[1, j], 0),
                      "cup_proj": _r(tot_l[2, j], 0), "cup_ano1": _r(a1_l[2, j], 0),
                      "cresc": _cresc(tot_l[0, j], a1_l[0, j]) if a1_l[0, j] > 0 else None,
                      "comparavel": bool(comparavel[j])})
    marcas = {}
    for lj in lojas:
        m = marcas.setdefault(lj["marca"], {"marca": lj["marca"], "fat_proj": 0, "fat_ano1": 0, "fat_atual": 0,
                                            "tc_proj": 0, "tc_ano1": 0, "cup_proj": 0, "cup_ano1": 0})
        for k in ("fat_proj", "fat_ano1", "fat_atual", "tc_proj", "tc_ano1", "cup_proj", "cup_ano1"):
            m[k] += lj[k] or 0
    for m in marcas.values():
        m["cresc"] = _cresc(m["fat_proj"], m["fat_ano1"])
    return {"kpis": kpis, "serie": serie, "lojas": lojas, "marcas": list(marcas.values()),
            "periodo": {"de": dstr(a), "ate": dstr(b), "dias": n, "dias_realizados": int(passado.sum()),
                        "dias_projetados": int(futuro.sum()), "ano1_de": dstr(max(0, a - ANO)), "ano1_ate": dstr(b - ANO),
                        "tem_ano1": bool(tem_ano1.any())}}


def _semanas(a, b):
    n = b - a + 1
    nw = (n + 6) // 7
    return nw, [dstr(a + 7 * w) for w in range(nw)]


def _primeira(ctx: Ctx, ids):
    """Data da primeira venda de cada produto `ids` nas lojas do recorte (None = sem venda)."""
    ids = np.asarray(ids, dtype=np.int64)
    if not len(ids) or not ctx.lojas.any():
        return [None] * len(ids)
    d = ctx.db["prim"][ids][:, ctx.lojas].min(1)
    return [dstr(x) if x < 32767 else None for x in d]


def _bloco_produtos(ctx: Ctx, ids_base=None, limite=400):
    """Tabela de produtos: realizado, projeção (fechamento do período), ano -1 e evolução semanal."""
    db = ctx.db
    a, b = ctx.a, ctx.b
    q_at, v_at = ctx.prod_real(a, b, ids_base)
    q_rest, v_rest = ctx.prod_prev(a, b)
    if ids_base is not None:
        q_rest, v_rest = q_rest * ids_base, v_rest * ids_base
    q_a1, v_a1 = ctx.prod_real(a - ANO, b - ANO, ids_base)
    q_pj, v_pj = q_at + q_rest, v_at + v_rest
    rel = np.where((q_pj > 0) | (q_a1 > 0))[0]
    ordem = rel[np.argsort(-v_pj[rel])][:limite]

    # evolução semanal (realizado + projetado) e ano -1, por produto
    nw, semanas = _semanas(a, b)
    p = db["p"]
    sel = np.zeros(db["P"], dtype=np.int32) - 1
    sel[ordem] = np.arange(len(ordem))

    def semanal(lo_d, hi_d, desloc):
        out = np.zeros((len(ordem), nw))
        lo, hi = max(lo_d, 0), min(hi_d, ctx.corte)
        if hi < lo or not len(ordem):
            return out
        m = (p["dia"] >= lo) & (p["dia"] <= hi) & ctx.lojas[p["loja"]] & (sel[p["prod"]] >= 0)
        w = (p["dia"][m] - lo_d) // 7
        k = sel[p["prod"][m]].astype(np.int64) * nw + w
        return np.bincount(k, weights=p["qtd"][m], minlength=len(ordem) * nw).reshape(len(ordem), nw)

    s_real = semanal(a, b, 0)
    s_a1 = semanal(a - ANO, b - ANO, ANO)
    sh, _ = ctx.fatores_prod()
    dprev = ctx.prod_prev_diario(a, b, ordem) * sh[ordem][:, None]
    n = b - a + 1
    pad = nw * 7 - n
    s_prev = np.pad(dprev, ((0, 0), (0, pad))).reshape(len(ordem), nw, 7).sum(2) if len(ordem) else np.zeros((0, nw))
    semana_fut = [(a + 7 * w + 6) > ctx.corte for w in range(nw)]

    prim = _primeira(ctx, ordem)
    linhas = []
    for j, i in enumerate(ordem):
        linhas.append({
            "produto": db["nomes"][i], "formato": db["fmt"][i], "primeira_venda": prim[j],
            "qtd": _r(q_at[i], 1), "valor": _r(v_at[i]),
            "qtd_proj": _r(q_pj[i], 1), "valor_proj": _r(v_pj[i]),
            "qtd_ano1": _r(q_a1[i], 1), "valor_ano1": _r(v_a1[i]),
            "qtd_adic": _r(q_pj[i] - q_a1[i], 1), "valor_adic": _r(v_pj[i] - v_a1[i]),
            "cresc_qtd": _cresc(q_pj[i], q_a1[i]), "cresc_valor": _cresc(v_pj[i], v_a1[i]),
            "ev": {"real": _lista(s_real[j], 1), "prev": _lista(s_prev[j], 1), "ano1": _lista(s_a1[j], 1)},
        })
    tot = {"qtd": _r(q_at.sum(), 0), "valor": _r(v_at.sum()), "qtd_proj": _r(q_pj.sum(), 0),
           "valor_proj": _r(v_pj.sum()), "qtd_ano1": _r(q_a1.sum(), 0), "valor_ano1": _r(v_a1.sum()),
           "n_produtos": int(len(rel))}
    tot["cresc_qtd"] = _cresc(q_pj.sum(), q_a1.sum())
    tot["cresc_valor"] = _cresc(v_pj.sum(), v_a1.sum())
    tot["qtd_adic"] = _r(q_pj.sum() - q_a1.sum(), 0)
    tot["valor_adic"] = _r(v_pj.sum() - v_a1.sum())
    return {"linhas": linhas, "total": tot, "semanas": semanas, "semana_futura": semana_fut}


def _insights_produtos(tab, n=6, min_ano1=30):
    ls = [l for l in tab["linhas"] if l["qtd_ano1"] is not None]
    comp = [l for l in ls if (l["qtd_ano1"] or 0) >= min_ano1]
    ganho = sorted([l for l in ls if (l["qtd_adic"] or 0) > 0], key=lambda l: -l["qtd_adic"])[:n]
    perda = sorted([l for l in ls if (l["qtd_adic"] or 0) < 0], key=lambda l: l["qtd_adic"])[:n]
    alta = sorted([l for l in comp if l["cresc_qtd"] is not None], key=lambda l: -l["cresc_qtd"])[:n]
    novos = sorted([l for l in tab["linhas"] if not l["qtd_ano1"] and (l["qtd_proj"] or 0) > 0],
                   key=lambda l: -(l["qtd_proj"] or 0))[:n]
    resumo = lambda l: {k: l.get(k) for k in ("produto", "formato", "qtd_proj", "qtd_ano1", "qtd_adic", "cresc_qtd",
                                             "valor_proj", "valor_adic", "cresc_valor", "ev", "primeira_venda")}
    return {"maior_volume_adicional": [resumo(l) for l in ganho], "maior_crescimento": [resumo(l) for l in alta],
            "maior_queda": [resumo(l) for l in perda], "novos": [resumo(l) for l in novos]}


@app.post("/api/painel")
def api_painel(f: Filtros):
    ctx = Ctx(f)
    out = _bloco_kpi(ctx)
    tab = _bloco_produtos(ctx)
    out["produtos"] = tab
    out["insights"] = _insights_produtos(tab)
    out["avisos"] = {"lojas_sem_valor_cupom": ctx.aviso_cupom, "filtro_cupom": ctx.cupom,
                     "filtro_produto": ctx.prods is not None}
    return out


def _familia(ctx: Ctx, key: str):
    """Amstel / Praya pelo de-para: itens padronizados (600 ml, long neck, caneca...) por marca,
    baldes desmembrados em unidades e só a parte da bebida no valor dos combos com comida."""
    db = ctx.db
    p, f = db["p"], db["prev"]
    marcas, ITENS = db["marcas"], depara.ITENS
    M, I, L = len(marcas), len(depara.ITENS), db["L"]
    G = M * I                                          # grupo = marca × item
    base = db["fam"][key].copy()
    if ctx.prods is not None and (base & ctx.prods).any():
        base &= ctx.prods
    # tabela dos produtos como vêm do PDV (detalhe)
    ids_ctx_prods, ctx.prods = ctx.prods, None
    tab = _bloco_produtos(ctx, ids_base=base, limite=200)
    ctx.prods = ids_ctx_prods
    a, b, corte = ctx.a, ctx.b, ctx.corte
    nw, semanas = _semanas(a, b)
    gid = np.where(db["dp_item"] >= 0, np.arange(M)[None, :] * I + db["dp_item"], -1)    # (P, M)
    lm = db["loja_marca"]

    def realizado(lo_d, hi_d):
        """Unidades e valor (de-para) por grupo, por grupo×semana e por loja."""
        zq = (np.zeros(G), np.zeros(G), np.zeros((G, nw)), np.zeros(L), np.zeros(L), np.zeros((G, L)))
        lo, hi = max(lo_d, 0), min(hi_d, corte)
        if hi < lo:
            return zq
        m = (p["dia"] >= lo) & (p["dia"] <= hi) & ctx.lojas[p["loja"]] & base[p["prod"]]
        pr, lj, mk = p["prod"][m], p["loja"][m], lm[p["loja"][m]]
        g = gid[pr, mk]
        ok = g >= 0
        pr, lj, mk, g = pr[ok], lj[ok], mk[ok], g[ok]
        q = p["qtd"][m][ok] * db["dp_u"][pr, mk]
        v = p["val"][m][ok] * db["dp_fv"][pr, mk]
        w = (p["dia"][m][ok] - lo_d) // 7
        return (np.bincount(g, weights=q, minlength=G), np.bincount(g, weights=v, minlength=G),
                np.bincount(g * nw + w, weights=q, minlength=G * nw).reshape(G, nw),
                np.bincount(lj, weights=q, minlength=L), np.bincount(lj, weights=v, minlength=L),
                np.bincount(g * L + lj, weights=q, minlength=G * L).reshape(G, L))

    q_at, v_at, s_at, ql_at, vl_at, gl_at = realizado(a, b)
    q_a1, v_a1, s_a1, ql_a1, vl_a1, gl_a1 = realizado(a - ANO, b - ANO)
    # ano -1 só no trecho já realizado agora (compara "vende" com o que vendia nas mesmas datas)
    q_a1t, v_a1t = realizado(a - ANO, min(b, corte) - ANO)[:2] if min(b, corte) >= a else (np.zeros(G), np.zeros(G))
    # projeção: previsão diária do produto × participação da loja × unidades do de-para
    q_pv, v_pv, s_pv, ql_pv, vl_pv = np.zeros(G), np.zeros(G), np.zeros((G, nw)), np.zeros(L), np.zeros(L)
    gl_pv = np.zeros((G, L))
    lo, hi = max(a, corte + 1), min(b, corte + db["H"])
    if hi >= lo:
        ok = ctx.lojas[f["par_loja"]] & base[f["par_prod"]]
        pp, pl, sh, pc = f["par_prod"][ok], f["par_loja"][ok], f["par_share"][ok], f["par_preco"][ok]
        mk = lm[pl]
        g = gid[pp, mk]
        k = g >= 0
        pp, pl, sh, pc, mk, g = pp[k], pl[k], sh[k], pc[k], mk[k], g[k]
        wq = sh * db["dp_u"][pp, mk]
        wv = sh * pc * db["dp_fv"][pp, mk]
        diario = f["prod"][pp, lo - corte - 1:hi - corte].astype(np.float64)        # (pares, dias)
        tot = diario.sum(1)
        q_pv = np.bincount(g, weights=tot * wq, minlength=G)
        v_pv = np.bincount(g, weights=tot * wv, minlength=G)
        ql_pv = np.bincount(pl, weights=tot * wq, minlength=L)
        vl_pv = np.bincount(pl, weights=tot * wv, minlength=L)
        gl_pv = np.bincount(g * L + pl, weights=tot * wq, minlength=G * L).reshape(G, L)
        dg = np.zeros((G, hi - lo + 1))
        np.add.at(dg, g, diario * wq[:, None])
        full = np.zeros((G, nw * 7))
        full[:, lo - a:hi - a + 1] = dg
        s_pv = full.reshape(G, nw, 7).sum(2)
    q_pj, v_pj = q_at + q_pv, v_at + v_pv
    semana_fut = [(a + 7 * w + 6) > corte for w in range(nw)]

    # primeira venda de cada grupo nas lojas do recorte
    prim_g = np.full(G, 32767, dtype=np.int32)
    ids = np.where(base)[0]
    sel = np.where(ctx.lojas)[0]
    if len(ids) and len(sel):
        sub = db["prim"][np.ix_(ids, sel)].astype(np.int32)                       # (prods, lojas)
        gg = gid[ids][:, lm[sel]]                                                 # (prods, lojas)
        v = (gg >= 0) & (sub < 32767)
        np.minimum.at(prim_g, gg[v], sub[v])
    # produtos (códigos do PDV) de cada grupo com venda no recorte ou no ano -1
    nomes_idx = {n: i for i, n in enumerate(db["nomes"])}
    prods_g = [[] for _ in range(G)]
    for l in tab["linhas"]:
        i = nomes_idx[l["produto"]]
        for j in range(M):
            if gid[i, j] >= 0 and (ctx.lojas & (lm == j)).any() and db["prim"][i, ctx.lojas & (lm == j)].min() < 32767:
                prods_g[gid[i, j]].append(l["produto"])

    def linha(qa, va, qp, vp, q1, v1, sa, sp, s1, prim, q1t=0.0, v1t=0.0):
        # vendeu = ano -1 (período todo) · vende = realizado no período · venderá = projeção do que falta
        return {"qtd": _r(qa, 0), "valor": _r(va), "qtd_proj": _r(qp, 0), "valor_proj": _r(vp),
                "qtd_rest": _r(qp - qa, 0), "valor_rest": _r(vp - va),
                "qtd_ano1_trecho": _r(q1t, 0), "qtd_ano1_rest": _r(q1 - q1t, 0),
                "valor_ano1_trecho": _r(v1t), "valor_ano1_rest": _r(v1 - v1t),
                "cresc_atual": _cresc(qa, q1t), "cresc_rest": _cresc(qp - qa, q1 - q1t),
                "qtd_ano1": _r(q1, 0), "valor_ano1": _r(v1), "qtd_adic": _r(qp - q1, 0), "valor_adic": _r(vp - v1),
                "cresc_qtd": _cresc(qp, q1), "cresc_valor": _cresc(vp, v1),
                "preco_medio": _r(vp / qp) if qp else None,
                "primeira_venda": dstr(prim) if prim < 32767 else None,
                "ev": {"real": _lista(sa, 1), "prev": _lista(sp, 1), "ano1": _lista(s1, 1)}}

    # lojas onde cada grupo vende no período (realizado + projeção) ou vendeu no ano -1, por volume
    gl = gl_at + gl_pv
    nomes_loja = [l["nome"] for l in db["meta"]["lojas"]]

    def lojas_de(gs):
        q, q1 = gl[gs].sum(0), gl_a1[gs].sum(0)
        ids = [i for i in np.argsort(-q) if q[i] > 0 or q1[i] > 0]
        return [{"loja": nomes_loja[i], "qtd_proj": _r(q[i], 0), "qtd_ano1": _r(q1[i], 0)} for i in ids]

    nome_marca = db["meta"]["marcas"]
    itens_marca = []
    for g in range(G):
        if q_pj[g] == 0 and q_a1[g] == 0:
            continue
        mk, it = divmod(g, I)
        r = linha(q_at[g], v_at[g], q_pj[g], v_pj[g], q_a1[g], v_a1[g], s_at[g], s_pv[g], s_a1[g], prim_g[g], q_a1t[g], v_a1t[g])
        r.update(marca=marcas[mk], item=ITENS[it], produto=f"{ITENS[it]} · {nome_marca.get(marcas[mk], marcas[mk])}",
                 produtos=sorted(set(prods_g[g])), n_produtos=len(set(prods_g[g])), lojas=lojas_de([g]))
        itens_marca.append(r)
    itens = []
    for it in range(I):
        gs = [mk * I + it for mk in range(M)]
        qp = q_pj[gs].sum()
        if qp == 0 and q_a1[gs].sum() == 0:
            continue
        r = linha(q_at[gs].sum(), v_at[gs].sum(), qp, v_pj[gs].sum(), q_a1[gs].sum(), v_a1[gs].sum(),
                  s_at[gs].sum(0), s_pv[gs].sum(0), s_a1[gs].sum(0), prim_g[gs].min(), q_a1t[gs].sum(), v_a1t[gs].sum())
        r.update(item=ITENS[it], produto=ITENS[it],
                 marcas=[marcas[mk] for mk in range(M) if q_pj[mk * I + it] > 0 or q_a1[mk * I + it] > 0],
                 n_produtos=len({x for g in gs for x in prods_g[g]}), lojas=lojas_de(gs))
        itens.append(r)
    itens.sort(key=lambda r: -(r["qtd_proj"] or 0))
    itens_marca.sort(key=lambda r: (marcas.index(r["marca"]), ITENS.index(r["item"])))

    # totais em unidades equivalentes (baldes desmembrados)
    tot = {"qtd": _r(q_at.sum(), 0), "valor": _r(v_at.sum()), "qtd_proj": _r(q_pj.sum(), 0), "valor_proj": _r(v_pj.sum()),
           "qtd_ano1": _r(q_a1.sum(), 0), "valor_ano1": _r(v_a1.sum()), "qtd_adic": _r(q_pj.sum() - q_a1.sum(), 0),
           "valor_adic": _r(v_pj.sum() - v_a1.sum()), "cresc_qtd": _cresc(q_pj.sum(), q_a1.sum()),
           "cresc_valor": _cresc(v_pj.sum(), v_a1.sum()), "n_produtos": tab["total"]["n_produtos"], "n_itens": len(itens),
           "primeira_venda": dstr(prim_g.min()) if prim_g.min() < 32767 else None}

    # produtos do PDV: item do de-para (por marca do recorte) e unidades por venda
    for l in tab["linhas"]:
        i = nomes_idx[l["produto"]]
        vistos = []
        for j in range(M):
            if gid[i, j] >= 0 and (ctx.lojas & (lm == j)).any() and db["prim"][i, ctx.lojas & (lm == j)].min() < 32767:
                d = (ITENS[db["dp_item"][i, j]], db["dp_u"][i, j])
                if d not in vistos:
                    vistos.append(d)
        l["item"] = " / ".join(f"{it}{' ×' + format(u, 'g') if u != 1 else ''}" for it, u in vistos) or "—"

    lojas = []
    for li in np.where(ctx.lojas)[0]:
        qpj = ql_at[li] + ql_pv[li]
        if qpj == 0 and ql_a1[li] == 0:
            continue
        lj = db["meta"]["lojas"][li]
        lojas.append({"loja": lj["nome"], "marca": lj["marca"], "qtd": _r(ql_at[li], 0), "qtd_proj": _r(qpj, 0),
                      "qtd_ano1": _r(ql_a1[li], 0), "valor_proj": _r(vl_at[li] + vl_pv[li]), "valor_ano1": _r(vl_a1[li]),
                      "adic": _r(qpj - ql_a1[li], 0), "cresc": _cresc(qpj, ql_a1[li])})
    mlist = []
    for mk in range(M):
        gs = slice(mk * I, (mk + 1) * I)
        qp, q1 = q_pj[gs].sum(), q_a1[gs].sum()
        if qp == 0 and q1 == 0:
            continue
        mlist.append({"marca": marcas[mk], "qtd_proj": _r(qp, 0), "qtd_ano1": _r(q1, 0), "valor_proj": _r(v_pj[gs].sum()),
                      "valor_ano1": _r(v_a1[gs].sum()), "cresc": _cresc(qp, q1)})
    ev = {"real": s_at.sum(0), "prev": s_pv.sum(0), "ano1": s_a1.sum(0)}
    tab_im = {"linhas": [r for r in itens_marca]}
    return {
        "chave": key, "nome": FAMILIAS[key]["nome"], "total": tot,
        "itens": itens, "itens_marca": itens_marca, "produtos": tab["linhas"],
        "semanas": semanas, "semana_futura": semana_fut,
        "evolucao": {k: _lista(v, 1) for k, v in ev.items()},
        "lojas": sorted(lojas, key=lambda l: -(l["qtd_proj"] or 0)),
        "marcas": sorted(mlist, key=lambda m: -m["qtd_proj"]),
        "insights": _insights_produtos(tab_im, n=5, min_ano1=50),
    }


def _periodo(ctx):
    corte = ctx.corte
    return {"de": dstr(ctx.a), "ate": dstr(ctx.b), "dias": ctx.b - ctx.a + 1,
            "dias_realizados": max(0, min(ctx.b, corte) - ctx.a + 1),
            "dias_projetados": max(0, ctx.b - max(ctx.a, corte + 1) + 1),
            "ano1_de": dstr(max(0, ctx.a - ANO)), "ano1_ate": dstr(ctx.b - ANO), "tem_ano1": ctx.b - ANO >= 0}


@app.post("/api/foco")
def api_foco(f: Filtros):
    ctx = Ctx(f, usar_cupom=False)
    return {"periodo": _periodo(ctx), "familias": [_familia(ctx, k) for k in FAMILIAS]}


JANELA = {"de": "2027-01-04", "ate": "2027-03-20", "nome": "04/01 a 20/03/2027"}


@app.post("/api/apresentacao")
def api_apresentacao(f: Filtros):
    g = Filtros(marcas=f.marcas, de=f.de, ate=f.ate)        # só data e marca
    ctx = Ctx(g, usar_lojas=False, usar_produtos=False, usar_cupom=False)
    fams = [_familia(ctx, k) for k in FAMILIAS]
    # participação de cada família na venda total de produtos do recorte
    q_at, v_at = ctx.prod_real(ctx.a, ctx.b)
    q_r, v_r = ctx.prod_prev(ctx.a, ctx.b)
    total_valor = float((v_at + v_r).sum())
    for fa in fams:
        fa["share_valor"] = _r((fa["total"]["valor_proj"] or 0) / total_valor * 100, 1) if total_valor else None
        fa["produtos"] = fa["produtos"][:15]
        fa["lojas"] = fa["lojas"][:12]
    # janela fixa de comparação (verão 2027): quanto deve vender vs o período filtrado
    jctx = Ctx(Filtros(marcas=f.marcas, de=JANELA["de"], ate=JANELA["ate"]), usar_lojas=False, usar_produtos=False, usar_cupom=False)
    for fa in fams:
        j = _familia(jctx, fa["chave"])
        enx = lambda r: {k: r.get(k) for k in ("marca", "item", "qtd_proj", "valor_proj", "qtd", "qtd_rest")}
        fa["janela"] = {"de": dstr(jctx.a), "ate": dstr(jctx.b), "dias": jctx.b - jctx.a + 1,
                        "dias_projetados": max(0, jctx.b - max(jctx.a, jctx.corte + 1) + 1),
                        "total": {k: j["total"][k] for k in ("qtd_proj", "valor_proj", "qtd")},
                        "itens": [enx(r) for r in j["itens"]], "itens_marca": [enx(r) for r in j["itens_marca"]]}
    return {"periodo": _periodo(ctx), "familias": fams, "total_valor_produtos": _r(total_valor), "janela": JANELA}


# =====================================================================================
# Páginas estáticas
# =====================================================================================
@app.get("/")
def raiz():
    return FileResponse(os.path.join(WEB_DIR, "index.html"), media_type="text/html")


app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
