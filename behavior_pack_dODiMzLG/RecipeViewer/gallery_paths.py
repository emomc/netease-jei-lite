# -*- coding: utf-8 -*-
"""Keep dynamically added gallery controls off the wide recipe panel."""
STATIC_CELLS = 60
BANK_SIZE = 32
OVERFLOW = '/gallery_overflow'


def bank_name(index):
    return 'bank_' + str((index-STATIC_CELLS)//BANK_SIZE)


def control_path(name):
    head = name.split('/',1)[0]
    if head.startswith('item_') and head[5:].isdigit():
        index = int(head[5:])
        if index >= STATIC_CELLS:
            return OVERFLOW+'/'+bank_name(index)+'/'+name
    return '/panel/'+name


def event_name(path):
    if path.startswith('/panel/'):
        return path[len('/panel/'):]
    if path.startswith(OVERFLOW+'/'):
        parts=path[len(OVERFLOW)+1:].split('/',1)
        if len(parts)==2 and control_path(parts[1])==path:
            return parts[1]
    return ''
