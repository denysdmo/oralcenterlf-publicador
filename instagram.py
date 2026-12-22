"""Publica no Instagram pela API oficial da Meta (Instagram Graph API, conta profissional ligada a uma Página do Facebook).

Uso (no GitHub Actions; os caminhos são relativos ao repositório):
  python -I instagram.py story     midia/2027-01-04/arte.jpg                         [--teste]
  python -I instagram.py post      midia/2027-01-04/post.jpg --legenda legenda.txt   [--teste]
  python -I instagram.py carrossel midia/.../1.jpg midia/.../2.jpg ... --legenda legenda.txt [--teste]
  python -I instagram.py reel      midia/2027-01-04/reel.mp4 --legenda legenda.txt [--capa capa.jpg] [--teste]

--teste: cria o container na Meta e espera ficar pronto, mas NÃO publica (use o teste.yml).
Segredos (GitHub › Settings › Secrets and variables › Actions): IG_TOKEN e IG_USER_ID. O token nunca é impresso.
Como a Meta busca a mídia: o repositório é PÚBLICO, então cada arquivo tem um link raw.githubusercontent.com.
A API só aceita imagem em JPEG e vídeo em MP4/MOV. Se o vídeo por link falhar, tenta o upload direto (resumable).
"""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request

API_VERSAO = os.environ.get("IG_API_VERSAO", "v21.0")  # use a versão mais nova listada na documentação da Meta
API = f"https://graph.facebook.com/{API_VERSAO}"


def env():
    token, uid = os.environ.get("IG_TOKEN", ""), os.environ.get("IG_USER_ID", "")
    if not token or not uid:
        sys.exit("faltam os segredos IG_TOKEN e IG_USER_ID (GitHub › Settings › Secrets and variables › Actions)")
    return token, uid


TOKEN, UID = env()


def api(metodo, caminho, **params):
    params["access_token"] = TOKEN
    dados = urllib.parse.urlencode(params).encode()
    url = f"{API}/{caminho}"
    req = urllib.request.Request(url + ("?" + dados.decode() if metodo == "GET" else ""), data=None if metodo == "GET" else dados, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        corpo = json.load(e)
        raise RuntimeError(f"API {caminho.split('?')[0]}: {corpo.get('error', corpo).get('message', corpo)}") from None


def cria(**params):
    """Cria o container. A Meta às vezes devolve "Timeout" (não baixou a mídia a tempo).
    Criar container não publica nada, então dá para tentar de novo com segurança."""
    for t in range(4):
        try:
            return api("POST", f"{UID}/media", **params)["id"]
        except (RuntimeError, OSError) as e:
            if t == 3:
                raise
            print(f"  criar mídia falhou ({e}); tentando de novo em {30 * (t + 1)} s")
            time.sleep(30 * (t + 1))


def link_publico(caminho):
    """Link raw do GitHub para o arquivo (o repositório precisa ser público)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("rode pelo GitHub Actions (falta GITHUB_REPOSITORY)")
    ramo = os.environ.get("GITHUB_REF_NAME") or "main"
    rel = os.path.relpath(os.path.abspath(caminho), os.getcwd()).replace(os.sep, "/")
    if not rel.lower().endswith((".jpg", ".jpeg", ".mp4", ".mov")):
        raise RuntimeError("a mídia precisa estar em JPG ou MP4: " + rel)
    if not os.path.exists(caminho):
        raise RuntimeError("arquivo não está no repositório: " + rel)
    return f"https://raw.githubusercontent.com/{repo}/{ramo}/" + urllib.parse.quote(rel)


def espera(cid, limite=300):
    """Espera o container ficar FINISHED (vídeo demora)."""
    ini = time.time()
    while True:
        st = api("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {st}")
        if time.time() - ini > limite:
            raise RuntimeError("container não ficou pronto a tempo")
        time.sleep(5)


def reel_direto(arquivo, legenda, extra):
    """Plano B para vídeo: upload direto para a Meta (protocolo resumable), sem link público."""
    r = api("POST", f"{UID}/media", media_type="REELS", upload_type="resumable", caption=legenda, share_to_feed="true", **extra)
    cid = r["id"]
    uri = r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{API_VERSAO}/{cid}"
    dados = open(arquivo, "rb").read()
    req = urllib.request.Request(uri, data=dados, method="POST", headers={"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(dados))})
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            print("  upload direto:", resp.read().decode()[:200])
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"upload direto: HTTP {e.code} {e.read().decode()[:300]}") from None
    espera(cid, 900)
    return cid


def publica(cid, teste):
    espera(cid, 900)
    if teste:
        print("  TESTE: container pronto, NÃO publicado:", cid)
        return None
    mid = None
    for t in range(3):
        try:
            mid = api("POST", f"{UID}/media_publish", creation_id=cid)["id"]
            break
        except RuntimeError as e:  # a Meta respondeu com erro: não publicou, dá para tentar de novo
            if t == 2:
                raise
            print(f"  publicação falhou ({e}); tentando de novo em 30 s")
            time.sleep(30)
    # já publicou: buscar o link é à parte, para uma falha aqui nunca publicar de novo
    try:
        link = api("GET", mid, fields="permalink").get("permalink", "")
    except (RuntimeError, OSError):
        link = ""
    print("  publicado:", link or mid)
    return link or mid


def main():
    p = argparse.ArgumentParser()
    p.add_argument("tipo", choices=["story", "post", "carrossel", "reel"])
    p.add_argument("arquivos", nargs="+")
    p.add_argument("--legenda")
    p.add_argument("--capa")
    p.add_argument("--teste", action="store_true")
    a = p.parse_args()
    legenda = open(a.legenda, encoding="utf-8-sig").read().strip() if a.legenda else ""
    if len(legenda) > 2200:
        sys.exit(f"ERRO: legenda com {len(legenda)} caracteres (o Instagram aceita até 2200)")
    try:
        if a.tipo == "story":
            url = link_publico(a.arquivos[0])
            video = url.lower().endswith((".mp4", ".mov"))
            cid = cria(media_type="STORIES", **({"video_url": url} if video else {"image_url": url}))
        elif a.tipo == "post":
            cid = cria(image_url=link_publico(a.arquivos[0]), caption=legenda)
        elif a.tipo == "carrossel":
            if not 2 <= len(a.arquivos) <= 10:
                sys.exit("ERRO: carrossel precisa de 2 a 10 imagens")
            filhos = []
            for arq in a.arquivos:
                c = cria(image_url=link_publico(arq), is_carousel_item="true")
                espera(c)
                filhos.append(c)
            cid = cria(media_type="CAROUSEL", children=",".join(filhos), caption=legenda)
        else:
            extra = {"cover_url": link_publico(a.capa)} if a.capa else {}
            cid = None
            if os.environ.get("IG_VIDEO", "url") == "url":
                try:
                    cid = api("POST", f"{UID}/media", media_type="REELS", video_url=link_publico(a.arquivos[0]), caption=legenda, share_to_feed="true", **extra)["id"]
                    espera(cid, 900)
                except RuntimeError as e:
                    print(f"  vídeo por link falhou ({e}); tentando o upload direto")
                    cid = None
            if cid is None:
                cid = reel_direto(a.arquivos[0], legenda, extra)
        publica(cid, a.teste)
    except Exception as e:  # noqa: BLE001
        print("ERRO:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
