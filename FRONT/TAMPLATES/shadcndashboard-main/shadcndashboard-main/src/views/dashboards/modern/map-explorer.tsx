
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { FileText, Layers, MapPin, Pause, Play, Plus, Minus, RotateCcw, X } from "lucide-react";
import FlareGlobe from "./flare-map-3d";
import { anoiGet, anoiGetWithMeta } from "@/api/anoi";

type FeatureCollection = { type: "FeatureCollection"; features: any[] };

function formatCoordinates(lat?: number, lon?: number) {
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return "Coordenadas indisponíveis";
  return `${Math.abs(Number(lat)).toFixed(4)}° ${Number(lat) < 0 ? "S" : "N"} · ${Math.abs(Number(lon)).toFixed(4)}° ${Number(lon) < 0 ? "O" : "E"}`;
}

function pointInRing(lon:number,lat:number,ring:[number,number][]) {
  let inside=false;
  for(let i=0,j=ring.length-1;i<ring.length;j=i++){
    const [xi,yi]=ring[i], [xj,yj]=ring[j];
    if(((yi>lat)!==(yj>lat))&&(lon<(xj-xi)*(lat-yi)/(yj-yi)+xi))inside=!inside;
  }
  return inside;
}

function provinceAt(features:any[],location?:any) {
  if(!location||!Number.isFinite(Number(location.lon))||!Number.isFinite(Number(location.lat)))return "";
  for(const feature of features){
    const polygons=feature.geometry?.type==="Polygon"?[feature.geometry.coordinates]:feature.geometry?.coordinates||[];
    for(const polygon of polygons){
      if(polygon[0]&&pointInRing(Number(location.lon),Number(location.lat),polygon[0])&&!polygon.slice(1).some((hole:[number,number][])=>pointInRing(Number(location.lon),Number(location.lat),hole)))return feature.properties?.nome||"Província";
    }
  }
  return "";
}

