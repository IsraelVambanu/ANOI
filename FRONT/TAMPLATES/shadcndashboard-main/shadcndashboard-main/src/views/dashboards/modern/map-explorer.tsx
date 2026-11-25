
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Pause, Play, Plus, Minus, RotateCcw } from "lucide-react";
import FlareGlobe from "./flare-map-3d";
import { anoiGet, anoiGetWithMeta } from "@/api/anoi";

type FeatureCollection = { type: "FeatureCollection"; features: any[] };

function ProvinceInset({ features, location }: { features: any[]; location?: any }) {
  const points:[number,number][]=[];
  const collect=(value:any)=>{if(!Array.isArray(value))return;if(typeof value[0]==="number"&&typeof value[1]==="number")points.push([value[0],value[1]]);else value.forEach(collect)};
  features.forEach(feature=>collect(feature.geometry?.coordinates));
  if(!points.length)return <div className="anoi-province-inset-empty">Limites provinciais indisponíveis na API.</div>;
  const bounds=points.reduce((b,[lon,lat])=>({minLon:Math.min(b.minLon,lon),maxLon:Math.max(b.maxLon,lon),minLat:Math.min(b.minLat,lat),maxLat:Math.max(b.maxLat,lat)}),{minLon:Infinity,maxLon:-Infinity,minLat:Infinity,maxLat:-Infinity});
  const width=280,height=174,pad=12;
  const scale=Math.min((width-pad*2)/(bounds.maxLon-bounds.minLon),(height-pad*2)/(bounds.maxLat-bounds.minLat));
  const mapWidth=(bounds.maxLon-bounds.minLon)*scale,mapHeight=(bounds.maxLat-bounds.minLat)*scale;
  const project=(lon:number,lat:number)=>[(width-mapWidth)/2+(lon-bounds.minLon)*scale,(height-mapHeight)/2+(bounds.maxLat-lat)*scale];
  const pathFor=(ring:[number,number][])=>ring.map(([lon,lat],i)=>{const[x,y]=project(lon,lat);return`${i?"L":"M"}${x.toFixed(1)} ${y.toFixed(1)}`}).join(" ")+"Z";
  const marker=location?project(location.lon,location.lat):null;
  return <svg className="anoi-province-inset" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Mapa de Angola com ${features.length} limites provinciais da API e foco em ${location?.nome||"Angola"}`}>
    {features.map((feature:any,i:number)=>{const polygons=feature.geometry.type==="Polygon"?[feature.geometry.coordinates]:feature.geometry.coordinates;return <g key={feature.id||i}>
      {polygons.flatMap((polygon:any,j:number)=>polygon.map((ring:[number,number][],k:number)=><path key={`${j}-${k}`} d={pathFor(ring)} className="anoi-province-shape"><title>{feature.properties?.nome||"Província"}</title></path>))}
    </g>})}
    {marker&&<g className="anoi-province-focus"><circle cx={marker[0]} cy={marker[1]} r="8"/><circle cx={marker[0]} cy={marker[1]} r="3.2"/></g>}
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
  useEffect(()=>{let live=true;anoiGet<any>("/meta").then(meta=>{if(live){setYears(meta.anos||[]);setYear(meta.ano_mais_recente||2025)}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[]);
  useEffect(()=>{let live=true;anoiGet<any>(`/map/geojson?ano=${year}`).then((geo:any)=>{if(live){setFeatures(geo.features||[]);setError("")}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[year]);
  useEffect(()=>{let live=true;anoiGetWithMeta<FeatureCollection>("/map/provinces").then(result=>{if(live){setProvinces(result.data);setProvinceMeta(result.meta);setProvinceError("")}}).catch(e=>{if(live){setProvinces(null);setProvinceError(e.message)}});return()=>{live=false}},[]);
  const locations=useMemo(()=>features.map(f=>({slug:f.properties.slug,nome:f.properties.nome,lon:f.geometry.coordinates[0],lat:f.geometry.coordinates[1],...f.properties})).sort((a,b)=>Number(b.volume_mm3||0)-Number(a.volume_mm3||0)),[features]);
  const provinceFeatures=useMemo(()=>provinces?.features||[],[provinces]);
  const active=locations.find(x=>x.slug===selected)||locations[0];
  useEffect(()=>{if(locations.length&&!locations.some(location=>location.slug===selected))setSelected(locations[0].slug)},[locations,selected]);
  const [grid,setGrid]=useState(true);
  const [land,setLand]=useState(true);
  const [flares,setFlares]=useState(true);
  const [auto,setAuto]=useState(false);
  const [zoom,setZoom]=useState(0);
  const [resetKey,setResetKey]=useState(0);
  const focusOn = (id: string) => { setSelected(id); setAuto(false); };
  return <section className="anoi-map3d-page">
    <header className="anoi-map3d-head"><div><small>FOCOS DE QUEIMA · DADOS DA API</small><h1>Angola, vista por outra perspectiva.</h1><p>O globo abre no local com maior volume. Seleccione outro foco para o reenquadrar.</p></div>
      <div className="anoi-map3d-head-actions"><div className="anoi-map3d-year-picker"><small>ANO DE REFERÊNCIA · DADOS DA API</small><select value={year} onChange={e=>setYear(Number(e.target.value))} aria-label="Ano disponível">{years.map(y=><option key={y} value={y}>{y}</option>)}</select></div><Badge className="anoi-badge">{year} · API</Badge></div></header>
    <div className="anoi-map3d-summary" aria-live="polite">
      <div><small>FOCO EM DESTAQUE</small><b>{active?.nome||"Sem focos"}</b><span>{active?.operador||"Sem operador informado"}</span></div>
      <div><small>VOLUME · {year}</small><b>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</b><span>Quota nacional: {active?.participacao_nacional!=null?`${(active.participacao_nacional*100).toFixed(2)}%`:"—"}</span></div>
      <div><small>TOCHAS ASSOCIADAS</small><b className="anoi-map3d-summary-status">{active?.n_tochas??"—"}</b><span>{active?.localizacao||"Referência geográfica do conjunto de dados"}</span></div>
    </div>
    <div className="anoi-map3d-shell">
      <div className="anoi-map3d-visual">
        <div className="anoi-map3d-stage"><div className="anoi-map3d-canvas"><FlareGlobe locations={locations} provinces={provinceFeatures} showGrid={grid} showLand={land} showFlares={flares} autoRotate={auto} zoom={zoom} resetKey={resetKey} focusId={selected} onSelect={focusOn}/></div>
        <div className="anoi-map3d-toplabel"><small>FOCO · {active?.nome||"A CARREGAR"} · {active?.localizacao||year}</small></div>
        <div className="anoi-map3d-controls">
          <button aria-label="Alternar rotação" onClick={()=>setAuto(!auto)} title={auto?"Pausar rotação":"Retomar rotação"}>{auto?<Pause size={14}/>:<Play size={14}/>}</button>
          <button aria-label="Diminuir zoom" onClick={()=>setZoom(Math.max(-4,zoom-1))} title="Afastar"><Minus size={15}/></button>
          <button aria-label="Aumentar zoom" onClick={()=>setZoom(Math.min(5,zoom+1))} title="Aproximar"><Plus size={15}/></button>
          <button aria-label="Recentrar no foco seleccionado" onClick={()=>{setZoom(0);setAuto(false);setResetKey(resetKey+1)}} title="Recentrar no foco seleccionado"><RotateCcw size={14}/></button>
        </div>
        {provinceError&&<div className="anoi-map3d-data-error" role="status">Limites provinciais indisponíveis na API.</div>}
        </div>
        <div className="anoi-map3d-legend"><span><i className="mint"/>Detecções da API</span><span><i className="province"/>Limites provinciais da API</span></div>
      </div>
      <aside className="anoi-map3d-side">
        <div className="anoi-map3d-card anoi-province-card"><div className="anoi-province-card-head"><div><small>ANGOLA · LIMITES DA API</small><b>{active?.nome||"A localizar foco"}</b></div><strong>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</strong></div><ProvinceInset features={provinceFeatures} location={active}/><span className="anoi-province-meta anoi-coordinate-note">Ponto de detecção satelital · {active?.localizacao||"localização não informada"}. Não indica a instalação.</span><span className="anoi-province-meta">{provinceMeta.n_unidades||provinceFeatures.length||0} limites · referência {provinceMeta.ano_referencia||"n/d"} · não oficiais</span></div>
        <div className="anoi-map3d-card"><small>LOCAIS EM ANÁLISE · {year}</small><h3>Selecione um foco</h3>
        {error&&<p role="alert">{error}</p>}<div className="anoi-map3d-sites">
            {locations.map((location:any)=><button key={location.slug} aria-pressed={selected===location.slug} className={"anoi-map3d-site"+(selected===location.slug?" active":"")} onClick={()=>focusOn(location.slug)}><i/><span><b>{location.nome}</b><small>{location.operador||location.tipo||"Registo API"} · {location.localizacao}</small></span><em>{Number(location.volume_mm3).toLocaleString("pt-PT")} Mm³</em></button>)}
          </div>
          <div className="anoi-map3d-detail">{active?<><b>{Number(active.volume_mmscfd).toFixed(1)} <small>MMscf/d</small></b><span>Estimativa da API · {active.tipo}</span></>:<p>A API não devolveu locais com queima para este ano.</p>}</div>
        </div>
        <div className="anoi-map3d-card"><small>CAMADAS VISUAIS</small><div className="anoi-map3d-toggles">
          <label className="anoi-map3d-toggle">Grelha geográfica <button className={"anoi-switch"+(grid?" on":"")} onClick={()=>setGrid(!grid)} aria-label="Alternar grelha"/></label>
          <label className="anoi-map3d-toggle">Limites de Angola <button className={"anoi-switch"+(land?" on":"")} onClick={()=>setLand(!land)} aria-label="Alternar limites de Angola"/></label>
          <label className="anoi-map3d-toggle">Focos com coordenadas <button className={"anoi-switch"+(flares?" on":"")} onClick={()=>setFlares(!flares)} aria-label="Alternar focos"/></label>
        </div></div>
        <div className="anoi-map3d-warning">Os focos e limites são contextuais; confirme a fonte antes de decisões operacionais.</div>
      </aside>
    </div>
  </section>;
}
