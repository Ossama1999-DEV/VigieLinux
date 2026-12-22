"use strict";
(() => {
const $ = id => document.getElementById(id);
const offline = !!$("snapshot");
const esc = s => String(s ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const set = (id,html) => {
  const el=$(id);
  if (el._rendered!==html) {el.innerHTML=html; el._rendered=html}
};
const paths={
 overview:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
 lab:"M9 3h6 M10 3v6L4 18q-1 3 2 3h12q3 0 2-3l-6-9V3 M7 14h10 M10 17h.1 M14 18h.1",
 log:"M8 5h13M8 12h13M8 19h13 M3 5h.2M3 12h.2M3 19h.2",
 settings:"M3 7h3m5 0h10M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
 sun:"M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5",
 moon:"M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z",
 export:"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
 cpu:"M7 5h10q2 0 2 2v10q0 2-2 2H7q-2 0-2-2V7q0-2 2-2ZM9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
 ram:"M2 6h20v11H2zM5 10v3m4-3v3m5-3v3m4-3v3M6 17v2m4-2v2m4-2v2m4-2v2",
 disk:"M2 13h20v6a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1zM2 13l3-9h14l3 9M6 16.5h.2M10 16.5h.2",
 bell:"M5 10a7 7 0 1 1 14 0q0 5 2 7H3q2-2 2-7M10 20q2 3 4 0",
 server:"M3 4h18v6H3zM3 14h18v6H3zM6 7h.2M6 17h.2",
 play:"M7 4l13 8-13 8z",pause:"M8 5v14M16 5v14",stop:"M6 6h12v12H6z",next:"M9 5l7 7-7 7",
 link:"M6 18 18 6M7 6h11v11",check:"m5 12 4 4 10-10",
 cycle:"M20 6v5h-5m5 0A8 8 0 0 0 5 7m-1 11v-5h5m-5 0a8 8 0 0 0 15 4",
 back:"M3 10H15a5 5 0 1 1 0 10h-4M3 10l5-5m-5 5 5 5",file:"M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h6",
 warn:"M3 20 12 4l9 16zM12 10v4m0 3h.1",go:"M4 12h16m-6-6 6 6-6 6"
};
const icon=(k,cls="")=>`<i class="${cls}" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg></i>`;
const dot=(color,glow=false)=>`<span class="dot ${color} ${glow?'glow':''}"></span>`;
const tag=(color,txt)=>`<span class="tag ${color}">${esc(txt)}</span>`;
const btn=(act,txt,ic,cls="",disabled=false)=>`<button data-do="${act}" class="${cls}" ${disabled?"disabled":""}>${ic?icon(ic):""}${esc(txt)}</button>`;
const fmt=(n,d=1)=>n==null?"—":Number(n).toLocaleString("fr-FR",{maximumFractionDigits:d});
const pct=(n)=>n>0&&n<.1?"< 0,1":fmt(n);
const timer=t=>new Date(t*1000).toLocaleTimeString("fr-FR");
const day=t=>new Date(t*1000).toLocaleDateString("fr-FR",{day:"2-digit",month:"2-digit"});
const dur=n=>n>=60?`${Math.floor(n/60)} min ${n%60} s`:`${n} s`;
const now=()=>offline?S.now:Date.now()/1000;
const labels={overview:"Vue d’ensemble",lab:"Tests et correctifs",log:"Journal",settings:"Configuration"};
const names={cpu:"Processeur",ram:"Mémoire",disk:"Disque"};
const colors={cpu:"green",ram:"purple",disk:"blue"};
const level={info:"Information",warning:"Attention",critical:"Critique",ok:"Succès"};
const sep='<span class="sep">·</span>';
let S=null, tab="overview", range=60, visible=new Set(Object.keys(names)), token="", stale=false, fetching=false, busy=false, seq=0, lastChart=null;
const storage=(key,value)=>{
  try{if(value!==undefined)sessionStorage.setItem(key,value);return sessionStorage.getItem(key)||""}
  catch{return ""}
};
if(!offline){
  token=location.hash.slice(1)||storage("vigie");
  if(token){storage("vigie",token);history.replaceState(null,"",location.pathname)}
}
function theme(light){
  document.documentElement.classList.toggle("light",light);
  set("theme",icon(light?"moon":"sun"));storage("light",light?"1":"0");
}
theme(storage("light")==="1");
set("export",icon("export"));
$("export").hidden=offline;
function toast(message){
  $("toast").textContent=message;$("toast").hidden=false;
  clearTimeout(toast.timer);toast.timer=setTimeout(()=>$("toast").hidden=true,4700);
}
function pick(newTab){
  if(!(newTab in labels))return;
  tab=newTab; window.scrollTo({top:0});render();
}
function metric(key,value,detail){
  let limit=S.config[key==="disk"?"disk_pct":key];
  let tone=value>=limit?"warning":colors[key];
  return `<article class="metric"><div class="metricHead">${icon(key,colors[key])}${names[key]}</div>
  <div class="value">${esc(pct(value))}<span class="unit">%</span></div>
  <div class="meta">${esc(detail)}</div>
  <div class="meter" role="meter" aria-label="${names[key]}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${value||0}" title="Seuil à ${limit} %"><div class="${tone}" style="width:${value||0}%"></div></div></article>`;
}
function cards(r){
  const n=S.alerts.length, high=S.alerts.filter(a=>a.level==="critical").length, tone=high?"critical":n?"warning":"ok";
  let detail=high?`${high} critique${high>1?"s":""} · ${n-high} à surveiller`:n?`${n} à surveiller · 0 critique`:"Aucune alerte en cours";
  set("cards",metric("cpu",r.cpu,`${S.host.cores} cœurs logiques · Charge ${fmt(r.load,2)}`)+
    metric("ram",r.ram,`${fmt((r.ram_mb-r.free_mb)/1024,2)} sur ${fmt(r.ram_mb/1024,2)} Gio`)+
    metric("disk",r.disk,`${fmt(r.free_gb)} Gio libres sur ${S.config.disk}`)+
    `<article class="metric severity" role="button" aria-label="Voir les alertes" tabindex="0" data-tab="log"><div class="metricHead">${icon("bell",tone)}Alertes actives${icon("link")}</div>
    <div class="value">${n}</div><div class="meta">${detail}</div><div class="meter segments" aria-hidden="true">${Array.from({length:12},(_,i)=>`<div class="${i<n?'on '+tone:''}"></div>`).join("")}</div></article>`);
}
function legend(){
  set("ranges",[60,300,900].map(n=>`<button data-range="${n}" class="${range===n?"active":""}" aria-pressed="${range===n}">${n/60} min</button>`).join(""));
  set("legend",Object.keys(names).map(k=>`<button data-curve="${k}" aria-pressed="${visible.has(k)}">${dot(colors[k])}${names[k]}</button>`).join(""));
}
function plot(){
  if(!S||tab!=="overview"||!S.rows.length)return;
  const svg=$("chart"),w=svg.clientWidth,h=svg.clientHeight;
  if(w<80)return;
  const input=S.rows, last=input.at(-1), rows=input.filter(r=>r.t>=last.t-range);
  const a=39,b=w-9,top=11,z=h-24, span=Math.max(Math.min(range,last.t-rows[0].t),5);
  const min=last.t-span, keys=[...visible], max=Math.max(...keys.flatMap(k=>rows.map(r=>r[k])));
  const cap=[10,20,40,60,80,100].find(n=>n>=max*1.08)||100;
  const x=t=>+(a+(t-min)/span*(b-a)).toFixed(2), y=v=>+(z-(z-top)*v/cap).toFixed(2);
  const label=(x,y,s,anchor)=>`<text x="${x}" y="${y}" font-family="var(--mono)" font-size="10" text-anchor="${anchor}" fill="var(--faint)">${s}</text>`;
  let html="";
  for(let i=0;i<5;i++){
    let val=i*cap/4, v=y(val);
    html+=`<path d="M${a} ${v} H${b}" stroke="var(--edge)" stroke-dasharray="${i?'3 4':'0'}"/>`+label(a-9,v+3,fmt(val)+" %","end");
  }
  let ticks=w<450?3:5;
  for(let i=0;i<=ticks;i++){
    let t=min+i*span/ticks;
    html+=label(x(t),h-3,timer(t),i===0?"start":i===ticks?"end":"middle");
  }
  for(const k of keys){
    let c=`var(--${colors[k]})`;
    let line=rows.map((r,i)=>`${i?"L":"M"}${x(r.t)} ${y(r[k])}`).join(" ");
    html+=`<defs><linearGradient id="fade-${k}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${c}" stop-opacity="0.19"/><stop offset="100%" stop-color="${c}" stop-opacity="0.01"/></linearGradient></defs>
    <path d="${line} L${b} ${z} H${x(rows[0].t)} Z" fill="url(#fade-${k})"/><path d="${line}" fill="none" stroke="${c}" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${b}" cy="${y(last[k])}" r="3" fill="${c}" stroke="var(--surface)" stroke-width="1.2"/>`;
  }
  if(rows.length===1)html+=label((a+b)/2,(top+z)/2,"Première mesure reçue","middle");
  html+=`<path id="cursor" visibility="hidden" stroke="var(--faint)" stroke-dasharray="3 3" />`;
  if(html!==lastChart){svg.innerHTML=html;lastChart=html;$("tooltip").hidden=true}
  svg.onpointermove=e=>{
    let px=e.clientX-svg.getBoundingClientRect().left;
    let r=rows.reduce((m,p)=>Math.abs(x(p.t)-px)<Math.abs(x(m.t)-px)?p:m,rows[0]);
    const cx=x(r.t),tip=$("tooltip");
    $("cursor").setAttribute("d",`M${cx} ${top} V${z}`);$("cursor").setAttribute("visibility","visible");
    tip.innerHTML=`<time>${timer(r.t)}</time>`+keys.map(k=>`<p><span>${dot(colors[k])} ${names[k]}</span><b>${esc(pct(r[k]))} %</b></p>`).join("");
    tip.hidden=false;tip.style.top="10px";tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,cx+10+(cx>w/2?-20-tip.offsetWidth:0)))+"px";
  };
  svg.onpointerleave=()=>{$("tooltip").hidden=true;if($("cursor"))$("cursor").setAttribute("visibility","hidden")};
}
function intelligence(r){
  const unusual=S.alerts.some(a=>a.key==="host/knn"),prediction=S.forecasts[0];
  const tone=unusual||prediction?"warning":r.ready?"ok":"blue";
  const fraction=r.ready?Math.min(1,r.distance/r.cutoff):1-(r.warmup||0)/21;
  let title=unusual?"Écart inhabituel":r.ready?"Profil habituel":"Apprentissage en cours";
  let txt=r.ready?"Les mesures sont proches du profil appris. Aucune dérive régulière détectée.":`Encore ${r.warmup} mesure${r.warmup>1?"s":""} pour établir le profil. Les seuils restent actifs.`;
  if(r.ready && r.distance>r.cutoff){title="Écart à confirmer";txt="La dernière mesure s’écarte des valeurs habituelles."}
  if(unusual){title="Écart inhabituel";txt="Plusieurs mesures s’écartent du profil récent. Vérifiez la charge en cours."}
  if(prediction){title="Seuil en approche";txt=S.alerts.find(a=>a.key==="host/trend_"+prediction.metric)?.message||"Hausse régulière."}
  const tick=(i,len,radius=98)=>{
    let theta=(155+230*i/48)*Math.PI/180;
    let pos=d=>[120+Math.cos(theta)*d,113+Math.sin(theta)*d].map(v=>v.toFixed(2)).join(" ");
    return `M${pos(radius)} L${pos(radius-len)}`;
  };
  const arc=Array.from({length:49},(_,i)=>`<path d="${tick(i,i%6===0?17:12)}" stroke="${i<Math.round(fraction*49)?"currentColor":"var(--edge)"}" stroke-width="4" stroke-linecap="round"/>`).join("");
  set("analysis",`<div class="gauge"><svg viewBox="0 0 240 162" class="${tone}" aria-hidden="true">${arc}</svg><div class="reading">${r.ready?fmt(r.distance,2):Math.max(0,21-r.warmup)+'<span class="unit">/ 21</span>'}<small>${r.ready?"Distance · seuil "+fmt(r.cutoff,2):"mesures"}</small></div></div>
    <h3 class="${tone}">${esc(title)}</h3><p>${esc(txt)}</p>`);
}
function events(items,compact=false){
  return items.map(e=>`<div class="ev">${dot(e.level)}<div>${esc(e.message)}
    ${compact?"":`<div class="small">${esc(e.detail||level[e.level])}</div>`}</div>
    <time>${compact?"":day(e.t)+" "}${timer(e.t)}</time></div>`).join("")||'<p class="empty">Aucun événement pour ce filtre.</p>';
}
function showBoard(){
  const b=S.board, f=b.data;
  $("board").hidden=false;
  const [col,title]=stale?["warning","Affichage figé"]:b.status==="ok"?["green","En ligne"]:
    b.status==="lost"?["critical","Liaison perdue"]:["warning","En attente"];
  const rows=[
    ["Dernier message valide", f?fmt(b.age)+" s":"—"],
    ["Messages valides",fmt(b.frames)],
    ["Mémoire libre du tas", f?fmt(f.heap/1024,1)+" Kio":"—"],
    ["Temps depuis le démarrage",f?dur(Math.floor(f.uptime_ms/1000)):"—"]
  ];
  const source=b.simulated?"Simulation · "+b.source:f?.test?"USB · scénario de test "+f.test:"USB série";
  $("board").dataset.level=col;
  set("board",`<div class="heading"><h2>ESP32 · ${esc(source)}</h2>${tag(col,title)}</div>
    <div class="tele">${rows.map(([key,v])=>`<div><div class="small">${key}</div><strong>${esc(v)}</strong></div>`).join("")}</div>
    <p class="small">${b.status==="lost"&&f?"Dernières mesures connues. ":""}${esc(b.note||b.source)}</p>`);
}
function boardInfo(){
  const b=S.board;
  return `<div class="guide"><h3>${esc(b.source)}</h3><p>${esc(b.description)}</p>
    <p>Après ${b.deadline} secondes sans nouveau message valide, Vigie signale la perte de liaison. Seule la réception d’un nouveau message valide rétablit l’état normal.</p>
    <p>${b.simulated?"Les données de la carte sont simulées. Les mesures de la machine Linux sont réelles.":"Les données arrivent par USB. Les autres courbes décrivent la machine Linux."}</p></div>`;
}
function boardDetails(){
  const b=S.board, f=b.data;
  const rows=[["Dernière trame valide",f?fmt(b.age)+" s":"—"],["Messages valides",b.frames],
    ["Mémoire libre",f?fmt(f.heap/1024,1)+" Kio":"—"],["Mode",b.simulated?"Simulation":f?.test?"Test USB "+f.test:"USB série"],
    ["Dernier numéro reçu",f?.seq??"—"],["Cause du démarrage (code ESP-IDF)",f?.reset??"—"],
    ["Redémarrages possibles",b.restarts],["Trames illisibles",b.invalid],["Doublons",b.duplicates]];
  return `<article class="panel"><h2>Réception ESP32</h2><dl>${rows.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></article>
    <article class="panel guide">${boardInfo()}<p>${esc(b.note)}</p></article>`;
}
function systemOnly(){
  if(S.board)return boardInfo();
  return `<div class="guide"><h3>Surveillance système seule</h3><p>Pour tester un logiciel, créez un profil depuis le terminal. Remplacez le chemin et la commande par ceux de votre projet.</p>
    <pre>python3 Vigie.pyz init ~/mon-projet make test
python3 Vigie.pyz watch -c ~/mon-projet/.vigie.json</pre></div>`;
}
function status(){
  let run=S.runs[0],p=S.patch,tone=S.running?"blue":p?"green":!run||run.ok==null?"info":run.ok?"green":"warning";
  let text=S.running?S.phase||"Démarrage…":p?"À examiner":!run?"En attente":run.ok==null?"Interrompu":run.ok?"Tests réussis":run.error?"Bloqué":"Échec";
  let meta=S.running?S.steps.length+" essai(s) terminé(s)":run?timer(run.t)+" · "+fmt(run.ms/1000,2)+" s · "+run.steps.length+" exécution(s)":"Aucun cycle terminé";
  return `<div class="status">${icon("cycle","tile "+tone)}<div><h3>${esc(S.config.name)}</h3><div class="small">${esc(meta)}</div></div>${tag(tone,text)}</div>`;
}
function summary(){
  let run=S.runs[0],p=S.patch;
  if(!S.config.command){set("summary",systemOnly());return}
  let steps=S.running?S.steps:run?.steps||[];
  if(p&&!S.running&&!steps.some(r=>r.label==="Confirmation")){
    steps=S.runs.find(r=>r.steps.some(s=>s.label==="Confirmation"))?.steps||steps;
  }
  let flow=steps.map((r,i)=>{
    const label=i===0?"Initial":r.label==="Confirmation"?"Contrôle":r.value??i;
    return `<div class="stage ${r.ok?"green":"warning"}" title="${esc(r.label+(r.value!==null?" · "+r.value:"")+(r.ok?" · Succès":" · Échec"))}"><span></span><small>${esc(label)}</small></div>`;
  }).join("");
  let note=S.running?"Tests dans une copie du projet…":p?(S.demo?`File de ${p.previous} à ${p.proposed} trames · aucune perte au test final`:p.note):run?.note||"En attente du prochain cycle.";
  let link=p?"Examiner le correctif":"Voir les essais";
  set("summary",status()+`<div class="flow">${flow}</div><div class="callout"><p class="small">${esc(note)}</p><button class="text" data-tab="lab">${link} ${icon("go")}</button></div>`);
}
function diff(text){
  return `<pre class="diff">${text.split("\n").map(l=>`<span class="${l.startsWith("+++")||l.startsWith("---")?"":l[0]==="+"?"green":l[0]==="-"?"red":l[0]==="@"?"blue":""}">${esc(l)}</span>`).join("")}</pre>`;
}
function review(){
  let p=S.patch,u=S.undo,html="";
  if(p){
    html+=`<article class="panel"><div class="heading"><h2>Modification proposée · <code>${esc(p.file)}</code></h2>${tag("green","2 validations")}</div>
      <p>${esc(p.note)} ${S.demo?"Le banc simule des rafales de trames. Le score pénalise chaque perte de 1 000 points et ajoute la capacité de la file.":""}</p>
      ${p.score!=null?`<div class="small">Score à minimiser &nbsp; <b>${fmt(p.base_score,4)} → ${fmt(p.score,4)}</b></div>`:""}
      ${diff(p.diff)}
      <p>${offline?"Ce rapport conserve le résultat du test. Les actions sur le projet se font depuis l’agent.":S.demo?"Le changement concerne uniquement le banc temporaire.":"Vérifiez le diff et les sorties des tests. La validation remplacera ce fichier et lancera un nouveau cycle."}</p>
      ${offline?"":`<div class="row">${btn("apply","Appliquer et retester","check","primary",S.running)}${btn("reject","Écarter","","",S.running)}${btn("diff","Exporter le diff","export","plain")}</div>`}</article>`;
  }
  if(u){
    html+=`<article class="panel"><div class="heading"><h2>Sauvegarde · <code>${esc(u.file)}</code></h2>
      ${offline?"":btn("rollback","Restaurer","back","",S.running)}</div><p>La version précédente est conservée jusqu’au prochain changement accepté.</p></article>`;
  }
  set("review",html);
}
function details(){
  let id=$("runSelect").value;
  let live=id==="live"&&S.running;
  let run=S.runs.find(r=>r.id===id)||S.runs[0];
  let steps=live?S.steps:run?.steps||[];
  const line=`<summary class="headRow"><span>Étape</span><span>Valeur</span><span>Score</span><span>Durée</span><span>Résultat</span><span></span></summary>`;
  let html=steps.map((r,i)=>`<details class="step" data-index="${i}"><summary><span>${esc(r.label)}</span><span>${esc(r.value??"—")}</span><span>${fmt(r.score,3)}</span><span>${r.ms} ms</span>${tag(r.ok?"ok":"warning",r.ok?"Réussi":"Échec")}${icon("next")}</summary><pre>${esc(r.output||r.reason||"Aucune sortie")}\n\nCode de retour : ${r.rc} ${esc(r.reason)}</pre></details>`).join("");
  const note=live?S.phase:run?.note;
  set("steps",(note?`<p class="small">${esc(note)}</p>`:"")+(steps.length?line+html:'<p class="empty">Aucun essai à afficher.</p>'));
}
function lab(){
  if(S.board){
    $("runs").hidden=true;
    set("labInfo",boardDetails());
    return;
  }
  if(!S.config.command){set("labInfo",`<article class="panel">${systemOnly()}</article>`);$("runs").hidden=true;return}
  $("runs").hidden=false;
  set("labInfo",`<article class="panel">${status()}<p class="small">${esc(S.config.project)} · <code>${esc(S.config.command)}</code></p></article>`);
  review();
  let select=$("runSelect"),before=select.value;
  let options=(S.running?'<option value="live">Cycle en cours</option>':"")+S.runs.map((r,i)=>`<option value="${r.id}">${i===0?"Dernier cycle":"Cycle précédent"} · ${timer(r.t)}</option>`).join("");
  const keep=select.dataset.first===S.runs[0]?.id&&before&&!S.running;
  set("runSelect",options);
  if(keep&&S.runs.some(r=>r.id===before))select.value=before;
  select.dataset.first=S.runs[0]?.id||"";
  select.hidden=!options;details();
}
function logs(){
  set("count",tag(S.alerts.length?"warning":"green",S.alerts.length+" en cours"));
  let hints={"board/offline":S.demo?"Scénario simulé, reprise automatique.":"Vérifiez le port USB et la progression du firmware.",
    "board/invalid":"Vérifiez le format VIGIE1 et la vitesse du port série.",
    "board/heap":"Vérifiez les allocations et la limite de mémoire libre.",
    "host/cpu":"Vérifiez les processus qui consomment du temps CPU.",
    "host/ram":"Comparez la mémoire disponible avec la consommation des processus.",
    "host/disk":"Vérifiez la croissance des journaux et des artefacts de compilation.",
    "host/rss":"Vérifiez la mémoire résidente du processus à charge comparable.",
    "host/down":"Contrôlez le démarrage du service et le nom indiqué dans le profil.",
    "host/errors":"Vérifiez les nouvelles lignes du journal sur la machine.",
    "host/knn":"Comparez la courbe au moment du lancement des tests.",
    "test/failed":S.patch?"Un correctif a passé les essais. Il reste à le valider.":"Ouvrez les sorties des essais pour localiser la cause."};
  let alerts=S.alerts.map(a=>`<div class="ev">${dot(a.level)}<div>${esc(a.message)}<div class="small">${esc(hints[a.key]||level[a.level])}</div>${a.key.startsWith("test/")?'<button class="text" data-tab="lab">Voir les tests →</button>':""}</div><time>${timer(a.t)}</time></div>`).join("");
  set("issues",alerts||'<p class="empty">Aucune alerte en cours.</p>');
  const q=$("search").value.toLowerCase(), sev=$("severity").value;
  set("records",events(S.events.filter(e=>(!sev||e.level===sev)&&(e.message+" "+e.detail).toLowerCase().includes(q))));
}
function settings(r){
  const c=S.config, t=c.tune, m=c.code;
  const panel=(name,rows)=>`<article class="panel"><h2>${name}</h2><dl>${rows.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></article>`;
  if(S.board){
    const b=S.board;
    set("settings",`<div class="grid">${panel("Liaison ESP32",[
      ["Entrée",b.source],["Protocole","VIGIE1 · JSON"],["Liaison",b.simulated?"Simulation":"115 200 bauds · 8N1"],
      ["Cadence prévue","1 message par seconde"],["Délai de silence",b.deadline+" s"],
      ["Seuil mémoire",b.heap_kib?b.heap_kib+" Kio":"Désactivé"]])}
      ${panel("Seuils Linux",[["Processeur",c.cpu+" %"],["Mémoire",c.ram+" %"],["Disque",c.disk+" · "+c.disk_pct+" %"]])}</div>
      <article class="panel guide"><h2>Détection des anomalies</h2>
      <p>Le modèle k-NN analyse uniquement les ressources Linux. Sur la carte, trois mesures consécutives sous le seuil de mémoire libre déclenchent une alerte. Elle prend fin à 110 % du seuil.</p>
      <p>Pour régler le seuil au lancement, utilisez <code>--heap-kib 32</code>. La valeur 0 désactive cette alerte.</p></article>`);
    return;
  }
  set("settings",`<div class="grid">${panel("Surveillance",[
    ["Profil",c.name],["Échantillonnage",dur(c.sample_s)],["Seuil processeur",c.cpu+" %"],["Seuil mémoire",c.ram+" %"],["Seuil disque",c.disk+" · "+c.disk_pct+" %"],
    ["Processus",c.process||"Non configuré"],...(c.process?[["Instances",r.processes],["Mémoire RSS",fmt(r.rss)+" Mio"],["Seuil RSS",c.rss_mb?c.rss_mb+" Mio":"Inactif"],["Threads",r.threads]]:[]),
    ["Journal",c.log_file||"Non configuré"],...(c.log_file?[["Erreurs sur la période",r.errors]]:[])])}
    ${panel("Validation",[
      ["Projet",c.project||"Aucun"],["Commande",c.command||"Aucune"],["Intervalle des tests",dur(c.test_every_s)],["Délai par essai",dur(c.timeout_s)],
      ["Environnement",c.sandbox==="copy"?"Copie temporaire":"Bubblewrap"],["Méthode",t?"Optimisation bayésienne":m?"Ollama · "+m.model:"Tests seuls"],
      ...(t||m?[["Cible",(t||m).file],["Essais maximum",(t||m).max_trials]]:[]),...(t?[["Valeurs de "+t.key,t.values.join(", ")]]:[]),["Application","Validation manuelle"]])}</div>
    <article class="panel guide"><h2>Configurer un projet Linux</h2>
    <p>Les commandes et les chemins proviennent du profil JSON local. Pour changer les seuils ou les tests, modifiez le profil dans votre éditeur, puis relancez l’agent.</p>
    <pre>python3 Vigie.pyz init ~/mon-projet make test
python3 Vigie.pyz watch -c ~/mon-projet/.vigie.json</pre>
    <p>Utilisez des projets de confiance. Les tests en mode copie disposent des droits de votre utilisateur. Le mode de correction de code impose Bubblewrap.</p>
    <h3>Fonctionnement du modèle local</h3><p>Le modèle k-NN compare chaque mesure à ses cinq voisines les plus proches. La jauge indique une distance, sans unité. Deux écarts consécutifs déclenchent une alerte. Les projections de saturation utilisent une régression linéaire et restent indicatives.</p></article>`);
}
function render(){
  if(!S)return;
  const r=S.rows.at(-1), c=S.config;
  if(S.board){
    labels.lab="Liaison ESP32";
    $("analysisTitle").textContent="Anomalies Linux";
    $("labTitle").textContent=S.board.simulated?"Scénario du banc":"Supervision série";
  }
  set("nav",Object.keys(labels).map(k=>`<button data-tab="${k}" aria-current="${k===tab?"page":"false"}" class="${k===tab?"active":""}">${icon(k)}${labels[k]}</button>`).join(""));
  for(const k in labels)$(k).hidden=k!==tab;
  $("title").textContent=labels[tab];
  set("mode",(S.demo?tag("purple","Démo"):"")+(offline?" "+tag("blue","Rapport"):""));
  set("live",dot(offline?"info":stale?"critical":"green",true)+(offline?"Hors ligne":stale?"Déconnecté":"Agent actif"));
  set("subtitle",icon("server")+esc(S.host.name)+sep+"Linux "+esc(S.host.kernel)+sep+esc(S.host.arch)+sep+(offline?day(S.now)+" · "+timer(S.now):`Mesure toutes les ${c.sample_s} s`));
  set("actions",offline||!c.command?"":btn(S.paused?"resume":"pause",S.paused?"Reprendre":"Pause",S.paused?"cycle":"pause","",stale)+
    (S.running?btn("cancel","Interrompre","stop","",stale):btn("run","Lancer un cycle","play","primary",stale)));
  $("notice").hidden=!(stale||!r||S.alerts.some(a=>a.level==="critical"));
  if(!$("notice").hidden)$("notice").textContent=stale?"Connexion interrompue. Les mesures affichées sont les dernières reçues.":!r?"Mesures indisponibles. Consultez le journal.":S.alerts.filter(a=>a.level==="critical").map(a=>a.message).join(" · ");
  if(tab==="overview"){
    if(S.board)showBoard();
    if(r){cards(r);legend();plot();intelligence(r)}
    summary();set("recent",events(S.events.slice(0,4),true));
  }
  if(tab==="lab")lab();
  if(tab==="log")logs();
  if(tab==="settings")settings(r||{});
  set("foot",`Vigie ${esc(S.host.version)} &nbsp;·&nbsp; ${offline?"Rapport local":c.command?S.paused?"Tests en pause · surveillance active":S.running?"Cycle en cours":"Prochain cycle dans "+dur(Math.max(0,Math.ceil(S.due-now()))):"Surveillance seule"}`);
}

function save(name,bytes,type){
  let a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([bytes],{type}));a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
}
async function request(path,data){
  const res=await fetch(path,{method:data?"POST":"GET",headers:{"Authorization":"Bearer "+token,
    "Content-Type":"application/json"},body:data?JSON.stringify(data):undefined,cache:"no-store",signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error((await res.json()).error||"La requête a échoué.");
  return res;
}
async function refresh(force=false){
  if(offline||(!force&&fetching))return;
  const id=++seq;fetching=true;
  try{
    const result=await (await request("/state")).json();
    if(id===seq){S=result;stale=false;render()}
  }catch(e){
    if(id!==seq)return;
    stale=true;
    if(S)render();
    else{
      $("notice").textContent="Session indisponible. Ouvrez le lien complet indiqué par Vigie dans le terminal.";
      $("notice").hidden=false;$("overview").hidden=true;set("live",dot("critical")+"Déconnecté");
    }
  }finally{if(id===seq)fetching=false}
}
function confirmAction(title,text,label){
  $("question").textContent=title;$("detail").textContent=text;$("accept").textContent=label;
  const d=$("dialog");d.returnValue="cancel";d.showModal();
  return new Promise(resolve=>d.onclose=()=>resolve(d.returnValue==="yes"));
}
async function action(key){
  if(key==="theme"){theme(!document.documentElement.classList.contains("light"));return}
  if(!S||busy)return;
  busy=true;
  try{
    if(key==="json"){save("vigie.json",JSON.stringify(S,null,2),"application/json");return}
    if(key==="diff"){save("vigie.diff",S.patch.diff+"\n","text/plain");return}
    if(offline)return;
    if(key==="export"){
      let html=await (await request("/report")).text();save("vigie-rapport.html",html,"text/html");return
    }
    const p=key==="rollback"?S.undo:S.patch;
    if(key==="apply"&&!await confirmAction("Appliquer la modification ?",`Le fichier ${p.file} sera remplacé ${S.demo?"dans le banc temporaire":"dans "+S.config.project}. Les tests seront relancés. La sauvegarde précédente sera remplacée.`,"Appliquer"))return;
    if(key==="rollback"&&!await confirmAction("Restaurer la sauvegarde ?",`Le fichier ${p.file} retrouvera sa version précédente. Les tests seront relancés.`,"Restaurer"))return;
    if(key==="reject"&&!await confirmAction("Écarter la proposition ?","Le fichier restera intact. Un cycle manuel permettra de refaire la recherche.","Écarter"))return;
    await request("/action",{action:key,id:p?.id});
    toast(({apply:"Modification appliquée. Nouvelle vérification…",reject:"Proposition écartée.",rollback:"Fichier restauré.",run:"Cycle lancé.",pause:"Tests automatiques en pause. La surveillance continue.",resume:"Tests automatiques réactivés.",cancel:"Interruption demandée."})[key]);
    await refresh(true);
  }catch(e){toast(e.message)}
  finally{busy=false}
}
document.addEventListener("click",e=>{
  const b=e.target.closest("[data-tab],[data-do],[data-range],[data-curve]");if(!b||b.disabled)return;
  const d=b.dataset;
  if(d.tab)pick(d.tab);
  else if(d.do)action(d.do);
  else if(d.range){range=+d.range;legend();plot()}
  else if(d.curve){
    if(visible.has(d.curve)){if(visible.size===1){toast("Gardez au moins une courbe visible.");return}visible.delete(d.curve)}
    else visible.add(d.curve);
    legend();plot();
  }
});
document.addEventListener("keydown",e=>{
  if(e.target.matches('[role="button"][data-tab]')&&["Enter"," "].includes(e.key)){e.preventDefault();e.target.click()}
});
$("search").addEventListener("input",logs);$("severity").addEventListener("change",logs);
$("runSelect").addEventListener("change",details);
new ResizeObserver(plot).observe($("plot"));
if(offline){S=JSON.parse($("snapshot").textContent);render()}
else{
  refresh().then(()=>setInterval(()=>{if(!document.hidden)refresh()},S?.board?1000:1500));
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
}
})();
