'use strict';
const $=id=>document.getElementById(id);
let groups=[],busy=false,uploading=false,step=0,pollTimer=null;
const uid=()=>crypto.randomUUID();
const escapeHtml=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function message(text=''){ $('message').textContent=text;$('message').style.display=text?'block':'none'; }
async function api(path,options={}){
 const res=await fetch(path,{...options,headers:{'X-Local-Token':TOKEN,...options.headers}});
 const data=await res.json();if(!res.ok)throw Error(data.error?tr(data.error):t('operationError'));return data;
}
function newGroup(name){let i=1;while(groups.some(g=>g.name===`Group_${i}`))i++;return{id:uid(),name:name||`Group_${i}`,files:[null,null]};}
function renderGroups(){
 $('groups').innerHTML=groups.map(g=>`<article class="group" data-id="${g.id}"><div class="group-head"><input class="group-name" aria-label="${t('groupName')}" value="${escapeHtml(g.name)}"><div class="tools"><button data-action="batch">${t('selectFiles')}</button><button data-action="add">${t('addSignal')}</button><button class="quiet danger" data-action="remove-group">${t('deleteGroup')}</button></div></div><table><thead><tr><th>Signal</th><th>${t('localFile')}</th><th></th></tr></thead><tbody>${g.files.map((f,i)=>`<tr><td class="signal">Input_${i+1}</td><td class="filename">${f?escapeHtml(f.name):'<span class="muted">'+t('noFile')+'</span>'}</td><td class="row-tools"><button data-action="pick" data-index="${i}">${f?t('replace'):t('selectFile')}</button><button data-action="up" data-index="${i}" title="${t('moveUp')}" ${i===0?'disabled':''}>↑</button><button data-action="down" data-index="${i}" title="${t('moveDown')}" ${i===g.files.length-1?'disabled':''}>↓</button><button class="quiet danger" data-action="remove" data-index="${i}" title="${t('removeSignal')}">×</button></td></tr>`).join('')}</tbody></table></article>`).join('');
 $('counts').textContent=t('counts',{groups:groups.length,files:groups.reduce((n,g)=>n+g.files.filter(Boolean).length,0)});
 document.querySelectorAll('#files-page button,#files-page input').forEach(el=>{if(busy||uploading)el.disabled=true;});
 $('next').disabled=$('scan').disabled=$('add-group').disabled=busy||uploading;
}
function validateGroups(){
 if(!groups.length)throw Error(t('needGroup'));const names=new Set();
 for(const g of groups){g.name=g.name.trim();if(!g.name||names.has(g.name))throw Error(t('uniqueGroup'));names.add(g.name);
 if(g.files.length<2||g.files.some(f=>!f))throw Error(t('needSignals',{group:g.name}));
 const paths=g.files.map(f=>f.path);if(new Set(paths).size!==paths.length)throw Error(t('duplicateFile',{group:g.name}));}
}
function renderSettings(){
 const count=Math.min(...groups.map(g=>g.files.length));
 const checked=new Set([...document.querySelectorAll('#pairs input:checked')].map(el=>el.value));
 let html='';for(let i=1;i<=count;i++)for(let j=i+1;j<=count;j++)html+=`<label class="pair"><input type="checkbox" value="${i}-${j}" ${checked.has(`${i}-${j}`)?'checked':''}>Input_${i} ↔ Input_${j}</label>`;
 $('pairs').innerHTML=html;togglePairs();
 $('review').innerHTML=groups.flatMap(g=>g.files.map((f,i)=>`<tr><td>${escapeHtml(g.name)}</td><td>Input_${i+1}</td><td>${escapeHtml(f.name)}</td></tr>`)).join('');
}
function showStep(next){
 if(uploading)return;if(busy&&next!==2)return;
 try{if(next===1){validateGroups();renderSettings();}message();step=next;
 ['files-page','settings-page','result-page'].forEach((id,i)=>$(id).hidden=i!==next);
 document.querySelectorAll('[data-step]').forEach(el=>el.classList.toggle('active',Number(el.dataset.step)===next));
 if(next===1&&typeof requestEstimate==='function')requestEstimate();
 }catch(e){message(e.message);}
}
function togglePairs(){ $('pairs').hidden=$('all-pairs').checked; }
function chooseFiles(group,index=null){
 const picker=document.createElement('input');picker.type='file';picker.accept='.nirs,.mat';picker.multiple=index===null;
 picker.onchange=async()=>{
  const selected=[...picker.files];if(!selected.length)return;uploading=true;renderGroups();message(t('importing',{count:selected.length}));
  try{for(const file of selected){
   if(!/\.(nirs|mat)$/i.test(file.name))throw Error(t('fileTypes'));
   if(group.files.some((f,i)=>i!==index&&f&&f.name===file.name))throw Error(t('sameName',{group:group.name,file:file.name}));
   const imported=await api('/api/import',{method:'POST',headers:{'X-Filename':encodeURIComponent(file.name),'Content-Type':'application/octet-stream'},body:file});
   if(index!==null)group.files[index]=imported;else{const empty=group.files.indexOf(null);if(empty>=0)group.files[empty]=imported;else group.files.push(imported);}
  }message();}catch(e){message(e.message);}finally{uploading=false;renderGroups();}
 };picker.click();
}
$('groups').addEventListener('input',e=>{if(e.target.classList.contains('group-name'))groups.find(g=>g.id===e.target.closest('[data-id]').dataset.id).name=e.target.value;});
$('groups').addEventListener('click',e=>{
 const button=e.target.closest('[data-action]');if(!button||busy||uploading)return;
 const group=groups.find(g=>g.id===button.closest('[data-id]').dataset.id),i=Number(button.dataset.index);
 switch(button.dataset.action){
 case'batch':chooseFiles(group);return;case'pick':chooseFiles(group,i);return;case'add':group.files.push(null);break;
 case'remove-group':groups=groups.filter(g=>g!==group);break;case'remove':group.files.splice(i,1);break;
 case'up':[group.files[i-1],group.files[i]]=[group.files[i],group.files[i-1]];break;
 case'down':[group.files[i+1],group.files[i]]=[group.files[i],group.files[i+1]];break;}
 // A changed Input ordering changes the meaning of all explicit pair selections.
 $('pairs').innerHTML='';$('all-pairs').checked=true;renderGroups();
});
$('add-group').onclick=()=>{groups.push(newGroup());renderGroups();};
$('scan').onclick=async()=>{try{const found=await api('/api/input');if(!found.length)throw Error(t('emptyInput'));groups=found.map(g=>({id:uid(),name:g.name==='(input root)'?'Group_1':g.name,files:g.files.map(path=>({path,name:path.split('/').pop()}))}));$('pairs').innerHTML='';$('all-pairs').checked=true;renderGroups();message();}catch(e){message(e.message);}};
$('next').onclick=()=>showStep(1);$('back').onclick=()=>showStep(0);$('edit').onclick=()=>showStep(1);
document.querySelectorAll('[data-step]').forEach(el=>el.onclick=()=>showStep(Number(el.dataset.step)));
$('all-pairs').onchange=togglePairs;
function indices(text){
 if(text.trim().toLowerCase()==='all')return'all';const result=new Set();
 for(const item of text.trim().split(/[,，\s]+/)){if(!/^\d+(-\d+)?$/.test(item))throw Error(t('channelFormat'));const [a,b=a]=item.split('-').map(Number);if(a<1||b<a||b-a>10000)throw Error(t('positiveChannels'));for(let i=a;i<=b;i++)result.add(i);}
 return[...result].sort((a,b)=>a-b);
}
function config(){
 validateGroups();const result={groups:groups.map(g=>({name:g.name,files:g.files.map(f=>f.path)})),channels:indices($('channels').value),foi:$('foi').value==='true'};
 for(const key of ['age','mrs','minFreq','maxFreq','trimSeconds','permutations','seed']){if(!$(key).value.trim())throw Error(t('completeSettings'));result[key]=Number($(key).value);if(!Number.isFinite(result[key]))throw Error(t('validNumbers'));}
 result.connections=$('all-pairs').checked?'all':[...document.querySelectorAll('#pairs input:checked')].map(el=>el.value.split('-').map(Number));
 if(result.age<0||result.trimSeconds<0||result.permutations<0||result.seed<0||!Number.isInteger(result.permutations)||!Number.isInteger(result.seed))throw Error(t('nonnegative'));
 if(!(result.minFreq>0&&result.maxFreq>result.minFreq))throw Error(t('invalidRange'));
 if(Array.isArray(result.connections)&&!result.connections.length)throw Error(t('selectPair'));return result;
}
function renderJob(job){
 busy=job.state==='running';const estimating=typeof estimationBusy!=='undefined'&&estimationBusy;$('run').disabled=busy||estimating;$('edit').disabled=busy;$('quit').disabled=busy||uploading||estimating;
 const states={idle:t('idle'),running:t('runningTitle'),finished:t('finishedTitle'),failed:t('failedTitle')};
 $('status').className='status '+(job.state==='finished'?'success':job.state==='failed'?'error':'');
 $('status').innerHTML=(busy?'<span class="spin"></span>':'')+states[job.state];
 $('result-detail').textContent=job.result?t('resultFile',{file:job.result}):busy?t('localCalculating'):t('idleHint');
 const s=job.summary;$('stats').innerHTML=s?`<div><strong>${s.groups}</strong><small>${t('completedGroups')}</small></div><div><strong>${s.records}</strong><small>${t('ibcCurves')}</small></div><div><strong style="font-size:20px">${escapeHtml(stateLabel(s.foi))}</strong><small>${t('foiStatus')}</small></div>`:'';
 const notes=s?[...(s.warnings||[]),...(s.error?[s.error]:[])]:[];$('warnings').hidden=!notes.length;$('warnings').textContent=notes.map(tr).join('\n');
 $('technical-log').hidden=!job.lines.length;$('log').hidden=!job.lines.length;$('log').textContent=job.lines.join('\n');$('log').scrollTop=$('log').scrollHeight;
 if(typeof renderLive==='function')renderLive(job);
}
async function poll(){try{const job=await api('/api/status');renderJob(job);if(job.state==='running')pollTimer=setTimeout(poll,1000);}catch(e){message(t('connectionLost'));}}
$('run').onclick=async()=>{try{const body=config();$('run').disabled=true;await api('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({config:body,name:$('run-name').value||t('appTitle')})});busy=true;showStep(2);clearTimeout(pollTimer);await poll();}catch(e){$('run').disabled=false;message(e.message);}};
$('open-output').onclick=async()=>{try{await api('/api/open-output',{method:'POST'});}catch(e){message(e.message);}};
$('quit').onclick=async()=>{if(busy||uploading)return;try{await api('/api/quit',{method:'POST'});clearTimeout(pollTimer);document.body.innerHTML=`<main class="wrap"><h1>${t('quitTitle')}</h1><p>${t('quitHint')}</p></main>`;}catch(e){message(e.message);}};
groups.push(newGroup());renderGroups();
api('/api/status').then(job=>{renderJob(job);if(job.state!=='idle'){showStep(2);if(busy)pollTimer=setTimeout(poll,1000);}}).catch(e=>message(e.message));
window.addEventListener('beforeunload',e=>{if(busy||uploading){e.preventDefault();e.returnValue='';}});

window.addEventListener('languagechange',()=>{
 message();renderGroups();if(step===1)renderSettings();
});
