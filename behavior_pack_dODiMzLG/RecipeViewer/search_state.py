# -*- coding: utf-8 -*-
"""One client-session search filter; recipe selection/history stays per entry."""
from RecipeViewer.catalog import text

class SearchState(object):
    def __init__(self):self.query=u'';self.mod=None;self.revision=0;self.initialized=False
    def initialize(self,legacy):
        if not self.initialized:self.set(legacy.get('query',u''),legacy.get('mod'))
        return self.query,self.mod,self.revision
    def set(self,query,mod=None):
        query=text(query,128);mod=None if mod is None else text(mod,128)
        if not self.initialized or (query,mod)!=(self.query,self.mod):
            self.query=query;self.mod=mod;self.revision+=1;self.initialized=True
        return self.revision
