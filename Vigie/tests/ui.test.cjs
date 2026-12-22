/* Contrôle de la logique de rendu, avec des éléments de document simulés.
   Node.js 18+ facultatif. Aucun navigateur, aucune dépendance npm. */
const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const path=require("node:path");
const cp=require("node:child_process");
const root=path.resolve(__dirname,"..");
const read=f=>fs.readFileSync(path.join(root,"vigie/ui",f),"utf8");
const index=read("index.html");
const run=cp.spawnSync("python3",["-m","vigie","demo","--once"],{encoding:"utf8",cwd:root});
assert.equal(run.status,1,run.stderr);
const demo=JSON.parse(run.stdout);
function simulate(frame,code,offline=true,width=680){
  const tree={}, listeners={}, requests=[];
  function element(){
    return {hidden:false,dataset:{},value:"",innerHTML:"",textContent:"",clientWidth:width,clientHeight:204,
      addEventListener(type,fn){this[type]=fn},
      showModal(){queueMicrotask(()=>{this.returnValue="yes";this.onclose()})}};
  }
  for(const [,id] of frame.matchAll(/ id="([^"]+)"/g))tree[id]=element();
  if(offline){tree.snapshot=element();tree.snapshot.textContent=JSON.stringify(demo)}
  const document={documentElement:{classList:{toggle(){},contains(){return false}}},
    addEventListener:(name,fn)=>listeners[name]=fn,getElementById:id=>tree[id]||null};
  const globals={document,window:{scrollTo(){}},location:{hash:"#test",pathname:"/"},
    ResizeObserver:class{observe(){}},history:{replaceState(){}},clearTimeout(){},setTimeout(){},
    setInterval(){},AbortSignal,fetch:async(url,opt)=>{
      if(url==="/action")requests.push(JSON.parse(opt.body));
      return {ok:true,json:async()=>demo}
    }};
  vm.runInNewContext(code,globals);
  const click=dataset=>listeners.click({target:{closest:()=>({dataset})}});
  return {tree,click,requests};
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function exercise(){
  for(const width of [330,720]){
    const {tree,click}=simulate(index,read("app.js"),true,width);
    assert.match(tree.cards.innerHTML,/Processeur/);
    assert.match(tree.chart.innerHTML,/fade-ram/);
    assert.doesNotMatch(tree.chart.innerHTML,/NaN/);
    assert.match(tree.analysis.innerHTML,/Apprentissage/);
    click({curve:"ram"});assert.doesNotMatch(tree.chart.innerHTML,/fade-ram/);
    click({range:"300"});assert.match(tree.ranges.innerHTML,/data-range="300" class="active"/);
    click({tab:"lab"});assert.equal(tree.overview.hidden,true);
    assert.match(tree.review.innerHTML,/capture.json/);
    assert.doesNotMatch(tree.review.innerHTML,/data-do="apply"/);
    assert.match(tree.steps.innerHTML,/Confirmation/);
    click({tab:"settings"});assert.match(tree.settings.innerHTML,/Optimisation/);
    click({tab:"log"});assert.match(tree.issues.innerHTML,/référence/);
    tree.search.value="inexistant";tree.search.input();assert.match(tree.records.innerHTML,/Aucun/);
  }
  const {tree,click,requests}=simulate(index,read("app.js"),false);
  await tick();
  assert.match(tree.live.innerHTML,/Agent actif/);
  click({tab:"lab"});assert.match(tree.review.innerHTML,/Appliquer/);
  click({do:"apply"});await tick();assert.equal(requests[0].action,"apply");
  assert.equal(requests[0].id,demo.patch.id);
  demo.config.command="";
  demo.patch=null;
  demo.runs=[];
  demo.alerts=[{key:"board/offline",message:"ESP32 · aucun nouveau message valide",level:"critical",t:demo.now}];
  demo.board={status:"lost",frames:8,age:5,invalid:0,duplicates:5,restarts:0,heap_kib:32,deadline:5,
    simulated:true,source:"blocage",description:"Un <test>",note:"<script>",data:{seq:7,uptime_ms:7000,heap:8192,reset:1}};
  for(const width of [330,720]){
    const ui=simulate(index,read("app.js"),true,width);
    assert.match(ui.tree.nav.innerHTML,/Liaison ESP32/);
    assert.match(ui.tree.board.innerHTML,/Liaison perdue/);
    assert.match(ui.tree.board.innerHTML,/Dernières mesures connues/);
    assert.match(ui.tree.board.innerHTML,/8 Kio/);
    assert.match(ui.tree.board.innerHTML,/&lt;script&gt;/);
    assert.match(ui.tree.notice.textContent,/ESP32/);
    assert.match(ui.tree.summary.innerHTML,/Un &lt;test&gt;/);
    ui.click({tab:"lab"});
    assert.equal(ui.tree.runs.hidden,true);
    assert.match(ui.tree.labInfo.innerHTML,/Doublons/);
    ui.click({tab:"log"});
    assert.match(ui.tree.issues.innerHTML,/Scénario simulé/);
    ui.click({tab:"settings"});
    assert.match(ui.tree.settings.innerHTML,/32 Kio/);
    assert.match(ui.tree.settings.innerHTML,/Seuils Linux/);
  }
  demo.demo=false;
  demo.alerts=[];
  Object.assign(demo.board,{data:null,source:"/dev/ttyUSB0",note:"",simulated:false,status:"wait"});
  const usb=simulate(index,read("app.js"),false);
  await tick();
  assert.match(usb.tree.board.innerHTML,/En attente/);
  assert.doesNotMatch(usb.tree.board.innerHTML,/NaN|undefined/);
  demo.board.data={seq:10,uptime_ms:10000,heap:8192,reset:1,test:4};
  demo.board.status="ok";
  const injected=simulate(index,read("app.js"),false);
  await tick();
  assert.match(injected.tree.board.innerHTML,/USB · scénario de test 4/);
  assert.match(injected.tree.board.innerHTML,/En ligne/);
  console.log("OK · rendu des 4 onglets, filtres, courbes, validation, lecture seule et banc ESP32.");
}
exercise().catch(error=>{console.error(error);process.exitCode=1;});
