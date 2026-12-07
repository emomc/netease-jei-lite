# -*- coding: utf-8 -*-
"""Avoid redundant native layout and renderer updates for a live UI node."""
import copy
from functools import wraps

class UIChanges(object):
    """SDK SetVisible defaults to an immediate full-tree refresh; flush once."""
    def __init__(self,flush):self.flush=flush;self.depth=0;self.dirty=False
    def __enter__(self):self.depth+=1;return self
    def __exit__(self,*unused):
        self.depth-=1
        if not self.depth and self.dirty:
            self.dirty=False;self.flush()

def batch_ui(method):
    @wraps(method)
    def apply(node,*args,**kwargs):
        with node._ui_changes:return method(node,*args,**kwargs)
    return apply

class ControlCache(object):
    WRITES = frozenset(('SetVisible','SetPosition','SetSize','SetAlpha','SetSprite','SetText','SetUiItem','SetSpriteClipRatio','SetSpriteUV','SetSpriteUVSize'))
    def __init__(self, raw, owner, path, state=None, changes=None):
        self.raw=raw;self.owner=owner;self.path=path;self.state={} if state is None else state
        self._casts={};self.changes=changes

    def __getattr__(self,name):
        target=getattr(self.raw,name)
        if name.startswith('as') and callable(target):
            def cast():
                if name in self._casts:return self._casts[name]
                value=target()
                if value is not None:self._casts[name]=ControlCache(value,self.owner,self.path,self.state,self.changes)
                return self._casts.get(name)
            return cast
        if name not in self.WRITES:return target
        def write(*args,**kwargs):
            key=(args,kwargs)
            if name in self.state and self.state[name][0]==key:return self.state[name][1]
            if name=='SetVisible' and len(args)==1 and not kwargs and self.changes is not None and self.changes.depth:
                result=target(args[0],False);self.changes.dirty=True
            else:result=target(*args,**kwargs)
            if result is not False:self.state[name]=(copy.deepcopy(key),result)
            if name=='SetSize' and (len(args)>1 and args[1] or kwargs.get('resizeChildren')):
                for path,control in self.owner.items():
                    if path.startswith(self.path+'/'):control.state.clear()
            return result
        return write
