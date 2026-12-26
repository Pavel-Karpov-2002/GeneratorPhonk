"""FFmpeg assembly and thumbnail artwork."""
import io,json,subprocess,tempfile,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageStat

def seconds(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',path]))

def join(paths,out,progress):
    # All clips have the same renderer profile. Keep the encoded video intact.
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        manifest=Path(tmp)/'parts.txt'
        manifest.write_text(''.join(f"file '../{p.name}'\n" for p in paths),encoding='utf8')
        total=sum(seconds(p) for p in paths)
        cmd=['ffmpeg','-nostdin','-v','error','-y','-progress','pipe:1','-f','concat','-safe','0','-i',manifest,
             '-map','0:v:0','-map','0:a:0','-c:v','copy','-af','aresample=async=1:first_pts=0','-c:a','aac','-b:a','192k','-movflags','+faststart',out]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
            for line in proc.stdout:
                if line.startswith(b'out_time_us=') and line[12:].strip().isdigit():
                    progress('Объединение клипов',min(99,int(int(line[12:])/10000/total)))
            if proc.wait():raise ValueError('FFmpeg не смог объединить клипы')
        if abs(seconds(out)-total)>.5:raise ValueError('Ошибка проверки длины сборника')

def cover(path,name,genre,aspect,count):
    size=(1080,1920) if aspect=='9:16' else (1920,1080)
    w,h=size
    length=seconds(path)
    frames=[]
    for ratio in (.22,.47,.73):
        data=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-ss',str(length*ratio),'-i',path,'-frames:v','1','-f','image2pipe','-vcodec','png','-'])
        if data:frames.append(ImageOps.fit(Image.open(io.BytesIO(data)).convert('RGB'),size))
    if not frames:raise ValueError('Нет кадра для обложки')
    im=max(frames,key=lambda x:ImageStat.Stat(x.convert('L').resize((120,120))).stddev[0])
    shade=Image.new('L',(1,h))
    shade.putdata([int(230*max(0,(y/h-.37)/.63)**.8) for y in range(h)])
    im.paste((6,4,19),(0,0,w,h),shade.resize(size))
    draw=ImageDraw.Draw(im)
    def font(n):
        for file in ('arialbd.ttf','DejaVuSans-Bold.ttf'):
            try:return ImageFont.truetype(file,n)
            except OSError:pass
        raise ValueError('Установите Arial Bold или DejaVu Sans Bold')
    x=int(.065*w)
    brand='SKIDVEIL'
    draw.rectangle((x,96,x+298,158),fill='#ed2049')
    draw.text((x+19,105),brand,font=font(40),fill='white')
    label=genre.upper()+(f'   /   {count} TRACK MIX' if count>1 else '')
    words=name.upper().split()
    n=175 if w>h else 145
    while n>20:
        f=font(n)
        lines=['']
        for word in words:
            line=(lines[-1]+' '+word).strip()
            if f.getlength(line)>w-2*x and lines[-1]:lines.append(word)
            else:lines[-1]=line
        if max(map(f.getlength,lines))<=w-2*x and len(lines)*n<h*.37:break
        n-=4
    y=int(h*.83)-len(lines)*n
    for line in lines:
        draw.text((x,y),line,font=f,anchor='lt',stroke_width=2,stroke_fill='#170a25',fill='white')
        y+=n
    draw.text((x,y+12),label,font=font(41 if w>h else 32),anchor='lt',fill='#7dfaff')
    out=path.with_suffix('.jpg')
    for quality in (94,87,76,60):
        im.save(out,quality=quality,optimize=True)
        if out.stat().st_size<2000000:return out.name
    raise ValueError('Обложка больше 2 МБ')

def thumbnail(session,video,path,progress):
    if video['aspect']=='9:16':
        for i in range(120):
            r=session.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'processingDetails','id':video['youtube']},timeout=30)
            r.raise_for_status()
            status=r.json()['items'][0]['processingDetails']['processingStatus']
            if status=='succeeded':break
            if status!='processing':raise ValueError('Обработка YouTube остановлена')
            progress('YouTube обрабатывает видео',None)
            time.sleep(10)
        else:raise ValueError('YouTube продолжает обработку')
    r=session.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set',params={'videoId':video['youtube'],'uploadType':'media'},data=path.read_bytes(),headers={'Content-Type':'image/jpeg'},timeout=90)
    r.raise_for_status()
