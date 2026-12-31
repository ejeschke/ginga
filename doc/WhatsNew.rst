++++++++++
What's New
++++++++++

since 7.9.1 (unreleased)
========================
.. note:: There are breaking changes to the wrapped widgets, and to the
          low-level callbacks of the viewers, in this version, so the next
          release will be a major version upgrade.  Programs that use
          ``ginga.gw.Widgets`` or these callbacks should be checked for the
          changes below.

Breaking changes to the widgets
-------------------------------
- Callbacks are made for the user's changes, and no longer for those made by
  the program: 'selected' and 'sorted' of ``TreeView`` and ``TableView``;
  'expanded' and 'collapsed' of ``TreeView``; and those of ``ScrollBar``,
  ``RadioButton``, ``Dial`` and ``set_limits()``.  (Which ones did this
  depended on the toolkit.)
- ``TreeView`` and ``TableView`` no longer have the 'changed' callback: use
  'cell_edited'.
- ``GridBox.add_widget()`` no longer has the ``stretch`` parameter, which had
  no effect: use ``set_row_stretch()`` and ``set_column_stretch()``.
- ``set_scroll_pos()`` of ``TextArea`` and ``TextSource`` takes a number from
  0.0 to 1.0, instead of pixels or -1.
- gtk3 and gtk4: the parameters of ``Label.set_color()`` are in the order
  ``bg``, ``fg``; labels show their text on the left by default; and a
  ``Slider`` makes its callback when the user lets go of it, unless tracking
  is on.
- gtk3 and gtk4: ``get_expanded()`` and ``get_collapsed()`` of ``TreeView``
  return a list of paths, as they now also do with pg.
- gtk4: the 'activated' callback of a ``Dialog`` passes the value of the
  button, instead of its text.
- qt: ``TextArea.append_text()`` no longer starts a new line by itself; and
  ``TableView`` returns the values it was given, and not their text.
- pg: the callbacks of ``ColorDialog`` pass the color as a tuple, and a
  ``Dial`` is for ``float`` unless set otherwise.
- pg: ``get_selected_paths()`` of ``TreeView`` returns just the paths, as
  with the other toolkits.
- pg: pgwidgets-js and pgwidgets-python 0.6.0 or later are required.

Breaking changes to the viewer callbacks
----------------------------------------
- The low-level callbacks of the image and plot viewers now pass an event
  object (see ``ginga.events``), instead of separate arguments, in all of the
  backends: 'key-press', 'key-release', 'button-press', 'button-release',
  'motion', 'scroll', 'pinch', 'pan', 'swipe', 'map', 'focus', 'enter' and
  'leave'.  E.g. ``scroll_cb(viewer, direction, amount, data_x, data_y)`` is
  now ``scroll_cb(viewer, event)``, with ``event.direction`` etc., and
  ``focus_cb(viewer, has_focus)`` has ``event.focus``.  The high-level
  callbacks (e.g. 'cursor-down') haven't changed; most programs should use
  them: see :ref:`ch-dev-events`.  A canvas has both kinds: e.g. 'key-press'
  of a canvas also passes an event now.
- There is a new callback, 'resize', which passes the size of the viewer's
  widget; 'map' does, too.

Changes
-------
- ``Mosaic``: a new "Sub-pixel" option (off by default) places the tiles to
  a small fraction of a pixel, by interpolating them, instead of to the
  nearest whole pixel; pixels at the edges of tiles are shared according to
  how much of them each tile covers.  It is the ``subpixel`` setting of the
  plugin and of ``ginga.util.mosaic.ImageMosaicer``.
- ``Collage``: a new "Sub-pixel" option (off by default) interpolates the
  tiles, to place them to a small fraction of a pixel.  It is the
  ``subpixel`` setting of the plugin and of
  ``ginga.util.mosaic.CanvasMosaicer``.
- ``Mosaic``: with the 'warp' method, tiles are no longer misplaced by the
  number of pixels trimmed from their edges.
- Images drawn on a canvas at a fractional position (e.g. the tiles of a
  ``Collage``) no longer shift by up to a pixel when their left or bottom
  edge is outside of the window (OpenGL and Vulkan renderers were not
  affected).
- Images drawn on a canvas with ``flipy=True`` now show the right rows when
  the top or bottom is outside of the window (as above, OpenGL and Vulkan
  renderers were not affected).
- pg: viewers have the right cursor after a browser connects again; the
  press and release of a quick click are handled in order; and the
  ``Contents`` plugin starts without an error.
- Fixes to the wrapped widgets (``ginga.gw.Widgets``), which now work more
  alike in the different toolkits:

  * gtk4: ``Dialog`` passes the value of the button to the 'activated'
    callback, instead of its text, and is always a window, that can be
    moved and closed, even if it has a parent; it now makes the 'close'
    callback, and honors ``modal`` and ``autoclose``; ``Dial`` and
    ``ScrollBar`` can be used (making one raised an exception);
    ``Menu.add_widget()`` adds the item; ``TreeView.get_children()``
    honors ``status``; and the 'opened' and 'closed' callbacks of
    ``Expander`` are no longer the wrong way around.  Also,
    ``Application.get_screen_size()`` gives the real size.
    The separator of a ``Toolbar`` is a line, instead of a "|", also if
    the toolbar is vertical.
  * gtk3: ``Dialog.add_button()`` is implemented, and takes the value of
    the button, as in the other backends; and closing a ``Dialog`` makes
    the 'close' callback only once.
  * gtk3 and gtk4: ``ButtonBox`` is available from ``ginga.gw.Widgets``;
    ``HSeparator`` and ``VSeparator`` draw a line; ``get_expanded()`` and
    ``get_collapsed()`` of ``TreeView`` return a list of paths, as with
    qt; and setting the value of a ``Dial`` or ``RadioButton`` from the
    program no longer makes its callback.  The parameters of
    ``Label.set_color()`` are now in the same order as in the other
    backends (``bg``, ``fg``): check any calls that don't give them by
    keyword.  ``halign`` and ``set_halign()`` of a ``Label`` now place the
    text within the label; as this is 'left' by default, labels wider than
    their text now show it on the left, and not in the center.
  * gtk3 and gtk4: ``is_fullscreen()`` of a ``TopLevel`` is right after
    leaving fullscreen (gtk3) and in fullscreen (gtk4), so the "f" key of
    the reference viewer always toggles it.  Resizing a ``TopLevel`` takes
    precedence over the size its contents were given before, so the ``-g``
    option of the reference viewer can make the window smaller than the
    layout says.
  * The contents of a ``Frame``, ``Expander``, ``ScrollArea`` or ``TopLevel``
    can be replaced or removed, and widgets can be removed from a
    ``Splitter`` or ``Toolbar``.  Depending on the toolkit, some of these
    raised an exception, or left the old contents in place.
  * gtk3 and gtk4: ``GridBox`` keeps track of its widgets when a row is
    inserted or deleted (adding a widget afterward could remove another
    one), and counts its rows and columns correctly as it grows.  With qt,
    the number of rows is now correct after deleting one.
  * ``insert_widget()`` of ``HBox`` and ``VBox`` works with gtk4 (it raised
    an exception, leaving the widget at the end), and with all toolkits
    ``get_children()`` has the widget in its place.
  * gtk3 and gtk4: ``resize()`` can make a window smaller, and
    ``get_size()`` of a window is the size that ``resize()`` sets.  For
    other widgets, ``resize()`` gives the size to start with; use
    ``set_min_size()`` for a lasting limit.
  * gtk3 and gtk4: the window of the reference viewer can be made much
    smaller, especially in height.  A ``PlotWidget`` has a preferred
    size, but no longer a minimum of 500x500 pixels, and neither do the
    sizes in a saved layout limit it.
  * gtk3 and gtk4: ``Splitter.set_sizes()`` scales the sizes to fill the
    splitter, as with the other toolkits, also if they are set before the
    window is open, and the panes keep their proportions exactly when the
    window is resized.
  * gtk3 and gtk4: a font family that has an equivalent in the system is
    no longer shown in the default font (e.g. "Courier", if the system has
    "Courier New").
  * gtk3: a ``TreeView`` no longer selects its first row when the window
    opens.
  * ``MDIWidget`` has the same background color with gtk3, gtk4 and qt (with
    gtk3 it couldn't be told from the subwindows).
  * gtk3 and gtk4: redrawing an image viewer before its window has a size
    no longer logs an error ("No cairo surface defined").
  * pg: ``get_children()`` is right for widgets set with ``set_widget()`` or
    ``insert_widget()``, and for a ``GridBox`` after deleting a row or
    replacing a widget; a ``Slider`` or ``Dial`` starts at its minimum, as
    with the other toolkits; and ``Dial.set_limits()`` works.
  * pg: a ``TopLevel`` can be maximized or fill the web page, so the "f",
    "F" and "m" keys of the reference viewer work.
  * pg: an ``Expander`` makes the 'opened' and 'closed' callbacks, and with
    ``notoggle`` it starts closed, and can be opened.  ``Image`` takes the
    ``style`` and ``menu`` parameters, and makes the 'activated' callback.
    ``ColorDialog`` takes ``initial_color``, its ``get_color()`` takes
    ``format``, and its callbacks pass the color as a tuple.
    ``get_expanded()`` and ``get_collapsed()`` of ``TreeView`` return a list
    of paths.
  * qt: a ``ScrollBar`` can get to 1.0, instead of 0.99.
  * gtk3, gtk4 and qt: ``ScrollBar.set_value()`` no longer makes the
    callback; only the user's changes do, as with the other widgets.
  * gtk4 and qt: a ``Label`` makes the 'released' callback; with gtk4 a
    normal label also makes 'activated', and a right click on a clickable
    label opens its menu once, instead of twice.
  * gtk4 and qt: the menu of ``Toolbar.add_menu()`` closes if it is opened
    by pressing the mouse button (any ``mtype`` but 'tool') and the button
    is released off the menu and its label.  With pg, 'menu' works like
    'mbar', so an item can be chosen with one drag.
  * gtk3 and gtk4: a ``Slider`` for ``int`` gives ``int`` values, and shows
    no decimals; one for ``float`` can be moved in steps smaller than 0.1.
  * gtk3: ``TreeView.select_path()`` and ``select_paths()`` can select an
    item within a collapsed one, by expanding it.
  * gtk3 and gtk4: the 'expanded' and 'collapsed' callbacks of ``TreeView``
    are only made for the user's changes, and no longer for those made by
    the program (e.g. by ``expand_all()`` or ``set_tree()``).
  * ``TreeView`` and ``TableView`` no longer have a 'changed' callback,
    which was different in each toolkit; use 'cell_edited', which is made
    for each cell that the user changes, with the path, the column and the
    old and new values.  qt: it is also made for a column of type 'check'.
  * gtk4: pasting text that ends with a newline into a ``TableView`` no
    longer clears a cell in the row below, and Windows line endings are
    handled; its 'activated' callback passes the row, path and column, as
    with the other toolkits; and ``set_column_editable()`` and
    ``set_editable()`` also work after the table (or tree) is shown.
    Moving through the cells of a ``TreeView`` with the keyboard no longer
    raises an exception.
  * ``TreeView`` and ``TableView``: the 'selected' callback is only made for
    the user's changes, and no longer if the program deselects something
    (e.g. with ``set_tree()``, ``update_tree()`` or ``delete_row()``); the
    same goes for 'sorted', which gtk4 also made with the wrong column if
    the table shows row numbers.  'cell_edited' is no longer made if the
    value is still the same.
  * qt: ``TableView.select_paths()`` selects all of the rows, and not just
    the last one, and ``delete_row()`` doesn't select another row.
  * All containers make the 'widget-added' and 'widget-removed' callbacks,
    also for ``set_widget()`` (which didn't make 'widget-added' with gtk3,
    gtk4 and qt) and for ``remove_all()`` (with pg).
  * pg: ``Dialog`` has ``move()``, ``TextArea`` has ``set_scroll_pos()``, all
    widgets have ``get_font()``, and a ``Dial`` is for ``float`` unless set
    otherwise.  A ``Dialog`` can also be lowered, maximized, made fullscreen
    and iconified, and a ``Dial`` can be turned with the keyboard and honors
    ``wrap``.
  * pg: ``MDIWidget.add_widget()`` returns an object to move, resize, raise,
    lower, maximize, iconify, retitle or close the subwindow, as with the
    other toolkits.
  * ``set_scroll_pos()`` of ``TextArea`` and ``TextSource`` takes a number
    from 0.0 (the start) to 1.0 (the end) with every toolkit, and raises a
    ``ValueError`` for others.  It took pixels, or -1 for the end, with
    gtk3, gtk4 and qt.
  * pg: ``FileDialog`` has the 'close' callback, and
    ``TreeView.get_children()`` returns all of the items by default, like
    the others.  gtk4: ``ColorDialog`` and ``FileDialog`` have 'close'.
  * ``set_limits()`` of ``SpinBox``, ``Slider`` and ``Dial`` keeps the
    value if it is within the new limits, or else takes the nearest limit,
    without making the callback.  With gtk3 and gtk4 it went to the
    minimum, and made the callback.  With qt, the steps of a ``Dial`` were
    much too large if the minimum was not 0.
  * gtk3 and gtk4: after setting a ``SpinBox`` or ``Slider`` to a value over
    its limit, the user's next change is no longer ignored.
  * gtk3 and gtk4: a ``SpinBox`` for ``float`` shows two decimals, unless
    set otherwise; it showed, and rounded to, integers.
  * gtk3, gtk4 and qt: ``RadioButton.set_state()`` no longer makes the
    callback of the button in the group that was selected before.
  * gtk3: the first item added to a ``ComboBox`` is selected, as in the
    other toolkits; deleting the selected item selects the one that takes
    its place; and ``get_text()`` returns an empty string if there are no
    items, instead of raising an exception.
  * gtk3: widgets added to a ``GridBox``, or set as the contents of a
    ``TopLevel``, that is already shown now appear.
  * gtk3 and gtk4: a ``ProgressBar`` shows the percentage.
  * gtk3: a menu added to a ``Toolbar`` with ``mtype='mbar'`` stays open
    after a click, instead of only while the button is pressed.
  * gtk4: a program that deleted a window with a ``TabWidget`` in it no
    longer crashes as it exits.
  * qt: ``TextArea.append_text()`` adds exactly the text that it is given, as
    with the other toolkits; it used to always start a new line.  Check
    that calls that should add a line end the text with a newline.
  * qt: ``TextArea.set_limit()`` limits the number of lines, a font set with
    ``TextArea.set_font()`` is kept after ``clear()``, and a ``Slider`` can be
    used for ``float`` values.
  * qt, gtk3 and gtk4: ``set_length()`` of ``TextEntrySet`` sets the
    visible length, and with qt that of ``TextEntry``, too.
  * gtk3 and gtk4: a ``Slider`` makes its callback when the user lets go of
    it, as with the other toolkits, unless ``track=True`` is given or set
    with ``set_tracking()``.
  * gtk3 and gtk4: ``set_expanding()`` works, and there is a
    ``FixedLayout``.
  * gtk3: a ``Dialog`` has the methods of a window, such as ``set_title()``
    and ``raise_()``.
  * gtk4: ``Application.process_events()`` handles the waiting events,
    instead of doing nothing, and starting an application no longer prints
    a warning about its ID.
  * pg: a ``TopLevel`` has ``close()``, ``iconify()`` and ``uniconify()``, and
    a ``Dialog`` has ``close()``.  ``TextEntry`` and ``TextEntrySet`` have
    ``set_editable()``, and ``Dialog`` has ``raise_()``.
  * qt and gtk3: after the program opens or closes an ``Expander``, the user
    can toggle it with one click, instead of two.  gtk3: its title stays on
    the left when it is opened.  qt: ``Expander.expand()`` works before the
    contents are set, or the window is shown.  gtk4: ``notoggle`` is
    honored.
  * gtk3: ``TableView.set_column_editable()`` also takes the key of the
    column.
  * gtk4: the tooltips of menu items are shown.
  * gtk4: the up and down keys recall earlier lines in a ``TextEntry``.
  * Added ``ScrollArea.scroll_to_pct()`` to all backends.  Like similar
    methods it takes a fraction from 0.0 to 1.0.
  * gtk4: an ``Image`` keeps its own size, instead of getting smaller or
    larger with the space there is, so it can be in a ``ScrollArea``.
  * gtk3 and gtk4: if a ``Toolbar`` is too small for its contents, a
    button appears at each end that scrolls to more of them; so does the
    mouse wheel.  (With gtk4 the contents used to limit the size of the
    window, and with gtk3 there was a menu, but without the items.)
  * gtk3: all the panes of a ``Splitter`` get smaller or larger with it,
    not just the last one.  gtk3 and gtk4: panes start with a share of
    the space according to the sizes their contents prefer.
  * gtk3 and gtk4: new windows in an ``MDIWidget`` are staggered, so that
    they don't hide each other, and ``get_child_position()`` is correct.
    gtk4: they no longer move by a pixel when raised.
  * gtk3 and gtk4: the minimize and maximize buttons of the windows in an
    ``MDIWidget`` restore a window that is minimized or maximized, as with
    qt.  A minimized window shows just its title bar, and a maximized one
    follows the size of the area.  ``unmaximize()``, ``uniconify()`` and
    ``is_maximized()`` work for these windows.  Resizing a minimized or
    maximized window makes it a normal one again.  When a minimized window
    is restored or closed, the others close the gap.
  * qt: the same if a window in an ``MDIWidget`` is resized by the program,
    and ``iconify()`` minimizes such a window, instead of hiding it.
  * gtk3 and gtk4: a mouse press anywhere in a window in an ``MDIWidget``
    raises it, and the cursor shows where a window can be resized.  gtk4:
    the buttons in the title bar no longer need a second press, and
    resizing with the mouse works properly.
  * gtk3 and gtk4: a ``Button`` can have an icon; ``is_maximized()`` of a
    ``TopLevel`` works, and so does maximizing the reference viewer.  gtk3:
    ``clear()`` of an editable ``ComboBox`` and ``set_border_width()`` of
    simple widgets no longer raise an exception.
  * qt: ``TextSource.find()`` and ``FixedLayout.remove()`` no longer raise
    an exception; and ``TableView`` returns the values it was given (e.g.
    numbers), and not their text, except for cells that the user has
    edited; it also no longer makes 'cell_edited' callbacks for changes of
    a cell's appearance, and columns can be inserted or deleted.
- ``Log``: the first message after opening the plugin starts on a new line,
  and is no longer added to the last of the earlier ones.
- gtk3 and gtk4: a ``Dial`` can be turned with the keyboard, when it has the
  focus (arrow, page up, page down, home and end keys), and honors
  ``wrap``: turning it further from one limit goes to the other one.
- gtk3, gtk4 and pg: a ``Dial`` looks more like that of qt, and with ``wrap``
  it goes all the way around.  With gtk it uses all of its space.  Dragging
  it goes by the steps of ``set_limits()``, and letting go of it makes the
  'value-changed' callback only if that hasn't been made for the value (when
  tracking).
