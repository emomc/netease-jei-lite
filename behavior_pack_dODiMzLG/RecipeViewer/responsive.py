# -*- coding: utf-8 -*-
"""Single native inventory page first; lay the gallery in the remaining space."""
import math

PAGE_SIZE = (176., 166.)  # Shipping common.root_panel, both vanilla UI layers.
CELL = 24.               # 512x299 reference: six columns, ten rows, original-size icons.
MAX_CELLS = 512          # Grow cell size at extreme UI resolutions, not blank space.


def plan(width, height, native=False, frame=None):
    # Keep `native` for callers of the old planner. A measured frame wins;
    # missing hosts use vanilla's centered single page, never a guessed shelf.
    frame = frame or ((width-PAGE_SIZE[0])/2., (height-PAGE_SIZE[1])/2.) + PAGE_SIZE
    x,y,page_width,page_height = frame
    cx,cy = x+page_width/2.,y+page_height/2.
    result = {'supported': False, 'mode': 'unavailable', 'frame': frame,
              'center': (cx,cy), 'gallery': (0.,0.,max(80.,width),max(80.,height)),
              'columns': 1, 'rows': 1, 'cell': CELL, 'capacity': 1,
              'compact': False, 'grid_top': 26, 'footer': 24,
              'cell_width': CELL, 'cell_height': CELL, 'icon_size': 18.}
    # Include JEI's tabs/category buttons as well as the native-sized card.
    if (page_width < 176 or page_height < 166 or min(x,cx-120) < 0 or
            min(y,cy-103) < 0 or x+page_width > width or y+page_height > height):
        return result
    left = x+page_width+6
    available_width = width-4-left
    if available_width >= 44:
        gallery = (left,0.,available_width,height)
        mode = 'side'
    else:
        # Never move the page to manufacture room for the gallery.
        top = y+page_height+6
        if height-top < 86:return result
        gallery = (4.,top,width-8,height-top)
        mode = 'bottom'
    compact = gallery[2] < 80
    grid_top,footer = (44,46) if compact else (26,24)
    grid_width,grid_height = gallery[2]-8,gallery[3]-grid_top-footer
    cell = max(CELL,math.ceil(math.sqrt(grid_width*grid_height/float(MAX_CELLS))))
    columns,rows = int(grid_width//cell),int(grid_height//cell)
    if columns < 1 or rows < 1:return result
    result.update(supported=True,mode=mode,gallery=gallery,columns=columns,
                  rows=rows,cell=cell,capacity=columns*rows,compact=compact,
                  grid_top=grid_top,footer=footer,
                  cell_width=grid_width/float(columns),cell_height=grid_height/float(rows),
                  icon_size=18.)
    return result
