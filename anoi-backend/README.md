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
python -m pytest -q                                     # 100 testes (sem pytest: python -m unittest discover -s tests -t .)
python -m anoi                                          # http://127.0.0.1:8000/api/v1/
```

```bash
curl "http://127.0.0.1:8000/api/v1/locations/lombo-east"
curl "http://127.0.0.1:8000/api/v1/prioritization?limite=5"
curl "http://127.0.0.1:8000/api/v1/breakeven/volume?investimento=100000000&preco=2"
curl "http://127.0.0.1:8000/api/v1/locations/lombo-east/report?formato=html&descarregar=true" -o ficha_lombo_east.html
curl "http://127.0.0.1:8000/api/v1/checks"              # confirma os números da proposta contra os ficheiros
curl "http://127.0.0.1:8000/api/v1/map/geojson?ano=2022"   # focos de um ano (mapa 3D)
curl "http://127.0.0.1:8000/api/v1/map/meta"            # anos, fontes, unidades e avisos de cada camada do mapa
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
  data/geo.py          carrega e valida os limites provinciais (GeoJSON), camada opcional
  api/                 fábrica Flask, rotas, validação de parâmetros, erros JSON
scripts/build_dataset.py   ETL: Excel/CSV brutos -> data/processed/
scripts/fetch_provinces.py instala os limites provinciais em data/geo/ (fonte e licença registadas)
data/processed/        angola_locais.csv, angola_pais.csv, MANIFEST.json (SHA-256 das entradas e saídas)
data/curated/          infraestruturas_blocos.csv, avaliacoes_equipa.json, fichas_texto.json, inventario_fontes.csv
data/geo/              angola_provincias.geojson + .meta.json (não vêm no projecto: ver «Limites provinciais»)
tests/                 domínio, dados, API e mapa (unittest; corre também com pytest)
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
| GET | `/map/geojson` | focos com queima num ano (`ano`, `min_mm3`), em GeoJSON: globo 3D, Folium, Leaflet, QGIS |
| GET | `/map/provinces` | limites provinciais de Angola em GeoJSON (precisa de `make provinces`; ver abaixo) |
| GET | `/map/meta` | anos disponíveis, fonte, unidades, precisão geográfica e avisos de cada camada do mapa |
| GET, POST | `/prioritization` | ranking; o POST aceita `pesos`, `avaliacoes`, `normalizar`, `limite` |
| GET, POST | `/breakeven/volume` | volume de equilíbrio (MMscf/d) |
| GET, POST | `/breakeven/price` | preço de equilíbrio (US$/MMBtu) |
| GET, POST | `/breakeven/grid` | tabela investimento × preço da proposta |
| GET, POST | `/breakeven/curves` | dados do gráfico, com a linha do Henry Hub |

Respostas: `{"dados": ..., "meta": {fonte, unidade, versao_dados, ...}}`. Erros: `{"erro": {"codigo", "mensagem", "pedido_id", "detalhes"}}`
(400 parâmetro mal formado, 401 chave, 404, 413, 422 regra de domínio violada, incluindo `ano_indisponivel`, 503 dados ou camada indisponíveis). Cada resposta traz `X-Request-ID`; os GET de dados têm `ETag` e `Cache-Control`.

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
Limites provinciais (`make provinces`): licença e atribuição do geoBoundaries lidas da API no momento da instalação e guardadas em
`data/geo/angola_provincias.meta.json`. **Confirmem aí a licença antes de publicar** e citem a atribuição registada.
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

## Mapa 3D: dados para o front

O backend só fornece dados; globo, rotação, zoom, selecção e pulsação são do front. Fluxo sugerido: `GET /map/meta` (anos,
legendas, estado das camadas) → `GET /map/provinces` (contexto, uma vez) → `GET /map/geojson?ano=…` (focos, por ano do selector).
Todas as respostas usam o envelope `{"dados", "meta"}`, têm `ETag` e `Cache-Control`, e respeitam `X-API-Key` e CORS como as restantes.

### Focos: `GET /map/geojson`

| Parâmetro | Descrição |
|---|---|
| `ano` | ano a mostrar; por omissão o mais recente. Validado contra os anos que existem nos dados por tocha (hoje 2012–2025) |
| `min_mm3` | volume mínimo (milhões de m³/ano), como antes |

Só entram locais com queima (> 0) no ano pedido, do maior para o menor. **Não há dados de 2026**: `ano=2026` devolve erro.

