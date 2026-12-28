import json,subprocess,threading,re,time


class Sound:
    def __init__(self,cli,folder):
        self.cli,self.folder=cli,folder
        self.seq=0

    def send(self,data):
        self.proc.stdin.write(json.dumps(data).encode()+b'\n')
        self.proc.stdin.flush()

    def request(self,method,params):
        self.seq+=1
        self.send(dict(id=self.seq,method=method,params=params))
        for line in self.proc.stdout:
            msg=json.loads(line)
            if 'method' in msg:
                if 'id' in msg:raise ValueError('Codex запрашивает подтверждение')
                continue
            if msg.get('id')!=self.seq:continue
            if 'error' in msg:
                raise ValueError(f"{method} · {reason(str(msg['error']))} (код {msg['error'].get('code')})")
            return msg['result']
        raise ValueError('Codex завершил соединение')

    def start(self):
        self.proc=subprocess.Popen([self.cli,'app-server'],cwd=self.folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.request('initialize',dict(clientInfo=dict(name='phonk_studio',title='Phonk Studio',version='1.0.0'),capabilities=dict(experimentalApi=True)))
        self.send(dict(method='initialized'))
        self.tid=self.request('thread/start',dict(ephemeral=True,cwd=str(self.folder),sandbox='read-only'))['thread']['id']
        # Wait for the thread's connector inventory before submitting a clip.
        inventory=self.request('mcpServerStatus/list',dict(threadId=self.tid,serverName='codex_apps',
                               connectorId='connector_openai_audiogen',detail='toolsAndAuthOnly'))
        if not any('sound.generate_audio' in server['tools'] for server in inventory['data']):
            raise ValueError('Плагин Sound недоступен. Запрос не отправлен.')

    def call(self,tool,**arguments):
        return self.request('mcpServer/tool/call',dict(threadId=self.tid,server='codex_apps',tool='sound.'+tool,arguments=arguments))

    def close(self):
        if not hasattr(self,'proc'):return
        self.proc.stdin.close()
        try:self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
        self.proc.stdout.close()

BLOCKED='Sound заблокировал фрагмент'
UNCERTAIN='Внутренняя ошибка вызова Sound. Результат не подтверждён'

def skippable(message):
    """Skip a failed take, never resubmit it or consume a series on an account error."""
    if any(s in message for s in ('лимит','авторизации','вход в Codex','недоступен','не отправлен')):
        return False
    return any(s in message for s in (
        BLOCKED,UNCERTAIN,'код -32603','Ошибка транспорта Sound',
        'Тайм-аут подключения Sound','Соединение с Sound закрыто',
        'Ошибка передачи запроса Sound','Sound не подтвердил готовность продолжения',
        'Sound ещё обрабатывает запись'))

def reason(text):
    if any(marker in text.lower() for marker in ('sound blocked this clip','moderation_blocked','content_policy_violation')):
        return BLOCKED
    for code,message in [('timed out','Тайм-аут подключения Sound'),
                         ('timeout','Тайм-аут подключения Sound'),
                         ('connection closed','Соединение с Sound закрыто'),
                         ('transport','Ошибка транспорта Sound'),
                         ('failed to send','Ошибка передачи запроса Sound'),
                         ('resource_exhausted','Sound занят или достигнут лимит'),
                         ('rate_limit','Достигнут лимит запросов'),
                         ('unauthorized','Ошибка авторизации'),
                         ('authentication','Проверьте вход в Codex'),
                         ('duration_exceeded','Sound отклонил длительность'),
                         ('source_state','Sound не принял файл продолжения'),
                         ('unknown tool','Инструмент Sound недоступен'),
                         ('not found','Проверьте установку плагина AudioGen'),
                         ('upload','Не удалось передать файл продолжения')]:
        if code in text.lower():return message
    return UNCERTAIN

def receive(client,tool,args,folder,progress):
    """Submit once. Only a documented unconfirmed receipt allows resuming the same request."""
    start=time.monotonic()
    resumed=checked=False
    task=None
    links={}
    result=client.call(tool,**args)
    while True:
        blocks=result.get('content',[])
        text='\n'.join(b['text'] for b in blocks if b.get('type')=='text')
        receipt=re.search(r'audiogen_[a-zA-Z0-9_-]+',text)
        if receipt and not task:
            task=receipt[0]
            (folder/('receipt-'+str(args['seed'])+'.txt')).write_text(task,encoding='utf8')
        for b in blocks:
            if b.get('type')=='resource_link' and b.get('mimeType') in ('audio/wav','application/octet-stream'):
                links[b['mimeType']]=b
        if len(links)==2:return links
        status=text.lower()
        if reason(text)==BLOCKED:raise ValueError(BLOCKED)
        if 'unconfirmed' in status and task and not resumed and time.monotonic()-start<600:
            resumed=True
            result=client.call(tool,**args,retry_task_id=task)
            continue
        if result.get('isError') or not task:raise ValueError(reason(text))
        if 'pending' in status:
            delay=re.search(r'(?:wait|retry.after|poll.after|in)[^0-9]{0,20}(\d+)',status)
            wait=max(1,int(delay[1])) if delay else 10
            if time.monotonic()-start+wait>960:raise ValueError('Sound ещё обрабатывает запись')
            progress('ожидание Sound')
            time.sleep(wait)
        elif not checked and ('unknown' in status or links):
            checked=True
        elif links:return links
        else:raise ValueError(reason(text))
        result=client.call('get_audio_result',task_id=task)

class Continuation(Sound):
    """Use the Codex tool host for local file parameters on extension calls."""
    def start(self):
        self.proc=subprocess.Popen([self.cli,'exec','--ephemeral','--json','--skip-git-repo-check',
                                    '-s','read-only','-'],cwd=self.folder,stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

    def extend(self,args):
        prompt=('Use the AudioGen skill. This is a continuation of an existing instrumental. '
                'Call Sound extend_audio with exactly this JSON (absolute local source_state). '
                'The host saves the WAV and matching state from the tool events. '
                'Follow the skill for pending receipts. Do not generate a new track or replace a failed call. '
                'Do not print IDs or URLs. Return DONE or a short failure reason.\n'+json.dumps(args))
        self.send_prompt(prompt)
        links={}
        invoked=False
        for line in self.proc.stdout:
            event=json.loads(line)
            item=event.get('item') or {}
            tool=(item.get('tool') or '').split('.')[-1].split('__')[-1]
            if tool=='extend_audio':invoked=True
            if not invoked or tool not in ('extend_audio','get_audio_result'):continue
            if item.get('status')=='in_progress':continue
            result=item.get('result') or {}
            blocks=result.get('content',[])
            text=' '.join(b.get('text','') for b in blocks if b.get('type')=='text')
            receipt=re.search(r'audiogen_[a-zA-Z0-9_-]+',text)
            if receipt:
                (self.folder/('receipt-'+str(args['seed'])+'.txt')).write_text(receipt[0],encoding='utf8')
            if item.get('error') or result.get('isError') or item.get('status')=='failed' or reason(text)==BLOCKED:
                raise ValueError(reason(text+' '+str(item.get('error'))))
            for b in blocks:
                if b.get('type')=='resource_link' and b.get('mimeType') in ('audio/wav','application/octet-stream'):
                    links[b['mimeType']]=b
        if not invoked:raise ValueError('Codex не передал файл продолжения в Sound')
        if not links:raise ValueError('Sound не подтвердил готовность продолжения')
        return links

    def send_prompt(self,prompt):
        self.proc.stdin.write(prompt.encode())
        self.proc.stdin.close()

def request_clip(cli,folder,tool,args,progress,label):
    client=(Continuation if tool=="extend_audio" else Sound)(cli,folder)
    stopped=threading.Event()
    start=time.monotonic()
    phase=['подключение']
    def beat():
        while not stopped.wait(5):
            if time.monotonic()-start>1200:
                if hasattr(client,'proc'):client.proc.kill()
                return
            progress(label+f' · {phase[0]} · {int(time.monotonic()-start)} с',None)
    def stage(value):
        phase[0]=value
        progress(label+' · '+value,None)
    ticker=threading.Thread(target=beat,daemon=True)
    ticker.start()
    try:
        client.start()
        stage('продолжение Sound' if tool=='extend_audio' else 'генерация Sound')
        if tool=='extend_audio':return client.extend(args)
        return receive(client,tool,args,folder,stage)
    finally:
        stopped.set()
        ticker.join()
        client.close()
