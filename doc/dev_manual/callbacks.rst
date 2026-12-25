.. _ch-dev-callbacks:

+++++++++
Callbacks
+++++++++

Much of the work of a plugin, or of a program that uses a Ginga viewer, is
done in response to *callbacks*: the reference viewer tells its plugins
when a channel is added or an image is loaded, and a viewer tells its users
when it is given a new image or redrawn.  This chapter describes the
callbacks made by the reference viewer and by the image and plot viewers,
and how to register for them.  The callbacks for the user's actions (the
keyboard, the mouse and other pointing devices) are described in
:ref:`ch-dev-events`, those of the objects drawn on a canvas in
:ref:`ch-canvas_graphics`, and those of the desktop and its workspaces in
:ref:`ch-dev-desktop`.

Registering for a callback
==========================

The objects that make callbacks inherit from
:class:`ginga.misc.Callback.Callbacks`.  Each callback has a name, and a
function is registered for it with ``add_callback()``::

    obj.add_callback('name', fn, *extra_args, **extra_kwargs)

When ``obj`` makes the callback, ``fn`` is called with ``obj`` (the object
making the callback) as its first argument, followed by the arguments of
that callback, and then by any extra arguments given to
``add_callback()``::

    fn(obj, *callback_args, *extra_args, **extra_kwargs)

The signatures in this chapter show the arguments that ``fn`` is given,
without any extra ones.  For example, a global plugin that wants to know
when a channel is added registers in its ``__init__()``::

    fv.add_callback('add-channel', self.add_channel_cb)

and is called as ``self.add_channel_cb(fv, channel)``.  Other methods of
``Callbacks``:

* ``remove_callback(name, fn, *extra_args, **extra_kwargs)`` removes a
  function registered with the same arguments.
* ``replace_callback(name, fn, ...)`` makes ``fn`` the only function
  registered for ``name``.  This is meant for an object that has only one
  user, e.g. a dialog that is given a new handler each time it is shown;
  don't use it for the callbacks of the reference viewer or a channel's
  viewer, which other plugins also register for.
* ``has_callback(name)`` tells whether ``name`` is a callback of the
  object.

``add_callback()`` raises :class:`ginga.misc.Callback.CallbackError` if the
object has no callback of that name.  The older ``set_callback()`` does
not: it enables a callback of any name it is given, so a misspelled name
is accepted, and the function registered for it is never called.  Prefer
``add_callback()``.

A function registered for a callback should return quickly, as it is
called in the GUI thread (see below).  If it raises an exception, the
exception is logged, and the other functions registered for the callback
are still called.  The value it returns is ignored, except for the
callbacks of the user's actions (see :ref:`ch-dev-events`) and the
``pixel-info`` callback (see below).

The same function may be registered with more than one object, e.g. for
the ``image-set`` callback of the viewer of each channel; its first
argument tells which object made the callback.

Callbacks of the reference viewer
=================================

The reference viewer shell (``fv`` in a plugin; the class
:class:`ginga.rv.Control.GingaShell` and its base classes) makes the
callbacks below.  Those about the images of a channel are made by the
channel (:class:`ginga.rv.Channel.Channel`), but on the shell, so a plugin
registers for them once, with ``fv``, for all channels.

All of them are made in the GUI thread.  When one is caused by code that
runs in another thread (e.g. loading an image), it is scheduled to be made
in the GUI thread, so it may come after the caller has gone on.  The
callbacks about the images of a channel are always scheduled this way.

In the signatures below, ``fv`` is the reference viewer shell, ``channel``
is a :class:`~ginga.rv.Channel.Channel` (its name is ``channel.name``, and
the viewer showing its images ``channel.viewer``), and ``chname`` is the
name of a channel.

The application
---------------

``shutdown``: ``fn(fv)``
    The reference viewer is quitting.  The shell's own function for this
    callback saves the layout of the windows (if it is configured to),
    stops the global plugins (with their ``stop()`` methods) and closes the
    windows.  A plugin should do its cleanup in its ``stop()`` method,
    rather than registering for this callback.

``delete-workspace``: ``fn(fv, ws)``
    A workspace (a window or tab that holds the viewers of channels; a
    :class:`ginga.gw.Desktop.Workspace`, see :ref:`ch-dev-desktop`) has
    been deleted.  ``ws.name`` is its name.

Channels
--------

``add-channel``: ``fn(fv, channel)``
    A channel has been added.  Its viewer has been made, and its local
    plugins have been loaded, but those that are configured to start with
    the channel have not been started yet.

``delete-channel``: ``fn(fv, channel)``
    A channel has been deleted.  Its local plugins have been closed, its
    viewer has been removed from its workspace, and, if it was the current
    channel, another channel (if there is one) has become the current one.
    A plugin that keeps information about the channel should drop it here.