function ProvinceInset({ features, location, zoomed=false }: { features: any[]; location?: any; zoomed?:boolean }) {
  const points:[number,number][]=[];
  const collect=(value:any)=>{if(!Array.isArray(value))return;if(typeof value[0]==="number"&&typeof value[1]==="number")points.push([value[0],value[1]]);else value.forEach(collect)};
  features.forEach(feature=>collect(feature.geometry?.coordinates));
  if(!points.length)return <div className="anoi-province-inset-empty">Limites provinciais indisponíveis na API.</div>;
  const allBounds=points.reduce((b,[lon,lat])=>({minLon:Math.min(b.minLon,lon),maxLon:Math.max(b.maxLon,lon),minLat:Math.min(b.minLat,lat),maxLat:Math.max(b.maxLat,lat)}),{minLon:Infinity,maxLon:-Infinity,minLat:Infinity,maxLat:-Infinity});
  const spanLon=location?.localizacao==="OFFSHORE"?2.4:1.5,spanLat=1.7;
  const bounds=zoomed&&location?{minLon:Number(location.lon)-spanLon/2,maxLon:Number(location.lon)+spanLon/2,minLat:Number(location.lat)-spanLat/2,maxLat:Number(location.lat)+spanLat/2}:allBounds;
  const width=zoomed?1000:280,height=zoomed?560:174,pad=zoomed?22:12;
  const scale=Math.min((width-pad*2)/(bounds.maxLon-bounds.minLon),(height-pad*2)/(bounds.maxLat-bounds.minLat));
  const mapWidth=(bounds.maxLon-bounds.minLon)*scale,mapHeight=(bounds.maxLat-bounds.minLat)*scale;
  const project=(lon:number,lat:number)=>[(width-mapWidth)/2+(lon-bounds.minLon)*scale,(height-mapHeight)/2+(bounds.maxLat-lat)*scale];
  const pathFor=(ring:[number,number][])=>ring.map(([lon,lat],i)=>{const[x,y]=project(lon,lat);return`${i?"L":"M"}${x.toFixed(1)} ${y.toFixed(1)}`}).join(" ")+"Z";
  const marker=location?project(location.lon,location.lat):null;
  return <svg className={"anoi-province-inset"+(zoomed?" anoi-province-inset-zoom":"")} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${zoomed?"Mapa ampliado da zona de":"Mapa de Angola com"} ${features.length} limites provinciais e foco em ${location?.nome||"Angola"}`}>
    {zoomed&&<g className="anoi-context-grid">{Array.from({length:5},(_,i)=>{const x=pad+i*((width-pad*2)/4);return <line key={`x${i}`} x1={x} y1={pad} x2={x} y2={height-pad}/>})}{Array.from({length:4},(_,i)=>{const y=pad+i*((height-pad*2)/3);return <line key={`y${i}`} x1={pad} y1={y} x2={width-pad} y2={y}/>})}</g>}
    {features.map((feature:any,i:number)=>{const polygons=feature.geometry.type==="Polygon"?[feature.geometry.coordinates]:feature.geometry.coordinates;return <g key={feature.id||i}>
      {polygons.flatMap((polygon:any,j:number)=>polygon.map((ring:[number,number][],k:number)=><path key={`${j}-${k}`} d={pathFor(ring)} className="anoi-province-shape"><title>{feature.properties?.nome||"Província"}</title></path>))}
    </g>})}
    {zoomed&&location?.tochas?.filter((flare:any)=>Number(flare.volume_mm3)>0).length>1&&location.tochas.filter((flare:any)=>Number(flare.volume_mm3)>0).map((flare:any,i:number)=>{const p=project(flare.lon,flare.lat);return <line className="anoi-context-connector" key={`c${flare.flare_id||i}`} x1={marker?.[0]||0} y1={marker?.[1]||0} x2={p[0]} y2={p[1]}/>})}
    {location?.tochas?.filter((flare:any)=>Number(flare.volume_mm3)>0).map((flare:any,i:number)=>{const p=project(flare.lon,flare.lat);return <g className="anoi-province-detection" key={flare.flare_id||i}><circle cx={p[0]} cy={p[1]} r={zoomed?6:3.2}><title>Tocha detectada {flare.flare_id||i+1} no ano seleccionado</title></circle></g>})}
    {marker&&<g className="anoi-province-focus"><circle cx={marker[0]} cy={marker[1]} r={zoomed?6:5}/><circle cx={marker[0]} cy={marker[1]} r={zoomed?2.4:2.2}/></g>}
  </svg>;
}

export default function MapExplorer() {
  const [selected,setSelected]=useState("");
  const [year,setYear]=useState(2025);
  const [years,setYears]=useState<number[]>([]);
  const [features,setFeatures]=useState<any[]>([]);
  const [error,setError]=useState("");
  const [provinces,setProvinces]=useState<FeatureCollection|null>(null);
  const [provinceMeta,setProvinceMeta]=useState<Record<string,any>>({});
  const [provinceError,setProvinceError]=useState("");
  const [contextExpanded,setContextExpanded]=useState(false);
  const [contextTab,setContextTab]=useState<"provinces"|"infrastructure"|"concessions">("provinces");
  const [locationContext,setLocationContext]=useState<any>(null);
  const [contextLoading,setContextLoading]=useState(false);
  const [contextError,setContextError]=useState("");
  const focusCardAnchorRef=useRef<HTMLDivElement>(null);
  const [focusCardDocked,setFocusCardDocked]=useState(false);
  useEffect(()=>{let live=true;anoiGet<any>("/meta").then(meta=>{if(live){setYears(meta.anos||[]);setYear(meta.ano_mais_recente||2025)}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[]);
  useEffect(()=>{let live=true;anoiGet<any>(`/map/geojson?ano=${year}`).then((geo:any)=>{if(live){setFeatures(geo.features||[]);setError("")}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[year]);
  useEffect(()=>{let live=true;anoiGetWithMeta<FeatureCollection>("/map/provinces").then(result=>{if(live){setProvinces(result.data);setProvinceMeta(result.meta);setProvinceError("")}}).catch(e=>{if(live){setProvinces(null);setProvinceError(e.message)}});return()=>{live=false}},[]);
  const locations=useMemo(()=>features.map(f=>({slug:f.properties.slug,nome:f.properties.nome,lon:f.geometry.coordinates[0],lat:f.geometry.coordinates[1],...f.properties})).sort((a,b)=>Number(b.volume_mm3||0)-Number(a.volume_mm3||0)),[features]);
  const provinceFeatures=useMemo(()=>provinces?.features||[],[provinces]);
  const active=locations.find(x=>x.slug===selected)||locations[0];
  const activeProvince=provinceAt(provinceFeatures,active);
  useEffect(()=>{
    if(!active?.slug){setLocationContext(null);return}
    const controller=new AbortController();setContextLoading(true);setContextError("");setLocationContext(null);
    anoiGet<any>(`/locations/${encodeURIComponent(active.slug)}/context`,controller.signal).then(setLocationContext).catch(error=>{if(error.name!=="AbortError")setContextError(error.message)}).finally(()=>{if(!controller.signal.aborted)setContextLoading(false)});
    return()=>controller.abort();
  },[active?.slug]);
  const nearbyInfrastructure=(locationContext?.infraestruturas||[]).filter((item:any)=>item.distancia_linha_recta_km!==null&&item.distancia_linha_recta_km!==undefined&&Number.isFinite(Number(item.distancia_linha_recta_km)));
  const nearestInfrastructure=nearbyInfrastructure[0];
  const [grid,setGrid]=useState(true);
  const [land,setLand]=useState(true);
  const [flares,setFlares]=useState(true);
  const [auto,setAuto]=useState(false);
  const [zoom,setZoom]=useState(0);
  const [resetKey,setResetKey]=useState(0);
  useEffect(()=>{
    const updateDock=()=>{
      const anchor=focusCardAnchorRef.current;
      if(!anchor)return;
      const headerBottom=document.querySelector<HTMLElement>(".anoi-top")?.getBoundingClientRect().bottom||72;
      const anchorTop=anchor.getBoundingClientRect().top;
      const threshold=headerBottom+(focusCardDocked?38:8);
      const shouldDock=anchorTop<=threshold;
      setFocusCardDocked(current=>current===shouldDock?current:shouldDock);
    };
    updateDock();
    window.addEventListener("scroll",updateDock,{passive:true});
    window.addEventListener("resize",updateDock);
    return()=>{window.removeEventListener("scroll",updateDock);window.removeEventListener("resize",updateDock)};
  },[focusCardDocked]);
  const provinceCardContent=<>
    <div className="anoi-province-card-head"><div><small>ANGOLA · FOCO SELECCIONADO</small><b>{active?.nome||"A localizar foco"}</b></div><strong>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</strong></div>
    <div className="anoi-detection-readout"><small>COORDENADA DE REFERÊNCIA · GFMR</small><b><MapPin size={14}/>{active?formatCoordinates(active.lat,active.lon):"Coordenadas indisponíveis"}</b><span>{active?.n_tochas??0} {(active?.n_tochas??0)===1?"tocha associada":"tochas associadas"} · estimativa satelital</span></div>
    {activeProvince&&<span className="anoi-province-meta">Província · {activeProvince}</span>}
    <ProvinceInset features={provinceFeatures} location={active}/>
    <span className="anoi-province-meta">{provinceMeta.n_unidades||provinceFeatures.length||0} limites provinciais · referência {provinceMeta.ano_referencia||"n/d"}</span>
    {zoom>=2&&<div className="anoi-nearby-context"><small>REFERÊNCIA GEOGRÁFICA PRÓXIMA · API</small>{contextLoading?<span>A carregar contexto…</span>:nearestInfrastructure?<><b>{nearestInfrastructure.nome} · {Number(nearestInfrastructure.distancia_linha_recta_km).toLocaleString("pt-PT")} km</b><span>{nearestInfrastructure.bloco?`Bloco ${nearestInfrastructure.bloco} · `:""}{nearestInfrastructure.operador||nearestInfrastructure.tipo} · {nearestInfrastructure.estado}</span></>:<span>{contextError||"Sem infraestrutura próxima com coordenadas disponíveis."}</span>}<small>Distância em linha recta; não confirma ligação ao foco, operador da tocha ou instalação.</small></div>}
  </>;
  useEffect(()=>{if(!contextExpanded)return;const onKey=(event:KeyboardEvent)=>{if(event.key==="Escape")setContextExpanded(false)};window.addEventListener("keydown",onKey);return()=>window.removeEventListener("keydown",onKey)},[contextExpanded]);
  useEffect(()=>{if(locations.length&&!locations.some(location=>location.slug===selected))setSelected(locations[0].slug)},[locations,selected]);
  const focusOn = (id: string) => { setSelected(id); setAuto(false); };
  return <section className="anoi-map3d-page">
    <header className="anoi-map3d-head"><div><small>FOCOS DE QUEIMA · DADOS DA API</small><h1>Angola, vista por outra perspectiva.</h1><p>O globo abre no local com maior volume. Seleccione outro foco para o reenquadrar.</p></div>
      <div className="anoi-map3d-head-actions"><div className="anoi-map3d-year-picker"><small>ANO DE REFERÊNCIA · DADOS DA API</small><select value={year} onChange={e=>setYear(Number(e.target.value))} aria-label="Ano disponível">{years.map(y=><option key={y} value={y}>{y}</option>)}</select></div><Badge className="anoi-badge">{year} · API</Badge></div></header>
    <div className="anoi-map3d-summary" aria-live="polite">
      <div><small>FOCO EM DESTAQUE</small><b>{active?.nome||"Sem focos"}</b><span>{active?.operador?`Operador indicado no GFMR · ${active.operador}`:"Sem operador informado no GFMR"}</span></div>
      <div><small>VOLUME · {year}</small><b>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</b><span>Quota nacional: {active?.participacao_nacional!=null?`${(active.participacao_nacional*100).toFixed(2)}%`:"—"}</span></div>
      <div><small>TOCHAS ASSOCIADAS</small><b className="anoi-map3d-summary-status">{active?.n_tochas??"—"}</b><span>{active?.localizacao||"Referência geográfica do conjunto de dados"}</span></div>
    </div>
    <div className="anoi-map3d-shell">
      <div className={"anoi-map3d-visual"+(focusCardDocked?" anoi-map3d-visual-docked":"")}>
        <div className="anoi-map3d-stage"><div className="anoi-map3d-canvas"><FlareGlobe locations={locations} provinces={provinceFeatures} showGrid={grid} showLand={land} showFlares={flares} autoRotate={auto} zoom={zoom} resetKey={resetKey} focusId={selected} onSelect={focusOn}/></div>
        {active&&<button className="anoi-map-context-trigger" onClick={()=>setContextExpanded(true)} aria-label={`Abrir contexto geográfico de ${active.nome}`} title={`Contexto de ${active.nome}`}><MapPin size={16} strokeWidth={2.4}/><span>Contexto</span></button>}
        <div className="anoi-map3d-controls">
          <button aria-label="Alternar rotação" onClick={()=>setAuto(!auto)} title={auto?"Pausar rotação":"Retomar rotação"}>{auto?<Pause size={14}/>:<Play size={14}/>}</button>
          <button aria-label="Diminuir zoom" onClick={()=>setZoom(Math.max(-4,zoom-1))} title="Afastar" disabled={zoom<=-4}><Minus size={15}/></button>
          <button aria-label="Aumentar zoom" onClick={()=>setZoom(Math.min(6,zoom+1))} title="Aproximar Angola" disabled={zoom>=6}><Plus size={15}/></button>
          <button aria-label="Recentrar no foco seleccionado" onClick={()=>{setZoom(0);setAuto(false);setResetKey(resetKey+1)}} title="Recentrar no foco seleccionado"><RotateCcw size={14}/></button>
        </div>
        {provinceError&&<div className="anoi-map3d-data-error" role="status">Limites provinciais indisponíveis na API.</div>}
        </div>
        <div className="anoi-map3d-legend"><span><i className="mint"/>Detecções GFMR · aproxime para separar</span><span><i className="hot"/>Foco seleccionado</span><span><i className="province"/>Limites provinciais</span></div>
        <div className={"anoi-map3d-card anoi-province-card anoi-province-card-docked"+(focusCardDocked?" is-visible":"")} aria-hidden={!focusCardDocked}>{provinceCardContent}</div>
      </div>
      <aside className="anoi-map3d-side">
        <div className="anoi-focus-card-anchor" ref={focusCardAnchorRef} aria-hidden="true"/>
        <div className={"anoi-map3d-card anoi-province-card anoi-province-card-default"+(focusCardDocked?" is-docked":"")} aria-hidden={focusCardDocked}>{provinceCardContent}</div>
        <div className="anoi-map3d-card anoi-sites-card"><small>LOCAIS EM ANÁLISE · {year}</small><h3>Selecione um foco</h3>
        {error&&<p role="alert">{error}</p>}<div className="anoi-map3d-sites">
            {locations.map((location:any)=><button key={location.slug} aria-pressed={selected===location.slug} className={"anoi-map3d-site"+(selected===location.slug?" active":"")} onClick={()=>focusOn(location.slug)}><i/><span><b>{location.nome}</b><small>{location.operador?`GFMR: ${location.operador}`:location.tipo||"Registo API"} · {location.localizacao}</small></span><em>{Number(location.volume_mm3).toLocaleString("pt-PT")} Mm³</em></button>)}
          </div>
          <div className="anoi-map3d-detail">{active?<><b>{Number(active.volume_mmscfd).toFixed(1)} <small>MMscf/d</small></b><span>Estimativa da API · {active.tipo}</span></>:<p>A API não devolveu locais com queima para este ano.</p>}</div>
        </div>
      </aside>
    </div>
    <div className="anoi-map3d-footer-grid">
      <div className="anoi-map3d-card"><small>CAMADAS VISUAIS</small><div className="anoi-map3d-toggles">
          <label className="anoi-map3d-toggle">Grelha geográfica <button className={"anoi-switch"+(grid?" on":"")} onClick={()=>setGrid(!grid)} aria-label="Alternar grelha"/></label>
          <label className="anoi-map3d-toggle">Limites de Angola <button className={"anoi-switch"+(land?" on":"")} onClick={()=>setLand(!land)} aria-label="Alternar limites de Angola"/></label>
          <label className="anoi-map3d-toggle">Focos com coordenadas <button className={"anoi-switch"+(flares?" on":"")} onClick={()=>setFlares(!flares)} aria-label="Alternar focos"/></label>
      </div>
      </div>
      <div className="anoi-map3d-warning">O operador indicado no GFMR não confirma quem opera a tocha. Proximidade a um activo ou bloco é apenas contexto geográfico.</div>
    </div>
    {contextExpanded&&<div className="anoi-map-context-backdrop" onMouseDown={()=>setContextExpanded(false)}><section className="anoi-map-context-dialog" role="dialog" aria-modal="true" aria-labelledby="anoi-context-title" onMouseDown={event=>event.stopPropagation()}><header><div><small>CONTEXTO GEOGRÁFICO · {year}</small><h2 id="anoi-context-title">{active?.nome||"Foco seleccionado"}</h2><b>{active?formatCoordinates(active.lat,active.lon):"Coordenadas indisponíveis"}</b></div><button onClick={()=>setContextExpanded(false)} aria-label="Fechar contexto geográfico"><X size={18}/></button></header><nav className="anoi-map-context-tabs" role="tablist" aria-label="Camadas de contexto"><button type="button" role="tab" aria-selected={contextTab==="provinces"} className={contextTab==="provinces"?"active":""} onClick={()=>setContextTab("provinces")}><MapPin size={14}/> Províncias · API</button><button type="button" role="tab" aria-selected={contextTab==="infrastructure"} className={contextTab==="infrastructure"?"active":""} onClick={()=>setContextTab("infrastructure")}><Layers size={14}/> Infra-estruturas · API</button><button type="button" role="tab" aria-selected={contextTab==="concessions"} className={contextTab==="concessions"?"active":""} onClick={()=>setContextTab("concessions")}><FileText size={14}/> Concessões · ANPG</button></nav>{contextTab==="provinces"?<div className="anoi-map-context-view"><ProvinceInset features={provinceFeatures} location={active} zoomed/></div>:contextTab==="infrastructure"?<div className="anoi-context-infrastructure">{contextLoading&&<p>A carregar contexto da API…</p>}{contextError&&<p role="status">{contextError}</p>}{!contextLoading&&!contextError&&nearbyInfrastructure.slice(0,5).map((item:any,index:number)=><article key={`${item.nome}-${index}`}><div><b>{item.nome}</b><span>{item.tipo||"Referência operacional"}{item.distancia_linha_recta_km!=null?` · ${Number(item.distancia_linha_recta_km).toLocaleString("pt-PT")} km em linha recta`:" · sem coordenadas comparáveis"}</span></div><small>{item.estado||"por verificar"}</small><p>{item.bloco?`Bloco ${item.bloco} · `:""}{item.operador||"Operador não indicado"}</p><footer><span>Fonte: {item.fonte||"não indicada"} · {item.data_acesso||"data não indicada"}</span>{item.observacoes&&<span>{item.observacoes}</span>}</footer></article>)}{!contextLoading&&!contextError&&!nearbyInfrastructure.length&&<p>O backend não devolveu infra-estruturas com coordenadas para comparação.</p>}<aside>{(locationContext?.avisos||[]).map((warning:string,index:number)=><p key={index}>{warning}</p>)}<b>A distância é contextual. Não confirma relação entre a tocha, o activo, o bloco ou o operador.</b></aside></div>:<><div className="anoi-map-context-view anoi-concessions-view"><iframe src="/references/GAD202407DMC0008-POR_.pdf#toolbar=1&navpanes=0&view=FitH" title="Mapa ANPG de blocos e concessões petrolíferas de Angola"/></div><div className="anoi-map-reference-note"><div><b>ANPG · GAD202407-DMC0008 · 2024</b><span>Mapa estático de referência. O PDF não declara SRC/Datum nem traz geometrias vetoriais; a sobreposição não confirma bloco, operador ou instalação.</span></div><a href="/references/GAD202407DMC0008-POR_.pdf" target="_blank" rel="noreferrer"><FileText size={14}/> Abrir PDF</a></div></>}<footer><div><small>VOLUME ESTIMADO · {year}</small><b>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</b></div><div><small>{contextTab==="provinces"?"CONTEXTO PROVINCIAL":contextTab==="infrastructure"?"REGISTOS PRÓXIMOS · API":"REFERÊNCIA DE CONCESSÕES"}</small><b>{contextTab==="provinces"?(activeProvince?`Dentro de ${activeProvince}`:"Fora dos limites provinciais terrestres exibidos"):contextTab==="infrastructure"?"Associação não confirmada":"Sem associação automática ao foco"}</b><span>{contextTab==="provinces"?"A localização dá contexto geográfico; não confirma operador nem instalação.":contextTab==="infrastructure"?"O backend fornece distâncias em linha recta, fontes e estado de validação.":"O mapa mostra blocos, bacias, estado e participações publicados como referência de 2024."}</span></div></footer></section></div>}
  </section>;
}
