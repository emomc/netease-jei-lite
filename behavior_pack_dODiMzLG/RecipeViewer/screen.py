# -*- coding: utf-8 -*-
"""Native ModSDK screen adapter. Does not alter inventories or native screens."""
import time
import types
import client.extraClientApi as clientApi
from RecipeViewer.catalog import UNICODE, Catalog, ContractError, text
from RecipeViewer.view import Browser
from RecipeViewer.vanilla import OWNER
from RecipeViewer.stations import COOKING_TAGS
from RecipeViewer.operations import item_lines
from RecipeViewer.ui_cache import ControlCache,UIChanges,batch_ui
from RecipeViewer.layouts import LayoutRenderer, MAX_SLOTS, MAX_IMAGES, plan as layout_plan
from RecipeViewer.text_layout import wrap_lines
from RecipeViewer.responsive import plan as responsive_plan
from RecipeViewer.native_geometry import NativePageProbe
from RecipeViewer.gallery_paths import control_path, event_name, bank_name, OVERFLOW
from RecipeViewer.crafting_display import display_outputs, is_grid, compact_grid

ViewBinder = clientApi.GetViewBinderCls()
PYTHON2 = UNICODE is not str
ROLE_NAMES = {'ingredient': u'食材', 'tool': u'工具', 'container': u'容器',
              'catalyst': u'催化剂', 'output': u'产物'}

def native(value):
    return value.encode('utf-8') if PYTHON2 else value

def service():
    return clientApi.GetSystem('RecipeViewer', 'ClientSystem')

class LauncherScreen(clientApi.GetScreenNodeCls()):
    def Create(self):
        button = self.GetBaseUIControl('/open').asButton()
        button.AddTouchEventParams({'isSwallow': True})
        button.SetButtonTouchUpCallback(self.open)

    def open(self, args):
        system = service()
        if system is not None:
            system.open_viewer()

