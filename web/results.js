'use strict';
let estimationBusy=false,estimateKey='',estimateQueued=false,lastJob=null,historyItems=[],previewId=null,deleteId=null,curveVersion=0,lastEstimate=null,currentPreview=null;
const fmtTime=n=>{if(!Number.isFinite(n))return '—';n=Math.max(0,Math.round(n));if(n<60)return t('seconds',{n});if(n<3600)return t('minutesSeconds',{m:Math.floor(n/60),s:n%60});return t('hoursMinutes',{h:Math.floor(n/3600),m:Math.floor(n%3600/60)});};
const fmtRange=range=>range?`${fmtTime(range[0])} – ${fmtTime(range[1])}`:t('calibrating');
const fmtDate=s=>s?new Date(s).toLocaleString(getLanguage(),{hour12:false,calendar:'gregory',numberingSystem:'latn'}):'—';
const num=n=>n==null?'—':Number(n).toLocaleString(getLanguage(),{numberingSystem:'latn'});
const hz=n=>Number.isFinite(n)?n.toFixed(4):'—';
const pFormat=n=>n==null?'—':n===0?'0':n<.001?n.toExponential(2):n.toPrecision(3);
const post=(path,body)=>api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});

async function requestEstimate(force=false){
 if(busy)return;
 let body,key;try{body=config();key=JSON.stringify(body);}catch(e){$('estimate-view').textContent=e.message;return;}
 if(estimationBusy){estimateQueued=true;return;}if(!force&&key===estimateKey)return;
 estimationBusy=true;lastEstimate=null;estimateKey=key;$('quit').disabled=true;$('run').disabled=true;$('estimate-button').disabled=true;
 $('estimate-view').innerHTML='<span class="spin"></span>'+t('benchmarking');
 try{
  const started=await post('/api/estimate',{config:body,refresh:force});let response;
  do{await new Promise(resolve=>setTimeout(resolve,700));response=await api('/api/estimate');}while(response.id===started.id&&response.state==='running');
  if(response.id!==started.id)throw Error(t('estimateChanged'));
  if(response.state!=='finished')throw Error(response.error?tr(response.error):t('operationError'));
  if(JSON.stringify(config())!==key){estimateQueued=true;return;}
  lastEstimate=response.value;renderEstimate(lastEstimate);
 }catch(e){estimateKey='';$('estimate-view').textContent=t('estimateUnavailable',{detail:e.message});}
 finally{estimationBusy=false;$('quit').disabled=busy||uploading;$('run').disabled=busy;$('estimate-button').disabled=false;if(estimateQueued){estimateQueued=false;requestEstimate();}}
}
$('estimate-button').onclick=()=>requestEstimate(true);
$('settings-page').addEventListener('change',event=>{if(event.target.id!=='run-name')requestEstimate();});
function renderLive(job){
 lastJob=job;$('view-current').hidden=!job.result||job.state==='running';
 if(job.state!=='running'){$('live-eta').innerHTML='';return;}
 const p=job.progress||{},g=(job.estimate||{}).groups||[];
 const index=g.findIndex(x=>x.name===p.group),previous=index<0?0:g.slice(0,index).reduce((s,x)=>s+x.records,0);
 const fraction=p.phase==='foi'?100:job.estimate?Math.min(100,100*(previous+(p.complete||0))/job.estimate.records):0;
 $('live-eta').innerHTML=`<div class="eta-row"><span>${t('timeElapsed')} <b>${fmtTime(job.elapsedSeconds)}</b></span><span>${t('timeRemaining')} <b>${job.remainingSeconds?fmtRange(job.remainingSeconds):t('calculating')}</b></span></div><div class="progress-track"><span style="width:${fraction}%"></span></div><small>${p.phase==='foi'?t('foiPhase'):p.group?t('curveProgress',{group:escapeHtml(p.group),done:num(p.complete),total:num(p.total)}):t('preprocessing')} · ${escapeHtml(job.etaSource?tr(job.etaSource):t('etaInitial'))}</small>`;
}
$('view-current').onclick=()=>lastJob?.id&&openPreview(lastJob.id);
async function refreshHistory(){
 try{historyItems=await api('/api/runs');$('history-error').textContent='';
 $('history-rows').innerHTML=historyItems.length?historyItems.map(item=>{const s=item.summary||{};return `<tr><td><div class="history-name">${escapeHtml(item.name)}</div><div class="history-time">${fmtDate(item.createdAt)}</div></td><td><span class="state-pill ${escapeHtml(item.state)}">${stateLabel(item.state)}</span></td><td>${t('groupsCount',{n:num(s.groups??item.parameters?.groups?.length)})}<br><small>${t('curvesCount',{n:num(s.records)})}</small></td><td>${fmtTime(s.elapsedSeconds)}</td><td><div class="tools"><button data-view="${item.id}">${item.result?t('viewResult'):t('viewProgress')}</button><button class="quiet danger" data-delete="${item.id}" ${item.state==='running'?'disabled':''}>${t('delete')}</button></div></td></tr>`;}).join(''):`<tr><td colspan="5" class="empty-state">${t('emptyHistory')}</td></tr>`;
 }catch(e){$('history-error').textContent=e.message;}
}
function showHistory(){ $('workflow').hidden=true;$('history-page').hidden=false;refreshHistory(); }
$('show-history').onclick=showHistory;$('refresh-history').onclick=refreshHistory;
$('new-analysis').onclick=()=>{$('history-page').hidden=true;$('workflow').hidden=false;showStep(busy?2:0);};
const historyTimer=setInterval(()=>{const page=$('history-page');if(!page){clearInterval(historyTimer);return;}if(!page.hidden)refreshHistory();},5000);
$('history-rows').onclick=event=>{const b=event.target.closest('button');if(!b)return;if(b.dataset.view)openPreview(b.dataset.view);if(b.dataset.delete){deleteId=b.dataset.delete;$('delete-name').textContent=historyItems.find(x=>x.id===deleteId)?.name||'';$('delete-error').textContent='';$('delete-dialog').showModal();}};
$('cancel-delete').onclick=()=>$('delete-dialog').close();
$('confirm-delete').onclick=async()=>{const b=$('confirm-delete');b.disabled=true;try{await post('/api/delete',{id:deleteId});$('delete-dialog').close();if(previewId===deleteId)$('preview-dialog').close();if(lastJob?.id===deleteId)renderJob({state:'idle',lines:[],result:null});await refreshHistory();}catch(e){$('delete-error').textContent=e.message;}finally{b.disabled=false;}};
$('close-preview').onclick=()=>$('preview-dialog').close();
$('download-result').onclick=async()=>{try{const res=await fetch('/api/export/'+previewId,{headers:{'X-Local-Token':TOKEN}});if(!res.ok)throw Error(tr((await res.json()).error));const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download=(res.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/)?.[1]||'result.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);}catch(e){$('preview-subtitle').textContent=e.message;}};
const table=(headers,rows)=>`<div class="table-scroll"><table class="review"><thead><tr>${headers.map(h=>`<th>${escapeHtml(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(value=>`<td>${escapeHtml(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

function lineChart(frequency,values,{label='IBC',min=0,max=1,threshold=null,color='#07898c'}={}){
 const points=frequency.map((f,i)=>[f,values[i]]).filter(p=>Number.isFinite(p[0])&&p[0]>0).sort((a,b)=>a[0]-b[0]);
 if(points.length<2)return `<div class="empty-state">${t('fewPoints')}</div>`;
 const W=1000,H=290,L=64,R=20,T=24,B=45,lo=Math.log10(points[0][0]),hi=Math.log10(points.at(-1)[0]);
 const X=f=>L+(Math.log10(f)-lo)/(hi-lo||1)*(W-L-R),Y=v=>H-B-(v-min)/(max-min||1)*(H-T-B);
 let grid='',path='',connected=false;
 for(let i=0;i<5;i++){const value=min+(max-min)*i/4,y=Y(value);grid+=`<line x1="${L}" y1="${y}" x2="${W-R}" y2="${y}" stroke="#e5ecef"/><text x="${L-10}" y="${y+4}" text-anchor="end">${Number(value.toFixed(2))}</text>`;}
 for(let i=0;i<6;i++){const f=10**(lo+(hi-lo)*i/5),x=X(f);grid+=`<line x1="${x}" y1="${T}" x2="${x}" y2="${H-B}" stroke="#eef2f4"/><text x="${x}" y="${H-B+22}" text-anchor="middle">${f.toFixed(f<.1?3:2)}</text>`;}
 for(const [f,v] of points){if(v==null||!Number.isFinite(v)){connected=false;continue;}path+=`${connected?'L':'M'}${X(f).toFixed(2)},${Y(v).toFixed(2)} `;connected=true;}
 const dots=points.filter(p=>p[1]!=null&&Number.isFinite(p[1])).map(([f,v])=>`<circle cx="${X(f)}" cy="${Y(v)}" r="3" fill="transparent"><title>${hz(f)} Hz · ${label}: ${v.toPrecision(6)}</title></circle>`).join('');
 return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escapeHtml(t('frequencyCurve',{label}))}">${grid}${threshold!==null?`<line x1="${L}" y1="${Y(threshold)}" x2="${W-R}" y2="${Y(threshold)}" stroke="#d99134" stroke-dasharray="6 4"/>`:''}<path d="${path}" fill="none" stroke="${color}" stroke-width="2"/>${dots}<text class="axis-title" x="${L}" y="15">${escapeHtml(label)}</text><text class="axis-title" x="${W/2}" y="${H-3}" text-anchor="middle">${t('frequencyAxis')}</text></svg>`;
}
function bandChart(foi){
 const bands=foi.detectedBands||[],frequency=[...(foi.frequency||[]),...bands.flatMap(b=>[b.frequencyMinHz,b.frequencyMaxHz])].filter(v=>v>0&&Number.isFinite(v));
 if(!bands.length)return `<div class="empty-state">${t('noBands')}</div>`;
 const lo=Math.log10(Math.min(...frequency)),hi=Math.log10(Math.max(...frequency)),x=f=>130+(Math.log10(f)-lo)/(hi-lo||1)*650;
 const colors=['#1684db','#17a464','#d98b16','#8653d1','#109b9d'];
 return `<svg viewBox="0 0 1000 ${bands.length*38+45}" role="img" aria-label="${t('bandGraph')}">${bands.map((b,i)=>`<text x="8" y="${i*38+26}">${t('bandNumber',{n:i+1})}</text><rect x="130" y="${i*38+12}" width="650" height="18" rx="4" fill="#f0f4f7"/><rect x="${x(b.frequencyMinHz)}" y="${i*38+16}" width="${Math.max(2,x(b.frequencyMaxHz)-x(b.frequencyMinHz))}" height="10" rx="3" fill="${colors[i%colors.length]}"/><text x="795" y="${i*38+26}">${hz(b.frequencyMinHz)} – ${hz(b.frequencyMaxHz)} Hz</text>`).join('')}<text x="130" y="${bands.length*38+25}">${hz(10**lo)} Hz</text><text x="780" y="${bands.length*38+25}" text-anchor="end">${hz(10**hi)} Hz</text><text x="455" y="${bands.length*38+25}" text-anchor="middle">${t('logFrequency')}</text></svg>`;
}
async function openPreview(id){
 const preserved=currentPreview?.run?.id===id?readCurveSelection():null;
 previewId=id;$('preview-title').textContent=t('loadingResult');$('preview-subtitle').textContent='';$('preview-body').innerHTML='';$('download-result').disabled=true;
 if(!$('preview-dialog').open)$('preview-dialog').showModal();
 try{
  const run=await api('/api/runs/'+id);if(previewId!==id)return;
  $('preview-title').textContent=run.name;$('preview-subtitle').textContent=`${fmtDate(run.createdAt)} · ${stateLabel(run.state)}`;
  if(!run.result){$('preview-body').innerHTML=`<div class="note">${run.state==='running'?t('resultRunning'):t('noResult')}</div><pre class="log">${escapeHtml((run.lines||[]).join('\n'))}</pre>`;return;}
  const result=await api('/api/results/'+id);if(previewId!==id)return;
  $('download-result').disabled=false;renderPreview(result,id,preserved);
 }catch(e){$('preview-body').textContent=t('resultError',{detail:e.message});}
}
function renderPreview(result,id,selection=null){
 currentPreview=result;
 const foi=result.foi||{},groups=result.groups||[],bands=foi.foiBands||[],detected=foi.detectedBands||[];
 const cards=foi.status==='finished'?[[t('ibcCurves'),result.totalRecordCount],[t('observations'),foi.observationCount],[t('contrasts'),foi.contrastCount],[t('frequencyPoints'),foi.frequencyCount]]:[[t('ibcCurves'),result.totalRecordCount],[t('groupCount'),groups.length],[t('subjectPairs'),groups.reduce((n,g)=>n+(g.connections||[]).length,0)],[t('frequencyPoints'),result.frequencyCount]];
 let html=`<div class="metric-grid">${cards.map(([label,value])=>`<div class="metric"><span>${label}</span><strong>${num(value)}</strong></div>`).join('')}</div>`;
 if(result.error||(result.warnings||[]).length)html+=`<div class="note">${escapeHtml([result.error,...(result.warnings||[])].filter(Boolean).map(tr).join(' · '))}</div>`;
 if(foi.status==='finished'){
  html+=`<section class="result-section"><h3>${t('foiOverview')}</h3><div class="foi-cards">${bands.map(b=>`<article class="foi-card"><h3>${escapeHtml(b.name)}<span class="fraction">${((b.significantFraction||0)*100).toFixed(1)}%</span></h3><small>${hz(b.frequencyMinHz)} – ${hz(b.frequencyMaxHz)} Hz</small><div class="progress-track"><span style="width:${Math.min(100,Math.max(0,(b.significantFraction||0)*100))}%"></span></div><small>${t('bandSummary',{significant:num(b.significantBinCount),total:num(b.binCount),p:pFormat(b.minAdjustedP)})}</small></article>`).join('')}</div></section>`;
  html+=`<section class="result-section"><h3>${t('significantBands')}</h3><div class="chart-shell">${bandChart(foi)}</div></section>`;
  const scores=(foi.pAdjusted||[]).map(v=>v==null?null:v===0?300:Math.min(300,-Math.log10(v)));
  html+=`<section class="result-section"><h3>${t('frequencyStatistics')}</h3><div class="chart-shell">${lineChart(foi.frequency||[],scores,{label:t('logP'),max:Math.max(2,...scores.filter(Number.isFinite)),threshold:-Math.log10(foi.alpha||.05),color:'#7660b0'})}</div><p class="chart-note">${t('pNote',{alpha:foi.alpha||.05})}</p></section>`;
  html+=`<section class="result-section"><h3>${t('foiTable')}</h3>${table([t('name'),t('minimumHz'),t('maximumHz'),t('frequencyPoints'),t('significantPoints'),t('significantFraction'),t('minimumP')],bands.map(b=>[b.name,hz(b.frequencyMinHz),hz(b.frequencyMaxHz),b.binCount,b.significantBinCount,((b.significantFraction||0)*100).toFixed(1)+'%',pFormat(b.minAdjustedP)]))}</section>`;
  html+=`<details><summary>${t('bandDetails',{n:detected.length})}</summary>${table([t('startIndex'),t('endIndex'),t('minimumHz'),t('maximumHz'),t('frequencyPoints')],detected.map(b=>[b.startIndex,b.endIndex,hz(b.frequencyMinHz),hz(b.frequencyMaxHz),b.binCount]))}</details>`;
 }else html+=`<div class="note">${foi.status==='disabled'?t('noFoi'):t('incompleteFoi')}</div>`;
 if(groups.length)html+=`<section class="result-section"><h3>${t('ibcChart')}</h3><div class="curve-controls"><label>Group<select id="chart-group" aria-label="Group">${groups.map((g,i)=>`<option value="${i}">${escapeHtml(g.groupName)}</option>`).join('')}</select></label><label>${t('subjectPairs')}<select id="chart-pair" aria-label="${t('subjectPairs')}"></select></label><label>${t('firstChannel')}<select id="chart-x" aria-label="${t('firstChannel')}"></select></label><label>${t('secondChannel')}<select id="chart-y" aria-label="${t('secondChannel')}"></select></label></div><div id="ibc-chart" class="chart-shell"></div><p class="chart-note">${t('ibcNote')}</p></section>`;
 html+=`<details><summary>${t('parametersFiles')}</summary><p>${t('runDetails',{time:fmtTime(result.elapsedSeconds),hb:result.parameters?.mrs===2?'HbR':result.parameters?.mrs===3?'HbT':'HbO',repetitions:num(result.parameters?.permutations),units:num(foi.unitCount)})}</p><div class="file-map">${table(['Group','Signal',t('file')],groups.flatMap(g=>(g.signals||[]).map(s=>[g.groupName,s.signalName,s.fileName])))}</div><p class="muted">${t('shortChannels',{channels:escapeHtml((groups[0]?.shortChannels||[]).join(', '))})}</p><p class="muted">${t('longChannels',{channels:escapeHtml((groups[0]?.longChannels||[]).join(', '))})}</p></details>`;
 $('preview-body').innerHTML=html;
 if(groups.length){
  function options(){const g=groups[Number($('chart-group').value)];$('chart-pair').innerHTML=(g.connections||[]).map(p=>`<option value="${p.join(',')}">Input_${p[0]} ↔ Input_${p[1]}</option>`).join('');for(const axis of ['x','y'])$('chart-'+axis).innerHTML=g.channels.map(n=>`<option value="${n}">${t('channelNumber',{n})}</option>`).join('');if(selection){for(const name of ['pair','x','y']){const field=$('chart-'+name);if([...field.options].some(o=>o.value===selection[name]))field.value=selection[name];}selection=null;}draw();}
  async function draw(){const version=++curveVersion;try{const [a,b]=$('chart-pair').value.split(',');const query=new URLSearchParams({group:$('chart-group').value,a,b,x:$('chart-x').value,y:$('chart-y').value});$('ibc-chart').textContent=t('loadingCurve');const curve=await api('/api/curve/'+id+'?'+query);if(version!==curveVersion||previewId!==id)return;$('ibc-chart').innerHTML=lineChart(curve.frequency,curve.coherence);}catch(e){if(version===curveVersion&&$('ibc-chart'))$('ibc-chart').textContent=e.message;}}
  if(selection&&[...$('chart-group').options].some(o=>o.value===selection.group))$('chart-group').value=selection.group;
  $('chart-group').onchange=options;for(const axis of ['pair','x','y'])$('chart-'+axis).onchange=draw;options();
 }
}
refreshHistory().then(()=>{if(historyItems.length&&!busy&&step===0)showHistory();});

function renderEstimate(e){
 const d=e.device;
 $('estimate-view').innerHTML=`<div class="estimate-range">${fmtRange([e.lowSeconds,e.highSeconds])}</div><div class="estimate-meta"><span>${t('estimateWork',{groups:e.groups.length,records:num(e.records)})}</span><span>${escapeHtml(d.cpu)}</span><span>${t('deviceMemory',{cores:d.logicalCores,memory:(d.availableMemoryMB/1024).toFixed(1)})}</span></div><div class="estimate-note">${t('estimateNote')} ${e.historySamples?t('historySamples',{n:e.historySamples}):''}</div>`;
}
function readCurveSelection(){
 return Object.fromEntries(['group','pair','x','y'].map(name=>[name,$('chart-'+name)?.value]));
}
window.addEventListener('languagechange',()=>{
 if(lastJob)renderJob(lastJob);
 if(estimationBusy)$('estimate-view').innerHTML='<span class="spin"></span>'+t('benchmarking');
 else if(lastEstimate)renderEstimate(lastEstimate);
 if(!$('history-page').hidden)refreshHistory();
 if(currentPreview&&previewId===currentPreview.run?.id){
  const selection=readCurveSelection();
  $('preview-title').textContent=currentPreview.run.name;
  $('preview-subtitle').textContent=`${fmtDate(currentPreview.run.createdAt)} · ${stateLabel(currentPreview.run.state)}`;
  renderPreview(currentPreview,previewId,selection);
 }
});
