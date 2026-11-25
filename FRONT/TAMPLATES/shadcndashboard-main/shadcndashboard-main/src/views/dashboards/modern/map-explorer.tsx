
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Pause, Play, Plus, Minus, RotateCcw, MousePointer2 } from "lucide-react";
import FlareGlobe from "./flare-map-3d";
import { anoiGet } from "@/api/anoi";

export default function MapExplorer() {
  const [selected,setSelected]=useState("lombo-east");
  const [year,setYear]=useState(2025);
  const [years,setYears]=useState<number[]>([]);
  const [features,setFeatures]=useState<any[]>([]);
  const [error,setError]=useState("");
  useEffect(()=>{let live=true;anoiGet<any>("/meta").then(meta=>{if(live){setYears(meta.anos||[]);setYear(meta.ano_mais_recente||2025)}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[]);
  useEffect(()=>{let live=true;anoiGet<any>(`/map/geojson?ano=${year}`).then((geo:any)=>{if(live){setFeatures(geo.features||[]);setError("")}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[year]);
  const locations=features.map(f=>({slug:f.properties.slug,nome:f.properties.nome,lon:f.geometry.coordinates[0],lat:f.geometry.coordinates[1],...f.properties}));
  const active=locations.find(x=>x.slug===selected)||locations[0];
  const [grid,setGrid]=useState(true);
  const [land,setLand]=useState(true);
  const [flares,setFlares]=useState(true);
  const [auto,setAuto]=useState(true);
  const [zoom,setZoom]=useState(0);
  const [resetKey,setResetKey]=useState(0);
  const focusOn = (id: string) => { setSelected(id); setAuto(false); };
  return <section className="anoi-map3d-page">
    <header className="anoi-map3d-head"><div><small>FLARE INTELLIGENCE · VISUALIZAÇÃO 3D</small><h1>Angola, vista por outra perspectiva.</h1><p>Rode o globo, explore as camadas e selecione um foco para revelar o seu contexto.</p></div>
      <div className="anoi-map3d-head-actions"><div className="anoi-map3d-year-picker"><small>ANO DE REFERÊNCIA · DADOS DA API</small><select value={year} onChange={e=>setYear(Number(e.target.value))} aria-label="Ano disponível">{years.map(y=><option key={y} value={y}>{y}</option>)}</select></div><Badge className="anoi-badge">{year} · API</Badge></div></header>
    <div className="anoi-map3d-summary" aria-live="polite">
      <div><small>FOCO EM DESTAQUE</small><b>{active?.nome||"Sem focos"}</b><span>{active?.operador||"Sem operador informado"}</span></div>
      <div><small>VOLUME · {year}</small><b>{active?`${Number(active.volume_mm3).toLocaleString("pt-PT")} Mm³`:"—"}</b><span>Quota nacional: {active?.participacao_nacional!=null?`${(active.participacao_nacional*100).toFixed(2)}%`:"—"}</span></div>
      <div><small>TOCHAS ASSOCIADAS</small><b className="anoi-map3d-summary-status">{active?.n_tochas??"—"}</b><span>{active?.localizacao||"Referência geográfica do conjunto de dados"}</span></div>
    </div>
    <div className="anoi-map3d-shell">
      <div className="anoi-map3d-stage"><div className="anoi-map3d-canvas"><FlareGlobe locations={locations} showGrid={grid} showLand={land} showFlares={flares} autoRotate={auto} zoom={zoom} resetKey={resetKey} focusId={selected} onSelect={focusOn}/></div>
        <div className="anoi-map3d-toplabel"><small>ATLÂNTICO SUL · BACIA DO BAIXO CONGO</small><b>Exploração geoespacial ANOI</b></div>
        <div className="anoi-map3d-controls">
          <button aria-label="Alternar rotação" onClick={()=>setAuto(!auto)} title={auto?"Pausar rotação":"Retomar rotação"}>{auto?<Pause size={14}/>:<Play size={14}/>}</button>
          <button aria-label="Diminuir zoom" onClick={()=>setZoom(Math.max(-4,zoom-1))} title="Afastar"><Minus size={15}/></button>
          <button aria-label="Aumentar zoom" onClick={()=>setZoom(Math.min(5,zoom+1))} title="Aproximar"><Plus size={15}/></button>
          <button aria-label="Recentrar globo" onClick={()=>{setZoom(0);setAuto(true);setResetKey(resetKey+1)}} title="Recentrar"><RotateCcw size={14}/></button>
        </div>
        <div className="anoi-map3d-legend"><span><i/>Área de estudo · esquemática</span><span><i className="mint"/>Pontos de queima · API ANOI</span></div>
        <div className="anoi-map3d-status"><MousePointer2 size={12}/> ARRASTE PARA RODAR · RODA DO RATO PARA ZOOM</div>
      </div>
      <aside className="anoi-map3d-side">
        <div className="anoi-map3d-card"><small>LOCAIS EM ANÁLISE · {year}</small><h3>Selecione um foco</h3>
        {error&&<p role="alert">{error}</p>}<div className="anoi-map3d-sites">
            {locations.map((location:any)=><button key={location.slug} className={"anoi-map3d-site"+(selected===location.slug?" active":"")} onClick={()=>focusOn(location.slug)}><i/><span><b>{location.nome}</b><small>{location.operador||location.tipo||"Registo API"} · {location.localizacao}</small></span><em>{Number(location.volume_mm3).toLocaleString("pt-PT")} Mm³</em></button>)}
          </div>
          <div className="anoi-map3d-detail">{active?<><b>{Number(active.volume_mmscfd).toFixed(1)} <small>MMscf/d</small></b><span>Volume estimado na base para {year} · {active.tipo}</span><p>Coordenadas da tocha dominante, conforme o dataset da API; validar antes de usar em engenharia.</p></>:<p>A API não devolveu locais com queima para este ano.</p>}</div>
        </div>
        <div className="anoi-map3d-card"><small>CAMADAS VISUAIS</small><div className="anoi-map3d-toggles">
          <label className="anoi-map3d-toggle">Grelha geográfica <button className={"anoi-switch"+(grid?" on":"")} onClick={()=>setGrid(!grid)} aria-label="Alternar grelha"/></label>
          <label className="anoi-map3d-toggle">Contorno terrestre <button className={"anoi-switch"+(land?" on":"")} onClick={()=>setLand(!land)} aria-label="Alternar contorno"/></label>
          <label className="anoi-map3d-toggle">Focos com coordenadas <button className={"anoi-switch"+(flares?" on":"")} onClick={()=>setFlares(!flares)} aria-label="Alternar focos"/></label>
        </div></div>
        <div className="anoi-map3d-warning"><b>PRECISÃO DOS DADOS</b>As coordenadas representam os pontos publicados no dataset satelital; valide-as antes de decisões operacionais. Os limites provinciais são apenas contextuais.</div>
        <div className="anoi-map3d-help">Arraste o globo · use o scroll para aproximar · clique no marcador verde-água</div>
      </aside>
    </div>
  </section>;
}

