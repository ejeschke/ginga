.. _ch-dev-events:

++++++++++++++
Event Handling
++++++++++++++

Ginga gives you three levels at which you can receive the user's input
(key presses, mouse clicks and motion, scrolling and gestures) in a
viewer:

* **low-level** callbacks, made by the viewer widget of each back end
  (Qt, Gtk, the web browser, ...) for the toolkit's events,
* **high-level** callbacks, made by the viewer's *bindings*
  (:py:class:`~ginga.Bindings.BindingMapper`) from the low-level ones,
  named for what the user is doing (e.g. ``cursor-down``,
  ``zoom-scroll``) rather than for the physical event, and
* **canvas** callbacks: the same high-level callbacks, made on each
  canvas (layer) of the viewer that is active for user interaction, and
  the callbacks of the objects drawn on a canvas.

**Use the high-level callbacks, or the canvas callbacks, whenever you
can.**  The low-level callbacks are meant for the code that connects a
viewer to a widget toolkit (and for the bindings themselves).  The rest
of this chapter describes each level, and why.  The callbacks that are not
about the user's input (e.g. a viewer being given a new image, or the
reference viewer adding a channel) are described in :ref:`ch-dev-callbacks`.

=========================
Low-level (widget) events
=========================
Each back end's viewer widget turns the toolkit's events into callbacks
on the viewer: ``key-press``, ``key-release``, ``button-press``,
``button-release``, ``motion``, ``scroll``, ``pinch``, ``pan``, ``map``,
``resize``, ``focus``, ``enter``, ``leave`` and ``drag-drop``.  Each one is passed
an event object for the toolkit's event (see :py:mod:`ginga.events`), with
the physical details of the event, e.g.:

.. code-block:: python

    viewer.add_callback('scroll', scroll_cb)

    def scroll_cb(viewer, event):
        # event.direction, event.amount, event.data_x, event.data_y
        ...

These callbacks have some drawbacks for other code:

* They report the physical event: a button number or bit mask, a key
  name, a scroll direction.  They know nothing of the user's bindings, so
  code that uses them ignores any customization of the bindings, and acts
  on an event that the bindings may also act on (e.g. zooming as well as
  doing what your code does).
* What they pass is part of the interface between Ginga and its back
  ends, and can change with it, which breaks the code that uses them
  (in Ginga 7.9 and earlier, for example, they were passed the details of the
  event as separate arguments, such as ``scroll_cb(viewer, direction,
  amount, data_x, data_y)``, rather than an event object).
* They are made for every event, whatever mode the viewer is in and
  whatever other code has already handled the event.

Use them only if you are writing a viewer widget for a new widget set
(see :ref:`ch-programming-internals`) or changing the bindings.  The
``map``, ``resize``, ``focus``, ``enter``, ``leave`` and ``drag-drop``
callbacks have no high-level counterparts, and can be used as they are.

=========================
High-level (bound) events
=========================
The viewer's bindings register for the low-level callbacks, look up the
event in the *binding map* (see :ref:`ch-dev-modes`), and make a
high-level callback on the viewer, named for the action that the event is
bound to.  Each one is passed an event object (see :py:mod:`ginga.events`)
with the details: which button or key, the keyboard modifiers, the mode,
and the position in data coordinates:

.. code-block:: python

    viewer.add_callback('cursor-down', click_cb)

    def click_cb(viewer, event, data_x, data_y):
        if event.button == 'left':
            ...
            event.accept()

The names of the callbacks are formed as follows, where ``<action>`` is
the name of a mode method without its prefix (e.g. ``ms_cursor`` makes
``cursor``, ``sc_zoom`` makes ``zoom``) and ``<mode>`` is the name of the
current mode:

==============  ===========================  ============================
Event           bound to an action           not bound, in a mode
==============  ===========================  ============================
key press       ``keydown-<action>``         ``key-down-<mode>``
key release     ``keyup-<action>``           ``key-up-<mode>``
button press    ``<action>-down``            ``btn-down-<mode>``
motion          ``<action>-move``            ``btn-move-<mode>``
button release  ``<action>-up``              ``btn-up-<mode>``
scroll          ``<action>-scroll``          ``scroll-<mode>``
pinch           ``<action>-pinch``           ``pinch-<mode>``
pan gesture     ``<action>-pan``             ``pan-<mode>``
==============  ===========================  ============================

When no mode is active, an event is first made as ``<event>-none`` (e.g.
``btn-down-none``, ``scroll-none``), and then as the callback of the
action it is bound to without a mode, if any.  Likewise, an event in a
mode that is not handled there is made again as the callback of its
modeless binding.  For example, with the default bindings a left click
with no mode active makes ``btn-down-none`` and then ``cursor-down``,
and moving the mouse with no button down makes ``none-move``.

The key and button callbacks are called as ``callback(viewer, event,
data_x, data_y)``, and the scroll, pinch and pan callbacks as
``callback(viewer, event)`` (the position is in the event's ``data_x``
and ``data_y``).  The modes' own handlers use the same signatures (see
:ref:`ch-dev-modes`).

These callbacks are the ones to use, because:

* they follow the user's bindings, and the current mode: if the user binds
  another button to the cursor, ``cursor-down`` follows it;
