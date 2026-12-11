"""
De-para dos produtos Amstel e Praya: cada produto do PDV, em cada marca, vira um item padronizado.

  item        600 ml · Long neck · Caneca · Tulipa · Caldereta · Chopp · Lata · Outros
  unidades    quantas unidades do item uma venda representa (balde de 4 x 600 ml = 4 unidades de 600 ml)
  fator_valor parte do valor que é cerveja (combo com comida: só a parte da bebida, pelo preço médio do item)

Por marca (pedido do marketing):
  Mané    -> 600 ml, Long neck, Caneca, Tulipa       (garotinho e chopp promocional = Tulipa)
  Buteco  -> 600 ml, Long neck, Caneca, Caldereta    (garotinho e chopp 300 ml = Caldereta; 500 ml = Caneca)
  Espetto -> 600 ml, Long neck, Caneca, Tulipa       (copo 300/400 ml e garotinho = Tulipa; copo 500 ml = Caneca)
  Sirène  -> 600 ml, Long neck, Chopp, Litrão (Pilsen 1 litro); growler (1 L de chopp) = 2 canecas
  Amstel Vibes fica fora da análise (item "Excluir")
Baldes são desmembrados: os de 600 ml somam em 600 ml, os de long neck em Long neck.
No Buteco o que não é desses itens (chopp liberado, combo Hora do Rufino) fica fora: item "Excluir".

O resultado fica em depara_amstel_praya.csv (separador ";"), que pode ser editado à mão:
o painel usa o CSV e só aplica as regras abaixo aos produtos que ainda não estão nele.

  python depara.py            # acrescenta ao CSV os produtos novos (mantém as linhas existentes)
  python depara.py --refazer  # regera o CSV inteiro pelas regras
"""
import csv
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(ROOT, "depara_amstel_praya.csv")

FAMILIAS = {"AMSTEL": "Amstel", "PRAYA": "Praya"}
ITENS = ["600 ml", "Long neck", "Caneca", "Tulipa", "Caldereta", "Chopp", "Litrão", "Lata", "Outros"]
EXCLUIR = "Excluir"     # item que não entra na análise (ex.: ação de chopp liberado no Buteco)
CAMPOS = ["familia", "marca", "produto", "item", "unidades", "fator_valor", "regra"]

COMBO_COMIDA = re.compile(r"ESPET|TABUA|PETISQ|HORA DO|SHOT")
BALDE = re.compile(r"BALDE|COMBO|\bX\d")


def familia(nome: str):
    for k in FAMILIAS:
        if k in nome:
            return k
    return None


def _sem_medidas(n: str) -> str:
    """Tira volumes e preços para os números que sobram serem quantidades."""
    n = re.sub(r"\d+\s*ML\b", " ", n)
    n = re.sub(r"\b\d+[.,]\d+\b", " ", n)       # 5,99
    n = re.sub(r"\b\d+/\d+\b", " ", n)          # 12/06
    n = re.sub(r"\b1\s*LITRO\b", " ", n)
    return n


def unidades(nome: str):
    """Quantidade de bebidas numa venda; None quando é balde sem número (resolvido pelo preço)."""
    n = _sem_medidas(nome)
    for pad in (r"LEVE\s*(\d+)", r"\b(\d+)\s*(?:UN|UND|UNID)\b", r"\bX\s*(\d+)\b", r"(?:\bC\b|\bCOM\b|\+)\s*(\d+)\b",
                r"^0*(\d+)\s", r"BALDE\D*?(\d+)"):
        m = re.search(pad, n)
        if m and 0 < int(m.group(1)) <= 24:
            return int(m.group(1))
    if re.search(r"\bDUPLA\b", n):
        return 2
    if "GROWLER" in n:                           # 1 litro de chopp = 2 canecas
        return 2
    if BALDE.search(n):
        return None
    return 1


