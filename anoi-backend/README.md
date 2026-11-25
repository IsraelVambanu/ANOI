# ANOI Backend

Backend (API REST) do **ANOI – Angola Opportunity Intelligence**, o protótipo do Petro Emerging Minds 2026.
Reúne os dados públicos de queima de gás de Angola (Banco Mundial/GFMR e EOG), calcula indicadores, pontua e ordena
locais, resolve o ponto de equilíbrio e gera a ficha de oportunidade. A interface (Streamlit, Folium, o que a equipa
preferir) limita-se a consumir esta API.

> Ferramenta de **triagem**. Não é estudo de engenharia, avaliação de reservas, parecer jurídico nem recomendação de
> investimento. Os volumes são estimativas por satélite, não medições no activo. Tudo o que vem de pressupostos
> está rotulado **ILUSTRATIVO**.

## Arranque rápido

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q                                     # 49 testes
python -m anoi                                          # http://127.0.0.1:8000/api/v1/
```

```bash
curl "http://127.0.0.1:8000/api/v1/locations/lombo-east"
curl "http://127.0.0.1:8000/api/v1/prioritization?limite=5"
curl "http://127.0.0.1:8000/api/v1/breakeven/volume?investimento=100000000&preco=2"
curl "http://127.0.0.1:8000/api/v1/locations/lombo-east/report?formato=html&descarregar=true" -o ficha_lombo_east.html
curl "http://127.0.0.1:8000/api/v1/checks"              # confirma os números da proposta contra os ficheiros
```

Com Docker: `cp .env.example .env && docker compose up --build`.
Em produção: `gunicorn wsgi:app --workers 2 --bind 0.0.0.0:8000`.

Os dados tratados já vêm no projecto (`data/processed/`), por isso **não precisa dos Excel para correr a API**.

## Estrutura

```
anoi/
  config.py            configuração por variáveis de ambiente (ANOI_*)
  services.py          junta dados e regras (indicadores, pontuação, ficha, verificações)
  domain/              regras puras, sem framework: units, indicators, scoring, breakeven, geo, report
  data/repository.py   carrega e valida os CSV
  api/                 fábrica Flask, rotas, validação de parâmetros, erros JSON
scripts/build_dataset.py   ETL: Excel/CSV brutos -> data/processed/
data/processed/        angola_locais.csv, angola_pais.csv, MANIFEST.json (SHA-256 das entradas e saídas)
data/curated/          infraestruturas_blocos.csv, avaliacoes_equipa.json, fichas_texto.json, inventario_fontes.csv
tests/                 domínio, dados e API (unittest; corre também com pytest)
```

## Endpoints (`/api/v1`)

| Método | Rota | Para quê |
|---|---|---|
| GET | `/health`, `/ready` | liveness e readiness |
| GET | `/meta`, `/sources` | versões, parâmetros, licenças e inventário de fontes (Passo 1 do guia) |
| GET | `/checks` | confronta os números da proposta com os ficheiros (Passo 4) |
| GET | `/country` | série de Angola: queima, intensidade, produção, variações |
| GET | `/locations` | lista paginada (`limite`, `desvio`, `ordem`, `operador`, `tipo`, `q`, `min_mm3`) |
| GET | `/locations/{slug}` | detalhe e indicadores |
| GET | `/locations/{slug}/series` | série 2012–2025 com peso nacional |
| GET | `/locations/{slug}/context` | infraestruturas curadas, distâncias, lacunas |
| GET | `/locations/{slug}/score` | pontuação explicável (critérios, pesos, confiança) |
| GET | `/locations/{slug}/report` | ficha: `formato=json\|markdown\|html`, `descarregar=true` |
| GET | `/map/geojson?ano=2025` | pontos para o mapa no ano escolhido (2012–2025; Folium/Leaflet/QGIS) |
| GET, POST | `/prioritization` | ranking; o POST aceita `pesos`, `avaliacoes`, `normalizar`, `limite` |
| GET, POST | `/breakeven/volume` | volume de equilíbrio (MMscf/d) |
| GET, POST | `/breakeven/price` | preço de equilíbrio (US$/MMBtu) |
| GET, POST | `/breakeven/grid` | tabela investimento × preço da proposta |
| GET, POST | `/breakeven/curves` | dados do gráfico, com a linha do Henry Hub |

Respostas: `{"dados": ..., "meta": {fonte, unidade, versao_dados, ...}}`. Erros: `{"erro": {"codigo", "mensagem", "pedido_id", "detalhes"}}`
(400 parâmetro mal formado, 401 chave, 404, 413, 422 regra de domínio violada). Cada resposta traz `X-Request-ID`; os GET de dados têm `ETag` e `Cache-Control`.

Exemplo de POST (os pesos e as notas são ajustáveis, como os sliders da app):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/prioritization -H "Content-Type: application/json" -d '{
  "pesos": {"magnitude": 30, "infra": 25},
  "avaliacoes": {"cinguvu": {"notas": {"infra": 4}, "confianca": {"destino": 0.5}}},
  "limite": 5
}'
```

