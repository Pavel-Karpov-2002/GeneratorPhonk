"""Rasterize the Blender export with OpenGL and pipe RGB frames straight to FFmpeg."""
import struct,subprocess,tempfile,zlib,time
from pathlib import Path
import numpy as np
import moderngl as gl

VERT="""#version 330
uniform sampler2D poses;
uniform int objects,flex;
uniform mat4 vp;
uniform bool mirrored;
in vec3 pos;
in float obj,mat,flutter;
out vec3 world;
flat out vec4 paint;
flat out float kind;
vec4 row(int id,int k){return texelFetch(poses,ivec2(k,id),0);}
void main(){
 int i=int(obj), m=int(mat)+objects;
 mat4 model=mat4(row(i,0),row(i,1),row(i,2),row(i,3));
 vec3 p=pos;
 if(flutter>=0.)p=row(flex+int(flutter)/4,int(flutter)%4).xyz;
 world=(model*vec4(p,1.)).xyz;
 vec4 e=row(m,0);
 paint=vec4(e.rgb*e.a,row(m,1).x);
 kind=row(m,1).y;
 vec3 q=world;
 if(mirrored)q.z=-.01-q.z;
 gl_Position=model[3].w<.5|| (mirrored&&kind==1.) ? vec4(2.,2.,2.,1.) : vp*vec4(q,1.);
}
"""
FRAG="""#version 330
uniform sampler2D reflection;
uniform vec2 size;
uniform vec3 horizon,night;
uniform bool mirrored;
in vec3 world;
flat in vec4 paint;
flat in float kind;
out vec4 color;
void main(){
 vec3 c=paint.rgb;
 if(kind==2.){
    float h=world.z/190.;
    c=mix(horizon,night,smoothstep(-.02,.52,h+.025*sin(world.x*.19)*cos(world.y*.24)));
 }else if(kind==1.){
    vec2 uv=gl_FragCoord.xy/size;
    vec2 jitter=fract(sin(vec2(dot(world.xy,vec2(12.9898,78.233)),dot(world.xy,vec2(54.21,21.54))))*43758.5453)-.5;
    c+=texture(reflection,uv+vec2(.004,.023)*jitter).rgb*paint.a*.82;
 }else if(paint.a>0.){
    vec3 n=normalize(cross(dFdx(world),dFdy(world)));
    float rim=pow(1.-abs(n.z),3.);
    c+=.26*paint.a*(vec3(.025,.018,.063)+rim*mix(vec3(.32,.01,.09),vec3(.0,.24,.43),.5+.5*n.x));
    c+=.22*paint.a*vec3(.18,.12,.28)*pow(abs(n.z),8.);
 }
 color=vec4(c,1.);
}
"""
SCREEN="""#version 330
out vec2 uv;
void main(){
 vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
 uv=vec2(p.x,1.-p.y);
 gl_Position=vec4(p*2.-1.,0.,1.);
}
"""
POST="""#version 330
uniform sampler2D image;
in vec2 uv;
out vec4 pixel;
void main(){
 vec3 c=textureLod(image,uv,0.).rgb;
 vec3 glow=.24*textureLod(image,uv,2.).rgb+.22*textureLod(image,uv,4.).rgb+.16*textureLod(image,uv,6.).rgb;
 c+=.46*max(glow-.025,0.);
 c+=.16*max(max(c.r,c.b)-1.2,0.);
 c*=1.08-.32*dot(uv-.5,uv-.5);
 c=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14);
 pixel=vec4(pow(clamp(c,0.,1.),vec3(.4545)),1.);
}
"""

