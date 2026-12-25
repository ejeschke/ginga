.. _ch-dev-desktop:

++++++++++++++++++++++++++
The Desktop and Workspaces
++++++++++++++++++++++++++

The windows of the reference viewer are built and managed by a *desktop*
(:class:`ginga.gw.Desktop.Desktop`), from a layout table.  The places in
the layout that hold the viewers of the channels and the GUIs of the
plugins are *workspaces* (:class:`ginga.gw.Desktop.Workspace`), and each
item in a workspace is called a *tab*, whatever the type of the workspace
(tabs, MDI windows, a stack or a grid).  The user's view of these is
described in :ref:`concepts-workspaces`, and the format of the layout table
in :ref:`sec-workspaceconfig`.  This chapter describes the desktop and the
workspaces for a developer: how a plugin or a program finds and changes
them, and their callbacks.

In a plugin, the desktop of the reference viewer is ``fv.ds``.

Building the desktop
====================

The reference viewer builds its desktop when it starts, with::

    ds = Desktop.Desktop(app)
    ds.build_desktop(layout, lo_file=lo_file, widget_dict=widget_dict)

``layout`` is the layout table (that of the reference viewer is
``ginga.rv.main.default_layout``, and a program can give its own with
``ReferenceViewer(layout=...)``).  If ``lo_file`` exists, the layout saved
in it (see below) is used instead; if it can't be read, ``layout`` is used.
The ``movable`` and ``detachable`` options of the workspaces are always
taken from ``layout``, not from the saved file, since they are up to the
application.

``widget_dict``, if given, is a ``dict`` that is filled with the widget
made for each entry of the layout that has a ``name``.  The reference
viewer uses the ones named ``menu`` and ``status``, for example, to place
its menu bar and status bar.

``ds.make_desktop(layout, widget_dict=None)`` builds a desktop from
``layout`` alone.

Saving the layout
-----------------

``ds.write_layout_conf(lo_file)`` records the present size of each entry of
the layout, the sizes of the panes of each panel, the position of each
window, and the type of each workspace and the titles, positions and sizes
of its tabs (``child_attribs``), and writes the layout to ``lo_file``: as
JSON, as YAML if the file name ends with ``.yml`` or ``.yaml``, or as a
Python literal if it has no extension.  ``ds.read_layout_conf(lo_file)``
reads it back.  The reference viewer writes its layout when it quits,
unless its ``save_layout`` setting is ``False`` (see
:ref:`sec-workspaceconfig`).

The desktop
===========

Workspaces
----------

The desktop keeps the workspaces by name; workspace names are not case
sensitive.

* ``ds.get_ws(name)`` returns the workspace named ``name``, and
  ``ds.has_ws(name)`` tells whether there is one.
* ``ds.get_nb(name)`` returns the container widget of the workspace (its
  ``nb`` attribute; see below).
* ``ds.get_default_ws()`` returns the workspace that has the ``default``
  option in the layout, where the reference viewer puts new channels, or
  ``None``.
* ``ds.get_wsnames(group=1)`` returns the names of the workspaces of a
  group (see below), or of all the workspaces if ``group`` is ``None``.
* ``ds.make_ws(name, group=1, wstype='tabs', use_toolbar=False,
  movable=False, detachable=False, tabpos=None, show_tabs=True, ...)`` makes
  a workspace (with the options of a ``ws`` entry of the layout) and
  records it.  It is not placed anywhere: add it as a tab of another
  workspace with ``ds.add_tab()``, or in a window of its own with
  ``ds.add_toplevel(ws, wsname, width=700, height=700)``.
* ``ds.create_toplevel_ws(wsname, width, height, group=2, x=None, y=None,
  movable=False, detachable=False)`` makes a ``tabs`` workspace, with a
  toolbar, in a new window, and returns it.
* ``ds.delete_ws(name)`` forgets the workspace named ``name``.  It does not
  close its window or tab; the caller must do that.

In the reference viewer (and in a program built on
:class:`ginga.rv.GenericControl.GenericShell`), ``fv.add_workspace(wsname,
wstype, inSpace=None)`` adds a workspace for channels, in group 1, to the
workspace named ``inSpace`` (the main workspace if ``None``), or to a new
window if ``inSpace`` is ``'top level'``.  The generic shell's version also
takes ``movable`` and ``detachable`` (``False`` by default); the reference
viewer's makes them ``True``.  ``fv.get_current_workspace()`` returns the
workspace of the current channel.

