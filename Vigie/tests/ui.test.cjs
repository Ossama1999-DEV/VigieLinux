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
  console.log("OK · rendu des 4 onglets, filtres, courbes, validation et lecture seule.");
}
exercise().catch(error=>{console.error(error);process.exitCode=1;});
