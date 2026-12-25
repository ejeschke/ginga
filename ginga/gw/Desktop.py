#
# Desktop.py -- Generic widgets Desktop GUI layout
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import math
import os.path
import uuid

from ginga.misc import Bunch, Callback
from ginga.gw import Widgets, Viewers, tab_dnd
from ginga.util import json
from ginga.locale.localize import _tr, N_


class Desktop(Callback.Callbacks):

    def __init__(self, app):
        super(Desktop, self).__init__()

        self.app = app
        self.logger = app.logger
        # for tabs
        self.tab = Bunch.caselessDict()
        self.workspace = Bunch.caselessDict()
        self.default_ws_name = None

        self.toplevels = []
        self.node = {}
        self.node_idx = 0
        self._cur_dialogs = []

        for name in ('page-switch', 'page-close', 'page-move',
                     'all-closed'):
            self.enable_callback(name)

    # --- Workspace Handling ---

    def make_ws(self, name, group=1, show_tabs=True, show_border=False,
                detachable=False, movable=False, tabpos=None,
                scrollable=True, closeable=False, wstype='tabs',
                use_toolbar=False, child_catalog={}):

        if (wstype in ('nb', 'ws', 'tabs')) and (not show_tabs):
            wstype = 'stack'

        ws = Workspace(name=name, wstype=wstype,
                       group=group, detachable=detachable, movable=movable,
                       use_toolbar=use_toolbar, child_catalog=child_catalog)
        ws.add_callback('page-switch', self.switch_page_cb)
        ws.add_callback('page-detach', self.page_detach_cb)
        ws.add_callback('page-move', self.page_move_cb)
        ws.add_callback('page-close', self.page_close_cb)

        nb = ws.nb

        if tabpos is None:
            tabpos = 'top'

        if (wstype == 'tabs') and show_tabs:
            nb.set_tab_position(tabpos)

        self.workspace[name] = ws
        return ws

    def delete_ws(self, name):
        if not self.has_ws(name):
            raise ValueError("No workspace named '%s'" % (name))

        # NOTE: currently the Desktop object does not close the window
        # or tab--you must manage that yourself
        del self.workspace[name]

    def has_ws(self, name):
        return name in self.workspace

    def get_ws(self, name):
        return self.workspace[name]

    def get_nb(self, name):
        return self.workspace[name].nb

    def get_default_ws(self):
        if self.default_ws_name is not None:
            return self.get_ws(self.default_ws_name)
        return None

    def get_size(self, widget):
        return widget.get_size()

    def get_ws_size(self, name):
        w = self.get_nb(name)
        return self.get_size(w)

    def get_ds_size(self):
        if len(self.toplevels) == 0:
            return None
        # TODO: fix -- assume first widget in toplevels is our desktop
        w = self.toplevels[0]
        return w.get_size()

    def set_ds_size(self, wd, ht):
        if len(self.toplevels) == 0:
            return
        w = self.toplevels[0]
        w.resize(wd, ht)

    def get_wsnames(self, group=1):
        res = []
        for name in self.workspace.keys():
            ws = self.workspace[name]
            if group is None:
                res.append(name)
            elif group == ws.group:
                res.append(name)
        return res

    def _get_unique_name(self):
        return '_uniq_' + str(uuid.uuid4())

    def get_tabnames(self, group=1, unique=False):
        """Return a list of all tab names.

        Parameters
        ----------
        group : int (optional, defaults to 1)
            Only return tabs that belong to a certain group.

        unique : bool (optional, defaults to False)
            If True, return the unique (coded) tab names,
            otherwise returns regular tab names (which will not
            include duplicate names).
        """
        res = []
        for name in self.tab.keys():
            if unique != (name.startswith('_uniq_')):
                continue
            bnch = self.tab[name]
            if group is None:
                res.append(name)
            elif group == bnch.group:
                res.append(name)
        return res

    def add_widget_as_toplevel(self, title, widget, data=None, name=None):
        topw = widget.get_app().make_window()
        topw.set_title(title)
        topw.set_widget(widget)
        topw.show()

        if name is None:
            name = title
        bnch = self.node.get(name, None)
        if bnch is None:
            # New toplevel, record info
            wd, ht = topw.get_size()
            x, y = topw.get_pos()
            params = Bunch.Bunch(width=wd, height=ht, xpos=x, ypos=y)
            bnch = Bunch.Bunch(kind='toplevel', widget=topw,
                               name=name, params=params)
            self.node[name] = bnch
        else:
            bnch.widget = topw    # record new top-level widget
            params = bnch.params
            topw.resize(params.width, params.height)
            topw.move(params.xpos, params.ypos)

        bnch = Bunch.Bunch(widget=widget, name=name,
                           enclosure='toplevel', parent=topw,
                           tabname=title, data=data,
                           uniqname=self._get_unique_name(),
                           group=1, wsname=None)
        if name not in self.tab:
            self.tab[name] = bnch
        self.tab[bnch.uniqname] = bnch
        return bnch

    def remove_widget_from_toplevel(self, name):
        """Close the window made by `add_widget_as_toplevel()` for the tab
        named `name` (its size and position are remembered under its name).
        """
        bnch = self.tab[name]
        widget = bnch.get('parent', bnch.widget)
        self.record_size(bnch.name)
        self._cleanup_tab(bnch.widget)
        self.remove_toplevel(widget)

    def remove_widget_from_dialog(self, name):
        """Close the dialog made by `add_widget_as_dialog()` for the tab
        named `name`.
        """
        bnch = self.tab[name]
        self._cleanup_tab(bnch.widget)
        self.remove_dialog(bnch.parent)

    def add_widget_as_dialog(self, title, widget, data=None):
        dialog = Widgets.Dialog(title=title,
                                flags=0,
                                buttons=[],
                                parent=self.app.w.root)
        box = dialog.get_content_area()
        box.add_widget(widget, stretch=1)
        dialog.show()

        bnch = Bunch.Bunch(widget=widget, name=title,
                           enclosure='dialog', parent=dialog,
                           tabname=title, data=data,
                           uniqname=self._get_unique_name(),
                           group=1, wsname=None)
        if title not in self.tab:
            self.tab[title] = bnch
        self.tab[bnch.uniqname] = bnch
        return bnch

    def add_tab(self, wsname, widget, group, labelname, tabname=None,
                data=None):
        ws = self.get_ws(wsname)
        if not tabname:
            tabname = labelname

        ws.add_tab(widget, title=labelname)
        bnch = Bunch.Bunch(widget=widget, name=labelname,
                           enclosure='workspace', workspace=ws,
                           tabname=tabname, data=data,
                           uniqname=self._get_unique_name(),
                           group=group, wsname=wsname)
        if tabname not in self.tab:
            self.tab[tabname] = bnch
        self.tab[bnch.uniqname] = bnch
        return bnch

    def record_size(self, name):
        bnch = self.node.get(name, None)
        if bnch is None:
            return
        widget = bnch.widget
        if widget is None:
            return
        params = bnch.params
        x, y = widget.get_pos()
        wd, ht = widget.get_size()
        params.update(dict(xpos=x, ypos=y, width=wd, height=ht))

    def _find_nb(self, tabname):
        if tabname not in self.tab:
            return (None, None)
        bnch = self.tab[tabname]
        if bnch.get('workspace', None) is None:
            # a window or dialog of its own
            return (None, None)
        page_num = bnch.workspace.nb.index_of(bnch.widget)
        if page_num < 0:
            return (None, None)
        return (bnch.workspace.nb, page_num)

    def _find_tab(self, widget):
        for key, bnch in self.tab.items():
            if widget == bnch.widget:
                return bnch
        return None

    def _cleanup_tab(self, widget):
        """Clean up our tabs table after a tab or window has been deleted."""
        found = []
        for key, bnch in self.tab.items():
            if widget == bnch.widget:
                found.append(key)
        for key in found:
            del self.tab[key]

    def raise_tab(self, tabname):
        # construct a list of the tabs to raise in the order they
        # should be raised
        l = []
        name = tabname.lower()
        while name in self.tab:
            bnch = self.tab[name]
            if bnch.wsname is None:
                break
            l.insert(0, name)
            name = bnch.wsname.lower()
            if name in l:
                break

        # now raise those tabs
        for name in l:
            nb, index = self._find_nb(name)
            if (nb is not None) and (index >= 0):
                nb.set_index(index)

    def remove_tab(self, tabname):
        """Remove the tab named `tabname` from its workspace, or close its
        window or dialog (see `add_widget_as_toplevel()` and
        `add_widget_as_dialog()`).
        """
        enclosure = self.tab[tabname].get('enclosure', 'workspace')
        if enclosure == 'toplevel':
            self.remove_widget_from_toplevel(tabname)
            return
        if enclosure == 'dialog':
            self.remove_widget_from_dialog(tabname)
            return
        nb, index = self._find_nb(tabname)
        widget = self.tab[tabname].widget
        if (nb is not None) and (index >= 0):
            nb.remove(widget)
        self._cleanup_tab(widget)

    def rename_tab(self, tabname, new_tabname):
        """Rename the tab (or window) `tabname` to `new_tabname`, with its
        title.

        Parameters
        ----------
        tabname : str
            The name of the tab.

        new_tabname : str
            The new name of the tab, which must not be in use by another
            tab (it may differ from `tabname` only in case).

        """
        bnch = self.tab[tabname]
        if (new_tabname in self.tab and
                self.tab[new_tabname] is not bnch):
            raise ValueError("Tab name already in use: '%s'" % (new_tabname))
        del self.tab[tabname]
        self.tab[new_tabname] = bnch
        bnch.tabname = new_tabname
        bnch.name = new_tabname

        widget = bnch.widget
        if bnch.enclosure == 'workspace':
            ws = bnch.workspace
            ws.rename_tab(widget, tabname, new_tabname)
            if ws.nb.index_of(widget) < 0:
                # the tab was moved to another workspace or detached into
                # a window of its own
                tw = tab_dnd.find_tabwidget(widget)
                if tw is not None:
                    tw.set_tab_title(widget, new_tabname)
                    top = getattr(tw, '_auto_toplevel', None)
                    if top is not None and tw.num_children() == 1:
                        top.set_title(new_tabname)
        else:
            # a toplevel window or dialog
            widget.extdata.tab_title = new_tabname
            parent = bnch.get('parent', None)
            if parent is not None and hasattr(parent, 'set_title'):
                parent.set_title(new_tabname)

        # recorded sizes and positions of windows
        if tabname in self.node:
            node = self.node.pop(tabname)
            node.name = new_tabname
            self.node[new_tabname] = node

    def highlight_tab(self, tabname, onoff):
        nb, index = self._find_nb(tabname)
        if (nb is not None) and hasattr(nb, 'highlight_tab'):
            nb.highlight_tab(index, onoff)

    def show_dialog(self, dialog):
        dialog.show()
        # save a handle so widgets aren't garbage collected
        if dialog not in self._cur_dialogs:
            self._cur_dialogs.append(dialog)

    def hide_dialog(self, dialog):
        dialog.hide()

    def remove_dialog(self, dialog):
        dialog.hide()
        if dialog in self._cur_dialogs:
            self._cur_dialogs.remove(dialog)
        dialog.delete()

    def add_toplevel(self, ws, wsname, width=700, height=700):
        topw = self.app.make_window(title=wsname)
        topw.resize(width, height)
        self.toplevels.append(topw)
        # TODO: don't ignore close, but handle workspace deletion
        topw.add_callback('close', lambda w: None)

        vbox = Widgets.VBox()
        vbox.set_border_width(0)
        topw.set_widget(vbox)

        vbox.add_widget(ws.get_widget(), stretch=1)
        topw.show()
        return topw

    def remove_toplevel(self, widget):
        """Close the top-level window `widget`.

        When the last of the desktop's top-level windows has been closed,
        the ``all-closed`` callback is made.
        """
        widget.hide()
        was_ours = widget in self.toplevels
        if was_ours:
            self.toplevels.remove(widget)
        widget.delete()
        if was_ours and len(self.toplevels) == 0:
            self.make_callback('all-closed')

    def create_toplevel_ws(self, wsname, width, height,
                           group=2, x=None, y=None, movable=False,
                           detachable=False):
        # create main frame
        root = self.app.make_window()

        # TODO: this needs to be more sophisticated
        # root.set_title(wsname)
        ws = self.make_ws(wsname, group=group, wstype='tabs',
                          use_toolbar=True, movable=movable,
                          detachable=detachable)
        ws.extdata.top_w = root

        vbox = Widgets.VBox()
        vbox.set_border_width(0)

        vbox.add_widget(ws, stretch=1)
        root.set_widget(vbox)

        root.resize(width, height)
        root.show()
        self.toplevels.append(root)

        if x is not None:
            root.move(x, y)

        return ws

    def _mk_take_tab_cb(self, tabname, to_nb):
        def _foo():
            nb, index = self._find_nb(tabname)
            widget = self.tab[tabname].widget
            if (nb is not None) and (index >= 0):
                nb.remove_tab(widget)
                to_nb.add_tab(widget, title=tabname)

        return _foo

    def _tab_moved(self, child, src_ws, dst_ws):
        """Update our records after `child` has moved from workspace
        `src_ws` to `dst_ws`, and tell anyone interested.
        """
        bnch = self._find_tab(child)
        if bnch is not None:
            bnch.workspace = dst_ws
            bnch.wsname = dst_ws.name
            # NOTE: src_ws is None if the tab came from a tab widget
            # that is not in one of our workspaces
            src_wsname = None if src_ws is None else src_ws.name
            self.make_callback('page-move', bnch.name, bnch.data,
                               src_wsname, dst_ws.name)
        if src_ws is not None:
            self._close_if_detached_and_empty(src_ws)

    def page_move_cb(self, ws, src_ws, child):
        self.logger.debug(f"page move: {child} to {ws.name}")
        self._tab_moved(child, src_ws, ws)

    def page_detach_cb(self, ws, child):
        """A tab was dragged out of workspace `ws` onto the desktop:
        give it a new top-level workspace of its own.
        """
        try:
            width, height = child.extdata.get('detach_size',
                                              child.get_size())
            pos = child.extdata.get('detach_pos', None)
            x, y = (None, None) if pos is None else pos
            title = child.extdata.get('tab_title', 'No Title')

            wsname = self._get_unique_ws_name(title)
            new_ws = self.create_toplevel_ws(wsname, width, height + 100,
                                             group=ws.group, x=x, y=y,
                                             movable=ws.movable,
                                             detachable=ws.detachable)
            # this workspace exists only to hold detached tabs: it goes
            # away when emptied, and when closed its tabs go back
            new_ws.extdata.detached = True
            root = new_ws.extdata.top_w
            root.set_title(title)
            root.add_callback('close',
                              lambda w: self._close_detached_ws(new_ws))
            child.extdata.detached_from = ws.name

            new_ws.add_tab(child, title=title)
            self._tab_moved(child, ws, new_ws)

        except Exception as e:
            self.logger.error(f"error detaching page: {e}", exc_info=True)

    def _get_unique_ws_name(self, title):
        name = f"{title} (detached)"
        i = 1
        while self.has_ws(name):
            i += 1
            name = f"{title} (detached {i})"
        return name

    def _close_if_detached_and_empty(self, ws):
        if ws.extdata.get('detached', False) and ws.num_pages() == 0:
            self._remove_detached_ws(ws)

    def _remove_detached_ws(self, ws):
        if not ws.extdata.get('detached', False):
            # already removed
            return
        top_w = ws.extdata.get('top_w', None)
        ws.extdata.detached = False
        if self.has_ws(ws.name):
            self.delete_ws(ws.name)
        if top_w is not None:
            self.remove_toplevel(top_w)

    def _close_detached_ws(self, ws):
        """The user closed a window holding detached tabs: put each tab
        back in the workspace it was detached from (or another workspace
        of the same group, if that one is gone) rather than destroy it.
        """
        for child in list(ws.nb.get_children()):
            dst_ws = self._find_home_ws(child, ws)
            if dst_ws is None:
                self.logger.warning(f"no workspace to return {child} to")
                continue
            title = child.extdata.get('tab_title', '')
            ws.remove_tab(child)
            dst_ws.add_tab(child, title=title)
            self._tab_moved(child, ws, dst_ws)
        if ws.num_pages() == 0:
            self._remove_detached_ws(ws)

    def _find_home_ws(self, child, from_ws):
        name = child.extdata.get('detached_from', None)
        if name is not None and self.has_ws(name):
            return self.get_ws(name)
        for ws in self.workspace.values():
            if (ws is not from_ws and ws.group == from_ws.group and
                    not ws.extdata.get('detached', False) and
                    ws.wstype == 'tabs'):
                return ws
        return None

    def switch_page_cb(self, ws, child):
        self.logger.debug("page switch: %s" % str(child))
        bnch = self._find_tab(child)
        if bnch is not None:
            self.make_callback('page-switch', bnch.name, bnch.data)
        return False

    def page_close_cb(self, ws, child):
        self.logger.debug("page close: %s" % str(child))
        bnch = self._find_tab(child)
        if bnch is not None:
            self.make_callback('page-close', bnch.name, bnch.data)
        return False

    def make_desktop(self, layout, widget_dict=None):
        if widget_dict is None:
            widget_dict = {}
        self.node = {}
        self.node_idx = 0

        def process_common_params(kind, widget, params):
            subst_params = Bunch.Bunch(name=None, height=-1, width=-1,
                                       xpos=-1, ypos=-1, spacing=None)
            subst_params.update(params)
            params.update(subst_params)

            if params.name is not None:
                name = params.name
                widget_dict[params.name] = widget
            else:
                name = '%s_%d' % (kind, self.node_idx)
                self.node_idx += 1

            bnch = Bunch.Bunch(kind=kind, widget=widget,
                               name=name, params=params)
            self.node[name] = bnch

            # User is specifying the size of the widget
            if isinstance(widget, Widgets.WidgetBase):

                if params.spacing is not None:
                    widget.set_spacing(params.spacing)

                # directive to size widget
                if (params.width >= 0) or (params.height >= 0):
                    if params.width < 0:
                        width = widget.get_size()[0]
                    else:
                        width = params.width
                    if params.height < 0:
                        height = widget.get_size()[1]
                    else:
                        height = params.height
                    widget.resize(width, height)

                # User wants to place window somewhere
                if kind in ['top', 'dialog']:
                    if params.xpos >= 0:
                        widget.move(params.xpos, params.ypos)

            return bnch

        def make_widget(kind, params, args, pack):
            kind = kind.lower()

            # Process workspace parameters
            param_dict = Bunch.Bunch(name=None, title=None, height=-1,
                                     width=-1, group=1, show_tabs=True,
                                     show_border=False, scrollable=True,
                                     detachable=False, movable=False,
                                     wstype='tabs',
                                     tabpos='top', use_toolbar=False)
            param_dict.update(params)
            params.update(param_dict)

            if kind == 'widget':
                widget = args[0]

            elif kind == 'ws':
                group = int(params.group)
                child_catalog = params.get('child_attribs', {})
                ws = self.make_ws(params.name, group=group,
                                  show_tabs=params.show_tabs,
                                  show_border=params.show_border,
                                  detachable=params.detachable,
                                  movable=params.movable,
                                  tabpos=params.tabpos,
                                  wstype=params.wstype,
                                  scrollable=params.scrollable,
                                  use_toolbar=params.use_toolbar,
                                  child_catalog=child_catalog)
                widget = ws
                # debug(widget)
                if params.get('default', False):
                    self.default_ws_name = params.name

            # If a title was passed as a parameter, then make a frame to
            # wrap the widget using the title.
            if params.title:
                fr = Widgets.Frame(title=params.title)
                fr.set_widget(widget)
                pack(fr)
            else:
                pack(widget)

            res = []
            if (kind == 'ws') and (len(args) > 0):
                # <-- Workspace specified a sub-layout.  We expect a list
                # of tabname, layout pairs--iterate over these and add them
                # to the workspace as tabs.
                for tabname, layout in args[0]:
                    def pack(w):
                        # ?why should group be the same as parent group?
                        self.add_tab(params.name, w, group,
                                     tabname, tabname.lower())

                    res.append((tabname, make(layout, pack)))

            bnch = process_common_params(kind, widget, params)
            if kind == 'ws':
                bnch.ws = ws

            # return [kind, params] + res
            return [kind, params, res]

        # Horizontal adjustable panel
        def hpanel(params, cols, pack):
            res = []
            if len(cols) >= 2:
                widget = Widgets.Splitter(orientation='horizontal')
                process_common_params('hpanel', widget, params)

                sizes = []
                for col in cols:
                    c = make(col, lambda w: widget.add_widget(w))
                    res.append(c)

                    # collect widths to set width of panes
                    s_params = col[1]
                    if 'width' in s_params:
                        sizes.append(s_params['width'])

                sizes = params.get('sizes', sizes)
                if len(sizes) == len(cols):
                    widget.set_sizes(sizes)
                    params.update(dict(sizes=sizes))

            elif len(cols) == 1:
                widget = Widgets.HBox()
                widget.set_border_width(0)
                process_common_params('hbox', widget, params)

                c = make(cols[0], lambda w: widget.add_widget(w, stretch=1))
                res.append(c)
                # widget.show()

            pack(widget)
            return ['hpanel', params] + res

        # Vertical adjustable panel
        def vpanel(params, rows, pack):
            res = []
            if len(rows) >= 2:
                widget = Widgets.Splitter(orientation='vertical')
                process_common_params('vpanel', widget, params)

                sizes = []
                for row in rows:
                    r = make(row, lambda w: widget.add_widget(w))
                    res.append(r)

                    # collect heights to set height of panes
                    s_params = row[1]
                    if 'height' in s_params:
                        sizes.append(s_params['height'])

                sizes = params.get('sizes', sizes)
                if len(sizes) == len(rows):
                    widget.set_sizes(sizes)
                    params.update(dict(sizes=sizes))

            elif len(rows) == 1:
                widget = Widgets.VBox()
                widget.set_border_width(0)
                process_common_params('vbox', widget, params)

                r = make(rows[0], lambda w: widget.add_widget(w, stretch=1))
                res.append(r)
                # widget.show()

            pack(widget)
            return ['vpanel', params] + res

        # Horizontal fixed array
        def hbox(params, cols, pack):
            widget = Widgets.HBox()
            widget.set_border_width(params.get('border_width', 0))
            spacing = params.get('spacing', None)
            if spacing is None:
                spacing = 0
            widget.set_spacing(spacing)

            res = []
            for dct in cols:
                if isinstance(dct, dict):
                    stretch = dct.get('stretch', 0)
                    col = dct.get('col', None)
                else:
                    # assume a list defining the col
                    assert isinstance(dct, list)
                    col = dct
                    if len(dct) >= 2 and isinstance(dct[1], dict):
                        stretch = dct[1].get('stretch', 0)
                if col is not None:
                    c = make(col, lambda w: widget.add_widget(w,
                                                              stretch=stretch))
                    c = dict(col=c, stretch=stretch)
                    res.append(c)

            process_common_params('hbox', widget, params)
            pack(widget)
            return ['hbox', params] + res

        # Vertical fixed array
        def vbox(params, rows, pack):
            widget = Widgets.VBox()
            widget.set_border_width(params.get('border_width', 0))
            spacing = params.get('spacing', None)
            if spacing is None:
                spacing = 0
            widget.set_spacing(spacing)

            res = []
            for dct in rows:
                if isinstance(dct, dict):
                    stretch = dct.get('stretch', 0)
                    row = dct.get('row', None)
                else:
                    # assume a list defining the row
                    assert isinstance(dct, list)
                    row = dct
                    stretch = 0
                    if len(dct) >= 2 and isinstance(dct[1], dict):
                        stretch = dct[1].get('stretch', 0)
                if row is not None:
                    r = make(row, lambda w: widget.add_widget(w,
                                                              stretch=stretch))
                    r = dict(row=r, stretch=stretch)
                    res.append(r)

            process_common_params('vbox', widget, params)
            pack(widget)
            return ['vbox', params] + res

        # scrollable
        def scrollable(params, rest, pack):
            widget = Widgets.ScrollArea()
            r = make(rest[0], lambda w: widget.set_widget(w))

            process_common_params('scrollable', widget, params)
            pack(widget)
            return ['scrollable', params, r]

        # top-level dialog box
        def dialog(params, rows, pack):
            if len(self.toplevels) == 0:
                raise ValueError("Need a top-level window to parent a dialog")

            # any old top-level will do, for now...
            top_w = self.toplevels[0]
            widget = Widgets.Dialog(parent=top_w)
            container = widget.get_content_area()

            res = []
            for dct in rows:
                if isinstance(dct, dict):
                    stretch = dct.get('stretch', 1)
                    row = dct.get('row', None)
                else:
                    # assume a list defining the row
                    stretch = 1
                    row = dct
                if row is not None:
                    r = make(row,
                             lambda w: container.add_widget(w,
                                                            stretch=stretch))
                    r = dict(row=r, stretch=stretch)
                    res.append(r)

            process_common_params('dialog', widget, params)

            widget.show()
            return ['dialog', params] + res

        # top-level window
        def toplevel(params, rows, pack):
            widget = self.app.make_window()
            self.toplevels.append(widget)

            if len(rows) != 1:
                raise ValueError("top-level windows can only have 1 child")

            res = []
            dct = rows[0]
            if isinstance(dct, dict):
                row = dct.get('row', None)
            else:
                # assume a list defining the row
                row = dct
            if row is not None:
                r = make(row, lambda w: widget.set_widget(w))
                r = dict(row=r)
                res.append(r)

            process_common_params('top', widget, params)

            widget.show()
            return ['top', params] + res

        # Sequence of separate top-level items
        def seq(params, cols, pack):
            def mypack(w):
                w_top = self.app.make_window()
                # Ask the size of the widget that wants to get packed
                # and resize the top-level to fit
                wd, ht = w.get_size()
                w_top.resize(wd, ht)
                w_top.set_widget(w)
                self.toplevels.append(w_top)
                w_top.show()
                process_common_params('top', w_top, params)

            res = []
            for dct in cols:
                if isinstance(dct, dict):
                    col = dct.get('col', None)
                else:
                    # assume a list defining the col
                    col = dct
                if col is not None:
                    res.append(make(col, mypack))

            # presumably, the passed-in pack is a no-op, so this
            # should do nothing
            widget = Widgets.Label("Placeholder")
            pack(widget)
            return ['seq', params] + res

        def make(constituents, pack):
            kind = constituents[0]
            params = Bunch.Bunch(constituents[1])
            if len(constituents) > 2:
                rest = constituents[2:]
            else:
                rest = []

            if kind == 'vpanel':
                res = vpanel(params, rest, pack)
            elif kind == 'hpanel':
                res = hpanel(params, rest, pack)
            elif kind == 'vbox':
                res = vbox(params, rest, pack)
            elif kind == 'hbox':
                res = hbox(params, rest, pack)
            elif kind == 'scrollable':
                res = scrollable(params, rest, pack)
            elif kind == 'dialog':
                res = dialog(params, rest, pack)
            elif kind == 'top':
                res = toplevel(params, rest, pack)
            elif kind == 'seq':
                res = seq(params, rest, pack)
            elif kind in ('ws', 'widget'):
                res = make_widget(kind, params, rest, pack)
            elif kind in ('tabs', 'mdi', 'stack', 'grid'):
                raise ValueError(f"don't understand kind: '{kind}' (for a "
                                 f"workspace, use ['ws', {{'wstype': "
                                 f"'{kind}', ...}}])")
            else:
                raise ValueError(f"don't understand kind: '{kind}'")

            return res

        self.layout = make(layout, lambda w: None)
        return self.layout

    def record_sizes(self):
        """Record sizes of all container widgets in the layout.
        The sizes are recorded in the `params` mappings in the layout.
        """
        for rec in self.node.values():
            w = rec.widget
            wd, ht = w.get_size()

            rec.params.update(dict(name=rec.name, width=wd, height=ht))

            if rec.kind in ('hpanel', 'vpanel'):
                sizes = w.get_sizes()
                rec.params.update(dict(sizes=sizes))

            if rec.kind in ('ws',):
                # record ws type
                wstype = rec.ws.wstype
                d = dict(wstype=wstype)
                cfg_d = rec.ws.get_configuration()
                d['child_attribs'] = cfg_d['tabs']
                rec.params.update(d)

            if rec.kind == 'top':
                # record position for top-level widgets as well
                x, y = w.get_pos()
                if x is not None and y is not None:
                    # we don't always get reliable information about position
                    rec.params.update(dict(xpos=x, ypos=y))

    def write_layout_conf(self, lo_file, layout=None):
        if layout is None:
            layout = self.layout

        self.record_sizes()

        # write layout
        _n, ext = os.path.splitext(lo_file)
        with open(lo_file, 'w') as out_f:
            if len(ext) == 0:
                import pprint
                pprint.pprint(layout, out_f)
            elif ext.lower() in ['.yml', '.yaml']:
                import yaml
                out_f.write(yaml.dump(layout, indent=2))
            else:
                out_f.write(json.dumps(layout, indent=2))

    def read_layout_conf(self, lo_file):
        # read layout
        with open(lo_file, 'r') as in_f:
            buf = in_f.read()

        _n, ext = os.path.splitext(lo_file)
        if len(ext) == 0:
            # older, python format
            import ast
            layout = ast.literal_eval(buf)
        elif ext.lower() in ['.yml', '.yaml']:
            import yaml
            layout = yaml.safe_load(buf)
        else:
            layout = json.loads(buf)
        return layout

    def build_desktop(self, layout, lo_file=None, widget_dict=None):
        if lo_file is not None and os.path.exists(lo_file):
            alt_layout = layout
            try:
                layout = self.read_layout_conf(lo_file)
                # how tabs can be dragged is up to the application, not
                # the saved layout (which records the flags as they were
                # when it was saved)
                ws_params = _get_ws_params(alt_layout)
                for name, params in _get_ws_params(layout).items():
                    if name in ws_params:
                        for key in _APP_WS_PARAMS:
                            params[key] = ws_params[name].get(key, False)

            except Exception as e:
                self.logger.warning("Error reading saved layout: %s" % (str(e)))
                self.logger.info("reverting to default layout")
                layout = alt_layout

        return self.make_desktop(layout, widget_dict=widget_dict)


