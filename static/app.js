'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const titles={Approval:'Approval check',Simulator:'Conflict simulator',Timeline:'Reality & belief',Graph:'Evidence graph',Review:'Dispute review',Challenge:'Challenge room'};
let spaces=JSON.parse(localStorage.getItem('mesh-spaces')||'[]'), w=localStorage.getItem('mesh-current'), rows=[], page='Simulator', revision=null;
const today=()=>new Date().toISOString().slice(0,10);
const find=id=>rows.find(r=>r.id===id);
const opts=a=>a.map(x=>'<option>'+esc(x)+'</option>').join('');
const label=(name,html,wide=false)=>'<label class="'+(wide?'wide':'')+'">'+name+html+'</label>';
const field=(id,name,value,type='text')=>label(name,'<input required id="'+id+'" type="'+type+'" value="'+esc(value)+'">');
const sel=(id,name,items)=>label(name,'<select id="'+id+'">'+opts(items)+'</select>');
const box=(heading,body)=>'<section class="panel"><h2>'+heading+'</h2>'+body+'</section>';
const tag=x=>'<span class="pill">'+esc(x)+'</span>';
const explain=r=>'<article class="record">'+tag(r.decision)+' <strong>'+esc(r.entity+' · '+r.property+' → '+r.value)+'</strong><p>'+esc(r.excerpt)+'</p><small>'+esc(r.context+' · '+r.source+' · '+r.effective)+'</small></article>';
const empty=t=>'<p class="empty">'+t+'</p>';
function fail(e){$('error').textContent=e.message}
async function req(path,body){
 const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data;
}
const endpoint=tail=>'/studio/'+w+tail;
async function create(demo){const {id}=await req('/studio?demo='+demo,{});spaces.push({id,name:(demo?'Scenario ':'Workspace ')+(spaces.length+1)});localStorage.setItem('mesh-spaces',JSON.stringify(spaces));await openSpace(id)}
async function openSpace(id){w=id;localStorage.setItem('mesh-current',id);rows=await req(endpoint(''));$('space').innerHTML=spaces.map(s=>'<option value="'+esc(s.id)+'">'+esc(s.name)+'</option>').join('');$('space').value=w;render()}
function pending(){return rows.filter(r=>r.decision==='DISPUTED'&&!rows.some(x=>x.review_of===r.id))}
function render(){
 revision=null;$('error').textContent='';$('title').textContent=titles[page];$('status').textContent='● Connected';
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.page===page));
 $('metrics').innerHTML='<div class="metrics"><span>'+rows.length+' journal entries</span><span>'+new Set(rows.map(r=>r.origin)).size+' evidence origins</span><span>'+pending().length+' open disputes</span></div>';
 ({Approval:approvalView,Simulator:sim,Timeline:timeline,Graph:graph,Review:review,Challenge:challenge})[page]();
}
const presets={
 'Completed migration':['production','3.12','migration','direct','Deployment log','Deployment completed. Production runs Python 3.12.'],
 'Conflicting inventory':['production','3.12','observation','direct','Inventory scan','Production inventory reports Python 3.12.'],
 'Staging runtime':['staging','3.12','observation','direct','Staging scan','Staging reports Python 3.12.'],
 'Scheduled migration':['production','3.12','plan','reported','Change calendar','Production upgrade to 3.12 is scheduled.'],
 'Unverified report':['production','3.12','observation','hearsay','Team chat','I heard production runs Python 3.12.'],
 'Independent confirmation':['production','3.10','observation','direct','Runtime probe','An independent production probe reports Python 3.10.'],
 'Refined observation':['production','3.10','refinement','direct','Runtime report','Python 3.10 was checked on the production host.']
};
function linkOptions(list){return list.map(r=>'<option value="'+esc(r.id)+'">'+esc(r.property+' · '+r.value+' · '+r.source)+'</option>').join('')}
function sim(){
 $('view').innerHTML='<div class="grid"><section class="panel"><h2>Incoming claim</h2>'+sel('preset','Scenario',Object.keys(presets))+'<form id="claim"><div class="form">'+field('entity','Entity','Server A')+field('prop','Property','python_version')+field('ctx','Context','production')+field('val','Value','3.12')+field('day','Valid from','2026-11-20','date')+label('Valid until (exclusive)','<input id="until" type="date">')+sel('kind','Claim type',['migration','observation','refinement','plan'])+sel('quality','Evidence quality',['direct','reported','hearsay'])+field('source','Source','Deployment log')+label('Source excerpt','<textarea required id="excerpt"></textarea>',true)+'</div><details><summary>Evidence & relationships</summary><div class="form">'+label('Copied from','<select id="copy"><option value="">Independent source</option>'+linkOptions(rows)+'</select>')+label('Confirms plan','<select id="plan"><option value="">None</option>'+linkOptions(rows.filter(r=>r.decision==='PLANNED'))+'</select>')+label('Depends on (multi-select)','<select multiple id="deps">'+linkOptions(rows)+'</select>')+sel('multi','Property accepts',['One value','Multiple values'])+'</div></details><button class="primary">Preview decision →</button></form></section><div id="preview"></div></div>';
 $('claim').insertAdjacentHTML('beforebegin','<details><summary>Extract from a source document</summary>'+label('Text file','<input type="file" accept=".txt" id="upload">')+label('Original text','<textarea id="raw"></textarea>')+field('documentDate','Document date',today(),'date')+'<button id="extract">Extract with Groq</button></details>');
 $('upload').onchange=async()=>{if($('upload').files[0])$('raw').value=await $('upload').files[0].text()};
 $('extract').onclick=async()=>{const r=await req('/studio-extract',{text:$('raw').value,source:$('source').value,source_date:$('documentDate').value});
 for(const [id,k] of Object.entries({entity:'entity',prop:'property',ctx:'context',val:'value',day:'effective',excerpt:'excerpt',kind:'kind'}))$(id).value=r[k]||'';
 clear()};
 function preset(){const p=presets[$('preset').value];['ctx','val','kind','quality','source','excerpt'].forEach((id,i)=>$(id).value=p[i]);clear()}
 function clear(){
 revision=null;
 const current=rows.filter(r=>r.entity===$('entity').value && r.property===$('prop').value && r.context===$('ctx').value).at(-1);
 $('preview').innerHTML='<section class="panel result"><small>LATEST JOURNAL ENTRY</small><h2>'+esc(current?.value||'No record')+'</h2><p>'+esc(current?current.entity+' · '+current.context:'First claim for this context')+'</p><small>'+esc(current?current.decision+' · '+current.source:'')+'</small></section>'+box('Decision preview',empty('Preview this claim to compare its evidence and trace the decisions it could affect.'));
 }
 $('preset').onchange=preset;preset();$('claim').oninput=clear;
 $('claim').onsubmit=async e=>{e.preventDefault();const c=payload();const r=await req(endpoint('/preview'),c);if(JSON.stringify(c)!==JSON.stringify(payload()))return;
 revision=r.revision;const parents=r.parents.map(find).filter(Boolean);const impacts=r.impact.map(find).filter(Boolean);
 $('preview').innerHTML='<section class="panel result"><small>PREVIEW · UNSAVED</small><h2>'+esc(r.decision)+'</h2><p>'+esc(r.reason)+'</p><p>Confidence '+Math.round(100*r.score)+'% · '+r.corroborating_origins.length+' independent origin(s)</p><details><summary>Score breakdown</summary><p>'+esc(r.score_details.quality)+' evidence · source trust '+Math.round(100*r.trust)+'% · corroboration bonus '+Math.round(100*r.score_details.corroboration_bonus)+' points</p><p>Supporting sources: '+esc(r.score_details.origin_names.join(', ') || 'None')+'</p></details><button id="save">Save decision</button></section>'+box('Evidence comparison',parents.map(explain).join('')+explain({...r,decision:'Incoming'}))+box('Impact preview',impacts.length?impacts.map(explain).join(''):empty('No dependent decisions require review.'));
 $('save').onclick=async()=>{$('save').disabled=true;try{await req(endpoint('/save'),{...c,revision});await openSpace(w);$('status').textContent='✓ Decision saved'}catch(e){fail(e);$('save').disabled=false}};
 };
}
function payload(){return {entity:$('entity').value,property:$('prop').value,context:$('ctx').value,value:$('val').value,effective:$('day').value,until:$('until').value||null,kind:$('kind').value,quality:$('quality').value,source:$('source').value,excerpt:$('excerpt').value,copied_from:$('copy').value||null,confirms:$('plan').value||null,depends_on:[...$('deps').selectedOptions].map(o=>o.value),multiple:$('multi').selectedIndex===1}}
function timeline(){
 const keys=[...new Set(rows.map(r=>JSON.stringify([r.entity,r.property,r.context])))].map(JSON.parse);
 if(!keys.length){$('view').innerHTML=box('Timeline',empty('Save a claim to explore its history.'));return}
 $('view').innerHTML=box('Inspect a memory','<div class="form">'+label('Memory','<select id="scope">'+keys.map((k,i)=>'<option value="'+i+'">'+esc(k.join(' · '))+'</option>').join('')+'</select>')+field('valid','Valid on','2026-11-22','date')+field('known','Evidence known by','2026-11-22','date')+'</div>')+'<div class="grid" id="answers"></div><div id="chron"></div>';
 async function draw(){const [entity,property,context]=keys[Number($('scope').value)];const q=new URLSearchParams({entity,property,context,day:$('valid').value});
 const [now,then]=await Promise.all(['9999-12-31',$('known').value].map(k=>req(endpoint('/answer?'+q+'&known='+k))));
 $('answers').innerHTML=[['Using all evidence',now],['Belief at cutoff',then]].map(([t,r])=>box(t,'<h2>'+esc(r.values.join(' / ')||'Unknown')+'</h2>'+(r.needs_reassessment?tag('Needs reassessment'):'')+r.evidence.map(explain).join('')+r.plans.map(explain).join(''))).join('');
 const events=rows.filter(r=>r.entity===entity&&r.property===property&&r.context===context);
 const dates=[...new Set(events.flatMap(r=>[r.effective,r.recorded.slice(0,10)]))].sort();
 const rail=(caption,prop,fieldId)=>'<div class="rail"><h3>'+caption+'</h3><ol>'+dates.map(d=>{
 const marks=events.filter(r=>r[prop].slice(0,10)===d);
 return marks.length?'<li><button data-field="'+fieldId+'" data-date="'+esc(d)+'"><small>'+esc(d)+'</small><strong>'+esc(marks.map(r=>r.value).join(' / '))+'</strong></button></li>':'';
 }).join('')+'</ol></div>';
 const chart=box('Two clocks',rail('When the claim applies','effective','valid')+rail('When the evidence arrived','recorded','known'));
 $('chron').innerHTML=chart+box('Decision history',rows.filter(r=>r.entity===entity&&r.property===property&&r.context===context).slice().reverse().map(r=>explain(r)+'<p>'+esc(r.reason)+'</p><small>Received '+esc(r.recorded)+' · valid until '+esc(r.until||'open')+'</small>').join(''));
 }
 $('chron').onclick=e=>{const b=e.target.closest('button[data-date]');if(b){$(b.dataset.field).value=b.dataset.date;draw()}};
 ['scope','valid','known'].forEach(id=>$(id).onchange=draw);draw();
}
function graph(){
 if(!rows.length){$('view').innerHTML=box('Evidence graph',empty('Save a claim to create the first node.'));return}
 $('view').innerHTML=box('Explore a claim',label('Focus memory','<select id="focus">'+linkOptions(rows)+'</select>')+'<div id="network"></div><div id="edges"></div>');
 function draw(){const t=find($('focus').value), links=[];
 function edge(type,target,id){links.push({type,target,id})}
 edge('SUPPORTED BY',t.source,null);
 if(t.copied_from)edge('COPIED FROM',find(t.copied_from)?.source,t.copied_from);
 if(t.confirms)edge('CONFIRMS',find(t.confirms)?.value,t.confirms);
 for(const id of t.parents)edge(({DISPUTED:'CONTRADICTS',REPLACE:'SUPERSEDES',MODIFY:'REFINES',DUPLICATE:'CONFIRMS'})[t.decision]||'RELATED TO',find(id)?.value,id);
 for(const id of t.depends_on)edge('DEPENDS ON',find(id)?.property,id);
 for(const r of rows.filter(r=>r.depends_on.includes(t.id)))edge('SUPPORTS',r.property,r.id);
 const h=Math.max(220,links.length*64+30),mid=h/2;
 $('network').innerHTML='<svg role="img" aria-label="Focused evidence graph" class="graph" viewBox="0 0 540 '+h+'"><circle cx="70" cy="'+mid+'" r="13" fill="#214c44"/><text x="12" y="'+(mid+33)+'">'+esc(t.value.slice(0,18))+'</text>'+links.map((l,i)=>{const y=30+i*64;return '<line x1="84" y1="'+mid+'" x2="319" y2="'+y+'"/><g data-node="'+esc(l.id||'')+'"><circle cx="330" cy="'+y+'" r="10" fill="#79a254"/><text x="348" y="'+y+'">'+esc(l.target)+'</text><text x="348" y="'+(y+17)+'">'+esc(l.type)+'</text></g>'}).join('')+'</svg>';
 $('edges').innerHTML=explain(t)+'<p>Original source: '+esc(t.origin)+'</p>'+links.filter(l=>l.id).map(l=>'<button data-node="'+esc(l.id)+'">'+esc(l.type+' · '+l.target)+'</button> ').join('');
 document.querySelectorAll('[data-node]').forEach(n=>n.onclick=()=>{if(n.dataset.node){$('focus').value=n.dataset.node;draw()}});
 }$('focus').onchange=draw;draw()
}
function review(){
 const list=pending();$('view').innerHTML=box('Open disputes',list.length?label('Choose a dispute','<select id="dispute">'+linkOptions(list)+'</select>')+'<div id="case"></div>':empty('No disputes awaiting review. Preview and save a conflicting inventory to open a case.'));
 if(!list.length)return;
 function draw(){const t=find($('dispute').value);$('case').innerHTML=t.parents.map(find).filter(Boolean).map(explain).join('')+explain(t)+'<form id="resolve">'+sel('outcome','Resolution',['Keep prior evidence','Accept incoming claim','Correct context'])+label('Corrected context','<input id="correct">')+label('Evidence for resolution','<textarea id="why" required></textarea>')+'<div class="btns"><button class="primary">Record resolution</button></div></form>';
 $('correct').disabled=true;$('outcome').onchange=()=>{$('correct').disabled=$('outcome').selectedIndex!==2;$('correct').required=!$('correct').disabled};
 $('resolve').onsubmit=async e=>{e.preventDefault();await req(endpoint('/review'),{event:t.id,accept:$('outcome').selectedIndex===1,context:$('outcome').selectedIndex===2?$('correct').value:null,reason:$('why').value});await openSpace(w)};
 }$('dispute').onchange=draw;draw();
}
function challenge(){
 $('view').innerHTML=box('Predict the decision','<p>Use the current workspace as the baseline. Choose a scenario, predict the outcome, then reveal the engine’s decision.</p>'+sel('quiz','Scenario',Object.keys(presets))+sel('guess','Your prediction',['NEW','REPLACE','COEXIST','DISPUTED','MODIFY','PLANNED','REJECT','DUPLICATE'])+'<div class="btns"><button class="primary" id="reveal">Reveal decision</button></div><div id="feedback" aria-live="polite"></div>');
 $('quiz').onchange=$('guess').onchange=()=>$('feedback').innerHTML='';
 $('reveal').onclick=async()=>{const [context,value,kind,quality,source,excerpt]=presets[$('quiz').value];const r=await req(endpoint('/preview'),{context,value,kind,quality,source,excerpt,entity:'Server A',property:'python_version',effective:'2026-11-20'});$('feedback').innerHTML='<hr>'+tag(r.decision)+'<p>'+($('guess').value===r.decision?'Correct. ':'The engine chose '+esc(r.decision)+'. ')+esc(r.reason)+'</p>'};
}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{page=b.dataset.page;render()});
$('fresh').onclick=()=>create(true);$('blank').onclick=()=>create(false);$('space').onchange=()=>openSpace($('space').value);
window.addEventListener('unhandledrejection',e=>fail(e.reason));
(w?openSpace(w):create(true)).catch(fail);
document.querySelector('.workspace').insertAdjacentHTML('beforeend',`
 <details>
  <summary>Journal files</summary>
  <button id="export">Export journal</button>
  <label>Import journal JSON<input id="import" type="file" accept=".json,application/json" aria-describedby="import-status"></label>
  <p id="import-status" role="status" aria-atomic="true"></p>
 </details>
`);
$('export').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='memorymesh-journal.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
$('import').onchange=async event=>{
 const input=event.currentTarget;
 const file=input.files[0];
 if(!file)return;
 const status=$('import-status');
 status.textContent='Importing '+file.name+'…';
 input.disabled=true;
 try{
  let entries;
  try{
   entries=JSON.parse(await file.text());
  }catch(e){
   if (!(e instanceof SyntaxError)) throw e;
   throw new Error('Choose a MemoryMesh journal JSON file. The selected file is not valid JSON.');
  }
  if(!Array.isArray(entries))throw new Error('A journal must contain a JSON array of records.');
  const {id}=await req('/studio-import',{events:entries});
  const name='Imported '+(spaces.length+1);
  spaces.push({id,name});
  localStorage.setItem('mesh-spaces',JSON.stringify(spaces));
  page='Timeline';
  await openSpace(id);
  status.textContent=name+' opened with '+rows.length+' journal '+(rows.length===1?'entry.':'entries.');
 }catch(error){
  status.textContent='Import failed. '+error.message;
 }finally{
  input.value='';
  input.disabled=false;
 }
};

