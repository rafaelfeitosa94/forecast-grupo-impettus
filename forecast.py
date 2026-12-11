"""
Projeções (forecast) do Grupo Impettus com Prophet.

Por que Prophet: modelo aditivo/multiplicativo de tendência + sazonalidade anual + sazonalidade semanal
+ feriados nacionais (Brasil), robusto a dias faltantes e mudanças de tendência — adequado para
horizontes médios e longos (semanas a meses), como as estações do ano.

O que é projetado (diário, do dia seguinte ao último dia completo até FIM_HORIZONTE):
  - faturamento, TC e cupons de CADA LOJA (somáveis: qualquer filtro de marca/loja soma as lojas);
  - quantidade de cada PRODUTO no grupo todo (Prophet para os produtos relevantes; média por dia
    da semana das últimas 8 semanas para os demais). A quantidade é distribuída entre as lojas pela
    participação de cada loja nas últimas 8 semanas, e o valor = quantidade × preço médio da loja.

Saída: data/previsao.npz (+ bloco "modelo" em data/meta.json).

Uso:  python forecast.py            (depois de extract.py)
"""
import json
import logging
import os
import re
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
D0 = date(2025, 1, 1)
FIM_HORIZONTE = date(2027, 3, 31)        # cobre o Verão 2026/27 (até 19/03/2027)
JANELA_RECENTE = 56                      # dias usados para participação/preço/fallback
MIN_HIST = 120                           # dias de histórico para usar Prophet
TOP_PRODUTOS = 450                       # produtos com Prophet (além de Amstel/Praya)
FOCO_RE = re.compile(r"AMSTEL|PRAYA")


def _silenciar():
    warnings.filterwarnings("ignore")
    for n in ("cmdstanpy", "prophet", "prophet.plot"):
        logging.getLogger(n).setLevel(logging.ERROR)
        logging.getLogger(n).propagate = False


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _feriados():
    import holidays
    br = holidays.Brazil(years=range(2024, 2028))
    extra = {}  # datas comerciais fortes para bares
    for y in range(2024, 2028):
        extra[date(y, 12, 31)] = "Réveillon"
        extra[date(y, 12, 24)] = "Véspera de Natal"
        extra[date(y, 6, 12)] = "Dia dos Namorados"
    rows = [{"holiday": n, "ds": pd.Timestamp(d), "lower_window": 0, "upper_window": 0} for d, n in br.items()]
    rows += [{"holiday": n, "ds": pd.Timestamp(d), "lower_window": 0, "upper_window": 0} for d, n in extra.items()]
    # carnaval: o dia anterior e os dias de folia também mexem nas vendas
    df = pd.DataFrame(rows)
    df.loc[df["holiday"].str.contains("Carnaval", case=False), ["lower_window", "upper_window"]] = [-3, 1]
    return df.drop_duplicates(["holiday", "ds"])


def ajustar(args):
    """Ajusta um Prophet numa série diária e devolve (yhat, lo, hi) no horizonte. Roda em processo filho."""
    y, inicio, corte, H, feriados, bandas = args
    _silenciar()
    from prophet import Prophet
    ds = pd.date_range(pd.Timestamp(D0) + pd.Timedelta(days=inicio), periods=len(y))
    df = pd.DataFrame({"ds": ds, "y": y})
    m = Prophet(
        growth="linear",
        # sazonalidade anual só com 2 anos completos de histórico: com menos, o modelo copia picos
        # atípicos do único ano disponível (backtest por estação em 2026: erro médio 3,1% sem ela × 6,4% com ela)
        yearly_seasonality=len(y) >= 730,
        weekly_seasonality=True,
        daily_seasonality=False,
        seasonality_mode="multiplicative",
        changepoint_prior_scale=0.05,
        seasonality_prior_scale=8.0,
        holidays=feriados,
        interval_width=0.8,
        uncertainty_samples=200 if bandas else 0,
    )
    m.fit(df)
    fut = pd.DataFrame({"ds": pd.date_range(ds[-1] + pd.Timedelta(days=1), periods=H)})
    p = m.predict(fut)
    yhat = np.clip(p["yhat"].to_numpy(), 0, None)
    if bandas:
        lo = np.clip(p["yhat_lower"].to_numpy(), 0, None)
        hi = np.clip(p["yhat_upper"].to_numpy(), 0, None)
    else:
        lo = hi = yhat
    # trava de sanidade: projeção diária não passa de 2,5x o maior dia dos últimos 365 dias
    teto = 2.5 * float(np.max(y[-365:])) if len(y) else 0
    return np.minimum(yhat, teto), np.minimum(lo, teto), np.minimum(hi, teto)


