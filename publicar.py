"""
Atualiza e publica o Forecast:
  1. extract.py  — coleta no SQL Server (mesmas queries do coletor do ERP / SRVTESTE)
  2. depara.py   — produtos Amstel/Praya novos entram no de-para (as linhas editadas ficam)
  3. forecast.py — projeções Prophet
  4. git commit dos dados (data/*.npz, data/meta.json) e git push -> o Vercel publica sozinho

Uso:
  python publicar.py                 # tudo
  python publicar.py --sem-extrair   # só refaz projeções e publica
  python publicar.py --sem-enviar    # só atualiza os dados locais
Log em data/logs/publicar.log.
"""
import argparse
import os
import subprocess
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT, "data", "logs")
ARQUIVOS = ["depara_amstel_praya.csv", "data/meta.json", "data/kpi.npz", "data/cupons.npz", "data/produtos.npz", "data/previsao.npz"]


def rodar(cmd, **kw):
    print(">", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=ROOT, **kw)
    if r.returncode:
        raise SystemExit(f"falhou: {' '.join(cmd)} (código {r.returncode})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-extrair", action="store_true")
    ap.add_argument("--sem-enviar", action="store_true")
    a = ap.parse_args()
    os.makedirs(LOG_DIR, exist_ok=True)
    py = sys.executable
    if not a.sem_extrair:
        rodar([py, "-u", "extract.py"])
    rodar([py, "-u", "depara.py"])        # acrescenta produtos Amstel/Praya novos ao de-para
    rodar([py, "-u", "forecast.py"])
    if a.sem_enviar:
        return
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        print("Sem repositório git: dados atualizados só localmente.")
        return
    rodar(["git", "add", *ARQUIVOS])
    mudou = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode != 0
    if not mudou:
        print("Dados iguais aos publicados: nada a enviar.")
        return
    rodar(["git", "commit", "-m", f"Dados {datetime.now():%Y-%m-%d %H:%M}"])
    remotos = subprocess.run(["git", "remote"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    if remotos:
        rodar(["git", "pull", "--rebase", "--autostash", "-X", "theirs"])   # alterações locais não travam a rotina
        rodar(["git", "push"])
    else:
        print("Repositório sem remoto: configure o GitHub (ver README) para publicar no Vercel.")


if __name__ == "__main__":
    main()
