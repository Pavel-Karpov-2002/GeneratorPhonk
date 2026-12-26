import tempfile
from pathlib import Path
from unittest.mock import patch
import panel as m
with tempfile.TemporaryDirectory() as td, patch.object(m,'Q',Path(td)):
    p=m.Q/'probe.json'
    j=dict(id='probe',settings=dict(publish=False),status='start')
    m.save(p,j)
    original=Path.replace
    calls=[]
    def transient(self,to):
        calls.append(1)
        if len(calls)<4: raise PermissionError('simulated file lock')
        return original(self,to)
    j['status']='running'
    with patch.object(Path,'replace',transient):
        m.checkpoint(j)
    assert len(calls)==4 and m.read(p)==j
    with patch.object(m,'save',side_effect=PermissionError('simulated persistent lock')):
        j['status']='rendering'
        m.checkpoint(j)
        assert m.jobs()[0]['status']=='rendering' and 'warning' in m.jobs()[0]
    m.checkpoint(j)
    assert not m.pending and m.read(p)==j
    print('Transient lock, fallback and recovery OK')
