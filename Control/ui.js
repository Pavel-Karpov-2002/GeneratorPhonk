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
async function state(){
 const d=await (await fetch('/state')).json()
 if(last===JSON.stringify(d))return
 last=JSON.stringify(d)
 tempos=d.tempos||{};const input=$('input'),prev=input.value
 input.replaceChildren(...d.inputs.map(x=>new Option(x,x)))
 if(d.inputs.includes(prev))input.value=prev
 if(!prev&&mode==='video'){input.value=d.inputs.find(x=>x.startsWith('Exports/'))||d.inputs[0];input.onchange()}
 $('jobs').replaceChildren()
 for(const j of d.jobs){
 const row=add($('jobs'),'article','')
 add(row,'strong',j.settings.title+' • '+j.status)
 if(j.durations)add(row,'small',(j.settings.engine==='audiogen'?'AudioGen':'Синтез')+' · '+j.durations.join(' / ')+' с')
 if(j.warning)add(row,'small',j.warning)
 const g=j.progress,complete=j.status==='Готово',stopped=/^(Ошибка|Прервано)/.test(j.status)
 const overall=complete?100:g?.overall||0
 const waiting=!complete&&!stopped&&g?.percent==null&&g?.label?.startsWith('AudioGen')
 add(row,'small',(waiting?'Генерация аудио':'Серия • '+overall+'%')+(g?'   /   Этап '+g.step+' из '+g.total:''))
 const bar=add(row,'progress','');bar.max=100;if(!waiting)bar.value=overall;bar.setAttribute('aria-label','Серия')
 if(stopped&&g?.label)add(row,'small','Последний этап · '+g.label)
 if(!complete&&!stopped){
  add(row,'small',(g?.label||'Ожидание')+(g?.percent!=null?' • '+g.percent+'%':''))
  const stage=add(row,'progress','');stage.max=100;stage.setAttribute('aria-label','Текущий этап')
  if(g?.percent!=null)stage.value=g.percent
 }
 add(row,'small',j.settings.bpm+' BPM / '+(j.settings.scene==='pursuit'?'Неоновая погоня':j.settings.scene==='japan'?'Фонк Япония':j.settings.scene)+' / '+j.settings.aspect)
 for(const name of j.music)add(row,'a','♫ '+name.split('-Original')[0]).href='/Exports/'+encodeURIComponent(name)+'/Master.mp3'
 for(const v of j.videos){
 clip(row,'Exports/'+v.file)
 if(v.cover){
  const link=add(row,'a','Обложка · '+v.aspect)
  link.href='/clips/Exports/'+encodeURIComponent(v.cover)
  link.target='_blank'
  const img=add(link,'img','')
  img.loading='lazy';img.src=link.href;img.alt=v.title
  img.style.cssText='display:block;max-height:180px;max-width:100%;margin-top:6px'
  const details=add(row,'details','')
  add(details,'summary','Описание и теги YouTube')
  add(details,'strong',v.title)
  add(details,'p',v.description).style.whiteSpace='pre-wrap'
  add(details,'small',v.tags.join(', '))
 }
 if(v.youtube)add(row,'a','YouTube • '+new Date(v.publishAt).toLocaleString()).href='https://youtu.be/'+encodeURIComponent(v.youtube)
 }
 }
 if(mode==='video')for(const file of d.files)clip(add($('jobs'),'article',''),file)
 if(!d.jobs.length)add($('jobs'),'p','Очередь пуста')
}
$('input').onchange=()=>{el('bpm').value=Math.min(190,Math.max(60,tempos[$('input').value]||($('input').value.includes('BlackVoltage')?140:$('input').value.includes('NightShift')?160:110)));el('title').value=$('input').value.split('/').pop().replace(/-Original-.+|\.wav$/i,'')}
f.onsubmit=async e=>{
 e.preventDefault()
 const d={...Object.fromEntries(new FormData(f)),mode,combine:!!el('combine')?.checked,publish:$('publish').checked}
 if(d.publish){
  d.synthetic=el('synthetic').checked;d.kids=el('kids').checked
  if(d.startAt)d.startAt=new Date(d.startAt).toISOString()
 }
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
 const keys=['profile','channel','delay','interval','category','description','tags','kids','synthetic']
 function remember(){
  const cfg={}
  for(const k of keys)cfg[k]=el(k).type==='checkbox'?el(k).checked:el(k).value
  localStorage.setItem('skidveil.youtube',JSON.stringify(cfg))
 }
 const cfg=JSON.parse(localStorage.getItem('skidveil.youtube')||'{}')
 for(const k of keys)if(k in cfg)el(k)[el(k).type==='checkbox'?'checked':'value']=cfg[k]
 $('schedule').addEventListener('change',remember)
 el('profile').onchange=()=>{el('channel').value='';$('account').textContent=''}
 $('connect').onclick=async()=>{
  $('loginMeter').hidden=false;el('profile').disabled=true;$('go').disabled=true;$('connect').disabled=true
  $('account').textContent='Ожидаем вход в Google…'
  try{
   const r=await fetch('/channel',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:el('profile').value})})
   const result=await r.json()
   if(!r.ok)throw Error(result.error)
   el('channel').value=result.channel
   $('account').textContent=result.name;remember()
  }catch(e){$('account').textContent=e.message}finally{$('loginMeter').hidden=true;el('profile').disabled=false;$('go').disabled=false;$('connect').disabled=false}
 }
}