```bash
curl "http://127.0.0.1:8000/api/v1/map/geojson?ano=2025"
```

```json
{"dados": {"type": "FeatureCollection", "features": [
  {"type": "Feature", "geometry": {"type": "Point", "coordinates": [11.665081, -5.396985]},
   "properties": {
     "slug": "nemba", "nome": "Nemba", "lat": -5.396985, "lon": 11.665081, "ano": 2025,
     "volume_mm3": 19.156, "volume_mmscfd": 1.853, "participacao_nacional": 0.0082, "variacao_anual": 0.5501,
     "operador": "Chevron", "tipo": "OIL", "localizacao": "OFFSHORE", "regime_eog": "persistent",
     "n_tochas": 3, "precisao_geografica": "centroide_multi_tocha", "dispersao_max_km": 5.46,
     "origem_coordenadas": "Derivada: centroide das coordenadas GFMR de 3 tochas, ponderado pelo volume de 2025; não corresponde a nenhuma instalação em concreto",
     "tochas": [{"flare_id": "m_30", "lat": -5.417042, "lon": 11.664763, "volume_mm3": 11.285},
                {"flare_id": "s_2013", "lat": -5.368309, "lon": 11.662651, "volume_mm3": 4.399},
                {"flare_id": "s_2060", "lat": -5.368123, "lon": 11.669193, "volume_mm3": 3.472}]}}]},
 "meta": {"versao_dados": "1f8081cd613e9e01", "fonte": "Banco Mundial (GFMR) / …", "unidade": "milhões de m³ por ano",
          "ano": 2025, "ano_mais_recente": 2025, "anos_disponiveis": [2012, 2013, "…", 2025], "min_mm3": 0.0, "n": 45,
          "unidades": {"…": "…"}, "precisao_geografica": {"tipos": {"…": "…"}, "limitacoes": ["…"]}, "avisos": ["…"]}}
```
(exemplo abreviado; `meta` traz também `aviso`, `licenca` e `fonte_participacao_nacional`.)

Notas sobre os campos:

- `volume_mmscfd` = milhões de m³ × 35,315 ÷ 365. `participacao_nacional` e `variacao_anual` são fracções (0,0082 = 0,82 %) calculadas para o `ano`
  pedido; `variacao_anual` é `null` no primeiro ano da série ou quando o ano anterior foi zero.
- `operador`, `tipo` e `localizacao` vêm do ficheiro GFMR e não variam com o ano. `regime_eog` só existe para o ano mais recente
  (`null` nos outros).
- As propriedades que já existiam mantêm-se; foram acrescentados `lat`, `lon`, `n_tochas`, `precisao_geografica`, `dispersao_max_km`,
  `origem_coordenadas` e `tochas`.

**Precisão geográfica.** Nenhuma coordenada é a posição levantada de uma instalação: são posições de detecção de tochas por satélite
(ficheiro por tocha do Banco Mundial; não mudam ao longo dos anos) ou pontos derivados delas.

| `precisao_geografica` | Significado |
|---|---|
| `tocha_unica` | o local tem uma só tocha; o ponto é a coordenada de detecção dessa tocha |
| `centroide_multi_tocha` | o local agrega várias tochas; o ponto é um **centroide derivado**, ponderado pelo volume do ano mais recente e **fixo entre anos** (não salta ao mudar o selector), que não corresponde a nenhuma instalação. `tochas` traz as coordenadas reais e `dispersao_max_km` a distância entre as mais afastadas (até ~9,6 km em Castanha). 19 dos 48 locais estão neste caso |

O ficheiro não indica a precisão posicional; trate-a como da ordem da resolução do sensor (centenas de metros) até confirmar na
metodologia (fonte F07). Em plataformas offshore o ponto fica no mar. Para desenhar cada tocha no globo, use `properties.tochas`.

**Ano indisponível** (422; um ano mal formado dá 400, como os outros parâmetros):

```bash
curl -i "http://127.0.0.1:8000/api/v1/map/geojson?ano=2026"
```
```json
{"erro": {"codigo": "ano_indisponivel", "pedido_id": "c42c5f7241ff4849",
          "mensagem": "Ano 2026 indisponível: os dados de focos cobrem 2012–2025. Omita 'ano' para obter 2025.",
          "detalhes": {"parametro": "ano", "valor": 2026, "anos_disponiveis": [2012, "…", 2025], "ano_mais_recente": 2025}}}
```

