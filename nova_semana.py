"""Põe a semana na fila como RASCUNHO (nada é publicado até a aprovação no app).

Antes: copie a mídia da semana para midia/<segunda>/ (JPG e MP4, mais as legendas .txt) e escreva
midia/<segunda>/plano.csv com uma linha por peça:

  quando,tipo,arquivos,legenda
  2027-01-04T08:00,story,1-segunda-story-manha.jpg,
  2027-01-04T12:00,reel,1-segunda-reel-gancho.mp4,legenda-reel-gancho.txt
  2027-01-05T12:00,carrossel,carrossel-1-slide-1.jpg | carrossel-1-slide-2.jpg | carrossel-1-slide-3.jpg,legenda-carrossel-1.txt

(os nomes em `arquivos` e `legenda` são relativos à pasta da semana; carrossel separa os slides com " | ")

Uso:
  python nova_semana.py 2027-01-04            confere e mostra o que entraria (não grava nada)
  python nova_semana.py 2027-01-04 --gravar   acrescenta as linhas no FIM da fila.csv
Nunca muda nem apaga linhas que já estão na fila. Peça já presente (mesmo primeiro arquivo) não entra de novo.
"""
import csv, datetime, os, sys

try:  # no Windows o console é cp1252 e os acentos saem quebrados
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
FILA = os.path.join(AQUI, "fila.csv")
CAMPOS = ["quando", "tipo", "arquivos", "legenda", "status", "resultado"]
TIPOS = {"story", "post", "carrossel", "reel"}
IMG, VID = (".jpg", ".jpeg"), (".mp4", ".mov")
LIMITE_ARQUIVO = 95 * 1024 * 1024  # o GitHub recusa arquivo acima de 100 MB


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    semana = args[0]
    datetime.date.fromisoformat(semana)
    pasta_rel = f"midia/{semana}"
    pasta = os.path.join(AQUI, pasta_rel)
    plano = os.path.join(pasta, "plano.csv")
    if not os.path.exists(plano):
        sys.exit(f"não achei {pasta_rel}/plano.csv")
    with open(FILA, encoding="utf-8-sig", newline="") as f:
        fila = list(csv.DictReader(f))
    ja = {l["arquivos"].split("|")[0].strip() for l in fila}
    agora = datetime.datetime.now()
    novas, problemas = [], []
    with open(plano, encoding="utf-8-sig", newline="") as f:
        for n, l in enumerate(csv.DictReader(f), start=2):
            onde = f"plano.csv linha {n}"
            tipo = (l.get("tipo") or "").strip().lower()
            try:
                quando = datetime.datetime.fromisoformat((l.get("quando") or "").strip())
            except ValueError:
                problemas.append(f"{onde}: horário inválido ({l.get('quando')!r}); use AAAA-MM-DDTHH:MM")
                continue
            if tipo not in TIPOS:
                problemas.append(f"{onde}: tipo {tipo!r} (use story, post, carrossel ou reel)")
                continue
            arqs = [a.strip() for a in (l.get("arquivos") or "").split("|") if a.strip()]
            leg = (l.get("legenda") or "").strip()
            erro = []
            if quando < agora:
                erro.append("horário já passou")
            if tipo == "carrossel" and not 2 <= len(arqs) <= 10:
                erro.append(f"carrossel com {len(arqs)} imagens (de 2 a 10)")
            if tipo != "carrossel" and len(arqs) != 1:
                erro.append(f"{tipo} leva 1 arquivo (tem {len(arqs)})")
            for a in arqs:
                p = os.path.join(pasta, a)
                ext = os.path.splitext(a)[1].lower()
                if not os.path.exists(p):
                    erro.append(f"falta o arquivo {a}")
                elif os.path.getsize(p) > LIMITE_ARQUIVO:
                    erro.append(f"{a} tem mais de 95 MB")
                if tipo in ("post", "carrossel") and ext not in IMG:
                    erro.append(f"{a}: {tipo} só com JPG")
                if tipo == "reel" and ext not in VID:
                    erro.append(f"{a}: reel só com MP4")
                if tipo == "story" and ext not in IMG + VID:
                    erro.append(f"{a}: story com JPG ou MP4")
            if tipo == "story" and leg:
                erro.append("story não leva legenda (deixe vazio)")
            if tipo != "story":
                if not leg:
                    erro.append("falta a legenda .txt")
                elif not os.path.exists(os.path.join(pasta, leg)):
                    erro.append(f"falta a legenda {leg}")
                else:
                    t = open(os.path.join(pasta, leg), encoding="utf-8-sig").read().strip()
                    if len(t) > 2200:
                        erro.append(f"legenda com {len(t)} caracteres (até 2200)")
                    if t.count("#") > 30:
                        erro.append("mais de 30 hashtags")
            primeiro = f"{pasta_rel}/{arqs[0]}" if arqs else ""
            if primeiro in ja:
                print(f"  (já está na fila, não entra de novo: {primeiro})")
                continue
            if erro:
                problemas.append(f"{onde} ({tipo} {quando:%d/%m %H:%M}): " + "; ".join(erro))
                continue
            novas.append({"quando": quando.strftime("%Y-%m-%dT%H:%M"), "tipo": tipo,
                          "arquivos": " | ".join(f"{pasta_rel}/{a}" for a in arqs),
                          "legenda": f"{pasta_rel}/{leg}" if leg else "", "status": "rascunho", "resultado": ""})
    for l in novas:
        print(f"  + {l['quando']}  {l['tipo']:<9}  {l['arquivos'].split(' | ')[0]}" + (f"  (+{l['arquivos'].count('|')} slides)" if "|" in l["arquivos"] else ""))
    if problemas:
        print("\nPROBLEMAS (estas peças NÃO entram):")
        for p in problemas:
            print("  - " + p)
    print(f"\n{len(novas)} peça(s) prontas para entrar como rascunho; {len(problemas)} com problema.")
    if "--gravar" not in sys.argv:
        print("Nada foi gravado. Para gravar: python nova_semana.py " + semana + " --gravar")
        return
    if not novas:
        return
    with open(FILA, "rb") as f:
        conteudo = f.read()
    with open(FILA, "a", encoding="utf-8", newline="") as f:
        if conteudo and not conteudo.endswith(b"\n"):
            f.write("\r\n")
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        for l in sorted(novas, key=lambda x: x["quando"]):
            w.writerow(l)
    print(f"Gravado: {len(novas)} linha(s) no fim da fila.csv, como rascunho.")


if __name__ == "__main__":
    main()
