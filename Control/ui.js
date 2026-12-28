const $=id=>document.getElementById(id),mode=document.body.dataset.mode,f=$('form'),el=k=>f.elements.namedItem(k)
document.querySelector('a[href="/'+mode+'"]').className='active'
const css=document.createElement('style')
css.textContent='progress{width:100%;height:12px;accent-color:#fc4059}article progress{display:block;margin:0 0 4px}article small{font-variant-numeric:tabular-nums}article progress:last-of-type{accent-color:#ff8592}'
document.head.append(css)
function summary(){
 const count=Number(el('count').value)
 const can=mode==='control'&&count>1&&el('aspect').value!=='off'
 const mix=can&&el('combine').checked
 if(mode==='control'){
  $('combineRow').hidden=!can
  $('parallelRow').hidden=!can&&el('aspect').value!=='both'
  el('limit').disabled=mix
  el('limit').closest('label').hidden=mix
 }
 const n=mix?(el('aspect').value==='both'?2:1):Math.min(Number(el('limit')?.value)||60,count*({both:2,off:0}[el('aspect').value]??1))
 $('summary').textContent=(mode==='control'?'Треков — '+count+'. ':'')+'Видео — '+n+'.'
 $('schedule').hidden=!$('publish').checked
 el('channel').required=$('publish').checked
 $('go').textContent=$('publish').checked?'Создать и запланировать публикацию':'Добавить в очередь'
}
f.oninput=summary
if(mode==='control'){
 const syncEngine=()=>{
  const online=el('engine').value==='audiogen'
  for(const name of ['form','bass','grit','rhythm'])
   el(name).closest('label').hidden=online||(name==='rhythm'&&el('style').value!=='Brazilian Funk')
 }
 el('engine').onchange=syncEngine
 f.addEventListener('change',syncEngine)
 syncEngine()
}
summary()
function add(parent,tag,text){const e=document.createElement(tag);e.textContent=text;parent.append(e);return e}
function clip(parent,file){
 const link=add(parent,'a',file.includes('9x16')||file.includes('vertical')?'▶ '+(file.startsWith('Exports/')?'9:16':file):'▶ '+(file.startsWith('Exports/')?'16:9':file))
 link.href='/clips/'+file.split('/').map(encodeURIComponent).join('/')
 link.onclick=e=>{e.preventDefault();$('player').hidden=false;$('player').src=link.href;$('player').play();$('player').scrollIntoView({block:'nearest'})}
}
let last='',tempos={}
el('style').onchange=()=>{
 el('bpm').value=el('style').value==='Melodic Phonk'?75:el('style').value==='Brazilian Funk'?110:160
 if(el('style').value==='Melodic Phonk')el('length').value=155
 if($('beatChoice'))$('beatChoice').hidden=el('style').value!=='Brazilian Funk'
}
if(mode==='control'){
function updateLength(){
 const field=f.elements.namedItem('length'),n=Number(field.value),delta=Math.floor(n*15/100)
 field.closest('label').firstChild.textContent='Длина, с (±15%) '+(field.validity.valid?' · '+(n-delta)+'–'+(n+delta):'')
}
f.elements.namedItem('length').addEventListener('input',updateLength)
f.addEventListener('change',updateLength)
updateLength()
 const prev=Number(localStorage.getItem('lastBeat')??-1)
 let seed=Math.floor(Math.random()*999954)
 if(seed%6===prev)seed++
 el('seed').value=seed
}
const selected=new Map()
css.textContent+='.releaseTabs{display:flex;gap:6px;overflow-x:auto;max-width:100%;padding-bottom:5px}.releaseTabs button,article button{margin:0;width:auto;padding:8px 11px;background:#28292e;white-space:nowrap}.releaseTabs button[aria-selected=true]{background:#602331;box-shadow:inset 0 0 0 1px #ff657a}article .stop{color:#ff95a1}.releaseBody{width:100%;min-width:0;background:#1a1b21;border-radius:10px;padding:14px}.releaseBody p{white-space:pre-wrap;overflow-wrap:anywhere}.releaseBody a{display:inline-block;margin:4px 6px 6px 0}.releaseBody small{display:block;color:#9da5ba}article progress{flex-basis:100%}article{min-width:0}aside{min-width:0}'
function tabs(row,j){
 const entries=[]
 for(const [i,v] of j.videos.entries()){
  const idx=Math.floor((v.order??i)/(j.settings.aspect==='both'?2:1))
  const track=j.tracks?.[idx]
  const title=v.title||track?.title||j.settings.title
  const label=(title.split(' | ')[0])+' · '+(v.aspect|| (v.file.includes('9x16')?'9:16':'16:9'))
  entries.push({key:v.file,label,title,v,track,idx})
 }
 for(const [position,folder] of j.music.entries()){
  const idx=j.musicIndices?.[position]??position
  if(entries.some(e=>e.idx===idx)&&!j.settings.combine)continue
  const track=j.tracks?.[idx]
  const title=track?.title||folder.split('-Original')[0]
  entries.push({key:folder,label:'♫ '+title,title,track,idx})
 }
 if(!entries.length)return
 const strip=add(row,'div','')
 strip.className='releaseTabs';strip.setAttribute('role','tablist')
 const body=add(row,'div','');body.className='releaseBody';body.setAttribute('role','tabpanel')
 function pick(entry){
  selected.set(j.id,entry.key)
  for(const node of strip.children)node.setAttribute('aria-selected',String(node.dataset.key===entry.key))
  const {title,track,idx,v}=entry
  body.replaceChildren()
  add(body,'strong',title)
  add(body,'small',[j.settings.style,j.settings.bpm+' BPM',v?.aspect||'',v&&j.settings.combine?'Сборник':j.durations?.[idx]?j.durations[idx]+' с':'',j.settings.subMode==='constant'?'Постоянный саб-бас':''].filter(Boolean).join(' · '))
  if(v?.local===false)add(body,'small','Локального видео нет')
  else if(v)clip(body,'Exports/'+v.file)
  const folder=j.music[j.musicIndices?j.musicIndices.indexOf(idx):idx]
  if(folder&&(!v||!j.settings.combine)){
   const url='/Exports/'+encodeURIComponent(folder)+'/Master.'
   const available=j.localAudio?.[folder]??['mp3','wav']
   if(!available.length)add(body,'small','Локального трека нет')
   for(const ext of available)add(body,'a',ext.toUpperCase()).href=url+ext
  }
  if(v?.youtube)add(body,'a','YouTube · '+new Date(v.publishAt).toLocaleString()).href='https://youtu.be/'+encodeURIComponent(v.youtube)
  else if(v&&j.settings.publish)add(body,'small',/^Отменено|Ошибка|Прервано/.test(j.status)?'Отправка не подтверждена':'Ожидает отправки на YouTube')
  add(body,'p',v?.description||track?.description||j.settings.description||'')
  if(v?.tags?.length)add(body,'small','Теги · '+v.tags.join(', '))
 }
 for(const entry of entries){
  const button=add(strip,'button',entry.label)
  button.type='button';button.dataset.key=entry.key;button.setAttribute('role','tab')
  button.onclick=()=>pick(entry)
 }
 pick(entries.find(e=>e.key===selected.get(j.id))||entries[0])
}
async function controlJob(job,action){
 const id=job.id
 if(action==='cancel'&&!confirm('Отменить оставшиеся этапы серии? Готовые файлы сохранятся. Уже начатая отправка может завершиться.'))return
 try{
  const r=await fetch(job.tailWorker?'http://127.0.0.1:51877/job-control':'/job-control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,action})})
  if(!r.ok)throw Error((await r.json()).error)
  await state()
 }catch(err){$('msg').textContent=err.message}
}
function jobRow(j){
 const row=document.createElement('article')
 row.dataset.job=j.id
 const paused=j.control==='pause',cancel=j.control==='cancel'
 const stopped=/^(Ошибка|Прервано|Отменено)/.test(j.status)
 const complete=j.status.startsWith('Готово'),running=!stopped&&!complete
 add(row,'strong',j.settings.title+' • '+(running&&paused?'Пауза':running&&cancel?'Отмена…':j.status))
 if(j.scheduledFor)add(row,'small','Автогенерация · '+new Date(j.scheduledFor).toLocaleString())
 if(j.warning)add(row,'small',j.warning)
 for(const skip of j.skipped||[])add(row,'small','Пропущен №'+(skip.index+1)+' · '+skip.title+' · '+skip.error)
 if(j.publication){
  const u=j.publication
  add(row,'small',u.status+' · принято '+u.count+' из '+u.total+(u.label?' · '+u.label:''))
  if(u.percent!=null){
   const progress=add(row,'progress','');progress.max=100;progress.value=u.percent
   progress.setAttribute('aria-label','Загрузка на YouTube')
  }
 }
 const g=j.progress,overall=complete?100:g?.overall||0
 add(row,'small',(j.settings.engine==='audiogen'?'AudioGen':'Синтез')+' · '+j.settings.bpm+' BPM · '+j.settings.scene+' · '+j.settings.aspect+' · '+overall+'%'+(g?' · '+g.step+' / '+g.total:''))
 const bar=add(row,'progress','');bar.max=100;bar.value=overall
 if(stopped&&g?.label)add(row,'small','Последний этап · '+g.label)
 if(running){
  for(const lane of Object.values(j.lanes||{})){
   add(row,'small',lane.title+' · '+lane.label+(lane.percent==null?'':' · '+lane.percent+'%'))
   const meter=add(row,'progress','');meter.max=100
   if(lane.percent!=null)meter.value=lane.percent
  }
  if(!cancel){
   add(row,'button',paused?'Продолжить':'Пауза').onclick=()=>controlJob(j,paused?'resume':'pause')
   const stop=add(row,'button','Отменить серию');stop.className='stop';stop.onclick=()=>controlJob(j,'cancel')
  }
  if(paused)add(row,'small','Активные запросы и загрузки могут завершиться. Новые этапы ждут продолжения.')
 }
 tabs(row,j)
 return row
}
const previousRows=new Map()
async function state(){
 const d=await (await fetch('/state')).json()
 if(last===JSON.stringify(d))return
 last=JSON.stringify(d)
 tempos=d.tempos||{};const input=$('input'),prev=input.value
 input.replaceChildren(...d.inputs.map(x=>new Option(x,x)))
 if(d.inputs.includes(prev))input.value=prev
 if(!prev&&mode==='video'){input.value=d.inputs.find(x=>x.startsWith('Exports/'))||d.inputs[0];input.onchange()}
 const jobs=$('jobs')
 // A publisher attached to an already running batch has a separate checkpoint.
 // Present its progress and links on the original batch without duplicating clips.
 for(const upload of d.jobs.filter(j=>j.sourceJob)){
  const source=d.jobs.find(j=>j.id===upload.sourceJob)
  if(!source)continue
  const byFile=new Map(upload.videos.map(v=>[v.file,v]))
  source.settings.publish=true
  source.publication={status:upload.status,count:upload.videos.filter(v=>v.youtube).length,
    total:upload.progress?.total||source.settings.count,label:upload.progress?.label,percent:upload.progress?.percent}
  for(const v of source.videos)Object.assign(v,byFile.get(v.file)||{})
  if(upload.warning)source.warning=upload.warning
  d.jobs=d.jobs.filter(j=>j!==upload)
 }
 for(const [id,old] of previousRows)if(!d.jobs.some(j=>j.id===id)){old.row.remove();previousRows.delete(id)}
 for(const [index,j] of d.jobs.entries()){
  const snapshot=JSON.stringify(j)
  let old=previousRows.get(j.id)
  if(old?.snapshot===snapshot)continue
  const row=jobRow(j)
  const scroll=old?.row.querySelector('.releaseTabs')?.scrollLeft||0
  if(old)old.row.replaceWith(row)
  else jobs.insertBefore(row,jobs.children[index]||null)
  if(row.querySelector('.releaseTabs'))row.querySelector('.releaseTabs').scrollLeft=scroll
  previousRows.set(j.id,{row,snapshot})
 }
 if(mode==='video'&&!jobs.querySelector('.library')){
  const library=add(jobs,'div','');library.className='library'
  for(const file of d.files)clip(add(library,'article',''),file)
 }
 if(d.jobs.length)jobs.querySelector('.empty')?.remove()
 if(!d.jobs.length&&!jobs.children.length)add(jobs,'p','Очередь пуста').className='empty'
}
$('input').onchange=()=>{el('bpm').value=Math.min(190,Math.max(60,tempos[$('input').value]||($('input').value.includes('BlackVoltage')?140:$('input').value.includes('NightShift')?160:110)));el('title').value=$('input').value.split('/').pop().replace(/-Original-.+|\.wav$/i,'')}
function settings(){
 const d={...Object.fromEntries(new FormData(f)),mode,parallel:!!el('parallel')?.checked,combine:!!el('combine')?.checked,publish:$('publish').checked}
 if(d.publish){
  d.synthetic=el('synthetic').checked;d.kids=el('kids').checked
 }
 if(d.startAt)d.startAt=new Date(d.startAt).toISOString()
 return d
}
f.onsubmit=async e=>{
 e.preventDefault()
 const d=settings()
 if(d.publish&&!confirm('Запланировать публикацию на канале '+d.channel+'? '+$('summary').textContent+' Задержка '+d.delay+' мин, интервал '+d.interval+' мин.'+(d.startAt?' Не раньше '+new Date(d.startAt).toLocaleString():'' )))return
 $('go').disabled=true
 try{
 const r=await fetch('/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})
 const j=await r.json()
 if(!r.ok)throw Error(j.error)
 $('msg').textContent='Задание добавлено. Оставьте сервер запущенным.'
 if(mode==='control'){
  const next=Number(d.seed)+Number(d.count)
  if(d.style==='Brazilian Funk'&&d.rhythm==='auto')localStorage.setItem('lastBeat',(next-1)%6)
  el('seed').value=next%999960
 } $('publish').checked=false;summary();await state()
 }catch(err){$('msg').textContent=err.message}finally{$('go').disabled=false}
}
state();setInterval(()=>state().catch(()=>$('msg').textContent='Сервер недоступен'),700)

if($('connect')){
 const keys=['channel','startAt','delay','interval','category','description','tags','kids','synthetic']
 const localDate=s=>{
  if(!s)return ''
  const t=new Date(s)
  return new Date(t.getTime()-t.getTimezoneOffset()*60000).toISOString().slice(0,16)
 }
 function fill(k,v){
  const field=el(k)
  if(!field)return
  if(field.type==='checkbox')field.checked=!!v
  else field.value=k==='startAt'?localDate(v):v
 }
 const defaults=Object.fromEntries(keys.map(k=>[k,el(k).type==='checkbox'?el(k).checked:el(k).value]))
 let profiles={},plan=null,saves=Promise.resolve()
 async function api(path,body){
  const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),keepalive:true}:{})
  const data=await r.json()
  if(!r.ok)throw Error(data.error)
  return data
 }
 function restore(){
  const cfg=profiles[el('profile').value]||{}
  for(const k of keys)fill(k,cfg[k]??defaults[k])
  $('account').textContent=cfg.name|| (cfg.channel?'ID канала сохранён':'')
  $('prefStatus').textContent=''
 }
 function remember(){
  const profile=el('profile').value
  const cfg={profile}
  for(const k of keys)cfg[k]=el(k).type==='checkbox'?el(k).checked:el(k).value
  if(cfg.startAt)cfg.startAt=new Date(cfg.startAt).toISOString()
  if(profiles[profile]?.channel===cfg.channel)cfg.name=profiles[profile].name
  profiles[profile]=cfg
  $('prefStatus').textContent='Сохранение…'
  try{localStorage.setItem('skidveil.youtube',JSON.stringify(cfg))}catch{}
  saves=saves.then(()=>api('/preferences',cfg)).then(()=>{
   if(profiles[el('profile').value]===cfg)$('prefStatus').textContent='Настройки YouTube сохранены'
  }).catch(e=>{$('prefStatus').textContent='Не удалось сохранить · '+e.message})
  return saves
 }
 function showPlan(value,error){
  plan=value
  $('pausePlan').hidden=!plan?.enabled
  $('loadPlan').hidden=!plan
  $('savePlan').textContent=plan?.enabled?'Обновить расписание':'Включить по расписанию'
  let status=plan?.enabled?'Следующий запуск · '+new Date(plan.next).toLocaleString():'Автогенерация выключена'
  if(plan?.enabled&&Date.parse(plan.next)<=Date.now())status='Ожидает свободной очереди'
  if(plan){
   const d=plan.settings
   status+=' · '+d.style+' · '+d.count+' тр. · '+d.aspect+(d.publish?' · YouTube '+d.channel:' · без публикации')
   if(plan.last)status+=' · Последний запуск '+new Date(plan.last).toLocaleString()
  }
  $('autoStatus').textContent=error||status
 }
 $('savePlan').onclick=async()=>{
  $('planError').textContent=''
  if(!f.reportValidity())return
  const d=settings()
  if(d.aspect==='off')return $('planError').textContent='Выберите формат видео'
  const first=$('firstRun').value
  if(!first)return $('planError').textContent='Укажите первый запуск'
  const every=Number($('every').value),unit=$('unit').value
  if(!Number.isInteger(every)||every<1)return $('planError').textContent='Укажите целый положительный интервал'
  const warning=d.publish?'Каждая серия будет загружаться на YouTube · '+d.channel:'Без публикации на YouTube'
  const due=Date.parse(first)<=Date.now()?'Первый запуск после освобождения очереди.':'Первый запуск '+new Date(first).toLocaleString()
  if(!confirm([warning,due,'Каждые '+every+' '+$('unit').selectedOptions[0].textContent.toLowerCase(),$('summary').textContent,'Включить автогенерацию?'].join('\n')))return
  $('savePlan').disabled=true
  try{
   const r=await api('/automation',{action:'start',first:new Date(first).toISOString(),every,unit,settings:d})
   showPlan(r.plan)
   $('publish').checked=false;summary()
  }catch(e){$('planError').textContent=e.message}finally{$('savePlan').disabled=false}
 }
 $('pausePlan').onclick=async()=>{
  try{showPlan((await api('/automation',{action:'pause'})).plan)}
  catch(e){$('planError').textContent=e.message}
 }
 $('loadPlan').onclick=()=>{
  const d=plan.settings
  for(const [k,v] of Object.entries(d))fill(k,v)
  $('publish').checked=d.publish
  el('parallel').checked=d.parallel!==false
  el('engine').dispatchEvent(new Event('change',{bubbles:true}))
  el('length').dispatchEvent(new Event('input',{bubbles:true}))
  $('firstRun').value=localDate(plan.first);$('every').value=plan.every;$('unit').value=plan.unit
  $('account').textContent='Параметры из расписания'
  summary()
 }
 $('connect').onclick=async()=>{
  $('loginMeter').hidden=false;el('profile').disabled=true;$('go').disabled=true;$('connect').disabled=true
  $('account').textContent='Ожидаем вход в Google…'
  try{
   const profile=el('profile').value
   await saves
   const result=await api('/channel',{profile})
   el('channel').value=result.channel
   profiles[profile]={name:result.name,channel:result.channel}
   $('account').textContent=result.name;await remember()
  }catch(e){$('account').textContent=e.message}finally{$('loginMeter').hidden=true;el('profile').disabled=false;$('go').disabled=false;$('connect').disabled=false}
 }
 api('/preferences').then(data=>{
  profiles=data.profiles
  let old={}
  try{old=JSON.parse(localStorage.getItem('skidveil.youtube')||'{}')}catch{}
  if(!Object.keys(profiles).length&&old.profile){profiles[old.profile]=old;data.profile=old.profile}
  el('profile').value=data.profile
  restore()
  $('schedule').addEventListener('input',e=>{if(e.target!==el('profile'))remember()})
  el('profile').onchange=()=>{restore();remember()}
  showPlan(data.plan,data.error)
  $('firstRun').value=localDate(data.plan?.first||Date.now()+3600000)
  $('every').value=data.plan?.every||24
  $('unit').value=data.plan?.unit||'hours'
  $('savePlan').disabled=false
  setInterval(async()=>{try{const r=await api('/preferences');showPlan(r.plan,r.error)}catch{}},15000)
 }).catch(e=>{$('planError').textContent=e.message})
}
