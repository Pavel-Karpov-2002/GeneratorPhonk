"""Original 3D duel on a shrine terrace. Blender-side scene and animation."""
from math import sin,cos,pi,tau,sqrt
from pathlib import Path
import json, random

def duel(a,work,count,fps,scene,material,obj,mesh,box,line):
    import bpy
    from mathutils import Vector as Vec
    rng=random.Random(44)
    ink=material('070619')
    body=material('343655')
    violet=material('462146')
    lacquer=material('ad1839')
    fire=material('ff3924',3)
    gold=material('ffc059',3)
    moon=material('ffcf95',2)
    white=material('fff3c9',8)
    steel=material('8189a2')
    crimson=material('ff1540',5)
    blue=material('33dcff',5)
    floor=material('16132a',1,.29)
    floor['kind']=1
    def disk(mat,x,y,z,rx,rz,parent=None):
        pts=[(x+rx*cos(i*tau/56),y,z+rz*sin(i*tau/56)) for i in range(56)]
        return mesh(mat,pts,[tuple(range(56))],parent)
    def oval(mat,pt,size,parent=None):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=10,location=pt)
        o=bpy.context.object
        o.parent=parent
        o.scale=size
        o.data.materials.append(mat)
        return o
    def beam(mat,width,parent=None):
        return box(mat,0,0,.5,width,width,1,parent)
    def place(o,p,q):
        v=Vec(q)-Vec(p)
        o.location=p
        o.scale.z=v.length
        o.rotation_euler=v.to_track_quat('Z','Y').to_euler()
    # Sunset, distant ridges and illuminated shrine.
    box(material('241339'),0,29,8,150,.1,80)
    for i in range(88):
        k=i/88
        col=tuple(int(x+(y-x)*k) for x,y in zip((244,53,71),(36,19,57)))
        box(material(bytes(col).hex()),0,28,i*.27,145,.1,.28)
    disk(moon,0,23,6,4.35,4.35)
    for i in range(45):
        x=rng.uniform(-21,21)
        z=rng.uniform(3,14)
        box(material('ed4b63') if i%2 else violet,x,22,z,rng.uniform(1,7),.02,.04)
    for d,mat in enumerate([material('782147'),material('461635'),material('251027')]):
        for i in range(-19,20):
            x=i*1.6
            h=rng.uniform(1,4)+abs(x)*.16-d*.7
            mesh(mat,[(x-5,18-d,-1),(x,18-d,h),(x+6,18-d,-1)],[(0,1,2)])
    for side in (-1,1):
        for j in range(3):
            x=side*(5.6+j*4.3)
            for k in range(5-j):
                z=.6+k*1.06
                w=1.6-.15*k
                box(ink,x,10,z,w*1.15,1.3,1.3)
                for col in range(-2,3):box(fire,x+col*.25,9.33,z,.105,.04,.34)
                mesh(ink,[(x+dx*w,9.18,z+dz) for dx,dz in [(-1,.74),(-.58,.68),(0,1.1),(.58,.68),(1,.74),(.74,.37),(-.74,.37)]],[tuple(range(7))])
            box(ink,x,10,z+1,.065,.08,2)
    box(floor,0,0,-.055,60,55,.1)
    for i in range(-22,23):box(ink,0,i*.38,.002,32,.012,.005)
    for side in (-1,1):
        x=side*2.7
        box(lacquer,x,5,2.4,.34,.38,4.8)
        box(fire,x-side*.15,4.8,2.4,.026,.03,4.8)
        box(ink,x,5,.36,.46,.54,.72)
        for i in range(9):
            x=side*(2.45+i*.88)
            y=2.2+i*.42
            box(ink,x,y,1.1,.078,.09,2.2)
            oval(fire,(x,y-.1,1.69),(.2,.19,.3))
            for z in [1.4,1.98]:box(ink,x,y-.1,z,.23,.23,.075)
            box(gold,x,y-.29,1.7,.04,.02,.35)
    box(lacquer,0,5,3.98,6.85,.32,.24)
    box(lacquer,0,5,4.69,7.55,.46,.32)
    line(ink,[(-4.2,5,5.16),(-3.3,5,4.92),(3.3,5,4.92),(4.2,5,5.16)],.17)
    box(ink,0,4.74,4.32,.42,.12,.73)
    for i in range(3):box(gold,0,4.66,4.16+i*.16,.23,.02,.038)
    font_path=Path('C:/Windows/Fonts/YuGothB.ttc')
    if font_path.exists():
        font=bpy.data.fonts.load(str(font_path))
        for side,word in [(-1,'雷神'),(1,'風神')]:
            x=side*2.08
            box(ink,x,3,2.15,.42,.055,1.55)
            text=bpy.data.curves.new('Shrine flag','FONT')
            text.font=font
            text.body='\n'.join(word)
            text.align_x=text.align_y='CENTER'
            text.size=.36
            text.materials.append(gold)
            sign=obj('Banner',text)
            sign.location=(x,2.96,2.15)
            sign.rotation_euler.x=pi/2
    fighters=[]
    for s,trim in [(1,crimson),(-1,blue)]:
        armor=material('6e233b' if s==1 else '204968')
        border=material('ed6655' if s==1 else '63c7e9')
        root=obj('Ronin')
        root.scale.x=s
        oval(body,(0,0,.34),(.225,.18,.365),root)
        for i in range(5):
            box(armor,0,0,.17+i*.085,.42+.017*i,.38,.081,root)
            box(steel,0,-.195,.145+i*.085,.37,.012,.009,root)
        for i in range(3):
            box(body,0,0,-.04-.08*i,.52+i*.07,.43,.105,root)
            box(ink,0,-.225,-.065-.08*i,.52+i*.07,.015,.03,root)
        box(trim,0,-.01,.087,.5,.44,.038,root)
        oval(ink,(.045,0,.78),(.18,.167,.21),root)
        oval(armor,(.015,0,.88),(.217,.205,.168),root)
        box(ink,.025,0,.88,.53,.45,.055,root)
        for k in range(3):
            box(armor,-.15,0,.83-k*.067,.18,.43,.06,root)
            box(steel,-.15,-.219,.815-k*.067,.17,.01,.009,root)
        line(border,[(-.24,-.23,.9),(.04,-.23,.9),(.28,-.23,.89)],.012,root)
        line(gold,[(.22,-.16,.83),(.24,-.16,1.02),(.12,-.16,1.15)],.016,root)
        for k in range(3):
            box(armor,-.05,-.225,.53-k*.058,.27,.11,.056,root)
            box(border,-.05,-.282,.54-k*.058,.27,.009,.009,root)
        for k in range(3):
            box(steel,.15,-.132,.68+.026*k,.106,.007,.008,root)
        line(trim,[(.13,-.14,.79),(.212,-.095,.81),(.226,0,.82)],.014,root)
        for side in (-1,1):
            line(gold,[(.19,0,.91),(.21,.17*side,1.02),(.26,.26*side,1.17)],.021,root)
        box(trim,0,0,.606,.42,.385,.055,root)
        scarf=mesh(trim,[(0,0,0)]*8,[(0,1,3,2),(2,3,5,4),(4,5,7,6)],root)
        limbs=[]
        for side in (-1,1):
            foot=box(ink,.03,0,.055,.31,.16,.11)
            limbs.append((beam(body,.215),beam(armor,.155),foot,beam(armor,.155),beam(steel,.108),
                          oval(ink,(0,0,0),(.096,.096,.096))))
        katana=obj('Katana')
        box(ink,0,0,-.1,.05,.05,.37,katana)
        box(gold,0,0,.08,.19,.1,.024,katana)
        line(trim,[(0,0,.1),(0,0,.69),(.025,0,1.04),(.055,0,1.22)],.027,katana)
        line(white,[(0,-.024,.1),(0,-.024,.69),(.025,-.024,1.04),(.055,-.024,1.22)],.011,katana)
        scarf['flutter']=True
        fighters.append((s,root,scarf,limbs,katana))
    sparks=[(beam(gold if i%2 else white,.012),Vec((rng.uniform(-1,1),rng.uniform(-.45,.45),rng.uniform(-1,1))).normalized(),rng.uniform(1,4)) for i in range(25)]
    petals=[box(crimson if i%3 else moon,0,0,0,.042,.016,.009) for i in range(65)]
    cam=obj('Duel camera',bpy.data.cameras.new('Duel'))
    scene.camera=cam
    cam.data.sensor_fit='HORIZONTAL'
    rhythm=json.loads((Path(work)/'rhythm.json').read_text())
    period=60/a.bpm
    def bend(start,end,axis,length):
        delta=end-start
        normal=axis-delta*axis.dot(delta)/max(delta.length_squared,.0001)
        return (start+end)*.5+normal.normalized()*sqrt(max(.001,length**2-delta.length_squared*.25))
    # Phrase-based combat. Reset to guard at the boundary of each move.
    import hashlib
    rng=random.Random(hashlib.blake2s(bytes(int(x*250) for x in rhythm['strength'])).digest())
    actions=[]
    phrases=[['cut','parry','duck','counter'],['rest','low','jump','lock'],
             ['dash','counter','high','rest'],['parry','low','cut','dodge'],
             ['high','dodge','dash','lock'],['rest','feint','jump','low']]
    order=list(range(len(phrases)))
    while len(actions)<len(rhythm['strength'])+4:
        rng.shuffle(order)
        for k in order: actions.extend(phrases[k])
    cameras=[0,2,1,3,4,5]
    rng.shuffle(cameras)
    from render_gate import check
    for i in range(count):
        if i%5==0:check()
        t=i/fps
        beat=(t-rhythm['phase'])/period
        n=round(beat)
        dt=beat-n
        energy=rhythm['strength'][max(0,min(len(rhythm['strength'])-1,n))]
        move=actions[max(0,n)]
        if energy<.08 and n%2: move='rest'
        strike=move not in ('rest','feint','dodge','duck')
        pulse=min(1.,max(0.,(0.5-abs(dt))/.44))
        hit=pulse*pulse*(3-2*pulse)
        if move=='lock':hit=min(1,1.7*hit)
        if move=='rest':hit=0
        swap=1 if (n+n//4)%2 else -1
        wind=sin(pi*max(0,1-abs(dt+.24)/.24)*.5) if move!='rest' else 0
        height={'high':1.97,'jump':1.87,'low':.99,'dash':1.21,'lock':1.61,
                'cut':1.32,'counter':1.52,'parry':1.76}.get(move,1.5)
        height+=.07*sin(beat*.7)
        contact=Vec((0,0,height))
        for s,root,scarf,limbs,sword in fighters:
            attack=s==swap
            evade=hit if not attack and move in ('dodge','duck') else 0
            thrust=hit*(.52 if attack and move=='dash' else .34 if attack else .18)
            if move=='rest': thrust=-.22*pulse
            if move=='feint': thrust=-.16*hit
            thrust-=evade*.48
            lift=.54*hit if attack and move=='jump' else 0.
            crouch=hit*(.25 if move=='low' else .08)+(.37*evade if move=='duck' else 0)
            lateral=.24*sin(t*1.7)
            base=Vec((lateral+s*(-1.33+thrust+.07*sin(t*3)),0,.84+lift-crouch+.035*cos(beat*tau)))
            contact.x=lateral
            root.location=base
            root.rotation_euler.y=s*(.11+thrust*.47-.13*wind+.52*crouch-.4*evade)
            for j in range(4):
                z=.6+.09*j*sin(t*7-j*.8)
                for k in range(2):scarf.data.vertices[j*2+k].co=(-.1-.27*j,.08*sin(t*5+j),z+k*(.115-.023*j))
            scarf.data.update()
            grip=base+Vec((s*(.53-.29*wind),0,.41+wind*(.5 if attack else .14)))
            grip.z+=hit*(height-1.68)*.7
            guard=Vec((s*.48,.12,1)).normalized()
            backswing={'low':(-.32,.68,-.54),'dash':(.73,.65,.14),'counter':(.32,-.87,-.42),
                       'cut':(-.65,.45,.48),'jump':(-.68,.22,.85),'parry':(.55,-.84,.22)}
            bx,by,bz=backswing.get(move,(-.84,.34,.65))
            if not attack: bx,by,bz=.22,-.58,.91
            axis=guard.lerp(Vec((s*bx,by,bz)).normalized(),wind).normalized()
            if move in ('rest','feint') or evade:
                axis=axis.lerp(Vec((s*.82,-.5,-.4)),pulse).normalized()
            elif strike or attack:
                axis=axis.lerp((contact-grip).normalized(),min(1,hit*1.12)).normalized()

            sword.location=grip
            sword.rotation_euler=axis.to_track_quat('Z','Y').to_euler()
            for side,(thigh,shin,foot,upper,lower,hand) in zip((-1,1),limbs):
                hip=base+Vec((s*.1*side,.1*side,0))
                ankle=Vec((lateral+s*(-1.33+.47*side+.07*sin(t*3)+(.65*thrust if side>0 else .32*thrust)),side*.17,.09+lift*(1.13 if side>0 else .78)))
                knee=bend(hip,ankle,Vec((s,side*.4,0)),.51)
                foot.location=ankle-Vec((0,0,.09))
                place(thigh,hip,knee);place(shin,knee,ankle)
                shoulder=base+Vec((s*.1,.19*side,.5))
                hand.location=grip-axis*(.085+.09*side)
                elbow=bend(shoulder,hand.location,Vec((-s*.4,side,-1)),.34)
                place(upper,shoulder,elbow);place(lower,elbow,hand.location)
        elapsed=t-round((n*period+rhythm['phase'])*fps)/fps
        for spark,vec,speed in sparks:
            spark.hide_render=not strike or not (-.001<=elapsed<min(.24,period*.46))
            if not spark.hide_render:
                p=contact+vec*speed*(elapsed+.016)-Vec((0,0,elapsed**2*5))
                place(spark,p,p+vec*(.05+.08*energy))
        for j,o in enumerate(petals):
            o.location=(((j*3.13+t*.86)%10)-5,(j*7.7)%9-2,5-((j*1.73+t*.59)%5))
            o.rotation_euler=(t*4+j,t*3,j+t)
        shot=int(max(0,beat)//4)
        u=max(0,beat)%4/4
        view=cameras[shot%6]
        az,distance,cam_z,look_z=[
            (-.52+u,9.3-1.3*u,1.6,1.11),
            (.55+.23*u,7.8+.65*u,.46+.45*u,1.22),
            (-.4+.3*u,7.6,4.7-2*u,1.0),
            (.15-.35*u,9.5+u,.72,1.52),
            (-.77+.16*u,7.9,1.1+u,1.13),
            (.14+.34*u,8.5-.8*u,2.1-.6*u,1.07)][view]
        distance-=.23*hit*energy
        cam.data.lens=46 if a.aspect=='9:16' else 45
        cam.location=(distance*sin(az),-distance*cos(az),cam_z+.048*energy*hit)
        cam.rotation_euler=(Vec((lateral*.5,0,look_z))-cam.location).to_track_quat('-Z','Y').to_euler()
        if a.quality=='fast':
            from fast_export import export_frame
            export_frame(scene,work,i,count)
            continue
        scene.render.filepath=str(Path(work)/f'{i:04d}.png')
        bpy.ops.render.render(write_still=True)
        print(f'PHONK frames {i+1} {count}',flush=True)