## Como os valores são calculados

- **Volume**: milhões de m³/ano do ficheiro por tocha do Banco Mundial, agregado por campo (`slug`). MMscf/d = milhões de m³ × 35,315 ÷ 365.
- **Persistência**: fração dos últimos 5 anos civis com queima > 0. O regime EOG (`persistent`, `intermittent`…) vem do ficheiro EOG, só para consulta.
- **Pontuação**: `bruta = Σ nota × peso ÷ 5`; `C` = média de seis campos de contexto (1, 0,5, 0); `ajustada = bruta × (0,5 + 0,5 × C)`.
  As notas de persistência e magnitude são automáticas; as de produção, infraestrutura e potencial económico ficam **neutras (2,5)** sem dados,
  e as da equipa (Lombo East, secção 6 da proposta) vêm de `data/curated/avaliacoes_equipa.json`. Cada nota indica a origem (`automática`, `equipa`, `pedido`, `neutra`).
- **Equilíbrio**: `I × (FRC + o) ÷ (P − c)` com r = 10 %, n = 15, o = 4 %, c = 0,30 US$/MMBtu e 1 020 BTU/scf (parâmetros configuráveis por pedido).
- **Ficha**: separa observação, contexto, hipótese, cenário e limitações; sai em JSON, Markdown ou HTML (o HTML imprime bem para PDF).

## Resultados verificados nos dados reais

`GET /checks` reproduz o Passo 4 do guia. Com os ficheiros que enviou:

| Número da proposta | Nos ficheiros | Estado |
|---|---|---|
| Lombo East 2025: 862 milhões de m³ (83,4 MMscf/d) | 862,0 (83,40) | confirmado |
| Peso na queima nacional: 6 % → 37 % | 6,4 % (2022) → 36,8 % (2025) | confirmado |
| Angola: queima +12 %, produção −9 %, 6,2 m³/bbl (+24 %) | +12,4 %, −9,2 %, 6,22 (+23,8 %) | confirmado |
| Pontuação de Lombo East: 68 bruta, 48 ajustada | 68,0 e 48,2 | reproduzido |
| Volume de equilíbrio (100 M US$, 2 US$/MMBtu): 27,1 MMscf/d; preço a 50 %: 1,40 | 27,09 e 1,40 | reproduzido |
| Tabela 4 × 5 da secção 5.2 | igual, célula a célula | reproduzido |

## Pontos a corrigir antes do pitch

