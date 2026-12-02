'use strict';
const SUPPORTED_LANGUAGES=['zh-CN','zh-TW','en','ja','th','ko'];
let currentLanguage=SUPPORTED_LANGUAGES.includes(document.documentElement.lang)?document.documentElement.lang:'zh-CN';
let preferenceQueue=Promise.resolve();
function getLanguage(){return currentLanguage;}
function t(key,params={}){
 const template=window.FNIRS_LOCALES[currentLanguage]?.[key]??window.FNIRS_LOCALES.en[key]??key;
 return template.replace(/\{(\w+)\}/g,(_,name)=>String(params[name]??`{${name}}`));
}
function applyTranslations(root=document){
 root.querySelectorAll('[data-i18n]').forEach(el=>{el.textContent=t(el.dataset.i18n);});
 for(const attribute of ['placeholder','title','aria-label']){
  root.querySelectorAll(`[data-i18n-${attribute}]`).forEach(el=>el.setAttribute(attribute,t(el.getAttribute(`data-i18n-${attribute}`))));
 }
 document.title=t('appTitle');
}
const errorAliases={
 '本目录已有分析运行，请等待完成。':'alreadyRunning',
 '分析运行期间不执行设备短测。':'alreadyRunning',
 '设备短测正在进行，请稍候再更新。':'waitBenchmark',
 '分析尚未完成结果保存，不能删除。':'cannotDeleteRunning',
 '此运行尚无可查看的结果文件。':'noResult',
 'Require 0 < minFreq < maxFreq.':'invalidRange',
 'This pipeline requires two wavelengths.':'twoWavelengths',
 'Inputs in a group must have the same sampling rate. Automatic resampling is not performed.':'samplingMismatch',
 'trimSeconds leaves fewer than four samples.':'trimShort',
 'FOI requires selected short AND long channels. Rerun with suitable channels, or disable FOI for IBC-only results.':'foiHint',
 'Invalid input file.':'invalidFileName',
 'Failed to fetch':'connectionLost',
 'NetworkError when attempting to fetch resource.':'connectionLost',
};
const originalMessages=Object.fromEntries(Object.entries(window.FNIRS_LOCALES['zh-CN']).map(([key,value])=>[value,key]));
function tr(message){
 if(!message)return '';
 const value=String(message),key=errorAliases[value]||originalMessages[value];
 if(key)return t(key);
 // Already localized UI errors should not be wrapped a second time.
 if(Object.values(window.FNIRS_LOCALES).some(catalog=>Object.values(catalog).includes(value)))return value;
 const patterns=[
  [/^(.+): 时间序列无效。$/, 'invalidTime','file'],
  [/^(.+): 不支持不规则采样。$/, 'irregularTime','file'],
  [/^无法将 (.+) 移到回收站。请检查文件是否被占用，或此位置是否支持回收站。$/, 'recycleFailed','file'],
  [/^(.+): expected MATLAB v7\.3\/HDF5 .+$/, 'invalidFormat','file'],
  [/^Selected channel exceeds input channel count .+$/, 'channelRange',null],
  [/^maxFreq must be below Nyquist .+$/, 'nyquist',null],
 ];
 for(const [pattern,id,parameter] of patterns){const match=value.match(pattern);if(match)return t(id,parameter?{[parameter]:match[1]}:{});}
 // Keep unknown library/OS diagnostics intact instead of guessing their meaning.
 return t('technicalError',{detail:value});
}
const stateKeys={idle:'idle',running:'stateRunning',finished:'stateFinished',failed:'stateFailed',
 cancelled:'stateCancelled',interrupted:'stateInterrupted',disabled:'stateDisabled',
 not_started:'statePending',not_completed:'statePending'};
function stateLabel(state){return t(stateKeys[state]||'statePending');}
document.getElementById('language-picker').value=currentLanguage;
document.getElementById('language-picker').addEventListener('change',event=>{
 const language=event.target.value;if(!SUPPORTED_LANGUAGES.includes(language))return;
 currentLanguage=language;document.documentElement.lang=language;applyTranslations();
 window.dispatchEvent(new CustomEvent('languagechange'));
 preferenceQueue=preferenceQueue.catch(()=>{}).then(async()=>{
  try{
   const response=await fetch('/api/preferences',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':TOKEN},body:JSON.stringify({language})});
   if(!response.ok)throw Error('preference');
   document.getElementById('language-save-status').hidden=true;
  }catch(error){const label=document.getElementById('language-save-status');if(label){label.hidden=false;label.textContent=t('saveLanguageFailed');}}
 });
});
applyTranslations();
