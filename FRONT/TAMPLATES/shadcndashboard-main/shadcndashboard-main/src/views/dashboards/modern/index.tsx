
import { Fragment, lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { ArrowRight, BarChart3, Download, Flame, Gauge, Layers3, MapPin, SlidersHorizontal, TriangleAlert, Waypoints, Search } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
const MapExplorer = lazy(() => import("./map-explorer"));
import "./anoi.css";
import { useAnoi } from "./use-anoi";
import { anoiGet, anoiPost } from "@/api/anoi";
import { LocationDetailPage, LocationsPage } from "./location-explorer";

const navGroups = [
  { title: "EXPLORAR", items: [["Visão geral", "Indicadores principais", "/", Gauge], ["Mapa de queima", "Localizar focos", "/mapa", MapPin], ["Locais", "Pesquisar e consultar activos", "/locais", Layers3], ["Evolução", "Comparar anos", "/series", BarChart3]] },
  { title: "AVALIAR", items: [["Prioridade", "Ordenar oportunidades", "/prioridade", SlidersHorizontal], ["Equilíbrio", "Custos e receitas", "/equilibrio", Waypoints]] },
] as const;
const referenceItems = [["Contexto", "Fontes e lacunas", "/contexto", Layers3], ["Ficha", "Relatório da oportunidade", "/ficha", Download]] as const;
const nav = [...navGroups.flatMap(group => group.items.map(([label, , url, Icon]) => [label, url, Icon] as const)), ...referenceItems.map(([label, , url, Icon]) => [label, url, Icon] as const)];
const labels = ["Persistência da queima", "Magnitude e tendência", "Contexto de produção", "Infraestruturas", "Potencial económico"];
const keys = ["persistencia", "magnitude", "producao", "infra", "economico"];
const initial = [20, 25, 10, 20, 15];

function Top({ overline, title, text }: { overline: string; title: string; text: string }) {
  return <div className="anoi-head"><div><small>{overline}</small><h1>{title}</h1><p>{text}</p></div><Badge variant="outline" className="anoi-badge">DADOS DA API</Badge></div>;
}
function HowToGuide({title,steps,interpretation,limit}:{title:string;steps:string[];interpretation:string;limit:string}) {
 return <details className="anoi-howto"><summary><span className="anoi-howto-mark">?</span><span className="anoi-howto-label"><small>GUIA</small><b>{title}</b></span><span className="anoi-howto-action">Como usar? <ArrowRight size={15}/></span></summary><div className="anoi-howto-content"><div className="anoi-howto-steps">{steps.map((step,index)=><div key={step}><small>PASSO {String(index+1).padStart(2,"0")}</small><p>{step}</p></div>)}</div><div className="anoi-howto-notes"><p><b>Como interpretar</b>{interpretation}</p><p><b>Limite do resultado</b>{limit}</p></div></div></details>;
}
function Notice({ children }: { children: ReactNode }) {
  return <div className="anoi-notice"><TriangleAlert size={16} />{children}</div>;
}
function Sparkline({ data, meta, name="Lombo East" }: { data?: any[]; meta?: string; name?:string }) {
  const serie = (data || []).map((p:any)=>({ano:String(p.ano),quota:Number(p.participacao_nacional || 0)})); const first=serie[0]?.ano,last=serie[serie.length-1]?.ano;
  return <Card className="anoi-card anoi-chart"><CardHeader><div><small>EVIDÊNCIA OBSERVADA · API ANOI</small><CardTitle>Peso na queima nacional</CardTitle><p>{name} · série disponível {first || "—"} → {last || "—"}</p></div></CardHeader><CardContent>{serie.length?<ResponsiveContainer width="100%" height={230}><AreaChart data={serie} margin={{ top: 10, right: 8, left: -20, bottom: 0 }}><defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--accent)" stopOpacity=".25"/><stop offset="100%" stopColor="var(--accent)" stopOpacity="0"/></linearGradient></defs><CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 5"/><XAxis dataKey="ano" tick={{ fill:"var(--muted)",fontSize:11 }} axisLine={false} tickLine={false}/><YAxis tickFormatter={(v)=>v+"%"} tick={{fill:"var(--muted)",fontSize:10}} axisLine={false} tickLine={false}/><Tooltip contentStyle={{background:"var(--surface)",border:"1px solid var(--line-2)",borderRadius:9}} formatter={(v)=>[`${Number(v).toFixed(2)}%`,"Quota nacional"]}/><Area dataKey="quota" type="monotone" stroke="var(--accent)" strokeWidth={3} fill="url(#fill)" activeDot={{r:6}}/></AreaChart></ResponsiveContainer>:<Notice>Sem resposta da série. {meta || "Verifique a ligação à API."}</Notice>}<div className="anoi-chart-note"><i/> {meta || "Estimativas por satélite (VIIRS), não medições no activo."}</div></CardContent></Card>;
}
function MapArt() {
  const {data:geo}=useAnoi<any>("/map/geojson");
  const {data:provinceLayer}=useAnoi<any>("/map/provinces");
  const provinces=provinceLayer?.features||[];
  const positions:[number,number][]=provinces.flatMap((feature:any)=>{
    const pairs:[number,number][]=[];
    const walk=(value:any)=>{if(!Array.isArray(value))return;if(typeof value[0]==="number"&&typeof value[1]==="number")pairs.push([value[0],value[1]]);else value.forEach(walk)};
    walk(feature.geometry?.coordinates);return pairs;
  }) as [number,number][];
  const bounds=positions.length?positions.reduce((b,[lon,lat])=>({minLon:Math.min(b.minLon,lon),maxLon:Math.max(b.maxLon,lon),minLat:Math.min(b.minLat,lat),maxLat:Math.max(b.maxLat,lat)}),{minLon:Infinity,maxLon:-Infinity,minLat:Infinity,maxLat:-Infinity}):null;
  const width=300,height=380,pad=18;
  const scale=bounds?Math.min((width-pad*2)/(bounds.maxLon-bounds.minLon),(height-pad*2)/(bounds.maxLat-bounds.minLat)):1;
  const project=(lon:number,lat:number)=>{if(!bounds)return[width/2,height/2];const mapWidth=(bounds.maxLon-bounds.minLon)*scale,mapHeight=(bounds.maxLat-bounds.minLat)*scale;return[(width-mapWidth)/2+(lon-bounds.minLon)*scale,(height-mapHeight)/2+(bounds.maxLat-lat)*scale]};
  const pathFor=(ring:[number,number][])=>ring.map(([lon,lat],i)=>{const[x,y]=project(lon,lat);return`${i?"L":"M"}${x.toFixed(1)} ${y.toFixed(1)}`}).join(" ")+"Z";
  const focus=geo?.features?.[0];
  let marker:[number,number]|null=null;
  if(focus?.geometry?.coordinates){const [lon,lat]=focus.geometry.coordinates;marker=project(lon,lat) as [number,number]}
  return <div className="anoi-map"><svg viewBox={`0 0 ${width} ${height}`} className="angola" aria-label={`Limites provinciais de Angola carregados pela API · ${provinces.length} províncias`}>
    {provinces.map((feature:any,i:number)=>{const polygons=feature.geometry.type==="Polygon"?[feature.geometry.coordinates]:feature.geometry.coordinates;return <g key={feature.id||i} aria-label={feature.properties?.nome}>{polygons.flatMap((polygon:any,j:number)=>polygon.map((ring:[number,number][],k:number)=><path key={`${j}-${k}`} d={pathFor(ring)} fill={i%2?"var(--geo-b)":"var(--geo-a)"} stroke="var(--geo-line)" strokeWidth="1.15"/>))}</g>})}
    {marker&&<g className="map-api-focus"><circle cx={marker[0]} cy={marker[1]} r="8"/><circle cx={marker[0]} cy={marker[1]} r="3.2"/><title>{focus.properties.nome} · {Number(focus.properties.volume_mm3).toLocaleString("pt-PT")} Mm³</title></g>}
  </svg>
  {!provinces.length&&<div className="map-unavailable">Limites provinciais indisponíveis na API</div>}
  <div className="map-caption">API · {provinces.length?`${provinces.length} limites provinciais`:"limites indisponíveis"}</div></div>;
}
function MapCard({ large = false }: { large?: boolean }) {
  return <Card className={`anoi-card${large ? " anoi-map-large" : ""}`}><CardHeader><div><small>MAPA DE ANGOLA · API</small><CardTitle>Locais em análise</CardTitle><p>Limites provinciais e foco mais relevante.</p></div><MapPin size={17}/></CardHeader><CardContent><MapArt/></CardContent></Card>;
}
function Overview() {
  const {data:loc}=useAnoi<any>("/locations/lombo-east"); const {data:series}=useAnoi<any>("/locations/lombo-east/series"); const {data:score}=useAnoi<any>("/locations/lombo-east/score"); const {data:checks}=useAnoi<any[]>("/checks"); const {data:country}=useAnoi<any>("/country"); const {data:sources}=useAnoi<any[]>("/sources"); const i=loc?.indicadores; const quota=i?.participacao_nacional; const gaps=(checks||[]).filter(x=>x.estado!=="confirmado").length; const c=country?.serie?.[country.serie.length-1];
  return <><section className="anoi-hero"><div><small>ANOI · TRIAGEM DE GÁS ASSOCIADO · DADOS {i?.ano || "…"}</small><h1>Que locais investigar primeiro?<br/><em>Com que confiança e com que dados em falta?</em></h1><p>O ANOI cruza os dados públicos de queima com contexto operacional, priorização e cenários económicos, mantendo evidência e hipóteses visivelmente separadas.</p><div className="anoi-hero-actions"><Link to="/mapa" className="anoi-cta anoi-cta-link">Ver focos em Angola <ArrowRight size={16}/></Link><Link to="/ficha" className="anoi-hero-secondary">Abrir ficha e validações <ArrowRight size={15}/></Link></div></div><div className="hero-orbit"><div/><div/><div/><Flame size={30}/><span>FOCOS · CONTEXTO · DECISÃO</span></div></section><div className="anoi-metrics"><Card className="anoi-card metric"><CardContent><Flame/><small>LOMBO EAST · VOLUME ESTIMADO</small><b>{i?Number(i.volume_mm3).toLocaleString("pt-PT"):"—"}</b><span>milhões m³ · {i?.ano || "API indisponível"}</span></CardContent></Card><Card className="anoi-card metric"><CardContent><BarChart3/><small>QUOTA NACIONAL</small><b>{quota!=null?`${(quota*100).toFixed(1)}%`:"—"}</b><span>dados GFMR/EOG</span></CardContent></Card><Card className="anoi-card metric"><CardContent><Gauge/><small>PRIORIDADE AJUSTADA</small><b>{score?.ajustada_0_100!=null?Math.round(score.ajustada_0_100):"—"}<span>/100</span></b><span>{score?.aviso || "Pontuação calculada pela API"}</span></CardContent></Card><Card className="anoi-card metric"><CardContent><Layers3/><small>VERIFICAÇÕES A REVER</small><b>{checks?String(gaps).padStart(2,"0"):"—"}</b><span>confronto com proposta</span></CardContent></Card></div><div className="anoi-grid"><Sparkline data={series?.pontos}/><MapCard/></div><div className="anoi-country-strip"><small>RESUMO DE ANGOLA · {c?.ano||"…"}</small><span>Queima <b>{c?.queima_bcm??"—"} bcm</b><i>·</i> Intensidade <b>{c?.intensidade_m3_bbl??"—"} m³/bbl</b><i>·</i> Produção <b>{c?.producao_kbbl_d?.toLocaleString("pt-PT")??"—"} mil barris/dia</b></span></div><Card className="anoi-card anoi-validation-card"><CardHeader><div><small>VALIDAÇÃO · API /checks</small><CardTitle>Números da proposta confrontados com a base</CardTitle><p>O valor da base de dados prevalece nesta verificação.</p></div><Badge className="anoi-badge">{checks?`${gaps} A REVER`:"A CARREGAR"}</Badge></CardHeader><CardContent><div className="anoi-table"><div><b>Verificação</b><b>Proposta</b><b>Base ANOI</b></div>{(checks||[]).map((r:any)=><div key={r.id}><span className="anoi-check-label"><b>{r.descricao}</b><Badge variant="outline" className={`anoi-check-status ${r.estado==="confirmado"?"confirmed":"review"}`}>{r.estado}</Badge></span><span>{r.valor_proposta??"—"} {r.unidade}</span><span>{r.valor_dados??"n/d"} {r.unidade}</span></div>)}</div><details className="anoi-chart-note"><summary>Fontes e licenças da API</summary><ul>{(sources||[]).map((s:any,i:number)=><li key={i}>{typeof s==="string"?s:JSON.stringify(s)}</li>)}</ul></details></CardContent></Card><Notice>A série pública mais recente é a devolvida pela API. O backend fornece dados até 2025; não há valores anuais de 2026.</Notice></>;
}
function SeriesPage({slug}:{slug:string}) {
 const {data,loading,error}=useAnoi<any>(`/locations/${encodeURIComponent(slug)}/series`); const last=data?.pontos?.[data.pontos.length-1]; const first=data?.pontos?.[0];
 return <><Top overline="FLARE INTELLIGENCE" title={`Evolução · ${data?.nome||slug}`} text="Série anual de queima e participação nacional deste local, devolvida pelo backend."/><div className="anoi-metrics three"><Card className="anoi-card metric"><CardContent><small>PRIMEIRO ANO · {first?.ano||"—"}</small><b>{first?`${(first.participacao_nacional*100).toFixed(1)}%`:"—"}</b><span>{first?`${first.volume_mm3} milhões m³`:""}</span></CardContent></Card><Card className="anoi-card metric"><CardContent><small>ANO MAIS RECENTE · {last?.ano||"—"}</small><b>{last?`${(last.participacao_nacional*100).toFixed(1)}%`:"—"}</b><span>{last?`${last.volume_mm3} milhões m³`:""}</span></CardContent></Card><Card className="anoi-card metric"><CardContent><small>OBSERVAÇÕES NA API</small><b>{data?.pontos?.length??"—"}</b><span>2026 sem série anual</span></CardContent></Card></div><Sparkline data={data?.pontos} name={data?.nome||slug} meta={error|| (loading?"A carregar série…":"Estimativas por satélite; edições anteriores podem não ser directamente comparáveis.")}/><Notice>{data?.pontos?.length?`Série anual disponível na API: ${first?.ano}–${last?.ano}, com ${data.pontos.length} observações.`:loading?"A carregar o período disponível…":error?error:"Não há observações anuais disponíveis para este local."}</Notice></>;
}
function ContextPage({slug}:{slug:string}) {
 const {data,loading,error}=useAnoi<any>(`/locations/${encodeURIComponent(slug)}/context`);
 const [filter,setFilter]=useState("todos");
 const entries=data?.infraestruturas||[];
 const verified=entries.filter((item:any)=>String(item.estado||"").toLowerCase()==="verificado").length;
 const withGaps=entries.filter((item:any)=>item.lacunas?.length>0).length;
 const visible=entries.filter((item:any)=>filter==="verificados"?String(item.estado||"").toLowerCase()==="verificado":filter==="lacunas"?item.lacunas?.length>0:filter==="confirmar"?String(item.estado||"").toLowerCase()!=="verificado":true);
 const filters=[["todos","Todos",entries.length],["confirmar","A confirmar",entries.length-verified],["lacunas","Com lacunas",withGaps],["verificados","Verificados",verified]] as const;
 return <>
  <Top overline="EVIDÊNCIA · FONTE · CONFIANÇA" title="O que sabemos — e o que falta confirmar" text="Veja que infraestruturas aparecem perto deste local, qual é a fonte e que verificações ainda faltam. A distância é em linha recta; não demonstra uma ligação possível."/>
  <div className="anoi-context-summary">
   <div><small>LOCAL EM ANÁLISE</small><b><MapPin size={17}/>{data?.local?.nome||slug}</b><span>{data?.local?.operador||"Operador não indicado"}</span></div>
   <div><small>REGISTOS DE CONTEXTO</small><b>{loading?"—":entries.length}</b><span>infraestruturas e blocos no conjunto curado</span></div>
   <div><small>ESTADO VERIFICADO</small><b>{loading?"—":`${verified} / ${entries.length}`}</b><span>confirmar fonte e actualidade antes de decidir</span></div>
   <div><small>COM PONTOS EM FALTA</small><b>{loading?"—":withGaps}</b><span>coordenadas, capacidade ou estado da fonte</span></div>
  </div>
  <Card className="anoi-card anoi-context-card">
   <CardHeader><div><small>CONTEXTO OPERACIONAL · API</small><CardTitle>Infraestruturas mais próximas</CardTitle><p>Ordenadas por distância em linha recta. Distância não representa rota, acesso nem capacidade.</p></div><Badge className="anoi-badge">{entries.length} REGISTOS</Badge></CardHeader>
   <CardContent>
    {error?<Notice>{error}</Notice>:loading?<p>A carregar dados de contexto…</p>:<>
     <div className="anoi-context-filters" role="group" aria-label="Filtrar registos de contexto">
      {filters.map(([id,label,count])=><button type="button" key={id} className={filter===id?"active":""} aria-pressed={filter===id} onClick={()=>setFilter(id)}>{label}<b>{count}</b></button>)}
     </div>
     <div className="anoi-context-list">
      {visible.map((item:any,index:number)=>{
       const isVerified=String(item.estado||"").toLowerCase()==="verificado";
       const gaps=item.lacunas||[];
       return <article className={`anoi-context-item${isVerified?" is-verified":" is-review"}`} key={`${item.nome}-${index}`}>
        <div className="anoi-context-item-head"><span className="anoi-context-index">{String(index+1).padStart(2,"0")}</span><div><h3>{item.nome}</h3><span>{item.tipo||"Infraestrutura"}</span></div><span className={`anoi-context-status${isVerified?" verified":" review"}`}><i/>{isVerified?"Verificado":"A confirmar"}</span></div>
        <div className="anoi-context-item-facts">
         <div><small>DISTÂNCIA ESTIMADA</small><b>{item.distancia_linha_recta_km==null?"Sem coordenadas":`${Number(item.distancia_linha_recta_km).toLocaleString("pt-PT")} km`}</b><span>Linha recta até ao local</span></div>
         <div><small>CAPACIDADE</small><b>{item.capacidade||"Não informada"}</b><span>{item.capacidade?"Dado do registo":"Requer validação com a fonte"}</span></div>
         <div><small>FONTE</small><b>{item.fonte||"Fonte não identificada"}</b><span>{item.data_referencia||item.data||item.ano||"Data não indicada"}</span></div>
        </div>
        {gaps.length>0?<div className="anoi-context-gaps"><TriangleAlert size={16}/><div><b>Antes de usar este dado</b><ul>{gaps.map((gap:string,i:number)=><li key={`${gap}-${i}`}>{gap}</li>)}</ul></div></div>:<div className="anoi-context-clear"><span/>Sem lacunas registadas pela API. Confirme a actualidade da fonte.</div>}
       </article>;
      })}
      {visible.length===0&&<div className="anoi-context-empty">Não há registos nesta categoria para este local.</div>}
     </div>
     <div className="anoi-context-caveats">{(data.avisos||[]).map((warning:string,index:number)=><p key={`${warning}-${index}`}><TriangleAlert size={15}/>{warning}</p>)}</div>
    </>}
   </CardContent>
  </Card>
  <div className="anoi-context-next"><div><small>PRÓXIMO PASSO</small><b>Leve este contexto para a avaliação</b><span>Use as lacunas para orientar a validação operacional antes de comparar cenários.</span></div><Link to={`/prioridade?local=${encodeURIComponent(slug)}`}>Avaliar prioridade <ArrowRight size={16}/></Link></div>
 </>;
}
function PriorityPage() {
 const initialSlug=new URLSearchParams(useLocation().search).get("local")||"lombo-east";
 const [weights,setWeights]=useState(initial),[ranking,setRanking]=useState<any[]>([]),[selected,setSelected]=useState(initialSlug);
 const [evaluations,setEvaluations]=useState<Record<string,{notas:Record<string,number>;confianca:Record<string,number>}>>({});
 const [err,setErr]=useState(""),[busy,setBusy]=useState(false),[dirty,setDirty]=useState(false);
 const total=weights.reduce((a,b)=>a+b,0);
 const {data:scoreDetail}=useAnoi<any>(`/locations/${encodeURIComponent(selected)}/score`);
 const calculate=async()=>{setBusy(true);setErr("");try{const pesos=Object.fromEntries(keys.map((k,i)=>[k,weights[i]]));const result=await anoiPost<any[]>("/prioritization",{pesos,avaliacoes:evaluations,normalizar:false,limite:200});setRanking(result);setDirty(false);if(result.length&&!result.some(r=>r.slug===selected))setSelected(result[0].slug)}catch(e:any){setErr(e.message)}finally{setBusy(false)}};
 useEffect(()=>{void calculate()},[]); // eslint-disable-line react-hooks/exhaustive-deps -- run the initial ranking once; later updates are explicit.
 const current=ranking.find(r=>r.slug===selected);const custom=evaluations[selected]||{notas:{},confianca:{}};
 const updateNote=(key:string,value:number)=>{setDirty(true);setEvaluations(prev=>({...prev,[selected]:{notas:{...(prev[selected]?.notas||{}),[key]:value},confianca:{...(prev[selected]?.confianca||{})}}}))};
 const updateConfidence=(key:string,value:number)=>{setDirty(true);setEvaluations(prev=>({...prev,[selected]:{notas:{...(prev[selected]?.notas||{})},confianca:{...(prev[selected]?.confianca||{}),[key]:value}}}))};
 const updateWeight=(index:number,value:number)=>{setDirty(true);setWeights(prev=>prev.map((weight,i)=>i===index?value:weight))};
 return <><Top overline="TRIAGEM DE OPORTUNIDADES" title="Prioridade explicável" text="Ajuste os pesos e as avaliações. O botão aplica as alterações na API e actualiza o ranking de locais."/>
  <HowToGuide title="Como usar a priorização" steps={["Ajuste os pesos para definir a importância de cada critério. O total mostra o contributo máximo usado no ranking.","Escolha um local no ranking e reveja as notas de 0 a 5 e a confiança atribuída aos dados.","Prima “Aplicar pesos e actualizar ranking”. As alterações entram no cálculo e reordenam os locais."]} interpretation="Uma prioridade ajustada mais alta indica que o local merece ser investigado antes, segundo estes critérios." limit="A pontuação não é probabilidade de sucesso nem recomendação de investimento. As alterações valem apenas nesta sessão."/>
  <Card className="anoi-card anoi-priority-result"><CardHeader><div><small>RESULTADO DA API</small><CardTitle>{busy?"A actualizar ranking…":err?"Não foi possível calcular":ranking.length?"Ranking calculado":"A preparar cálculo"}</CardTitle><p>{busy?"A API está a recalcular todos os locais com os pesos actuais.":err?err:ranking.length?`${ranking.length} locais comparados · seleccione um resultado para avaliar.`:"A carregar locais e pontuações da API."}</p></div><Badge className={`anoi-badge ${dirty?"is-dirty":""}`}>{dirty?"ALTERAÇÕES POR APLICAR":busy?"A CALCULAR":`${ranking.length} LOCAIS`}</Badge></CardHeader>
   {ranking.length>0&&<CardContent><div className="anoi-priority-leaders">{ranking.slice(0,3).map((row:any,i:number)=><button type="button" key={row.slug} onClick={()=>setSelected(row.slug)} className={selected===row.slug?"selected":""}><small>{i===0?"MAIOR PRIORIDADE":`${i+1}º NO RANKING`}</small><b>{row.nome}</b><span>{Number(row.ajustada_0_100).toFixed(1)}/100 · confiança {Math.round(row.confianca*100)}%</span></button>)}</div><p className="anoi-priority-explainer">A pontuação organiza locais para investigação; não é probabilidade de sucesso nem recomendação de investimento.</p></CardContent>}
  </Card>
  <div className="anoi-priority"><Card className="anoi-card"><CardHeader><div><small>1 · DEFINIR PESOS</small><CardTitle>Critérios da priorização</CardTitle><p>A proposta começa com pesos que somam 90 pontos.</p></div><Badge className="anoi-badge">TOTAL {total}</Badge></CardHeader><CardContent>
   {labels.map((label,i)=><label className="anoi-weight" key={label}><span>{label}<b>{weights[i]} pontos</b></span><input type="range" min="0" max="50" step="5" value={weights[i]} onChange={e=>updateWeight(i,Number(e.target.value))}/><small>Contributo máximo: {weights[i]} pontos</small></label>)}
   <div className="anoi-priority-actions"><Button className="anoi-cta" disabled={busy||total===0} onClick={()=>void calculate()}>{busy?"A calcular…":"Aplicar pesos e actualizar ranking"}</Button><p>{dirty?"Há alterações por aplicar. O resultado acima mantém o cálculo anterior até premir o botão.":"As alterações valem nesta sessão e não são gravadas permanentemente."}</p></div>
  </CardContent></Card>
  <Card className="anoi-card"><CardHeader><div><small>2 · AVALIAR UM LOCAL</small><CardTitle>{scoreDetail?.nome||selected}</CardTitle><p>Notas de 0 a 5 e confiança dos dados.</p></div><Badge className="anoi-badge">{current?`${Math.round(current.confianca*100)}% CONFIANÇA`:"A CARREGAR"}</Badge></CardHeader><CardContent>
   <h3 className="anoi-form-section-title">Notas por critério</h3>{(scoreDetail?.criterios||[]).map((c:any)=><label className="anoi-weight" key={c.criterio}><span>{c.rotulo}<b>{custom.notas[c.criterio]??c.nota} / 5</b></span><input type="range" min="0" max="5" step="0.5" value={custom.notas[c.criterio]??c.nota} onChange={e=>updateNote(c.criterio,Number(e.target.value))}/><small>Origem: {custom.notas[c.criterio]!=null?"alteração nesta sessão":c.origem}</small></label>)}
   <h3 className="anoi-form-section-title">Confiança dos dados</h3>{(scoreDetail?.campos_confianca||[]).map((c:any)=><label className="anoi-confidence-edit" key={c.campo}><span>{c.rotulo}</span><select value={custom.confianca[c.campo]??c.valor} onChange={e=>updateConfidence(c.campo,Number(e.target.value))}><option value={0}>Em falta · 0%</option><option value={0.5}>Parcial · 50%</option><option value={1}>Confirmada · 100%</option></select><small>{custom.confianca[c.campo]!=null?"Alteração por aplicar":`Origem: ${c.origem}`}</small></label>)}
  </CardContent></Card></div>
  <Card className="anoi-card"><CardHeader><div><small>RANKING COMPLETO · API /prioritization</small><CardTitle>Todos os locais comparados</CardTitle><p>Escolha qualquer linha para abrir a respectiva avaliação.</p></div><Badge className="anoi-badge">{ranking.length} RESULTADOS</Badge></CardHeader><CardContent>{err?<Notice>{err}</Notice>:<div className="anoi-ranking-table"><div className="anoi-ranking-row anoi-ranking-header"><span># · Local</span><span>Volume · Mm³</span><span>Bruta</span><span>Confiança</span><span>Prioridade</span></div>{ranking.map((r:any,i:number)=><button type="button" key={r.slug} onClick={()=>setSelected(r.slug)} className={`anoi-ranking-row${selected===r.slug?" selected":""}`}><span><b>{String(r.posicao||i+1).padStart(2,"0")} · {r.nome}</b><small>{r.operador||r.slug}</small></span><span>{Number(r.volume_mm3).toLocaleString("pt-PT")}</span><span>{r.bruta}</span><span>{Math.round(r.confianca*100)}%</span><span><b>{Number(r.ajustada_0_100).toFixed(1)}</b>/100</span></button>)}</div>}</CardContent></Card>
 </>;
}
function BalancePage({slug}:{slug:string}) {
 const [inv,setInv]=useState(100),[price,setPrice]=useState(2),[share,setShare]=useState(50);
 const [volume,setVolume]=useState<any>(null),[bePrice,setBePrice]=useState<any>(null),[grid,setGrid]=useState<any>(null),[curves,setCurves]=useState<any>(null);
 const [err,setErr]=useState(""),[busy,setBusy]=useState(false),[dirty,setDirty]=useState(false);
 const calculate=async()=>{setBusy(true);setErr("");try{const [v,p,g,c]=await Promise.all([anoiPost<any>("/breakeven/volume",{local:slug,investimento:inv*1e6,preco:price}),anoiPost<any>("/breakeven/price",{local:slug,investimento:inv*1e6,fracao:share/100}),anoiGet<any>(`/breakeven/grid?local=${encodeURIComponent(slug)}`),anoiGet<any>(`/breakeven/curves?local=${encodeURIComponent(slug)}&investimentos_musd=${inv}`)]);setVolume(v);setBePrice(p);setGrid(g);setCurves(c);setDirty(false)}catch(e:any){setErr(e.message)}finally{setBusy(false)}};
 useEffect(()=>{void calculate()},[slug]); // eslint-disable-line react-hooks/exhaustive-deps -- recalculate only when the selected location changes.
 const curve=curves?.series?.[0];
 const number=(value:any,digits=2)=>value==null?"—":Number(value).toLocaleString("pt-PT",{minimumFractionDigits:0,maximumFractionDigits:digits});
 const markDirty=(setter:(value:number)=>void,value:number)=>{setter(value);setDirty(true)};
 return <><Top overline="SIMULADOR DE CENÁRIOS" title="Ponto de equilíbrio" text="Escolha os pressupostos e calcule o volume ou preço necessário para cobrir o investimento."/>
  <HowToGuide title="Como explorar um cenário" steps={["Defina investimento, preço de venda e percentagem de gás que pretende aproveitar.","Prima “Calcular este cenário” para enviar os pressupostos à API e actualizar os resultados.","Compare volume e preço necessários; depois explore a curva e a tabela para ver como outros valores alteram o cenário."]} interpretation="“Fecha” indica que o volume calculado não excede a referência de queima usada pela API. A curva mostra o preço necessário para diferentes fracções aproveitadas." limit="É uma simulação ilustrativa. A queima não equivale a gás recuperável e o resultado não confirma viabilidade técnica nem financeira."/>
  <div className="anoi-illustrative"><b>CENÁRIO ILUSTRATIVO</b><span>Não é previsão de receita. Volume queimado não equivale a volume recuperável.</span></div>
  <div className="anoi-sim"><Card className="anoi-card"><CardHeader><div><small>1 · DEFINIR CENÁRIO</small><CardTitle>Pressupostos do cálculo</CardTitle><p>Ajuste os valores e prima o botão para consultar a API.</p></div></CardHeader><CardContent>
   <label className="anoi-scenario-input"><span>Investimento <b>{inv} M US$</b></span><input type="range" min="50" max="300" step="10" value={inv} disabled={busy} onChange={e=>markDirty(setInv,+e.target.value)}/><small>Intervalo: 50–300 milhões de US$</small></label>
   <label className="anoi-scenario-input"><span>Preço de venda <b>{price.toFixed(2)} US$/MMBtu</b></span><input type="range" min="0.5" max="4" step="0.1" value={price} disabled={busy} onChange={e=>markDirty(setPrice,+e.target.value)}/><small>Intervalo: 0,50–4,00 US$/MMBtu</small></label>
   <label className="anoi-scenario-input"><span>Gás aproveitado <b>{share}%</b></span><input type="range" min="25" max="100" step="5" value={share} disabled={busy} onChange={e=>markDirty(setShare,+e.target.value)}/><small>Percentagem do volume queimado usada no cenário</small></label>
   <Button className="anoi-cta anoi-calculate-button" disabled={busy} onClick={()=>void calculate()}>{busy?"A calcular cenário…":"Calcular este cenário"}</Button>
   {dirty&&<div className="anoi-scenario-pending" role="status">Os pressupostos mudaram. O resultado abaixo é do cálculo anterior até premir “Calcular este cenário”.</div>}
   <div className="anoi-model-note"><b>O que entra no cálculo</b><span>A API aplica taxa de desconto, horizonte e custos operacionais predefinidos. Os valores não incluem impostos, royalties ou tarifas.</span></div>
  </CardContent></Card>
  <div className="anoi-result"><Card className="anoi-card anoi-breakeven-result"><CardHeader><div><small>2 · RESULTADO DO CENÁRIO</small><CardTitle>{busy?"A calcular…":err?"Cálculo indisponível":volume?"Comparação com a queima de referência":"A preparar a API"}</CardTitle><p>{volume?.queima_referencia_mmscfd!=null?`Referência para ${slug}: ${number(volume.queima_referencia_mmscfd)} MMscf/d`:"Aguarde a primeira resposta da API."}</p></div><Badge className="anoi-badge">{dirty?"RESULTADO ANTERIOR":busy?"A CALCULAR":volume?.fecha?"DENTRO DA REFERÊNCIA":volume?"ACIMA DA REFERÊNCIA":"API"}</Badge></CardHeader><CardContent>
   {err?<Notice>{err}</Notice>:<><div className="anoi-breakeven-metrics"><div><small>VOLUME NECESSÁRIO</small><b>{number(volume?.volume_equilibrio_mmscfd)} <i>MMscf/d</i></b><span>{volume?.mensagem||"Volume de equilíbrio devolvido pela API."}</span></div><div><small>PREÇO NECESSÁRIO</small><b>{number(bePrice?.preco_equilibrio_usd_mmbtu,3)} <i>US$/MMBtu</i></b><span>Para aproveitar {share}% da queima de referência.</span></div></div><p className="anoi-breakeven-meaning">{volume?.fecha?"O volume necessário cabe dentro do volume actualmente queimado na referência.":volume?"O cenário exige mais volume do que a referência de queima disponível.":"A API está a calcular os valores."} A comparação é apenas indicativa; não comprova recolha ou viabilidade técnica.</p></>}
  </CardContent></Card></div></div>
  <Card className="anoi-card"><CardHeader><div><small>CURVA DO CENÁRIO · API</small><CardTitle>Como o preço muda com o gás aproveitado</CardTitle><p>Investimento seleccionado: {inv} M US$ · as alterações entram após calcular o cenário.</p></div></CardHeader><CardContent><ResponsiveContainer width="100%" height={280}><LineChart data={curve?.pontos||[]} margin={{top:12,right:12,left:4,bottom:4}}><CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 5"/><XAxis dataKey="fracao" tickFormatter={(v)=>`${Math.round(v*100)}%`} tick={{fill:"#aab6aa",fontSize:12}} axisLine={false} tickLine={false}/><YAxis width={72} tickFormatter={(v)=>`${number(v,1)} $`} tick={{fill:"#aab6aa",fontSize:12}} axisLine={false} tickLine={false}/><Tooltip formatter={(v)=>[`${v} US$/MMBtu`,"Preço de equilíbrio"]} labelFormatter={(v)=>`${Math.round(Number(v)*100)}% do gás aproveitado`}/><ReferenceLine y={curves?.referencia_henry_hub_usd_mmbtu} stroke="#8ce3c3" strokeDasharray="4 4" label={{value:"Referência Henry Hub",fill:"#8ce3c3",fontSize:11}}/><Line dataKey="preco_equilibrio_usd_mmbtu" name="Preço necessário" stroke="var(--accent)" strokeWidth={3} dot={false} activeDot={{r:5}}/></LineChart></ResponsiveContainer></CardContent></Card>
  <Card className="anoi-card"><CardHeader><div><small>COMPARAÇÃO DE HIPÓTESES · API</small><CardTitle>Volume necessário por preço e investimento</CardTitle><p>“Fecha” significa que o volume necessário não excede a queima de referência; não confirma que o gás pode ser recuperado.</p></div></CardHeader><CardContent><div className="anoi-table anoi-breakeven-table"><div><b>Investimento</b>{(grid?.precos_usd_mmbtu||[]).map((p:number)=><b key={p}>{number(p,2)} $/MMBtu</b>)}</div>{(grid?.linhas||[]).map((row:any)=><div key={row.investimento_usd}><b>{number(row.investimento_usd/1e6,0)} M US$</b>{row.celulas.map((cell:any)=><span key={cell.preco_usd_mmbtu}>{cell.volume_mmscfd==null?"Não cobre custo":<>{number(cell.volume_mmscfd)} MMscf/d · {cell.fecha?"fecha":"não fecha"}</>}</span>)}</div>)}</div></CardContent></Card>
 </>;
}
function ReportPage({slug}:{slug:string}) {
 const {data:report,loading,error}=useAnoi<any>(`/locations/${encodeURIComponent(slug)}/report`);
 const download=(format:"html"|"markdown")=>{const a=document.createElement("a");a.href=`/api/v1/locations/${encodeURIComponent(slug)}/report?formato=${format}&descarregar=true`;a.download=`ficha_${slug}.${format==="html"?"html":"md"}`;document.body.appendChild(a);a.click();a.remove()};
 const sectionMeta:Record<string,{label:string;className:string}>= {observacao:{label:"DADO OBSERVADO",className:"observed"},contexto:{label:"CONTEXTO",className:"context"},hipotese:{label:"A VALIDAR",className:"validate"},cenario:{label:"ILUSTRATIVO",className:"scenario"},limitacao:{label:"LIMITE DA ANÁLISE",className:"limit"}};
 const score=report?.pontuacao||{};
 return <>
  <Top overline="RELATÓRIO DE TRIAGEM · API" title="Ficha da oportunidade" text="Uma leitura organizada do que foi observado, do contexto, das hipóteses e do que ainda precisa de validação. A ficha apoia a triagem; não substitui uma avaliação técnica ou decisão de investimento."/>
  {error?<Notice>{error}</Notice>:loading||!report?<Card className="anoi-card anoi-report-loading"><CardContent>{loading?"A preparar a ficha com os dados da API…":"A ficha ainda não está disponível."}</CardContent></Card>:<>
   <section className="anoi-report-cover">
    <div className="anoi-report-cover-copy"><small>OPORTUNIDADE · {report.local?.operador||"OPERADOR NÃO INDICADO"}</small><h2>{report.local?.nome||report.titulo||"Oportunidade ANOI"}</h2><p>Relatório de triagem gerado {report.gerado_em?new Date(report.gerado_em).toLocaleString("pt-PT"):"pela API"} · dados {report.versao_dados||"correntes"}.</p></div>
    <div className="anoi-report-actions"><Button className="anoi-cta" onClick={()=>download("html")}><Download size={16}/> Descarregar ficha HTML</Button><Button variant="outline" onClick={()=>download("markdown")}>Exportar Markdown</Button></div>
   </section>
   <section className="anoi-report-score" aria-label="Resumo de prioridade e confiança">
    <div><small>PRIORIDADE BRUTA</small><b>{score.bruta??"—"}<i>/100</i></b><span>Pontuação antes do ajuste pela confiança.</span></div>
    <div className="anoi-report-score-arrow"><ArrowRight size={20}/></div>
    <div><small>PRIORIDADE AJUSTADA</small><b>{score.ajustada??"—"}<i>/100</i></b><span>Resultado ajustado à confiança dos dados.</span></div>
    <div className="anoi-report-confidence"><small>CONFIANÇA GLOBAL</small><b>{score.confianca==null?"—":`${Math.round(score.confianca*100)}%`}</b><span>{score.aviso||"Consulte as limitações e lacunas abaixo."}</span></div>
   </section>
   <div className="anoi-report-reading-guide"><b>Como ler esta ficha</b><span><i className="observed"/> Evidência reportada pela base</span><span><i className="validate"/> Hipótese que exige confirmação</span><span><i className="scenario"/> Cenário depende dos pressupostos</span></div>
   <div className="anoi-report-grid">
    {(report.seccoes||[]).map((section:any,index:number)=>{const meta=sectionMeta[section.tipo]||{label:"SECÇÃO",className:"context"};return <section key={section.id} className={`anoi-report-section ${meta.className}`}><header><span>{String(index+1).padStart(2,"0")}</span><div><small>{meta.label}</small><h3>{section.titulo}</h3></div></header><ul>{(section.itens||[]).map((item:string,i:number)=><li key={`${section.id}-${i}`}>{item}</li>)}</ul></section>})}
   </div>
   <details className="anoi-report-sources"><summary><span><small>RASTREABILIDADE</small><b>Fontes usadas nesta ficha</b></span><span>{report.fontes?.length||0} fontes</span></summary><ul>{(report.fontes||[]).map((source:string,index:number)=><li key={`${source}-${index}`}>{source}</li>)}</ul></details>
   <aside className="anoi-report-rigor"><TriangleAlert size={18}/><div><b>Limites desta análise</b><p>{report.nota_rigor||"Os dados disponíveis apoiam a triagem e não confirmam viabilidade técnica, direitos, acesso ou retorno financeiro."}</p></div></aside>
  </>}
 </>;
}
type Theme = "escuro" | "claro" | "sonangol" | "offshore";
const themes = [
  { id: "escuro", label: "Escuro", description: "Tema ANOI verde profundo" },
  { id: "claro", label: "Claro", description: "Fundo claro com verde e petróleo" },
  { id: "sonangol", label: "Sonangol", description: "Carvão, vermelho e amarelo" },
  { id: "offshore", label: "Offshore", description: "Azul-marinho e laranja" },
] as const;
const themeColor: Record<Theme, string> = { escuro: "#0f1512", claro: "#f1f4f2", sonangol: "#1e2024", offshore: "#0a1b2e" };
function readTheme(): Theme {
  try {
    const saved = localStorage.getItem("anoi-theme-v2") ?? localStorage.getItem("anoi-theme");
    const normalized = saved === "night" ? "escuro" : saved === "atlantic" ? "claro" : saved;
    if (themes.some(theme => theme.id === normalized)) return normalized as Theme;
  } catch { /* armazenamento local indisponível */ }
  return "sonangol";
}

const normalizeCommand = (value:string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
type PaletteCommand = {group:string;label:string;hint:string;Icon:typeof Gauge;run:()=>void};
function CommandPalette({open,onClose,setTheme}:{open:boolean;onClose:()=>void;setTheme:(theme:Theme)=>void}) {
 const navigate=useNavigate();const [query,setQuery]=useState("");const [active,setActive]=useState(0);const inputRef=useRef<HTMLInputElement>(null);const listRef=useRef<HTMLDivElement>(null);
 const commands=useMemo<PaletteCommand[]>(()=>[
  ...navGroups.flatMap(group=>group.items.map(([label,hint,url,Icon])=>({group:group.title,label,hint,Icon,run:()=>navigate(url)}))),
  ...referenceItems.map(([label,hint,url,Icon])=>({group:"REFERÊNCIA",label,hint,Icon,run:()=>navigate(url)})),
  ...themes.map(({id,label,description})=>({group:"TEMA",label:`Tema ${label}`,hint:description,Icon:Gauge,run:()=>setTheme(id)})),
 ],[navigate,setTheme]);
 const results=useMemo(()=>{const q=normalizeCommand(query.trim());return q?commands.filter(c=>normalizeCommand(`${c.label} ${c.hint} ${c.group}`).includes(q)):commands},[commands,query]);
 useEffect(()=>{if(!open)return;const previous=document.activeElement as HTMLElement|null;setQuery("");setActive(0);const frame=requestAnimationFrame(()=>inputRef.current?.focus());return()=>{cancelAnimationFrame(frame);previous?.focus?.()}},[open]);
 useEffect(()=>{setActive(0)},[query]);
 useEffect(()=>{listRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView({block:"nearest"})},[active,results]);
 if(!open)return null;
 const choose=(command?:PaletteCommand)=>{if(!command)return;onClose();command.run()};
 const onKeyDown=(event:ReactKeyboardEvent<HTMLDivElement>)=>{if(event.key==="Escape"){event.preventDefault();onClose()}else if(event.key==="Tab"){event.preventDefault()}else if(event.key==="ArrowDown"){event.preventDefault();setActive(i=>results.length?(i+1)%results.length:0)}else if(event.key==="ArrowUp"){event.preventDefault();setActive(i=>results.length?(i-1+results.length)%results.length:0)}else if(event.key==="Home"){event.preventDefault();setActive(0)}else if(event.key==="End"){event.preventDefault();setActive(Math.max(results.length-1,0))}else if(event.key==="Enter"){event.preventDefault();choose(results[active])}};
 return <div className="anoi-cmd-backdrop" onMouseDown={event=>{if(event.target===event.currentTarget)onClose()}}><div className="anoi-cmd" role="dialog" aria-modal="true" aria-label="Navegação rápida" onKeyDown={onKeyDown}><div className="anoi-cmd-search"><Search size={17}/><input ref={inputRef} value={query} onChange={event=>setQuery(event.target.value)} placeholder="Ir para uma página ou mudar de tema…" role="combobox" aria-expanded="true" aria-controls="anoi-cmd-list" aria-autocomplete="list" aria-activedescendant={results[active]?`anoi-cmd-${active}`:undefined} spellCheck={false} autoComplete="off"/><kbd>Esc</kbd></div><div className="anoi-cmd-list" id="anoi-cmd-list" role="listbox" ref={listRef}>{results.length===0&&<div className="anoi-cmd-empty">Sem resultados para “{query}”.</div>}{results.map((command,index)=><Fragment key={`${command.group}-${command.label}`}>{(index===0||results[index-1].group!==command.group)&&<div className="anoi-cmd-group" role="presentation">{command.group}</div>}<div id={`anoi-cmd-${index}`} role="option" aria-selected={index===active} className={"anoi-cmd-item"+(index===active?" active":"")} onMouseMove={()=>{if(index!==active)setActive(index)}} onClick={()=>choose(command)}><span className="anoi-cmd-icon"><command.Icon size={16}/></span><span className="anoi-cmd-copy"><b>{command.label}</b><small>{command.hint}</small></span>{index===active&&<kbd>↵</kbd>}</div></Fragment>)}</div><div className="anoi-cmd-foot"><span><kbd>↑</kbd><kbd>↓</kbd> navegar</span><span><kbd>↵</kbd> abrir</span><span><kbd>Esc</kbd> fechar</span></div></div></div>;
}

export default function AnoiDashboard() {
 const [theme,setTheme]=useState<Theme>(readTheme); const [cmdOpen,setCmdOpen]=useState(false);
 useEffect(()=>{
  try{localStorage.setItem("anoi-theme-v2",theme);localStorage.setItem("anoi-theme",theme)}catch{ /* armazenamento local indisponível */ }
  document.documentElement.dataset.theme=theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content",themeColor[theme]);
 },[theme]);
 useEffect(()=>{const onKey=(event:KeyboardEvent)=>{const target=event.target as HTMLElement|null;const typing=!!target&&(target.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"){event.preventDefault();setCmdOpen(open=>!open)}else if(event.key==="/"&&!typing&&!event.metaKey&&!event.ctrlKey&&!event.altKey){event.preventDefault();setCmdOpen(true)}};window.addEventListener("keydown",onKey);return()=>window.removeEventListener("keydown",onKey)},[]);
 const location=useLocation(); const path=location.pathname; const slug=new URLSearchParams(location.search).get("local")||"lombo-east"; const detailRoute=path.startsWith("/locais/"); const {data:meta}=useAnoi<any>("/meta"); const page=detailRoute?(nav.find(x=>x[1]==="/locais")||nav[0]):nav.find(x=>x[1]===path)||nav[0];
 const content=useMemo(()=>{switch(page[1]){case "/mapa":return <Suspense fallback={<div className="anoi-map-loading">A preparar a visualização 3D…</div>}><MapExplorer/></Suspense>;case "/locais":return detailRoute?<LocationDetailPage/>:<LocationsPage/>;case "/series":return <SeriesPage slug={slug}/>;case "/contexto":return <ContextPage slug={slug}/>;case "/prioridade":return <PriorityPage/>;case "/equilibrio":return <BalancePage slug={slug}/>;case "/ficha":return <ReportPage slug={slug}/>;default:return <Overview/>}},[page,detailRoute,slug]);
 const changeTheme=(next:Theme)=>{const root=document.documentElement;if(!window.matchMedia("(prefers-reduced-motion: reduce)").matches){root.classList.add("anoi-theming");window.setTimeout(()=>root.classList.remove("anoi-theming"),360)}setTheme(next)};
 const onThemeKey=(event:ReactKeyboardEvent<HTMLDivElement>)=>{
  const current=themes.findIndex(item=>item.id===theme);let next=current;
  if(event.key==="ArrowRight"||event.key==="ArrowDown")next=(current+1)%themes.length;
  else if(event.key==="ArrowLeft"||event.key==="ArrowUp")next=(current-1+themes.length)%themes.length;
  else if(event.key==="Home")next=0;else if(event.key==="End")next=themes.length-1;else return;
  event.preventDefault();changeTheme(themes[next].id);requestAnimationFrame(()=>document.getElementById(`anoi-theme-${themes[next].id}`)?.focus());
 };
 return <div className="anoi-shell" data-theme={theme}><aside className="anoi-side"><Link to="/" className="anoi-logo"><span><Flame size={18}/></span><b>ANOI<small>INTELLIGENCE</small></b></Link><nav className="anoi-nav-groups" aria-label="Funcionalidades principais">{navGroups.map(group=><section key={group.title}><small>{group.title}</small>{group.items.map(([label,description,url,Icon])=><Link key={url} to={url} className={"anoi-link"+(url===page[1]?" selected":"")}><Icon size={16}/><span className="anoi-link-copy"><b>{label}</b><small>{description}</small></span></Link>)}</section>)}</nav><nav className="anoi-nav-reference" aria-label="Referência e transparência"><small>REFERÊNCIA</small>{referenceItems.map(([label,description,url,Icon])=><Link key={url} to={url} className={"anoi-link"+(url===page[1]?" selected":"")}><Icon size={15}/><span className="anoi-link-copy"><b>{label}</b><small>{description}</small></span></Link>)}</nav><div className="anoi-side-foot"><i/>Protótipo activo<small>PETRO EMERGING MINDS · 2026</small></div></aside><main className="anoi-main"><header className="anoi-top"><span>ANOI <i>/</i> {page[0]}</span><button type="button" className="anoi-cmd-trigger" onClick={()=>setCmdOpen(true)} aria-label="Abrir pesquisa e navegação rápida" aria-keyshortcuts="Control+K Meta+K"><Search size={15}/><span>Pesquisar…</span><kbd>{typeof navigator!=="undefined"&&/Mac|iPhone|iPad/i.test(navigator.userAgent)?"⌘ K":"Ctrl K"}</kbd></button><b><i/> Série API · {meta?.anos?.[0]||"—"}–{meta?.anos?.[meta?.anos?.length-1]||"—"}</b><div className="anoi-theme-switch" role="radiogroup" aria-label="Tema da interface" onKeyDown={onThemeKey}>{themes.map(({id,label,description})=><button id={`anoi-theme-${id}`} type="button" key={id} role="radio" aria-checked={theme===id} aria-label={`Tema ${label}: ${description}`} tabIndex={theme===id?0:-1} data-theme-id={id} className={theme===id?"active":""} onClick={()=>changeTheme(id)} title={description}><span>{label}</span></button>)}</div></header><div className="anoi-body">{content}<footer>ANOI · APOIO À TRIAGEM <span>Fontes e pressupostos visíveis em cada módulo.</span></footer></div></main><CommandPalette open={cmdOpen} onClose={()=>setCmdOpen(false)} setTheme={changeTheme}/></div>;
}
