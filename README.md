# Publicador de Instagram

Fila de publicação + app de agenda para aprovar pelo celular + publicação automática pela API oficial da Meta, tudo rodando de graça no GitHub (Actions e Pages).

- **App:** `https://<usuario>.github.io/<repositorio>/`
- **Fila:** `fila.csv` (`quando,tipo,arquivos,legenda,status,resultado`)
- **Mídia:** `midia/<segunda-feira da semana>/` (só JPG e MP4, mais as legendas `.txt` e o `plano.csv`)
- **Pôr a semana na fila:** `python nova_semana.py AAAA-MM-DD` (confere) e `--gravar` (acrescenta como rascunho)
- **Nada sai sem aprovação no app.** Status: `rascunho` → (Aprovar) → `pendente` → `publicado`.

| Arquivo | Função |
|---|---|
| `index.html` | o app (agenda, aprovação, métricas, relatório) |
| `publicador.py` / `instagram.py` | publica o que venceu e está aprovado |
| `aprovacao.py` | aplica no `fila.csv` o que foi decidido no app |
| `metricas.py` / `relatorio.py` | números do Instagram a cada 3 h; relatório de segunda |
| `nova_semana.py` | confere e põe a semana na fila |
| `.github/workflows/` | `publicar`, `aprovar`, `vigia` e `teste` |

Segredos (Settings › Secrets and variables › Actions): `IG_TOKEN` e `IG_USER_ID`. Nunca grave token em arquivo.
Este repositório é público: não ponha nada sensível aqui.