- The new option ``dial_value_pos`` of ``Dial`` says where the value is
  drawn: 'none', 'top', 'knob' (the default) or 'bottom'.  The new option
  ``marks`` labels values around the dial; with ``marks_only`` it only goes
  to those.  The text gets larger with the dial, and its font can be set with
  ``set_font()``.  See also ``set_dial_value_pos()`` and ``set_marks()``.
- qt: a ``Dial`` gives exactly the value that was set (it could be a little
  less), and can go by steps smaller than 1/10000 of its range.
- qt and gtk4: a ``Frame`` is drawn as with gtk3 and pg, with the title in
  the top line.  The new option ``title_pos`` and ``set_title_pos()`` say
  where in that line, from 0.0 (at the left) to 1.0 (at the right).
  ``set_text(None)`` removes the title, and ``set_font()`` also applies to a
  title that is set later.
- ``GridBox``: added ``set_row_stretch()`` and ``set_column_stretch()``, to
  say how the rows and columns share the extra space.  (With gtk3 and gtk4,
  those that stretch get equal shares.)  The ``stretch`` parameter of
  ``add_widget()``, which had no effect, is removed: calls that pass it now
  raise a ``TypeError``.
- Image viewers: ``zoom_fit()`` (also when done by the ``autozoom``
  setting) before the size of the window is known is repeated when it is.
  An image loaded before the browser connects to a pg program is no longer
  too small to be seen.  ``scale_to()`` also works before the size is
  known, and then takes precedence.
- qt: the 'scene' render type of the image viewer is deprecated: it logs a
  warning and gives a 'widget' type viewer, which is as fast and shows the
  image exactly.
- Modes: a pan gesture that is used like scrolling (e.g. to change the color
  map) goes down as well as up if it isn't exactly vertical; and the keys of
  the camera mode do nothing, instead of logging an error, if the renderer
  has no camera.
- Vulkan renderer: translucent fills, images and text no longer make the
  window itself translucent there.  With Wayland, this could give wrong
  colors and flickering.
- OpenCV renderer: the alpha of lines, fills and text is now honored, and
  text can be rotated.  Text is drawn with Pillow, so it no longer needs the
  FreeType module of OpenCV, which many of its packages lack; with OpenCV 5
  nothing was drawn if there was text on the canvas.
- There is a new chapter in the developer's manual on the wrapped widgets
  (``ginga.gw.Widgets``) and ``build_info()``: see :ref:`ch-dev-widgets`.

ver 7.9.1 (2026.12.28)
======================
- Image viewers have a new setting, ``zoom_fit_on_resize`` (off by
  default): the view is zoomed to fit whenever the window is resized, but
  not when scrollbars set to 'auto' appear or disappear, so the user can
  still zoom.  See "Zooming" in :ref:`ch-image-viewer-operations`.
- Fixed an error (``'DropEvent' object has no attribute 'handled'``) when
  something is dropped on a viewer, introduced in v7.9.0.
- The "Auto scroll" option of the ``Thumbs`` plugin now scrolls to the
  thumbnail of the current image of the active channel, whenever that
  changes (e.g. when stepping through the images of the channel, or
  changing channels), if it isn't already visible.  It used to scroll only
  when a new thumbnail was added, whether or not its image was shown.
- ``Thumbs``: an image shown in a channel that is not the active one no
  longer takes the highlight from the current image of the active channel;
  and with ``highlight_tracks_keyboard_focus`` set to False, thumbnails
  that were scrolled into view later could be missing their highlight.
- pg backend: ``BrowserFileDialog`` now honors its ``mode`` and ``accept``
  options (e.g. to offer only files with certain extensions); they were
  ignored.
- ``FileDialog`` with several file filters (see ``add_ext_filter()``): the
  qt and gtk3 backends now work like the gtk4 one, starting with the files
  that match any of the filters, and letting the user choose a single
  filter or all files.  Before, qt started with the first filter only, and
  gtk3 had no choice of filters.  The filters of the gtk backends now
  ignore case, as those of the other backends do.

ver 7.9.0 (2026.12.24)
======================
- The settings files (``.cfg``) can be divided into sections, with TOML
  style headings (e.g. ``[ginga_image]``).  The settings of a channel
  (``channel_<NAME>.cfg``) are now in sections: ``[channel]`` for those
  of the channel itself (e.g. ``numImages``), and ``[ginga_image]``,
  ``[ginga_plot]`` and ``[ginga_table]`` for those of each of its
  viewers.  Older files, without sections, are still read, and are saved
  with the sections; Ginga versions before this one can't read the new
  files.  For plugins, ``Channel.channel_settings`` is the ``[channel]``
  section, and a viewer's settings are its own section; a setting not
  found in a section is looked for in the other sections, so that older
  code keeps working.  See "Channel Config Files" in the manual.
- Saving a settings file that was read (e.g. with the "Save" button of
  ``Preferences``) now keeps its comments and the order of its settings,
  and the text of each value that hasn't changed; the settings were
  written sorted, without the comments.
