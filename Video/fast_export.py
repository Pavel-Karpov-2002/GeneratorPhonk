"""Blender side of the OpenGL renderer. Cache triangles once, then write pose deltas."""
from pathlib import Path
import numpy as np
import zlib,struct

class Export:
    def __init__(self,scene,work):
        import bpy
        self.scene=scene
        self.folder=Path(work)
        self.stream=(self.folder/'poses.bin').open('wb')
        graph=bpy.context.evaluated_depsgraph_get()
        self.graph=graph
        self.objects=list(scene.objects)
        self.mats={}
        self.flex=[]
        chunks=[]
        for idx,obj in enumerate(self.objects):
            if obj.type not in ('MESH','CURVE','FONT'):continue
            ev=obj.evaluated_get(graph)
            mesh=ev.to_mesh()
            try:
                if not mesh or not mesh.materials:continue
                mat=obj.data.materials[0]
                self.mats.setdefault(mat,len(self.mats))
                mesh.calc_loop_triangles()
                tris=np.empty(len(mesh.loop_triangles)*3,'i')
                mesh.loop_triangles.foreach_get('vertices',tris)
                if not tris.size:continue
                pos=np.empty(len(mesh.vertices)*3,'f')
                mesh.vertices.foreach_get('co',pos)
                chunk=np.empty((len(tris),6),'f')
                chunk[:,:3]=pos.reshape(-1,3)[tris]
                chunk[:,3]=idx
                chunk[:,4]=self.mats[mat]
                chunk[:,5]=-1
                if obj.get('flutter'):
                    chunk[:,5]=tris+len(self.flex)*8
                    self.flex.append(obj)
                chunks.append(chunk)
            finally:ev.to_mesh_clear()
        np.save(self.folder/'scene.npy',np.concatenate(chunks))
        self.pose=np.zeros((len(self.objects)+len(self.mats)+5,4,4),'f')
        self.prev=np.zeros_like(self.pose)
        self.hidden=np.empty(len(self.objects),dtype=bool)
        self.camera=scene.camera
        # Car scenes only animate the rigid car and tunnel parents. Batch their
        # transforms in NumPy instead of reevaluating thousands of objects.
        self.groups=[]
        if not self.flex:
            self.scene.objects.foreach_get('matrix_world',self.pose[:len(self.objects)].reshape(-1))
            rigid={}
            for k,obj in enumerate(self.objects):
                if obj.parent:rigid.setdefault(obj.parent,[]).append(k)
            for root,indices in rigid.items():
                local=np.array([np.asarray(self.objects[k].matrix_basis).T for k in indices],dtype='f')
                self.groups.append((root,indices,local))
        else:
            ids={obj:k for k,obj in enumerate(self.objects)}
            self.children=[k for k,obj in enumerate(self.objects) if obj.parent]
            self.parents=[ids[self.objects[k].parent] for k in self.children]
        self.materials=[]
        for mat in self.mats:
            nodes=mat.node_tree.nodes
            emit=next(n for n in nodes if n.type=='EMISSION')
            mirror=next((n.inputs['Color'].default_value[0] for n in nodes if n.bl_idname=='ShaderNodeBsdfAnisotropic'),0)
            self.materials.append((emit,mirror,mat.get('kind',0)))
        self.stream.write(struct.pack('<II',len(self.objects),len(self.mats)))

    def frame(self,i,count):
        n=len(self.objects)
        if self.groups:
            for root,indices,local in self.groups:
                self.pose[indices]=local @ np.asarray(root.matrix_basis,dtype='f').T
        else:
            # The duel rig has one parent level. Limbs, particles and swords
            # change independently, so capture their local matrices in bulk.
            self.scene.objects.foreach_get('matrix_basis',self.pose[:n].reshape(-1))
            self.pose[self.children]=self.pose[self.children] @ self.pose[self.parents]
        self.scene.objects.foreach_get('hide_render',self.hidden)
        self.pose[:n,3,3]=~self.hidden
        for k,(em,mirror,kind) in enumerate(self.materials):
            self.pose[n+k,0,:3]=em.inputs[0].default_value[:3]
            self.pose[n+k,0,3]=em.inputs[1].default_value
            self.pose[n+k,1,:2]=(mirror,kind)
        for k,obj in enumerate(self.flex):
            for j,v in enumerate(obj.data.vertices):
                self.pose[-5+2*k+j//4,j%4,:3]=v.co
        r=self.scene.render
        camera=self.camera
        projection=camera.calc_matrix_camera(self.graph,x=r.resolution_x,y=r.resolution_y)
        self.pose[-1]=np.asarray(projection @ camera.matrix_basis.inverted()).T
        diff=np.bitwise_xor(self.pose.view('I'),self.prev.view('I'))
        packed=zlib.compress(diff,1)
        self.prev[:]=self.pose
        self.stream.write(struct.pack('<I',len(packed)))
        self.stream.write(packed)
        if i%15==0 or i+1==count:print(f'PHONK poses {i+1} {count}',flush=True)
        if i+1==count:self.stream.close()

def export_frame(scene,work,i,count):
    global exporter
    if not i:exporter=Export(scene,work)
    exporter.frame(i,count)
