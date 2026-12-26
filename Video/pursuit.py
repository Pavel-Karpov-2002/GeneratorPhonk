from math import sin,cos,pi,tau
import json,random
from pathlib import Path

def poses(beat):
    # The trailing driver follows in the slipstream until there is room to pass.
    phase=beat*pi/4
    gap=6.9*cos(phase)
    merge=min(1.,max(0.,(abs(gap)-5.25)/1.65))
    merge=merge*merge*(3-2*merge)
    return [(-1.59+2.99*merge*(gap>0),-gap/2),
            (1.59-2.99*merge*(gap<0),gap/2)]

def chase(a,work,count,fps,scene,camera,car,rival,track,groups,material,paint,cyan,accent,box,line,seed):
    import bpy
    from mathutils import Vector
    arches,under,bridge,towers=groups
    rhythm=json.loads((Path(work)/'rhythm.json').read_text())
    # A bronze widebody with a double rear wing against a blue coupe.
    amber=material('ff700c',4)
    bronze=material('de461a',.74,.34)
    paint.node_tree.nodes.get('Emission').inputs[0].default_value=(.014,.09,.38,1.)
    for child in rival.children:
        if child.data and child.data.materials:
            mat=child.data.materials[0]
            if mat in (paint,cyan,accent):
                child.data=child.data.copy()
                child.data.materials[0]=bronze if mat==paint else amber
    for side in (-1,1):
        box(bronze,side*.73,.13,1.16,.06,.22,.35,rival)
        box(amber,side*1.12,2,.19,.045,2.1,.035,rival)
        for driver,light in [(car,cyan),(rival,amber)]:
            line(light,[(side*.3,4.32,.42),(side*.84,4.32,.43),(side*.96,4.27,.53)],.023,driver)
    box(bronze,0,.1,1.35,2.35,.27,.055,rival)
    box(amber,0,-.045,1.36,2.35,.016,.018,rival)
    for y in range(-16,140,4):box(accent,0,y,.006,.068,1.8,.009,track)
    portrait=a.aspect=='9:16'
    rng=random.Random(seed)
    period=60/a.bpm
    strength=rhythm['strength']
    # Select cut points on the beat grid, shortening shots on stronger accents.
    cut=0
    shots=[0,1,2,3,4,5]
    next_cut=0
    from render_gate import check
    for i in range(count):
        if i%5==0:check()
        t=i/fps
        beat=max(0,(t-rhythm['phase'])/period)
        idx=min(len(strength)-1,round(beat))
        pulse=(1-min(1,abs(beat-round(beat))*2))**4*strength[idx]
        if i==0 or beat>=next_cut:
            if cut and cut%6==0:
                rng.shuffle(shots)
                if shots[0]==shot:shots[0],shots[1]=shots[1],shots[0]
            shot=shots[cut%6]
            zone=[0,3,2,1,3,2][shot]
            for items,visible in [(arches,zone==0),(under,zone==1),(bridge,zone==2),(towers,True)]:
                for o in items:o.hide_render=not visible
            start=next_cut
            next_cut+=2 if a.bpm<=100 or strength[min(len(strength)-1,start+2)]>.58 else 4
            cut+=1
        u=(beat-start)/(next_cut-start)
        track.location.y=-(t*26%32)
        pairs=poses(beat)
        for j,driver in enumerate((car,rival)):
            x,y=pairs[j]
            driver.location=(x,y,.013*sin(9*t+j)-.01*pulse)
            driver.rotation_euler.z=-(poses(beat+.015)[j][0]-poses(beat-.015)[j][0])/(.03*period*26)
            driver.rotation_euler.y=driver.rotation_euler.z*.22
        rear=min(p[1] for p in pairs)
        mid=sum(p[0] for p in pairs)/2
        # Camera stays outside both vehicle envelopes, even at the pass.
        x,y,z,lens,aim=[
            (-1.1+2.2*u,rear-7,1.05+1.6*u,34,1),
            (2.9,-8.7,3.8-2*u,29,1.6),
            (1.7*cos(pi*u),-3.1,10.1,26,2),
            (-2.6,rear-5.8,.61+.7*u,24,.8),
            (1.6-3*u,12,1.2+u,30,3),
            (.45+u,rear-8,4.6-1.6*u,32,1.3)][shot]
        camera.data.lens=lens*(.88 if portrait else 1)
        camera.location=(x+.45*mid,y+.08*pulse,z+.05*pulse)
        rot=(Vector((mid,aim,.68))-camera.location).to_track_quat('-Z','Y').to_euler()
        rot.rotate_axis('Z',.032*sin(3*t)+.012*pulse)
        camera.rotation_euler=rot
        for mat in [cyan,amber]: mat.node_tree.nodes.get('Emission').inputs[1].default_value=4+3*pulse
        if a.quality=='fast':
            from fast_export import export_frame
            export_frame(scene,work,i,count)
            continue
        scene.render.filepath=str(Path(work)/f'{i:04d}.png')
        bpy.ops.render.render(write_still=True)
        print(f'PHONK frames {i+1} {count}',flush=True)
