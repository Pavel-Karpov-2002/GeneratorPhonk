"""Cooperative controls shared with Blender and the OpenGL subprocess."""
import os,time
from pathlib import Path
path=os.getenv('PHONK_CONTROL')
def check():
    if not path:return
    while True:
        try:action=Path(path).read_text(encoding='ascii')
        except FileNotFoundError:return
        if action=='cancel':raise RuntimeError('Cancelled')
        if action!='pause':return
        time.sleep(.4)