* they all pass an event object, whose attributes stay the same when the
  physical events or the back ends change, and the position of the event
  in data coordinates;
* a canvas that handles an event (with ``event.accept()``) keeps it from
  the canvases below and from the viewer (see below), so plugins can share
  a viewer without taking each other's events.

.. note:: Callbacks must be enabled on the viewer before they can be
          added.  The bindings enable the ``<action>-...`` callbacks of
          the modes they load, and the ``<event>-none`` callbacks; the
          ``<event>-<mode>`` ones (e.g. ``btn-down-plot2d``) must be
          enabled with ``viewer.enable_callback(name)`` before adding a
          callback for them.

Handling an event
-----------------
A callback *handles* an event by calling ``event.accept()``.  The
callbacks of a high-level event are made on the active canvases of the
viewer first, from the top one down (see below), and then on the viewer
itself.  All the callbacks for the event on one canvas (or on the viewer)
are called, but once the event has been accepted there, it is not passed
on to the canvases below, nor to the viewer, nor made again for the
modeless binding.  So call ``event.accept()`` in a callback that has done
something with the event, and leave the event alone in one that has not;
``event.was_handled()`` tells whether it has been accepted.

The bindings also report an accepted event as handled to the viewer
widget, which tells the widget toolkit (e.g. so that Gtk doesn't pass the
event on to the widgets around the viewer).

.. note:: Returning ``True`` from a callback is also taken as handling
          the event, for older code, but use ``event.accept()``: it says
          what is meant, works the same in every callback that gets the
          event (e.g. the ``pick-*`` callbacks below, and the modes'
          handlers), and doesn't depend on how the return values of the
          callbacks are combined.  The return values of the low-level
          callbacks go back to the widget toolkit, where their meaning
          depends on the toolkit.

The handler of a mode's action is itself a callback on the viewer for
that action (e.g. the zoom mode's ``sc_zoom`` for ``zoom-scroll``), so a
callback that you add for the same name on the viewer is called as well
as the mode's handler; turn the action off (see below) if it should not
also happen.

Choosing a callback
-------------------
Pick the name from what the event *means* in your viewer.  A plugin with
a viewer of its own can take over a binding that the viewer doesn't use:
the ``Pan`` plugin uses ``zoom-scroll`` on its viewer to zoom the
channel's viewer, and the ``Histogram`` plugin uses ``zoom2d-scroll`` and
``panset2d-down`` on its plot viewer for its own controls.  Both turn off
the bindings' features for those actions (``bindings.enable_zoom(False)``,
``bindings.enable_pan(False)``, ...), so that the modes' handlers, which
are called too, do nothing.  When a viewer has no mode, ``<event>-none``
gets every event of that kind first (the ``ColorBar`` uses
``scroll-none``).  The bindings log the name of each button callback they
make at the debug level, which shows the names to use for a viewer.

=============
Canvas events
=============
Every canvas (layer) that is added to a viewer's canvas and set active
for user interaction gets the same high-level callbacks as the viewer,
before the viewer does:

.. code-block:: python

    canvas = DrawingCanvas()
    viewer.get_canvas().add(canvas)
    canvas.set_surface(viewer)
    canvas.ui_set_active(True, viewer=viewer)

    canvas.add_callback('cursor-down', click_cb)

    def click_cb(canvas, event, data_x, data_y):
        ...
        event.accept()

The callbacks are called with the canvas, rather than the viewer, as their
first argument; the viewer is in ``event.viewer``.  The canvases are tried
from the top one down, so a canvas above another one (e.g. a plugin's
canvas, added after the image's) gets the events first, and the viewer
gets those that no canvas has handled.  A canvas that is not active, e.g.
the canvas of a plugin that is paused (``canvas.ui_set_active(False)``),
gets none.

This makes a canvas the natural place for the event handling of anything
drawn on an image, and of a plugin that works on the channel's viewer:
the plugin gets the events only while its canvas is active, without
taking them from the other plugins or the bindings when it is not.  See
:ref:`canvas-user-interaction` for drawing on a canvas, and the ``Ruler``
plugin in :ref:`ch-programming-ginga` for an example.

The objects drawn on a canvas have callbacks of their own, made by the
canvas for the object under the cursor: ``pick-down``, ``pick-move``,
``pick-up``, ``pick-hover``, ``pick-enter`` and ``pick-leave``
(``callback(obj, canvas, event, pt)``).  Use them to respond to clicks
on, or hovering over, one object (the ``Thumbs`` plugin uses them for its
thumbnails); they are passed the canvas's event, so ``event.accept()``
keeps it from the canvases below and the viewer.

=======
Summary
=======

* To respond to the user in a plugin or a program, use the canvas
  callbacks of its canvas, or the high-level callbacks of a viewer that is
  its own.
* To respond to one drawn object, use the object's ``pick-*`` callbacks.
* To know when a viewer is mapped, resized, focused, entered or left, or
  when a file is dropped on it, use the low-level ``map``, ``resize``,
  ``focus``, ``enter``, ``leave`` and ``drag-drop`` callbacks.
* Use the other low-level callbacks only to connect a viewer to a new
  widget set, or in the bindings themselves.