- The help for the ``Contents`` and ``Thumbs`` plugins now explains how
  their images are sorted, and that the "Sort Order" setting of a channel
  doesn't change it (it sets the order in which the channel steps through
  its images) (#295).
- The reference viewer adds the user's own color maps, from files in the
  ``colormaps`` folder of its configuration directory (usually
  ``$HOME/.ginga/colormaps``), when it starts (#320).  A YAML file
  (``.yml`` or ``.yaml``) can hold several color maps, each given as a
  list of colors (interpolated, at given positions, or as bands) or as
  control points for red, green and blue; SAOImageDS9 ``.sao`` and
  ``.lut`` files can be used as they are.  See "Adding your own color
  maps" in the manual.  Programs that use Ginga can do the same with the
  new ``ginga.cmap.load_cmaps()`` and ``load_cmaps_dir()``.
- A viewer set to a color map that doesn't exist (e.g. from saved
  preferences, after the color map's file was removed) now uses ``gray``,
  with a warning; it was left without a color map.
- ``TabWidget`` and ``MDIWidget`` have a new ``closable`` option, in all
  the backends (Qt, Gtk3, Gtk4 and pg): with it, each tab (or MDI
  window) has a close button, which makes the ``page-close`` callback;
  the application decides whether to remove the page.  It defaults to
  ``False`` for ``TabWidget`` (whose tabs had no close buttons) and to
  ``True`` for ``MDIWidget`` (whose windows had them).  The workspaces of
  the reference viewer don't set it yet.
- Fixed closing an MDI window of the pg backend closing it at once,
  before the ``page-close`` callback could decide: e.g. cancelling the
  "Really delete channel?" dialog left the channel without its window.
  This needs the pgwidgets-js and pgwidgets-python releases after 0.5.1.
- Fixed the ``Toolbar`` plugin, and the ``Info`` plugin (which is based
  on it), failing on each added channel when it was configured not to
  start (e.g. ``Info`` in the ``twofer`` and ``ds9ish`` example layouts):
  it now ignores the channels until it is started, and then shows the
  panel of the current channel.
- Fixed quitting with the ``confirm_shutdown`` setting turned off still
  showing the "Do you really want to quit?" dialog.
- The desktop's ``all-closed`` callback is now made, when the last of its
  windows has been closed as the program quits (after the user has
  confirmed it); it was never made.  The generic shell no longer registers
  ``quit()`` for it: a program that does should not, as it is made while
  quitting.
- ``Desktop.remove_tab()`` (and ``highlight_tab()``) failed for the window
  or dialog of a plugin (made by ``add_widget_as_toplevel()`` or
  ``add_widget_as_dialog()``); ``remove_tab()`` now closes it.  There is a
  new ``remove_widget_from_dialog()``.
- A layout entry of the type ``mdi`` (and ``tabs``, ``stack`` or
  ``grid``) gave an obscure error; it is not a type of entry: a workspace
  is a ``ws`` entry, whose ``wstype`` gives its type.  The error now says
  so.
- Fixed ``GenericShell.add_workspace()`` (for programs built on the
  generic shell) adding the toolkit's widget of the workspace, rather than
  the workspace, as a tab; it now also takes ``movable`` and
  ``detachable``.
- The developer manual has a new chapter, "Callbacks", describing each
  callback of the reference viewer (e.g. ``add-channel``,
  ``channel-change``, ``add-image``, ``field-info``), of the image viewer
  (e.g. ``image-set``, ``redraw``, ``limits-set``) and of the plot viewer
  (e.g. ``range-set``), with its arguments, and how to register for them.
  The listings of the ``MyLocalPlugin`` and ``MyGlobalPlugin`` examples in
  the chapter on writing plugins are now taken from the files distributed
  with Ginga: they had drifted from them (``MyGlobalPlugin`` registered for
  an ``active-image`` callback, which is never made).
- The developer manual has a new chapter, "The Desktop and Workspaces", on
  the ``Desktop`` and ``Workspace`` classes of the reference viewer (how a
  plugin finds and changes the workspaces and their tabs, the groups of
  workspaces and tabs, moving and detaching tabs) and their callbacks.
  "Customizing the Layout" in the user's manual now describes all the types
  of entries of the layout table (``top``, ``dialog``, ``scrollable`` and
  ``widget`` were missing) and the parameters of workspaces (e.g.
  ``group``, ``use_toolbar``, ``movable``, ``detachable``).
- Fixed the example layouts (``ginga/examples/layouts``) starting Ginga
  without its menus: the menu bar has been a plugin, shown in a workspace
  named "menubar", since Ginga 5.1, but they still had the container of
  the old menu bar.
- A channel of the reference viewer can be renamed, with the new
  *Channel/Rename Channel* menu item or ``rename_channel(chname,
  new_chname)``: it keeps its images, settings and open plugins, and its
  saved preferences file is renamed too.  Plugins are told by the new
  ``rename-channel`` callback ``(viewer, channel, old_chname)``, and the
  plugins distributed with Ginga keep track of channels by their objects
  where they can.  ``ParentPlugin.plugin_dct`` (of ``Pan`` and ``Header``)
  is now keyed by the channel rather than its name.  Containers have a new
  ``set_tab_title()`` method, the Desktop ``rename_tab()``, ``Preferences``
  ``rename_category()`` and ``Bunch`` a ``pop()`` method (#756).  In the
  web (pg) widget set, the titles shown on tabs and MDI windows change
  with pgwidgets-js and pgwidgets-python releases after 0.5.1 (with
  earlier ones they keep their old titles).
- Fixed the ``Operations`` plugin in the web (pg) widget set starting a
  local plugin in the wrong channel: after another channel was chosen
  (with its tab, MDI title bar, the workspace's buttons or a click in its
  viewer), the channel control showed it, but an operation was started
  in the channel shown before.  The pg ``ComboBox.show_text()`` now keeps
  the text and index the combo box gives, as ``set_text()`` does.
- Fixed the reference viewer crashing in GTK 4, e.g. when a local plugin
  was started in another channel after having been closed: when the
  garbage collector freed a ``TabWidget`` (in the GUI of the closed
  plugin), Gtk called its signal handlers on the half-freed widget.  Its
  handlers are now held by weak references.
- A viewer logs a warning when the renderer asked for (the ``renderer``
  setting, e.g. ``ginga -r vulkan``) can't be used, with the reason and the
  renderer used instead: it fell back to another renderer, saying why only
  in debug messages.  The viewers of all toolkits choose their renderer
  with the new ``ImageViewBase.choose_renderer_from()``.
- The ``ColorMapPicker`` plugin has a "Restore" button, which sets the
  color map of the channel back to the one it had when the plugin was
  started (as a global plugin, the one each channel had before the plugin
  first changed it) (#599).
- Canvas objects can be placed in the new ``'sky'`` coordinates
  (``coord='sky'``), in a fixed astropy frame (``sky_frame``; ICRS by
  default), and are drawn where their points are whatever the frame of the
  WCS of the image is.  Their points can be given as astropy sky
  coordinates: the ``P`` classes of the objects with a center or a pair of
  points (e.g. ``CircleP``, ``LineP``, ``AnnulusP``) and the objects
  defined by a series of points (e.g. ``Polygon``, ``Path``) take a
  ``SkyCoord`` (or a frame with coordinates) in any frame for each point,
  whose frame (with its equinox, etc.) the object takes, and the latter an
  array ``SkyCoord`` for all of them.  Any object takes pairs of astropy
  angles (e.g. ``Angle``, ``Longitude`` and ``Latitude``, or
  ``150.01 * u.deg``) for its points, in ``'sky'`` coordinates or in
  ``'wcs'`` coordinates (in the frame of the image), and astropy angles for
  its sizes and rotation.  Astropy values are only looked for in objects in
  ``'sky'`` or ``'wcs'`` coordinates, so that making other objects from
  numbers takes no checks of them.  The image objects (``ImageP`` and
  ``NormImageP``) place their corner in these coordinates too, with their
  size in data pixels (they are not reprojected).  Objects have a new
  ``get_skycoords()`` method.  See "Sky Coordinates" in the canvas chapter of the developer's
  manual.
- Regions in sky coordinates read by the ``Drawing`` plugin (or
  ``ginga.util.ap_region``) are in ``'sky'`` coordinates in the frame of
  the region, and are placed correctly on an image whose WCS is in another
  frame: they were in ``'wcs'`` coordinates, as if the region were in the
  frame of the WCS of the image, and a region in Galactic coordinates
  could not be read.  Objects in ``'sky'`` coordinates are written in the
  frame asked for.
- A crosshair (``Crosshair``) in coordinates other than ``data`` (e.g.
  ``wcs``) reads out the coordinates or value of its point: its
  coordinates were taken to be data coordinates.  Its lines go through its
  point along the axes of its coordinates (e.g. the RA and Dec there)
  across the window: they were drawn between the lowest and highest of its
  coordinates in the window, which, when these wrap around (e.g. RA
  through 0 in a rotated image), could both be inside the window, leaving
  a short line.  The rings of an annulus (``Annulus``, ``Annulus2R``) take
  its frame when its coordinates are converted.
- The coordinate mappers have a new ``SkyMapper`` (``'sky'`` in the
  viewer's mappers, in ICRS), and transforms a ``SkyDataTransform``
  (``'sky_to_data'``).  The astropy WCS wrapper has new methods
  ``skycoord_to_datapt()``, ``datapt_to_skycoord()``,
  ``lonlat_to_datapt()`` and ``datapt_to_lonlat()``, and
  ``ginga.util.wcsmod.common`` new functions ``get_sky_frame()``,
  ``is_sky_coord()``, ``skycoord_to_lonlat()`` and
  ``lonlat_to_skycoord()``.
- An object drawn interactively in ``wcs`` coordinates (e.g. with the
  ``Drawing`` plugin) has the size of the drag, as in ``data``
  coordinates: its radii were taken from the differences of RA and Dec,
  so that it was wider in RA than the drag by 1/cos(dec) (twice as wide at
  dec 60), while they are drawn as angles on the sky (issue #291).
  Converting an object between ``data`` and ``wcs`` coordinates keeps its
  size for the same reason.  The coordinate mappers have a new
  ``calc_offset()`` method, and ``ginga.util.wcs`` a new
  ``calc_offset_radec()`` (the inverse of ``add_offset_radec()``).
- The developer manual has a new chapter, "Event Handling", on the
  low-level (widget), high-level (bindings) and canvas callbacks for the
  user's input, and why the high-level and canvas callbacks should be used
  whenever possible.  The ``ColorMapPicker`` and ``Histogram`` plugins now
  use the high-level callbacks of their viewers (``scroll-none``;
  ``btn-down-plot2d``, ``panset2d-down`` and ``zoom2d-scroll``) rather
  than the low-level ``scroll`` and ``button-press`` ones; they work as
  before.
- A high-level event that a callback accepts (``event.accept()``) is no
  longer passed on to the canvases below, nor to the viewer: only
  returning True stopped it there (accepting it stopped only the modeless
  binding).  The bindings also report an accepted event to the viewer
  widget as handled.  ``event.accept()`` is the way to handle an event;
  returning True still works.
- ``WCSAxes`` draws its grid in the WCS coordinate system chosen for the
  channel and labels it in the WCS display format chosen for it (the "WCS
  Coords" and "WCS Display" preferences), as the cursor readout does, and
  redraws it when they change (issue #504).  The ``WCSAxes`` canvas object
  has new ``system`` and ``format`` parameters, which default to these
  settings of the viewer.  It drew no grid at all on an image whose WCS is
  not ICRS (e.g. galactic).  The plugin has "WCS Coords" and "WCS Display"
  controls (and ``wcs_coords`` and ``wcs_display`` settings in
  ``plugin_WCSAxes.cfg``) to draw the grid in another system or format
  than the channel's; "Channel", the default, follows the channel's.
- ``WCSAxes`` shows "NO WCS" in the middle of the viewer for an image with
  no WCS, and "BAD WCS" if the WCS fails to convert the coordinates, instead
  of no grid (issue #505).
- The ``WCSAxes`` canvas object keeps a grid for each viewer that it is
  drawn in, so that the viewer of ``Pan`` (which shows the channel's canvas)
  no longer makes the grid of the channel's viewer again at each redraw,
  and ``Pan`` gives its viewer the WCS settings of the channel.  The
  plugin's controls for the number of lines, the label offset and showing
  the labels take effect at once; they did not until the view changed.
- ``dec_deg_to_str()`` shows the fraction of the seconds of arc; it always
  showed zeros (e.g. in the ``Preferences`` pan position).
- The ``WCSAxes`` grid is drawn at round values (e.g. every 10 seconds of
  RA or every 2 arcminutes), about as many lines as set, with labels no
  more precise than their spacing needs.  Its range is found along the
  edges of the view rather than at its corners, so a view across RA 0h
  gets a grid across 0h (it got lines spread over the whole sky), and a
  view of a pole gets lines of RA meeting at the pole and circles of
  declination about it.  A line that leaves the view and comes back isn't
  joined across the gap, and a label is placed along its line rather than
  along the line between its ends.
- The cursor readout labels the coordinates of every non-equatorial system
  that the WCS converts to (e.g. ``barycentricmeanecliptic``,
  ``supergalactic``) with their own names (e.g. lambda and beta, l and b)
  and gives their longitude in degrees; it labeled them alpha and delta,
  with the longitude in hours, unless the system was named ``galactic`` or
  ``ecliptic``.
- The ``qt5`` extra excludes PyQt5 5.15.12, which crashes (or fails to
  find its platform plugins) when any Qt application starts.
- ``Catalogs`` reports that the image has no WCS when a search area is
  drawn on an image without one (issue #374).  It reported a misleading
  error (e.g. "DEC (513.000000) is not between -90 and 90") or, for a
  circle on a small image, took the pixel positions for coordinates.
- A channel can limit the memory used by the images it holds in memory,
  with the new ``memoryLimitMB`` setting ("Memory Limit (MB)" in the
  ``Preferences`` plugin, in ``general.cfg`` or a channel's
  configuration file, or the ``--memlimit`` command-line option; 0, the
  default, means no limit): the oldest images
  are dropped when they use more, as for ``numImages``, but never the
  newest one.  Only memory that Ginga holds is counted, not data read
  directly from a FITS file (memory-mapped), which is not dropped for
  this.  Data objects have ``get_memory_use()`` and
  ``get_memory_buffers()``, and ``ginga.util.memuse`` measures arrays,
  which could also serve a future limit for all channels together.
- Added a "Command-line Reference" chapter to the User's Manual, which
  describes the options of the reference viewer, the settings of
  ``general.cfg`` that they override and the files and URLs that can be
  given; ``ginga --help`` now says that arguments that are not options are
  files to load.
- Command-line options of the reference viewer are no longer overridden by
  ``general.cfg``: the file was loaded again when the main window was
  created, so an option whose setting was also in the file (e.g. ``-c``,
  ``-g``, ``-r``, ``--modules``, ``--plugins``, ``--nosplash``) had no
  effect.  Conversely, ``--norestore``, ``--sep`` and ``--nosplash`` no
  longer reset their settings in ``general.cfg`` when they are not given.
- ``--nosplash`` suppresses the startup banner; it used to show it.
  ``--bufsize`` sets the number of images kept in memory per channel
  (``numImages``), and ``--logsize`` and ``--logbackups`` set the size and
  number of the log files; these options had no effect.
- An unknown toolkit name given with ``-t`` (or ``widgetSet``) is reported
  as an error, rather than ignored.
- ``PixTable`` sets the columns of its table of pixel values only when
  their number changes, rather than on every move of the cursor, and
  updates each table in one batch.  In the web (pg) widget set, setting
  the columns resets their widths, so the columns spread out across the
  table and shrank back with each update.
- Fixed two errors in the web (pg) widget set: ``Crosshair`` failed to
  start ("'GingaScrolledViewerWidget' object has no attribute
  'extdata'"), as its viewer widget lacked the ginga widget interface,
  and saving the layout at exit failed, as ``TopLevel`` had no
  ``get_pos()``.  Widgets now have ``get_pos()``, as in Qt.
- Fixed ``PixTable`` in GTK 4 and the web (pg) widget set, whose table
  of pixel values failed with "row must be a dict or a sequence, got
  ndarray": their ``TableView`` takes a row as any sequence of values, a
  numpy array included, as Qt's does.  Fixed ``ChangeHistory``, which
  failed to start except in Qt.
- The GTK 4 widget set no longer uses the widgets that GTK 4.10
  deprecated.  ``FileDialog`` and ``ColorDialog`` are GTK's own dialogs
  (``Gtk.FileDialog`` and ``Gtk.ColorDialog``), which may be the desktop's
  native ones, rather than ginga dialogs holding a ``Gtk.FileChooser`` or
  ``Gtk.ColorChooser`` widget; they no longer need a ginga
  ``Application``, which the GTK 4 ``example2`` didn't have, so it failed
  to start.  ``ColorDialog`` no longer calls 'pick'.  ``ComboBox`` is a
  ``Gtk.DropDown`` or, if editable, an entry with a button that pops up
  the list; like the Qt one, it shows the first item as soon as there is
  one.  ``GtkHelp.ComboBox`` and ``GtkHelp.combo_box_new_text()`` are
  deprecated: use ``ComboBox`` or a ``Gtk.DropDown``.
- In GTK, ``set_font()`` sets the font with CSS, since GTK 3 deprecates
  ``Gtk.Widget.modify_font()`` and GTK 4 doesn't have it, so in GTK 4 it
  now works for a label, a text entry, a text area and the title of a
  frame or an expander (it did nothing).  The GTK 4 status bar is a label,
  since ``Gtk.Statusbar`` is deprecated.
- The older file dialog helpers are deprecated in favor of the widgets'
  ``FileDialog`` (``set_mode()`` 'file', 'files', 'save' or 'directory'),
  which works with every widget set: ``FileSelection`` and
  ``DirectorySelection`` (in ``QtHelp`` and ``GtkHelp``, and so
  ``ginga.gw.GwHelp``) and ``SaveDialog`` (in the qt, gtk3 and gtk4
  ``Widgets``).  They still work, with a ``DeprecationWarning``.  The
  plugins that used them use ``FileDialog`` instead, so their file
  dialogs now also work with the web (pg) widget set and GTK 4: saving in
  ``Cuts``, ``MultiDim``, ``PlotTable`` and ``Info`` (plots), loading
  files in ``TVMark`` and ``TVMask``, and choosing the output folder in
  ``SaveImage``.  (Typing a wildcard as the file name in ``TVMark`` and
  ``TVMask`` to load several files no longer works: select them in the
  dialog instead.)
- The web (pg) widget set's ``FileDialog`` takes a ``mode`` argument, and
  needs pgwidgets-python 0.5.1 or later, whose file browser chooses the
  folder being shown in "directory" mode and labels its OK button by the
  mode.
- ``ScreenShot`` has a "Browse" button to choose the folder to save the
  snap in (issue #446).
- A ``FileDialog`` in "directory" mode works in GTK 4 (it used a GTK 3
  action that GTK 4 doesn't have) and, in the GTK and web (pg) widget
  sets, chooses the folder being shown if none is selected in it, as in
  Qt.
- The GTK 3 and GTK 4 widget sets no longer use calls that PyGObject
  deprecates: they use ``GLib.timeout_add()`` and ``GLib.source_remove()``
  rather than the ``GObject`` aliases, and in GTK 3, a dialog is made
  without the "flags" argument, a check or toggle button with its label
  as a keyword, a cursor from a pixbuf with ``Gdk.Cursor.new_from_pixbuf()``,
  and the scrolled viewer's table with ``n_rows`` and ``n_columns``.
- The "Move", "Draw" and "Edit" buttons of ``LineProfile`` are in a row
  below the plot, as in the other plugins (e.g. ``Cuts`` and ``Pick``),
  rather than spread out in the "Mark controls" (issue #509).
- The ``Ruler`` canvas object has two new parameters: ``system``, for the
  coordinate system of the coordinates of its ends (e.g. "icrs",
  "galactic"; the default, None, is the image's own, as before), and
  ``legs``, to run the legs of its triangle (the plumb lines) along the
  pixel axes ("pixel", as before) or along longitude and latitude ("wcs"),
  e.g. to measure the offsets in RA and Dec.  The ends of a ruler on a
  galactic (or ecliptic) image are shown in degrees rather than as RA and
  Dec.  The ``Ruler`` plugin follows the channel's "WCS Coords" preference
  and has a new "Legs" control, and a ruler drawn in ``Drawing`` starts
  with the channel's coordinate system.
- Fixed an error in the ``Ruler`` plugin when an image is loaded before a
  ruler has been drawn.
- A WCS compass (the ``Compass`` canvas object) has a new parameter,
  ``system``, for the coordinate system whose directions its arms show
  (e.g. "icrs", "galactic"); the default, None, is the image's own, as
  before.  The arms are labeled N and E, b and l (galactic), or beta and
  lambda (ecliptic), by the coordinate system, so a galactic image's
  compass is no longer labeled N and E.  The compass in ``Pan`` follows
  the channel's "WCS Coords" preference, and a compass drawn in
  ``Drawing`` starts with it (issue #38).
- Fixed the cursor readout ignoring the "WCS Coords" and "WCS Display"
  preferences of the channel (since v6.0.0, which reads them from the
  general settings instead): e.g. choosing "galactic" shows galactic
  coordinates again.
- The widgets' ``ComboBox`` has a new method, ``set_dropdown_limit()``,
  to show at most a number of items at a time in its drop-down list, which
  scrolls to show the rest.  It works in the Qt widget set (most Qt styles
  otherwise show all the items, as tall as the screen) and in GTK 4; in
  GTK 3, which sizes the list itself, and in the web (pg) widget set,
  whose list already scrolls, it does nothing.
- The Qt widget set turns off Qt's harmless warnings about Wayland text
  input focus ("QWaylandTextInputv3::disableSurface ... but 0x0 is
  focused"), a Qt bug; set QT_LOGGING_RULES to
  "qt.qpa.wayland.textinput=true" to see them again.
- Pick measures encircled and ensquared energy (EE) on the image around
  the object rather than on the pick cutout, so an object near the edge of
  the pick area no longer gives "Error making EE plot".  This works with a
  Collage too; EE is not measured if its box goes off the image or onto a
  gap between images.  EE is also only calculated for the objects
  selected, not for every candidate peak.
- An image that can't be loaded again (one made in memory, e.g. a mosaic,
  a composite from Compose or an image received by the RC plugin) is
  removed from its channel, and so from Thumbs and Contents, when it is
  dropped from the channel's memory to make room for other images (see the
  "Num Images" preference); a warning is shown.  Formerly it stayed listed,
  and selecting it gave an error.  If it is being shown in the channel, it
  is still shown until another image is shown.  ``Datasrc`` takes an
  optional ``eject_cb`` to be told about the items it drops.
- The Mosaic plugin stops and forgets its mosaic when it is removed from
  its channel (only that one), so the next files dropped start a new
  mosaic.
- An image removed from a channel can be added to it again (it wasn't
  listed again), and the Pipeline preview adds its output image again if
  it has been removed.
- An error converting the position under the cursor with the WCS of an
  image ("BAD WCS") is no longer logged, with a traceback, for every
  movement of the cursor.  ``AstroImage.info_xy()`` records it in the result
  (``wcs_error``) and logs it only at the debug level, and the WCS wrappers
  log their conversion errors at the debug level too (they raise them
  anyway).  To log them, with their traceback, set ``show_wcs_errors =
  True`` in "plugin_Cursor.cfg"; each different error is logged once.
  A pixel with no position on the sky (e.g. off the edge of the projection)
  is shown with blank WCS coordinates, rather than as an error.
- ``wcs.degToHms()`` and ``wcs.degToDms()`` raise a ``WCSError`` for an
  angle that isn't finite or a latitude beyond 90 degrees, instead of using
  ``assert``, and ``degToHms()`` wraps an RA outside of 0 to 360 degrees.
- The WCSMatch plugin can lock the views of the channels together by pixel
  position (a new "Match By" control chooses "WCS" or "Pixel"), so images
  with no WCS, or whose WCS don't line up, can be compared pixel for pixel.
  WCSMatch also starts matching when an image is loaded into a reference
  channel that was empty when it was chosen.
- Tables loaded from a FITS file inherit its primary header if the
  ``inherit_primary_header`` setting is True, like images (``AstroTable``
  didn't recognize the primary header that was saved for it).
- The Header plugin shows the header of a table, too (it showed nothing,
  or the header of the last image shown in the channel).
- An image or table loaded with the MultiDim plugin gets the primary header
  of its file, according to the ``save_primary_header`` and
  ``inherit_primary_header`` settings, like one loaded by opening the file.
- Editing a text canvas object: the box drawn around it and its scale and
  rotate control points now fit the text as drawn (they were a small box
  of fixed size at its anchor), and clicking next to its anchor, off the
  text, no longer grabs it to move it.  Canvas objects get a
  ``get_edit_llur()`` method giving their bounds in a viewer for editing
  (by default those of ``get_llur()``).
- 3D canvas objects: with a 3D renderer (OpenGL or Vulkan, in camera
  mode), lines (and their arrowheads), rectangles, squares, right
  triangles, boxes, square boxes, triangles, circles, ellipses, points and
  Bezier curves given points with a Z coordinate (x, y, z) are now drawn at
  that depth, as polygons and paths already were.  Text, rulers,
  crosshairs, compasses and annuli given such points no longer fail to
  draw: they are drawn in the plane Z=0.  2D renderers ignore Z coordinates.
- The ``Square`` canvas object now takes the coordinates of its corners
  as ``Square(x1, y1, x2, y2, ...)``, as ``Rectangle`` does, and a new
  ``SquareP`` takes them as two ``(x, y)`` tuples, as ``RectangleP`` does.
  The old form, ``Square(pt1, pt2)``, still works but is deprecated: it
  issues a ``DeprecationWarning``.
- The ``optimize`` parameter of the color bar canvas objects (``ColorBar``
  and ``DrawableColorBar``), which has no effect, is deprecated:
  passing it issues a ``DeprecationWarning``.
- Text canvas objects are filled with their ``color`` unless they have a
  ``fillcolor``, including when ``color`` is changed after they are
  created: formerly the text kept its first color (e.g. the label in the
  Pick plugin did not change color).  Renderers that can't draw text with
  an outline of another color, or only an outline, draw it solid: in the
  fill color or, if it is not filled, in that of the outline.  Text
  imported from Astropy regions is filled by default.
- A ``color`` of ``None`` is drawn as black for all parts of a canvas
  object.  Formerly only lines were; text, arrowheads and fills were
  black, white or missing, depending on the renderer.
- Fixed an error drawing a ruler with ``color2=None``: its plumb lines are
  drawn in its ``color``.
- The ``cm_name`` parameter of the ``DrawableColorBar`` canvas object,
  which had no effect, now chooses the color map shown.  By default
  (``None``) the bar shows the color map of the viewer, as before.
- Fixed the Drawing plugin failing to open if the Astropy ``regions``
  package is installed, and exporting regions from it.
- Fixed hiding the labels of the WCSAxes grid, which had no effect, and
  made its ``alpha`` apply to them.  Also fixed a placeholder label that
  could show on a plot axis without a title after swapping the axes.
- Fixed several problems with images made from dask and zarr arrays:

  - zarr: RGB images were displayed blank, and reading their pixels and
    making thumbnails of them failed; so did copying an image or changing
    its data type
  - dask: images were displayed blank with an interpolation method other
    than basic or nearest, images containing infinite values could fail to
    display, and auto cut levels and other operations that read the data
    through the viewer failed
  - the minimum and maximum are calculated once, when the data is set,
    reading the data only once (for dask they were recalculated from all
    of the data at each use)

- Without OpenCV, images that are not 8-bit (e.g. most FITS images) were
  displayed blank if an interpolation method other than basic or nearest
  was chosen.  They are now displayed with basic interpolation, and a
  warning is logged.
- Images can be made from any type of array that supports the Python array
  API standard (e.g. JAX arrays), and from others (e.g. PyTorch tensors) if
  the ``array-api-compat`` package is installed.  The ``dtype`` of an image
  is always a numpy data type.
- The two astropy WCS wrappers are combined: ``astropy`` (the default) now
  also supports GWCS and other WCS objects that follow Astropy APE 14, and
  ``astropy_ape14`` is deprecated and is just another name for it.
- Fixed converting the coordinates of some images to another system with
  the ``astropy`` WCS wrapper: those of images with an equinox that is not
  the usual one of their system (e.g. FK5 J1975, or only an ``EPOCH`` of
  1950) were not precessed, so were wrong by up to a degree or so; and
  those in ecliptic coordinates, or with latitude as the first axis, gave
  an error.  Converting to ``fk5`` now always gives J2000 coordinates (and
  ``fk4``, B1950).
- Fixed loading ASDF files, which didn't work with asdf 3.0 or later.  Also
  fixed using a WCS that contains arrays (e.g. tables of distortions), and
  added support for the layout of files from the Roman Space Telescope.
  The packages needed can be installed with the new ``asdf`` optional
  dependency (``pip install ginga[asdf]``).
- The rotation and scale of an image are now measured using its WCS,
  instead of being calculated from some of the keywords in its header:

  - the Pick plugin (star size), the WCSMatch, Mosaic and Collage plugins
    now work with images whose WCS is not made from a header (e.g. GWCS)
  - fixed wrong results for images with a ``CROTA2`` keyword, pixels that
    are not square, a ``LONPOLE`` other than 180, units other than degrees,
    or some of the ``CD`` or ``CDELT`` keywords left out
  - ``get_xy_rotation_and_scale()`` and ``get_rotation_and_scale()`` in
    ``ginga.util.wcs`` take an image (preferred) or a header, and optionally
    the point at which to measure.  The scales are the sizes of a pixel along
    the X and Y axes of the image, and an error is raised if there is no
    usable WCS.  New functions ``get_orientation()`` and
    ``get_relative_matrix()`` give more detail, and the WCS wrappers have
    methods for these.
  - ``simple_wcs()`` makes the correct WCS for a rotated image whose pixels
    are not square

- Mosaics: if the reference image is skewed by more than the ``skew_limit``
  setting (in either direction; formerly only one), the 'simple' method now
  logs a warning that estimates how far tiles may be misplaced, instead of
  refusing to make the mosaic.  The 'warp' method allows for skew.
- The Mosaic plugin loads the first image and makes the mosaic image in a
  background thread, so the GUI no longer freezes for several seconds when
  files are dropped to start a mosaic with a large field of view.  Starting
  the plugin no longer replaces the image shown in the channel with an empty
  mosaic: the mosaic is made when the first files are dropped, oriented like
  the image shown then.  Files dropped while others are still being loaded
  or mosaiced are added to the same mosaic.
- Fixed the WCSMatch plugin rotating images in the wrong direction, so that
  they were not aligned if the image in the reference channel and the others
  had different orientations.  It also allows for flipped axes.


ver 7.8.0 (2026.12.08)
======================
- The minimum version of numpy is now 2.1 (it was 1.26).
- Fixed the position of a tap or a mouse wheel event in the Bokeh viewer
  (it was flipped vertically).
- New ``bokeh`` and ``ipywidgets`` optional dependencies, for the viewers
  in Bokeh plots and Jupyter notebooks (``pip install ginga[bokeh]``,
  ``pip install ginga[ipywidgets]``).
- The ``web`` optional dependency, for the ``pg`` web backend, is renamed
  ``pg`` (``pip install ginga[pg]``).
- The timers of the Jupyter notebook viewer run on the kernel's asyncio
  event loop (they used tornado's), without a periodic polling task.
- ``ginga.util.evloop.get_ioloop()`` (tornado's IOLoop) is pending
  deprecation: ginga no longer uses it.  Use ``get_event_loop()`` (the
  asyncio event loop) instead.
- The scrollbars of a viewer behave as usual: when all of the image is
  visible (e.g. zoomed to fit, or smaller than the window), their thumbs
  fill them and can't move, and at either end of their travel an edge of
  the image is at the edge of the window (the thumbs were at most 90% of
  the scrollbars, and moved the pan position from one edge of the image
  to the other).  ``calc_pan_pct()`` also gives the positions of the
  thumbs, and ``pan_by_scroll_pct()`` pans to them.
- Fixed the ``starlink`` WCS wrapper, which now gives the same results
  as the ``astropy`` one: the world coordinates of points (and those it
  converts to points) are in the coordinate system of the header (it gave
  ICRS ones, but took ones in the system of the header, so that e.g.
  catalog markers and the WCS axes were wrong for a galactic or an FK4
  image), with the spectral axis (in SI units), ``spectral_coord()``
  works, and ``datapt_to_system()`` gives a SkyCoord.  It reads the FITS
  cards of the header as astropy writes them.  The ``astropy_ape14``
  wrapper's ``pixtoradec()`` now works for a galactic image.
- Removed the WCS wrappers for the ``kapteyn`` and ``astLib`` packages:
  Kapteyn has not had a release on PyPI since 2016 (nor one for a Python
  newer than 3.10), and astLib's WCS now uses astropy's.  The WCS packages
  are ``astropy`` (the default; also ``astropy_ape14``) and ``starlink``.
- RGB image files with a World Coordinate System in their AVM (Astronomy
  Visualization Metadata), e.g. many images of observatories' press
  releases, are loaded as an AstroImage with that WCS (with the data in
  the FITS order: the first row at the bottom), if the optional ``pyavm``
  package is installed (now part of the ``recommended`` extras).  The
  astropy WCS wrappers leave header items that can't be FITS cards out of
  the WCS.
- The RGB loaders read the metadata (EXIF tags) of images with Pillow;
  ``exifread`` is no longer used (nor among the ``recommended`` extras).
  The OpenCv loader now gives the same header keywords as the Pillow
  loader (e.g. ``Orientation``, not exifread's ``Image Orientation``).
- Deprecated the unused color management helpers of ``ginga.util.rgb_cms``
  (``to_image``, ``from_image``, ``convert_profile_pil``,
  ``convert_profile_pil_transform``, ``convert_profile_numpy``,
  ``convert_profile_numpy_transform`` and ``get_transform_key``); use
  ``convert_profile_fromto()`` (or ``get_transform()`` and
  ``apply_transform()``).  ``ColorManager.can_profile()`` is now false
  unless a working profile is set, so images are not inspected for
  conversion when none is.
- The Vulkan renderer converts what it draws to the output ICC color
  profile (``icc_output_profile``), as the other renderers do: in its
  fragment shader, for matrix/TRC profiles (and otherwise, e.g. with soft
  proofing, the frame it reads back).
- The colors of the background and of the graphics (shapes, text) are
  taken to be sRGB, and are converted to the output ICC color profile by
  all renderers (they were not converted, or the background was taken to
  be in the working profile).
- ICC color profile conversion of images of more than 8 bits per channel
  (e.g. 16-bit RGB images, as loaded by the OpenCv loader), at their
  depth: they are converted to the working profile when loaded, the
  Pipeline plugin's "icc-profile" stage converts them at 16 bits, and its
  "output" stage saves them as 16-bit PNG files, with the color profile
  of their data.  The conversion is done with the optional
  ``python-lcms2`` package (LittleCMS) if it is installed (now part of
  the ``recommended`` extras), and otherwise, for matrix/TRC RGB profiles
  (practically all working space and display profiles, and all the
  bundled ones), with a numpy implementation (``ginga.util.icc_shaper``).
  Pillow converts only 8-bit images, which are still converted with it.
  The "icc-profile" stage keeps the out of gamut colors of floating
  point data (values below 0.0 or above 1.0), so that a later conversion
  to a wider gamut restores them.
- The Pillow loader hands 16-bit RGB images (PNG, TIFF, PPM), which
  Pillow reads as 8-bit, to the OpenCv loader, if OpenCv is installed;
  the reference viewer then doesn't ask which loader to use for them.
- Fixed the Pipeline plugin's preview of data of more than 8 bits per
  channel (16-bit data was drawn almost white, and floating point data
  black).
- Fixed stages of the Pipeline plugin: "white-balance" made 8-bit data
  black (it overflowed), failed on floating point, RGBA and gray data,
  picked the pixel next to the one clicked half of the time, and picked
  one on the other side of the image (or failed) for a point outside it;
  "sharpen" failed on 32-bit floating point data; and "channel-mixer"
  turned data of any type into 64-bit floating point (which the output
  stage saved white).
- Color profile fixes for the Pipeline plugin and RGB image loading:

  * When an image is converted to the working profile on loading, its
    header now holds the working profile, rather than the embedded
    profile, which no longer describes the data.
  * The "output" stage saves an RGB image with the color profile of its
    data: that of the input image (e.g. the working profile), unless an
    "icc-profile" stage converted it.  Before, an image was saved without
    a profile unless an "icc-profile" stage was used, and the profile was
    read only from ``~/.ginga/profiles`` (so saving failed with other
    profiles, e.g. the built-in sRGB).
  * The "icc-profile" and "output" stages reduce 16-bit data to 8 bits
    (for the conversion, and for PNG and JPEG files) by scaling it; it
    was truncated, which wrapped the values around.
  * The "output" stage no longer fails for an image that was not loaded
    from a file.
  * The "icc-profile" stage has a new input profile, ``image`` (now the
    default): the profile the data is in, i.e. that of the image (as
    loaded: the working profile, if it was converted to it), or sRGB if it
    has none, unless an "icc-profile" stage before it converted it.  It
    assumed the working profile, which was wrong for an image that was
    not converted when it was loaded, e.g. without a working profile, or
    with more than 8 bits per channel.
  * The OpenCv RGB loader gets the ICC profile embedded in an image (and
    its EXIF color space) with Pillow, also
    for 16-bit images; it ignored it, so the image was taken to be sRGB.
    A 16-bit image is still not converted when it is loaded, but its
    header gives its profile.
  * A profile embedded in an image that is the same as one of the profile
    files (e.g. the working profile) goes by that profile's name.
- Ginga now comes with ICC color profiles: ``sRGB``, ``AdobeCompat``
  (compatible with Adobe RGB (1998), and also available as
  ``AdobeRGB``), ``DisplayP3``, ``Rec2020`` and ``ProPhoto``, from the
  public domain "Compact ICC Profiles" collection.  Profiles in
  ``~/.ginga/profiles`` of the same name take precedence.  Color
  management is still off unless a working profile is set
  (``icc_working_profile`` in ``general.cfg``).
- ICC color profile fixes: a profile embedded in an image is no longer
  written to a temporary file that was left behind, nor added to the
  profiles offered in the Preferences plugin; the EXIF ``ColorSpace`` tag
  of an Adobe RGB image is found (it was never read by the Pillow loader);
  images are converted to the working profile even if there is no
  ``sRGB.icc`` profile file (Pillow's built-in sRGB profile is used);
  soft proofing and black point compensation work again with Pillow 10 and
  later; ``rgb_cms.get_transform()`` raises the error it used to return
  without ICC support, and ``rgb_cms.set_rendering_intent()`` accepts an
  intent's number, as documented, as well as its name.
- Faster ICC color profile conversions.  With an output profile set, the
  standard renderers now convert only the part of the image shown in the
  window, after the rotation (the ``iccprofile`` stage now comes after
  ``rotate`` in the pipeline, at ``whence`` 2.7), and large images are
  converted on several threads: redrawing a full HD window takes about a
  quarter of the time it did.  Loading an image converts it to the working
  profile about five times faster.
- RGB image files are loaded with the right channel order.  The Pillow
  loader took the order from Pillow's image mode, so palette (e.g. many
  GIF and PNG files), bilevel, gray with alpha, CMYK and YCbCr images
  were drawn wrongly or not at all.  Gray images (also 16-bit, 32-bit
  integer and floating point ones) now load as ``'M'``, or ``'MA'`` with
  alpha, and other kinds are converted to RGB(A); a CMYK image with an
  embedded color profile is converted with that profile.  Both ways of
  loading a file (``RGBImage.load_file()`` and the loader's
  ``load_idx()``) give the same order, and so do the frames of an
  animated image.
- The OpenCv RGB loader read images at half size (the ``cv2.imread()``
  flags it combined asked for a reduced image), and it now records the
  order of gray images too.
- The standard renderers draw gray images with alpha (``'MA'``), and
  floating point and boolean images drawn as ``image`` canvas objects.
- Changing the background color of a viewer with a standard renderer
  now takes effect without a resize of the window.
- Faster rendering with the standard (CPU) renderers: color mapping an
  image is now a single lookup in a table that combines the color
  distribution, contrast/brightness, intensity map and color map, and an
  opaque image is copied into the output rather than blended.  A redraw
  of a full HD window takes about a third of the time it did.  The
  results are unchanged.  ``RGBMapper.get_rgb_array()`` uses the table
  for 2D integer input (other than with the ``histeq`` distribution); the
  "Cuts" render stage now passes the indexes on as ``uint32`` instead of
  ``uint64``.
- The standard (CPU) renderers now apply the ``alpha`` of ``image`` and
  ``normimage`` canvas objects, as the GPU renderers do; it was ignored.
- The standard renderers draw images whose alpha channel comes first
  (e.g. ARGB), which weren't drawn at all, and scale 16-bit images (and
  images colored by an ``RGBMapper`` with ``bpp=16``) to the 8-bit output
  instead of letting their values wrap around.
- Fixed the mouse wheel panning instead of zooming under Qt with Wayland
  (seen with PyQt6 6.12).  Qt's Wayland plugin labels wheel events as
  coming from a touchpad and gives them pixel deltas, so they were taken
  for a touchpad pan.  Wheel and touchpad are now told apart by the scroll
  phase, which only a touchpad scroll has.
- Pinch to zoom on a touchpad now works in the Qt viewer under Wayland
  (and X11 with XInput 2.4), where Qt delivers the pinch as native
  gesture events rather than as a ``QPinchGesture``.
- In zoom mode, zooming by a pan gesture (e.g. a two-finger scroll on a
  touchpad) now changes the scale in proportion to the distance moved,
  instead of by a whole zoom level per event, which was far too fast.
  The new ``pan_zoom_acceleration`` setting (default 1.0) controls the
  speed.  A diagonal swipe no longer always zooms in.
- The GTK3 and GTK4 viewers support touchpad gestures like the Qt viewer:
  a two-finger scroll pans (and zooms in zoom mode), and a pinch zooms
  (and rotates, if ``rotate`` is in ``pinch_actions``).  The mouse wheel
  still zooms.  GTK3 now requests smooth scroll events, to tell the
  touchpad from the wheel.
- The pg (web browser) viewer: a two-finger touchpad scroll pans (and
  zooms in zoom mode) instead of zooming at every event, and a touchpad
  pinch zooms the viewer instead of the page (Chrome, Edge, Safari;
  Firefox on Linux doesn't pass a pinch on to the page, but no longer
  zooms it either).  Mouse wheel zoom steps are now the same in every
  browser.  Browsers don't report the scrolling device, so touchpad
  scrolls are recognized by their deltas; set ``scroll_touchpad_pan`` to
  False to treat all scrolling as from a mouse wheel.  Needs pgwidgets
  with the ``pinch`` canvas callback.

ver 7.7.0 (2026.12.01)
======================
- Tabs can be dragged between ``TabWidget``\ s and detached into new
  windows in the Qt, GTK and pg backends.  New ``TabWidget`` parameters:
  ``movable`` (tabs move between tab widgets of the same ``group``) and
  ``detachable`` (a tab dropped outside of the application gets a window
  of its own), alongside ``reorderable``.  Callbacks: ``page-move`` and
  ``page-detach``.  A tab is detached only if something handles
  ``page-detach``; ``make_detached_window()`` gives tab widgets used
  outside of a ``Desktop`` an easy handler.  A drop anywhere else cancels
  the drag.  GTK under Wayland can't detach tabs; in a browser (pg), a tab
  is detached by dropping it on the page background.
- The reference viewer's ``Desktop`` handles moved and detached tabs: the
  plugin panels and the channel tabs can be dragged between workspaces
  of the same kind, or out into a window of their own; closing that
  window returns its tabs.  ``add_workspace()`` workspaces take part too.
- ``Desktop.create_toplevel_ws()`` no longer fails when adding its
  workspace to the new window.
- The pg ``TopLevel`` has ``move()``, like the other backends.
- The standalone pg-capable examples serve their page and report its URL
  under pg.  Fixed the ``shared_canvas`` and ``plot_time_series`` examples,
  which failed to start under any toolkit.
- Importing the canvas types no longer binds ``ginga.gw.Widgets`` before
  a toolkit has been chosen (``ParamSet`` imported it at module level),
  which left ``ginga.gw.Widgets`` without any widgets.
- The GTK3 ``Application`` no longer uses the deprecated ``Gdk.Screen``
  monitor calls to find the screen size; it uses the primary monitor.
- The PIL renderer draws lines, paths, circles and polygons with a
  fractional ``linewidth`` (as plots use) instead of failing; PIL takes
  whole pixels, so the width is rounded.  This fixes plots under pg.
- The pg viewer has a refresh timer, so video plays under pg.
- The ``-t`` help of the ``examples/gw`` examples lists ``pg``.
- ``Splitter.set_minimum_size(child, min_px)`` sets the smallest size of
  the pane holding ``child`` on every backend (pg had it already); with 0
  the pane can be dragged closed, whatever size its contents ask for.
- The ``docs`` extra requires ``astropy-sphinx-theme>=3``: the
  ``sphinx-astropy`` configuration fails with older versions of the
  theme, which ``sphinx-astropy`` does not rule out.
- ``IQCalc.find_bright_peaks()`` works with SciPy 2.0, which no longer
  accepts numpy masked arrays.  A masked array is now handed to SciPy as a
  plain array with its masked pixels filled with ``-inf`` and then kept out
  of the result.  As a side effect, a bright masked pixel can no longer
  hide a real peak within ``radius`` of it (#1156).
- ``AutoCuts`` and the ``sharpen`` pipeline stage import ``median_filter``
  from ``scipy.ndimage`` rather than the deprecated
  ``scipy.ndimage.filters`` module, which is due to be removed.  Once it
  is gone, the ``median`` autocuts method would silently disappear and the
  ``sharpen`` stage would fail to load.
- Removed the conda CI job: GitHub-hosted Ubuntu runners no longer ship
  Miniconda, and the tox-based Linux jobs already run the same tests.
- Fixed mouse wheel scrolling under Qt with Wayland (e.g. Ubuntu 26.04).
  Qt's Wayland plugin labels mouse wheel events as coming from a
  touchpad (QTBUG-112432), so the wheel was handled as a touchpad pan
  with zero pixel deltas and did nothing.  A scroll event without pixel
  deltas is now always treated as a mouse wheel.
- ``TextSource`` has ``batch_update()`` (and ``begin_batch()``/
  ``end_batch()``): tag changes made inside the batch are pushed to the
  widget in one pass when it ends, instead of one reformat per tag.
  Coloring a 3,000-line file with ~2,000 tags dropped from ~3s to well
  under 0.1s under Qt.  The pg backend accepts the calls but does nothing
  with them.
- ``TextSource`` line lookups (``set_line``, line numbers of refs) use a
  cached index of line starts instead of rescanning the text, and
  reformatting large ranges of tags is much faster.
- Undo and redo work in the Qt ``TextSource``.  Ctrl+Z/Ctrl+Y (and the
  platform's other Undo/Redo keys) and the Undo/Redo items of the context
  menu were inert, because Qt's own undo is disabled in favour of the
  widget's model-level undo; they now drive the model's undo/redo.
  Typing is undone a word at a time, and runs of Backspace or Delete as
  one step, rather than one keystroke at a time.  ``break_undo_group()``
  forces the next edit to start a new undo step.
- Fixed typed edits in the Qt ``TextSource`` being recorded at the wrong
  offset next to a run of equal characters (e.g. typing a space before
  a space), which shifted refs, tags and undo steps by a character.
- Copying or cutting from the Qt ``TextSource`` puts plain text only on
  the clipboard, so tag colors no longer carry over when pasting into
  rich-text applications.

ver 7.6.0 (2026.10.27)
======================
- Canvas images drawn with ``scale_x``/``scale_y`` other than 1 are placed
  correctly when zoomed in.  The CPU render pipeline cuts out only the
  visible part of an image, but clipped it as if the image were unscaled,
  so once a scaled image overflowed the window it was drawn shifted (or not
  at all) and appeared to jump while zooming.  The Vulkan and OpenGL
  renderers were not affected.
- Plots are drawn at full size on HiDPI displays.  On a Retina screen (or
  any display where the backend reports a device pixel ratio above one)
  matplotlib scales the figure's dpi by that ratio, but
  ``PlotViewBase.set_window_size()`` divided the window size, in logical
  pixels, by the scaled dpi -- so the figure came out at ``1/ratio`` of the
  size of the widget holding it, and compounded on every resize.
  ``get_window_size()`` had the matching error, reporting physical rather
  than logical pixels, which oversized the plot fonts.  Reported against
  PypeIt, which carried a workaround for it.
- ``Thumbs`` "Auto scroll" follows a newly arrived thumb only.  It used to
  re-apply the scroll whenever anything asked for a thumb list update, so
  pausing or releasing the mouse mid-scroll snapped the pane back to the
  end, as did resizing the pane or removing a thumb.  The scroll is now a
  one-shot request made when a thumb is added and consumed by the next
  update.
- ``AstroTable.get_thumbnail()`` and ``Plotable.get_thumbnail()`` raise a
  ``PendingDeprecationWarning``.  Neither has ever produced a thumbnail:
  both return an identity matrix, which draws as a diagonal line.  They
  will be removed in a future version; a viewer's
  ``get_thumbnail_array()`` is what produces a thumbnail of a table or a
  plot.  ``BaseImage.get_thumbnail()`` is unaffected.
- **Plot and table viewers draw their own thumbnails.**  Neither is
  something the ``Thumbs`` thumbnail generator can render, so both were
  handled by screenshotting the viewer's widget.  That only ever worked on
  Qt: the gtk3 capture needs the widget mapped and on screen, the gtk4 one
  could not work at all (it tried to instantiate the abstract
  ``Gsk.Renderer``), and the web and tk backends have no capture at all.
  It also only worked while the object happened to be the one the viewer
  was showing, so any later regeneration left a placeholder that was then
  marked as not worth retrying.  New ``ViewerBase.get_thumbnail_array()``
  lets a viewer render its own data instead -- ``PlotViewBase`` renders its
  matplotlib figure, and ``TableViewBase`` draws a miniature of the table
  showing its first rows and columns and its full shape.  Both work on
  every backend, with no widget, realized or otherwise.  ``Thumbs`` now
  asks the viewer rather than testing its type, so a new viewer class gets
  thumbnails without changing the plugin.
- ``PlotViewBase.get_rgb_array()`` renders the figure rather than capturing
  the plot widget, and ``TableViewGw.get_rgb_array()`` draws the table
  rather than capturing the table widget.  The table viewer no longer
  returns the FITS placeholder icon, a 4-channel RGBA array that callers
  were treating as RGB.
- ``ginga.gtk4w.GtkHelp.get_rgb_array()`` works.  It now renders through
  ``Gtk.WidgetPaintable`` and the native surface's own renderer, and reads
  the texture back in a way that does not depend on the GTK version's
  pixel-format defaults.
- **``Thumbs`` renders thumbnails one at a time, off the GUI thread.**  The
  thumb generator is a single stateful viewer -- set an image on it, then
  read the rendered pixels back -- and it was driven both by the GUI thread
  (as images arrived in a channel) and by the autoload worker, with nothing
  serializing them.  Interleaving those two steps publishes one thumb's
  pixels under another thumb's name, with nothing raised to say so, and a
  render that threw took the whole thumb with it: generation used to run
  *before* the thumb was registered, so the image never appeared in the
  pane at all even though ``Contents`` listed it.  Rendering is now queued
  and performed by a single drain (a pool task when there are threads, a
  coroutine that yields to the event loop when there are not, as under
  Pyodide), the thumb is registered before its image is asked for, and a
  failed render leaves a placeholder that the autoload pass retries.  New
  setting ``gen_yield_interval`` tunes the yield rate in the single-threaded
  case.  ``add_visible_thumbs()`` also no longer re-enters itself through
  the ``update_pending()`` call at its end.
- ``ImageViewBase`` gained ``snapshot_attributes()`` / ``apply_attributes()``
  and the ``get_attribute_keys()`` they share with ``copy_attributes()``.
  The snapshot holds setting values only, so a caller that must read a live
  viewer's appearance on the GUI thread can apply it to another viewer
  later, or elsewhere.  ``copy_attributes()`` is unchanged.
- **A TreeView or TableView column can opt out of the header-click sort**
  with ``sortable: False`` in its column descriptor, on every backend.  A
  plain header click sorts, which is easy to do by accident and invisible
  when every value in the column is equal -- the sort is stable, so no row
  moves -- until a later edit to that column reshuffles its row.  The flag
  only narrows (it cannot make a column sortable on a widget built with
  ``sortable=False``) and it gates the user's gesture only, leaving
  ``sort_by_column()`` / ``sort_on_column()`` available for any column;
  ``treehelper.column_is_sortable()`` is the shared rule.  Columns without
  the flag are unaffected.  Along the way: the qt ``TableView`` no longer
  reports a ``sorted`` callback for header clicks on a table built with
  ``sortable=False``, where nothing was ever sorted, and a header click
  that is not answered by a sort selects the column, as it already did on
  a table with sorting off.
- The deprecated QTreeWidget-based ``TableView`` (``_TableViewQTree``) is
  removed from ``ginga.qtw.Widgets``.  It was superseded by the
  QTableWidget-based ``TableView`` in ``ginga.qtw._tableview``, which is
  what the module exports, and was referenced from nowhere.
- **A plot viewer no longer draws into a figure that has no area.**  A
  widget reports a size of zero until it has been laid out -- a web canvas
  always does -- and a figure sized from that has nothing to draw in.
  matplotlib does not refuse: its layout engine warns that "axes sizes
  collapsed to zero", and the degenerate transforms left behind make the
  tick locator fail on a NaN ("cannot convert float NaN to integer"), once
  per redraw for as long as the widget stays that size.  ``PlotViewBase``
  now ignores a resize to a degenerate size, keeping the figure's previous
  one, and skips the redraw (and the tick-reading font-size pass) until
  there is room; the resize that gives the figure a real size redraws it.
- **astropy's log messages now appear in the Log plugin** instead of going
  to stderr.  astropy installs a ``StreamHandler`` on stderr of its own and
  never propagates to the viewer's logger, so its messages bypassed the
  viewer's log entirely on the desktop -- and, running in-situ under
  Pyodide, were painted onto the page behind the viewer, since there stderr
  is rendered into the document.  The reference viewer now hands that logger
  its own handlers, through the new
  ``ReferenceViewer.redirect_logger(name)``, which also replaces the
  hand-rolled ``py.warnings`` redirect that did the same thing for Python
  warnings.  Messages reach whatever the viewer's logging was asked for --
  the Log plugin, plus any ``--log`` file or ``--stderr``.
- Running in-situ under Pyodide, Python warnings stay captured into the
  ``py.warnings`` logger for the life of the application, so they reach the
  Log plugin too.  ``run()`` had always handed warnings back to a plain
  stderr writer once the GUI was up, which is what a desktop user wants --
  but in-situ stderr is the page, so every warning raised while the viewer
  ran was printed across it.  The desktop behavior is unchanged.
- Running in-situ under Pyodide, ``logging.lastResort`` is pointed at a
  ``NullHandler``.  It is a stderr handler at WARNING level that Python uses
  for records from any logger with no handler of its own -- which is every
  logger until the GUI log handler is attached partway through startup --
  so those records were painted onto the page as well.
- ``IQCalc.find_bright_peaks()`` takes a ``method``, and offers ``'sep'``
  where that package is installed.  It estimates the background on a mesh
  and thresholds against its noise map, so it finds sources evenly across
  an array whose background is uneven -- the ``'native'`` method applies
  one threshold to the whole array and loses the fainter sources wherever
  the background runs high -- and it ignores anything smaller than
  ``minarea`` pixels, so a hot pixel is not a candidate.
  ``get_peak_methods()`` reports the ones a given object can actually use,
  preferred first; for ``iqcalc_astropy`` that is ``'photutils'``,
  ``'sep'`` and ``'native'``.  The ``Pick`` plugin offers them in a "Peak
  finding" combobox in its Settings panel, saved as ``calc_peak_alg``.

Ver 7.5.0 (2026.09.22)
======================
- **Selecting a row from code now works on the pg backend.**
  ``TreeView.select_path(path)``, ``select_paths()``, ``select_all()``,
  ``select_cell()`` and ``select_cells()`` take ``state=True`` by default,
  as the qt and gtk trees do.  The pg TreeView did not spell those
  signatures out, so the calls fell through to the pgwidgets proxy, which
  forwards only the arguments it was given; the browser then saw an
  undefined ``state`` and the call quietly did nothing -- the row never
  highlighted and ``get_selected()`` came back empty -- while
  ``select_all()`` cleared the selection instead of filling it.  Callers
  that pass ``state`` explicitly, and the pg ``TableView`` (which has
  always declared the defaults), were unaffected.
- **The background/border box drawn around canvas text no longer clips
  descenders.**  ``Text`` built its box as if ``(x, y)`` were the bottom
  of the string, but every backend anchors text on its *baseline*, so the
  box lost the descent below the baseline -- "g", "p", "y" were cut off --
  and gained that same space above.  The box is now built from the text's
  ink bounding box, giving exactly ``borderpadding`` pixels on all four
  sides.  The same fix applies to the boxes behind the ``Crosshair``
  readout, the ``ModeIndicator`` and the onscreen message, and the
  onscreen message is now centered on its baseline rather than half a
  text-height above where it belongs.
- Two backends also drew text at a baseline that moved with the string's
  content, so labels drawn at the same ``y`` did not line up: the PIL
  renderer offset by the ink height rather than the font ascent, and the
  Vulkan and OpenGL renderers anchored their rasterized glyph tile by its
  bottom edge.  All backends now put the baseline where the shape asks.
- ``RenderContext`` gains ``text_metrics()``, returning
  ``(width, ascent, descent)`` from the font, and ``text_ink_bbox()``,
  returning the ink box relative to the baseline; use the former when
  several labels must share a baseline and a box height, the latter to fit
  a box tightly around one label.  ``text_extents()`` is unchanged in
  signature but its height is now consistently ``ascent + descent`` --
  it had meant the ink height, the font ascent, or the height above the
  baseline, depending on the backend.  A backend that implements neither
  new method keeps its previous behavior.
- Text drawn through the Vulkan renderer rotated the opposite way from its
  own background box, so a rotated label landed outside it.
- The matplotlib backend could not load any of Ginga's fonts --
  ``MplHelp.load_font()`` was called with the wrong number of arguments and
  read a non-existent attribute, and both errors were swallowed -- so text
  silently failed to draw.  ``get_font()`` now also falls back to a font it
  does have, matching the generic family (serif / sans-serif / monospace)
  and the requested style and weight as closely as it can, instead of
  raising.  Its text measurements use the font actually resolved and are
  scaled by the figure's dpi, so the box around the text is the right size.
- **Star selection in** ``IQCalc`` **now favors the center of the field,
  as the original SOSS** ``qualsize()`` **did.**  The ``pos`` factor
  computed by ``evaluate_peaks()`` was 16x too small, so it fell only to
  0.9375 at the frame edge instead of 0.0; ``pick_field()`` and
  ``qualsize()`` could return a bright star at the very edge of the
  frame in preference to a better-placed one near the center.
- ``IQCalc.qualsize()`` and ``pick_field()`` are much faster on fields
  with many peaks -- 12x on 1024x1024 with 100 stars, 39x on 2048x2048
  with 300 -- and give identical results.  ``get_fwhm()`` was
  recomputing the median of the whole array for every peak;
  ``evaluate_peaks()`` now passes down the one it already has, through a
  new ``medv`` parameter on ``fwhm_data()``.
- ``evaluate_peaks()`` takes ``do_ee`` to skip the encircled/ensquared
  energy calculation, and the new ``IQCalc.get_ee_fns()`` computes it
  for a single object.  ``pick_field()`` uses both to calculate EE only
  for the object it returns, instead of for every candidate.
- ``get_mean()`` and ``get_median()`` skip the masked-array machinery
  and a compacting copy when given a plain array that holds no
  non-finite values.
- ``IQCalc.iqe()`` measures a single object by fitting a rotated 2D
  elliptical Gaussian over every pixel of a small array, reporting
  ``fwhm_maj``, ``fwhm_min`` and the position angle ``theta`` plus a
  1-sigma error for each.  Unlike the 1D methods, which cut a row and a
  column through the peak, it measures an elongated object correctly
  whatever its orientation: a 9x3 pixel star reads 9.0/3.0 at every
  angle, where the 1D cuts read 4.0/4.0 at 45 degrees.  It is built from
  the new ``calc_background()`` (also now backing ``get_threshold()``),
  ``calc_moments()`` and ``calc_fwhm_gaussian2d()``.  Passing
  ``fwhm_method='gaussian2d'`` to ``get_fwhm()`` or ``evaluate_peaks()``
  uses it in the existing pipeline, where it adds ``fwhm_maj``,
  ``fwhm_min`` and ``theta`` to each result; ``fwhm_x`` and ``fwhm_y``
  keep their meaning as cuts through the object's center.  The 1D
  methods report `None` for the three new keys, as they cannot measure
  an orientation.
- ``pick_field()`` and ``qualsize()`` take ``fwhm_method`` and pass it down
  to ``evaluate_peaks()``.  They had always measured with the default
  ``'gaussian'``, so ``'gaussian2d'`` could only be reached by driving
  ``find_bright_peaks()``, ``evaluate_peaks()`` and ``objlist_select()``
  separately.
- The ``Pick`` plugin offers ``gaussian2d`` in its "FWHM fitting" menu,
  and reports the ellipse it measures: "FWHM Maj", "FWHM Min" and "PA"
  appear in the detail panel and as the ``FWHM_Maj``, ``FWHM_Min`` and
  ``PA`` report columns.  They are blank (``NaN`` in the pick log) for
  the 1D methods, which cannot measure an orientation.  "Star Size" is
  unchanged: it stays paired with ``CDELT1``/``CDELT2`` through
  ``fwhm_x``/``fwhm_y``, which the major and minor axes cannot replace.

Ver 7.4.0 (2026.08.21)
======================
- ``TextArea.scroll_to_lineno()`` (all backends) and ``TextSource``'s
  ``scroll_to_lineno()`` / ``scroll_to_ref()`` (``qt``, ``pg``) take
  ``align``: 'nearest' (the default, as before), 'center' or 'top'.
- On ``qt`` those now drive the scroll bar instead of moving the text
  cursor, which used to collapse the caller's selection -- so a search
  that scrolls to its match keeps the match selected.
- ``TextSource.set_cursor_style()`` sets the caret to a 'line' or
  'block' shape in any color.  On ``qt`` ginga draws it, so it does not
  blink and stays visible while the widget is unfocused; on ``pg`` it
  styles the browser's caret (focused only, block shape needs CSS
  ``caret-shape``).
- ``TextArea.get_text()`` works on ``gtk3``/``gtk4``, and ``gtk4``'s
  ``set_limit()`` can trim the buffer; both raised a ``TypeError``.
- A row colour now fills the cells of a ``TreeView``/``TableView``
  column that holds a control (checkbox, button, ...) on the ``gtk``
  backends, as it already did on ``qt``: ``gtk4`` colours the
  ColumnView's cell rather than only the control inside it, and
  ``gtk3`` paints through a blank stand-in renderer on the rows where
  ``visible_key`` gates the control off (a switched-off renderer draws
  nothing at all, its cell background included).
- A ``button`` cell on ``gtk4`` is sized to its label instead of
  stretching to fill its cell, which is how ``qt`` has always drawn it.
- ``TableView.set_font()`` works on ``qt``, which took a font only at
  construction; the ``gtk`` and ``pg`` backends already had it.
- Filled in the ``TreeView`` / ``TableView`` methods that some backends
  had and others didn't, so the two widgets now offer the same API
  everywhere: ``TableView`` gains ``set_cell_padding()``,
  ``set_row_spacing()``, ``set_column_spacing()`` and ``set_colors()``
  on ``qt``; ``TreeView`` gains ``set_editable()`` /
  ``set_column_editable()`` on ``gtk3`` and ``set_column_widths()`` /
  ``sort_on_column()`` / ``set_path_background()`` /
  ``get_column_widths()`` on ``pg``.  The one thing a ``TreeView``
  still cannot do everywhere is select *cells*: ``qt`` and ``gtk3``
  wrap a row-selecting native widget, so those seven methods raise
  ``NotImplementedError`` there, naming where the feature does live
  (that backend's ``TableView``, or the ``gtk4`` / ``pg`` tree) instead
  of failing with ``AttributeError``.
- ``cell_action`` now names the clicked row the same way on every
  backend: a ``TreeView`` reports its **path**, a ``TableView`` its
  **row dict**.  ``gtk4`` reported a path from both (its table included)
  and ``pg`` a row dict from both, because each drove the two widgets
  through one code path -- so an application handling a button cell had
  to know which toolkit it was on.
- **Selecting from code no longer fires the ``selected`` callback.**
  ``clear_selection()``, ``set_selected()``, ``select_path()``,
  ``select_paths()`` and ``select_all()`` change the selection silently
  on every backend and on both ``TreeView`` and ``TableView``; only
  pointer and keyboard interaction reports a selection.  The backends
  disagreed here -- ``qt`` and ``gtk3`` were already silent, while
  ``gtk4`` and ``pg`` reported -- so an application driving two views
  that clear each other's selection worked on some toolkits and
  ping-ponged on others.  ``TableView`` also gains ``clear_selection()``
  on ``qt`` and ``pg``, which only ``TreeView`` had.  (Needs the
  matching pgwidgets-js for the ``pg`` backend.)
- Fixed a ``TreeView`` regression: a leaf node that is mapping-like but
  not a ``dict`` raised ``AttributeError: ... has no attribute 'keys'``
  when the tree was set.  Tracking which columns a row supplied (added
  for per-column editing) asked the node for its ``keys()``; it now
  falls back to probing the known columns.  ``catalog.Star``, which
  the Catalogs plugin fills its table with, is one such node -- and it
  now supports the rest of the dict protocol (``keys()``, ``items()``,
  ``values()``, ``get()``, ``update()``, ``clear()``) so anything else
  expecting a mapping is satisfied too.  It stays deliberately un-sized
  and non-iterable: a star list is handed to numpy, which unpacks
  anything it can walk, so ``__len__`` / ``__iter__`` would turn
  ``np.array(starlist)`` from an array of stars into a 2-D array of
  their field names.
- Along the same lines, an *interior* node may again be any mapping and
  not only a ``dict`` -- a ``Bunch`` parent had been rendering with no
  children at all since interior values were added, because splitting a
  node into its own values and its children tested ``isinstance(node,
  dict)``.  A mapping-valued entry counts as a child, as a dict-valued
  one always has; name an interior's own values with ``__values__``
  when one of its columns really does hold a mapping.  The ``pg``
  backend, which flattens a tree before shipping it to the browser,
  now converts any mapping rather than only ``Bunch``/``caselessDict``
  -- so the same tree that raised an ``AttributeError`` on ``qt`` /
  ``gtk`` no longer fails there with ``TypeError: Object of type Star
  is not JSON serializable``.

Ver 7.3.0 (2026.08.17)
======================
- A ``button`` column in a ``TreeView``/``TableView`` now falls back to
  the column's own ``text`` when a row carries no value (or an empty
  string) for it, on ``qt`` as it already did on the ``gtk`` backends --
  such a row previously rendered a blank button on ``qt``.
- ``MessageDialog`` now floats above the window that raised it, as
  ``Dialog`` already did.  Every backend's ``Dialog`` defaults to
  ``DIALOG_FLAGS_ONTOP``, but ``MessageDialog`` overrode that default
  with ``0`` (qt) or ``None`` (gtk3, gtk4) -- so an error or a warning
  could open *behind* the window it belonged to, which is the one kind
  of dialog that must not.  (The ``pg`` backend is unchanged: a browser
  dialog is a DOM overlay that already renders over the page.)
- ``Application.make_window()`` passes keyword arguments on to the
  ``TopLevel`` it creates, and ``TopLevel`` takes ``closeable`` -- pass
  ``closeable=False`` for a window with no close button in its title bar,
  for an application that should not be shut down that way.  The web
  (``pg``) backend draws its own title bar, so it is absolute there; on
  ``qt`` and the ``gtk`` backends it is a hint to the window manager, so
  keep a ``close`` callback for the cases it does not cover.
- The ``TreeView`` and ``TableView`` widgets now behave the same on every
  backend, so an application driving the same tree under ``pg``, ``qt``,
  ``gtk3`` or ``gtk4`` gets the same result.  Interior (parent) rows can
  carry column values of their own instead of showing only their key
  (``ginga.util.treehelper`` holds the shared rules; a node that supplies
  none renders exactly as before).  ``setup_table()`` accepts full column
  descriptors as well as the portable ``(label, key)`` tuples, so
  ``editable``, ``widget``/``choices``, ``visible_key`` and ``enabled_key``
  survive -- a backend that takes them advertises a ``col_specs``
  attribute, so an application can ask rather than test the toolkit name.
  Editing is per column (and refused on the filler cells of an interior
  row), ``checkbox``/``combobox``/``progress``/``button`` columns put a
  control in the cell, the ``set_cell_color`` / ``set_row_color`` /
  ``set_column_color`` / ``set_table_color`` cascade and its ``set_colors``
  batch work everywhere, and ``cell_edited`` / ``cell_action`` are emitted
  with identical signatures.
- The ``gtk4`` ``TreeView`` and ``TableView`` were rewritten on
  ``GtkColumnView`` (with ``GtkTreeListModel``), replacing the deprecated
  ``GtkTreeView`` and bringing the widgets up to the feature set above:
  real widgets per cell, cell selection, clipboard, and sorting that keeps
  the hierarchy intact.  They also gain the spreadsheet cell cursor the qt
  and pg tables have -- arrows and Tab move it, Return or F2 opens the
  editor, typing replaces the cell, and Up/Down/Return/Tab commit an open
  edit and move on -- plus column selection from a header click, and
  ``Ctrl+C``/``X``/``V``.  ``dragable=True`` works again (it had no
  ``ColumnView`` equivalent and was silently doing nothing), so dragging a
  file from the ``FBrowser`` plugin to a viewer works; ``DragPackage``
  builds a ``GdkContentProvider`` offering ``GdkFileList``.
- The ``gtk4`` backend no longer uses API that GTK 4.10 deprecated:
  per-widget style providers, ``get_allocation``,
  ``translate_coordinates``, ``show()`` and the ``GdkPixbuf``
  constructors.  Menu items and submenus now render icons.  A menubar
  entry still shows its label -- ``GtkPopoverMenuBar`` ignores an icon
  there, and the alternative loses press-drag-release selection across the
  bar.  Also fixed the application stylesheet leaking into the widgets:
  its ``notebook stack`` rule matched the stack inside every
  ``GtkEditableLabel``, so the editable cells of a table living in a
  ``TabWidget`` were filled with the window chrome colour, which also hid
  the row selection.
- The ``gtk3`` ``TreeView`` paints alternating row colours again.  It
  relied on ``set_rules_hint()``, which GTK deprecated in 3.14 and the
  themes ignore, so a tree asked for them (the ``FBrowser`` plugin) came
  out plain while the ``TableView``, which already painted its own, looked
  right.  The stripes follow visible row order, children included, so they
  stay correct as nodes are expanded.
- The ``qt`` backend's ``mainloop()`` is interruptible with ``^C`` again.
  Qt's event loop does not run Python code while idle, so ``SIGINT`` sat
  unhandled until the next event; the loop now wakes the interpreter
  through a signal wakeup pipe, and applications terminate on the first
  ``^C`` with a log message rather than needing several.
- ``Bunch`` (``ginga.misc.Bunch``) is faster and two latent bugs are
  fixed.  Construction now populates the instance directly instead of
  going through ``Bunch``'s own ``__setattr__``, and attribute lookup does
  a single table lookup, so -- since ``Bunch`` is used pervasively --
  construction is ~35% faster and attribute/``get()`` access ~35-55%
  faster.  ``__eq__`` is now symmetric and no longer raises ``KeyError``
  when the two Bunches have different keys (it previously iterated only one
  side).  Pickling now serializes the table directly instead of a
  ``repr()`` string, so non-literal values (datetimes, numpy scalars,
  arbitrary objects) survive a round trip and the unpickled Bunch is fully
  functional; legacy string-format pickles still load.  Added a test suite
  (there was none).

Ver 7.2.0 (2026.08.10)
======================
- Fixed gtk4 application shutdown.  Confirming a quit popped the
  confirmation dialog a *second* time and then crashed while recording
  window sizes on already-deleted widgets, and the application could fail
  to terminate.  Two causes: a toplevel window's ``destroy`` signal
  re-entered the close-confirmation flow while the window was being torn
  down deliberately, and the gtk4 main loop (``Gtk.Application.run``) does
  not poll ``ev_quit`` the way the other backends' loops do.  The
  deliberate teardown now disconnects its ``destroy`` handler, ``get_size``
  tolerates a torn-down widget, and ``Application.process_end()`` stops the
  Gtk loop -- so ``gui_quit()`` / ``ev_quit``-driven shutdown works as on
  the other backends.
- ``TableView`` gained spreadsheet-style cell editing.  A new
  ``set_editable(tf)`` makes every text column editable in one call (instead
  of per-column ``editable`` flags), and a new ``set_header_font()`` sets the
  column-header font (headers are now non-bold by default for a more compact
  table; pass a bold font to embolden).  On the ``qt`` and ``pg`` backends the
  table also has a current-cell cursor with arrow/Tab navigation and
  spreadsheet editing (type to replace, Delete/Backspace to clear, and
  commit-and-move on Tab/Enter/arrow).  The qt ``TableView`` was reimplemented
  on ``QTableWidget`` (from ``QTreeWidget``) to get native cell navigation,
  grid lines, row-number header and per-cell editability.  The gtk backends
  get ``set_editable()`` and ``set_header_font()``; their spreadsheet cursor/
  editing is a later refactor.
- The web (``pg``) backend's ``Timer`` is now a *server-side* timer for the
  websocket case instead of a browser-side JavaScript timer.  The old timer
  only fired while a browser was connected and every tick round-tripped the
  websocket, so a deferred redraw scheduled before the browser connected was
  lost and the viewer's redraw could wedge (e.g. a plugin's plot not updating
  until you zoomed).  Timers now schedule on a ``heaptimer`` heap owned by the
  ``Application`` and fire their callbacks on the GUI thread regardless of
  browser state, matching the qt/gtk/tk backends; async (single event loop)
  mode uses the asyncio timer heap so it stays thread-free, and in-situ
  (Pyodide) keeps the browser timer.  Also fixed ``Application.make_timer()``
  (it returned a raw pgwidgets timer) and ``Application.quit()`` (it raised
  instead of shutting down via ``GwMain.gui_quit()``).
  application (from the ``appname`` setting) instead of hardcoding "Ginga",
  so an application built on Ginga shows its own name.  The translated
  message catalogs were updated accordingly (the message id now takes a
  ``{}`` placeholder).
- Fixed the qt ``TableView`` selection becoming unreadable (white text on a
  white background) when ``show_grid=True``.  The grid-line stylesheet forces
  Qt into stylesheet-based item rendering, which ignored the palette-based
  selection highlight; the selection colours are now also stated in the
  stylesheet so the blue highlight stays visible under the grid.
- Added a ``pixi.toml`` manifest (https://pixi.sh) for a reproducible
  conda-forge based development environment: ``pixi run ginga`` launches the
  viewer and ``pixi run -e dev test`` runs the test suite.
- Window-fixed overlays now stay pinned to the viewport under a 3D camera in
  the OpenGL and Vulkan renderers.  Objects drawn in window/percentage
  coordinates (the onscreen message, mode indicator, color bar, etc.) are
  routed through a 2D orthographic projection instead of the (possibly
  tumbled) camera, so they no longer drift or scale with the 3D view.
  Relatedly, a ``Text`` object's background/border box is now built in window
  coordinates (matching the mode indicator and color bar) so it keeps a
  constant pixel size instead of growing with zoom under the camera, and
  ``set_onscreen_message()`` measures text extents accurately via Pillow.
- The **agg** renderer (``renderer='agg'``) has been reimplemented on top of
  matplotlib's Anti-Grain Geometry rasterizer (``backend_agg.RendererAgg``)
  instead of the unmaintained ``aggdraw`` package, dropping that dependency
  (matplotlib is already required).  The port also restores native drawing of
  Bezier curves and (rotated) ellipses -- ellipses now take a direct
  ``draw_ellipse`` path instead of a 13-point Bezier approximation -- and adds
  rotated text.
- The **pil** renderer now draws rotated text (previously rotation was
  ignored) by rasterizing the string to a scratch tile and rotating it; the
  common unrotated case still uses the fast direct-draw path.
- Requesting the generic ``qt`` toolkit (``-t qt``, or letting Ginga
  auto-choose) no longer emits a ``qtpy`` ``PythonQtWarning`` about falling
  back from ``pyqt5`` when that binding is absent: Ginga now points
  ``$QT_API`` at whichever Qt binding is actually installed and selects it
  directly.  A *specific* request (``qt5``/``qt6``/``pyside2``/``pyside6``)
  still forces that binding and warns if it is missing, and a user-set
  ``$QT_API`` is respected.
- The ``mkapp`` folder for building a standalone desktop application (a macOS
  ``.app`` or Windows ``.exe``) has been modernized to use **PyInstaller**
  (replacing the obsolete py2app/py2exe ``setup.py``): a single ``ginga.spec``
  builds either platform, driven by a cross-platform ``build.py``.  Install
  the tooling with the new ``pyinstaller`` extra (``pip install
  ginga[pyinstaller]``).  See ``mkapp/README.rst``.

Ver 7.1.0 (2026.07.30)
======================
- Added an experimental **Vulkan renderer** (``renderer='vulkan'``), a
  GPU-accelerated, toolkit-agnostic renderer built as an alternative to the
  OpenGL one.  It renders GPU-native (images colormapped in-shader with live
  cut levels/distribution, shapes/wide/dashed lines, native Pillow text, RGBA
  alpha, and a 3D camera mode) into an *offscreen* Vulkan image and hands the
  result back as an array, so every backend (qt, gtk3, gtk4, tk, and the pg
  web/websocket backend) can use it via the same array path as the pil/agg
  renderers.  Select it with ``ginga -t <toolkit> -r vulkan`` or the new
  per-viewer ``renderer`` setting; it falls back automatically when the
  ``vulkan`` binding or a device is unavailable.  Requires the optional
  ``vulkan`` dependency (``pip install ginga[vulkan]``) and a system Vulkan
  driver (Mesa lavapipe works for a CPU/headless device).  See the developer
  manual ("The Vulkan renderer") for details.  Not available in-situ under
  Pyodide/PyScript.
- The OpenGL renderer now draws text by rasterizing it with Pillow and
  blitting a texture (filled, anti-aliased) instead of converting it to
  cairo path outlines, and supports wide and dashed lines by expanding them
  into filled triangles (OpenGL does not guarantee ``lineWidth > 1`` or
  stippling).  This drops the cairo dependency for OpenGL text.
- bump required version of a few dependencies
- Menu items can now show an icon as well as (or instead of) text, like
  toolbar actions.  ``Menu.add_name()``, ``Menu.add_menu()`` and
  ``Menubar.add_name()`` accept ``iconpath``/``iconsize`` keyword arguments,
  and ``MenuAction`` gains a ``set_icon()`` method.  An ``icon_only`` flag
  requests showing just the icon where the backend can render it, always
  falling back to the text label otherwise, so the same calling code shows
  the icon, the text, or both depending on the backend.  Fully supported on
  the qt, gtk3, and pg (web) backends; the gtk4 backend accepts the
  arguments for API parity but renders text only for now
- The qt ``RadioButton`` now honors the ``group`` keyword across different
  containers.  Previously qt only made radio buttons mutually exclusive when
  they shared a parent widget; grouped buttons now use a shared
  ``QButtonGroup``, matching the gtk3/gtk4/pg backends
- Added a ``TreeView.delete_tree()`` method (qt/gtk3/gtk4/pg) that removes
  the nodes named by a subtree of keys -- individual leaves or whole
  subtrees -- from a loaded tree, optionally pruning branches left empty,
  preserving the selection on surviving items, and firing the ``selected``
  callback if the selection changed and ``changed`` if anything was deleted
- The ``ColorDist`` color distribution classes now produce a normalized
  0.0-1.0 floating point curve; the RGB mapping ``Distribute`` stage scales
  that to the output level (bit depth) and quantizes to the index type.
  This preserves precision (no longer capped at 256 levels for deeper
  outputs) and is slightly faster.  The ``colorlen`` argument to the
  ``ColorDist`` classes is now vestigial and deprecated (it has no effect).
  Custom ``ColorDist`` subclasses should now install their curve as a
  normalized 0.0-1.0 float array via the new public ``set_hash()`` method
  (formerly ``_set_hash``).  For backward compatibility, a subclass whose
  ``calc_hash()`` still stores a pre-7.1 integer/``colorlen``-scaled hash is
  detected at build time and normalized automatically, with a
  ``PendingDeprecationWarning``; this shim will be removed in a future
  release (github issue #1148)
- Color maps are now resolution-independent: ``ginga.cmap.ColorMap`` gains
  ``get_colors(n)``, which samples/interpolates the map to any size, and can
  be built from a discrete list (as before), piecewise-linear control points
  (``ColorMap.from_control_points``), or a callable (``from_function``).
  matplotlib color maps are captured without retaining a runtime dependency
  on matplotlib
- Added a ``color_depth`` viewer setting that controls the resolution (in
  bits) at which pseudocolor is distributed, decoupled from the RGB output
  depth.  Raising it (e.g. to 12) yields much smoother gradients -- many more
  distinct colors and far less banding -- for colorful color maps on a
  standard 8-bit display, at negligible cost.  The default (8) is unchanged.
  Both the standard and OpenGL renderers honor the setting (the OpenGL
  renderer sizes its GPU colormap texture up to 4096 entries)
- The DS9-derived color maps (``gray``, ``ramp``, ``red``, ``green``,
  ``blue``, ``heat``, ``ds9_cool``, ``ds9_a``, ``ds9_b``, ``ds9_bb``,
  ``ds9_he``) are now defined by their authoritative SAOImageDS9
  piecewise-linear control points instead of baked 256-entry arrays.  They
  are exact, resolution-independent (smooth at any color depth), and small
  (this also removed ~2600 lines from ``ginga/cmap.py``)
- Fixed an issue with matplotlib plots getting their axes labels cut off

Ver 7.0.0 (2026.07.16)
======================
- Adopted the new ``pgwidgets`` widget set (JavaScript widgets + Python
  bindings) as the basis of the ``ginga.web.pgw`` backend.
  (More information on pgwidgets can be found at the
  `pgwidgets-js home page <https://github.com/naojsoft/pgwidgets-js>`__
  and `pgwidgets-python page <https://github.com/naojsoft/pgwidgets-python>`__)
- The reference viewer and the ``pg`` (web) widget set can now run
  *entirely in the browser* via Pyodide/PyScript ("in-situ"), in addition
  to the existing remote (web socket) mode; the widgets, image viewer
  (``ImageViewPg``), plot viewer and ``ipg`` were reworked to support this
- Added an optional asyncio-based, single-event-loop task pool (with an
  async timer heap) so background ("nongui") work can run cooperatively on
  the browser event loop where there are no threads; added
  ``GwMain.nongui_foreach`` for responsive chunked work
- Refactored the font assistant to support family/style/weight, added
  ``Application`` methods to register shipped/loadable fonts and set a
  default font, changed the default font from "Roboto" to "sans", and
  fixed font handling across the PIL, OpenCV, AGG and Matplotlib backends
- Added a central ``download_file()`` (Downloads delegates to it), a
  ``fetch_url`` helper plus a Sesame name server, a backend-aware
  ``open_url``, and an ``is_in_situ()`` check, so network access works
  both natively and in the browser (via a same-origin CORS proxy)
- Remember position and size of a window in an MDI workspace after a plugin
  has been closed and reopened
- Plugin updates: PixTable now uses a ``TableView``; fixes to Contents,
  Errors, FBrowser, Blink (close), WCSAxes, label color, and the startup
  banner under the ``pg`` backend
- Many backend fixes (Qt/Gtk3/Gtk4/pg): font resolution, cell padding,
  label colors, Gtk4 menu styling and Info-panel label alignment
- Fixed application shutdown under Qt6: ``Application.quit()`` now calls
  ``QApplication.exit()`` instead of ``quit()``.  On Qt6, ``quit()`` sends a
  close event to every top-level window and cancels the shutdown if any window
  ignores it -- which Ginga's windows do by default -- so ``app.mainloop()``
  would never return.  Window-close (``'close'``) callbacks are unaffected, so
  applications can still intervene in a window closing
- Added internationalization (i18n) support to the reference viewer: most
  UI strings, ``build_info`` captions, and plugin/mode help are now
  translatable through ``ginga.locale``, with a ``Language`` menu to switch
  and translations provided for German, Japanese, French, Italian, Chinese,
  Korean and Spanish; the machinery is reusable by downstream applications
  via ``localize.register()``
- Added two general settings (in ``general.cfg``) to control the UI language:
  ``language`` selects the language (``None`` honors the environment locale,
  otherwise a code like ``"ja"``, falling back to English if unavailable), and
  ``show_languages`` (default ``True``) controls whether the ``Language`` menu
  is offered in the menubar -- set it to ``False`` to lock down the language
  while still honoring the ``language`` setting

New widgets
-----------
- **TableView** -- a flat, single-level, column-oriented table widget,
  available in the Qt, Gtk3, Gtk4 and pg widget sets
- **TextSource** -- a numbered, tag-aware text widget backed by a new
  toolkit-neutral buffer model (``ginga.gw.text_model``) with live
  position refs, a tag table, find/replace and undo; currently
  implemented in the Qt widget set

New features for existing widgets
---------------------------------
- ``TreeView`` / ``TableView``: per-cell background/foreground coloring;
  embedded cell widgets (checkbox, combobox, progress bar, button);
  per-column widths (``colwidths``) on all backends; ``set_row_spacing`` /
  ``set_column_spacing`` cell padding; editing enhancements; a standardized
  ``set_font(font, size=10)``
- ``Box``: cross-axis alignment (``set_align``)
- ``Label``: vertical alignment; ``set_bg()`` (now available on widgets
  generally)
- MDI workspaces remember child window size/position; sub-windows show an
  icon
- ``Application``: ``register_font`` / ``set_default_font`` for shipped
  loadable fonts
- ``Button``: ``set_hover_color(bg, fg)`` classmethod sets a hover highlight
  (via the native ``:hover`` state) for buttons created afterward -- bracket
  a region of UI construction to scope it; plus a per-button ``set_hover()``
  override (Qt, Gtk3, Gtk4)

Breaking API changes
--------------------
- ``ginga.web.pgw`` now targets the new ``pgwidgets`` set; code written
  against the old ``pgw`` widget classes / ``Application`` API needs
  updating, although much of the API should be largely unchanged
- The font assistant (``ginga.fonts.font_asst``) was refactored to carry
  family/style/weight on its ``Font`` record (and in ``parse_font``); code
  that constructed or unpacked the old ``Font`` should be updated
- ``set_font`` is standardized to ``set_font(self, font, size=10)`` on the
  tree/table (and other) widgets; a string, a ``font_asst.Font`` or a
  native font object are accepted, but callers relying on a different
  signature should adapt
- The "drag-drop" event now calls back with the widget plus a drop event
  object instead of a list of paths.  This supports drops of different data
  types including blobs for chunking data into browsers, text, etc.

Ver 6.0.0 (2026-02-25)
======================
- Added ability to add icons to Ginga-wrapped Button widgets
- Refactored Pan and Header plugins to use new parent/child plugin
  implementation
- Fixed an issue with setting filters in Gtk based FileDialogs
- Refactoring of the Control module of the reference viewer to separate viewer
  logic from the workspace and plugin management
- You can now set the start attribute for a local plugin in the plugin
  spec and it will start when a new channel is created
- New ability to have more than one instance of a global plugin (if enabled)
  and more than one instance of a local plugin per channel (if enabled)

  - local plugins with this enabled: Pick, Cuts, Histogram, Ruler, Drawing,
    PlotTable. Check use of "ident" attribute in the plugin code and setting
    singeton=False in the plugin spec

- Added a background to Crosshair text for better readability
- Refactored cursor readout to allow for more flexible ways to override the
  default.  You can now register a function to the 'pixel-info' callback
  on a canvas, and return the information to show in the readout.
- Fixed an issue where there was an unintended fill in drawing a Bezier
  curve with the Qt backend
- Improvements to plugins to use the new the plot viewer (event callback
  API is changed, thus bump to new major version), but should be backward
  compatible aside from event callbacks
- Fix to handling of pan/scroll with touchpads in Qt6

Ver 5.5.1 (2025-12-22)
======================
- fixed an issue with values not being read out under the cursor
- Added variable size font (according to window size) in the plot viewer

Ver 5.5.0 (2025-12-18)
======================
- fixed default port number for Ginga remote control in the docstring
- fixed an issue with the Pan viewer not redrawing when only the overlay
  graphics change in the associated channel viewer
- fixed an issue where the Preferences plugin did not show the color
  distribution algorithm that was saved in the channel correctly
- Added internal support for dask and zarr arrays
- Fixed an issue with the close confirmation dialog under Gtk3 backend
- Adds keyboard mode support for the plot viewer
- Adds thumbnails for plot and table viewer items
- Fixed a mouse scrolling issue for Gtk4 backend
- Fixed an issue where the thumbnail labels were not highlighted correctly
  in the Thumbs plugin

Ver 5.4.0 (2025-08-10)
======================
- Wrapped widget enhancements

  - added methods and callbacks for expansion and collapse of rows in TreeView
  - ability to set color of Button widgets
  - add ColorDialog, a color selection dialog
  - add FileDialog, a file/directory dialog (can replace FileSelection)
  - fixed an issue with custom styling being inherited unnecessarily

- Fixed a bug where FITS loader preference on command line options
  or configuration file was not working
- Add ability to dynamically reload separately distributed plugins
  using the Command plugin (with reload_local or reload_global commands)
- Changed default port for Remote Control plugin and made a command line
  switch (--rcport) to allow launch time changing of the port
- Fixed an spurious error when closing Ginga after shutting down the RC
  plugin manually
- A fix for the Tk widget on Windows and Mac OSX to allow proper scrolling
- Better formatting of cuts and plot limits (limit excessive decimals)
- Fixed an error in reference viewer with detection of Gtk toolkits
- Gtk4 backend support is much improved
- Enhancements to the thread pool, with dynamic adding of threads when
  busy and stopping of threads when they have been idle

Ver 5.3.0 (2025-04-02)
======================
- Fixed an issue with editing objects in the Pick plugin
- Fixed an issue where image metadata not always loaded correctly with
  Pillow for RGB images
- Added support for Apple HEIF (.HEIC) RGB images if pillow-heif is installed
- Fixed an issue with circular import of loader entry points under python 3.12
- Updates of minimum required versions of support packages

Ver 5.2.0 (2024-10-21)
======================
- Substituted puremagic package for python-magic (works better across
  platforms).
- Fixed an issue with the mouse wheel event scrolling MDI workspaces.
- Fixed a spurious warning when moving the cursor in the Pan plugin
  window and a table or plot viewer is running in the channel
- Made the enter_focus property default to False

  - Viewer windows will not steal the keyboard focus if the mouse moves
    over them

- Added alternate versions of installed fonts to the default font set
  (bold, italic, light)
- Some minor bug fixes for TreeView in Gtk3 backend
- Enhanced Plot viewer can plot 1D images or from tables via Table viewer

  - Toolbar and Info (Synopsis) bars change GUIs according to which
    viewer is active in the channel

- Text canvas type gets new attributes: bgcolor, bgalpha, bordercolor,
  borderpadding, borderalpha, borderlinewidth
- Deprecate Gtk.Table from GTK3 backend (switch to Gtk.Grid)
- Added experimental support for GTK4 backend
- Fixed an issue with toggling CheckBoxes in Qt6
- Closing a workspace now doesn't require closing all windows first

Ver 5.1.0 (2024-05-22)
======================
- Fixed an issue where --modules option did not start a global plugin
  automatically
- Improved error checking on contains_pts() method for canvas items
- Removed references to distutils module, deprecated in python 3.12
- Made menubar a plugin; this allows very flexible menu configuration
  for users implementing their own variations on the reference viewer;
  NOTE: if you don't see Ginga menus, delete your $HOME/.ginga/layout*
- Added default antialiasing to cairo renderer
- Fixed drawing of dimension labels for rectangles specified in WCS
  coordinates
- Fixed drawing of Crosshair canvas object in opengl backend
- Fixed drawing of XRange and YRange in non-data coordinates
- Refactoring of rendering primitives; simplifies renderer implementation

  - "Text" objects now have linewidth (default: 0), fill (default: True),
    fillcolor (default: None) and fillalpha (default: 1.0) attributes.
    Default behavior if fillcolor isn't specified is to default to the
    "color" attribute, thus preserving backward-compatible behavior.

- Fixed broken WCS compass in Pan plugin
- Fixed broken Close button in FBrowser and ColorMapPicker when activated
  as global plugins
- Fixed a bug in PixTable plugin where it would report a table for X and Y
  values outside the image
- Fixed bokeh back end to be up to date with recent bokeh changes

Ver 5.0.0 (2024-02-24)
======================
- Add Contrast and Brightness adjustments in "Preferences" plugin
- Modifications to PIL backend

  - support pillow v10.0
  - now supports linewidth attribute

- Add support for VizieR catalog sources
- Fixed an issue with programatically setting selections in TreeView
  (qt backend)
- Added a quit confirmation dialog to the reference viewer
  (can be overridden with a setting in general.cfg)
- Fix for mouse scrolling in histogram plot via Histogram plugin
- Fix for ScreenShot plugin with pyside6, qt6 backends
- Fix for context menu pop up in pyside2
- Fix for a logger annoyance message when mousing over far edge of image
- Updates for deprecations in numpy 2.0
- Fix for missing menubar on some versions of Qt and Mac OS X
- Fix for importing mpl colormaps with recent versions of matplotlib
- Fix for utcnow(), deprecated in Python 3.12
- Renamed mode "freepan" to "zoom" (bindings and activation are the
  same as before) to better reflect what the mode does
- Changed icons and cursors from PNG (bitmap) to SVG (vector) format
- Added color distribution ("stretch") control to Info plugin
- Added LoaderConfig plugin; allows setting of loader priorities for
  various MIME types
- Fixed an issue with the "none-move" event, affected Crosshair plugin
  and "hover" event on canvas items
- Added an internationalization framework (see "Internationalization"
  chapter in the Ginga manual).  Not yet enabled for reference viewer
- Added button in Toolbar plugin to activate cmap (colormap) mode
- Added mode help; type 'h' in the viewer window when you are in a mode
  to display a help tab for that mode (reference viewer only)
- Better support for touchpad gestures in modes
- Better support for RGB files

  - Support additional types (ico/icns/tga/bmp)
  - RGB video files can be opened (with OpenCv loader) and examined with
    MultiDim plugin or naxis mode (video frames is treated as axis 3)

- Added PluginConfig plugin; allows configuration of all Ginga plugins
  graphically; can enable/disable, change menu categories, etc.
- Removed --profile and --debug command-line options
- Fix a number of issues with the help system to make it simpler and
  more robust; removed WBrowser plugin, handle URLs with Python webbrowser
  module
- Number of threads can be configured in general settings file
- Fixes to various examples for third-party package changes
  (particularly matplotlib backend examples)
- Fixes for event handler treatment of return boolean values

Ver 4.1.0 (2022-06-30)
======================
- change implementation of splash banner to a pop-up modal dialog
  with version string
- fixed menubar integration on Mac OS X
- fixed an issue with auto cuts saved parameters not being loaded
  correctly
- fixed an issue with certain auto cuts methods not getting enough
  samples when the image size is very small
- removed old, deprecated StandardPixelRenderer
- RGB mapping has been refactored to use a pipeline
- Removed deprecated preload feature
- Fix for focusing plugins that have no GUI
- Added feature to reset viewer attributes between images (can be
  used synergistically with the "remember" feature). See "Reset (Viewer)"
  and "Remember (Image)" settings in the "Preferences" plugin.
- Fixed bug with pg backend loading icons
- Pick plugin settings now has options to set the autozoom and autocuts
  settings for the "Image" and "Contour" viewers (see "plugin_Pick.cfg"
  file in .../ginga/examples/configs)
- Fixed an issue with readout of values under the cursor when an image
  is plotted at a non-zero origin

Ver 4.0.1 (2022-12-27)
======================
- fixed a DeprecationWarning with jupyterw back end
- fixed a bug for Toolbar plugin that prevented N-E and N-W orientation
  from working as well as contrast restore
- fixes a bug in exporting ginga canvas objects to astropy regions objects
  and the test suite for it

Ver 4.0.0 (2022-12-20)
======================
- fixed getattr functionality in Bunch
- removed the "mock" backend; use "pil" backend for similar purposes
- fixed a longstanding issue where events registered on a canvas could
  be masked by default key/cursor bindings (not associated with a mode).
  This meant, for example, that only certain keystrokes could be
  captured by an event handler registered on a ginga canvas, because any
  keystrokes that had a default binding would take precedence.
  Now such bindings are only executed if the event is not handled by any
  active canvas bindings.
- Removed the "Quick Mode" and "From Peak" options in the Pick plugin
  to simplify operation.
- Many deprecated camelcase (non-PEP8) methods were removed. Use the
  "snake-case" names instead.
- Fixed an issue with setting the scale manually in the Preferences plugin
- Fixed a bug that can cause an incorrect cropping of image when the window
  is resized
- Refactor modes from Bindings module into separate modules:

  - modes can now be written and understood as having a very similar
    structure to a plugin.
  - mode docstrings can be written and maintained better to document the
    modes and the code implementing a mode is much easier to understand
    since it is encapsulated rather than all mixed together in one huge
    file.

- Added an AutoLoad plugin that can monitor a folder for new files and
  load them.
- Fixed a bug in the Overlays plugin where the overlay value was
  reported as the value under the cursor rather than the data value
- Fixed an issue with loading RGB images with opencv-python
- Fixed an issue where manual cut levels changes weren't reflected in
  the Thumbs icon
- ScreenShot now correctly captures the background color of the viewer
- Fixed a DeprecationWarning related to use of entry points
- File loaders are now discoverable under the "ginga_loaders" entry point.
  Loaders can be registered for MIME types and a ``mime.types`` file can be
  added to your ``$HOME/.ginga`` to identify types by file extension.
- ColorMapPicker plugin can now be launched as a local or global plugin

Ver 3.4.0 (2022-06-28)
======================
- Added start_server option to RC plugin configuration; can configure
  whether ginga should start the remote control server when the plugin
  starts or not
- fixed an error with auto-orientation of RGB images loaded with OpenCv
- fixed a bug where get_channel_on_demand() would throw an error if the
  channel already exists
- fixed a bug in ingesting the metadata (header) of RGB images
- added support for backends pyqt6 and pyside6; removed support for
  pyqt4 and pyside
- fix for a bug in ICC profiling with temp file creation
- new option in Collage plugin to select more accurate (but slower)
  mosaicing using the 'warp' method
- fixed an issue with numpy floats and drawing lines and ploygons with
  the Qt backend
- add option for suppressing FITS verify warnings when opening files
  using astropy.io.fits
- worked around a bug in recent versions of aggdraw (for "agg" backend)
  that caused problems for drawing ellipses
- added ability to read and write astropy-regions shapes in the Drawing
  plugin

Ver 3.3.0 (2022-02-16)
======================
- Fixed an issue with image rotation when OpenCv is installed
- Removed support for OpenCL
- Fixed Crosshair plugin to update the plot when image changes in
  channel
- Fixed an issue where a thumbnail could be generated even if the
  channel was configured not to generate thumbs
- Fixed an issue where wcs_world2pix() was called instead of all_world2pix()
  if wcs_astropy was used.  This may have affected graphic overlays
  plotted in ra/dec instead of pixels.
- Closing the reference viewer now stops all plugins first
- Fix to RC plugin for better error handling if another process is using
  the port
- Fixed a bug where using the fitsio loader the primary header was not
  set correctly in some instances
- Additions to the "pg" backend to add functionality already in the Qt
  and Gtk backends
- Fixed a bug with writing FITS files when using fitsio wrapper
- Fixed a bug where creating a new workspace did not set the correct
  workspace type that was selected in the drop down menu
- Updated pg widgets web backend due to changes to Tornado asyncio handling
- Changes to 'histogram' and 'stddev' autocuts algorithms:
  
  - choice of sampling by grid now; useful for mosaics and collages
  - for previous parameter of usecrop=True, use sample=crop
    
- Moved loading of FITS HDUs from AstroImage to io_fits module,
  encapsulating the details of this file format into the module
  responsible for loading those files:

  - added loading of FITS tables via the fitsio package in io_fits
  - TableView can now view tables loaded with either astropy or fitsio
  - inherit_primary_header in general.cfg now defaults to True and
    actually controls the behavior of always saving the primary header
    if set to False

- Fixed a rounding bug in displaying sexagesimal formatted coordinates:

  - deprecated ginga.util.wcs.{raDegToString,decDegToString}
  - use ginga.util.wcs.{ra_deg_to_str,dec_deg_to_str} instead

- Fixed an issue where the Catalogs plugin would not start correctly if
  astroquery was not installed
- The keywords ``save_primary_header`` and ``inherit_primary_header`` in
  the ``AstroImage`` constructor are deprecated. Use these same keywords
  in ``AstroImage.load_hdu()`` or ``AstroImage.load_file()`` methods
  instead. Several other methods in ``AstroImage`` are deprecated as
  well; they were previously pending deprecation.
- Fixed an issue where image might not be redrawn properly if scale or
  pan is set directly via a viewer's settings object (not the usual case)

Ver 3.2.0 (2021-06-07)
======================
- Minimum supported Python version is now 3.7
- Fixed some numpy deprecation warnings with numpy 1.19.0
- Canvas shapes can now be copied
- Added an option to make a copy of existing shape in Drawing plugin
- Added an option to make a copy of existing cut in Cuts plugin
- Added new iqcalc_astropy module to handle FWHM fitting and source finding
  using astropy and photutils
- Added new calc_fwhm_lib configuration item to let Pick switch between
  iqcalc and iqcalc_astropy
- Fixed a bug where certain plots were not cleared in Pick plugin
- Removed support for matplotlib versions < 2.1
- Added bicubic and bilinear interpolation methods to OpenGL backend
- Fixed a bug where the FWHM labels in the plot didn't match report
  values in the Pick plugin
- Fixed a bug in gtk/cairo backend where paths were not drawn correctly
- Included a couple of additional bundled fonts to improve legibility of
  small text
- Fixed a bug in PixTable that reversed pixel indices on display
- Added box sum and median results to PixTable; also improved statistics
  display
- Fixed an issue for the Tk Ginga widget if PIL.ImageTk was not
  installed
- Changed splitter widget so that the "thumbs" have a visual indicator
- Fixed an issue with cursor warp in free panning with Gtk3 backend
- Fixed an issue where the cursor was not changed from the default
- Fixed Pick plugin to autozoom the pick and contour images
- Fixed an issue where Thumbs plugin might not show initial thumb(s)
  when main window is enlarged to certain sizes
- Added "orientation" setting to orientable plugins
- Enhancements to Histogram plugin: ability to click in plot to set low
  and high cuts levels, scroll plot to expand or contract cuts width
- Crosshair plugin enhanced to have fast X/Y cuts plot feature;
  cuts plot removed from Pick plugin
- Fixed an issue where the Pick plugin would not start due to a change
  to matplotlib canvas initialization
- Updates to Catalogs plugin:

  - new astronomical object lookup section for SIMBAD or NED
  - new ability to specify some astroquery catalog and image sources
    in the `plugins_Catalogs.cfg` configuration file
  - *API not compatible with previous releases, including configuration
    via `ginga_config.py`*
  
Ver 3.1.0 (2020-07-20)
======================
- Zoom and Pan plugins refactored. Now shows graphical overlays.
- Improved performance of rendering when flipping, swapping axes or
  rotating viewer.
- Fixed a bug where the display was not redrawn if an ICC profile was
  changed
- Fixed bugs relating to drawing XRange, YRange and Rectangle objects on
  rotated canvas
- Fixed a bug with fit image to window (zoom_fit) which was off by half
  a pixel
- Fixed an issue where an error message appears in the log if the scale
  is so small the image is invisible
- Fixed an issue where the readout under the cursor for value is
  reported for an empty row to the left and column below of pixels
- Removed dependence on astropy-helpers submodule.
- Fixed an issue where limits were not reset correctly if image being
  viewed is modified in place (and data array changes size)
- Fixed an issue with Mosaic plugin where images with a PC matrix were
  not always oriented correctly
- New Collage plugin offers an efficient alternative way to view mosaics
- Fix for a bug where using Zoom and PixTable at the same time can cause
  wrong results to be displayed in PixTable
- New ability to specify alternative Ginga home directories, with custom
  layouts and plugin configurations (--basedir option)
- Fix for a bug that caused a crash when closing the Help window with
  Qt/PySide backend

Ver 3.0.0 (2019-09-20)
======================
- Dropped Python 2 support. Ginga now requires Python 3.5 or later.
- Fixed an issue with some RGB images being viewed flipped
- Improved accuracy of Qt-based timers
- Pick plugin enhanced with option to center on found object; also
  default shape changed to a box rather than a rectangle
- Added support for ASDF and GWCS.
- Fixed drag-and-drop functionality in FBrowser plugin on Windows.
- Enabled HDU sorting via config file in MultiDim.
- Fixed a bug where display would get corrupted when adjusting
  interactive cuts or contrast on rotated image
- Improved smoothness and updates of Zoom plugin image
- Improved smoothness and updates when rotating or shifting color map
- Fixed broken banner
- Improved ``pip`` installation commands for different backends.
- Fixed a bug where identically named HDUs could not be loaded by MultiDim
- Fixed a bug where compressed HDUs could not be loaded by MultiDim
- Plugins with splitter type panels now remember their sizes when closed
- LineProfile plugin's default Y-axis label is now "Signal", to be more
  scientifically accurate.
- Simplified plugins Colorbar, Contents, Cursor, Errors, Header, Info,
  Log, Pan, and Thumbs plugins.  Made all of these restartable.
  Subclasses of these plugins may require refactoring in a couple of cases.
- Selecting item in FBrowser now populates its text box properly.
- Support opening all extensions of given extension name from
  a FITS file (e.g., ``filename.fits[SCI,*]``) from Ginga command
  line or FBrowser.
- New Downloads plugin for monitoring/managing URI downloads
- Supports PySide2 (alternative Qt5 backend)
- Added statistics line to Histogram plugin
- Removed support for gtk2, since it is not supported for Python 3
- new styles added for Point canvas type: circle, square, diamond,
  hexagon, uptriangle, downtriangle
- New file opener framework
- Text objects can be resized and rotated in edit mode on the canvas
- Added ellipse and box annulus types as Annulus2R canvas object
- Supports plotting DS9 regions via 2-way conversion between Ginga canvas
  types and Astropy regions

Ver 2.7.2 (2018-11-05)
======================
- Fix for linewidth attribute in shapes for AGG backend
- Fix for ellipse rotation in OpenCv backend
- Better text rendering for OpenCv backend (loadable fonts)
- enhancements to the Ruler plugin for reference viewer
- supports quick loading from astropy NDData (or subclassed) objects
- Support for scaling fonts on high-dpi displays
- Fixed a bug where adjusting autocuts parameters in Preferences would
  crash the Qt backend
- Fixed a bug that caused windows to disappear when changing workspace
  to MDI mode under Gtk3 backend
- Fixed a bug where local plugins were not properly closed when a
  channel is deleted
- Fixed a bug in which the ColorMapPlugin canvas was not scaled to the
  correct size
- Improvements to synchronous refresh feature to reduce jitter and
  increase frame rate
- Fix for navigating certain data cubes with MutltiDim plugin
- Added new percentage transform and coordinate mapper type (allow
  placement of objects as a percentage of the window size)
- Updates to Compass canvas type and Pan plugin
- Documentation improvements for writing plugins

Ver 2.7.1 (2018-07-09)
======================
- Fix for image rendering bug which shows last row and column of image
  being drawn twice
- Added option to "Compass" draw type to be in pixels (X/Y) or wcs (N/E)
- Changed Pan plugin to attempt to draw both kinds of compasses
- Log plugin enhanced to show lines logged before it was opened
- Info plugin adds convenience controls for "Follow New" and "Raise New"
- WCSMatch plugin enhanced to offer fine grained control over sync
- fixed an issue in Debian build that caused long start up times
- User can dynamically add scrollbars to channel viewers in Preferences
- Made Gtk backend default to 'gtk3'
  - "-t gtk" now invokes gtk3 instead of gtk2
  - choose "-t gtk2" if you want the gtk2 back end
- Fixed a bug with opening wildcard-type filespec from the command line
- Fixed an issue in Thumbs plugin with opening FITS tables from the
  command line
- Fixes for some keyboard focus (Gtk) and unintentional channel changes
  (Qt) when viewer is in MDI mode
- IRAF plugin moved to experimental folder
- Allow setting of initial channel list, local, global and disabled
  plugins from general configuration file
- Fix for a bug when using OpenCv acceleration on dtype('>f8') arrays
- Fixed a bug where colormap scale markers were sometimes not spaced
  wide enough
- Workaround for failed PDF build in RTD documentation

Ver 2.7.0 (2018-02-02)
======================
- Fix for gtk 4.0 (use "gtk3" backend, it works for 4.0)
- Fix for broken polygon containment test
- Addition of configurable zoom handlers for pan gestures
- Fix for some broken tests under python 2.7
- Update to mode handling via keyboard shortcuts

  - addition of a new "meta" mode used primarily for mode switching
  - most modes now initiated from meta mode, which frees up keys
    for other uses
  - see Ginga quick reference for details on how the new bindings work

- Efficiency update for Thumbs plugin when many thumbs are present
- Default for the save_layout option is now True, so the reference
  viewer will write out its layout state on exit and restore it on
  startup.  See documentation in the "customization" section of the
  manual.
- Plugins can now be organized by category and these categories are
  used to construct a hierarchical Operations menu
- Zoom and Header plugins are now not started by default
- Fix for "sortable" checkbox behavior on Header plugin
- Default keyboard mode type is now 'locked' (prev 'oneshot')
- Fixes for missing CSS file in installation script
- Less confusing behavior for workspace and toolbar arrow buttons

Ver 2.6.6 (2017-11-02)
======================
- Fix for broken sorting in Contents plugin in gtk backends
- Fix for resize bug in switching in and out of grid view in gtk
  backends
- Updated to have efficient support for gtk3

  - please install compatible pycairo from github.com/pygobject/pycairo
    if you get a "Not implemented yet" exception bubbling up from a
    method called cairo.ImageSurface.create_for_data()

- Addition of a "Quick Mode" to the Pick plugin--see documentation
- More consistent font handing between widgets and Ginga canvases
- Bug fix for importing some types of matplotlib color maps
- Add antialiasing for Qt back end
- Bug fixes and enhancements for Qt gestures
  - holding shift with pinch now keeps position under cursor
- New Jupyter notebooks back end based on ipywidgets
  - requirements: $ pip install ipyevents
  - see examples/jupyter-notebook/
- Fixes to various reference viewer plugins

Ver 2.6.5 (2017-07-31)
======================
- Coordinate transforms refactored for speed and code clarity
- Some canvas shapes refactored for better code reuse
- Allow max and min scale limits to be disabled (by None)
- Fixed a bug that prevented the reference viewer from resizing
  correctly with Qt back end
- Refactored WCS wrapper module for code clarity
- Set minimum astropy version requirement to 1.X
- Fixed a bug in NAXIS selection GUI (MultiDim plugin)
- Fixed MDI window resizing with Gtk back ends
- Fixed an error where zoom 100% button did not correctly zoom to 1:1 scale
- Several fixes for astropy 2.0 compatibility
- Fixed a bug in the FBrowser plugin when channel displaying a table
  and attempting to load a new file
- Fixed a bug when setting the pan position manually by wcs coordinates
- Updates for changes in PIL.ImageCms module
- Fix for window corruption on certain expose events
- New default bindings for touch pads and differentiation from wheel zoom

Ver 2.6.4 (2017-06-07)
======================
- Added new ScreenShot plugin to take PNG/JPEG snaps of the viewer
  window
- Enhancements to the Pick plugin

  - Added ability to make shapes besides rectangles for enclosing pick area.
    Masks out unwanted pixels.  Choose the shape in the Settings tab.
  - Changed behavior of pick log to only write the log when the user clicks
    the save button.
  - Changed the name of the save button to "Save as FITS table" to make it
    clear what is being written.
  - If "Show candidates" is selected in Settings, then ALL of the candidates
    are saved to the log.
  - Added documentation to the manual
  - Bug fix for error when changing radius

- Improvements to layout of Operations menu (plugin categories)
- Colorbar scale now placed below the color wedge and is more legible
- Bug fixes for LineProfile plugin
- Slit function for Cuts plugin can be enabled from GUI
- Bug fixes for Slit function
- Info plugin can now control new image cut/zoom/center settings
- Fixed an issue with the MultiDim plugin that could result in a hang
  with some back ends
- New canvas type for displaying WCS grid overlay and new WCSAxes plugin
  that uses it
- Bug fixes to scrolling via scrollbars and vert/horiz percentages
- Enhancements to the LineProfile plugin

  - several new shapes besides the standard point
  - plot multiple lines

Ver 2.6.3 (2017-03-30)
======================
- Fix for issue that stops ginga startup when loading externally
  distributed plugins that have errors
- Fix for an issue loading plugins from the command line when they
  are nested in a package
- Added bindings for moving +/- pixel delta in X or Y and centering on the
  pixel
- Fixes for some key mappings for tk, matplotlib and HTML5 canvas backends
- Fixes for IRAF plugin under python 3
- Fix for a bug using remote control (RC) plugin from python2 client to
  python 3 ginga
- Documentation updates

Ver 2.6.2 (2017-02-16)
======================
- Added some colormaps from ds9 that don't have equivalents in Ginga or
  matplotlib
- Fix for recognizing CompImage HDU type when using astropy.io.fits
- Add new experimental OpenGL back end
- Fixes for Tk back end on python 3
- You can now write separately distributed and installable plugins for
  the reference viewer that Ginga will find and load on startup
- Added --sep option to load command line files into separate channels
- New help screen feature available for plugins
- Lots of updates to documentation
- Fixed a stability issue with drag and dropping large number of files
  under Linux
- Fixes for python3 and several example programs
- Fix for interactive rotation bug under matplotlib back end

Ver 2.6.1 (2016-12-22)
======================
- Added a working MDI workspace for gtk2/gtk3.
- Added scrollbar frames.  See examples/qt/example1_qt.py for standalone
  widget.  Can be added to reference viewer by putting 'scrollbars = "on"'
  in your channel_Image.cfg preferences.
- Reorganized reference viewer files under "rv" folder.
- Improved Pick plugin: nicer contour plot, pick log uses table widget,
  pick log saved as a FITS table HDU
- Pick and Zoom plugins can now use a specific color map, rather than
  always using the same one as the channel window
- gtk3 reference viewer can now be resized smaller than the original
  layout (gtk2 still cannot)
- added ability to save the reference viewer size, layout and position
  on screen
- gtk MDI windows now remember their size and location when toggling
  workspace types
- Fixes for problems with pinch and scroll gestures with Qt5 backend
- Fixed a bug where scale changes between X and Y axes unexpectedly at
  extreme zoom levels
- Fixed a bug where cursor could get stuck on a pan cursor
- Added ability to define a cursor for any mode
- Added documented virtual methods to ImageView base class
- Added a workaround for a bug in early versions of Qt5 where excessive
  mouse motion events accumulate in the event queue

Ver 2.6.0 (2016-11-16)
======================
With release 2.6.0 we are moving to a new versioning scheme that makes
use of github tagged releases and a "dev" versioning scheme for updates
between releases.

This release includes many bugfixes and improvements, new canvas types
(XRange and YRange), a Command plugin, WCSMatch plugin, dynamically
configurable workspaces, OpenCv acceleration, an HTML5 backend and much
much more.

Ver 2.2.20160505170200
======================
Ginga has merged the astropy-helpers template.  This should make it more
compatible management-wise with other astropy-affiliated packages.

Ver 2.2.20150203025858
======================
Ginga drawing canvas objects now can specify points and radii in world
coordinates degrees and sexigesimal notation.

- default is still data coordinates
- can play with this from Drawing plugin in reference viewer

Ver 2.1.20141203011503
======================
Major updates to the drawing features of ginga:

- new canvas types including ellipses, boxes, triangles, paths, images
- objects are editable: press 'b' to go into edit mode to select and
  manipulate objects graphically (NOTE: 'b' binding is considered
  experimental for now--editing interface is still evolving)
- editing: scale, rotate, move; change: fill, alpha transparency, etc.
- editing features available in all versions of the widget
- updated Drawing plugin of reference viewer to make use of all this

Ver 2.0.20140905210415
======================
Updates to the core display and bindings classes:

- improvements to interactive rotation command--now resume rotation from
  current value and direction is relative to horizontal motion of mouse
- most keyboard modes are now locking and not oneshot (press to turn on,
  press again (or hit escape) to turn off
- additional mouse button functionality in modes (see quick reference)
- some changes to default keyboard bindings (see quick reference)
- changes to auto cuts parameters always result in a new autocut being
  done (instead of having to explicity perform the autocut)--users seem
  to expect this
- autocenter preference changed from True/False to on/override/off

Reference viewer only: new global plugin "Toolbar" provides GUI buttons
for many operations that previously had only keyboard bindings

Ver 2.0.20140811184717
======================
Codebase has been refactored to work with python3 via the "six" module.
Tests can now be run with py.test as well as nosetest.


Ver 2.0.20140626204441
======================
Support has been added for image overlays.  It's now possible to overlay
RGB images on top of the canvas.  The images scale, transform and rotate
wrt the canvas.


Ver 2.0.20140520035237
======================
Auto cut levels algorithms have been updated.  "zscale" has been
reinforced by using the module from the "numdisplay" package, which does
a fair sight closer to IRAF than the previous one Ginga was using.
Also, the algorithm "median" (median filtering) makes a comeback.  It's
now fast enough to include and produces more usable results.


Ver 2.0.20140417032430
======================
New interactive command to orient the image by WCS to North=Up.  The
default binding to 'o' creates left-handed orientation ('O' for
right-handed).  Added a command to rotate the image in 90 deg
increments.  Default binding to 'e' rotates by 90 deg ('E' for -90
deg).


Ver 2.0.20140412025038
======================
Major update for scale (mapping) algorithms

The scale mapping algorithms (for mapping data values during rendering)
havebeen completely refactored.  They are now separated from the RGBMap
class and are pluggable.  Furthermore I have redone them modeled after
the ds9 algorithms.

There are now eight algorithms available: linear, log, power, sqrt, squared,
asinh, sinh, histeq.  You can choose the mapping from the Preferences plugin
or cycle through them using the binding to the 's' key (Use 'S' to reset to
linear).  There is also a mouse wheel mapping than can be assigned to
this function if you customize your bindings.  It is not enabled by default.

The Preferences plugin has been updated to make the function a little
clearer, since there was some confusion also with the intensity map feature
that is also part of the final color mapping process.


Ver 2.0.20140114070809
======================

- The SAMP plugin has been updated to work with the new astropy.vo.samp
  module.
- The Catalogs plugin has been updated to allow the user to define the
  radius of the conesearch or image search by drawing a circle (as well as
  the previous option--a rectangle).

Ver 2.0.20131218034517
======================
The user interface mapping just got a bit easier to use.  Ginga now
provides a way to do most UI remapping just by placing a simple config
file in your ~/.ginga directory.  An example for ds9 users is in the
new "examples" folder.

Many simple examples were moved out of "scripts" and stored under
subdirectories (by GUI toolkit) in "examples".


Ver 2.0.20131201230846
======================
Ginga gets trackpad gestures!  The Qt rendering class gets support for
pinch and pan gestures:

* The pinch/rotate gesture works as expected on a Mac trackpad
* The pan gesture is not a two-finger pan but a "non-standard", Qt-specific
  one-finger pan.  These are experimental for now, but are enabled by
  default in this release.

Also in this release there has been a lot of updates to the
documentation.  The developer and internals sections in particular have
a lot of new material.


Ver 2.0.20131030190529
======================
The great renaming

I really dislike it when developers do this, so it pains me to do it now,
but I have performed a mass renaming of classes.  FitsImage ended up being
the View in the MVC way of doing things, yet it shared the same naming
style as the model classes AstroImage and PythonImage.  This would have
been the source of endless confusion to developers down the road.  Also,
PythonImage needed to get renamed to something more akin to what it
actually represents.

So the renaming went like this:

* FitsImage -> ImageView
* FitsImage{XYZ} -> ImageView{XYZ}
* PythonImage -> RGBImage

So we have:

* M: BaseImage, AstroImage, RGBImage
* V: ImageView{XYZ}
* C: Bindings, BindMap

I did this in the brand new 2.0 version so at least devs have a heads up
that things will not be backward compatible.

And I apologize in advance for any renaming and support issues this may
cause for you.  Fire up your editor of choice and do a query/replace of
"FitsImage" with "ImageView" and you should be good to go.


Ver 1.5-20131022230350
======================
Ginga gets a Matplotlib backend!

Ginga can now render to any Matplotlib FigureCanvas.  The performance using
this backend is not as fast as the others, but it is acceptable and opens
up huge opportunities for overplotting.

See scripts/example{1,2,3,4,5}_mpl.py

Also merges in bug fixes for recent changes to astropy, and support for
other python WCS packages such as kapteyn and astLib.


Ver 1.5-20130923184124
======================

Efficiency improvements
-----------------------
Efforts to improve speed of entire rendering pipeline and widget
specific redrawing

* Decent improvements, Ginga can now render HD video (no sound) at 30
  FPS on older hardware (see scripts/example1_video.py).  This
  translates to a slightly speedier feel overall for many operations
  viewing regular scientific files.
* Fixed a bug that gave an error message of
  Callback.py:83 (make_callback) | Error making callback 'field-info':
  'Readout' object has no attribute 'fitsimage'

* Version bump


Ver 1.4.20130718005402
======================

New Agg backend
---------------
There is now an Agg rendering version of the ImageView object.

* uses the python "aggdraw" module for drawing; get it here  -->
  https://github.com/ejeschke/aggdraw
* this will make it easy to support all kinds of surfaces because the
  graphics drawing code does not have to be replicated for each
  toolkit
* see example code in /scripts/example1_agg_gtk.py
* currently not needed for Gtk, Qt versions of the object

New Tk backend
--------------
There is now a Tk rendering version of the ImageView object.

* see ginga.tkw.ImageViewTk
* renders on a Tk canvas
* see example code in /scripts/example{1,2}_tk.py
* you will need the aggdraw module (see above) to use it

AutoCuts
--------

* the ginga.AutoCuts module has been refactored into individual classes
  for each algorithm
* The Preferences plugin for ginga now exposes all of the parameters
    used for each cut levels algorithm and will save them

Etc
---

* additions to the manual (still incomplete, but coming along)
* lots of docstrings for methods added (sphinx API doc coming)
* many colors added to the color drawing example programs
* WhatsNew.txt file added