class BrowserScreen(clientApi.GetScreenNodeCls()):
    sidebar_only=False
    local_editor=True
    gallery_enabled=True
    def __init__(self, namespace, name, param):
        super(BrowserScreen, self).__init__(namespace, name, param)
        system = (param or {}).get('system') or service()
        self.system=system
        self._ui_changes=UIChanges(lambda:getattr(self,'host',self).UpdateScreen(False))
        self.browser = Browser(system.catalog if system is not None else Catalog(), 60, deferred=True)
        self.browser.display_overlay=getattr(system,'display_overlay',None)
        self.browser.information = getattr(system, 'recipe_information', {})
        self.browser.operations = getattr(system, 'dynamic_operations', None)
        self.browser.query_handlers=getattr(system,'query_handlers',None)
        self.browser.item_metadata = getattr(system, 'item_metadata', {})
        self.browser.visibility=getattr(system,'item_visibility',None)
        self.browser.shared_cache=getattr(system,'gallery_cache',None)
        self.browser.lookup_results=system.lookups if system is not None and hasattr(system,'lookups') else {}
        self._pending_selection=None
        self._lookup_target=None;self._lookup_feedback=None
        self.initial = param or {}; self.type_page = 0; self.visible_types = []
        self._shared_search_revision=-1;self._search_event_until=0
        self.editor = u''; self._search_pending=False;self._search_due=0;self._search_editing=False;self.slot_page = 0; self.visible_items = []; self.visible_slots = []
        self._known = dict((key,True) for key in getattr(system,'item_metadata',{})); self._destroyed = False; self._created = False
        self._controls_cache = {};self._pages_key=None;self._pages=[]
        self._gallery_capacity=60;self._gallery_pending={};self._gallery_drawn={};self._gallery_bound=set()
        self._gallery_banks={}
        self._gallery_highlight_name=None
        self._last_rotate = time.time(); self._waiting = None
        self._provider_marks_due=0;self._provider_marks=set();self._provider_slots={}
        self.detail_open = False; self.detail_pages = []; self.detail_page = 0
        self.config_open = False; self._actions = {}; self.hovered_item = None; self._hover_name = None
        self.settings = getattr(system, 'view_settings', {'advanced_tooltips': False, 'dark_sidebar': True,
                                                        'auto_rotate': True, 'click_mode': 'recipes'})
        self._tooltip_size = (80, 20); self.furnace_items = {}
        self._layout_size = None; self._panel_shift = 0; self._panel_shift_y = 0
        self._responsive = None; self._layout_hidden = {}; self._layout_key = None
        self.info_page = 0; self.info_pages = []; self._info_id = None
        self._tab_category = None
        self._absolute_controls = set()
        self._normal_controls = ['background', 'sidebar_background', 'search', 'category', 'config', 'item_prev', 'item_next',
                                 'recipe_prev', 'recipe_next', 'item_page', 'recipe_page',
                                 'status', 'generic_prev', 'generic_next', 'generic_page']
        self._normal_controls += ['item_' + str(i) for i in range(60)]
        self._normal_controls += ['slot_' + str(i) for i in range(8)]
        self._normal_controls += ['craft_' + str(i) for i in range(9)] + ['craft_output', 'craft_arrow']
        self._normal_controls += ['row1_craft_' + str(i) for i in range(9)] + ['row1_craft_output', 'row1_craft_arrow', 'category_prev', 'category_next']
        self._craft_results={};self._craft_result_bound=set();self._craft_default_geometry={}
        self._normal_controls += [prefix+'craft_extra_'+str(i) for prefix in ('','row1_') for i in range(7)]
        self._normal_controls += ['recipe_card_0', 'recipe_card_1', 'category_icon', 'type_prev', 'type_next',
                                 'shapeless_0', 'shapeless_1', 'operation_plus', 'operation_arrow', 'information_text', 'operation_note']
        self._normal_controls += ['type_tab_' + str(i) for i in range(7)]
        self._normal_controls += ['enchantment_entry','brewing_background','brewing_arrow','brewing_bubbles','brewing_heat','brewing_bottle_1','brewing_bottle_2']
        self._normal_controls+=['transfer_0','transfer_1']
        self.brewing_items={};self._brewing_active=False;self._last_brew_frame=-100
        self.custom_items = {}; self.custom_tips = {}; self.custom_animations = {}; self.layout_renderer = LayoutRenderer(self)
        self._normal_controls += ['custom_background', 'custom_background_1', 'custom_summary']
        self._normal_controls += ['custom_slot_' + str(i) for i in range(MAX_SLOTS * 2)]
        self._normal_controls += ['custom_image_' + str(i) for i in range(MAX_IMAGES * 2)]
        self._fuel_index=0;self._last_fuel_rotate=time.time()
        for prefix in ('furnace_', 'row1_furnace_'):
            self._normal_controls += [prefix + name for name in ('input', 'output', 'fuel', 'flame', 'arrow', 'time')]
        self.visible_row1 = [None] * 9; self.row1_output = None
        self.visible_craft = [None] * 9; self.craft_output = None
        self._item_comp = clientApi.GetEngineCompFactory().CreateItem(clientApi.GetLevelId())

    def _control(self, name):
        if name in ('slot_prev', 'slot_next', 'slot_page'):
            name = {'slot_prev': 'generic_prev', 'slot_next': 'generic_next', 'slot_page': 'generic_page'}[name]
        if name not in self._controls_cache:
            raw=self.GetBaseUIControl(control_path(name))
            if raw is None:return None
            self._controls_cache[name]=ControlCache(raw,self._controls_cache,name,changes=self._ui_changes)
        return self._controls_cache[name]

    def _label(self, name, value):
        self._control(name).asLabel().SetText(native(value))

    def _place(self, name, x, y):
        control = (self.GetBaseUIControl('/panel' if name=='@panel' else OVERFLOW)
                   if name in ('@panel','@overflow') else self._control(name))
        if name not in self._absolute_controls:
            control.SetAnchorFrom('top_left'); control.SetAnchorTo('top_left')
            self._absolute_controls.add(name)
        control.SetPosition((x,y))

    def _bind(self, name, callback=None):
        button = self._control(name).asButton()
        button.AddTouchEventParams({'isSwallow': True})
        if callback is not None:
            self._actions[name] = callback
        button.SetButtonTouchUpCallback(self._callback(self.on_button))
        return button

    def _callback(self, method):
        return method

    def _event_name(self, args):
        path = args.get('ButtonPath', '') if isinstance(args, dict) else ''
        return event_name(path)

    def _event_item(self, name):
        if name in self._craft_results:return self._craft_results[name]
        if name in self.custom_items:return self.custom_items[name]
        if name=='enchantment_entry':return {'id':'minecraft:enchanted_book','aux':0,'display_name':u'附魔说明'}
        if name in self.brewing_items:return self.brewing_items[name]
        if name.startswith('type_tab_') and name[len('type_tab_'):].isdigit():
            index = int(name[len('type_tab_'):])
            return self.visible_types[index].get('icon') if index < len(self.visible_types) else None
        if name == 'category_icon':
            definition = self.browser.catalog.recipe_type(self.browser.category)
            return definition.get('icon') if definition else None
        if name in self.furnace_items:
            return self.furnace_items[name]
        for prefix, rows in (('item_', self.visible_items), ('slot_', self.visible_slots),
                             ('craft_', self.visible_craft), ('row1_craft_', self.visible_row1)):
            suffix = name[len(prefix):] if name.startswith(prefix) else ''
            if suffix.isdigit():
                index = int(suffix)
                if index < len(rows):
                    row = rows[index]
                    return row.get('item') if row and prefix == 'slot_' else row
        return self.craft_output if name == 'craft_output' else (self.row1_output if name == 'row1_craft_output' else None)

    def on_button(self, args):
        self._search_editing=False;self.flush_search(force=True)
        name = self._event_name(args)
        if name not in ('transfer_0','transfer_1') or self._hover_name!=name:self.clear_hover({})
        if name in ('transfer_0','transfer_1'):
            rows=self.browser.recipes();pages=self.recipe_pages();index=int(name[-1])
            if pages and index<len(pages[self.recipe_page_index()]):
                self.system.request_transfer(rows[pages[self.recipe_page_index()][index]],self.initial.get('container'))
            return
        if name.startswith('type_tab_') and name[len('type_tab_'):].isdigit():
            index = int(name[len('type_tab_'):])
            if index < len(self.visible_types):
                if self.browser.selected:
                    self.browser.category = self.visible_types[index]['id']; self.browser.recipe_index = 0
                else: self.browser.browse_type(self.visible_types[index]['id'])
                self.slot_page = 0; self.refresh()
            return
        if name in ('type_prev', 'type_next'):
            self.type_page = (self.type_page + (-1 if name == 'type_prev' else 1)) % max(1,(len(self.browser.visible_types())+6)//7); self.refresh(); return
        if name == 'category_icon':
            if self.browser.category: self.browser.browse_type(self.browser.category); self.refresh()
            return
        if name in self._actions:
            self._actions[name](args)
            return
        paging = {'item_prev': (self.item_turn, -1), 'item_next': (self.item_turn, 1),
                  'recipe_prev': (self.recipe_turn, -1), 'recipe_next': (self.recipe_turn, 1),
                  'generic_prev': (self.slot_turn, -1), 'generic_next': (self.slot_turn, 1),
                  'detail_panel/prev': (self.detail_turn, -1), 'detail_panel/next': (self.detail_turn, 1)}
        if name in paging:
            callback, step = paging[name]; callback(step)
            return
        row = self._event_item(name)
        if row is not None:
            self._select(row,self.settings['click_mode'])

    @batch_ui
    def on_hover(self, args):
        self.clear_transfer_marks()
        name=self._event_name(args);self._hover_name=name;self._last_hover_args=dict(args)
        row=self._event_item(name);self.hovered_item=row
        self.set_gallery_highlight(name if row is not None else None)
        if name in ('transfer_0','transfer_1'):
            self.show_transfer(name)
        elif row is not None:
            self.show_item(row)
            if self.custom_tips.get(name):self.show_tooltip(self._tooltip_message + u'\n' + self.custom_tips[name])
        elif self.custom_tips.get(name):self.show_tooltip(self.custom_tips[name])
        else:self.clear_hover({});return
        self.position_tooltip(args)

    def position_tooltip(self,args):
        try:
            width,height=self.GetBaseUIControl('/panel').GetSize();box_width,box_height=self._tooltip_size
            x=max(0,min(width-box_width,float(args['TouchPosX'])+12))
            y=max(0,min(height-box_height,float(args['TouchPosY'])-box_height))
            self._place('tooltip',x+4-self._panel_shift,y+3-self._panel_shift_y)
            self._place('tooltip_background',x-self._panel_shift,y-self._panel_shift_y)
        except (KeyError,TypeError,ValueError):pass

    def show_transfer(self,name):
        from RecipeViewer.transfer import plan, identity_resolver
        from RecipeViewer.transfer_api import binding
        pages=self.recipe_pages();index=int(name[-1]);context=self.initial.get('container')
        message=u'请从背包或工作台打开配方'
        if pages and index<len(pages[self.recipe_page_index()]):
            recipe=self.browser.recipes()[pages[self.recipe_page_index()][index]]
            capability=binding(self.browser.catalog,recipe,context)
            if capability and capability['handler']=='provider':
                preview=self.system.transfer_preview(recipe,context)
                self.refresh_provider_marks(force=True,preview=preview)
                self.show_tooltip(preview['text']);return
            if capability is None:
                self.show_tooltip(message);return
            try:
                comp=clientApi.GetEngineCompFactory().CreateItem(clientApi.GetLocalPlayerId())
                preview=plan(recipe,comp.GetPlayerAllItems(0,True),context,allow_partial=True,resolver=identity_resolver(comp),native_crafting=True)
                missing=preview['missing']
                prefix='row1_craft_' if index else 'craft_'
                for value in missing:self._control(prefix+str(value['cell'])+'/missing').SetVisible(True)
                if missing:message=u'缺少材料'
                else:message=u'点击放入一份；Shift＋点击尽量填满' if capability['supports_max'] else u'点击放入一份'
                if self.system is not None:self.system.request_transfer_preview(recipe,context,self,name)
            except ValueError as error:
                message=u'此配方需要工作台' if str(error)=='grid_too_small' else u'该配方暂不支持填料'
            except (AttributeError,RuntimeError,TypeError):message=u'暂时无法读取背包材料'
        self.show_tooltip(message)

    @batch_ui
    def toggle_config(self, args):
        if self._layout_guard():return
        self.config_open = not self.config_open
        self.clear_hover({})
        for name in self._normal_controls:
            self._control(name).SetVisible(not self.config_open)
        self._control('config_panel').SetVisible(self.config_open)
        if self.config_open:
            self._settings_labels()
        else:
            self.refresh()

    def _settings_labels(self):
        self._label('config_panel/advanced/label', u'开' if self.settings['advanced_tooltips'] else u'关')
        self._label('config_panel/density/label', u'较深' if self.settings['dark_sidebar'] else u'较浅')
        self._label('config_panel/rotation/label', u'开' if self.settings['auto_rotate'] else u'关')
        self._label('config_panel/click_mode/label', u'配方' if self.settings['click_mode'] == 'recipes' else u'用途')

    def setting_advanced(self, args):
        self.settings['advanced_tooltips'] = not self.settings['advanced_tooltips']; self._settings_labels()

    def setting_density(self, args):
        self.settings['dark_sidebar'] = not self.settings['dark_sidebar']; self._settings_labels()
        node=self if self.gallery_enabled else self.system.sidebar
        if node is not None:node._control('sidebar_background').SetAlpha(.18 if self.settings['dark_sidebar'] else .03)

    def setting_rotation(self, args):
        self.settings['auto_rotate'] = not self.settings['auto_rotate']; self._settings_labels()

    def setting_click_mode(self, args):
        self.settings['click_mode'] = 'uses' if self.settings['click_mode'] == 'recipes' else 'recipes'
        self._settings_labels()

    def query_hovered(self, mode):
        if self.hovered_item is None or self.config_open or self.detail_open:
            return
        row = self.hovered_item;name=self._hover_name;args=getattr(self,'_last_hover_args',{})
        if not self._select(row,mode):return
        current=self._event_item(name) if name else None
        if current and self.browser._key(current)==self.browser._key(row):self.on_hover(args)

    def _gallery_controls(self):
        return ['sidebar_background', 'search', 'config', 'item_prev', 'item_next',
                'item_page'] + ['item_' + str(i) for i in range(self._gallery_capacity)]

    @batch_ui
    def _layout_guard(self):
        if self._responsive is None or self._responsive['supported']:
            return False
        names = (self._gallery_controls() if self.sidebar_only and self.gallery_enabled
                 else self._normal_controls + ['detail_panel', 'config_panel'])
        names += ['tooltip', 'tooltip_background']
        if isinstance(self, NativeSidebar) and self.gallery_enabled:
            names += ['search_activate', 'search_clear']
        for name in names:
            control = self._control(name)
            if name not in self._layout_hidden:
                self._layout_hidden[name] = control.GetVisible()
            control.SetVisible(False)
        if not (self.sidebar_only and self.gallery_enabled):
            width, height = self._layout_size
            self._place('status', max(0, (width - 152) / 2.), max(0, (height - 38) / 2.))
            self._label('status', self._responsive.get('error', u'界面空间不足\n请横屏或调小游戏 UI 缩放'))
            self._control('status').SetVisible(True)
            self._control('overlay_close').SetVisible(True)
        return True

    def bind_gallery_cell(self,index):
        if index in self._gallery_bound:return
        button=self._bind('item_'+str(index))
        button.AddHoverEventParams()
        button.SetButtonHoverInCallback(self._callback(self.on_hover))
        button.SetButtonHoverOutCallback(self._callback(self.clear_hover))
        button.SetButtonTouchDownCallback(self._callback(self.on_hover))
        button.SetButtonTouchCancelCallback(self._callback(self.clear_hover))
        self._gallery_bound.add(index)

    def ensure_gallery_capacity(self,capacity):
        missing=[i for i in range(60,min(capacity,self._gallery_capacity)) if i not in self._gallery_bound]
        if capacity <= self._gallery_capacity and not missing:return True
        host=getattr(self,'host',self);overflow=self.GetBaseUIControl(OVERFLOW)
        start=self._gallery_capacity
        try:
            for index in range(start,capacity):
                bank=bank_name(index)
                if bank not in self._gallery_banks:
                    parent=host.CreateChildControl('rv_ui.gallery_bank',bank,overflow,False)
                    if parent is None:raise RuntimeError('gallery bank creation returned no control')
                    self._gallery_banks[bank]=parent
                parent=self._gallery_banks[bank]
                name='item_'+str(index)
                if host.CreateChildControl('rv_ui.gallery_cell_dynamic',name,parent,False) is None:
                    raise RuntimeError('gallery cell creation returned no control')
                self._gallery_capacity=index+1
                self._normal_controls.append(name)
            # Complete a batch once before resolving children and binding input.
            host.UpdateScreen(True)
            for index in missing+list(range(start,self._gallery_capacity)):self.bind_gallery_cell(index)
            return True
        except (AttributeError,RuntimeError) as error:
            if self._gallery_capacity > start:
                try:host.UpdateScreen(True)
                except (AttributeError,RuntimeError):pass
            if self.system is not None:self.system.log('gallery_capacity_error',
                {'required':capacity,'created':self._gallery_capacity,'reason':str(error)})
            return False

    def layout_attached_tabs(self,frame):
        x,y,w,h=frame;dx,dy=self._panel_shift,self._panel_shift_y
        # Share the frame edge and overlap its four-unit native border.
        for name,offset in (('category_icon',5),('enchantment_entry',33)):
            self._place(name,x-20-dx,y+offset-dy)
            self._control(name).SetSize((24,24),True)
        # Reserve the right end for close; keep all tabs attached to the body.
        for left,right,label,offset in (('category_prev','category_next','category',7),
                                         ('recipe_prev','recipe_next','recipe_page',23)):
            self._place(left,x+6-dx,y+offset-dy)
            self._place(right,x+w-18-dx,y+offset-dy)
            self._place(label,x+(w-104)/2.-dx,y+offset-2-dy)
        tab_left=x+(w-174)/2.
        self._place('type_prev',tab_left-dx,y-13-dy)
        self._control('type_prev').SetSize((14,14),True)
        for index in range(7):
            self._place('type_tab_'+str(index),tab_left+14+18*index-dx,y-16-dy)
            self._control('type_tab_'+str(index)).SetSize((18,20),True)
        self._place('type_next',tab_left+140-dx,y-13-dy)
        self._control('type_next').SetSize((14,14),True)

    def page_frame(self):
        return None

    @batch_ui
    def resize_grid(self):
        width, height = self.GetBaseUIControl('/panel').GetSize()
        if height < 80 or width < 160:
            return False  # The first Create can precede native layout sizing.
        frame = self.page_frame()
        geometry = responsive_plan(width, height, frame=frame)
        sidebar = self.sidebar_only and self.gallery_enabled
        key = ((width,height,geometry['supported'],geometry['gallery'],geometry['cell'])
               if sidebar else (width,height,frame))
        if self._layout_size == (width, height) and self._layout_key == key:return False
        self._layout_size = (width, height);self._layout_key = key
        self._responsive = geometry
        if self.system is not None:
            probe = getattr(self, '_native_page_probe', None)
            self.system.log('responsive_layout', {'controller': type(self).__name__,
                'viewport': (width,height), 'page': geometry['frame'],
                'gallery': geometry['gallery'], 'mode': geometry['mode'],
                'columns':geometry['columns'],'rows':geometry['rows'],
                'capacity':geometry['capacity'],'cell':geometry['cell'],
                'cell_width':geometry['cell_width'],'cell_height':geometry['cell_height'],
                'icon_size':geometry['icon_size'],
                'frame_source': 'native_page' if frame else 'vanilla_center',
                'native_path': probe.path if probe is not None and frame else None})
        sidebar = self.sidebar_only and self.gallery_enabled
        cx, cy = geometry['center']
        shift = 0 if sidebar else cx - width / 2.
        shift_y = 0 if sidebar else cy - height / 2.
        self._panel_shift, self._panel_shift_y = shift, shift_y
        self._place('@panel', shift, shift_y)
        if self.gallery_enabled:self._place('@overflow',shift,shift_y)
        if not sidebar and self.gallery_enabled:
            self._place('scene_fade', -shift, -shift_y)
        # A visible touch close control is also needed by the standalone screen.
        if not sidebar:
            fx,fy,fw,fh = geometry['frame']
            self.layout_attached_tabs(geometry['frame'])
            self._control('background').SetSize((fw,fh))
            self._place('background',fx-shift,fy-shift_y)
            close_x, close_y = (fx+fw-18, fy-14) if geometry['supported'] else (width-20, 4)
            self._place('overlay_close', close_x-shift, close_y-shift_y)
            self._control('overlay_close').SetSize((18, 18), True)
            self._control('overlay_close').SetVisible(True)
        for name, visible in self._layout_hidden.items():
            self._control(name).SetVisible(visible)
        if self._layout_hidden and not sidebar:
            self._control('status').SetAnchorFrom('center')
            self._control('status').SetAnchorTo('top_left')
            self._control('status').SetPosition((-76, -28))
            self._absolute_controls.discard('status')
        self._layout_hidden = {}
        left, top, shelf, area_height = geometry['gallery']
        cell = geometry['cell']
        self._grid_geometry = (width, shelf, cell, shift)
        if self._layout_guard():return True
        if not self.gallery_enabled:return True
        self._control('sidebar_background').SetSize((shelf, area_height))
        self._place('sidebar_background', left-shift, top-shift_y)
        capacity = geometry['capacity']
        if not self.ensure_gallery_capacity(capacity):
            geometry['supported']=False
            geometry['error']=u'\u7269\u54c1\u680f\u52a0\u8f7d\u5931\u8d25\uff0c\u8bf7\u91cd\u65b0\u6253\u5f00\u754c\u9762'
            self._layout_guard()
            return True
        for index in range(self._gallery_capacity):
            if index >= capacity:
                self._control('item_' + str(index)).SetVisible(False)
                self._gallery_pending.pop(index, None)
            else:self.layout_gallery_cell(index)
        bottom = top + area_height
        compact = geometry['compact']
        self._control('search').SetSize((shelf-(8 if compact else 32),18), True)
        self._place('search',left+4-shift,bottom-(44 if compact else 22)-shift_y)
        self._control('config').SetSize((18,18), True)
        self._place('config',left+shelf-22-shift,bottom-22-shift_y)
        for name,pos,size in [('item_prev',(left+4-shift,top+4-shift_y),(16,14)),
                              ('item_next',(left+shelf-20-shift,top+4-shift_y),(16,14)),
                              ('item_page',((left+4 if compact else left+23)-shift,
                                            top+(22 if compact else 5)-shift_y),
                               (shelf-(8 if compact else 46),14))]:
            self._place(name,*pos);self._control(name).SetSize(size, True)
        self.browser.page_size = capacity
        self.browser._serial = -1
        self.clear_hover({})
        return True

    def layout_gallery_cell(self,index):
        geometry = self._responsive
        left, top, shelf, area_height = geometry['gallery']
        cell_width,cell_height=geometry['cell_width'],geometry['cell_height']
        columns=geometry['columns']
        self._place('item_'+str(index),left+4+(index%columns)*cell_width-self._panel_shift,
                    top+geometry['grid_top']+(index//columns)*cell_height-self._panel_shift_y)
        self._control('item_'+str(index)).SetSize((cell_width,cell_height),True)
        size=geometry['icon_size'];icon='item_'+str(index)+'/icon'
        self._control(icon).SetSize((size,size),True)
        self._place(icon,(cell_width-size)/2,(cell_height-size)/2)

    @batch_ui
    def Create(self):
        build_started=time.time()
        self._created = True
        self.resize_grid();layout_done=time.time()
        for name, callback in [('overlay_close', self.close), ('config', self.toggle_config),
                               ('config_panel/advanced', self.setting_advanced), ('config_panel/density', self.setting_density),
                               ('config_panel/rotation', self.setting_rotation), ('config_panel/click_mode', self.setting_click_mode),
                               ('category_prev', self.category_previous), ('category_next', self.category),
                               ('category_icon', self.category_all),
                               ('config_panel/more', self.more), ('config_panel/close', self.toggle_config),
                               ('config_panel/enchantments', self.enchantment_reference),
                               ('config_panel/coverage',self.coverage_details),
                               ('enchantment_entry', self.enchantment_guide),
                               ('detail_panel/close', self.close_details)]:
            if self.gallery_enabled or name!='config':self._bind(name, callback)
        for name in ('detail_panel/prev', 'detail_panel/next', 'item_prev', 'item_next',
                     'recipe_prev', 'recipe_next', 'generic_prev', 'generic_next', 'type_prev', 'type_next','transfer_0','transfer_1'):
            if self.gallery_enabled or name not in ('item_prev','item_next'):self._bind(name)
        if self.gallery_enabled:
            for index in range(self._gallery_capacity):self.bind_gallery_cell(index)
        cells = ['slot_' + str(i) for i in range(8)]
        cells += ['craft_' + str(i) for i in range(9)] + ['craft_output']
        cells += ['row1_craft_' + str(i) for i in range(9)] + ['row1_craft_output']
        cells += ['furnace_input', 'furnace_output','furnace_fuel', 'row1_furnace_input', 'row1_furnace_output','row1_furnace_fuel','brewing_bottle_1','brewing_bottle_2']
        cells += ['type_tab_' + str(i) for i in range(7)] + ['transfer_0','transfer_1']
        cells += ['custom_slot_' + str(i) for i in range(MAX_SLOTS * 2)]
        cells += ['custom_image_' + str(i) for i in range(MAX_IMAGES * 2)]
        if not self.gallery_enabled:cells=[name for name in cells if not name.startswith('item_')]
        for name in cells:
            button = self._bind(name)
            button.AddHoverEventParams()
            button.SetButtonHoverInCallback(self._callback(self.on_hover))
            button.SetButtonHoverOutCallback(self._callback(self.clear_hover))
        bind_done=time.time()
        edit = self._control('search').asTextEditBox() if self.gallery_enabled else None
        if edit is not None:edit.SetEditTextMaxLength(128); edit.SetEditText(native(self.editor))
        self._control('detail_panel').SetVisible(False)
        self._control('config_panel').SetVisible(False)
        self._control('tooltip').SetVisible(False)
        self._control('tooltip_background').SetVisible(False)
        if self.gallery_enabled:self._control('sidebar_background').SetAlpha(.18 if self.settings['dark_sidebar'] else .03)
        state=getattr(self.system,'browser_state',{})
        self.restore_search(state)
        if edit is not None:edit.SetEditText(native(self.editor))
        if self.browser.selected and not self.browser.recipes():
            self.browser.selected=None;self.browser.category=None
        pending_item=self.initial.get('item')
        if pending_item and self.browser.try_select(pending_item,self.initial.get('mode','recipes')):
            self.slot_page=0;pending_item=None
        self.editor=self.browser.query
        if edit is not None:edit.SetEditText(native(self.editor))
        if self.local_editor:self.update_editor_display()
        prepare_done=time.time()
        self.refresh()
        if pending_item:self.defer_lookup(pending_item,self.initial.get('mode','recipes'))
        if self.initial.get('settings'):
            self.toggle_config({})
        if self.system is not None:self.system.log('viewer_created',{'build_ms':round((time.time()-build_started)*1000,2),'items':len(self.visible_items),
            'layout_ms':round((layout_done-build_started)*1000,2),'bind_ms':round((bind_done-layout_done)*1000,2),
            'prepare_ms':round((prepare_done-bind_done)*1000,2),'draw_ms':round((time.time()-prepare_done)*1000,2)})

    def category_all(self, args):
        if self.browser.category:
            self.browser.browse_type(self.browser.category); self.refresh()

    def more(self, args):
        self.config_open = False; self._control('config_panel').SetVisible(False)
        row = self.browser.recipe(); selected = self.browser.selected
        lines = []
        if selected:
            meta = self.browser.catalog.describe_item({'id': selected['id'], 'aux': selected['aux']})
            lines += [meta['name'], selected['id'] + u':' + str(selected['aux'])]
        if row:
            definition = self.browser.catalog.recipe_type(row['type'])
            duration = u'耗时 ' + str(row['time']) + u' 秒' if row.get('time_known', True) else u'耗时：由引擎决定'
            if row.get('grid') is not None and row['time'] == 0:
                duration = u'即时合成'
            lines += [definition['title'], row['id'], duration]
            if row.get('grid') is not None:
                for y in range(3):
                    cells = [u'空' if slot is None else str(slot + 1) for slot in row['grid'][y * 3:y * 3 + 3]]
                    lines.append(u'排列 ' + u' | '.join(cells))
            for slot in self.browser.slots():
                lines.append(ROLE_NAMES[slot['role']] + u' ×' + str(slot['count']) + u' ' +
                             slot['item']['id'] + (u'' if row.get('dynamic') else u' · 概率 ' + str(int(slot['probability'] * 100)) + u'%'))
                lines += item_lines(slot['item'])
            lines += row['conditions'] + [row['note']]
        if not lines:
            lines = [u'尚无可显示详情，请先选择物品']
        self.show_detail_lines(lines)

    def coverage_details(self,args):
        self.config_open=False;self._control('config_panel').SetVisible(False)
        status=getattr(self.system,'vanilla_status',None) or {}
        lines=[u'配方读取检查',u'已查询目标：'+str(status.get('scanned',0))+u' / '+str(status.get('total',0)),
            u'已识别配方：'+str(status.get('recipes',0)),u'查询失败：'+str(status.get('query_errors',0)),
            u'解析拒绝：'+str(status.get('parse_rejected',0)),u'尚未查询：'+str(max(0,status.get('total',0)-status.get('scanned',0))),
            u'已查询不代表所有配方都已覆盖。',u'查询为空、接口失败、解析拒绝分别记录。',
            u'读取完成后保存逐项目标报告，可用来核对遗漏。']
        if self.browser.selected:
            value={'id':self.browser.selected['id'],'aux':self.browser.selected.get('aux',0)}
            lines += [u'当前物品配方：'+str(len(self.browser.catalog.find_recipes(value))),
                u'当前物品用途：'+str(len(self.browser.catalog.find_uses(value)))]
        self.show_detail_lines(lines)

    @batch_ui
    def show_detail_lines(self,lines):
        if self._layout_guard():return
        wrapped = []
        for line in lines:
            wrapped.extend([line[i:i + 28] for i in range(0, len(line), 28)] or [u''])
        self.detail_pages = [u'\n'.join(wrapped[i:i + 10]) for i in range(0, len(wrapped), 10)]
        self.detail_page = 0; self.detail_open = True
        self.clear_hover({})
        for name in self._normal_controls:
            self._control(name).SetVisible(False)
        self._control('detail_panel').SetVisible(True)
        self.detail_turn(0)

    def enchantment_guide(self, args):
        if self.config_open: self.toggle_config(args)
        dynamic=getattr(self.system,'dynamic_operations',None)
        current=dynamic.for_type('recipe_viewer:information/enchanting') if dynamic else []
        self.browser.browse_type('recipe_viewer:information/enchanting' if current else 'recipe_viewer:information/anvil'); self.refresh()

    def enchantment_reference(self,args):
        if self.config_open:self.toggle_config(args)
        self.browser.browse_type('recipe_viewer:information/enchanting');self.refresh()

    def detail_turn(self, step):
        if not self.detail_open:
            return
        self.detail_page = max(0, min(len(self.detail_pages) - 1, self.detail_page + step))
        self._label('detail_panel/text', self.detail_pages[self.detail_page])
        self._label('detail_panel/page', str(self.detail_page + 1) + u' / ' + str(len(self.detail_pages)))

    @batch_ui
    def close_details(self, args):
        self.detail_open = False
        self._control('detail_panel').SetVisible(False)
        for name in self._normal_controls:
            self._control(name).SetVisible(True)
        self.clear_hover({})
        self.refresh()

    def _edit_value(self,args):
        value=args
        if isinstance(args,dict):value=next((args[k] for k in ('Text','text','EditText','editText','value') if k in args),None)
        if value is None:return None
        try:return text(value.decode('utf-8') if isinstance(value,bytes) else value,128)
        except (ContractError,UnicodeError):return None

    @ViewBinder.binding(ViewBinder.BF_EditChanged | ViewBinder.BF_EditFinished)
    def on_search_input(self,args):
        if not getattr(self,'_edit_logged',False):
            self._edit_logged=True
            system=self.system
            if system is not None:system.log('search_callback',{'route':'percent_method','keys':sorted(args) if isinstance(args,dict) else [],'characters':len(self._edit_value(args) or '')})
        return self.on_search_changed(args)

    def on_search_changed(self,args,from_control=False):
        value=self._edit_value(args)
        if value is None:return 0
        if not from_control:self._search_event_until=time.time()+.15
        self._search_editing=True
        if value!=self.editor:
            if not self._search_pending:
                self._search_started=time.time();self._search_due=self._search_started+.05
            self.editor=value;self._search_pending=True;self.publish_search()
            if self.local_editor:self.update_editor_display()
            self.clear_hover({})
        return 1  # Refresh the bound text, without rebuilding the item/recipe controls.

    def update_editor_display(self):
        self._label('search/rv_native_search_display',self.editor)
        self._control('search/rv_native_placeholder').SetVisible(not self.editor)

    def on_search_finished(self,args):
        self.on_search_changed(args);self._search_editing=False;self.flush_search(force=True)
        return 1

    def flush_search(self,force=False):
        if self._search_pending and (force or time.time()>=self._search_due):
            started=time.time();rows=self.browser._rows
            self._search_pending=False;self.browser.search(self.editor,self.browser.mod);self.slot_page=0
            self.publish_search()
            filtered=time.time()
            if rows is self.browser._rows:self.refresh_gallery()
            else:self.refresh()
            if self.system is not None and time.time()-getattr(self,'_last_search_log',-100)>=1:
                self._last_search_log=time.time()
                self.system.log('search_timing',{'characters':len(self.editor),'results':len(self.browser._results),
                    'filter_ms':round((filtered-started)*1000,2),'render_ms':round((time.time()-filtered)*1000,2),
                    'latency_ms':round((time.time()-getattr(self,'_search_started',started))*1000,2)})

    def poll_search(self):
        self.pull_search()
        # A native host cannot own this ScreenNode's binders; read its unique editor.
        # The J page also needs a fallback when its edit callback never arrives.
        # Brief event protection allows a stale native read to catch up; it must
        # never permanently disable later native input after an initial callback.
        native_active=isinstance(self,NativeSidebar) and self._native_search_active
        standalone_fallback=(not self.sidebar_only and self.gallery_enabled and self.is_active()
            and not self.config_open and not self.detail_open)
        if native_active or standalone_fallback:
            value=self._edit_value(self._control('search').asTextEditBox().GetEditText())
            if standalone_fallback and self.system is not None:
                probe=(value is not None,len(value or ''),len(self.editor),self._search_pending)
                if probe!=getattr(self,'_search_probe',None) or time.time()-getattr(self,'_search_probe_at',0)>=10:
                    self._search_probe=probe;self._search_probe_at=time.time()
                    self.system.log('search_input_probe',{'route':'standalone_native','read_available':probe[0],
                        'native_characters':probe[1],'model_characters':probe[2],'pending':probe[3]})
            if standalone_fallback and value!=self.editor and time.time()<self._search_event_until:value=None
            elif value==self.editor:self._search_event_until=0
            if value is not None:
                if value!=getattr(self,'_native_display_text',None):
                    self._native_display_text=value
                    self._label('search/rv_native_search_display',value)
                    self._control('search/rv_native_placeholder').SetVisible(not value)
                if value!=self.editor:
                    self.on_search_changed({'Text':value},from_control=True)
        self.flush_search()

    def restore_search(self,legacy):
        self.browser.restore(legacy)
        state=getattr(self.system,'search_state',None)
        if state is not None:
            query,mod,revision=state.initialize(legacy)
            if (query,mod)!=(self.browser.query,self.browser.mod):self.browser.search(query,mod)
            self._shared_search_revision=revision
        self.editor=self.browser.query

    def publish_search(self):
        state=getattr(self.system,'search_state',None)
        if state is None:return
        self._shared_search_revision=state.set(self.editor,self.browser.mod)
        # Legacy snapshots retain their own selection/history, with one filter.
        for name in ('browser_state','sidebar_state'):
            saved=getattr(self.system,name,{})
            saved.update(query=state.query,mod=state.mod);setattr(self.system,name,saved)

    def pull_search(self,touch_ui=True):
        state=getattr(self.system,'search_state',None)
        if state is None or not state.initialized or state.revision==self._shared_search_revision:return False
        self._shared_search_revision=state.revision;self._search_pending=False;self._search_event_until=0
        self.editor=state.query;self.browser.search(state.query,state.mod);self.slot_page=0
        if touch_ui and self.gallery_enabled and not self._destroyed:
            self._control('search').asTextEditBox().SetEditText(native(self.editor))
            if self.local_editor:self.update_editor_display()
            if self._created:self.refresh_gallery()
        return True

    @ViewBinder.binding(ViewBinder.BF_BindBool, '#rv_search_enabled')
    def input_enabled(self):
        return not self._destroyed

    @ViewBinder.binding(ViewBinder.BF_BindString, '#rv_search_text')
    def input_text(self):
        return native(self.editor)

    def edit_changed(self, args):
        value = None
        if isinstance(args, dict):
            for key in ('Text', 'text', 'EditText', 'editText', 'value'):
                if key in args:
                    value = args[key]; break
        elif isinstance(args, (str, type(u''))):
            value = args
        if value is None:
            value = self._control('search').asTextEditBox().GetEditText()
        try:
            self.editor = text(value, 128)
        except ContractError:
            pass
        # Search while typing; catalog bounds and cached index avoid per-frame rebuilds.
        self.browser.search(self.editor, self.browser.mod)
        self.slot_page = 0
        self.publish_search()
        if self._created:
            self.refresh()
        return 1

    def apply_search(self, args):
        self.browser.search(self.editor, self.browser.mod)
        self.publish_search()
        self.slot_page = 0; self.refresh()

    def clear(self, args):
        self.editor = u''; self.browser.mod = None
        self._control('search').asTextEditBox().SetEditText(native(self.editor))
        self.apply_search(args)

    def mod_filter(self, args):
        sources = [None] + sorted(set(i['id'].split(':')[0] for i in self.browser.catalog.all_items()))
        current = self.browser.mod if self.browser.mod in sources else None
        self.browser.search(self.editor, sources[(sources.index(current) + 1) % len(sources)])
        self.publish_search()
        self.refresh()

    def select_index(self, index):
        if index < len(self.visible_items):
            self._select(self.visible_items[index])

    def _select(self, row, mode=None):
        mode=mode or self.browser.mode
        if not self.browser.try_select(row,mode):
            self.defer_lookup(row,mode);return False
        self._pending_selection=None;self._lookup_target=None;self._lookup_feedback=None;self.slot_page = 0
        if self.system is not None and mode=='uses':self.system.request_recipe_probe(row,mode)
        if self.gallery_enabled and self.browser.query != self.editor:
            self.editor = self.browser.query
            self._control('search').asTextEditBox().SetEditText(native(self.editor))
            self.publish_search()
        self.refresh()
        self.clear_hover({})
        return True

    def defer_lookup(self,row,mode):
        request=self.system.request_recipe_probe(row,mode) if self.system is not None else None
        self._pending_selection=(request,dict(row),mode) if request is not None else None
        self._lookup_target=dict(row)
        message=u'正在查询该物品的配方…' if request is not None else u'没有可显示的配方' if mode=='recipes' else u'没有可显示的用途'
        self._lookup_feedback=(self.browser._key(row),message)
        self._pending_epoch=self.selection_epoch()
        if self.hovered_item is not None and self.browser._key(self.hovered_item)==self.browser._key(row):self.show_item(row)

    def on_lookup_result(self,result):
        pending=self._pending_selection
        if pending is not None and pending[0]==result['request']:
            self._pending_selection=None
            if result['rows']:
                self._select(pending[1],pending[2]);return
            if result['state']=='empty' and (getattr(self.system,'vanilla_status',{}) or {}).get('state') in ('waiting','loading'):
                self._pending_selection=(None,pending[1],pending[2])
            message=u'没有可显示的配方' if pending[2]=='recipes' else u'没有可显示的用途'
            if result['state'] in ('timeout','error'):message=u'查询未完成，请稍后重试'
            self._lookup_feedback=(self.browser._key(pending[1]),message)
            if self.hovered_item is not None and self.browser._key(self.hovered_item)==self.browser._key(pending[1]):self.show_item(pending[1])
            return
        selected=self.browser.selected
        if selected and result['rows'] and result['key']==(selected['id'],selected['aux'],'input' if self.browser.mode=='uses' else 'result'):
            self.browser._reload_recipes();self.refresh()

    def selection_epoch(self):
        return (self.browser.catalog.serial-self.browser.catalog.name_serial,
            self.browser.operations.serial if self.browser.operations is not None else -1,
            (self.browser.visibility or {}).get('metadata_revision',0))

    def retry_pending_selection(self):
        pending=self._pending_selection;epoch=self.selection_epoch()
        if pending is None or epoch==getattr(self,'_pending_epoch',None):return
        self._pending_epoch=epoch
        if self.browser.try_select(pending[1],pending[2]):self._select(pending[1],pending[2])

    def select_slot(self, index):
        if index < len(self.visible_slots):
            self._select(self.visible_slots[index]['item'])

    def select_craft(self, index):
        if self.visible_craft[index] is not None:
            self._select(self.visible_craft[index])

    def hover_craft(self, index):
        if self.visible_craft[index] is not None:
            self.show_item(self.visible_craft[index])

    def select_craft_output(self, args):
        if self.craft_output is not None:
            self._select(self.craft_output)

    def recipes(self, args):
        target=self._lookup_target or self.browser.selected
        if target:self._select(target,'recipes')
        else:self.browser.set_mode('recipes');self.refresh()

    def uses(self, args):
        target=self._lookup_target or self.browser.selected
        if target:self._select(target,'uses')
        else:self.browser.set_mode('uses');self.refresh()

    def category(self, args):
        self.browser.cycle_category(); self.slot_page = 0; self.refresh()

    def category_previous(self, args):
        self.browser.cycle_category(-1); self.slot_page = 0; self.refresh()

    def alternatives(self, args):
        self.browser.cycle_alternatives(); self.refresh()

    def item_turn(self, step):
        started=time.time()
        self.clear_hover({})
        self.browser.turn_items(step); self.refresh_gallery()
        if self.system is not None:self.system.log('page_turn',{'kind':'items','elapsed_ms':round((time.time()-started)*1000,2),'pending_icons':len(self._gallery_pending)})

    def recipe_pages(self):
        rows = self.browser.recipes()
        if self._pages_key is rows:return self._pages
        self._pages_key=rows
        compact, single = [], []
        for index, row in enumerate(rows):
            definition = self.browser.catalog.recipe_type(row['type'])
            layout = (definition or {}).get('layout')
            custom = layout and layout['size'][1] <= 64 and layout_plan(row, layout) is not None
            if custom or compact_grid(row) or self._is_furnace(row) or self._is_stonecut(row): compact.append(index)
            else: single.append([index])
        self._pages=[compact[i:i+2] for i in range(0,len(compact),2)] + single
        return self._pages

    def recipe_page_index(self):
        return next((i for i,p in enumerate(self.recipe_pages()) if self.browser.recipe_index in p),0)

    def recipe_page_size(self):
        pages=self.recipe_pages()
        return len(pages[self.recipe_page_index()]) if pages else 1

    def _is_furnace(self, row):
        return bool(row and row['type'] in [OWNER + '/' + tag for tag in COOKING_TAGS] and len(row['inputs']) == 1 and len(row['outputs']) == 1)

    def _draw_crafting_results(self,row,index,width,height):
        prefix='row1_' if index else ''
        for i in range(7):self._control(prefix+'craft_extra_'+str(i)).SetVisible(False)
        if not is_grid(row):return
        results=display_outputs(row)
        for name in ('craft_output','craft_arrow'):
            self._control(prefix+name).SetVisible(True)
        if len(results)==1:
            name=prefix+'craft_output';saved=self._craft_default_geometry.get(name)
            if saved is not None:
                control=self._control(name)
                control.SetAnchorFrom(saved[0]);control.SetAnchorTo(saved[1]);control.SetPosition(saved[2])
                control.SetSize(saved[3],True);self._control(name+'/icon').SetSize((16,16),True)
                if not saved[4]:self._absolute_controls.discard(name)
            return
        rows=(len(results)+1)//2;top=height/2-47+63*index+(54-18*rows)/2.0
        if rows>3:
            self._control('recipe_card_0').SetSize((130,80),True)
            self._place('recipe_card_0',width/2-64,height/2-59)
        for i,result in enumerate(results):
            name=prefix+('craft_output' if i==0 else 'craft_extra_'+str(i-1))
            if i==0 and name not in self._craft_default_geometry:
                control=self._control(name)
                self._craft_default_geometry[name]=(control.GetAnchorFrom(),control.GetAnchorTo(),
                    control.GetPosition(),control.GetSize(),name in self._absolute_controls)
            choice={'id':result['id'],'aux':result['aux']}
            self._craft_results[name]=choice
            self._draw_item(name,choice,str(result['count']) if result['count']>1 else u'')
            self._control(name).SetSize((18,18),True);self._control(name+'/icon').SetSize((16,16),True)
            self._place(name,width/2+24+(i%2)*18,top+(i//2)*18)
            self.custom_tips[name]=u'产物 ×'+str(result['count'])+(u' · 概率 %g%%' % (result['probability']*100) if result['probability']!=1 else u'')
            if i and name not in self._craft_result_bound:
                button=self._bind(name);button.AddHoverEventParams()
                button.SetButtonHoverInCallback(self._callback(self.on_hover));button.SetButtonHoverOutCallback(self._callback(self.clear_hover))
                self._craft_result_bound.add(name)

    def _is_stonecut(self, row):
        return bool(row and row['type'] == OWNER+'/stonecutter' and len(row['inputs'])==1 and len(row['outputs'])==1)

    def _draw_furnace(self, row, prefix):
        active = self._is_furnace(row)
        for name in ('input', 'output', 'fuel', 'flame', 'arrow', 'time'):
            self._control(prefix + name).SetVisible(active)
        if not active:
            return
        # Every visit restores shared controls after campfire/stonecut layouts.
        width,height=self.GetBaseUIControl('/panel').GetSize()
        dy=63 if prefix.startswith('row1') else 0
        for name,x,y in [('input',-45,-47),('flame',-43,-28),('fuel',-45,-11),
                         ('output',15,-31),('arrow',-19,-30),('time',-10,-5)]:
            self._place(prefix+name,width/2+x,height/2+y+dy)
        for name,size in [('input',(18,18)),('fuel',(18,18)),('output',(18,18))]:
            self._control(prefix+name).SetSize(size,True)
            self._control(prefix+name+'/icon').SetSize((16,16),True)
        if 'campfire' in row['type']:
            self._control(prefix + 'fuel').SetVisible(False)
            self._control(prefix + 'flame').SetVisible(False)
            width,height=self.GetBaseUIControl('/panel').GetSize();dy=48 if prefix.startswith('row1') else 0
            for name,x,y in [('input',-40,-36),('output',20,-36),('arrow',-15,-35)]:self._place(prefix+name,width/2+x,height/2+y+dy)
        ingredient = row['inputs'][0]
        source = ingredient['items'][self.browser.alternative % len(ingredient['items'])]
        output = row['outputs'][0]
        self.furnace_items[prefix + 'input'] = source
        self.furnace_items[prefix + 'output'] = output
        self._draw_item(prefix + 'input', source, str(ingredient['count']) if ingredient['count'] > 1 else u'')
        self._draw_item(prefix + 'output', output, str(output['count']) if output['count'] > 1 else u'')
        if 'campfire' not in row['type']:
            fuels=getattr(self.system,'fuel_items',[])
            fuel=fuels[self._fuel_index%len(fuels)] if fuels else None
            self._draw_item(prefix+'fuel',fuel,u'')
            if fuel:self.furnace_items[prefix+'fuel']=fuel
            else:
                self._control(prefix+'fuel').SetVisible(True)
                self._control(prefix+'fuel/icon').SetVisible(False)
                self._label(prefix+'fuel/caption',u'')
        known_time = row.get('time_known', True) and row['time'] > 0
        self._control(prefix + 'time').SetVisible(known_time)
        if known_time:
            self._label(prefix + 'time', str(row['time']) + u' 秒')

    def rotate_fuel(self):
        self._fuel_index+=1;self._last_fuel_rotate=time.time()
        fuels=getattr(self.system,'fuel_items',[])
        if not fuels:return
        value=fuels[self._fuel_index%len(fuels)]
        for name in ('furnace_fuel','row1_furnace_fuel'):
            if name in self.furnace_items:
                self.furnace_items[name]=value;self._draw_item(name,value,u'')
                if self._hover_name==name:self.hovered_item=value;self.show_item(value)

    def recipe_turn(self, step):
        started=time.time()
        self.clear_hover({})
        pages=self.recipe_pages()
        if pages: self.browser.recipe_index=pages[(self.recipe_page_index()+step)%len(pages)][0]
        self.slot_page = 0; self.refresh()
        if self.system is not None:self.system.log('page_turn',{'kind':'recipes','elapsed_ms':round((time.time()-started)*1000,2)})

    def slot_turn(self, step):
        if self.browser.recipe() and self.browser.recipe().get('information'):
            self.info_page = max(0,min(len(self.info_pages)-1,self.info_page+step)); self.refresh(); return
        pages = max(1, (len(self.browser.slots()) + 7) // 8)
        self.slot_page = max(0, min(pages - 1, self.slot_page + step)); self.refresh()

    def show_item(self, row):
        system=self.system
        if system is not None:system.localize_item(row)
        meta = self.browser.catalog.describe_item({'id': row['id'], 'aux': row.get('aux', 0)})
        name = meta['name'] if meta['name'] != row['id'] else row['id'].split(':')[-1].replace('_', ' ')
        source = meta.get('mod_name', row['id'].split(':')[0])
        origin = u'Minecraft' if source == 'minecraft' else source
        message = name + u'\n' + origin
        if row.get('display_name'): message = row['display_name'] + u'\n' + origin
        details = item_lines(row)
        if details: message += u'\n' + u'\n'.join(details)
        if self.settings['advanced_tooltips']:
            message += u'\n' + row['id'] + u':' + str(row.get('aux', 0))
        if self._lookup_feedback and self._lookup_feedback[0]==self.browser._key(row):message+=u'\n'+self._lookup_feedback[1]
        self.show_tooltip(message)

    def show_tooltip(self,message):
        self._tooltip_message=message
        lines=message.split(u'\n');width=(self._layout_size or (424,240))[0]
        text_width=min(max(sum(10 if ord(c)>127 else 7 for c in line)*.7 for line in lines),max(32,width-16))
        text_height=max(8,len(lines)*8)
        label=self._control('tooltip');label.asLabel().SetText(native(message))
        label.SetSize((text_width,text_height));self._tooltip_size=(text_width+8,text_height+6)
        self._control('tooltip_background').SetSize(self._tooltip_size)
        label.SetVisible(True);self._control('tooltip_background').SetVisible(True)

    def hover_item(self, index):
        if index < len(self.visible_items):
            self.show_item(self.visible_items[index])

    def hover_slot(self, index):
        if index < len(self.visible_slots):
            slot = self.visible_slots[index]
            self.show_item(slot['item'])

    def clear_transfer_marks(self):
        if self.sidebar_only:return
        for prefix in ('craft_','row1_craft_'):
            for i in range(9):self._control(prefix+str(i)+'/missing').SetVisible(False)
        for name in self._provider_marks:self._control(name+'/missing').SetVisible(False)
        self._provider_marks=set()

    @batch_ui
    def refresh_provider_marks(self,force=False,preview=None):
        if self.sidebar_only or self.system is None:return
        now=time.time()
        if not force and now<self._provider_marks_due:return
        self._provider_marks_due=now+.25
        from RecipeViewer.transfer_api import binding
        marks=set();rows=self.browser.recipes();pages=self.recipe_pages()
        indices=pages[self.recipe_page_index()] if pages else []
        for index,rindex in enumerate(indices):
            if self._hover_name!='transfer_'+str(index):continue
            row=rows[rindex];capability=binding(self.browser.catalog,row,self.initial.get('container'))
            if not capability or capability['handler']!='provider':continue
            value=preview if preview is not None else self.system.transfer_preview(row,self.initial.get('container'))
            for group in value['missing_inputs']:
                marks.update(self._provider_slots.get((index,group),()))
        for name in self._provider_marks-marks:self._control(name+'/missing').SetVisible(False)
        for name in marks-self._provider_marks:self._control(name+'/missing').SetVisible(True)
        self._provider_marks=marks

    def set_gallery_highlight(self,name):
        # Engine hover/pressed visuals are transparent. Only this owned image
        # can highlight a gallery cell, including banked dynamic cells.
        if not name or not name.startswith('item_') or not name[5:].isdigit():name=None
        previous=self._gallery_highlight_name
        if previous==name:return
        if previous:self._control(previous+'/highlight').SetVisible(False)
        self._gallery_highlight_name=name
        if name:self._control(name+'/highlight').SetVisible(True)

    @batch_ui
    def clear_hover(self, args):
        name=self._event_name(args)
        if name and name!=self._hover_name:return
        self.set_gallery_highlight(None)
        self.clear_transfer_marks()
        self._hover_name=None
        self.hovered_item = None
        self._label('tooltip', u'')
        self._control('tooltip').SetVisible(False)
        self._control('tooltip_background').SetVisible(False)

    def _draw_item(self, prefix, row, caption):
        control = self._control(prefix); control.SetVisible(row is not None)
        if row is None:
            return
        aux = row.get('aux', 0); aux = 0 if aux == '*' else aux
        key = (row['id'], aux)
        if key in self.browser.item_metadata:self._known[key]=True
        if key not in self._known:
            try:
                self._known[key] = bool(self._item_comp.GetItemBasicInfo(native(row['id']), aux))
            except (RuntimeError, ValueError):
                self._known[key] = False
        renderer = self._control(prefix + '/icon')
        try:
            ok = self._known[key] and renderer.asItemRenderer().SetUiItem(native(row['id']), aux,
                bool(row.get('enchantData') or row.get('modEnchantData')), row.get('userData'))
        except (RuntimeError, ValueError):
            ok = False
        renderer.SetVisible(bool(ok))
        self._label(prefix + '/caption', caption if ok else u'缺失物品')

    @batch_ui
    def restore_normal_shell(self):
        """Derive structural visibility from current mode, not old native flags."""
        if self._destroyed or self.detail_open or self.config_open:return
        if self._responsive is None or not self._responsive['supported']:return
        panel=self.GetBaseUIControl('/panel')
        panel.SetVisible(True,False);panel.SetAlpha(1.)
        self._ui_changes.dirty=True
        if hasattr(self,'root'):
            self.root.SetAlpha(1.)
            self.root.SetLayer(900 if self.gallery_enabled else 950)
            if self._native_visible:self.root.SetVisible(True,False)
        names=[]
        if not (self.sidebar_only and self.gallery_enabled):
            names+=['background','category','category_prev','category_next',
                    'recipe_prev','recipe_next','recipe_page','overlay_close']
        if self.gallery_enabled:
            overflow=self.GetBaseUIControl(OVERFLOW)
            overflow.SetVisible(True,False);overflow.SetAlpha(1.)
            names+=['sidebar_background','item_prev','item_next','item_page','config']
            if self.local_editor:names.append('search')
            if isinstance(self,NativeSidebar):
                for name in ('search','search_activate','search_clear'):
                    self._control(name).state.pop('SetVisible',None)
        hidden=[]
        for name in names:
            control=self._control(name)
            if not control.GetVisible():hidden.append(name)
            control.state.pop('SetVisible',None)
            control.state.pop('SetAlpha',None)
            control.SetVisible(True)
            control.SetAlpha((.18 if self.settings['dark_sidebar'] else .03)
                             if name=='sidebar_background' else 1.)
        report=(tuple(hidden),tuple(names))
        if report!=getattr(self,'_shell_report',None) and self.system is not None:
            self._shell_report=report
            self.system.log('ui_shell_restore',{'controller':type(self).__name__,
                'root_path':getattr(self,'root_path','/'),'hidden_before':hidden,
                'requested_visible':names})

    @batch_ui
    def refresh_gallery(self,force=False):
        if self._destroyed or not self._created or self.detail_open or self.config_open:return
        if self._layout_size is None and not self.resize_grid():return
        if self._layout_guard():return
        self.restore_normal_shell()
        previous=self.visible_items;self.visible_items=self.browser.items()
        if previous!=self.visible_items:
            self.clear_hover({});self._gallery_started=time.time()
        for index in range(self._gallery_capacity):
            row=self.visible_items[index] if index<len(self.visible_items) else None
            key=(row['id'],row.get('aux',0)) if row is not None else None
            drawn=self._gallery_drawn.get(index)
            # Localized names arrive during startup; they do not change pixels
            # of an item renderer and must not repeatedly blank loaded icons.
            changed=(drawn is None or row is None or any(drawn.get(field)!=row.get(field)
                for field in ('id','aux','enchantData','modEnchantData','userData')))
            stale=bool(row is not None and not changed and force and (key not in self._known or
                (not self._known[key] and key in self.browser.item_metadata) or
                'SetUiItem' not in self._control('item_'+str(index)+'/icon').state))
            if row is not None and (changed or stale):
                self._control('item_'+str(index)).SetVisible(False);self._gallery_pending[index]=row
            else:
                self._gallery_pending.pop(index,None)
                self._control('item_'+str(index)).SetVisible(row is not None)
                if row is None:self._gallery_drawn.pop(index,None)
        self._gallery_initialized=True
        self._label('item_page',str(self.browser.item_page+1)+u' / '+str(self.browser.item_pages()))
        self.advance_gallery()

    @batch_ui
    def advance_gallery(self):
        if self._destroyed or self.detail_open or self.config_open or self._layout_guard():return
        started=time.time();count=0
        for index in sorted(self._gallery_pending):
            row=self._gallery_pending.pop(index);self._draw_item('item_'+str(index),row,u'');self._gallery_drawn[index]=row;count+=1
            if time.time()-started>=.004:break
        if count and self.system is not None:
            from RecipeViewer.hashing import recipe_fingerprint
            elapsed=round((time.time()-started)*1000,2)
            if elapsed>=8 or not self._gallery_pending:self.system.log('gallery_render',{'mode':'page','items':count,'pending':len(self._gallery_pending),'elapsed_ms':elapsed,
                'page_elapsed_ms':round((time.time()-getattr(self,'_gallery_started',started))*1000,2),
                'page_item_count':len(self.visible_items),'page_items_truncated':len(self.visible_items)>60,
                'page_items':[{'id':r['id'],'aux':r.get('aux',0),'uid':recipe_fingerprint(repr(self.browser._identity(r)).encode('utf-8'))} for r in self.visible_items[:60] if r is not None]})

    @batch_ui
    def refresh(self):
        if self._destroyed or not self._created or self.detail_open or self.config_open or self._search_pending:
            return
        if self._layout_size is None and not self.resize_grid():return
        if self._layout_guard():return
        self.restore_normal_shell()
        self.browser.refresh()
        self._control('enchantment_entry').SetVisible(False)
        types = self.browser.visible_types()
        types.sort(key=lambda t: (0 if t['id'].endswith('/crafting_table') else 1, t['id']))
        if types and not self.browser.selected and not self.browser.recipes() and self.browser.category not in set(t['id'] for t in types):
            self.browser.browse_type(types[0]['id'])
        if self._tab_category != self.browser.category:
            self._tab_category = self.browser.category
            index = next((i for i,t in enumerate(types) if t['id']==self.browser.category),None)
            if index is not None: self.type_page=index//7
        self.type_page = min(self.type_page, max(0, (len(types) - 1) // 7))
        self.visible_types = types[self.type_page * 7:self.type_page * 7 + 7]
        self._control('type_prev').SetVisible(len(types)>7)
        self._control('type_next').SetVisible(len(types)>7)
        for index in range(7):
            entry = self.visible_types[index] if index < len(self.visible_types) else None
            self._draw_item('type_tab_' + str(index), entry.get('icon') if entry else None, u'')
            self._control('type_tab_' + str(index) + '/default').asImage().SetSprite(
                'textures/ui/rv_jei/tab_selected' if entry and entry['id'] == self.browser.category else 'textures/ui/rv_jei/tab_unselected')
        self.refresh_gallery(True)
        row = self.browser.recipe()
        state=(self.browser.category,len(self.browser.recipes()),len(self.visible_items))
        if state!=getattr(self,'_last_view_state',None):
            self._last_view_state=state
            system=self.system
            if system is not None:system.log('viewer_state',{'category':state[0],'recipes':state[1],'visible_items':state[2],'query_length':len(self.editor)})
        definition = self.browser.catalog.recipe_type(row['type'] if row else self.browser.category)
        self._draw_item('category_icon', definition.get('icon') if definition else None, u'')
        self._label('category/label', u'\u00a7l' + (definition['title'] if definition else u'配方'))
        page_size = self.recipe_page_size()
        self._label('recipe_page', str(self.recipe_page_index()+1 if row else 0) + u' / ' + str(len(self.recipe_pages())))
        slots = self.browser.slots()
        pages = max(1, (len(slots) + 7) // 8)
        self.slot_page = min(self.slot_page, pages - 1)
        self.visible_slots = slots[self.slot_page * 8:self.slot_page * 8 + 8]
        for index in range(8):
            slot = self.visible_slots[index] if index < len(self.visible_slots) else None
            caption = str(slot['count']) if slot and slot['count'] > 1 else u''
            self._draw_item('slot_' + str(index), slot['item'] if slot else None, caption)
        self._label('slot_page', str(self.slot_page + 1) + u'/' + str(pages))
        process = bool(row and row['type'] in [OWNER + '/' + tag for tag in ('stonecutter', 'cartography_table', 'smithing_table')])
        crafting = is_grid(row)
        self.visible_craft = [None] * 9; self.craft_output = None
        for index in range(9):
            cell = row['grid'][index] if crafting else None
            ingredient = row['inputs'][cell] if cell is not None else None
            visible = ingredient['items'][self.browser.alternative % len(ingredient['items'])] if ingredient else None
            self.visible_craft[index] = visible
            count = row['grid_counts'][index] if crafting else 0
            self._draw_item('craft_' + str(index), visible, str(count) if count > 1 else u'')
            if crafting and visible is None:
                self._control('craft_' + str(index)).SetVisible(True)
                self._control('craft_' + str(index) + '/icon').SetVisible(False)
                self._label('craft_' + str(index) + '/caption', u'')
        if crafting:
            output = display_outputs(row)[0]; self.craft_output = {'id': output['id'], 'aux': output['aux']}
            self._draw_item('craft_output', self.craft_output, str(output['count']) if output['count'] > 1 else u'')
            for index in range(8): self._control('slot_' + str(index)).SetVisible(False)
        else:
            self._control('craft_output').SetVisible(False)
        self._control('craft_arrow').SetVisible(crafting)
        rows = self.browser.recipes()
        page_indices = self.recipe_pages()[self.recipe_page_index()] if rows else []
        second = rows[page_indices[1]] if len(page_indices)==2 else None
        self.visible_row1 = [None] * 9; self.row1_output = None
        second_grid = is_grid(second)
        for index in range(9):
            slot_index = second['grid'][index] if second_grid else None
            entry = second['inputs'][slot_index] if slot_index is not None else None
            choice = entry['items'][self.browser.alternative % len(entry['items'])] if entry else None
            self.visible_row1[index] = choice
            count = second['grid_counts'][index] if second_grid else 0
            self._draw_item('row1_craft_' + str(index), choice, str(count) if count > 1 else u'')
            if second_grid and choice is None:
                self._control('row1_craft_' + str(index)).SetVisible(True)
                self._control('row1_craft_' + str(index) + '/icon').SetVisible(False)
                self._label('row1_craft_' + str(index) + '/caption', u'')
        if second_grid:
            output = display_outputs(second)[0]; self.row1_output = {'id': output['id'], 'aux': output['aux']}
            self._draw_item('row1_craft_output', self.row1_output, str(output['count']) if output['count'] > 1 else u'')
        else:
            self._control('row1_craft_output').SetVisible(False)
        self._control('row1_craft_arrow').SetVisible(second_grid)
        self._control('recipe_card_0').SetVisible(row is not None)
        self._control('recipe_card_1').SetVisible(second is not None)
        context=self.initial.get('container')
        for i,value in enumerate((row,second)):
            self._control('transfer_'+str(i)).SetVisible(bool(value and self.system is not None and self.system.can_transfer(value,context)))
        self._control('shapeless_0').SetVisible(crafting and row.get('shapeless', False))
        self._control('shapeless_1').SetVisible(second_grid and second.get('shapeless', False))
        operation = row and (row.get('dynamic') or row['type'] == OWNER + '/brewing_stand' or process) and 1 <= len(row['inputs']) <= 3 and len(row['outputs']) == 1
        stonecut = self._is_stonecut(row)
        width,height=self.GetBaseUIControl('/panel').GetSize()
        for i in range(8):
            self._control('slot_'+str(i)).SetSize((18,18),True)
            self._control('slot_'+str(i)+'/icon').SetSize((16,16),True)
        self._place('operation_arrow',width/2-10,height/2-39)
        self._place('operation_plus',width/2-38,height/2-42)
        self._control('operation_plus').SetVisible(bool(operation and len(row['inputs']) > 1))
        self._control('operation_arrow').SetVisible(bool(operation))
        if operation:
            width,height=self.GetBaseUIControl('/panel').GetSize()
            for i in range(len(row['inputs'])):
                self._place('slot_' + str(i),width/2-62+i*22,height/2-43)
            self._place('slot_' + str(len(row['inputs'])),width/2+32,height/2-47)
            if stonecut:
                self._place('slot_0',width/2-40,height/2-36)
                self._place('slot_1',width/2+20,height/2-36)
                self._control('slot_1').SetSize((18,18),True)
                self._control('slot_1/icon').SetSize((16,16),True)
                self._place('operation_arrow',width/2-15,height/2-35)
            for i in range(len(row['inputs']) + 1, 8): self._control('slot_' + str(i)).SetVisible(False)
        else:
            width,height=self.GetBaseUIControl('/panel').GetSize()
            for i in range(8):
                self._place('slot_' + str(i),width/2-58+(i%4)*34,height/2-42+(i//4)*30)
        information = bool(row and row.get('information'))
        dynamic = bool(row and row.get('dynamic'))
        self._control('operation_note').SetVisible(dynamic)
        if dynamic:
            lines = []
            for paragraph in ([row['title']] + row['note'].split(u'\n')):
                lines.extend(wrap_lines(paragraph,148))
            self._label('operation_note', u'\n'.join(lines[:8]))
            self._place('operation_note',width/2-79,height/2+16)
            self._control('operation_note').SetSize((158,64))
        self._control('recipe_card_0').SetSize((164,116) if information else ((90,42) if stonecut else (130,58)),True)
        self._place('recipe_card_0',width/2+(-82 if information else (-45 if stonecut else -64)),height/2-49)
        self._control('recipe_card_1').SetSize((90,42) if stonecut else (130,58),True)
        self._place('recipe_card_1',width/2+(-45 if stonecut else -64),height/2+(-1 if stonecut else 14))
        self._control('information_text').SetVisible(information)
        if information:
            paragraphs = [row['title'], u''] + row['note'].split(u'\n')
            lines = []
            for paragraph in paragraphs:
                lines.extend(wrap_lines(paragraph,140))
            if self._info_id != row['id']: self._info_id=row['id'];self.info_page=0
            self.info_pages=[lines[i:i+12] for i in range(0,len(lines),12)]
            self.info_page=min(self.info_page,len(self.info_pages)-1)
            current_lines=self.info_pages[self.info_page]
            self._label('information_text',u'\n'.join(current_lines))
            text_height=max(8,len(current_lines)*8)
            self._control('information_text').SetSize((152,text_height))
            self._place('information_text',width/2-76,height/2-49+(116-text_height)/2.0)
        self.furnace_items = {}
        self._draw_furnace(row, 'furnace_')
        self._draw_furnace(second, 'row1_furnace_')
        if self._is_stonecut(second):
            source=second['inputs'][0]['items'][self.browser.alternative % len(second['inputs'][0]['items'])]
            output=second['outputs'][0]
            for key,item,x,y,size in [('input',source,-40,12,(18,18)),('output',output,20,12,(18,18))]:
                name='row1_furnace_'+key
                self._draw_item(name,item,str(output['count']) if key=='output' and output['count']>1 else u'')
                self._place(name,width/2+x,height/2+y);self._control(name).SetSize(size,True)
                self._control(name+'/icon').SetSize((16,16),True);self.furnace_items[name]=item
            self._control('row1_furnace_arrow').SetVisible(True)
            self._place('row1_furnace_arrow',width/2-15,height/2+13)
        if self._is_furnace(row):
            for index in range(8): self._control('slot_' + str(index)).SetVisible(False)
        self._station_layout(row,width,height)
        if row and 'campfire' in row['type']:
            for i in range(2):
                self._control('recipe_card_'+str(i)).SetSize((90,42),True)
                self._place('recipe_card_'+str(i),width/2-45,height/2-49+i*48)
        for name in ('slot_prev', 'slot_page', 'slot_next'):
            self._control(name).SetVisible((information and len(self.info_pages)>1) or (not information and not crafting and not self._is_furnace(row) and pages > 1))
        if information: self._label('slot_page',str(self.info_page+1)+u' / '+str(len(self.info_pages)))
        custom_layout=self.layout_renderer.draw(row, definition, width, height, second)
        self._craft_results={}
        if not custom_layout:
            self._draw_crafting_results(row,0,width,height)
            self._draw_crafting_results(second,1,width,height)
        else:
            for prefix in ('','row1_'):
                for i in range(7):self._control(prefix+'craft_extra_'+str(i)).SetVisible(False)
        self.refresh_provider_marks(force=True)
        system = self.system; waiting = (system is not None and not system.receiver.ready and
            not (getattr(system, 'local_vanilla', None) is not None and system.local_vanilla.done))
        vanilla = getattr(system, 'vanilla_status', None)
        self._waiting = waiting
        if vanilla and vanilla['state'] in ('waiting', 'loading'):
            message = u'读取配方 ' + str(vanilla['scanned']) + u'/' + str(vanilla['total'])
        elif waiting:
            message = u'正在读取配方目录…'
        elif vanilla and vanilla['state'] in ('empty', 'error'):
            if getattr(system, '_vanilla_count', 0):
                message = u'服务端引擎配方已可查询'
            elif vanilla['state'] == 'empty':
                message = u'引擎接口未返回配方\n物品仍可查询；详见日志'
            elif vanilla.get('parse_rejected', 0):
                message = u'引擎配方解析失败\n返回 ' + str(vanilla.get('returned', 0)) + u' 条；拒绝 ' + str(vanilla['parse_rejected']) + u' 条\n详见日志'
            else:
                message = u'原版配方接口读取失败\n详见日志'
        elif not self.browser.catalog._items:
            message = u'尚无配方目录，请安装接入模组'
        elif not self.visible_items:
            message = u'没有匹配物品'
        elif self.browser.selected and not row:
            message = u'该物品暂无已接入的配方／用途'
        elif self.browser.category and not row:
            stats = (vanilla or {}).get('stations', {}).get(self.browser.category.rsplit('/', 1)[-1], {})
            message = u'该分类当前未读到可用配方'
            if stats.get('rejected'): message += u'\n部分原生数据未能解析，详见日志'
        else:
            message = (u'引擎 ' + str(vanilla['recipes']) + u' 条 · 查询只读') if vanilla else u'选择物品 · 查询不会改变库存'
        self._label('status', message)
        self._control('status').SetVisible(row is None)
        if row is None:self.update_loading_status(vanilla or {})

    def update_loading_status(self,status):
        if self._created and not self._destroyed and not self.browser.recipe():
            if self.browser.build_pending:
                self._label('status',u'正在搜索物品…' if self.browser.query else u'正在整理物品列表…');return
            system=self.system
            phase=self.browser.catalog.pipeline_state(status,system.receiver) if system is not None and hasattr(self.browser.catalog,'pipeline_state') else status.get('state')
            if phase in ('ready','empty'):
                message=u'该物品暂无已接入的工作站配方' if self.browser.selected else (u'没有匹配物品' if self.browser.query and not self.visible_items else u'当前没有可显示的配方')
                if phase=='ready' and self.browser.selected and status.get('state')=='loading':message=u'当前未查到配方，后台仍在补查'
                if status.get('state')=='error':message=u'已有目录仍可查询；引擎配方补查失败，请查看读取检查'
            elif phase=='indexing':message=u'正在建立配方索引…'
            elif phase=='receiving':message=u'正在接收配方数据…'
            elif phase in ('loading','discovering'):message=u'读取配方 '+str(status.get('scanned',0))+u'/'+str(status.get('total',0))
            elif phase=='error':message=u'配方读取遇到错误，请查看读取检查'
            else:message=u'正在等待配方数据…'
            self._label('status',message)

    def _station_layout(self,row,width,height):
        brewing=bool(row and row['type']==OWNER+'/brewing_stand' and len(row['inputs'])==2 and len(row['outputs'])==1)
        smithing=bool(row and row['type'] in (OWNER+'/smithing_table','recipe_viewer:information/smithing_trim') and len(row['inputs'])==3)
        self._brewing_active=brewing;self.brewing_items={}
        for name in ('brewing_background','brewing_arrow','brewing_bubbles','brewing_heat','brewing_bottle_1','brewing_bottle_2'):
            self._control(name).SetVisible(brewing)
        for i in range(3):
            self._control('slot_'+str(i)+'/default').SetAlpha(0 if brewing and i<2 else 1)
        if brewing:
            self._control('operation_arrow').SetVisible(False);self._control('operation_plus').SetVisible(False)
            self._control('recipe_card_0').SetSize((122,69),True);self._place('recipe_card_0',width/2-61,height/2-44)
            for name,x,y in [('slot_0',-56,-3),('slot_1',-33,-37),('slot_2',23,-38)]:
                self._place(name,width/2+x,height/2+y)
                self._control(name).SetSize((18,18) if name=='slot_2' else (16,16),True)
                self._control(name+'/icon').SetSize((16,16),True)
            source=row['inputs'][0]['items'][self.browser.alternative%len(row['inputs'][0]['items'])]
            for name,x,y in [('brewing_bottle_1',-33,4),('brewing_bottle_2',-10,-3)]:
                self._draw_item(name,source,u'');self._place(name,width/2+x,height/2+y);self.brewing_items[name]=source
            for name,x,y in [('brewing_background',-57,-39),('brewing_arrow',-14,-37),('brewing_bubbles',-48,-39),('brewing_heat',-52,-10)]:
                self._place(name,width/2+x,height/2+y)
        elif smithing:
            self._control('operation_plus').SetVisible(False)
            self._control('recipe_card_0').SetSize((116,36),True);self._place('recipe_card_0',width/2-58,height/2-45)
            for i,x in enumerate((-54,-36,-18,36)):
                self._place('slot_'+str(i),width/2+x,height/2-36)
            self._place('operation_arrow',width/2+7,height/2-35)
        elif row and row['type']=='recipe_viewer:information/fueling':
            self._control('recipe_card_0').SetSize((90,42),True);self._place('recipe_card_0',width/2-45,height/2-46)
            self._place('slot_0',width/2-24,height/2-34)
            self._control('furnace_flame').SetVisible(True);self._place('furnace_flame',width/2+7,height/2-31)
            self._control('operation_arrow').SetVisible(False);self._control('operation_plus').SetVisible(False)
        elif row and row['type']=='recipe_viewer:information/composting':
            self._control('recipe_card_0').SetSize((122,44),True);self._place('recipe_card_0',width/2-61,height/2-47)
            self._place('slot_0',width/2-47,height/2-35);self._place('slot_1',width/2+29,height/2-35)
            self._place('operation_arrow',width/2-10,height/2-34);self._control('operation_arrow').SetVisible(True)
            self._control('operation_plus').SetVisible(False)
        elif row and row['type']==OWNER+'/cartography_table' and len(row['inputs']) in (1,2):
            count=len(row['inputs'])
            self._control('recipe_card_0').SetSize((122,60),True);self._place('recipe_card_0',width/2-61,height/2-48)
            self._place('slot_0',width/2-36,height/2+(-40 if count==2 else -27))
            if count==2:self._place('slot_1',width/2-36,height/2-14)
            self._place('slot_'+str(count),width/2+30,height/2-27)
            self._control('slot_'+str(count)).SetSize((18,18),True);self._control('slot_'+str(count)+'/icon').SetSize((16,16),True)
            self._place('operation_arrow',width/2,height/2-26)
            self._place('operation_plus',width/2-32,height/2-22)
        elif row and row.get('dynamic') and row['type'] in ('recipe_viewer:information/anvil','recipe_viewer:information/grindstone'):
            count=len(row['inputs'])
            self._control('recipe_card_0').SetSize((148,40),True);self._place('recipe_card_0',width/2-74,height/2-49)
            for i,x in enumerate((-64,-26)[:count]):self._place('slot_'+str(i),width/2+x,height/2-38)
            self._place('slot_'+str(count),width/2+34,height/2-38)
            self._control('slot_'+str(count)).SetSize((18,18),True);self._control('slot_'+str(count)+'/icon').SetSize((16,16),True)
            self._place('operation_arrow',width/2,height/2-37);self._place('operation_plus',width/2-40,height/2-33)

    def Update(self):
        if self._destroyed or not self._created:
            return
        resized = self.resize_grid()
        if self._layout_guard() or self.detail_open:return
        current_service = self.system
        if current_service is not None and not current_service.can_query():
            return
        self.layout_renderer.animate()
        self.refresh_provider_marks()
        if current_service is not None:current_service.advance_receiver()
        self.retry_pending_selection()
        if current_service is not None and not self.browser.recipes():self.update_loading_status(current_service.vanilla_status or {})
        self.poll_search()
        if self._search_pending:return
        self.advance_gallery()
        if self._brewing_active and time.time()-self._last_brew_frame>=.1:
            self._last_brew_frame=time.time()
            self._control('brewing_arrow').asImage().SetSpriteClipRatio(1-(time.time()%20)/20)
            self._control('brewing_bubbles').asImage().SetSpriteClipRatio((time.time()%1.4)/1.4)
        if self.settings['auto_rotate'] and self.furnace_items.get('furnace_fuel') and len(getattr(current_service,'fuel_items',[]))>1 and time.time()-self._last_fuel_rotate>=1.5:
            self.rotate_fuel()
        if current_service is not None:
            current_service.advance_local()  # Menu frames still run when the world is paused.
        system = self.system; waiting = (system is not None and not system.receiver.ready and
            not (getattr(system, 'local_vanilla', None) is not None and system.local_vanilla.done))
        if self.browser.refresh() or waiting != self._waiting or resized:
            self.refresh()
        if time.time() - self._last_rotate >= 1:
            self._last_rotate = time.time()
            row = self.browser.recipe()
            if self.settings['auto_rotate'] and row and any(len(slot['items']) > 1 for slot in row['inputs']):
                self.alternatives({})

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, '#rv_close')
    def close(self, args):
        available = self._responsive is None or self._responsive['supported']
        if available and self.detail_open:
            self.close_details(args); return
        if available and self.config_open:
            self.toggle_config(args); return
        if self.is_active():
            clientApi.PopScreen()

    def is_active(self):
        if self._destroyed:return False
        top=clientApi.GetTopScreen()
        if top is self:return clientApi.GetTopUI() in ('main','rv_ui.main','hud','hud_screen','hud.hud_screen','')
        # SDK documents GetTopUI()==main for our pushed main definition. Only
        # fall back for this owned node and a temporarily absent stack node.
        return (top is None and self.system is not None and self.system.screen is self
                and clientApi.GetTopUI() in ('main','rv_ui.main'))

    def remember(self):
        system=self.system
        if system is not None and self._created:
            self.pull_search(touch_ui=False)
            if self._search_pending:
                self._search_pending=False;self.browser.search(self.editor,self.browser.mod);self.publish_search()
            if self.sidebar_only:system.sidebar_state=self.browser.snapshot()
            else:system.browser_state=self.browser.snapshot()

    def remember_cached(self):
        """Persist only Python state while the engine owns a departing UI tree."""
        if self.system is None or not self._created:return
        state=self.browser.cached_snapshot()
        shared=getattr(self.system,'search_state',None)
        if shared is not None and shared.initialized and shared.revision!=self._shared_search_revision:
            state.update(query=shared.query,mod=shared.mod)
        elif self._search_pending:
            state['query']=self.editor
            self.publish_search()
        self._search_pending=False
        if self.sidebar_only:self.system.sidebar_state=state
        else:self.system.browser_state=state

    def Destroy(self):
        self.remember()
        self._destroyed = True
        system = self.system
        if system is not None and system.screen is self:
            system.screen = None
            system._key_down = False

class SidebarScreen(BrowserScreen):
    """Non-screen panel over a native container; never replaces its slots."""
    sidebar_only=True
    local_editor=False
    def Create(self):
        self._created = True; self.resize_grid()
        for name in ('item_prev', 'item_next'):
            self._bind(name)
        self._bind('config', self.open_settings)
        for index in range(self._gallery_capacity):self.bind_gallery_cell(index)
        edit = self._control('search').asTextEditBox()
        edit.SetEditTextMaxLength(128); edit.SetEditText(native(self.editor))
        self._control('sidebar_background').SetAlpha(.18 if self.settings['dark_sidebar'] else .03)
        self.restore_search(getattr(self.system,'sidebar_state',{}));edit.SetEditText(native(self.editor))
        self.clear_hover({}); self.refresh()

    def open_settings(self, args):
        system = self.system
        if system is not None: system.open_from_container(settings=True)

    def _select(self, row, mode=None):
        system = self.system
        mode=mode or self.browser.mode
        if not self.browser.try_select(row,mode):self.defer_lookup(row,mode);return False
        self._pending_selection=None
        if system is not None:system.open_from_container(row,mode)
        return True

    def query_hovered(self, mode):
        if self.hovered_item is not None:
            system = self.system
            if system is not None:self._select(self.hovered_item,mode)

    def refresh(self):
        if self._destroyed or not self._created:
            return
        self.browser.refresh();self.refresh_gallery(True)

    def Update(self):
        system = self.system
        if self._destroyed or system is None or not system.can_query():
            return
        resized = self.resize_grid()
        if self._layout_guard():return
        self.poll_search()
        if self._search_pending:return
        self.advance_gallery()
        system.advance_local()
        self.retry_pending_selection()
        if resized or self.browser.refresh(): self.refresh()

    def Destroy(self):
        self.remember()
        self._destroyed = True
        system = self.system
        if system is not None and system.sidebar is self: system.sidebar = None

class NativeSidebar(SidebarScreen):
    """Control adapter whose widgets and callbacks belong to the native canvas."""
    local_editor=True
    callback_role='sidebar'
    def __init__(self, host, root, system=None):
        self.host=host;self.root=root;self.root_path=root.GetPath()
        super(NativeSidebar,self).__init__('RecipeViewer','Sidebar',{'system':system or service()})
        self._native_search_active=False;self._layout_probe=None;self._layout_probe_due=0
        self._native_visible=False;self._requested_visible=True
        host._rv_sidebar_controller=self

    def page_frame(self):
        if not hasattr(self, '_native_page_probe'):
            self._native_page_probe = NativePageProbe(self.host, self.root)
        return self._native_page_probe.read()

    def Create(self):
        self.update_native_visibility()
        super(NativeSidebar,self).Create()
        self._bind('search_activate',self.activate_search)
        self._bind('search_clear',self.clear_search)
        self.update_search_controls()

    @batch_ui
    def resize_grid(self):
        changed=super(NativeSidebar,self).resize_grid()
        if changed and not self._responsive['supported']:
            self.deactivate_search()
        if changed and self._responsive['supported']:
            left,top,shelf,area_height=self._responsive['gallery']
            shift,shift_y=self._panel_shift,self._panel_shift_y
            bottom=top+area_height
            compact=self._responsive['compact']
            for name in ('search','search_activate'):
                self._control(name).SetSize((shelf-(8 if compact else 52),18),True)
                self._place(name,left+4-shift,bottom-(44 if compact else 22)-shift_y)
            self._control('search_clear').SetSize((16,18),True)
            self._place('search_clear',left+(4 if compact else shelf-44)-shift,bottom-22-shift_y)
        return changed

    def update_native_visibility(self):
        visible=self._requested_visible
        if visible and getattr(self,'compact_binding',False):
            if self._layout_probe is None and time.time()>=self._layout_probe_due:
                self._layout_probe_due=time.time()+.5
                self.find_layout_probe()
            if self._layout_probe is not None:
                try:
                    visible=bool(self._layout_probe.GetVisible())
                    if self._layout_probe_mode=='recipe_book':visible=not visible
                except (AttributeError,RuntimeError):self._layout_probe=None
        changed=visible!=self._native_visible
        if changed or not self._created:self.root.SetVisible(visible)
        self._native_visible=visible
        state=(visible,self._layout_probe is not None)
        if state!=getattr(self,'_layout_logged',None):
            self._layout_logged=state
            if self.system is not None:self.system.log('sidebar_layout',{'visible':visible,'compact_host':getattr(self,'compact_binding',False),'probe_found':state[1],
                'probe_path':getattr(self,'_layout_probe_path','') if state[1] else ''})
        if changed and not visible and self._created:
            self.deactivate_search();self.clear_hover({})
        return changed

    def find_layout_probe(self):
        wrapper='/variables_button_mappings_and_controls'
        base=wrapper+'/safezone_screen_matrix/inner_matrix/safezone_screen_panel/root_screen_panel'
        roots=(base,'/root_screen_panel','/root_panel')
        def find(candidates):
            for path,name in candidates:
                try:control=self.host.GetBaseUIControl(path)
                except (AttributeError,RuntimeError):continue
                if control is not None:
                    self._layout_probe=control;self._layout_probe_mode=name;self._layout_probe_path=path;return True
            return False
        hide=self.system._container_hide_controls.get(self.system._container) if self.system is not None else None
        if hide:
            if find([(r+'/root_panel/'+hide,'recipe_book') for r in (base,'/root_screen_panel')]+[('/root_panel/'+hide,'recipe_book')]):return
            return  # This canvas opted into its own probe, not vanilla layout widgets.
        if find([(r+'/content_stack_panel/'+name,name) for name in ('survival_padding','recipe_book') for r in roots]):return
        candidates=[]
        for root in ('/',wrapper,'/root_screen_panel'):
            try:paths=self.host.GetAllChildrenPath(root) or []
            except (AttributeError,RuntimeError):continue
            for path in paths:
                name=path.rsplit('/',1)[-1]
                if name not in ('survival_padding','recipe_book') or path.startswith(self.root_path+'/'):continue
                if path.startswith('/safezone_screen_matrix/'):candidates.append((wrapper+path,name))
                candidates.append((path,name))
        find(candidates)

    def refresh(self):
        if self._native_visible:super(NativeSidebar,self).refresh()

    def refresh_gallery(self,force=False):
        if not self._native_visible:return
        super(NativeSidebar,self).refresh_gallery(force)
        if self.browser.query or self.browser.mod:
            self._label('item_page',str(self.browser.item_page+1)+u' / '+str(self.browser.item_pages())+u' · 筛选')
        self.update_search_controls()

    def update_search_controls(self):
        if self._layout_guard():return
        self._control('search').SetVisible(self._native_search_active)
        self._control('search_activate').SetVisible(not self._native_search_active)
        self._label('search_activate/label',self.editor or u'搜索 / @模组')
        self._control('search_clear').SetVisible(bool(self.editor or self.browser.mod or self._native_search_active))

    def activate_search(self,args):
        if not self._native_visible or self._layout_guard():return
        self.pull_search()
        self._native_search_active=True;self._search_editing=True
        # Restore only on explicit activation, never while an IME is composing.
        self._control('search').raw.asTextEditBox().SetEditText(native(self.editor))
        self._label('search/rv_native_search_display',self.editor)
        self._control('search/rv_native_placeholder').SetVisible(not self.editor)
        self.update_search_controls()
        self.host.SetSelectControl(self.root_path+'/panel/search',True)

    def deactivate_search(self):
        if self._native_search_active:
            self.poll_search();self.flush_search(force=True)
            self.host.SetSelectControl(self.root_path+'/panel/search',False)
        self._native_search_active=False;self._search_editing=False
        self.update_search_controls()

    def clear_search(self,args):
        self.deactivate_search();self.editor=u'';self._search_pending=False
        self.browser.search(u'',None);self.refresh_gallery();self.clear_hover({})
        self.publish_search()
        self.update_search_controls();self.remember()

    def on_button(self,args):
        if self._event_name(args)!='search_activate':self.deactivate_search()
        return super(NativeSidebar,self).on_button(args)

    def on_hover(self,args):
        if self._native_visible and self.root.GetVisible():
            other=self.system.screen if self.system is not None else None
            if other is not None and other is not self:other.clear_hover({})
            return super(NativeSidebar,self).on_hover(args)
        self.clear_hover({})

    def GetBaseUIControl(self,path):
        return self.host.GetBaseUIControl(self.root_path+path)

    def _event_name(self,args):
        path=args.get('ButtonPath','') if isinstance(args,dict) else ''
        if path.startswith(self.root_path):path=path[len(self.root_path):]
        return event_name(path)

    def _callback(self,method):
        name=method.__name__;owner='_rv_'+self.callback_role+'_controller';attribute='_rv_'+self.callback_role+'_'+name
        if not hasattr(self.host,attribute):
            def callback(node,args):
                controller=getattr(node,owner,None)
                if controller is not None and not controller._destroyed:
                    return getattr(controller,name)(args)
            callback.__name__=attribute
            bound=types.MethodType(callback,self.host,type(self.host)) if PYTHON2 else types.MethodType(callback,self.host)
            setattr(self.host,attribute,bound)
        return getattr(self.host,attribute)

    def SetScreenVisible(self,visible):
        self._requested_visible=bool(visible);self.update_native_visibility()

    def SetRemove(self):
        try:self.deactivate_search()
        except (AttributeError,RuntimeError):pass  # Native host may already have been popped.
        self.remember()
        self._destroyed=True
        self.host._rv_sidebar_controller=None
        self.host.RemoveChildControl(self.root)

    def detach_from_host(self):
        """PopScreenEvent is not a safe place to redraw/remove the host's children."""
        if self._destroyed:return
        self._destroyed=True
        self._ui_changes.dirty=False  # Never flush a pending UI batch after host pop.
        self.remember_cached()
        self._requested_visible=False;self._native_visible=False
        self._native_search_active=False;self._search_editing=False
        self._gallery_pending.clear();self._pending_selection=None
        self.hovered_item=None;self._hover_name=None
        owner='_rv_'+self.callback_role+'_controller'
        if getattr(self.host,owner,None) is self:setattr(self.host,owner,None)

    def Update(self):
        if self._destroyed:return
        from RecipeViewer.lifecycle import CONTAINERS,screen_name
        if not self.system.is_container(clientApi.GetTopUI()):return
        changed=self.update_native_visibility()
        if not self._native_visible:return
        if not self.root.GetVisible():self.clear_hover({});return
        if changed:self.refresh()
        super(NativeSidebar,self).Update()

    def query_hovered(self,mode):
        if self.root.GetVisible():super(NativeSidebar,self).query_hovered(mode)

class NativeRecipeView(NativeSidebar):
    """Cached recipe overlay on the existing container, without screen-stack changes."""
    sidebar_only=False
    callback_role='viewer'
    gallery_enabled=False
    local_editor=False

    def __init__(self,host,root,system,initial):
        self.host=host;self.root=root;self.root_path=root.GetPath()
        BrowserScreen.__init__(self,'RecipeViewer','Browser',dict(initial,system=system))
        self._native_visible=False;self._native_search_active=False
        self._normal_controls=[n for n in self._normal_controls if n not in ('sidebar_background','search','config','item_prev','item_next','item_page') and not n.startswith('item_')]
        host._rv_viewer_controller=self

    def Create(self):
        BrowserScreen.Create(self)
        self._bind('overlay_close',self.close);self._bind('overlay_blocker',self.ignore_tap)

    def ignore_tap(self,args):pass

    @batch_ui
    def resize_grid(self):
        changed=BrowserScreen.resize_grid(self)
        if changed:
            width,height=self._layout_size
            x,y,w,h = self._responsive['frame']
            self._control('overlay_blocker').SetSize((w,h))
            self._place('overlay_blocker',x-self._panel_shift,y-self._panel_shift_y)
        return changed

    def refresh(self):
        BrowserScreen.refresh(self)
        if self._created:self.update_search_controls()

    def refresh_gallery(self,force=False):pass
    def poll_search(self):pass  # The retained sidebar owns the only editor.
    def _select(self,row,mode=None):return BrowserScreen._select(self,row,mode)
    def query_hovered(self,mode):return BrowserScreen.query_hovered(self,mode)

    def update_search_controls(self):
        if self._layout_guard():return
        pass

    def toggle_config(self,args):
        self.deactivate_search();BrowserScreen.toggle_config(self,args);self.update_search_controls()

    def show(self,row=None,mode='recipes',settings=False,refresh=True):
        self.SetScreenVisible(True)
        if row is not None:self._select(row,mode)
        elif refresh:self.refresh()
        if settings and not self.config_open:self.toggle_config({})

    def SetScreenVisible(self,visible):
        if not visible:self.deactivate_search();self.clear_hover({})
        self._native_visible=bool(visible);self.root.SetVisible(bool(visible))

    def close(self,args):
        available = self._responsive is None or self._responsive['supported']
        if available and self.detail_open:self.close_details(args);self.update_search_controls();return
        if available and self.config_open:self.toggle_config(args);return
        self.remember();self.SetScreenVisible(False)
        if self.system.screen is self:self.system.screen=None
        if self.system.sidebar is not None and not self.system.sidebar._destroyed:self.system.sidebar.SetScreenVisible(True)

    def is_active(self):
        from RecipeViewer.lifecycle import screen_name
        return not self._destroyed and self._native_visible and self.root.GetVisible() and screen_name(clientApi.GetTopUI())==self.initial.get('container')

    def Update(self):
        if self._destroyed:return
        sidebar=self.system.sidebar
        visible=self._native_visible and (sidebar is None or sidebar._native_visible)
        if self.root.GetVisible()!=visible:
            self.root.SetVisible(visible)
            if not visible:self.clear_hover({})
        if self.is_active():BrowserScreen.Update(self)

    def on_hover(self,args):
        if self.is_active():
            if self.system.sidebar is not None:self.system.sidebar.clear_hover({})
            BrowserScreen.on_hover(self,args)

    def SetRemove(self):
        self.remember();self._destroyed=True;self.host._rv_viewer_controller=None
        self.host.RemoveChildControl(self.root)
