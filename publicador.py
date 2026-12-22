"""Publicador da fila. Roda no GitHub Actions (publicar.yml): a cada 10 min, quando o vigia vê um post vencido,
quando alguém aprova pelo app e quando há push em fila.csv ou gatilho.txt.
Lê fila.csv e publica pela API (instagram.py) tudo o que já passou do horário e está "pendente" (aprovado).

Colunas de fila.csv:
  quando     2027-01-04T08:00   (horário local, no fuso do TZ do workflow)
  tipo       story | post | carrossel | reel
  arquivos   caminhos relativos ao repositório (midia/<semana>/...), separados por " | " (carrossel: de 2 a 10)
  legenda    caminho de um .txt (post, carrossel, reel), ou vazio (story não tem legenda)
  status     rascunho | pendente | publicado | erro | atrasado | cancelado
  resultado  link do post, ou a mensagem de erro
Status:
  rascunho   entrou na fila e espera a aprovação no app (NÃO sai)
  pendente   aprovado: sai no horário
  publicado  saiu (resultado = link)
  erro       a API recusou (resultado = motivo); abre um aviso no GitHub
  atrasado   venceu há mais de 3 h sem sair: NÃO sai, para não postar fora de hora (aprovar de novo posta na hora)
  cancelado  vetado no app (ou a outra versão foi a escolhida)
"""
import csv, datetime, os, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
FILA = os.path.join(AQUI, "fila.csv")
TRAVA = os.path.join(AQUI, ".publicador.lock")
CAMPOS = ["quando", "tipo", "arquivos", "legenda", "status", "resultado"]
ATRASO_MAX = datetime.timedelta(hours=3)
# repositório público: depois de publicada, a mídia sai do repositório (fica leve e não expõe o arquivo por muito tempo).
# Ela continua no histórico do git e na pasta de produção do computador. Para manter, use APAGAR_MIDIA_POSTADA=nao.
APAGAR = os.environ.get("APAGAR_MIDIA_POSTADA", "sim").lower() != "nao"


def caminho(p):
    p = p.strip()
    return p if os.path.isabs(p) else os.path.join(AQUI, p)


def main():
    if not os.path.exists(FILA):
        return
    # trava simples contra execução dupla (expira em 30 min)
    if os.path.exists(TRAVA) and (datetime.datetime.now().timestamp() - os.path.getmtime(TRAVA)) < 1800:
        return
    open(TRAVA, "w").close()
    try:
        with open(FILA, encoding="utf-8-sig", newline="") as f:
            linhas = list(csv.DictReader(f))
        agora = datetime.datetime.now()
        mudou = False
        for l in sorted(linhas, key=lambda x: x["quando"]):
            if l.get("status", "").strip() != "pendente":
                continue
            quando = datetime.datetime.fromisoformat(l["quando"].strip())
            if quando > agora:
                continue
            mudou = True
            l["_avisar"] = True
            if agora - quando > ATRASO_MAX:
                l["status"], l["resultado"] = "atrasado", f"não publicado: passou mais de 3 h do horário ({agora:%d/%m %H:%M})"
                continue
            cmd = [sys.executable, "-I", os.path.join(AQUI, "instagram.py"), l["tipo"].strip()]
            cmd += [caminho(a) for a in l["arquivos"].split("|") if a.strip()]
            if l.get("legenda", "").strip():
                cmd += ["--legenda", caminho(l["legenda"])]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, cwd=AQUI)
            saida = (r.stdout + r.stderr).strip().splitlines()
            print("\n".join(saida))
            ultima = saida[-1] if saida else ""
            if r.returncode == 0:
                l["status"], l["resultado"] = "publicado", ultima.replace("publicado:", "").strip()
                if APAGAR:
                    for a in l["arquivos"].split("|"):
                        try:
                            os.remove(caminho(a))
                        except OSError:
                            pass
            else:
                l["status"], l["resultado"] = "erro", ultima[:300]
        falhas = [l for l in linhas if l.get("status") in ("erro", "atrasado") and l.get("_avisar")]
        if falhas:  # o publicar.yml procura esta linha e abre um aviso (issue) para o dono do repositório
            print("FALHAS:", [(l["quando"], l["tipo"], l["status"], l["resultado"]) for l in falhas])
        if mudou:
            with open(FILA, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=CAMPOS, extrasaction="ignore")
                w.writeheader()
                for l in linhas:
                    w.writerow({k: l.get(k, "") for k in CAMPOS})
    finally:
        os.remove(TRAVA)


if __name__ == "__main__":
    main()