1. **Os pesos da matriz somam 90, não 100** (20 + 25 + 10 + 20 + 15). A proposta diz «soma 100» e o guia diz «resultado de 0 a 100». O backend mantém os pesos tal como estão para dar 68 e 48; `normalizar=true` reescala-os (então Lombo East dá 75,6 e 53,5). Decidam qual versão apresentam e corrijam o texto.
2. **Cinguvu: o ficheiro dá +63 %, a proposta cita +60 %** (o aumento de 0,1 mil milhões de m³ confirma-se). Pelo guia, vale o valor do ficheiro.
3. **Lombo East atingiu o máximo em 2024** (40,5 % da queima nacional; 36,8 % em 2025). «De 6 % para 37 %» é verdade, mas o peso já recuou um pouco.
4. **O ficheiro do Banco Mundial traz o operador de Lombo East (Etu Energias)** e as coordenadas da tocha (−6,857; 12,393). A proposta dá ambos como «em falta». Se confirmarem o operador com a ANPG, o campo «bloco e operador» passa de 0 para 0,5 e a pontuação ajustada sobe de 48 para 51. Mantive 0 para coincidir com a proposta; muda-se em `data/curated/avaliacoes_equipa.json`.
5. **O EOG e o Banco Mundial não coincidem em volumes** (Angola 2025: 1,63 vs 2,34 mil milhões de m³ por diferenças de população e calibração). Por isso os volumes vêm só do Banco Mundial e o EOG só entrega a classe de persistência, como recomenda o guia.

## Dados, ETL e licenças

`scripts/build_dataset.py` lê o Excel por tocha (47 MB, ~20 s), o Excel por país e, opcionalmente, o CSV do EOG, e escreve `data/processed/`
com `MANIFEST.json` (SHA-256 das entradas e saídas). Para regenerar, ponha os ficheiros em `data/raw/` e corra `make data`.
Para outro país, use `--pais` e `--iso`.

O inventário de fontes está em `data/curated/inventario_fontes.csv` (e em `GET /sources`). Dados do EOG: **CC BY-NC 4.0**, uso não comercial com
atribuição; a licença anual do modelo de negócio exige permissão (eog@mines.edu). Confirmem também a licença dos ficheiros de 2026 do Banco Mundial e as condições da GEM.
Os registos do conjunto curado têm `estado` (`verificado`, `aproximado`, `por verificar`): só 4 registos, todos por verificar ou aproximados. Completar este ficheiro é o trabalho mais valioso que falta.

## Ligar a app Streamlit

```python
import requests, streamlit as st
API = "http://127.0.0.1:8000/api/v1"

@st.cache_data(ttl=300)
def api(path, **params):
    r = requests.get(f"{API}{path}", params=params, timeout=10)
    r.raise_for_status()
    return r.json()["dados"]

locais = api("/locations", limite=50)
serie = api("/locations/lombo-east/series")["pontos"]
ficha_html = requests.get(f"{API}/locations/lombo-east/report", params={"formato": "html"}, timeout=10).text
st.download_button("Descarregar ficha", ficha_html, "ficha_lombo_east.html", "text/html")
```

## Configuração e segurança

Variáveis em `.env.example`. `ANOI_API_KEY` activa autenticação por `X-API-Key` (comparação em tempo constante; `/health` e `/ready` ficam públicos).
`ANOI_CORS_ORIGINS` lista as origens permitidas (por omissão, nenhuma). Corpos limitados a 256 KB, parâmetros validados, HTML da ficha escapado,
erros internos nunca expõem detalhes (só o `pedido_id` para procurar nos logs). Processo não-root no Docker. Não há base de dados nem estado:
a API só lê ficheiros, por isso escala horizontalmente sem coordenação.

## Limitações

Sem base de dados nem autenticação de utilizadores (basta uma chave partilhada para o MVP). Os dados são um retrato anual; se actualizarem
os ficheiros, voltem a correr o ETL e os testes (`test_soma_dos_locais_igual_ao_total_do_pais` apanha quebras). O backend foi testado com
Python 3.12, Flask 3.1 e pandas 3.0; o `requirements.txt` aceita pandas 2.2+, mas essa combinação não foi corrida aqui.
