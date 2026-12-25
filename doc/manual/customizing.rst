.. _ch-customization:

+++++++++++++++++
Customizing Ginga
+++++++++++++++++
One of the primary guiding concepts behind the Ginga project is to
provide convenient ways to build custom viewers.  The reference viewer
embodies this concept through the use of a flexible layout engine and
the use of plugins to implement all the major user interface features.
By modifying or replacing the layout and adding, subclassing or removing
plugins you can completely change the look, feel and operation of the
reference viewer.

This chapter explains how you can customize the Ginga reference viewer
in various ways, as a user or a developer.

=====================
Configuration Options
=====================

Ginga examines a configuration directory on startup to check for any
configuration files or customization of the default behavior.

.. note:: The configuration area is determined first by examining the
          command line option ``--basedir``. If that is not set, then
          the environment variable ``GINGA_HOME`` is checked.  If that
          is not set, then ``$HOME/.ginga`` (Mac OS X, Linux) or
          ``$HOMEDRIVE:$HOMEPATH\\.ginga`` (Windows) will be used.

Examples of the types of configuration files with comments describing the
effects of the parameters can be found in
``.../ginga/examples/configs``.

The config files that end in ``.cfg`` use a stripped down Pythonic
format consisting of comments, blank lines and ``keyword = value`` pairs,
where values are specified using Python literal syntax.  A value can go
on over several lines (e.g. a long list).  A file can be divided into
sections, each starting with a heading line of its name in square
brackets, as in TOML (e.g. ``[ginga_image]``); the settings before the
first heading are those of the file as a whole.

