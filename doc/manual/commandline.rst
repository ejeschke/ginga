.. _ch-commandline:

++++++++++++++++++++++
Command-line Reference
++++++++++++++++++++++

.. program:: ginga

This chapter describes how to start the reference viewer from the command
line, and the options it accepts.

The reference viewer is started with the ``ginga`` command::

    ginga [options] [file ...]

``ginga --help`` prints a short summary of the options, and
``ginga --version`` prints the version of Ginga.

==================
Files and URLs
==================
Any argument that is not an option is taken as a file or URL to load.
All of them are loaded into the first channel, unless :option:`--sep` is
given.

A FITS extension (HDU) can be chosen by adding it in brackets to the end of
the name, as its index, its name, or its name and version::

    ginga image.fits[1]
    ginga "image.fits[SCI]"
    ginga "image.fits[SCI,2]"

Without one, the first extension that holds an image is loaded.

Wildcards are expanded by the shell as usual.  A wildcard followed by an
extension in brackets cannot be expanded by most shells, so put it in quotes
and the viewer expands it::

    ginga "*.fits[1]"

A URL (``http://``, ``https://``, ...) is downloaded before it is loaded, and
``file://`` URLs name local files::

    ginga https://example.com/data/image.fits

==========================
Options and general.cfg
==========================
Most of the options override, for one run of the viewer, a setting of the
general configuration file ``general.cfg`` in the configuration area (see
:ref:`ch-customization`).  The setting is listed with each option below.  A
setting that you want every time can be put in ``general.cfg`` instead of
being given on the command line; the files in ``ginga/examples/configs``
describe all of the settings.

Options that take a list of names (such as :option:`--plugins`) take them
separated by commas, without spaces.


===================================
Configuration and the main window
===================================

.. option:: --basedir NAME

   Use the directory ``NAME`` as the configuration area, instead of
   the directory named by the ``GINGA_HOME`` environment variable or
   ``$HOME/.ginga``.  This is where ``general.cfg``, the other
   configuration files and the saved window layout are kept.

.. option:: --norestore

   Don't restore the window layout saved by a previous run; use the default
   layout.  Setting: ``ignore_saved_layout``.

.. option:: --nosplash

   Don't show the startup banner.  The banner is shown on the first run, and
   on later runs if the setting ``showBanner`` is ``True``; it is only shown
   when no files are given on the command line.  Setting: ``showBanner``.

.. option:: -g GEOM, --geometry GEOM

   Set the size and/or position of the main window, given as ``WxH``,
   ``+X+Y`` or ``WxH+X+Y`` in pixels, e.g., ``-g 1400x1000+0+0``.
   Setting: ``geometry``.

.. option:: --display HOST:N

   Show the viewer on the X display ``HOST:N``, by setting the ``DISPLAY``
   environment variable.  Only used with an X11 window system.

====================
Channels and images
====================

.. option:: -c CHANNELS, --channels CHANNELS

   Create the channels named in the list ``CHANNELS`` at startup, e.g.,
   ``-c Image,Raw``.  The default is one channel, named ``Image``.
   Setting: ``channels``.

.. option:: --sep

   Load each file given on the command line into a channel of its own: the
   first files go into the channels created at startup, and a new channel
   is created for each file after those.  Setting: ``separate_channels``.

.. option:: --bufsize NUM

   Keep up to ``NUM`` images in memory in each channel (default: 10).  The
   preferences of a channel can set a different number for it.
   Setting: ``numImages``.

.. option:: --memlimit MB

   Keep at most ``MB`` megabytes of images in memory in each channel; when
   they use more, the oldest are dropped from memory, but never the newest
   one (default: 0, no limit).  Data read directly from a FITS file
   (memory-mapped) is not counted.  Both this and :option:`--bufsize`
   apply, and the preferences of a channel can set a different limit for
   it.  Setting: ``memoryLimitMB``.

========
Plugins
========
Plugins are named by the name of their module, e.g., ``Pick``.  A plugin
that is not distributed with Ginga, or one in a package, is named as
``package.Module``; the package must be importable (e.g., on the
``PYTHONPATH``).  See :ref:`sec-pluginconfig` for other ways of choosing
the plugins.

.. option:: --modules NAMES

   Load and start the global plugins in the list ``NAMES``, e.g.,
   ``--modules=RC,SAMP``.  Setting: ``global_plugins``.

.. option:: --plugins NAMES

   Load the local plugins in the list ``NAMES``, so that they can be started
   from the Operations menu of a channel.  Setting: ``local_plugins``.

.. option:: --disable-plugins NAMES

   Don't load the plugins in the list ``NAMES``; the names are not
   case-sensitive.  Setting: ``disable_plugins``.

===========================
GUI toolkit and rendering
===========================

.. option:: -t NAME, --toolkit NAME

   Use the GUI toolkit ``NAME``: ``qt`` (any installed Qt binding), ``qt5``,
   ``qt6``, ``pyside2``, ``pyside6``, ``gtk`` (GTK 3 if it is installed,
   otherwise GTK 4), ``gtk3``, ``gtk4``, ``tk`` or ``pg`` (a web browser).
   The default is to choose one of the installed toolkits.
   Setting: ``widgetSet``.

.. option:: -r NAME, --renderer NAME

   Draw the images with the renderer ``NAME``: ``qt`` (Qt only), ``cairo``,
   ``agg``, ``pil``, ``opencv`` or ``vulkan``.  The package the renderer uses
   must be installed.  The default is the best renderer available for the
   toolkit.  Setting: ``renderer``.

.. option:: --opengl

   Use OpenGL to draw the images (Qt only).  Setting: ``use_opengl``.

=======================
FITS and WCS packages
=======================

.. option:: --fitspkg NAME

   Read FITS files with the package ``NAME``: ``astropy`` or ``fitsio``.  The
   default is to use one that is installed.  Setting: ``FITSpkg``.

.. option:: --wcspkg NAME

   Use the package ``NAME`` for world coordinates: ``astropy`` (which also
   supports GWCS), ``starlink`` or ``barebones`` (pixel coordinates only).
   The default is to use one that is installed.  ``astropy_ape14`` is a
   deprecated name for ``astropy``.  Setting: ``WCSpkg``.

.. option:: --suppress-fits-warnings

   Don't show the warnings from verifying FITS files when they are loaded.
   Setting: ``suppress_fits_warnings``.

========================
Threads and task pools
========================

.. option:: --numthreads NUM

   Allow up to ``NUM`` threads in the thread pool (default: the number of
   CPUs, but at least 10).  Setting: ``num_threads``.

.. option:: --minthreads NUM

   Keep at least ``NUM`` threads in the thread pool (default: 2).
   Setting: ``min_threads``.

.. option:: --task-pool KIND

   Run tasks with a pool of threads (``thread``, the default) or on a
   single event loop (``async``, e.g., for Pyodide).  Setting: ``task_pool``.

===============
Remote control
===============

.. option:: --rcport NUM

   Use port ``NUM`` for the Remote Control (``RC``) plugin (default: 11771).
   The plugin must also be started, e.g., with ``--modules=RC``.
   Setting: ``grc_port``.

========
Logging
========
By default, messages are shown in the ``Log`` plugin, and not written to
a file.  The logging options have no matching settings.

.. option:: --log FILE

   Write the log to ``FILE``.  When it reaches the size set with
   :option:`--logsize`, it is renamed and a new one is started.

.. option:: --stderr

   Also write the log to the standard error output.

.. option:: --loglevel LEVEL

   Log messages of level ``LEVEL`` and above, as a number: 10 (debug),
   20 (info, the default), 30 (warning) or 40 (error).

.. option:: --log-areas SPEC

   Log the given *logging areas* of Ginga at levels of their own.
   ``SPEC`` is a comma-separated list of ``AREA=LEVEL`` items, e.g.
   ``--log-areas=render=debug,plugin.pick=debug`` to log the renderers and
   the ``Pick`` plugin at the debug level while the rest is logged at the
   level set with :option:`--loglevel`.  A level is a number or a name
   (e.g. ``debug``, ``info``).  The areas are listed in the documentation
   of the ``ginga.misc.log`` module.

.. option:: --rmlog

   Delete the log file given with :option:`--log`, if it exists, instead of
   adding to it.

.. option:: --logsize NUMBYTES

   Start a new log file when it reaches ``NUMBYTES`` bytes (default: 20 MB).

.. option:: --logbackups NUM

   Keep ``NUM`` old log files (default: 4).

.. option:: --lognull

   Don't log anything.

.. option:: --pidfile FILE

   Write the process ID of the viewer to ``FILE``.

======
Other
======

.. option:: -h, --help

   Print a summary of the options and exit.

.. option:: -V, --version

   Print the version of Ginga and exit.

=========
Examples
=========
Load two files into channels of their own, in a window of a given size::

    ginga --sep -g 1600x1000 image1.fits image2.fits

Use Qt 6 and write a debugging log to a file, also showing it in the
terminal::

    ginga -t qt6 --loglevel=10 --log=/tmp/ginga.log --stderr

Start the remote control plugin on a port of your choice, and add your own
local plugin from a package::

    ginga --modules=RC --rcport=12000 --plugins=mypackage.MyPlugin