def item(nome: str, marca: str) -> str:
    it = _item(nome, marca)
    return EXCLUIR if it == "Outros" and marca == "BUTECO" else it


def _item(nome: str, marca: str) -> str:
    n = nome
    if re.search(r"LATA|(?<!\d)350\s*ML|(?<!\d)269|(?<!\d)473", n):
        return "Lata"
    if "VIBES" in n:
        return EXCLUIR
    if "GROWLER" in n:
        return "Caneca"
    if re.search(r"\b1\s*LITRO\b|LITRAO", n):
        return "Litrão"
    if re.search(r"LIBERADO|HORA DO", n):
        return "Outros"
    if re.search(r"600|GARRAFA", n):
        return "600 ml"
    if re.search(r"\bLN\b|LONG|ULTRA|355|ZERO ALCOOL", n):
        return "Long neck"
    if "CALDERETA" in n:
        return "Caldereta"
    if re.search(r"\bTUL", n):
        return "Tulipa"
    if re.search(r"CANECA|COPAO|500\s*ML|ZERO GRAU", n):
        return "Caneca"
    if re.search(r"GAROTINHO|300\s*ML|400\s*ML|CHEGADEIRA", n):
        return "Caldereta" if marca == "BUTECO" else "Tulipa"
    if re.search(r"CHOP", n):
        if marca == "MANE":
            return "Tulipa"
        return "Chopp"
    if BALDE.search(n):
        return "Long neck"     # balde sem formato no nome: long neck (Praya só tem LN em balde)
    return "Outros"