``rename-channel``: ``fn(fv, channel, old_chname)``
    A channel has been renamed (with *Channel/Rename Channel*, or
    ``fv.rename_channel(chname, new_chname)``); ``channel.name`` is its
    new name, and ``old_chname`` its old one.  See
    :ref:`sec-dev-tracking-channels`.

``channel-change``: ``fn(fv, channel)``
    ``channel`` is now the current channel (``fv.get_channel_info()``);
    e.g. the user has selected its tab or its viewer, or one of its images
    (e.g. in the ``Thumbs`` plugin), or a new image has been loaded into it
    (with the channel's ``raisenew`` setting).  This callback is made each
    time ``fv.change_channel()`` is called, also for a channel that was
    already the current one (e.g. to show another of its images), so a
    plugin that is only interested in a change of channel should compare
    ``channel`` with the one it saw before.

``viewer-create``: ``fn(fv, channel, viewer)``
    A viewer has been made for a channel: the image viewer of a new channel
    (just before ``add-channel``), or another kind of viewer (e.g. a table
    or plot viewer) when the channel is first given a data object that its
    other viewers can't show.  A plugin that registers for the callbacks of
    the viewers of the channels can use this to register for those of each
    new viewer.

``viewer-select``: ``fn(fv, channel, old_viewer, new_viewer)``
    The channel is about to show a data object with ``new_viewer``, which
    has been brought to the front; ``old_viewer`` is the viewer that was
    showing the channel before.  The two are the same viewer when the data
    object is of the same kind as the one shown before.

The images of a channel
-----------------------

The reference viewer keeps a record, a :class:`~ginga.misc.Bunch.Bunch`, of
each image (or other data object) that has been loaded into a channel, in
the channel's *history*.  The record (``info`` below) has, among others,
the image's name (``info.name``), the path of the file it was loaded from,
or ``None`` (``info.path``), the time it was added (``info.time_added``) and
the time it was last modified, or ``None`` (``info.time_modified``).  An
image stays in the history when it is dropped from memory (see the
``numImages`` setting of a channel), so it can be loaded again when it is
shown; the ``*-image-info`` callbacks are about the history, and the other
two about the images in memory.

``add-image``: ``fn(fv, chname, image, info)``
    ``image`` has been added to the channel named ``chname``, or the record
    of an image of the channel has been updated (e.g. by
    ``fv.update_image_info()``, after the image has been modified).
    ``info`` is the image's record.  An image added with
    ``channel.add_image(image, silent=True)`` (e.g. one loaded again, from
    its file, to be shown) makes no ``add-image`` callback.

``remove-image``: ``fn(fv, chname, imname, impath)``
    The image named ``imname``, loaded from the file ``impath`` (or
    ``None``), has been removed from the channel named ``chname``.

``add-image-info``: ``fn(fv, channel, info)``
    A record has been added to the history of ``channel``, or an existing
    record of it has changed (e.g. its image has been loaded again, or
    modified).

``remove-image-info``: ``fn(fv, channel, info)``
    A record has been removed from the history of ``channel``.

The cursor
----------

``field-info``: ``fn(fv, channel, info)``
    The cursor has moved over the viewer of ``channel``.  ``info`` is a
    :class:`~ginga.misc.Bunch.Bunch` describing the position under the
    cursor, from the viewer's ``pixel-info`` callback (see below):

    * ``itype``: ``'base'``, or ``'astro'`` for an image with world
      coordinates,
    * ``data_x``, ``data_y``: the data coordinates of the position,
    * ``x``, ``y``: the coordinates to report; for an ``'astro'`` image,
      these include the offset of the ``pixel_coords_offset`` setting (e.g.
      1-based FITS coordinates),
    * ``image_x``, ``image_y``: as ``x`` and ``y``, but present only when
      the position is inside the image,
    * ``value``: the value of the data at the position, or ``None``,
    * ``ra_txt``, ``dec_txt``, ``ra_lbl``, ``dec_lbl``: the world
      coordinates of the position as text, and their labels (for an
      ``'astro'`` image), and
    * ``wcs_error``: the exception raised converting the position to world
      coordinates, if one was raised.

    To keep up with the cursor, this callback is made at most every
    ``cursor_interval`` seconds (a general setting; 0.05 by default).  The
    ``Cursor`` and ``Info`` plugins use it to show the readout.

.. _sec-dev-viewer-callbacks:

Callbacks of the image viewer
=============================

An image viewer (:class:`ginga.ImageView.ImageViewBase`, and the viewer
widgets of the toolkits, such as the viewer of each channel of the
reference viewer) makes the callbacks below, in the GUI thread.
``viewer`` is the viewer that makes the callback.

``image-unset``: ``fn(viewer, old_image)``
    The viewer is about to show another image; ``old_image`` is the image
    it showed until now, or ``None`` if it showed none.

``image-set``: ``fn(viewer, image)``
    The viewer has been given ``image`` to show (with ``set_image()``), and
    has been set up for it (e.g. its cut levels, zoom and pan, depending on
    its settings).  A program that uses a viewer typically registers for
    this callback to update the rest of its GUI for the new image.

``configure``: ``fn(viewer, width, height)``
    The viewer's window has been given a new size, ``width`` by ``height``
    pixels; e.g. it has been made, or resized by the user.

``redraw``: ``fn(viewer, whence)``
    The viewer has been redrawn.  ``whence`` tells how much of the drawing
    had to be done: from 0 (everything, e.g. for a new image or zoom), to 3
    or more (only the objects drawn on the canvas changed); see
    :ref:`sec-dev-whence`.

``limits-set``: ``fn(viewer, limits)``
    The limits of the viewer, the extent of the data in which it can be
    panned, have been set: ``limits`` is the lower left and upper right
    corners of the extent, ``((x1, y1), (x2, y2))``, in data coordinates
    (set e.g. from the size of a new image), or ``None`` when they have
    been reset.  ``viewer.get_limits()`` gives them in either case.

``transform``: ``fn(viewer)``
    The transform of the viewer has changed: its flips in X or Y, or the
    swap of its axes (``viewer.get_transforms()``).

``cursor-changed``: ``fn(viewer, button, data_x, data_y)``
    The data position under the cursor has changed because the view has
    changed (e.g. it has been panned or zoomed), rather than because the
    cursor has moved.  ``button`` is always 0; the arguments are those of
    the ``motion`` callbacks, so that the same function can handle both.
    Like the callbacks of the user's actions, it is made on the canvases of
    the viewer first (see :ref:`ch-dev-events`).

``pixel-info``: ``fn(canvas, pt, viewer, settings)``
    Asks for a description of the position ``pt`` (``(data_x, data_y)``),
    used by the reference viewer for its ``field-info`` callback (see
    above).  It is made on the canvases of the viewer, from the top one
    down, and then on the viewer itself; the first function to return a
    :class:`~ginga.misc.Bunch.Bunch` gives the description, so a canvas
    showing something other than the image (e.g. a plot) can describe its
    own positions.  ``settings`` are the viewer's settings, which hold e.g.
    how world coordinates are to be shown (``wcs_coords``,
    ``wcs_display``).  The viewer's own function describes the image, with
    the image's ``info_xy()``.

Changes to the view
-------------------

The viewer makes no callbacks for most changes to its view (e.g. its
scale, pan position, rotation or cut levels).  These are held in its
settings (:ref:`ch-image-viewer-operations` gives the name of the setting
of each), and a setting makes a ``set`` callback each time it is set, also
to the same value::

    settings = viewer.get_settings()
    settings.get_setting('scale').add_callback('set', self.scale_cb)

    def scale_cb(self, setting, value):
        scale_x, scale_y = value

Among the settings of an image viewer are ``scale``, ``pan``, ``rot_deg``,
``cuts``, ``color_map``, ``intensity_map`` and ``color_algorithm``.

Callbacks of the plot viewer
============================

The plot viewer (:class:`ginga.plot.PlotView.PlotViewBase`, see
:ref:`ch-plots`) makes some of the callbacks of the image viewer, so that a
program can handle both kinds of viewer in the same way:

``image-unset``: ``fn(viewer, old_dataobj)``
    The viewer is about to show another data object; ``old_dataobj`` is the
    one it showed until now (this callback is not made if it showed none).

``image-set``: ``fn(viewer, dataobj)``
    The viewer has been given ``dataobj`` (an image or a
    :class:`~ginga.plot.Plotable.Plotable`) to show.

``configure``: ``fn(viewer, width, height)``
    The viewer's figure has been given a new size, ``width`` by ``height``
    pixels.

``redraw``: ``fn(viewer, whence)``
    The viewer has been redrawn.

``limits-set``: ``fn(viewer, limits)``
    The limits of the plot, the extent of its data, have been set with
    ``set_limits()``: ``((x1, y1), (x2, y2))``.

``range-set``: ``fn(viewer, ranges)``
    The ranges shown on the axes of the plot have changed (e.g. it has
    been zoomed or panned): ``ranges`` is ``[[x_lo, x_hi], [y_lo, y_hi]]``.

The plot viewer widgets of the toolkits also make the callbacks of the
user's actions, and a ``pixel-info`` callback as the image viewer does.
The plot viewer makes no ``transform`` or ``cursor-changed`` callbacks.