When Ginga saves a config file that it has read (e.g. with the "Save"
button of the "Preferences" plugin), it keeps the comments and the order
of the file: each setting keeps the comment lines above it, and the text
of its value as you wrote it, unless the value has changed (a changed
value is written on one line).  The settings that aren't in the file yet
are added at the end of their section, and new sections at the end of
the file.  A comment can also follow a value on its line (e.g.
``zoom_rate = 1.4  # a comment``), but it is kept only while the value
doesn't change.

General Config Files
--------------------
There is general top-level configuration file ``general.cfg`` in the
configuration area.  You can find an example in the examples area
described above.  Many of its settings can also be set for one run of the
reference viewer with a command-line option; see :ref:`ch-commandline`.
               
.. _sec-bindings:

Binding Config File
-------------------

One configuration file that many users will be interested in is the one
controlling how keyboard and mouse/touch bindings are assigned.  This is
handled by the configuration file ``bindings.cfg``.  Several examples
are stored in ``.../ginga/examples/bindings``, including an example for
users familiar with the ds9 mouse controls, and an example for users
using a touchpad without a mouse (pinch zoom and scroll panning).
Simply copy the appropriate file to your Ginga settings area as
``bindings.cfg``.


Plugin Config Files
-------------------

Many of the plugins have their own configuration file, with preferences
that are only changed via that file.  You can copy an example
configuration file to your Ginga settings area and change the settings
to your liking.

Here is an example of a plugin configuration file for the ``Ruler``
plugin:

.. literalinclude:: ../../ginga/examples/configs/plugin_Ruler.cfg
    :language: python

Usually it is sufficient to simply close the plugin and open it again to
pick up any settings changes, but some changes may require a viewer
restart to take effect.

Channel Config Files
--------------------

Channels also use configuration files to store many different settings
for the channel viewer windows.  When a channel is created, the
reference viewer looks to see if there is a configuration file for that
channel in the configuration area; if so, the settings therein are used
to configure it.  If not, the settings for the generic startup channel
"Image" are used to configure the new channel.  The "Preferences" plugin
can be used to set many of the channel settings.  If you set these for
the "Image" channel and use the "Save" button, other channels will
inherit them.  You can also manually copy the example file from
``.../ginga/examples/configs/channel_Image.cfg`` to your configuration
area and edit it if you prefer.

The settings of a channel are in sections:

* ``[channel]``: the settings of the channel itself, e.g. the number of
  images it keeps in memory (``numImages``), its ``sort_order``, and
  whether it shows (``switchnew``) and makes thumbnails of
  (``genthumb``) the images added to it.
* ``[ginga_image]``: the settings of its image viewer, e.g. the color
  map, the cut levels and the zoom.
* ``[ginga_plot]`` and ``[ginga_table]``: the settings of its plot and
  table viewers (which a channel makes when it is first given a plot or
  a table).

For example::

    [channel]
    numImages = 10
    sort_order = 'alpha'

    [ginga_image]
    color_map = 'heat'
    autocuts = 'override'

    [ginga_table]
    color_alternate_rows = True

Files saved by older versions of Ginga have all the settings at the top,
without headings.  They are still read: each setting goes to the
section of the part of the channel that uses it, and the file is saved
with the sections the next time it is saved (e.g. with the "Save"
button of "Preferences").  Each setting moves to its section with the
comment lines above it (a comment heading a group of settings goes with
the first of them).  A setting that no part of the channel uses stays at
the top.  Older versions of Ginga can't read a file with
sections.

.. note:: For plugin writers: the settings of a channel are
          ``channel.settings`` (`~ginga.misc.Settings.SettingGroup`);
          ``channel.channel_settings`` is its ``[channel]`` section, and
          ``viewer.get_settings()`` the section of a viewer (named by
          the ``settings_section`` attribute of its class).  A setting
          that a section doesn't have is still looked for in the other
          sections, so code that gets (or sets) e.g. ``numImages`` from
          the settings of the image viewer keeps working, but it should
          use the section the setting is in.

.. _sec-workspaceconfig:

======================
Customizing the Layout
======================

Ginga has a flexible table-driven layout scheme for dynamically creating
workspaces and mapping the available plugins to workspaces.  This layout
can be specified with a JSON structure (`layout.json`) in the configuration
area.  If there is no file initially, Ginga will use the built in
default layout.  Ginga will will update its window size, position and
some layout information to the layout file when the program is closed,
creating a new custom layout.  Upon a subsequent startup Ginga will
attempt to restore the window to the saved configuration.

.. note:: The name of the layout file is set in the general
          configuration file (``general.cfg``) as the value for
          ``layout_file`` ("layout.json" by default).

.. note:: If you don't want Ginga to remember your changes to the window
          size or position, you can add the option ``save_layout =
          False`` to your general configuration file. Ginga will still
          read the layout from the file (if it exists--otherwise it will
          use the default, built-in layout), but will not update it when
          closing.

.. note:: Invoking the program with the ``--norestore`` option
          prevents it from reading the saved layout file, and forces use
          of the internal default layout table.  This may be needed in
          some cases when the layout changes in an incompatible way
          between when the program was last stopped and when it was
          started again.  For example, since Ginga 5.1 the menu bar is
          a plugin, which needs a workspace named "menubar": with a layout
          saved by an earlier version, Ginga starts without its menus.
          Remove the saved layout file (or add the workspace to it; see
          below) to fix this.

Format of the Layout Table
--------------------------

The table consists of a list containing nested lists.  Each list
represents a container or a non-container endpoint, and has the
following format:

.. code-block:: python

    [type  config-dict  optional-content0 ... optional-contentN]


The first item in a list indicates the type of the container or object
to be constructed.  The following types are available:

* ``seq``: a sequence of top-level windows: each of its content items is
  placed in a window of its own.
* ``top``: a single top-level window, holding one content item.
* ``dialog``: a dialog window (there must be a top-level window made
  before it, to be its parent).
* ``hpanel``: a horizontal panel of containers, with handles to size them
  (with a single content item, a plain container without handles)
* ``vpanel``: a vertical panel of containers, with handles to size them
  (likewise)
* ``hbox``: a horizontal panel of containers of fixed size
* ``vbox``: a vertical panel of containers of fixed size
* ``scrollable``: a scrolled area, holding one content item
* ``ws``: a workspace that allows a plugin or a channel viewer to be
  loaded into it. A workspace can be configured in four ways: as a
  tabbed notebook (``wstype="tabs"``), as a stack (``wstype="stack"``), as
  an MDI (Multiple Document Interface, ``wstype="mdi"``) or a grid
  (``wstype="grid"``).
* ``widget``: a widget made by the program, which is its content item.
  This can only be used in a layout table given in Python (see
  :ref:`ch-dev-desktop`), not in a layout file.

In every case the second item in the sublist is a dictionary that
provides some optional parameters that modify the characteristics of the
widget.  If there is no need to override the default parameters the
dictionary can simply be empty.  All types of containers honor the
following parameters in this ``dict``:

* ``width``: can specify a desired width in pixels for the container.
* ``height``: can specify a desired height in pixels for the container.
* ``name``: specifies a mapping of a name to the created container
  widget.  The name is important especially for workspaces, as they may
  be referred to as an output destination when registering plugins.

Some types honor other parameters:

* ``xpos``, ``ypos``: the position of the window, for ``seq`` (the
  position of its windows), ``top`` and ``dialog``.
* ``sizes``: for ``hpanel`` and ``vpanel``, a list of the sizes of the
  panes in pixels, one for each content item; if it is not given, the
  ``width`` (or ``height``) of each content item is used.
* ``spacing`` and ``border_width``: for ``hbox`` and ``vbox``, the
  spacing between the content items and the width of the border around
  them, in pixels.
* ``title``: for ``ws`` and ``widget``, a title to show in a frame around
  it.

A workspace (``ws``) also honors these parameters:

* ``wstype``: the type of the workspace, as described above (``"tabs"`` by
  default).  It can be changed by the user if the workspace has a
  toolbar.
* ``default``: if ``True``, new channels are created in this workspace.
* ``group``: a number (1 by default).  Tabs can only be dragged between
  workspaces of the same group.  The workspaces that hold channels are in
  group 1.
* ``use_toolbar``: if ``True``, the workspace has a toolbar, with a menu,
  a selector of the workspace type and, for workspaces of group 1, buttons
  to switch between, add and delete channels.  ``False`` by default.
* ``tabpos``: where the tabs of a ``"tabs"`` workspace are shown:
  ``"top"`` (the default), ``"bottom"``, ``"left"`` or ``"right"``.
* ``show_tabs``: if ``False``, a ``"tabs"`` workspace is made a
  ``"stack"`` instead.
* ``movable``: if ``True``, the tabs of a ``"tabs"`` workspace can be
  dragged to another ``movable`` workspace of the same group.
* ``detachable``: if ``True``, a tab of a ``"tabs"`` workspace can be
  dragged out of the program's windows, into a new window of its own.
  Ginga takes the ``movable`` and ``detachable`` parameters of a
  workspace that is also in its built-in layout from that layout, not
  from the layout file.

When Ginga saves the layout, it adds to the parameters the sizes and
positions it records, and for each workspace a ``child_attribs`` entry
with the titles, positions and sizes of its tabs (e.g. of MDI windows),
so that they are restored at the next startup.  It may also add a
``"__bunch__": true`` entry, which marks the type of the ``dict`` in the
file.  None of these are needed in a layout written by hand.

The optional third and following items in a list are specifications for
nested content.  The format for nested content depends on the type of the
container:

* ``hpanel`` and ``vpanel`` types expect the nested content items to be
  lists, as described above.
* ``seq``, ``top``, ``dialog``, ``hbox`` and ``vbox`` content items can be
  lists (as described above) or ``dict`` s.  A ``vbox``, ``top`` or
  ``dialog`` ``dict`` should have a ``row`` value, and an ``hbox`` or
  ``seq`` ``dict`` a ``col`` value; the ``row`` and ``col`` values should
  be lists as described above.  In an ``hbox``, a ``vbox`` or a
  ``dialog``, the ``dict`` can also have a ``stretch`` value (an ``hbox``
  or a ``vbox`` also takes one from the config-dict of a content item given
  as a list),
  which tells how the extra space in the container is shared: an item
  with a ``stretch`` of 0 keeps its size, and the extra space is shared
  among the items with a larger ``stretch``, in proportion to it.
* The ``ws`` (workspace) type takes one optional content item, which
  should be a sublist containing 2-item lists (or tuples) with the format
  ``(name, content)``, where ``content`` is a list as described above.  The
  ``name`` is used to identify each content item in the way appropriate
  for the workspace type, whether that is a notebook tab, MDI window
  titlebar, etc.

Here is the standard layout (JSON format), as an example:

.. literalinclude:: ../../ginga/examples/layouts/standard/layout.json
    :language: json
    :caption: The standard layout

In the above example, we define a top-level window consisting of a vbox
(named "top") with 4 layers: a workspace for the menu bar ("menubar"), an
hpanel ("hpnl"), a workspace ("toolbar") and an hbox ("status").  The main
horizontal panel ("hpnl") has three containers: a workspace ("left"), a
vbox ("main") and a workspace ("right").  The "left" workspace is
pre-populated with an "Info" tab containing a vertical panel of two
workspaces: "uleft" and "lleft" (upper and lower left).  The "right"
workspace is pre-populated with a "Dialogs" tab containing an empty
workspace.  The "main" vbox is configured with four rows of workspaces:
"channels", "cbar", "readout" and "operations".

.. note:: The workspace that has as a configuration option ``default:
          True`` (in this example, "channels") will be used as the
          default workspace where new channels should be created.

.. note:: The plugins distributed with Ginga expect the workspaces of the
          standard layout, by name: e.g. the menu bar is shown in the
          "menubar" workspace, the color bar in "cbar" and the toolbar in
          "toolbar".  A layout that leaves out one of them must also
          leave out (or place elsewhere; see below) the plugins that use
          it.


.. _sec-pluginconfig:

==============================
Customizing the set of plugins
==============================

Using general.cfg
-----------------

You can add or remove plugins loaded using the ``general.cfg``
configuration file in the configuration directory (see note above under
"Configuration Options").  This file has several settings that you can
use:

* ``local_plugins`` is a string of comma-separated local-type plugin
  names that should be loaded (see "Custom plugin directory" below).
  These will be loaded *in addition* to the default set of local plugins.
  (Example: ``local_plugins = "ExposureCalc"``)
  This is overridden by the ``--plugins`` option on the ginga command
  line, if used.
* ``global_plugins`` is a string of comma-separated global-type plugin
  names that should be loaded (see "Custom plugin directory" below).
  These will be loaded *in addition* to the default set of global plugins.
  (Example: ``global_plugins = "ObservationControl"``)
  This is overridden by the ``--modules`` option on the ginga command
  line, if used.
* ``disable_plugins`` is a string of comma-separated plugin names that
  should *not* be loaded, and these can include bundled plugins of either
  local or global type.
  (Example: ``disable_plugins = "SAMP,Compose,Catalogs"``)
  This is overridden by the ``--disable-plugins`` option on the ginga
  command line, if used.


Custom plugin directory
-----------------------

If there is a ``plugins`` directory in the configuration area, it is added
to the ``PYTHONPATH`` for the purpose of loading plugins.  You can put
plugin modules in this directory, and then use the ``local_plugins`` or
``global_plugins`` options in ``general.cfg`` or the ginga command line
(see above) to automatically load them.

Plugin configuration file
-------------------------

In the configuration directory, the presence of a file ``plugins.yml``
will augment the built-in configuration of plugins.  The file format is
a YAML array containing dict-like objects, each of which configures a
plugin. Example::

    - category: Analysis
      enabled: true
      hidden: false
      module: Crosshair
      name: Crosshair
      ptype: local
      start: false
      workspace: left
    ...
    

.. note:: This file is most easily created using the ``PluginConfig``
          plugin, which is a plugin that can be invoked to configure the
          overall set of plugins.  It writes this file when you click the
          "Save" button using the plugin UI.  Using this plugin you can
          easily set the ``enabled`` attribute to ``False`` for any plugins
          you wish to disable.


.. important:: Some plugins, like ``Operations``, when disabled, may result
               in inconvenient or difficult UI experience.  If you run into
               difficulty, simply remove the ``$HOME/.ginga/plugins.yml``
               file to restore the default plugin configuration.


The keys for each object are defined as follows:

* ``module``: The name of the module in the ``$PYTHONPATH`` containing
  the plugin.
* ``class``: if present, indicates the name of the class within the
  module that denotes the plugin (if not present the class is assumed
  to be named identically to the module).
* ``name``: the name that the plugin should appear as when opened in a
  workspace (usually as a tab, but it depends on the type of
  workspace). Often the same name as the class, but can be different.
  If not present, defaults to the class or module name of the plugin.
* ``workspace``: the name of the workspace defined in the layout file
  (or default layout) where the plugin should be started (see section
  below on workspace customization).
* ``start``: ``true`` if the module is of the global type and should
  be started at program startup. Defaults to ``false``. Ignored if the
  plugin type is "local".
* ``hidden``: ``true`` if the plugin should be hidden from the
  "Operation" and "Plugins" menus. Often paired with ``hidden`` being
  ``true`` for plugins that are considered to be a necessary part of
  continuous operation from program startup to shutdown. Defaults to
  ``false``. 
* ``category``: an arbitrary organizational name under which plugins
  are organized in the ``Operation`` and ``Plugins`` menus.
* ``menu``: a name for how the plugin should appear under the category
  in the menu structure.  The convention is to append "[G]" if it is
  a global plugin.
* ``tab``: a name for how the plugin should appear when opened in a
  workspace (usually a tabbed widget or MDI window). This will default
  to the plugin name if omitted.
* ``ptype``: either "local" or "global", depending on whether the
  plugin is a local or global one.
* ``optray``: to prevent a control icon from appearing in the
  ``Operations`` plugin manager tray specify ``false``.  The default for
  non-hidden plugins is ``true`` and for hidden plugins ``false``.
* ``enabled``: ``false`` to disable the plugin from being loaded.
    

===============================
Customizing the set of channels
===============================

Using general.cfg
-----------------

You can customize channel options using the ``general.cfg`` configuration
file in the configuration directory (see note above under
"Configuration Options").  This file has several settings that you can
use:

* You can customize the default set of channels that Ginga will create
  on startup using the ``channels`` setting.  Simply set it to a comma
  separated string of channels that should be created.
  (Example: ``channels = "Incoming,Work,Processed"``)
  This is overridden by the ``--channels`` option on the ginga command
  line, if used.
* You can set the default prefix used to create additional channels
  using the ``channel_prefix`` setting.
  (Example: ``channel_prefix = "FITS"``)


.. _sec-custom-colormaps:

==========================
Adding your own color maps
==========================

The reference viewer adds the color maps it finds in the ``colormaps``
folder of the configuration directory (``$HOME/.ginga/colormaps``, unless
it is changed with ``$GINGA_HOME`` or ``--basedir``) when it starts.  They
are then listed with the other color maps, e.g. by the ``ColorMapPicker``
plugin, and can be chosen for a channel like any other.

The folder can hold any number of files, which are read in the order of
their names.  The format of a file is given by the suffix of its name:

* ``.yml`` or ``.yaml``: one or more color maps, in the format described
  below.
* ``.sao``: an SAOImageDS9 color map, of control points for each of red,
  green and blue.
* ``.lut``: an SAOImageDS9 lookup table, of a line ``r g b`` for each
  color, with values from 0 to 1 (or from 0 to 255).

A ``.sao`` or ``.lut`` color map is named after its file: ``mymap.sao``
adds the color map ``mymap``.  Other files in the folder are ignored.  A
color map that has the name of one that is already there (e.g. one of
the built-in color maps) replaces it.  A file with an error in it is
skipped, with an error in the log saying what is wrong.

The YAML format
---------------

A YAML file has a list of color maps; a file with just one color map can
also hold it on its own, without the list.  Each color map has a
``name`` and is given in one of these ways (they are the ones of the
``matplotlib`` color maps, see `Creating Colormaps in Matplotlib
<https://matplotlib.org/stable/users/explain/colors/colormap-manipulation.html>`_)::

    # a list of colors, evenly spread, interpolated between them
    - name: sunset
      colors: [black, '#7a0177', [1.0, 0.5, 0.0], white]

    # colors at the positions given by "nodes"
    - name: fire
      nodes: [0.0, 0.3, 0.7, 1.0]
      colors: [black, red, yellow, white]

    # colors shown as bands of the same width (like matplotlib's
    # ListedColormap), e.g. a palette of a few colors
    - name: five_bands
      colors: ['#5B1A18', '#FD6467', '#C7A9B7', '#F1BB7B', '#D67236']
      interpolate: false

    # control points for each of red, green and blue
    - name: my_heat
      description: like the "heat" color map
      red:   [[0, 0], [0.34, 1], [1, 1]]
      green: [[0, 0], [1, 1]]
      blue:  [[0, 0], [0.65, 0], [0.98, 1], [1, 1]]

* A color is a name (e.g. ``red``, ``darkorange``), a ``'#rrggbb'``
  string, or a list ``[r, g, b]`` of numbers from 0 to 1.  (A string
  that starts with ``#`` must be quoted in YAML.)
* A list of colors needs at least two colors.  ``nodes``, if given, has
  a position from 0 to 1 for each color: it starts at 0, ends at 1 and
  never decreases.
* Each of ``red``, ``green`` and ``blue`` is a list of points ``[x, y]``,
  with ``x`` and ``y`` from 0 to 1, and ``x`` going from 0 to 1 without
  decreasing.  The value goes linearly from each point to the next.  A
  point can also be ``[x, y0, y1]``: the value then jumps at ``x``, from
  ``y0`` to ``y1`` (as in the ``segmentdata`` of matplotlib's
  ``LinearSegmentedColormap``).
* ``description`` is optional, for your own notes.

If a channel was set to a color map that is no longer there (e.g. its
file was removed), it uses ``gray`` instead, with a warning in the log.

Programs that use Ginga can add color maps from files with
``ginga.cmap.load_cmaps(path)`` or ``ginga.cmap.load_cmaps_dir(dirpath)``.
A ``matplotlib`` color map can be added with
``ginga.cmap.add_matplotlib_cmap(cm, name=name)``, e.g. in the
``pre_gui_config()`` function of a ``ginga_config`` file (see below).

====================================
Exploring the example custom layouts
====================================

In the "examples/layouts" directory distributed with the source code, you
can experiment with some example layouts using the ``--basedir`` command
line option::

    ginga --basedir=your/path/to/Ginga/ginga/examples/layouts/ds9ish


There is an example for the "standard" layout, a "ds9ish" layout and a
"twofer" layout.

====================================================================
Customizing the Reference Viewer (with Python) During Initialization
====================================================================

For the ultimate flexibility, the reference viewer can be customized
during viewer initialization using a Python module called ``ginga_config``,
which can be anywhere in the user's Python import path, including in the
Ginga configuration folder described above.

.. important:: Using this file may override or interfere with some other
               methods of configuration during startup.  We recommend that
               you use this as a "last resort" to customizing the reference
               viewer (think of it similar to "monkey patching").


Specifically, this file will be imported and two methods will be run if
defined: ``pre_gui_config(ginga_shell)`` and
``post_gui_config(ginga_shell)``.
The parameter to each function is the main viewer shell.  These functions
can be used to define a different viewer layout, add or remove plugins,
add menu entries, add custom image or star catalogs, etc.  We will refer
back to these functions in the sections below.

Workspace configuration
-----------------------

You can create a layout table (as described above in "Customizing the
Workspace") as a Python data structure, and then replace the default
layout table in the ``pre_gui_config()`` method described above::

    my_layout = [
                  ...
                 ]

    def pre_gui_config(ginga_shell):
        ...

        ginga_shell.set_layout(my_layout)

If done in the ``pre_gui_config()`` method (as shown) the new layout will
be the one that is used when the GUI is constructed.  You might do this
if you want to make a radical change to the layout, or specify the layout
as a Python data structure rather than using a JSON layout file.
See the default layout in ``~ginga.rv.main`` as an example.

Start Plugins and Create Channels
---------------------------------

You can create channels using the
``post_gui_config()`` method.

A plugin can be started automatically in ``post_gui_config()`` using the
``start_global_plugin()`` or ``start_local_plugin()`` methods, as appropriate::

    def post_gui_config(ginga_shell):
        # Auto start global plugins
        ginga_shell.start_global_plugin('Zoom')
        ginga_shell.start_global_plugin('Header')

        # Auto start local plugin
        ginga_shell.add_channel('Image')
        ginga_shell.start_local_plugin('Image', 'Histogram', None)


Adding Plugins
==============

A plugin can be added to the reference viewer in ``pre_gui_config()``
using the ``add_plugin()`` method with a specification ("spec") for
the plugin::

    from ginga.misc.Bunch import Bunch

    def pre_gui_config(ginga_shell):
        ...

        spec = Bunch(module='DQCheck', klass='DQCheck', workspace='dialogs',
                     category='Utils', ptype='local')
        ginga_shell.add_plugin(spec)

The above call would try to load a local plugin called "DQCheck" from a
module called "DQCheck".  When invoked from the Operations menu it would
occupy a spot in the "dialogs" workspace (see layout discussion above).


==============================
Making a Custom Startup Script
==============================

For more permanent customization you can make a custom startup script to
make the same reference viewer configuration available without relying on
a custom set of startup files or the ``ginga_config`` module.  To do this
we make use of the `~ginga.rv.main` module:

.. code-block:: python

    #! /usr/bin/env python3
    #
    import sys
    from argparse import ArgumentParser

    from ginga.rv.main import ReferenceViewer

    # define your custom layout 
    my_layout = [ ... ]

    # define your custom plugin list
    plugins = [ ... ]

    if __name__ == "__main__":
        viewer = ReferenceViewer(layout=my_layout)
        # add plugins
        for spec in plugins:
            viewer.add_plugin(spec)

        argprs = ArgumentParser(description="Run my custom viewer.")
        viewer.add_default_options(argprs)
        (options, args) = argprs.parse_known_args(sys.argv[1:])

        viewer.main(options, args)

Another example, where we want to make a custom application name, but use
the same layout as the stock reference viewer, use a customized set of the
default plugins and add some custom command line options:

.. code-block:: python

    #! /usr/bin/env python3
    #
    import sys
    from argparse import ArgumentParser
    
    from ginga.rv.main import ReferenceViewer
    
    # plugins I want to add--see contents examples in ginga.rv.main
    my_plugins = []
    
    if __name__ == "__main__":
        # my apps name (customization will be read out of $HOME/.<appname>
        appname = "myviewer"
        initial_channels = ['Mychan']
    
        viewer = ReferenceViewer(appname=appname, channels=initial_channels)
    
        # global Ginga plugins we don't want to load
        nixed_global_plugins = ['History']
        # local Ginga plugins we don't want to load
        nixed_local_plugins = ['PixTable']
    
        # add default plugins, except those we don't want
        viewer.add_default_plugins(except_global=nixed_global_plugins,
                                   except_local=nixed_local_plugins)
        # add my custom plugins
        for spec in my_plugins:
            viewer.add_plugin(spec)
    
        argprs = ArgumentParser(description="Run my custom viewer.")
        viewer.add_default_options(argprs)
    
        # add extra custom startup parameters to `argprs` here
        # argprs.add_argument(...)
    
        # parse args
        (options, args) = argprs.parse_known_args(sys.argv[1:])
    
        # do something with custom parameters
    
        # start the viewer
        viewer.main(options, args)

You can use this technique to build a custom viewer with your own plugins
and the startup script distributed in your own installable package.
