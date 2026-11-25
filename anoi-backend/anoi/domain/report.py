"""Ficha de oportunidade: composição das secções e renderização em Markdown e HTML.

Mantém a separação da proposta entre OBSERVAÇÃO, HIPÓTESE e CENÁRIO (cada uma com o seu título).
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Optional

NOTA_RIGOR = ("Esta ficha é um instrumento de triagem. Não constitui estudo de engenharia, avaliação de reservas, "
              "auditoria de emissões, estudo de viabilidade bancável, parecer jurídico ou recomendação de investimento. "
              "Estimativas por satélite não são medições no activo.")

TIPO_ROTULO = {"observacao": "OBSERVAÇÃO", "contexto": "CONTEXTO", "hipotese": "HIPÓTESE A VALIDAR",
               "cenario": "CENÁRIO ILUSTRATIVO", "limitacao": "LIMITAÇÃO"}


def pt_num(valor: Optional[float], casas: int = 1) -> str:
    """Formato português: espaço como separador de milhares e vírgula decimal."""
    if valor is None:
        return "n/d"
    s = f"{valor:,.{casas}f}"
    return s.replace(",", "\u00a0").replace(".", ",")


def pt_pct(frac: Optional[float], casas: int = 1, sinal: bool = False) -> str:
    if frac is None:
        return "n/d"
    s = pt_num(frac * 100, casas)
    if sinal and frac > 0:
        s = "+" + s
    return f"{s}\u00a0%"


def build(local: dict, ind: dict, score: dict, contexto: dict, cenario: dict, textos: dict,
          fontes: list[str], versao_dados: str) -> dict:
    ano = ind["ano"]
    evid = [
        f"Volume estimado em {ano}: {pt_num(ind['volume_mm3'], 0)} milhões de m³ (cerca de "
        f"{pt_num(ind['volume_mmscfd'], 1)} MMscf/d).",
        f"Peso na queima de Angola: {pt_pct(ind['participacao_nacional'])} em {ano}"
        + (f" ({pt_pct(ind['participacao_nacional_inicio'])} em {ind['ano_inicio']})." if ind.get("participacao_nacional_inicio") is not None else "."),
        f"Variação {ano} vs {ano - 1}: {pt_pct(ind['variacao_anual'], 1, True)}; variação {ind['ano_inicio']}–{ano}: "
        f"{pt_pct(ind['tendencia_3a'], 0, True) if ind['tendencia_3a'] is not None else 'n/d (base nula)'}.",
        f"Persistência: queima em {int(round(ind['persistencia_5a'] * 5))} dos últimos 5 anos."
        + (f" Regime EOG: {local['regime_eog']}" + (f" ({local['meses_detectados']} de {local['meses_observaveis']} meses observáveis com detecção)." if local.get('meses_detectados') is not None and local.get('meses_observaveis') else ".") if local.get("regime_eog") else ""),
        f"Operador no ficheiro GFMR: {local['operador']}; {local['localizacao'].lower()}; "
        f"coordenadas da tocha dominante: {pt_num(local['lat'], 4)}, {pt_num(local['lon'], 4)}.",
    ]
    ctx = []
    for i in contexto["infraestruturas"]:
        dist = (f", a cerca de {pt_num(i['distancia_linha_recta_km'], 0)} km em linha recta"
                if i.get("distancia_linha_recta_km") is not None else "")
        cap = f", capacidade {i['capacidade']}" if i.get("capacidade") else ""
        ctx.append(f"{i['nome']} ({i['tipo']}{cap}{dist}) [estado: {i['estado']}; fonte: {i['fonte']}].")
    ctx.append("Proximidade não prova capacidade, acesso nem viabilidade de ligação.")

    cen = []
    if cenario.get("volume"):
        v = cenario["volume"]
        cen.append(f"Com {pt_num(v['investimento_usd'] / 1e6, 0)} milhões US$ de investimento e "
                   f"{pt_num(v['preco_usd_mmbtu'], 2)} US$/MMBtu de preço líquido: "
                   + (f"o projecto só se paga se vender cerca de {pt_num(v['volume_equilibrio_mmscfd'], 1)} MMscf/d"
                      + (f" ({pt_pct(v['fracao_do_queimado'], 0)} do volume queimado)." if v.get("fracao_do_queimado") is not None else ".")
                      if v["volume_equilibrio_mmscfd"] is not None else v["mensagem"]))
    if cenario.get("preco"):
        p = cenario["preco"]
        cen.append(f"Com {pt_pct(p['fracao_aproveitada'], 0)} do volume aproveitado, o preço de equilíbrio seria de "
                   f"{pt_num(p['preco_equilibrio_usd_mmbtu'], 2)} US$/MMBtu.")
    p = cenario.get("parametros", {})
    cen.append(f"Pressupostos: r = {pt_pct(p.get('r'), 0)}, n = {p.get('n')} anos, opex fixo = {pt_pct(p.get('o'), 0)} do "
               f"investimento, custo variável = {pt_num(p.get('c'), 2)} US$/MMBtu; sem impostos, royalties, tarifas de acesso nem declínio de produção.")

    lim = ["Os dados públicos servem para triar (onde, quanto, perto de quê), não para avaliar a viabilidade.",
           "Valores de edições anteriores dos dados do Banco Mundial não são directamente comparáveis (metodologia revista em 2026)."]
    lim += textos.get("dados_em_falta", [])
    lim += [f"{i['nome']}: {l}" for i in contexto["infraestruturas"] for l in i.get("lacunas", [])]

    secoes = [
        {"id": "evidencia", "tipo": "observacao", "titulo": "Evidência observada", "itens": evid},
        {"id": "contexto", "tipo": "contexto", "titulo": "Contexto de infraestruturas", "itens": ctx},
        {"id": "hipoteses", "tipo": "hipotese", "titulo": "Hipóteses a validar", "itens": textos.get("hipoteses", [])},
        {"id": "cenario", "tipo": "cenario", "titulo": "Cenário ilustrativo (ILUSTRATIVO)", "itens": cen},
        {"id": "limitacoes", "tipo": "limitacao", "titulo": "Limitações e dados em falta", "itens": lim},
    ]
    return {
        "titulo": f"Ficha de oportunidade: {local['nome']}",
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versao_dados": versao_dados,
        "local": local,
        "seccoes": secoes,
        "pontuacao": score,
        "fontes": fontes,
        "nota_rigor": NOTA_RIGOR,
    }


def to_markdown(f: dict) -> str:
    s = f["pontuacao"]
    out = [f"# {f['titulo']}", "",
           f"_Gerada em {f['gerado_em']} · versão dos dados {f['versao_dados']} · ANOI (triagem; não é recomendação de investimento)_", ""]
    for sec in f["seccoes"]:
        out += [f"## {sec['titulo']}", f"*{TIPO_ROTULO[sec['tipo']]}*", ""]
        out += [f"- {i}" for i in sec["itens"]] + [""]
    out += ["## Pontuação de priorização", "",
            f"**Bruta:** {pt_num(s['bruta'])} (máximo possível {pt_num(s['maximo_possivel'], 0)}) · "
            f"**Confiança C:** {pt_num(s['confianca'], 2)} · **Ajustada:** {pt_num(s['ajustada'])}", "",
            "| Critério | Nota (0-5) | Peso | Contributo | Origem |", "|---|---:|---:|---:|---|"]
    out += [f"| {c['rotulo']} | {pt_num(c['nota'], 1)} | {pt_num(c['peso'], 0)} | {pt_num(c['contributo'])} | {c['origem']} |"
            for c in s["criterios"]]
    out += ["", "| Campo de confiança | Valor | Origem |", "|---|---:|---|"]
    out += [f"| {c['rotulo']} | {pt_num(c['valor'], 1)} | {c['origem']} |" for c in s["campos_confianca"]]
    out += ["", s["aviso"], "", "## Fontes", ""] + [f"- {x}" for x in f["fontes"]] + ["", "---", f"_{f['nota_rigor']}_", ""]
    return "\n".join(out)


_CSS = """body{font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1b2430}
h1{font-size:1.6rem;margin-bottom:.2rem}h2{font-size:1.1rem;margin-top:1.8rem;border-bottom:2px solid #1f3a5f;padding-bottom:.2rem}
.meta{color:#566;font-size:.85rem}.tag{display:inline-block;font-size:.7rem;font-weight:700;letter-spacing:.04em;padding:.1rem .5rem;border-radius:4px;background:#e8eef6;color:#1f3a5f}
.tag.cenario{background:#fff1d6;color:#7a4b00}.tag.hipotese{background:#efe6fa;color:#4b2a7a}.tag.limitacao{background:#fde8e8;color:#7a1f1f}
table{border-collapse:collapse;width:100%;margin:.6rem 0}th,td{border:1px solid #d5dbe3;padding:.35rem .6rem;text-align:left}
th{background:#1f3a5f;color:#fff}td.n{text-align:right;font-variant-numeric:tabular-nums}.score{font-size:1.05rem}
footer{margin-top:2rem;font-size:.8rem;color:#566;border-top:1px solid #d5dbe3;padding-top:.6rem}
@media print{body{margin:0}}"""


def to_html(f: dict) -> str:
    e = escape
    s = f["pontuacao"]
    p = [f"<!doctype html><html lang='pt'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>{e(f['titulo'])}</title><style>{_CSS}</style></head><body>",
         f"<h1>{e(f['titulo'])}</h1><p class='meta'>Gerada em {e(f['gerado_em'])} · versão dos dados {e(f['versao_dados'])} · "
         f"ANOI (triagem; não é recomendação de investimento)</p>"]
    for sec in f["seccoes"]:
        p.append(f"<h2>{e(sec['titulo'])} <span class='tag {e(sec['tipo'])}'>{e(TIPO_ROTULO[sec['tipo']])}</span></h2><ul>")
        p += [f"<li>{e(i)}</li>" for i in sec["itens"]]
        p.append("</ul>")
    p.append("<h2>Pontuação de priorização</h2>")
    p.append(f"<p class='score'><b>Bruta:</b> {pt_num(s['bruta'])} (máx. {pt_num(s['maximo_possivel'], 0)}) · "
             f"<b>Confiança C:</b> {pt_num(s['confianca'], 2)} · <b>Ajustada:</b> {pt_num(s['ajustada'])}</p>")
    p.append("<table><tr><th>Critério</th><th>Nota (0-5)</th><th>Peso</th><th>Contributo</th><th>Origem</th></tr>")
    p += [f"<tr><td>{e(c['rotulo'])}</td><td class='n'>{pt_num(c['nota'], 1)}</td><td class='n'>{pt_num(c['peso'], 0)}</td>"
          f"<td class='n'>{pt_num(c['contributo'])}</td><td>{e(c['origem'])}</td></tr>" for c in s["criterios"]]
    p.append("</table><table><tr><th>Campo de confiança</th><th>Valor</th><th>Origem</th></tr>")
    p += [f"<tr><td>{e(c['rotulo'])}</td><td class='n'>{pt_num(c['valor'], 1)}</td><td>{e(c['origem'])}</td></tr>"
          for c in s["campos_confianca"]]
    p.append(f"</table><p class='meta'>{e(s['aviso'])}</p><h2>Fontes</h2><ul>")
    p += [f"<li>{e(x)}</li>" for x in f["fontes"]]
    p.append(f"</ul><footer>{e(f['nota_rigor'])}</footer></body></html>")
    return "".join(p)