function approvalView(){
 const approvals=rows.filter(r=>r.value.trim().toLowerCase()==='approved');
 const demo='<p><a href="/assets/release-demo.json" download>Download R42 demo journal</a>. Import it under Journal files.</p>';
 $('view').innerHTML=box('Can I rely on this approval?',demo+(approvals.length?
  '<form id="approval-form">'+label('Approval','<select id="approval-id">'+linkOptions(approvals)+'</select>')+field('approval-day','Valid on','2026-11-20','date')+'<button>Check approval</button></form><div id="approval-result" aria-live="polite"></div>':
  empty('This workspace has no approval records.')));
 if(!approvals.length)return;
 $('approval-form').onsubmit=async e=>{
  e.preventDefault();
  const result=$('approval-result');
  try{
   const data=await req(endpoint('/approval/'+encodeURIComponent($('approval-id').value)+'?day='+$('approval-day').value));
   result.innerHTML='<h3>'+esc(data.status)+'</h3>'+data.checks.map(c=>'<article class="record"><strong>'+esc(c.label)+' · '+(c.passed?'Pass':'Review')+'</strong><p>'+esc(c.message)+'</p>'+c.evidence.map(r=>'<p>'+esc(r.source)+' · '+esc(r.excerpt)+'</p>').join('')+'</article>').join('');
  }catch(error){result.textContent=error.message}
 };
}