def fallback(y, H, dia_corte):
    """Média por dia da semana das últimas 8 semanas (para séries curtas)."""
    rec = y[-JANELA_RECENTE:]
    n = len(rec)
    if n == 0:
        return np.zeros(H)
    # dia da semana de cada posição: o último ponto é o dia `dia_corte`
    dows = np.array([(D0 + timedelta(days=dia_corte - (n - 1 - i))).weekday() for i in range(n)])
    med = np.array([rec[dows == d].mean() if (dows == d).any() else rec.mean() for d in range(7)])
    fdows = np.array([(D0 + timedelta(days=dia_corte + 1 + i)).weekday() for i in range(H)])
    return med[fdows]


def serie(dias, valores, ate):
    """Vetor diário 0..ate com zeros nos dias sem venda."""
    s = np.zeros(ate + 1)
    np.add.at(s, dias, valores)
    return s


def main():
    _silenciar()
    t0 = time.time()
    meta = json.load(open(os.path.join(DATA_DIR, "meta.json"), encoding="utf-8"))
    k = np.load(os.path.join(DATA_DIR, "kpi.npz"))
    p = np.load(os.path.join(DATA_DIR, "produtos.npz"))

    ontem = (date.today() - D0).days - 1
    corte = int(min(meta["dia_max_dados"], ontem))       # último dia completo
    H = (FIM_HORIZONTE - D0).days - corte
    L = len(meta["lojas"])
    P = len(meta["produtos"])
    feriados = _feriados()
    log(f"corte = {D0 + timedelta(days=corte)} | horizonte {H} dias | {L} lojas | {P:,} produtos")

    # ------------------------------------------------------------ KPIs por loja
    m_hist = k["dia"] <= corte
    kl, kd = k["loja"][m_hist], k["dia"][m_hist]
    metricas = ("fat", "tc", "cup")
    prev = np.zeros((3, L, H), dtype="float32")
    lo = np.zeros_like(prev)
    hi = np.zeros_like(prev)
    tarefas, alvo = [], []
    metodo_loja = []
    for li in range(L):
        ml = kl == li
        if not ml.any():
            metodo_loja.append("sem dados")
            continue
        dias = kd[ml]
        ini, ult = int(dias.min()), int(dias.max())
        if corte - ult > 21:                       # loja parada: sem projeção
            metodo_loja.append("inativa")
            continue
        for mi, mt in enumerate(metricas):
            s = serie(dias, k[mt][m_hist][ml], corte)[ini:]
            if len(s) >= MIN_HIST:
                tarefas.append((s, ini, corte, H, feriados, True))
                alvo.append((mi, li))
            else:
                f = fallback(s, H, corte)
                prev[mi, li] = lo[mi, li] = hi[mi, li] = f
        metodo_loja.append("prophet" if corte - ini + 1 >= MIN_HIST else "média semanal")

    # ------------------------------------------------------------ produtos (grupo todo)
    m_hp = p["dia"] <= corte
    pp, pd_, pq, pv, plj = p["prod"][m_hp], p["dia"][m_hp], p["qtd"][m_hp], p["val"][m_hp], p["loja"][m_hp]
    nomes = np.array(meta["produtos"], dtype=object)
    rec = pd_ > corte - JANELA_RECENTE
    q_rec = np.bincount(pp[rec], weights=pq[rec], minlength=P)
    v_ano = np.bincount(pp[pd_ > corte - 365], weights=pv[pd_ > corte - 365], minlength=P)
    ativos = np.where(q_rec > 0)[0]
    foco = np.array([bool(FOCO_RE.search(n)) for n in nomes])
    ordem = ativos[np.argsort(-v_ano[ativos])]
    escolhidos = set(ordem[:TOP_PRODUTOS].tolist()) | set(np.where(foco & (q_rec > 0))[0].tolist())

    prev_prod = np.zeros((P, H), dtype="float32")
    ordem_p = np.argsort(pp, kind="stable")
    pp_s, pd_s, pq_s = pp[ordem_p], pd_[ordem_p], pq[ordem_p]
    cortes = np.searchsorted(pp_s, np.arange(P + 1))
    tarefas_p, alvo_p = [], []
    n_prophet_p = 0
    for pi in ativos:
        a, b = cortes[pi], cortes[pi + 1]
        dias, qs = pd_s[a:b], pq_s[a:b]
        ini = int(dias.min())
        s = serie(dias, qs, corte)[ini:]
        if pi in escolhidos and len(s) >= MIN_HIST and (s[-JANELA_RECENTE:] > 0).sum() >= 20:
            tarefas_p.append((s, ini, corte, H, feriados, False))
            alvo_p.append(pi)
            n_prophet_p += 1
        else:
            prev_prod[pi] = fallback(s, H, corte)

    log(f"Prophet: {len(tarefas)} séries de lojas + {len(tarefas_p)} produtos (8 processos)…")
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as ex:
        for n, ((mi, li), r) in enumerate(zip(alvo, ex.map(ajustar, tarefas, chunksize=4)), 1):
            prev[mi, li], lo[mi, li], hi[mi, li] = r
            if n % 60 == 0:
                log(f"  lojas {n}/{len(tarefas)}")
        for n, (pi, r) in enumerate(zip(alvo_p, ex.map(ajustar, tarefas_p, chunksize=8)), 1):
            prev_prod[pi] = r[0]
            if n % 100 == 0:
                log(f"  produtos {n}/{len(tarefas_p)}")

    # ------------------------------------------------------------ participação loja × produto
    plj_r, pp_r, pq_r, pv_r = plj[rec], pp[rec], pq[rec], pv[rec]
    chave = pp_r.astype(np.int64) * 10000 + plj_r
    uniq, inv = np.unique(chave, return_inverse=True)
    q_par = np.bincount(inv, weights=pq_r)
    v_par = np.bincount(inv, weights=pv_r)
    par_prod = (uniq // 10000).astype("int32")
    par_loja = (uniq % 10000).astype("int16")
    tot = np.bincount(par_prod, weights=q_par, minlength=P)
    share = np.where(tot[par_prod] > 0, q_par / np.maximum(tot[par_prod], 1e-9), 0).astype("float32")
    preco = np.where(q_par > 0, v_par / np.maximum(q_par, 1e-9), 0).astype("float32")
    # loja inativa não recebe projeção de produto
    inativa = np.array([m in ("inativa", "sem dados") for m in metodo_loja])
    share[inativa[par_loja]] = 0
    # renormaliza a participação entre as lojas ativas
    tot2 = np.bincount(par_prod, weights=share, minlength=P)
    share = np.where(tot2[par_prod] > 0, share / np.maximum(tot2[par_prod], 1e-9), 0).astype("float32")

    # ------------------------------------------------------------ validação (backtest por estação)
    log("Backtest do faturamento do grupo por estação…")
    tot_fat = serie(kd, k["fat"][m_hist], corte)
    def dd(x):
        return (date.fromisoformat(x) - D0).days
    origens = [("Outono 2026", dd("2026-03-20"), 92), ("Inverno 2026", dd("2026-06-21"), 92),
               ("Primavera 2026 (até o corte)", dd("2026-09-22"), corte - dd("2026-09-22") + 1),
               ("Últimas 8 semanas", corte - 55, 56)]
    bt_res = []
    for nome, o, h in origens:
        if o < MIN_HIST or h <= 0 or o + h > corte + 1:
            continue
        yh, _, _ = ajustar((tot_fat[:o], 0, o - 1, h, feriados, False))
        real = tot_fat[o:o + h]
        bt_res.append({"periodo": nome, "dias": int(h),
                       "erro_total": round(float((yh.sum() - real.sum()) / max(real.sum(), 1) * 100), 1),
                       "mape_diario": round(float(np.mean(np.abs(yh - real) / np.maximum(real, 1)) * 100), 1)})
        log(f"  {nome}: erro no total {bt_res[-1]['erro_total']:+.1f}% | erro diário médio {bt_res[-1]['mape_diario']:.1f}%")
    erro_medio = round(float(np.mean([abs(b["erro_total"]) for b in bt_res])), 1) if bt_res else None

    np.savez_compressed(
        os.path.join(DATA_DIR, "previsao.tmp.npz"),
        kpi=prev.astype("float32"), kpi_lo=lo.astype("float32"), kpi_hi=hi.astype("float32"),
        prod=prev_prod, par_prod=par_prod, par_loja=par_loja, par_share=share, par_preco=preco,
    )
    os.replace(os.path.join(DATA_DIR, "previsao.tmp.npz"), os.path.join(DATA_DIR, "previsao.npz"))
    meta["modelo"] = {
        "biblioteca": "Prophet (Meta) — tendência, sazonalidade semanal, feriados do Brasil e sazonalidade anual (a partir de 2 anos de histórico)",
        "gerado_em": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "dia_corte": corte,
        "data_corte": (D0 + timedelta(days=corte)).isoformat(),
        "horizonte_ate": FIM_HORIZONTE.isoformat(),
        "dias_horizonte": H,
        "lojas_prophet": metodo_loja.count("prophet"),
        "lojas_media": metodo_loja.count("média semanal"),
        "lojas_inativas": metodo_loja.count("inativa"),
        "produtos_prophet": n_prophet_p,
        "produtos_media": int(len(ativos) - n_prophet_p),
        "sazonalidade_anual": (corte + 1) >= 730,
        "backtest": {"estacoes": bt_res, "erro_medio_abs": erro_medio},
    }
    meta["metodo_loja"] = metodo_loja
    with open(os.path.join(DATA_DIR, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    log(f"OK em {time.time() - t0:.0f}s — backtest: erro médio no total das estações {erro_medio}%")


if __name__ == "__main__":
    main()