Tabs
----

The desktop also keeps a record of each tab it has added, by the tab's
name (also not case sensitive), and of each window or dialog it has made
for a plugin.  The record is a :class:`~ginga.misc.Bunch.Bunch` with, among
others, ``name``, ``widget`` (the widget added), ``wsname`` (the name of
the workspace holding it, or ``None`` for a window or dialog), ``group``,
and ``data`` (whatever was passed when it was added).

* ``ds.add_tab(wsname, widget, group, labelname, tabname=None, data=None)``
  adds ``widget`` to the workspace named ``wsname``, with the title
  ``labelname``; it is recorded under ``tabname`` (``labelname`` if
  ``None``).  It returns the record.
* ``ds.remove_tab(tabname)`` removes the tab named ``tabname`` from its
  workspace, or closes its window or dialog (see below).
* ``ds.raise_tab(tabname)`` brings the tab named ``tabname`` to the front
  of its workspace, and the tabs holding that workspace to the front of
  theirs.
* ``ds.rename_tab(tabname, new_tabname)`` renames a tab (its record and
  its title), wherever it is now; it raises :class:`ValueError` if
  ``new_tabname`` is the name of another tab.
* ``ds.highlight_tab(tabname, onoff)`` highlights the tab (in the
  workspace types that can).
* ``ds.get_tabnames(group=1)`` returns the names of the tabs of a group,
  or of all of them if ``group`` is ``None``.
* ``ds.add_widget_as_toplevel(title, widget, data=None, name=None)`` and
  ``ds.add_widget_as_dialog(title, widget, data=None)`` put ``widget`` in a
  new window or a new dialog, and record it as a tab.  The window remembers
  its size and position under its name.
  ``ds.remove_widget_from_toplevel(name)`` and
  ``ds.remove_widget_from_dialog(name)`` close such a window or dialog, as
  ``remove_tab()`` does.

In the reference viewer, the tab of a channel is named after the channel,
and the tab of a plugin after the plugin (its ``tabname``).

Groups
------

Each workspace, and each tab, belongs to a numbered *group*.  These are
two different things:

* The group of a **workspace** (its ``group`` option in the layout) tells
  where its tabs can be dragged: a tab can only be dragged to another
  workspace of the same group, and only if both workspaces are
  ``movable``.  It also chooses the workspaces that ``get_wsnames()``
  returns.  In the reference viewer, the workspaces of group 1 are those
  that hold channels: they are given the channel buttons in their
  toolbar, and the reference viewer's handlers for their callbacks.
* The group of a **tab** is given to ``add_tab()``, and chooses the tabs
  that ``get_tabnames()`` returns.  The reference viewer gives group 1 to
  the tabs of channels and workspaces, and group 2 to those of plugins,
  wherever they are.

In the standard layout, the workspace of the channels is in group 1, the
left, right, dialogs and toolbar workspaces in group 2, the two
workspaces within the left one in group 3, and the thin workspaces under
the channels (color bar, readout and operations) in group 99, so that
their tabs can't be dragged anywhere else.

Moving and detaching tabs
-------------------------

A tab of a ``tabs`` workspace that is ``movable`` can be dragged to
another ``movable`` workspace of the same group.  If the workspace is
``detachable``, it can also be dropped outside the application's windows
(where the toolkit can tell; see :mod:`ginga.gw.tab_dnd`): the desktop then
makes a new window, with a workspace of the same group, to hold it.  Such a
window closes when its last tab is moved out of it; when the user closes
it, its tabs go back to the workspace they came from (or another ``tabs``
workspace of the same group).  The desktop updates its record of each tab
that moves, and makes its ``page-move`` callback.

The workspace
=============

A :class:`~ginga.gw.Desktop.Workspace` is a widget (a ``VBox``) holding an
optional toolbar and a container widget, its ``nb`` attribute, which is a
``TabWidget``, an ``MDIWidget``, a ``StackWidget`` or a grid, depending on
its type (``ws.wstype``: ``'tabs'``, ``'mdi'``, ``'stack'`` or ``'grid'``).

