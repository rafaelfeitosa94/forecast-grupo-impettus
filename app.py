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

        _DB.update(meta=meta, L=L, P=P, nd=nd, corte=corte, H=f["kpi"].shape[2], marcas=marcas,
                   loja_marca=loja_marca, kpi=kpi, cv=c, cv_key=cv_key, cnt_tot=cnt_tot, val_tot=val_tot,
                   p=p, prev=f, pm=pm, v365=v365, fam=fam, fmt=fmt, nomes=np.array(nomes, dtype=object))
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

    linhas = []
    for j, i in enumerate(ordem):
        linhas.append({
            "produto": db["nomes"][i], "formato": db["fmt"][i],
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
    resumo = lambda l: {k: l[k] for k in ("produto", "formato", "qtd_proj", "qtd_ano1", "qtd_adic", "cresc_qtd",
                                         "valor_proj", "valor_adic", "cresc_valor", "ev")}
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
    db = ctx.db
    base = db["fam"][key].copy()
    if ctx.prods is not None and (base & ctx.prods).any():
        base &= ctx.prods
    ids_ctx_prods, ctx.prods = ctx.prods, None
    tab = _bloco_produtos(ctx, ids_base=base, limite=200)
    ctx.prods = ids_ctx_prods
    a, b = ctx.a, ctx.b
    # série semanal da família
    nw = len(tab["semanas"])
    ev = {"real": np.zeros(nw), "prev": np.zeros(nw), "ano1": np.zeros(nw)}
    for l in tab["linhas"]:
        for k in ev:
            ev[k] += np.array(l["ev"][k])
    # por formato
    fmts = {}
    for l in tab["linhas"]:
        g = fmts.setdefault(l["formato"], {"formato": l["formato"], "qtd_proj": 0, "qtd_ano1": 0, "valor_proj": 0,
                                            "valor_ano1": 0, "qtd": 0, "produtos": 0})
        g["qtd_proj"] += l["qtd_proj"] or 0
        g["qtd_ano1"] += l["qtd_ano1"] or 0
        g["valor_proj"] += l["valor_proj"] or 0
        g["valor_ano1"] += l["valor_ano1"] or 0
        g["qtd"] += l["qtd"] or 0
        g["produtos"] += 1
    for g in fmts.values():
        g["cresc_qtd"] = _cresc(g["qtd_proj"], g["qtd_ano1"])
        g["adic"] = g["qtd_proj"] - g["qtd_ano1"]
    # por marca e por loja (quantidade projetada e ano -1)
    p = db["p"]
    sh_full = db["prev"]
    por_loja = {}
    for nome_q, lo_d, hi_d in (("real", a, b), ("ano1", a - ANO, b - ANO)):
        lo, hi = max(lo_d, 0), min(hi_d, ctx.corte)
        if hi < lo:
            continue
        m = (p["dia"] >= lo) & (p["dia"] <= hi) & ctx.lojas[p["loja"]] & base[p["prod"]]
        q = np.bincount(p["loja"][m], weights=p["qtd"][m], minlength=db["L"])
        v = np.bincount(p["loja"][m], weights=p["val"][m], minlength=db["L"])
        por_loja[nome_q] = (q, v)
    lo, hi = max(a, ctx.corte + 1), min(b, ctx.corte + db["H"])
    qf = np.zeros(db["L"])
    vf = np.zeros(db["L"])
    if hi >= lo:
        tot = sh_full["prod"][:, lo - ctx.corte - 1:hi - ctx.corte].sum(1).astype(np.float64)
        ok = ctx.lojas[sh_full["par_loja"]] & base[sh_full["par_prod"]]
        qp = tot[sh_full["par_prod"][ok]] * sh_full["par_share"][ok]
        qf = np.bincount(sh_full["par_loja"][ok], weights=qp, minlength=db["L"])
        vf = np.bincount(sh_full["par_loja"][ok], weights=qp * sh_full["par_preco"][ok], minlength=db["L"])
    zero = (np.zeros(db["L"]), np.zeros(db["L"]))
    qr, vr = por_loja.get("real", zero)
    qa, va = por_loja.get("ano1", zero)
    lojas = []
    for li in np.where(ctx.lojas)[0]:
        qpj = qr[li] + qf[li]
        if qpj == 0 and qa[li] == 0:
            continue
        lj = db["meta"]["lojas"][li]
        lojas.append({"loja": lj["nome"], "marca": lj["marca"], "qtd": _r(qr[li], 0), "qtd_proj": _r(qpj, 0),
                      "qtd_ano1": _r(qa[li], 0), "valor_proj": _r(vr[li] + vf[li]), "valor_ano1": _r(va[li]),
                      "adic": _r(qpj - qa[li], 0), "cresc": _cresc(qpj, qa[li])})
    marcas = {}
    for l in lojas:
        m = marcas.setdefault(l["marca"], {"marca": l["marca"], "qtd_proj": 0, "qtd_ano1": 0, "valor_proj": 0, "valor_ano1": 0})
        for k in ("qtd_proj", "qtd_ano1", "valor_proj", "valor_ano1"):
            m[k] += l[k] or 0
    for m in marcas.values():
        m["cresc"] = _cresc(m["qtd_proj"], m["qtd_ano1"])
    return {
        "chave": key, "nome": FAMILIAS[key]["nome"], "total": tab["total"], "produtos": tab["linhas"],
        "semanas": tab["semanas"], "semana_futura": tab["semana_futura"],
        "evolucao": {k: _lista(v, 1) for k, v in ev.items()},
        "formatos": sorted(fmts.values(), key=lambda g: -g["qtd_proj"]),
        "lojas": sorted(lojas, key=lambda l: -(l["qtd_proj"] or 0)),
        "marcas": sorted(marcas.values(), key=lambda m: -m["qtd_proj"]),
        "insights": _insights_produtos(tab, n=5, min_ano1=20),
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
    return {"periodo": _periodo(ctx), "familias": fams, "total_valor_produtos": _r(total_valor)}


# =====================================================================================
# Páginas estáticas
# =====================================================================================
@app.get("/")
def raiz():
    return FileResponse(os.path.join(WEB_DIR, "index.html"), media_type="text/html")


app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
