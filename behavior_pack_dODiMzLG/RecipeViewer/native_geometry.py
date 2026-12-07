# -*- coding: utf-8 -*-
"""Read a native inventory page without moving it or borrowing its bindings."""
import math
import time


class NativePageProbe(object):
    def __init__(self, host, root):
        self.host = host
        self.root = root
        self.control = None
        self.path = None
        self.next_search = 0

    def find(self):
        wrapper = '/variables_button_mappings_and_controls'
        roots = (wrapper+'/safezone_screen_matrix/inner_matrix/safezone_screen_panel/root_screen_panel',
                 '/root_screen_panel','/root_panel')
        candidates = [p+'/content_stack_panel/player_inventory' for p in roots]
        # Engine tree paths can omit the variables wrapper; normalize that form.
        try:
            paths = self.host.GetAllChildrenPath('/') or []
        except (AttributeError, RuntimeError):
            paths = []
        for path in paths:
            if not path.endswith('/player_inventory'):continue
            if '/rv_sidebar/' in path or '/rv_recipe_overlay/' in path:continue
            if path.startswith('/safezone_screen_matrix/'):
                candidates.append(wrapper+path)
            candidates.append(path)
        for path in candidates:
            try:
                control = self.host.GetBaseUIControl(path)
                if control is not None and control.GetVisible():
                    self.control, self.path = control, path
                    return
            except (AttributeError, RuntimeError):
                continue

    def read(self):
        if self.control is None:
            now = time.time()
            if now < self.next_search:return None
            self.next_search = now+.5
            self.find()
        if self.control is None:return None
        try:
            if not self.control.GetVisible():
                self.control = None
                return None
            x,y = self.control.GetGlobalPosition()
            width,height = self.control.GetSize()
            ox,oy = self.root.GetGlobalPosition()
            values = tuple(float(v) for v in (x-ox,y-oy,width,height))
            if any(math.isnan(v) or math.isinf(v) for v in values):return None
            if width <= 0 or height <= 0:return None
            return values
        except (AttributeError, RuntimeError, TypeError, ValueError, OverflowError):
            self.control = None
            self.next_search = time.time()+.5
            return None