# workspace parameters in a layout that are always taken from the
# application's layout, not a saved one
_APP_WS_PARAMS = ('movable', 'detachable')


def _get_ws_params(layout):
    """Return a dict mapping the name of each workspace in `layout` to
    its parameters.
    """
    res = {}

    # NOTE: a layout read from a file has Bunch, not dict, parameters
    mappings = (dict, Bunch.Bunch)

    def _walk(item):
        if isinstance(item, (list, tuple)):
            if (len(item) >= 2 and item[0] == 'ws' and
                    isinstance(item[1], mappings) and 'name' in item[1]):
                res[item[1]['name']] = item[1]
            for elt in item:
                _walk(elt)
        elif isinstance(item, mappings):
            for elt in item.values():
                _walk(elt)

    _walk(layout)
    return res


# WORKSPACES #####

class Workspace(Widgets.VBox):

    def __init__(self, name, wstype='tab', group=0, detachable=False,
                 movable=False, use_toolbar=False, child_catalog={}):
        Widgets.VBox.__init__(self)

        self.name = name
        self.wstype = wstype
        self.wstypes = ['tabs', 'mdi', 'stack', 'grid']
        self.vbox = self
        self.vbox.set_spacing(0)
        self.vbox.set_border_width(0)
        self.nb = None
        self.group = group
        self.detachable = detachable
        self.movable = movable
        self.mdi_menu = None
        # display labels (marked for translation, rendered with _tr() below);
        # wstypes_l holds the canonical values used by index in callbacks
        self.wstypes_c = [N_('Tabs'), N_('Grid'), N_('MDI'), N_('Stack')]
        self.wstypes_l = ['tabs', 'grid', 'mdi', 'stack']
        self.extdata = Bunch.Bunch(toolbar=None)
        self.toolbar = None
        self.child_catalog = child_catalog
        self.nb_cache = dict()

        if use_toolbar:
            toolbar = Widgets.Toolbar(orientation='horizontal')
            toolbar.set_border_width(0)
            self.vbox.add_widget(toolbar, stretch=0)
            self.toolbar = toolbar
            self.extdata.toolbar = toolbar

            ws_menu = toolbar.add_menu(_tr("Workspace"))
            item = ws_menu.add_name(_tr("Close"))
            item.add_callback('activated', self._close_menuitem_cb)

        self._set_wstype(wstype)
        self.vbox.add_widget(self.nb, stretch=1)

        if use_toolbar:
            cbox = Widgets.ComboBox()
            for _wstype in self.wstypes_c:
                cbox.append_text(_tr(_wstype))
            idx = self.wstypes_l.index(wstype)
            cbox.set_index(idx)
            cbox.add_callback('activated', self.config_wstype_cb)
            cbox.set_tooltip(_tr("Set workspace type"))
            self.toolbar.add_widget(cbox)

            mdi_menu = self.toolbar.add_menu(_tr("MDI"))

            item = mdi_menu.add_name(_tr("Tile Panes"))
            item.add_callback('activated',
                              lambda *args: self.tile_panes_cb())

            item = mdi_menu.add_name(_tr("Cascade Panes"))
            item.add_callback('activated',
                              lambda *args: self.cascade_panes_cb())
            self.mdi_menu = mdi_menu
            self.extdata.mdi_menu = mdi_menu
            self._update_mdi_menu()

        for name in ('page-switch', 'page-detach', 'page-move',
                     'page-close', 'page-removed', 'page-added',
                     'ws-close'):
            self.enable_callback(name)

    def _set_wstype(self, wstype):
        if wstype in ('tabs', 'nb', 'ws'):
            wstype = 'tabs'
            nb = self.nb_cache.get(wstype, None)
            if nb is None:
                nb = Widgets.TabWidget(detachable=self.detachable,
                                       movable=self.movable,
                                       reorderable=True, group=self.group)
            self.nb = nb

        elif wstype == 'mdi':
            nb = self.nb_cache.get(wstype, None)
            if nb is None:
                nb = Widgets.MDIWidget(mode='mdi')
            self.nb = nb

        elif wstype == 'stack':
            nb = self.nb_cache.get(wstype, None)
            if nb is None:
                nb = Widgets.StackWidget()
            self.nb = nb

        elif wstype == 'grid':
            nb = self.nb_cache.get(wstype, None)
            if nb is None:
                nb = SymmetricGridWidget()
            self.nb = nb

        self._update_mdi_menu()
        if self.nb.has_callback('page-switch'):
            self.nb.add_callback('page-switch', self._switch_page_cb)
        # so that a tab widget can be traced back to its workspace
        self.nb.extdata.workspace = self
        if self.nb.has_callback('page-detach'):
            self.nb.add_callback('page-detach', self._detach_page_cb)
        if self.nb.has_callback('page-move'):
            self.nb.add_callback('page-move', self._move_page_cb)
        if self.nb.has_callback('page-close'):
            self.nb.add_callback('page-close', self._close_page_cb)
        if self.nb.has_callback('child-added'):
            self.nb.add_callback('child-added', self._page_added_cb)
        elif self.nb.has_callback('widget-added'):
            self.nb.add_callback('widget-added', self._page_added_cb)
        if self.nb.has_callback('child-removed'):
            self.nb.add_callback('child-removed', self._page_removed_cb)
        elif self.nb.has_callback('widget-removed'):
            self.nb.add_callback('widget-removed', self._page_removed_cb)

        self.wstype = wstype

    def resize(self, wd, ht):
        if self.nb is not None:
            self.nb.resize(wd, ht)

    def _update_mdi_menu(self):
        if self.mdi_menu is None:
            return
        if isinstance(self.nb, Widgets.MDIWidget) and self.nb.true_mdi:
            self.mdi_menu.set_enabled(True)
        else:
            self.mdi_menu.set_enabled(False)

    def tile_panes_cb(self):
        if isinstance(self.nb, Widgets.MDIWidget) and self.nb.true_mdi:
            self.nb.tile_panes()

    def cascade_panes_cb(self):
        if isinstance(self.nb, Widgets.MDIWidget) and self.nb.true_mdi:
            self.nb.cascade_panes()

    def tabstoggle_cb(self, tf):
        if isinstance(self.nb, Widgets.MDIWidget) and self.nb.true_mdi:
            self.nb.use_tabs(tf)

    def _switch_page_cb(self, nb, child):
        self.focus_index()
        # redirect widget callback into workspace callback
        self.make_callback('page-switch', child)

    def _detach_page_cb(self, nb, child):
        # redirect widget callback into workspace callback
        self.make_callback('page-detach', child)

    def _move_page_cb(self, nb, src_nb, child):
        # redirect widget callback into workspace callback, naming the
        # workspace the page came from
        src_ws = src_nb.extdata.get('workspace', None)
        self.make_callback('page-move', src_ws, child)

    def _page_added_cb(self, nb, child):
        # redirect widget callback into workspace callback
        self.make_callback('page-added', child)

    def _page_removed_cb(self, nb, child):
        # redirect widget callback into workspace callback
        self.make_callback('page-removed', child)

    def _close_page_cb(self, nb, child):
        # redirect widget callback into workspace callback
        self.make_callback('page-close', child)

    def _close_menuitem_cb(self, *args):
        self.make_callback('ws-close')

    def num_pages(self):
        return self.nb.num_children()

    def configure_wstype(self, wstype):
        old_widget = self.nb
        # remember which tab was on top
        idx = old_widget.get_index()

        old_wstype = self.wstype
        if old_wstype == 'mdi':
            # if we are transitioning away from an MDI window
            # grab the size and position of all children
            children = list(old_widget.get_children())
            for child in children:
                title = child.extdata.get('tab_title', '')
                d = self.child_catalog.get(title, {})
                d['mdi_size'] = old_widget.get_child_size(child)
                d['mdi_pos'] = old_widget.get_child_position(child)

        self._set_wstype(wstype)

        # reparent children under new widget
        for child in list(old_widget.get_children()):
            title = child.extdata.get('tab_title', '')
            child.hide()
            old_widget.remove(child)
            self.add_tab(child, title=title)
            child.show()

        # swap widgets in the parent vbox
        self.vbox.remove(old_widget)
        self.vbox.add_widget(self.nb, stretch=1)

        # restore focus to widget that was on top
        if idx >= 0:
            self.nb.set_index(idx)
        self.focus_index()

    def config_wstype_cb(self, w, idx):
        wstype = self.wstypes_l[idx]
        self.configure_wstype(wstype)

    def cycle_wstype(self):
        idx = self.wstypes.index(self.wstype)
        idx = (idx + 1) % len(self.wstypes)
        wstype = self.wstypes[idx]
        self.configure_wstype(wstype)

    def focus_index(self):
        def _f(widget):
            # TODO: this probably just ought to check whether a widget
            # *can take* focus
            if isinstance(widget, Viewers.GingaViewerWidget):
                widget.focus()
                return True
            # widget can't take focus.  If it is a container widget,
            # check its children
            if isinstance(widget, Widgets.Widget) and widget.is_container():
                for child in widget.get_children():
                    if _f(child):
                        return True
                return False
            return False

        cur_idx = self.nb.get_index()
        try:
            child = self.nb.index_to_widget(cur_idx)
        except IndexError:
            return
        _f(child)

    def to_next(self):
        num_tabs = self.nb.num_children()
        cur_idx = self.nb.get_index()
        new_idx = (cur_idx + 1) % num_tabs
        self.nb.set_index(new_idx)
        self.focus_index()

    def to_previous(self):
        num_tabs = self.nb.num_children()
        new_idx = self.nb.get_index() - 1
        if new_idx < 0:
            new_idx = max(num_tabs - 1, 0)
        self.nb.set_index(new_idx)
        self.focus_index()

    def add_tab(self, child, title=''):
        d = {}
        if len(title) > 0 and title in self.child_catalog:
            d = self.child_catalog.get(title, {})
        w = self.nb.add_widget(child, title=title)
        child.extdata.tab_title = title

        if self.wstype == 'mdi':
            mdi_pos = d.get('mdi_pos', None)
            size = d.get('mdi_size', None)
            if w is not None:
                if size is not None:
                    w.resize(*size)
                if mdi_pos is not None:
                    w.move(*mdi_pos)

    def remove_tab(self, child):
        self.record_position(child)
        self.nb.remove(child)

    def rename_tab(self, child, title, new_title):
        """Change the title of `child` from `title` to `new_title`,
        keeping its recorded position and size."""
        if title in self.child_catalog:
            d = self.child_catalog.pop(title)
            d['title'] = new_title
            self.child_catalog[new_title] = d
        self.nb.set_tab_title(child, new_title)

    def get_configuration(self):
        """Return the configuration of this workspace as a dictionary."""
        cd = dict()
        for child in self.nb.get_children():
            if child.get_widget() is None:
                continue
            if hasattr(self.nb, 'get_configuration'):
                bnch = Bunch.Bunch(self.nb.get_configuration(child))
                mdi_pos = (bnch.x, bnch.y)
                size = (bnch.width, bnch.height)
                title = bnch.title
            else:
                title = child.extdata.get('tab_title', None)
                mdi_pos = child.extdata.get('mdi_pos', (0, 0))
                size = child.extdata.get('mdi_size', None)
                if size is None:
                    size = child.get_size()
            if title is not None:
                cd[title] = dict(title=title, mdi_pos=mdi_pos,
                                 mdi_size=size)
        nb_wd, nb_ht = self.nb.get_size()
        res = dict(wsname=self.name, wstype=self.wstype,
                   width=nb_wd, height=nb_ht, tabs=cd)
        return res

    def record_position(self, child):
        """Record the position and size of `child` in this workspace."""
        if child.get_widget() is None:
            return
        title = child.extdata.get('tab_title', None)
        if title is None:
            return
        tabs_dct = self.child_catalog.setdefault(title, {})
        tabs_dct['title'] = title
        pos = child.extdata.get('mdi_pos', None)
        if pos is None and self.wstype == 'mdi':
            tabs_dct['mdi_pos'] = self.nb.get_child_position(child)
        size = child.extdata.get('mdi_size', None)
        if size is None and self.wstype == 'mdi':
            tabs_dct['mdi_size'] = self.nb.get_child_size(child)

    def record_positions(self):
        """Record our placement and size of child windows in the workspace."""
        res = self.get_configuration()
        self.child_catalog.update(res['tabs'])
        return res