### Metadados das camadas: `GET /map/meta`

Devolve, para `camadas.focos` e `camadas.provincias`: rota, geometria, fonte, licença, unidades, avisos e, nos focos, `anos`,
`ano_mais_recente`, `ano_padrao` e `focos_por_ano` (`[{"ano": 2012, "n_focos": 41}, …]`, útil para o selector de anos). Os anos vêm
sempre da base, por isso um 2026 só aparece quando houver dados de 2026. `GET /meta` continua igual (`anos`, `ano_mais_recente`).
A camada provincial traz `disponivel`, `estado` (`disponivel`, `nao_instalado` ou `invalido`) e, quando indisponível, o `motivo`.

### Limites provinciais: `GET /map/provinces`

FeatureCollection de `Polygon`/`MultiPolygon` (WGS 84, `[lon, lat]`). Cada feature tem `id` (também em `feature.id`), `nome` e, quando a
fonte os traz, `iso_3166_2` e `id_fonte`. O `meta` regista fonte, URL, licença, atribuição, ano de referência, data de acesso,
`oficial` (verdadeiro/falso), `simplificado`, `n`, `versao_limites` (hash dos ficheiros) e `avisos`. Os focos **não** são atribuídos a
províncias: esta camada é só contexto visual (os focos offshore não caem em nenhum polígono). Não toca em `/map/geojson` nem em `versao_dados`.

**Os limites não vêm no projecto** e a rota responde `503 limites_indisponiveis` até serem instalados. Numa máquina com rede:

```bash
make provinces        # = python scripts/fetch_provinces.py
```

O script descarrega a versão simplificada do **geoBoundaries (gbOpen, AGO, ADM1)**, lê a licença da resposta da API (e recusa continuar
sem ela), normaliza `id`/`nome`, arredonda as coordenadas a 5 casas decimais, valida o resultado com o mesmo código que a API usa ao arrancar
e escreve `data/geo/angola_provincias.geojson` e `angola_provincias.meta.json`. Estes limites **não são oficiais**: são uma compilação para
visualização, sem valor legal ou administrativo, e não servem para licenciamento, blocos ou direitos. Se tiver uma fonte oficial descarregada
à mão:

```bash
python scripts/fetch_provinces.py --de-ficheiro limites.geojson --fonte "…" --url https://… --licenca "…" --oficial \
    --campo-nome NOME --campo-id COD --ano-referencia 2024
```

Antes de apresentar os limites como actuais, compare o `ano_referencia` com a divisão administrativa em vigor: a reorganização de 2024
terá passado Angola de 18 para 21 províncias (a confirmar), e uma fonte anterior mostra a divisão antiga. Com a camada em falta ou inválida,
o resto da API funciona normalmente (um ficheiro inválido fica nos logs e `/map/meta` mostra `estado: "invalido"`). No Docker, `data/geo`
é copiado para a imagem: corra `make provinces` antes de construir.

## Configuração e segurança

Variáveis em `.env.example`. `ANOI_API_KEY` activa autenticação por `X-API-Key` (comparação em tempo constante; `/health` e `/ready` ficam públicos).
`ANOI_CORS_ORIGINS` lista as origens permitidas (por omissão, nenhuma). Corpos limitados a 256 KB, parâmetros validados, HTML da ficha escapado,
erros internos nunca expõem detalhes (só o `pedido_id` para procurar nos logs). Processo não-root no Docker. Não há base de dados nem estado:
a API só lê ficheiros, por isso escala horizontalmente sem coordenação.

## Limitações

Mapa: as coordenadas dos focos são posições de detecção por satélite (ou centroides delas, nos 19 locais com várias tochas), sem
precisão posicional indicada pela fonte; não há dados de 2026; os limites provinciais não vêm instalados, não são oficiais e podem não
reflectir a divisão administrativa actual; os focos não são atribuídos a províncias. Só `/map/geojson` aceita `ano`: as outras rotas
(`/locations`, `/prioritization`, ficha) continuam a usar o ano mais recente.

Sem base de dados nem autenticação de utilizadores (basta uma chave partilhada para o MVP). Os dados são um retrato anual; se actualizarem
os ficheiros, voltem a correr o ETL e os testes (`test_soma_dos_locais_igual_ao_total_do_pais` apanha quebras). O backend foi testado com
Python 3.12, Flask 3.1 e pandas 3.0; o `requirements.txt` aceita pandas 2.2+, mas essa combinação não foi corrida aqui.