def frames(work,size,count,palette):
    ctx=gl.create_standalone_context(require=330)
    try:
        print('OpenGL',ctx.info['GL_RENDERER'],flush=True)
        with (work/'poses.bin').open('rb') as src:
            n,m=struct.unpack('<II',src.read(8))
            pose=np.zeros((n+m+5,4,4),'f')
            tex=ctx.texture((4,len(pose)),4,dtype='f4')
            tex.filter=(gl.NEAREST,gl.NEAREST)
            tex.use(0)
            shader=ctx.program(vertex_shader=VERT,fragment_shader=FRAG)
            shader['objects']=n
            shader['flex']=n+m
            shader['poses']=0
            shader['reflection']=1
            shader['size']=size
            for key,hexcode in zip(('horizon','night'),palette[2:4]):
                shader[key]=tuple((b/255)**2.2 for b in bytes.fromhex(hexcode))
            buf=ctx.buffer(np.load(work/'scene.npy'))
            scene=ctx.vertex_array(shader,[(buf,'3f 1f 1f 1f','pos','obj','mat','flutter')])
            half=tuple(x//2 for x in size)
            mirror=ctx.texture(half,4,dtype='f2')
            mirror.repeat_x=mirror.repeat_y=False
            reflected=ctx.framebuffer([mirror],ctx.depth_renderbuffer(half))
            hdr=ctx.texture(size,4,dtype='f2')
            hdr.repeat_x=hdr.repeat_y=False
            resolved=ctx.framebuffer([hdr])
            ms=ctx.framebuffer([ctx.renderbuffer(size,4,samples=4,dtype='f2')],ctx.depth_renderbuffer(size,samples=4))
            output=ctx.simple_framebuffer(size,components=4)
            post=ctx.program(vertex_shader=SCREEN,fragment_shader=POST)
            post['image']=2
            quad=ctx.vertex_array(post,[])
            for i in range(count):
                length=struct.unpack('<I',src.read(4))[0]
                pose.view('I').reshape(-1)[:]^=np.frombuffer(zlib.decompress(src.read(length)),dtype='I')
                shader['vp'].write(pose[-1].tobytes())
                tex.write(pose)
                ctx.enable_only(gl.DEPTH_TEST)
                reflected.use()
                reflected.clear(.007,.003,.022)
                shader['mirrored']=True
                tex.use(1)
                scene.render()
                ms.use()
                ms.clear(.007,.003,.022)
                shader['mirrored']=False
                mirror.use(1)
                scene.render()
                ctx.copy_framebuffer(resolved,ms)
                output.use()
                ctx.disable(gl.DEPTH_TEST)
                hdr.build_mipmaps(max_level=6)
                hdr.use(2)
                quad.render(vertices=3)
                yield output.read(components=4,alignment=1)
    finally:ctx.release()

def encode_gpu(a,work,count,duration,palette):
    size=(1080,1920) if a.aspect=='9:16' else (1920,1080)
    test=subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=size=320x180','-frames:v','1','-c:v','h264_nvenc','-f','null','-'],capture_output=True)
    codec=['-c:v','h264_nvenc','-preset','p4','-rc','vbr','-cq','17','-b:v','0'] if not test.returncode else ['-c:v','libx264','-preset','veryfast','-crf','17']
    print('Encoder',codec[1],flush=True)
    with tempfile.TemporaryDirectory(dir=a.output.parent,prefix='.encode-') as tmp:
        path=Path(tmp)/'movie.mp4'
        cmd=['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','%dx%d'%size,'-framerate','30','-i','pipe:0','-i',a.audio,'-map','0:v:0','-map','1:a:0','-t',str(duration),*codec,'-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',path]
        start=time.monotonic()
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            from render_gate import check
            for i,data in enumerate(frames(work,size,count,palette)):
                if i%5==0:check()
                proc.stdin.write(data)
                if i%5==0 or i+1==count:print(f'PHONK raster {i+1} {count}',flush=True)
            proc.stdin.close()
            if proc.wait():raise RuntimeError('FFmpeg')
        print('Raster + encode',round(time.monotonic()-start,2),'s',flush=True)
        path.replace(a.output)
        print('PHONK movie 1 1',flush=True)
