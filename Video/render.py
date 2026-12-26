"""SKIDVEIL | Blender 5.3 multi-shot renderer and FFmpeg launcher."""
import argparse
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PRESETS={'fast':(30,100,1),'preview':(15,60,3),'full':(30,100,8)}
DEFAULT=(ROOT/'quality.txt').read_text(encoding='utf-8-sig').strip() if (ROOT/'quality.txt').exists() else 'preview'
FPS = 15
PALETTES = {
    # edge, tail, horizon, zenith, sun
    "japan": ("39ceff","ff1540","dc294c","120923","ffcf95"),
    "pursuit": ("00d9ff","ff2059","912384","070828","ff7734"),
    "neon": ("00cdff", "ff1256", "aa187f", "080522", "ff6638"),
    "ice": ("66fbff", "337aff", "197bbc", "040d26", "dcffff"),
    "sunset": ("ff9328", "ff153e", "ff4a26", "240d46", "ffed6b"),
}


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audio", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--style", choices=PALETTES, default="neon")
    p.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    p.add_argument("--bpm", type=float, default=160)
    p.add_argument('--quality',choices=PRESETS,default=DEFAULT)
    a = p.parse_args(argv)
    global FPS
    FPS=PRESETS[a.quality][0]
    if not (a.audio.is_absolute() and a.audio.is_file() and a.audio.suffix.lower() == ".wav"):
        p.error("--audio requires an existing absolute WAV path")
    if not a.output.is_absolute() or a.output.suffix.lower() != ".mp4":
        p.error("--output requires an absolute MP4 path")
    if not 30 <= a.bpm <= 400:
        p.error("BPM must be between 30 and 400")
    return a


def launch(a):
    blender = os.getenv("BLENDER_EXE") or shutil.which("blender") or (
        Path(os.getenv("ProgramFiles", "C:/Program Files")) /
        "Blender Foundation/Blender 5.3/blender.exe")
    for exe in (str(blender), "ffmpeg", "ffprobe"):
        if not shutil.which(exe):
            raise SystemExit(f"Missing executable: {exe}")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=duration", "-of", "json", a.audio]))
    duration = float(info["streams"][0]["duration"])
    count = max(1, math.ceil(duration*FPS))
    a.output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".frames-") as work:
        if a.style in ('japan','pursuit'):
            import numpy as np
            raw=subprocess.check_output(['ffmpeg','-v','error','-i',a.audio,'-ac','1','-ar','8000','-f','f32le','-'])
            samples=np.frombuffer(raw,dtype='<f4')
            blocks=np.pad(samples,(0,80-len(samples)%80)).reshape(-1,80)
            energy=np.sqrt(np.mean(blocks**2,axis=1))
            onset=np.maximum(0,energy-np.r_[0,energy[:-1]])
            period=6000/a.bpm
            phases=np.arange(round(period))
            indices=np.rint(phases[:,None]+np.arange(0,len(onset),period)).astype(int)
            scores=np.where(indices<len(onset),onset[indices.clip(0,len(onset)-1)],0).sum(axis=1)
            phase=int(np.argmax(scores))
            attacks=[float(np.max(onset[max(0,int(t)-4):int(t)+6])) for t in np.arange(phase,len(onset),period)] or [0.]
            peak=max(.001,np.percentile(attacks,90))
            (Path(work)/'rhythm.json').write_text(json.dumps(dict(phase=phase/100,strength=[min(1,x/peak) for x in attacks])))
        env = dict(os.environ, TEMP=work, TMP=work, TMPDIR=work)
        env.pop("PYTHONHOME",None)
        env.pop("PYTHONPATH",None)
        subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1",
                        "-P", Path(__file__).resolve(), "--", work, str(count),
                        *sys.argv[1:]], check=True, env=env, cwd=work)
        if a.quality=='fast':
            from fast_gpu import encode_gpu
            encode_gpu(a,Path(work),count,duration,PALETTES[a.style])
            return
        pattern = str(Path(work) / "%04d.png")
        rate = str(FPS)
        ff = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
        def encode(stage,seconds,args):
            total=max(1,int(seconds*1000))
            print(f"PHONK {stage} 0 {total}",flush=True)
            with subprocess.Popen(args,stdout=subprocess.PIPE,text=True) as proc:
                for line in proc.stdout:
                    if line.startswith("out_time_us="):
                        value=line.strip().split("=")[1]
                        if value.isdigit():
                            print(f"PHONK {stage} {min(total,int(value)//1000)} {total}",flush=True)
                if proc.wait(): raise RuntimeError("FFmpeg "+stage)
            print(f"PHONK {stage} {total} {total}",flush=True)
        source = ["-framerate", rate, "-i", pattern]
        codec = ["-c:v", "libx264", "-preset", "fast" if a.quality=="full" else "veryfast", "-crf", "15" if a.quality=="full" else "18",
                 "-pix_fmt", "yuv420p"]
        codec += ["-vf","scale=1920:1080:flags=lanczos,fps=30" if a.aspect=="16:9" else "scale=1080:1920:flags=lanczos,fps=30"]
        with tempfile.TemporaryDirectory(dir=a.output.parent, prefix=".encode-") as enc:
            result = Path(enc) / "movie.mp4"
            encode("movie",duration,[*ff, *source,
                            "-i", a.audio, "-map", "0:v:0", "-map", "1:a:0",
                            "-t", str(duration), *codec,
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                            result])
            result.replace(a.output)
    print(a.output)