class SymmetricGridWidget(Widgets.GridBox):
    """Custom widget for grid-type workspace that has the API of a
    tab-like widget.
    """

    def __init__(self):
        super(SymmetricGridWidget, self).__init__()

        self.set_margins(0, 0, 0, 0)
        self.set_spacing(2)
        self.cur_index = 0

        for name in ['page-switch']:
            self.enable_callback(name)

    def _calc_dims(self, num_widgets):
        rows = int(round(math.sqrt(num_widgets)))
        cols = rows
        if rows ** 2 < num_widgets:
            cols += 1
        return rows, cols

    def _relayout(self, widgets):
        # remove all the old widgets
        # TEMP: this call causes a recursive loop to happen
        # self.remove_all()
        children = list(self.get_children())
        for child in children:
            super(SymmetricGridWidget, self).remove(child)

        # calculate number of rows and cols, try to maintain a square
        # TODO: take into account the window geometry
        num_widgets = len(widgets)
        rows, cols = self._calc_dims(num_widgets)

        self.resize_grid(rows, cols)

        # add them back in, in a grid
        for i in range(0, rows):
            for j in range(0, cols):
                index = i * cols + j
                if index < num_widgets:
                    child = widgets[index]
                    super(SymmetricGridWidget, self).add_widget(child, i, j,
                                                                stretch=1)

    def add_widget(self, child, title=''):
        num_widgets = self.num_children()
        o_rows, o_cols = self._calc_dims(num_widgets)

        num_widgets += 1
        rows, cols = self._calc_dims(num_widgets)

        # attach title to child
        child.extdata.tab_title = title

        if (o_rows, o_cols) == (rows, cols):
            # size of matrix has not changed--
            # we can be a little efficient here and skip rebuilding
            j = num_widgets - ((rows - 1) * cols) - 1
            super(SymmetricGridWidget, self).add_widget(child, rows - 1, j,
                                                        stretch=1)
        else:
            widgets = list(self.get_children())
            widgets.append(child)
            self._relayout(widgets)

        #self.make_callback('widget-added', child)
        self.make_callback('page-added', child)

    def remove(self, child, delete=False):

        widgets = list(self.get_children())
        try:
            idx = widgets.index(child)

        except (IndexError, ValueError):
            raise ValueError("child not in container")

        o_rows, o_cols = self._calc_dims(len(widgets))

        super(SymmetricGridWidget, self).remove(child)

        num_widgets = self.num_children()
        rows, cols = self._calc_dims(num_widgets)

        # if size of matrix has not changed AND user only deleted from
        # the end--we can be a little efficient here and skip rebuilding
        if (child != widgets[-1]) or ((o_rows, o_cols) != (rows, cols)):
            widgets = list(self.get_children())
            self._relayout(widgets)

        if idx < self.cur_index:
            # deleted a widget lower than the current index:
            # current index just shifts down
            self.cur_index -= 1

        elif idx == self.cur_index:
            # deleted same widget as current index
            self.cur_index = -1
            num_children = self.num_children()
            if 0 <= idx < num_children:
                # we can keep same index
                self.set_index(idx)
            else:
                # pick acceptable index
                idx = max(0, min(idx - 1, num_children - 1))
                if num_children > 0:
                    self.set_index(idx)

    def get_index(self):
        return self.cur_index

    def set_index(self, idx):
        old_index = self.cur_index
        num_children = self.num_children()
        if 0 <= idx < num_children:
            self.cur_index = idx
            child = self.get_children()[idx]
            #child.focus()

            if old_index != idx:
                self.make_callback('page-switch', child)

        else:
            raise ValueError("index (%d) inconsistent with number of children (%d)" %
                             (idx, num_children))

    def index_of(self, child):
        children = self.get_children()
        try:
            return children.index(child)
        except (IndexError, ValueError):
            return -1

    def index_to_widget(self, idx):
        children = self.get_children()
        return children[idx]

# END