def regras(pares, preco_medio):
    """pares: [(familia, marca, produto)]; preco_medio: {(marca, produto): preço médio da venda}.
    Devolve as linhas do de-para (dicts com CAMPOS)."""
    linhas = []
    for fam, marca, prod in pares:
        u = unidades(prod)
        linhas.append({"familia": fam, "marca": marca, "produto": prod, "item": item(prod, marca),
                       "unidades": u, "fator_valor": 1.0, "regra": ""})
    # preço de referência de 1 unidade de cada item: produtos simples (1 unidade, sem combo)
    ref = {}
    for l in linhas:
        pm = preco_medio.get((l["marca"], l["produto"]))
        if l["unidades"] == 1 and pm and pm > 1 and not BALDE.search(l["produto"]) and not COMBO_COMIDA.search(l["produto"]):
            ref.setdefault((l["familia"], l["item"], l["marca"]), []).append(pm)
            ref.setdefault((l["familia"], l["item"], None), []).append(pm)
    ref = {k: sorted(v)[len(v) // 2] for k, v in ref.items()}      # mediana
    # baldes com quantidade no nome (para achar o equivalente de mesmo preço)
    baldes = [(l["familia"], l["item"], l["unidades"], preco_medio.get((l["marca"], l["produto"])), l["produto"])
              for l in linhas if l["unidades"] and l["unidades"] > 1 and BALDE.search(l["produto"])]
    for l in linhas:
        r = ref.get((l["familia"], l["item"], l["marca"])) or ref.get((l["familia"], l["item"], None))
        pm = preco_medio.get((l["marca"], l["produto"]))
        notas = []
        if l["unidades"] is None:
            igual = [b for b in baldes if b[0] == l["familia"] and b[1] == l["item"] and pm and b[3]
                     and abs(b[3] / pm - 1) <= 0.05]
            if igual:
                l["unidades"] = igual[0][2]
                notas.append(f"balde sem quantidade no nome: {l['unidades']} un., mesmo preço de {igual[0][4]}")
            else:
                l["unidades"] = max(1, round(pm / r)) if pm and r else 1
                notas.append(f"balde sem quantidade no nome: {l['unidades']} un. pelo preço (R$ {pm or 0:.2f} / R$ {r or 0:.2f})")
        elif "GROWLER" in l["produto"]:
            notas.append("growler de 1 L = 2 canecas")
        elif l["unidades"] > 1:
            notas.append(f"{l['unidades']} un. pela descrição")
        if COMBO_COMIDA.search(l["produto"]) and pm and r and l["item"] not in ("Outros", EXCLUIR):
            l["fator_valor"] = round(min(1.0, l["unidades"] * r / pm), 3)
            notas.append(f"combo com comida: só {l['fator_valor']:.0%} do valor é a bebida")
        if l["item"] == "Outros":
            notas.append("sem formato definido: revisar")
        if l["item"] == EXCLUIR:
            notas.append("fora da análise" + (" (Amstel Vibes)" if "VIBES" in l["produto"] else " (ação de chopp liberado / fora dos itens do Buteco)"))
        l["regra"] = "; ".join(notas)
    return linhas


def ler_csv(path=CSV_PATH):
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            try:
                r["unidades"] = float(str(r["unidades"]).replace(",", "."))
                r["fator_valor"] = float(str(r["fator_valor"]).replace(",", "."))
            except (TypeError, ValueError):
                continue
            if r.get("item") not in ITENS and r.get("item") != EXCLUIR:
                r["item"] = "Outros"
            out[(r["marca"].strip().upper(), r["produto"].strip().upper())] = r
    return out


def gravar_csv(linhas, path=CSV_PATH):
    ordem = ITENS + [EXCLUIR]
    linhas = sorted(linhas, key=lambda l: (l["familia"], l["marca"], ordem.index(l["item"]), l["produto"]))
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS, delimiter=";")
        w.writeheader()
        for l in linhas:
            w.writerow({**l, "unidades": f"{float(l['unidades']):g}".replace(".", ","),
                        "fator_valor": f"{float(l['fator_valor']):g}".replace(".", ",")})


def pares_dos_dados(meta, p):
    """(familia, marca, produto) vendidos e preço médio de cada par, a partir de data/produtos.npz."""
    import numpy as np
    nomes = meta["produtos"]
    marcas = [l["marca"] for l in meta["lojas"]]
    fam = np.array([familia(n) is not None for n in nomes])
    m = fam[p["prod"]]
    lm = np.array([sorted(set(marcas)).index(x) for x in marcas])
    mk = sorted(set(marcas))
    key = p["prod"][m].astype(np.int64) * len(mk) + lm[p["loja"][m]]
    q = np.bincount(key, weights=p["qtd"][m], minlength=len(nomes) * len(mk))
    v = np.bincount(key, weights=p["val"][m], minlength=len(nomes) * len(mk))
    pares, preco = [], {}
    for k in np.where(q > 0)[0]:
        prod, mi = divmod(int(k), len(mk))
        pares.append((familia(nomes[prod]), mk[mi], nomes[prod]))
        preco[(mk[mi], nomes[prod])] = float(v[k] / q[k]) if q[k] else 0.0
    return pares, preco


def main():
    import argparse
    import json
    import numpy as np
    ap = argparse.ArgumentParser()
    ap.add_argument("--refazer", action="store_true")
    a = ap.parse_args()
    meta = json.load(open(os.path.join(ROOT, "data", "meta.json"), encoding="utf-8"))
    p = dict(np.load(os.path.join(ROOT, "data", "produtos.npz")))
    pares, preco = pares_dos_dados(meta, p)
    novas = regras(pares, preco)
    atual = {} if a.refazer else ler_csv()
    final = [atual[(l["marca"], l["produto"])] if (l["marca"], l["produto"]) in atual else l for l in novas]
    # mantém linhas editadas à mão de produtos que não venderam no período da base
    chaves = {(l["marca"], l["produto"]) for l in final}
    final += [r for k, r in atual.items() if k not in chaves]
    gravar_csv(final)
    n_novos = sum(1 for l in novas if (l["marca"], l["produto"]) not in atual)
    print(f"{CSV_PATH}: {len(final)} linhas ({n_novos} novas)")


if __name__ == "__main__":
    main()