def render(a, work, count):
    import bpy
    sys.path.insert(0,str(ROOT))
    from mathutils import Vector
    from math import sin, cos, pi, tau
    rng = random.Random(712)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    portrait = a.aspect == "9:16"
    r = scene.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y = (1080, 1920) if portrait else (1920, 1080)
    r.resolution_percentage = PRESETS[a.quality][1]
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 12
    r.use_persistent_data = True
    scene.cycles.samples = PRESETS[a.quality][2]
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.use_adaptive_sampling = False
    if a.quality!="fast":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "CUDA"
            prefs.refresh_devices()
            for d in prefs.devices:
                d.use = d.type == "CUDA"
            if any(d.use for d in prefs.devices):
                scene.cycles.device = "GPU"
        except (TypeError, RuntimeError):
            pass
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("Night")
    scene.world.color = (.005, .002, .018)
    comp = bpy.data.node_groups.new("Halation", "CompositorNodeTree")
    scene.compositing_node_group = comp
    comp.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    glow = comp.nodes.new("CompositorNodeGlare")
    glow.inputs["Type"].default_value = "Fog Glow"
    glow.inputs["Strength"].default_value = .82
    glow.inputs["Size"].default_value = .65
    comp.links.new(comp.nodes.new("CompositorNodeRLayers").outputs[0], glow.inputs[0])
    comp.links.new(glow.outputs[0], comp.nodes.new("NodeGroupOutput").inputs[0])

    def rgb(h):
        return tuple((v/255)**2.2 for v in bytes.fromhex(h)) + (1.,)

    def material(h, power=1, mirror=0):
        m = bpy.data.materials.new(h)
        m.use_nodes = True
        tree = m.node_tree
        nodes, link = tree.nodes, tree.links.new
        nodes.clear()
        e = nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = rgb(h)
        e.inputs[1].default_value = power
        out = e.outputs[0]
        if mirror:
            gloss = nodes.new("ShaderNodeBsdfAnisotropic")
            gloss.inputs["Color"].default_value = (mirror,)*3 + (1.,)
            gloss.inputs["Roughness"].default_value = 0
            add = nodes.new("ShaderNodeAddShader")
            link(out, add.inputs[0])
            link(gloss.outputs[0], add.inputs[1])
            out = add.outputs[0]
        link(out, nodes.new("ShaderNodeOutputMaterial").inputs[0])
        return m

    edge, rear, horizon, night, solar = PALETTES[a.style]
    cyan, red, sun = material(edge, 5), material(rear, 9), material(solar, 4)
    black, steel = material("080816"), material("34334b", 1, .32)
    paint, glass = material("231835", 1, .48), material("080921", 1, .24)
    accent, tint = material(edge, .38), material(rear, .42)

    def obj(name, data=None, parent=None):
        o = bpy.data.objects.new(name, data)
        scene.collection.objects.link(o)
        o.parent = parent
        return o

    def mesh(mat, verts, faces, parent=None):
        data = bpy.data.meshes.new("Surface")
        data.from_pydata(verts, [], faces)
        data.materials.append(mat)
        data.update()
        return obj(mat.name, data, parent)

    def quad(mat, points, parent=None):
        return mesh(mat, points, [(0,1,2,3)], parent)

    def box(mat, x,y,z, w,d,h, parent=None):
        verts = [(x+i*w/2,y+j*d/2,z+k*h/2) for k in (-1,1)
                 for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        return mesh(mat, verts, [(3,2,1,0),(4,5,6,7)] +
                    [(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)], parent)

    def line(mat, points, radius=.01, parent=None):
        data = bpy.data.curves.new("Strip", "CURVE")
        data.dimensions = "3D"
        data.bevel_depth = radius
        data.bevel_resolution = 1
        data.use_fill_caps = True
        spline = data.splines.new("POLY")
        spline.points.add(len(points)-1)
        for p, xyz in zip(spline.points, points):
            p.co = (*xyz,1)
        data.materials.append(mat)
        return obj("Strip", data, parent)

    if a.style=='japan':
        sys.path.insert(0,str(ROOT))
        from japan import duel
        return duel(a,work,count,FPS,scene,material,obj,mesh,box,line)
    car = obj("SKIDVEIL GT")
    # Cross sections from tail to nose. Wide haunches and a low glass canopy.
    def loft(sections, mats):
        rings = []
        for y,w,lo,shoulder,hi,top in sections:
            half = [(w*.9,y,lo),(w,y,shoulder),(w*.95,y,hi),(top,y,hi+.048)]
            rings.append(half + [(-x,y,z) for x,y,z in reversed(half)])
        for i in range(8):
            j = (i+1)%8
            for b,c in zip(rings,rings[1:]):
                quad(mats[min(i,7-i) if i<7 else 0], [b[i],b[j],c[j],c[i]], car)
        for ring in [rings[0],rings[-1]]:
            mesh(paint,ring,[tuple(range(8))],car)

    loft([(0,1.06,.17,.57,.79,.78),(.6,1.12,.14,.65,.85,.77),
          (1.5,1.02,.16,.60,.77,.73),(3.3,1.07,.15,.55,.72,.72),
          (4.28,.97,.16,.39,.5,.68)], [paint,steel,paint,paint])
    loft([(.42,.88,.79,.81,.82,.74),(1.54,.77,.77,.88,1.235,.56),
          (2.18,.74,.76,.87,1.23,.56),(3.2,.83,.72,.75,.76,.7)],
         [paint,glass,steel,glass])
    for i in range(6):
        y = .56+i*.145
        box(black,0,y,.88+(y-.42)*.37,1.48-i*.037,.088,.028,car)
    box(black,0,-.023,.615,1.98,.061,.235,car)
    box(black,0,-.01,.26,1.72,.13,.215,car)
    box(steel,0,-.09,.165,2,.17,.046,car)
    box(red,0,-.062,.689,1.85,.012,.014,car)
    box(cyan,0,.03,.127,1.85,.05,.024,car)
    for s in (-1,1):
        for j in range(3):
            x = s*(.88-j*.19)
            line(red,[(x-s*.065,-.064,.55),(x+s*.017,-.064,.644),
                      (x+s*.084,-.064,.644)],.018,car)
        line(cyan,[(s*.99,-.046,.773),(s*1.058,.6,.856),
                   (s*.97,1.5,.777),(s*1.02,3.3,.73)],.009,car)
        line(accent,[(s*.84,.44,.835),(s*.69,1.54,1.265),(s*.66,2.18,1.26)],.012,car)
        box(steel,s*.68,.108,.91,.047,.16,.29,car)
        box(black,s*1.052,.07,1.055,.035,.33,.15,car)
        box(tint,s*1.052,-.101,1.055,.034,.01,.14,car)
        box(steel,s*1.04,2.12,1,.29,.145,.115,car)
        box(cyan,s*1.069,2.044,1.018,.21,.01,.012,car)
        for x in (.12,.28,.44):
            box(steel,s*x,-.09,.245,.023,.12,.17,car)
        for x in (.64,.81):
            line(steel,[(s*x,-.06,.29),(s*x,-.14,.29)],.084,car)
            line(black,[(s*x,-.14,.29),(s*x,-.15,.29)],.066,car)
        for y in (.63,3.36):
            for x,rad,depth,mat in [(1,.362,.28,black),(1.146,.262,.015,steel),
                                     (1.156,.208,.016,black),(1.168,.069,.014,accent)]:
                bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=rad, depth=depth,
                    location=(s*x,y,.365), rotation=(0,pi/2,0))
                wheel = bpy.context.object
                wheel.parent = car
                wheel.data.materials.append(mat)
    box(paint,0,.07,1.037,2.1,.245,.043,car)
    box(accent,0,-.056,1.052,2.07,.01,.009,car)
    box(black,0,-.065,.49,.59,.041,.162,car)
    font = bpy.data.curves.new("Plate","FONT")
    font.body = "SKIDVEIL"
    font.align_x = font.align_y = "CENTER"
    font.size = .111
    font.space_character = 1.14
    font.materials.append(material("dcfaff",2))
    plate = obj("Badge",font,car)
    plate.rotation_euler.x = pi/2
    plate.location = (0,-.09,.49)

    road = material("100f20",1,.22)
    road['kind']=1
    tree = road.node_tree
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 22
    noise.inputs["Detail"].default_value = 2
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .047
    bump.inputs["Distance"].default_value = .012
    tree.links.new(tree.nodes.new("ShaderNodeTexCoord").outputs["Object"],noise.inputs[0])
    tree.links.new(noise.outputs[0],bump.inputs["Height"])
    tree.links.new(bump.outputs[0],next(n for n in tree.nodes if n.bl_idname=="ShaderNodeBsdfAnisotropic").inputs["Normal"])
    box(road,0,45,-.055,26,120,.1)
    # Enclose every camera, including rear-facing shots and glossy reflections.
    sky = material(night)
    sky['kind']=2
    tree = sky.node_tree
    link = tree.links.new
    coords = tree.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    link(coords,split.inputs[0])
    clouds = tree.nodes.new("ShaderNodeTexNoise")
    clouds.inputs["Scale"].default_value = 10
    clouds.inputs["Detail"].default_value = 5
    link(coords,clouds.inputs["Vector"])
    height = tree.nodes.new("ShaderNodeMath")
    height.operation = "MULTIPLY_ADD"
    height.inputs[1].default_value = .095
    link(clouds.outputs["Fac"],height.inputs[0])
    link(split.outputs["Z"],height.inputs[2])
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    link(height.outputs[0],ramp.inputs[0])
    ramp.color_ramp.elements[0].position = .545
    ramp.color_ramp.elements[0].color = rgb(horizon)
    ramp.color_ramp.elements[1].position = .82
    ramp.color_ramp.elements[1].color = rgb(night)
    ramp.color_ramp.interpolation = 'EASE'
    link(ramp.outputs[0],next(n for n in tree.nodes if n.type=="EMISSION").inputs[0])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,radius=190)
    dome=bpy.context.object
    dome.name="Sky • 360"
    dome.data.materials.append(sky)

    # Permanent distant skyline, independent of the street and bridge visibility.
    # Batch the facade quads by material to avoid thousands of scene objects.
    skyline=random.Random(9204)
    layers=[material("17102f" if a.style!="ice" else "0b2039"),
            material("281636" if a.style!="ice" else "103254"),
            material(edge,.42),material(rear,.55),material("ffe2ac",.55),
            material("cfdaff",2.4)]
    batches=[[] for _ in layers]
    def panel(layer,angle,radius,offset,z,w,h):
        x,y=sin(angle),cos(angle)
        batches[layer].extend((radius*x+(offset+dx)*y,radius*y-(offset+dx)*x,z+dz)
                              for dx,dz in [(-w/2,0),(w/2,0),(w/2,h),(-w/2,h)])
    for radius,total in [(78,104),(52,72)]:
        width=tau*radius/total
        for k in range(total):
            angle=tau*k/total+.013
            # Keep the original sunset visible down the road.
            limit=4 if cos(angle)>.94 else (24 if radius==78 else 13)
            h=skyline.uniform(2,limit)
            panel(skyline.randrange(2),angle,radius,0,-12,width*1.12,h+12)
            light=skyline.choice([2,2,3,4])
            for floor in range(1,int(h/.77)):
                for column in range(-2,3):
                    if skyline.random()<.39:
                        panel(light,angle,radius-.16,column*width*.18,floor*.77,width*.105,.21)
            if skyline.random()<.42:
                panel(light,angle,radius-.17,0,h-.19,width*.9,.09)
    for _ in range(950):
        panel(5,skyline.random()*tau,115,0,skyline.uniform(8,128),.14,.14)
    for mat,verts in zip(layers,batches):
        mesh(mat,verts,[(k,k+1,k+2,k+3) for k in range(0,len(verts),4)])
    for i in range(120):
        t = -1+i/60
        if t < .12 and i%7 < (3 if t<-.5 else 2):
            continue
        def arc(u):
            return 7*math.sqrt(max(0,1-u*u))
        x = -4
        quad(sun if t>-.25 else red,[(x+sign*arc(u),90,10+7*u)
            for sign,u in [(-1,t),(1,t),(1,t+1/60),(-1,t+1/60)]])
    city_start=set(scene.objects)
    for k in range(-18,19):
        height = rng.uniform(1.7,6.4)
        box(material("421338" if a.style!="ice" else "0e3754"),k*1.6,81,height/2,1.63,1,height)
        box(accent,k*1.6,80.47,height-.18,1.26,.02,.055)
    track = obj("Light tunnel")
    for s in (-1,1):
        for x,z,mat in [(4,.08,cyan),(4,.55,red),(3.68,.005,accent)]:
            box(mat,s*x,44,z,.042,110,.037)
        box(black,s*4.12,44,.25,.19,110,.51)
        for y in range(-8,141,4):
            box(accent,s*1.77,y,.002,.083,2,.005,track)
        for i in range(46):
            y = rng.uniform(-5,83)
            x = s*(rng.uniform(6,23)+max(0,y-40)*.18)
            h = rng.uniform(3,19)
            box(black,x,y,h/2,3,3,h)
            mat = rng.choice([accent,tint,steel])
            box(mat,x-s*1.51,y-1.5,h/2,.055,.055,h)
            for j in range(int(h*2)):
                if rng.random()<.54:
                    box(mat,x,y-1.51,j*.5,2,.01,.052)
                    box(mat,x-s*1.51,y,j*.5,.01,2,.052)
        for i in range(80):
            x = s*rng.uniform(3.2,6)
            y = rng.uniform(-7,25)
            z = rng.uniform(.14,7)
            streak, length = rng.choice([cyan,red,accent]), rng.uniform(.25,3)
            for yy in (y,y+32,y+64,y+96,y+128):
                line(streak,[(x,yy,z),(x,yy+length,z)],.009,track)
    arch_start=set(scene.objects)
    for y in range(-8,138,8):
        pts = [(x,y,z) for x,z in [(-4.4,0),(-4.4,3.8),(-2.7,5.5),
                                     (2.7,5.5),(4.4,3.8),(4.4,0)]]
        line(black,pts,.15,track)
        for off,mat in [(-.16,cyan),(.16,red)]:
            line(mat,[(x,yy+off,z) for x,yy,z in pts],.034,track)
    arches=set(scene.objects)-arch_start
    towers=[o for o in arch_start-city_start if o.type=='MESH' and not o.parent and abs(o.data.vertices[0].co.x)>4.4]
    # Enclosed underpass, open elevated bridge and a second car.
    before=set(scene.objects)
    box(steel,0,45,5.9,12,120,.2)
    for side in (-1,1):
        box(black,side*4.6,45,2.8,.2,120,6)
        for z in (1,2.5,4.6):box(red,side*4.42,45,z,.08,120,.12)
    for y in range(-8,139,4): box(cyan,0,y,5.65,7,.25,.05,track)
    under=set(scene.objects)-before
    before=set(scene.objects)
    for y in range(-8,138,16):
        for side in (-1,1):
            box(steel,side*4.15,y,6,.35,.42,12,track)
            for k in (3,6,9,12):
                line(accent,[(side*4.1,y,11),(side*4.1,y+k,.65)],.042,track)
        box(red,0,y,10.5,8.5,.15,.13,track)
    bridge=set(scene.objects)-before
    for side in (-1,1):
        box(cyan,.69*side,4.23,.49,.5,.08,.08,car)
    rival=obj("Rival")
    for child in list(car.children):
        other=child.copy()
        scene.collection.objects.link(other)
        other.parent=rival
    camera = obj("Chase",bpy.data.cameras.new("Chase"))
    scene.camera = camera
    camera.data.clip_end = 450
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.lens = 62 if portrait else 43
    # Cut on downbeats. Each shot has its own moving camera and independent road position.
    import hashlib
    seed=int.from_bytes(hashlib.blake2s(a.audio.open('rb').read(65536),digest_size=4).digest(),'little')
    if a.style=='pursuit':
        sys.path.insert(0,str(ROOT))
        from pursuit import chase
        return chase(a,work,count,FPS,scene,camera,car,rival,track,(arches,under,bridge,towers),material,paint,cyan,accent,box,line,seed)
    cuts=random.Random(seed)
    shots=[0,1,2,3,4,5,6,7]
    cuts.shuffle(shots)
    shots.insert(0,shots.pop(shots.index(0)))
    shot_len=2 if count/FPS<10 else 4 if count/FPS<28 else 8
    prev=-1
    from render_gate import check
    for i in range(count):
        if i%5==0:check()
        seconds=i/FPS
        beats=seconds*a.bpm/60
        index=int(beats/shot_len)
        u=beats/shot_len-index
        if index!=prev:
            if index and index%8==0:
                cuts.shuffle(shots)
                if shots[0]==shot: shots[0],shots[1]=shots[1],shots[0]
            shot=shots[index%8]
            zone=index%4
            for group,visible in [(arches,zone==0),(under,zone==1),(bridge,zone==2),(towers,zone in (0,3))]:
                for item in group:item.hide_render=not visible
            for item in rival.children:item.hide_render=zone in (1,2)
            prev=index
        phase=seconds*1.65
        beat=beats%1
        kick=(1-beat)**5 + beat**10
        track.location.y=-(seconds*19.5%32)
        car.location.x=.36*sin(phase*.6)
        car.rotation_euler.z=.066*sin(phase+.5)
        car.location.z=-.009*kick
        rival.location=(-2.7 if shot in (3,5) else 2.7,10+14*cos(phase*.35),0)

        x,y,z,lens=[
            (.8-1.6*u,-7+2*u,1.8-.8*u,44),
            (-3.3,-2+3.1*u,.64+.35*u,27),
            (2.1*sin(u*3),-2+3*u,8-2*u,38),
            (3.4,2+3*u,1.2,24),
            (-.85+1.6*u,-3.3,.44+.45*u,37),
            (1.7,-8+3*u,3.8-2*u,42),
            (-3.2,4.5-4*u,2.7-u,25),
            (1.3,-4-4*u,.38+u*.6,34)][shot]
        camera.data.lens=lens*(1.12 if portrait else 1)
        # The overhead shot must stay below the underpass ceiling and the arches.
        if zone in (0,1): z=min(z,5.1 if zone==1 else 4.7)
        camera.location=(x,y+.055*kick,z+.032*kick)
        target=Vector((car.location.x,.38 if shot==4 else 1.65,.76))
        rot = (target-camera.location).to_track_quat("-Z","Y").to_euler()
        rot.rotate_axis("Z",.018*sin(phase)+.012*kick*sin(tau*beat*2))
        camera.rotation_euler = rot
        cyan.node_tree.nodes.get("Emission").inputs[1].default_value = 4+5*kick
        if a.quality=='fast':
            from fast_export import export_frame
            export_frame(scene,work,i,count)
            continue
        r.filepath = str(Path(work)/f"{i:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"PHONK frames {i+1} {count}", flush=True)


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        work, frames, *argv = sys.argv[sys.argv.index("--")+1:]
        render(arguments(argv), work, int(frames))
    else:
        launch(arguments(sys.argv[1:]))