* ``ws.name`` and ``ws.group`` are its name and group.
* ``ws.add_tab(child, title='')``, ``ws.remove_tab(child)`` and
  ``ws.rename_tab(child, title, new_title)`` add, remove and retitle a tab
  of the workspace.  Use the desktop's methods instead for the tabs that
  the desktop records (all those of the reference viewer), so that its
  records stay right.
* ``ws.num_pages()`` returns the number of its tabs.
* ``ws.configure_wstype(wstype)`` changes its type, moving its tabs to a
  new container widget (``ws.nb`` changes), and ``ws.cycle_wstype()``
  changes it to the next type.  The positions and sizes of MDI windows are
  remembered across the changes.
* ``ws.to_next()`` and ``ws.to_previous()`` bring the next or the previous
  tab to the front.
* ``ws.toolbar`` is its toolbar, or ``None`` if it was made without one
  (``use_toolbar``).  The toolbar has a *Workspace* menu, a selector of the
  workspace type and an *MDI* menu (to tile or cascade the MDI windows);
  the reference viewer adds buttons to it for the workspaces of channels.
* ``ws.get_configuration()`` returns its type, size, and the titles,
  positions and sizes of its tabs, as saved in the layout.

Callbacks of the workspace
==========================

A workspace passes on the callbacks of its container widget, so that they
don't change when its type does.  ``ws`` is the workspace making the
callback, and ``child`` the widget of the tab (the widget given to
``add_tab()``).  For registering, see :ref:`ch-dev-callbacks`.

``page-switch``: ``fn(ws, child)``
    ``child`` has been brought to the front of the workspace: e.g. the user
    has selected its tab, or its MDI window, or ``set_index()`` has been
    called on the container widget.  The reference viewer makes the channel
    of ``child``, if it holds one, the current channel.

``page-added``: ``fn(ws, child)``
    ``child`` has been added to the workspace (also when it has been moved
    to it from another workspace).

``page-removed``: ``fn(ws, child)``
    ``child`` has been removed from the workspace (also when it has been
    moved away from it).

``page-close``: ``fn(ws, child)``
    The user has asked to close ``child``: e.g. they have closed its MDI
    window.  The reference viewer deletes the channel held by ``child``,
    or stops the plugin.  (The tabs of a ``tabs`` workspace have no close
    buttons.)

``page-move``: ``fn(ws, src_ws, child)``
    ``child`` has been dragged to this workspace, from the workspace
    ``src_ws`` (``None`` if it came from a tab widget that is not in a
    workspace).

``page-detach``: ``fn(ws, child)``
    ``child`` has been dropped outside the application's windows.  The
    desktop registers for this to give it a new window (see above).

``ws-close``: ``fn(ws)``
    The user has chosen *Close* from the *Workspace* menu of the
    workspace's toolbar.  The reference viewer asks whether to delete the
    workspace, with its channels, and if so deletes it (and makes its
    ``delete-workspace`` callback).

The ``page-move`` and ``page-detach`` callbacks are only made by ``tabs``
workspaces, which can be ``movable`` or ``detachable``.

Callbacks of the desktop
========================

The desktop makes some callbacks for all its workspaces, giving the name
that it recorded for the tab and the ``data`` given when the tab was
added, rather than the widget.  ``ds`` is the desktop.

``page-switch``: ``fn(ds, name, data)``
    The tab ``name`` has been brought to the front of its workspace.

``page-close``: ``fn(ds, name, data)``
    The user has asked to close the tab ``name``.

``page-move``: ``fn(ds, name, data, src_wsname, dst_wsname)``
    The tab ``name`` has been moved from the workspace named ``src_wsname``
    (``None`` if it came from a tab widget that is not in a workspace) to
    the one named ``dst_wsname``: dragged there by the user, detached into
    a new window, or returned from a closed window of detached tabs.  The
    reference viewer uses it to keep track of the workspace of each
    channel.

``all-closed``: ``fn(ds)``
    The last of the desktop's windows (those of its layout, of the
    workspaces added in windows of their own, and of detached tabs, but not
    the windows and dialogs of plugins) has been closed, with
    ``ds.remove_toplevel()``.  This happens when the program quits, after
    the user has confirmed it: the ``shutdown_cb()`` of the generic shell
    (the shell's function for its ``shutdown`` callback; see
    :ref:`ch-dev-callbacks`) closes all the windows.
