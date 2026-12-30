.. _ch-dev-widgets:

***************
Wrapped Widgets
***************

Ginga does not depend on a particular GUI toolkit.  The module
``ginga.gw.Widgets`` provides a set of *wrapped widgets*: Python classes
that have the same names, the same methods and the same callbacks whichever
toolkit is underneath.  The reference viewer, all of its plugins and many of
the example programs are written with them, and so can your own plugins and
programs be.

This chapter explains why you might want to use them, then describes each
widget, and ends with ``build_info()``, a function that most plugins use to
lay out the bulk of their GUI.

.. py:currentmodule:: ginga.gw.Widgets

Why use the wrapped widgets?
============================

There is nothing to stop you from using a toolkit directly: a Ginga viewer
can be embedded in a program made of native widgets, and a plugin can add
native widgets to its GUI.  But there are good reasons to prefer the
wrapped ones:

* **You can change toolkits easily.**  The same code runs with Qt 5 and 6
  (by way of PyQt or PySide), GTK 3, GTK 4 and in a web browser.  The
  toolkit is chosen by one line of code or a command-line option, so
  neither you nor your users are bound to the choice made when the program
  was written.

* **A plugin works for everybody.**  Users of the reference viewer choose
  the toolkit that they start it with.  A plugin made of wrapped widgets
  works for all of them; one made of Qt widgets works only for those who
  use Qt.

* **You can find out where a problem is.**  If something is wrong with
  your GUI, start the program with another toolkit.  If the problem is
  still there, it is probably in your own code; if it is gone, it is
  probably in the first toolkit, or in Ginga's wrapper for it.  That is
  also useful information to include in a bug report.

* **It can run in a web page.**  With the ``pg`` toolkit, the widgets are
  shown by a web browser.  The program can run on one computer (say, a
  server next to the data) and be used from another; or it can run
  *in-situ*, where Python itself runs inside of the page (by way of
  Pyodide or PyScript) and there is no server program at all.

* **There is less to learn.**  The interface is small, and is the same for
  every widget: methods with names like ``set_text()`` and ``get_value()``,
  and callbacks that work like those of the Ginga viewers and canvases
  (see :ref:`ch-dev-callbacks`).

* **It is well-tried.**  The reference viewer is built from these widgets,
  and its layouts, text in several languages, fonts and icons all go
  through them.

The price is that you get what the toolkits have in common, and not every
feature of each one.  Where one toolkit lacks something or has something
extra, it is mentioned in a note in the sections below.  If you need more,
you can always get at the native widget: see :ref:`sec-widgets-native`.

Using the wrapped widgets
=========================

Choosing the toolkit
--------------------

The toolkit must be chosen *before* ``ginga.gw.Widgets`` is imported, since
the classes in the module are those of the toolkit:

.. code-block:: python

    from ginga import toolkit
    toolkit.use('qt6')

    from ginga.gw import Widgets

The names that can be used are:

==============================  ===========================================
Name                            Toolkit
==============================  ===========================================
``qt``                          Qt, with whichever binding is installed
``qt5``, ``qt6``                Qt 5 or 6, with PyQt
``pyside2``, ``pyside6``        Qt 5 or 6, with PySide
``gtk``                         GTK 3 if it is installed, otherwise GTK 4
``gtk3``, ``gtk4``              GTK 3 or 4
``pg``                          A web browser, by way of the ``pgwidgets``
                                package
==============================  ===========================================

In a plugin for the reference viewer the toolkit has already been chosen (by
the ``-t`` option of ``ginga``), so simply import the module.

In the notes of this chapter, "Qt" means any of the Qt choices, and "GTK"
means both GTK 3 and GTK 4.

A small program
---------------

This program shows a window with a text entry and a button.  It works with
any of the toolkits:

.. code-block:: python

    import sys

    from ginga import toolkit
    toolkit.use(sys.argv[1] if len(sys.argv) > 1 else 'qt')

    from ginga.gw import Widgets
    from ginga.misc import log

    logger = log.get_logger('example', log_stderr=True)
    app = Widgets.Application(logger=logger)

    top = app.make_window("Greeter")
    top.add_callback('close', lambda w: app.quit())

    vbox = Widgets.VBox()
    vbox.set_border_width(4)
    vbox.set_spacing(4)

    entry = Widgets.TextEntry(text="World")
    label = Widgets.Label('')
    btn = Widgets.Button("Greet")

    def greet(w):
        label.set_text(f"Hello, {entry.get_text()}!")

    btn.add_callback('activated', greet)
    entry.add_callback('activated', greet)

    for w in (entry, btn, label):
        vbox.add_widget(w, stretch=0)

    top.set_widget(vbox)
    top.show()
    app.mainloop()

.. note:: With the ``pg`` toolkit, the program prints nothing and opens no
          window by itself.  Get the address to visit with your browser
          from ``app.get_url()``, after creating the application (it is
          ``None`` with the other toolkits), or pass it to
          ``app.open_url()``.

A program that shows every kind of widget is included in the Ginga source,
as ``ginga/examples/gw/widgets.py``.

Conventions
-----------

*Callbacks.*  A program is told of what the user does by registering a
function with ``add_callback()``.  The first argument to the function is the
widget; the others are listed under "Callbacks" for each widget below.  If
extra arguments are given to ``add_callback()``, they are passed after those:

.. code-block:: python

    def changed(w, value, name):
        print(f"{name} is now {value}")

    spinbox.add_callback('value-changed', changed, 'gain')

In general, setting the value of a widget from the program does *not* make
its callback; only the user's actions do.  (The exceptions are noted below.)
See :ref:`ch-dev-callbacks` for more on callbacks.

*Colors* are given by name (e.g. ``'lightgreen'``; see ``ginga.colors``) or
as a string like ``'#90ee90'``.

*Fonts* are given by family name and size in points, as in
``set_font('fixed', 12)``.  The names ``'sans'``
and ``'fixed'`` can be used with any toolkit, as can fonts loaded with
``Application.register_font()``.

*Sizes* are in pixels, and *icons* are given by the path of an image file
(SVG or PNG, for instance).  An ``iconsize`` is a tuple of width and height.

*Threads.*  As in most toolkits, widgets must be used only from the GUI
thread.  In a plugin, use ``self.fv.gui_do()`` to run something there from
another thread.

.. note:: In the figures, which were made with Qt, a widget looks as it does
          on one particular system.  It will look different on yours, and
          with other toolkits.

.. _sec-widgets-common:

Methods common to all widgets
=============================

All widgets have the following methods, in addition to those for callbacks
that are described in :ref:`ch-dev-callbacks`.  Every widget also has the
attribute ``extdata``, a ``Bunch`` in which a program can store data of its
own.

.. py:class:: WidgetBase()

   The base class of the wrapped widgets.  It is not used by itself.

.. py:method:: WidgetBase.add_callback(name, fn, *args, **kwargs)

   Register a function to be called when something happens to the widget.

   :Parameters:

       **name** : str
           The name of the callback, e.g. ``'activated'``

       **fn** : callable
           The function.  It is called with the widget, then the arguments of
           the callback, then `args` and `kwargs`.

.. py:method:: WidgetBase.get_widget()

   Get the native widget of the toolkit.

   :Returns:

       **widget** : object
           The native widget (see :ref:`sec-widgets-native`)

.. py:method:: WidgetBase.show()

   Show the widget.  This is needed for windows, which are not shown until
   this is called, and for widgets that have been hidden.

.. py:method:: WidgetBase.hide()

   Hide the widget.  It can be shown again with :meth:`show`.

.. py:method:: WidgetBase.is_visible()

   Find out whether the widget is shown.

   :Returns:

       **tf** : bool
           `True` if the widget is visible

.. py:method:: WidgetBase.set_enabled(tf)

   Enable or disable the widget.  A disabled widget is shown grayed out and
   does not react to the user.

   :Parameters:

       **tf** : bool
           If `True`, enable the widget, else disable it

.. py:method:: WidgetBase.get_enabled()

   Find out whether the widget is enabled.

   :Returns:

       **tf** : bool
           `True` if the widget is enabled

.. py:method:: WidgetBase.set_tooltip(text)

   Set the text that is shown when the mouse pointer rests on the widget.

   :Parameters:

       **text** : str
           The text

.. py:method:: WidgetBase.focus()

   Give the keyboard focus to the widget.

.. py:method:: WidgetBase.get_size()

   Get the size of the widget.

   :Returns:

       **size** : tuple of int
           The width and height, in pixels

.. py:method:: WidgetBase.get_pos()

   Get the position of the widget.

   :Returns:

       **pos** : tuple of int
           The X and Y coordinates, in pixels

.. py:method:: WidgetBase.resize(width, height)

   Change the size of the widget.  If the widget is inside of a container, the
   container may override it.

   :Parameters:

       **width**, **height** : int
           The new size, in pixels.  A negative number leaves that dimension
           as it is.

   .. note:: GTK: this is the size to start with.  Once the widget has been
             laid out, it gets smaller or larger with its container.  Use
             :meth:`set_min_size` for a lasting limit.

.. py:method:: WidgetBase.set_min_size(wd, ht)

   Set the smallest size that the widget can have.

   :Parameters:

       **wd**, **ht** : int or None
           The width and height, in pixels, or `None` for no limit

.. py:method:: WidgetBase.set_max_size(wd, ht)

   Set the largest size that the widget can have.

   :Parameters:

       **wd**, **ht** : int or None
           The width and height, in pixels, or `None` for no limit

   .. note:: GTK: this does nothing.

.. py:method:: WidgetBase.set_expanding(horizontal=False, vertical=False)

   Say whether the widget should grow to use extra space.

   :Parameters:

       **horizontal**, **vertical** : bool
           If `True`, the widget expands in that direction

   In a :class:`Box`, the ``stretch`` parameter of ``add_widget()`` is a
   better way to divide the space along the box.

.. py:method:: WidgetBase.cfg_expand(horizontal='fixed', vertical='fixed')

   Set the size policy of the widget.  The effect depends on the toolkit, so
   use this only if you can't get the layout that you need in another way.

   :Parameters:

       **horizontal**, **vertical** : str
           One of ``'fixed'``, ``'minimum'``, ``'maximum'``, ``'preferred'``,
           ``'expanding'``, ``'minimumexpanding'`` or ``'ignored'``

   .. note:: This has an effect only with Qt.

.. py:method:: WidgetBase.set_padding(px)

   Set the space between the edge of the widget and its contents.

   :Parameters:

       **px** : int or sequence of int
           The space on every side, or a sequence of four: left, top, right
           and bottom

.. py:method:: WidgetBase.set_margins(left, right, top, bottom)

   Set the space on each side of the widget.

   :Parameters:

       **left**, **right**, **top**, **bottom** : int
           The space, in pixels

.. py:method:: WidgetBase.set_bg(color)

   Set the background color of the widget.

   :Parameters:

       **color** : str or None
           The color, or `None` to go back to the default

   .. note:: Widgets that are drawn by the desktop's theme, like buttons, may
             show the color only in part, or not at all.  :class:`Button` and
             :class:`Label` have a method ``set_color()``, which is better for
             those.

.. py:method:: WidgetBase.get_font(font_family, point_size)

   Get a native font object, which can be given to the ``set_font()`` method
   of a widget in place of a name.

   :Parameters:

       **font_family** : str
           The name of the font

       **point_size** : int
           The size, in points

   :Returns:

       **font** : object
           The font

.. py:method:: WidgetBase.get_app()

   Get the application.

   :Returns:

       **app** : :class:`Application`
           The application object

.. py:method:: WidgetBase.is_container()

   Find out whether this widget can contain others.

   :Returns:

       **tf** : bool
           `True` if the widget is a container

.. py:method:: WidgetBase.batch()

   Group several changes, so that they are shown at the same time.  Use it as
   a context manager:

   ::

       with table.batch():
           for row, value in enumerate(values):
               table.set_cell(row, 2, value)

   :Returns:

       **manager** : context manager
           The context manager for a ``with`` statement

   .. note:: This has an effect only with ``pg``, where it saves many messages
             between the program and the browser.  With the other toolkits it
             is harmless.

.. py:method:: WidgetBase.get_rgb_array()

   Get a picture of the widget.

   :Returns:

       **arr** : `~numpy.ndarray`
           An array of the pixels

   .. note:: ``pg``: this method doesn't exist.

.. py:method:: WidgetBase.delete()

   Destroy the widget.  It can't be used afterwards.

.. _sec-widgets-native:

Mixing in native widgets
------------------------

``get_widget()`` gives you the native widget, so that you can use a feature
that isn't wrapped, or put a wrapped widget inside of a native one.
Conversely, :func:`wrap` makes a native widget into a wrapped one, which can
be added to the containers described below:

.. code-block:: python

    from ginga.gw import Widgets
    from qtpy.QtWidgets import QCalendarWidget

    calendar = Widgets.wrap(QCalendarWidget())
    vbox.add_widget(calendar, stretch=1)

Code that does this works only with the toolkit it was written for.  If you
want to keep it working with others, keep such parts small, and check
``ginga.toolkit.get_family()``, which is one of ``'qt'``, ``'gtk3'``,
``'gtk4'`` or ``'pg'``.

.. py:function:: wrap(native_widget)

   Wrap a native widget.

   :Parameters:

       **native_widget** : object
           The widget of the toolkit

   :Returns:

       **w** : :class:`WidgetBase`
           The wrapped widget, which has the common methods only

Text widgets
============

Label
-----

A line (or a few lines) of text that the user can't edit.

.. figure:: figures/widget_label.png
   :figclass: h

   Labels: plain, with colors, and clickable.

.. py:class:: Label(text='', halign='left', style='normal', menu=None)

   :Parameters:

       **text** : str
           The text to show

       **halign** : str
           The horizontal alignment: ``'left'``, ``'center'`` or ``'right'``

       **style** : str
           ``'normal'``, or ``'clickable'`` to have the label make callbacks
           when it is clicked

       **menu** : :class:`Menu` or None
           A menu to pop up when the label is clicked with the right mouse
           button

   :Callbacks:

       **activated(widget)**
           The label was clicked (only with the style ``'clickable'``)

       **released(widget)**
           The mouse button was released (only with the style ``'clickable'``)

.. py:method:: Label.get_text()

   Get the text.

   :Returns:

       **text** : str
           The text of the label

.. py:method:: Label.set_text(text)

   Set the text.

   :Parameters:

       **text** : str
           The new text

.. py:method:: Label.set_font(font, size=10)

   Set the font.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: Label.set_color(bg=None, fg=None)

   Set the colors.

   :Parameters:

       **bg**, **fg** : str or None
           The background and text colors.  `None` leaves the toolkit's color.

.. py:method:: Label.set_halign(align)

   Set the horizontal alignment of the text within the label.  It is seen only
   if the label is wider than its text.

   :Parameters:

       **align** : str
           ``'left'``, ``'center'`` or ``'right'``

.. py:method:: Label.set_valign(align)

   Set the vertical alignment.  It is seen only if the label has more room
   than it needs.

   :Parameters:

       **align** : str
           ``'top'``, ``'center'`` or ``'bottom'``

TextEntry
---------

A box to type one line of text in.

.. figure:: figures/widget_textentry.png
   :figclass: h

   A ``TextEntry`` widget.

.. py:class:: TextEntry(text='', editable=True)

   :Parameters:

       **text** : str
           The initial text

       **editable** : bool
           If `False`, the user can't change the text

   :Callbacks:

       **activated(widget)**
           The user pressed the Enter key

.. py:method:: TextEntry.get_text()

   Get the text.

   :Returns:

       **text** : str
           The text in the box

.. py:method:: TextEntry.set_text(text)

   Set the text.

   :Parameters:

       **text** : str
           The new text

.. py:method:: TextEntry.set_editable(tf)

   Say whether the user can change the text.

   :Parameters:

       **tf** : bool
           If `True`, the text can be edited

   .. note:: ``pg``: this needs a version of pgwidgets-js after 0.5.3.

.. py:method:: TextEntry.set_font(font, size=10)

   Set the font.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: TextEntry.set_length(numchars)

   Set the width of the box.

   :Parameters:

       **numchars** : int
           The number of characters that it should have room for.  It does not
           limit what can be typed.

   .. note:: Qt: this is the preferred width; the entry gets narrower if
             there isn't enough space.  With GTK it is also the minimum.

TextEntrySet
------------

A text entry with a "Set" button next to it.  It is good for values that
should not take effect until the user is done typing.

.. figure:: figures/widget_textentryset.png
   :figclass: h

   A ``TextEntrySet`` widget.

.. py:class:: TextEntrySet(text='', editable=True)

   It has the methods of :class:`TextEntry`: ``get_text()``, ``set_text()``,
   ``set_editable()``, ``set_font()`` and ``set_length()``.  ``set_enabled()``
   applies to both the entry and the button.

   :Parameters:

       **text** : str
           The initial text

       **editable** : bool
           If `False`, the user can't change the text

   :Callbacks:

       **activated(widget)**
           The user pressed the button or the Enter key

   .. note:: ``pg``: the text of the button can be chosen with an extra
             parameter, ``label``.

TextArea
--------

A box for text of many lines, with scroll bars.

.. figure:: figures/widget_textarea.png
   :figclass: h

   A ``TextArea`` widget with wrapping.

.. py:class:: TextArea(wrap=False, editable=False)

   This widget has no callbacks.

   :Parameters:

       **wrap** : bool
           If `True`, wrap long lines at the edge of the widget

       **editable** : bool
           If `True`, the user can change the text

.. py:method:: TextArea.get_text()

   Get the text.

   :Returns:

       **text** : str
           All of the text

.. py:method:: TextArea.set_text(text)

   Replace the text.

   :Parameters:

       **text** : str
           The new text

.. py:method:: TextArea.append_text(text, autoscroll=True)

   Add text at the end.  It is added exactly as it is, so to add a line, end
   the text with a newline.

   :Parameters:

       **text** : str
           The text to add

       **autoscroll** : bool
           If `True`, scroll to show the new text

.. py:method:: TextArea.clear()

   Remove all of the text.

.. py:method:: TextArea.set_editable(tf)

   Say whether the user can change the text.

   :Parameters:

       **tf** : bool
           If `True`, the text can be edited

.. py:method:: TextArea.set_limit(numlines)

   Limit the length of the text, as for a log.

   :Parameters:

       **numlines** : int
           The number of lines to keep, or 0 for no limit.  The oldest are
           dropped.

.. py:method:: TextArea.set_font(font, size=10)

   Set the font.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: TextArea.set_wrap(kind)

   Set how long lines are wrapped.

   :Parameters:

       **kind** : bool or str
           ``'none'``, ``'char'`` (at any character), ``'word'`` (between
           words) or ``'full'`` (between words if possible).  `True` and
           `False` turn wrapping on and off.

.. py:method:: TextArea.scroll_to_lineno(lineno, align='nearest')

   Scroll to show a line.

   :Parameters:

       **lineno** : int
           The number of the line, counting from 0

       **align** : str
           Where the line should end up: ``'nearest'`` (scroll as little as
           possible), ``'center'`` or ``'top'``

.. py:method:: TextArea.scroll_to_end()

   Scroll to the end of the text.

.. py:method:: TextArea.set_scroll_pos(pos)

   Set the position of the vertical scroll bar.

   :Parameters:

       **pos** : float
           The position, from 0.0 (the start) to 1.0 (the end).  Other
           values raise a `ValueError`

TextSource
----------

An editor for source code and other marked-up text, with line numbers, icons
next to the lines, undo, and *tags* to show parts of the text in other
colors.

.. figure:: figures/widget_textsource.png
   :figclass: h

   A ``TextSource`` widget with line numbers and tags.

.. note:: This widget exists only with Qt and ``pg``.

Places in the text are given by *refs*, which are objects that follow the
text as it is edited: a ref to the start of a word stays there when a line
is inserted above.  Some useful methods of a ref are ``get_offset()``,
``get_line()``, ``get_line_column()``, ``set_offset(offset)``,
``set_line(lineno)``, ``to_line_start()``, ``to_line_end()``,
``to_next_line()``, ``to_prev_line()``, ``to_next_char()``,
``to_prev_char()`` and ``copy()``.  Offsets, line numbers and columns all
count from 0.

This example shows the word "return" in blue wherever it appears:

.. code-block:: python

    w = Widgets.TextSource(editable=True)
    w.set_text(source)
    w.create_tag('keyword', foreground='blue')
    with w.batch_update():
        for start, end in w.find_all('return'):
            w.apply_tag('keyword', start, end)

.. py:class:: TextSource(wrap=False, editable=False)

   :Parameters:

       **wrap** : bool or str
           How to wrap long lines (see :meth:`set_wrap`)

       **editable** : bool
           If `True`, the user can change the text

   :Callbacks:

       **changed(widget)**
           The text changed

       **cursor_moved(widget)**
           The text cursor moved

       **line-clicked(widget, lineno)**
           The user clicked next to a line, in the area of the line numbers or
           icons

       **key-press(widget, event)**
           A key was pressed.  If the function returns `True`, the key is not
           used by the editor.

       **tooltip(widget, result, lineno, column, text)**
           The mouse rests on a line whose contents are `text`.  Append a
           string to the list `result` to show it (see
           :meth:`enable_tooltips`).

.. py:method:: TextSource.get_text()

   Get the text.

   :Returns:

       **text** : str
           All of the text

.. py:method:: TextSource.get_text_range(start_ref, end_ref)

   Get part of the text.

   :Parameters:

       **start_ref**, **end_ref** : ref
           The start and end of the part

   :Returns:

       **text** : str
           The text between the refs

.. py:method:: TextSource.set_text(text)

   Replace the text.  All refs become invalid, and tags are removed from the
   text.

   :Parameters:

       **text** : str
           The new text

.. py:method:: TextSource.append_text(text, autoscroll=True, tags=None)

   Add text at the end.

   :Parameters:

       **text** : str
           The text to add

       **autoscroll** : bool
           If `True`, scroll to show the new text

       **tags** : list of str or None
           The names of tags to apply to the new text

.. py:method:: TextSource.insert_text(ref, text, tags=None)

   Insert text.

   :Parameters:

       **ref** : ref
           The place to insert it

       **text** : str
           The text to insert

       **tags** : list of str or None
           The names of tags to apply to the new text

.. py:method:: TextSource.delete_range(start_ref, end_ref)

   Delete part of the text.

   :Parameters:

       **start_ref**, **end_ref** : ref
           The start and end of the part

.. py:method:: TextSource.clear()

   Remove all of the text.

.. py:method:: TextSource.get_length()

   Get the length of the text.

   :Returns:

       **length** : int
           The number of characters

.. py:method:: TextSource.get_end_lineno()

   Get the number of the last line.

   :Returns:

       **lineno** : int
           The line number

.. py:method:: TextSource.get_modified()

   Find out whether the text has been modified.

   :Returns:

       **tf** : bool
           `True` if it has

.. py:method:: TextSource.set_editable(tf)

   Say whether the user can change the text.

   :Parameters:

       **tf** : bool
           If `True`, the text can be edited

.. py:method:: TextSource.create_ref(offset, gravity='right')

   Make a ref.

   :Parameters:

       **offset** : int
           The number of characters from the start of the text

       **gravity** : str
           Where the ref goes when text is inserted right at its position:
           ``'left'`` stays before the new text, ``'right'`` moves after it

   :Returns:

       **ref** : ref
           The new ref

.. py:method:: TextSource.remove_ref(ref)

   Discard a ref that is no longer needed.

   :Parameters:

       **ref** : ref
           The ref

.. py:method:: TextSource.create_named_ref(name, offset, gravity='right')

   Make a ref that can be looked up by name.  If the name is in use, it
   replaces the old one.

   :Parameters:

       **name** : str
           The name

       **offset** : int
           The number of characters from the start of the text

       **gravity** : str
           As for :meth:`create_ref`

   :Returns:

       **ref** : ref
           The new ref

.. py:method:: TextSource.get_named_ref(name)

   Look up a named ref.

   :Parameters:

       **name** : str
           The name

   :Returns:

       **ref** : ref or None
           The ref, or `None` if there is none by that name

.. py:method:: TextSource.remove_named_ref(name)

   Discard a named ref.

   :Parameters:

       **name** : str
           The name

.. py:method:: TextSource.get_ref_start()

   Get a ref to the start of the text.

   :Returns:

       **ref** : ref
           A new ref

.. py:method:: TextSource.get_ref_end()

   Get a ref to the end of the text.

   :Returns:

       **ref** : ref
           A new ref

.. py:method:: TextSource.get_ref_bounds()

   Get refs to the start and the end of the text.

   :Returns:

       **refs** : tuple of ref
           Two new refs

.. py:method:: TextSource.get_ref_line_start(lineno)

   Get a ref to the start of a line.

   :Parameters:

       **lineno** : int
           The line number

   :Returns:

       **ref** : ref
           A new ref

.. py:method:: TextSource.get_ref_line_end(lineno)

   Get a ref to the end of a line.

   :Parameters:

       **lineno** : int
           The line number

   :Returns:

       **ref** : ref
           A new ref

.. py:method:: TextSource.create_tag(name, attrs=None, **kwdargs)

   Define a tag, or change its definition.

   :Parameters:

       **name** : str
           The name of the tag

       **attrs** : dict or None
           How to show the text: ``foreground`` and ``background`` (colors),
           ``bold`` and ``italic`` (`True` or `False`)

       **kwdargs** : keyword arguments
           The same attributes can be given as keywords

.. py:method:: TextSource.apply_tag(name, start_ref, end_ref)

   Apply a tag to part of the text.

   :Parameters:

       **name** : str
           The name of the tag

       **start_ref**, **end_ref** : ref
           The start and end of the part

   :Raises:

       ValueError
           If the tag has not been defined

.. py:method:: TextSource.remove_tag(name, start_ref, end_ref)

   Remove a tag from part of the text.

   :Parameters:

       **name** : str
           The name of the tag

       **start_ref**, **end_ref** : ref
           The start and end of the part

.. py:method:: TextSource.remove_tag_def(name)

   Remove a tag everywhere, and its definition.

   :Parameters:

       **name** : str
           The name of the tag

.. py:method:: TextSource.has_tag(name)

   Find out whether a tag is applied anywhere.

   :Parameters:

       **name** : str
           The name of the tag

   :Returns:

       **tf** : bool
           `True` if it is

.. py:method:: TextSource.get_tags_at(ref)

   Get the tags at a place.

   :Parameters:

       **ref** : ref
           The place

   :Returns:

       **names** : list of str
           The names of the tags

.. py:method:: TextSource.get_tags_range(start_ref, end_ref)

   Get the tags that are found in part of the text.

   :Parameters:

       **start_ref**, **end_ref** : ref
           The start and end of the part

   :Returns:

       **names** : list of str
           The names of the tags

.. py:method:: TextSource.get_tag_region(name)

   Get the extent of a tag, from its first place to its last.

   :Parameters:

       **name** : str
           The name of the tag

   :Returns:

       **refs** : tuple of ref or None
           The start and end, or `None` if the tag isn't applied

.. py:method:: TextSource.get_tag_regions(name)

   Get every place where a tag is applied.

   :Parameters:

       **name** : str
           The name of the tag

   :Returns:

       **regions** : list of tuple of ref
           The start and end of each

.. py:method:: TextSource.find(query, start=None, case_insensitive=False)

   Find a string.

   :Parameters:

       **query** : str
           The string to look for

       **start** : ref or None
           Where to start, or `None` for the start of the text

       **case_insensitive** : bool
           If `True`, ignore the difference between upper and lower case

   :Returns:

       **refs** : tuple of ref or None
           The start and end of the first match, or `None`

.. py:method:: TextSource.find_all(query, start=None, case_insensitive=False)

   Find every place that has a string.

   :Parameters:

       **query** : str
           The string to look for

       **start** : ref or None
           Where to start, or `None` for the start of the text

       **case_insensitive** : bool
           If `True`, ignore the difference between upper and lower case

   :Returns:

       **matches** : list of tuple of ref
           The start and end of each match

.. py:method:: TextSource.replace(query, replacement, all=False, start=None, case_insensitive=False)

   Replace a string.

   :Parameters:

       **query** : str
           The string to look for

       **replacement** : str
           The string to put in its place

       **all** : bool
           If `True`, replace every match, else just the first

       **start** : ref or None
           Where to start, or `None` for the start of the text

       **case_insensitive** : bool
           If `True`, ignore the difference between upper and lower case

   :Returns:

       **count** : int
           The number of replacements made

.. py:method:: TextSource.get_cursor()

   Get the position of the text cursor.

   :Returns:

       **ref** : ref
           A new ref

.. py:method:: TextSource.set_cursor(ref)

   Move the text cursor.  Nothing is selected afterwards.

   :Parameters:

       **ref** : ref
           The new position

.. py:method:: TextSource.set_cursor_style(style='line', color=None)

   Set how the text cursor looks.

   :Parameters:

       **style** : str
           ``'line'`` or ``'block'``

       **color** : str or None
           The color, or `None` for the default.  With a color, the cursor is
           also shown while the widget doesn't have the keyboard focus.

.. py:method:: TextSource.has_selection()

   Find out whether some text is selected.

   :Returns:

       **tf** : bool
           `True` if it is

.. py:method:: TextSource.get_selection_range()

   Get the selected part of the text.

   :Returns:

       **refs** : tuple of ref or None
           The start and end, or `None` if nothing is selected

.. py:method:: TextSource.set_selection_range(start_ref, end_ref)

   Select part of the text.

   :Parameters:

       **start_ref**, **end_ref** : ref
           The start and end of the part

.. py:method:: TextSource.undo()

   Undo the last edit.

   :Returns:

       **tf** : bool
           `False` if there was nothing to undo

.. py:method:: TextSource.redo()

   Redo what was last undone.

   :Returns:

       **tf** : bool
           `False` if there was nothing to redo

.. py:method:: TextSource.can_undo()

   Find out whether there is something to undo.

   :Returns:

       **tf** : bool
           `True` if there is

.. py:method:: TextSource.can_redo()

   Find out whether there is something to redo.

   :Returns:

       **tf** : bool
           `True` if there is

.. py:method:: TextSource.batch_update()

   Speed up the applying of many tags.  Use it as a context manager, as in the
   example above.  ``begin_batch()`` and ``end_batch()`` do the same without a
   ``with`` statement.

   :Returns:

       **manager** : context manager
           The context manager for a ``with`` statement

   .. note:: ``pg``: this has no effect, but is harmless.

.. py:method:: TextSource.show_line_numbers(tf)

   Show or hide the line numbers.

   :Parameters:

       **tf** : bool
           If `True`, show them

.. py:method:: TextSource.enable_line_icons(tf)

   Show or hide the area for icons next to the lines.

   :Parameters:

       **tf** : bool
           If `True`, show it

.. py:method:: TextSource.set_icon(ref, image)

   Put an icon next to a line.

   :Parameters:

       **ref** : ref
           A ref to a place in the line.  The icon follows it.

       **image** : object or None
           The icon, or `None` to remove it

.. py:method:: TextSource.clear_icons()

   Remove all of the icons.

.. py:method:: TextSource.enable_tooltips(tf)

   Turn the ``'tooltip'`` callback on or off.

   :Parameters:

       **tf** : bool
           If `True`, turn it on

.. py:method:: TextSource.set_font(font, size=10)

   Set the font.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: TextSource.set_wrap(kind)

   Set how long lines are wrapped.

   :Parameters:

       **kind** : bool or str
           ``'none'``, ``'word'`` (between words) or ``'hard'`` (at any
           character).  `True` is the same as ``'hard'``.

.. py:method:: TextSource.scroll_to_lineno(lineno, align='nearest')

   Scroll to show a line.

   :Parameters:

       **lineno** : int
           The number of the line, counting from 0

       **align** : str
           ``'nearest'``, ``'center'`` or ``'top'``

.. py:method:: TextSource.scroll_to_ref(ref, align='nearest')

   Scroll to show a place in the text.

   :Parameters:

       **ref** : ref
           The place

       **align** : str
           ``'nearest'``, ``'center'`` or ``'top'``

.. py:method:: TextSource.scroll_to_end()

   Scroll to the end of the text.

Buttons and choices
===================

Button
------

A button to press.

.. figure:: figures/widget_button.png
   :figclass: h

   ``Button`` widgets, without and with an icon.

.. py:class:: Button(text=None, iconpath=None, iconsize=None)

   :Parameters:

       **text** : str or None
           The text on the button

       **iconpath** : str or None
           The path of an image file, to show an icon

       **iconsize** : tuple of int or None
           The width and height of the icon.  The default is 24x24.

   :Callbacks:

       **activated(widget)**
           The button was pressed

.. py:method:: Button.get_text()

   Get the text.

   :Returns:

       **text** : str
           The text on the button

.. py:method:: Button.set_text(text)

   Set the text.

   :Parameters:

       **text** : str
           The new text

.. py:method:: Button.set_icon(iconpath, iconsize=None)

   Set the icon.

   :Parameters:

       **iconpath** : str
           The path of an image file

       **iconsize** : tuple of int or None
           The width and height of the icon

.. py:method:: Button.set_color(bg=None, fg=None)

   Set the colors.

   :Parameters:

       **bg**, **fg** : str or None
           The background and text colors.  `None` leaves the toolkit's color.

.. py:method:: Button.set_hover(bg=None, fg=None)

   Set the colors to show while the mouse pointer is on the button.

   :Parameters:

       **bg**, **fg** : str or None
           The background and text colors.  If both are `None`, the button
           doesn't change color.

.. py:method:: Button.set_hover_color(bg=None, fg=None)
   :classmethod:

   Set the colors for :meth:`set_hover` that are used by all buttons created
   after this call.

   :Parameters:

       **bg**, **fg** : str or None
           The background and text colors

ToggleButton
------------

A button that stays down when it is pressed, until it is pressed again.

.. figure:: figures/widget_togglebutton.png
   :figclass: h

   ``ToggleButton`` widgets.  The one on the left is on.

.. py:class:: ToggleButton(text='')

   :Parameters:

       **text** : str
           The text on the button

   :Callbacks:

       **activated(widget, state)**
           The button was pressed.  `state` is `True` if it is now on.

.. py:method:: ToggleButton.get_state()

   Get the state.

   :Returns:

       **tf** : bool
           `True` if the button is on

.. py:method:: ToggleButton.set_state(tf)

   Set the state.

   :Parameters:

       **tf** : bool
           If `True`, turn the button on

CheckBox
--------

A box to check, for something that can be on or off.

.. figure:: figures/widget_checkbox.png
   :figclass: h

   ``CheckBox`` widgets.

.. py:class:: CheckBox(text='')

   :Parameters:

       **text** : str
           The text next to the box

   :Callbacks:

       **activated(widget, state)**
           The box was clicked.  `state` is `True` if it is now checked.

.. py:method:: CheckBox.get_state()

   Get the state.

   :Returns:

       **tf** : bool
           `True` if the box is checked

.. py:method:: CheckBox.set_state(tf)

   Set the state.

   :Parameters:

       **tf** : bool
           If `True`, check the box

RadioButton
-----------

One of a group of buttons, of which only one can be on.

.. figure:: figures/widget_radiobutton.png
   :figclass: h

   ``RadioButton`` widgets in one group.

.. py:class:: RadioButton(text='', group=None)

   When the user chooses another button of the group, the callback is made
   both for the button that goes off and for the one that comes on, so check
   `state`:

   .. code-block:: python

       btn1 = Widgets.RadioButton("Draw")
       btn1.add_callback('activated', lambda w, tf: set_mode('draw', tf))
       btn2 = Widgets.RadioButton("Edit", group=btn1)
       btn2.add_callback('activated', lambda w, tf: set_mode('edit', tf))

       def set_mode(mode, tf):
           if tf:
               canvas.set_draw_mode(mode)

   :Parameters:

       **text** : str
           The text next to the button

       **group** : :class:`RadioButton` or None
           Another button of the same group, or `None` to start a new group

   :Callbacks:

       **activated(widget, state)**
           The state of the button changed.  `state` is `True` if it is now
           on.

.. py:method:: RadioButton.get_state()

   Get the state.

   :Returns:

       **tf** : bool
           `True` if the button is on

.. py:method:: RadioButton.set_state(tf)

   Set the state.

   :Parameters:

       **tf** : bool
           If `True`, turn the button on, which turns off the others.  This
           doesn't make any callbacks.

ComboBox
--------

A box to choose one from a list of strings.  If it is editable, the user can
also type something that isn't in the list.

.. figure:: figures/widget_combobox.png
   :figclass: h

   A ``ComboBox`` widget.

.. py:class:: ComboBox(editable=False)

   :Parameters:

       **editable** : bool
           If `True`, the user can type in the box

   :Callbacks:

       **activated(widget, index)**
           The user chose the item at `index`.  In an editable box, it is also
           made when the user presses the Enter key; new text is added to the
           list as an item.

.. py:method:: ComboBox.append_text(text)

   Add an item at the end of the list.

   :Parameters:

       **text** : str
           The item

.. py:method:: ComboBox.insert_alpha(text)

   Add an item to a sorted list, in alphabetical order.

   :Parameters:

       **text** : str
           The item

.. py:method:: ComboBox.delete_alpha(text)

   Remove an item from the list.

   :Parameters:

       **text** : str
           The item

.. py:method:: ComboBox.get_alpha(idx)

   Get an item of the list.

   :Parameters:

       **idx** : int
           The number of the item, counting from 0

   :Returns:

       **text** : str
           The item

.. py:method:: ComboBox.clear()

   Remove all of the items.

.. py:method:: ComboBox.get_text()

   Get what is chosen.

   :Returns:

       **text** : str
           The chosen item, or what the user typed

.. py:method:: ComboBox.set_text(text)

   Choose an item by its text.

   :Parameters:

       **text** : str
           The item.  An editable box can be set to something that isn't in
           the list.

.. py:method:: ComboBox.show_text(text)

   The same as :meth:`set_text`.

   :Parameters:

       **text** : str
           The item

.. py:method:: ComboBox.get_index()

   Get the number of the chosen item.

   :Returns:

       **index** : int
           The number, counting from 0, or -1 if it isn't in the list

.. py:method:: ComboBox.set_index(index)

   Choose an item by its number.

   :Parameters:

       **index** : int
           The number of the item, counting from 0

.. py:method:: ComboBox.set_dropdown_limit(numitems)

   Limit the length of the drop-down list.

   :Parameters:

       **numitems** : int
           How many items to show at a time (the list scrolls to show others),
           or 0 for no limit

   .. note:: GTK 3 and ``pg``: this does nothing.

   .. note:: GTK also has a method ``insert_text(idx, text)``, to add an item
             at any position.

Numbers and ranges
==================

SpinBox
-------

A box for a number, with buttons to increase and decrease it.

.. figure:: figures/widget_spinbox.png
   :figclass: h

   A ``SpinBox`` widget for `float` numbers.

.. py:class:: SpinBox(dtype=int)

   :Parameters:

       **dtype** : type
           The type of the number: `int` or `float`

   :Callbacks:

       **value-changed(widget, value)**
           The user changed the number

.. py:method:: SpinBox.get_value()

   Get the number.

   :Returns:

       **value** : int or float
           The number

.. py:method:: SpinBox.set_value(val)

   Set the number.

   :Parameters:

       **val** : int or float
           The new number

.. py:method:: SpinBox.set_limits(minval, maxval, incr_value=1)

   Set the range of the numbers.  Do this before you set the value, since the
   nearest limit is used for a value outside of the range.  If the present
   value is outside of the new range, it is changed to the nearest limit.
   This doesn't make the callback.

   :Parameters:

       **minval**, **maxval** : int or float
           The smallest and largest numbers

       **incr_value** : int or float
           How much the buttons change it by

.. py:method:: SpinBox.set_decimals(num)

   Set how many digits to show after the decimal point.  The default is 2 for
   `float` numbers.  With Qt, the number itself is rounded to this, too.

   :Parameters:

       **num** : int
           The number of digits

Slider
------

A slider to choose a number from a range.

.. figure:: figures/widget_slider.png
   :figclass: h

   A horizontal ``Slider`` widget.

.. py:class:: Slider(orientation='horizontal', dtype=int, track=False)

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

       **dtype** : type
           The type of the number: `int` or `float`

       **track** : bool
           If `True`, make the callback continually while the slider is moved,
           else only when it is let go

   :Callbacks:

       **value-changed(widget, value)**
           The user moved the slider

.. py:method:: Slider.get_value()

   Get the number.

   :Returns:

       **value** : int or float
           The number

.. py:method:: Slider.set_value(val)

   Set the number.

   :Parameters:

       **val** : int or float
           The new number

.. py:method:: Slider.set_limits(minval, maxval, incr_value=1)

   Set the range of the numbers.  Do this before you set the value, as for
   :meth:`SpinBox.set_limits`.

   :Parameters:

       **minval**, **maxval** : int or float
           The smallest and largest numbers

       **incr_value** : int or float
           The size of a step

.. py:method:: Slider.set_tracking(tf)

   Say when to make the callback.

   :Parameters:

       **tf** : bool
           As for `track` above

Dial
----

A knob to choose a number from a range.

.. figure:: figures/widget_dial.png
   :figclass: h

   Three ``Dial`` widgets: a plain one, one with `marks` and `wrap`, and one
   with `marks_only`.

.. code-block:: python

    angle = Widgets.Dial(dtype=int, wrap=True,
                         marks=[(0, "N"), (90, "E"), (180, "S"), (270, "W")])
    angle.set_limits(0, 360, 1)

    band = Widgets.Dial(dtype=int, marks_only=True,
                        marks=[(0, "U"), (1, "B"), (2, "V"), (3, "R"), (4, "I")])

.. py:class:: Dial(dtype=float, wrap=False, track=False, dial_value_pos='knob', marks=None, marks_only=False)

   :Parameters:

       **dtype** : type
           The type of the number: `int` or `float`

       **wrap** : bool
           If `True`, the knob can be turned past the end of the range to the
           start.  It then goes all the way around, with both ends of the
           range at the bottom.

       **track** : bool
           If `True`, make the callback continually while the knob is dragged,
           else only when it is let go

       **dial_value_pos** : str
           Where to show the number: ``'none'``, ``'top'`` (above the dial),
           ``'knob'`` or ``'bottom'`` (below the knob)

       **marks** : list or None
           The numbers to mark around the dial.  See :meth:`Dial.set_marks`.

       **marks_only** : bool
           If `True`, the knob only goes to the numbers in `marks`, and their
           labels are shown instead of the number.  The range comes from the
           marks, unless :meth:`Dial.set_limits` is called.

   :Callbacks:

       **value-changed(widget, value)**
           The user turned the knob, and the number is a different one

   The knob can be turned by dragging it, with the scroll wheel or, when it has
   the focus, with the arrow, page up, page down, home and end keys.

   A dial gets larger with the space that it is given (use ``stretch=1`` when
   adding it to a box), and in a large dial so does the text.

   .. note:: ``pg``: `wrap`, `marks`, `marks_only` and the keys need a version
             of pgwidgets-js after 0.5.3.  With 0.5.3, the number can only be
             shown at the bottom.  Extra methods are ``set_wrap(tf)``,
             ``set_decimals(num)``, ``set_icon(iconpath, size=None)`` (to
             change the picture of the knob) and ``set_knob_diameter(px)``.

.. py:method:: Dial.get_value()

   Get the number.

   :Returns:

       **value** : int or float
           The number

.. py:method:: Dial.set_value(val)

   Set the number.  Set the limits first: a value outside of them raises a
   `ValueError` with Qt and GTK, and with ``pg`` the nearest limit is used.
   With `marks_only`, a value that isn't one of the marks also raises a
   `ValueError`, or with ``pg`` the nearest mark is used.

   :Parameters:

       **val** : int or float
           The new number

.. py:method:: Dial.set_limits(minval, maxval, incr_value=1)

   Set the range of the numbers.  If the present value is outside of the new
   range, it is changed to the nearest limit.  This doesn't make the callback.

   :Parameters:

       **minval**, **maxval** : int or float
           The smallest and largest numbers

       **incr_value** : int or float
           The size of a step

.. py:method:: Dial.set_tracking(tf)

   Say when to make the callback.

   :Parameters:

       **tf** : bool
           As for `track` above

.. py:method:: Dial.set_marks(marks)

   Mark numbers around the dial, instead of the plain ticks.

   :Parameters:

       **marks** : list or None
           The numbers, or tuples of a number and the text to show for it;
           `None` for plain ticks.  Those outside of the range are not shown.

.. py:method:: Dial.set_dial_value_pos(pos)

   Say where to show the number.

   :Parameters:

       **pos** : str
           As for `dial_value_pos` above

.. py:method:: Dial.set_font(font, size=10)

   Set the font of the number and the marks.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name.  In a large dial, the text
           gets larger than this.

ScrollBar
---------

A scroll bar by itself, such as those for panning an image.  (To scroll other
widgets, put them in a :class:`ScrollArea`.)

.. figure:: figures/widget_scrollbar.png
   :figclass: h

   A horizontal ``ScrollBar`` widget.

.. py:class:: ScrollBar(orientation='horizontal')

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

   :Callbacks:

       **activated(widget, value)**
           The user moved the scroll bar.  `value` is a fraction from 0.0 to 1.0.

.. py:method:: ScrollBar.get_value()

   Get the position.

   :Returns:

       **value** : float
           A fraction from 0.0 to 1.0

.. py:method:: ScrollBar.set_value(value)

   Set the position.

   :Parameters:

       **value** : float
           A fraction from 0.0 to 1.0

   .. note:: ``pg``: the size of the thumb can be set too, with
             ``set_thumb_percent(pct)``.

ProgressBar
-----------

A bar that shows how much of something has been done.

.. figure:: figures/widget_progressbar.png
   :figclass: h

   A ``ProgressBar`` widget.

.. py:class:: ProgressBar()

   This widget has no callbacks.

.. py:method:: ProgressBar.set_value(pct)

   Set how much has been done.

   :Parameters:

       **pct** : float
           A fraction from 0.0 to 1.0

Other simple widgets
====================

Image
-----

A picture, such as an icon or a logo.  (To show image data, use a Ginga
viewer: see :ref:`ch-image-viewer-operations`.)

.. figure:: figures/widget_image.png
   :figclass: h

   An ``Image`` widget.

.. py:class:: Image(native_image=None, style='normal', menu=None)

   :Parameters:

       **native_image** : object or None
           An image object of the toolkit (see
           :meth:`get_native_image_from_file`)

       **style** : str
           ``'normal'`` or ``'clickable'``

       **menu** : :class:`Menu` or None
           A menu to pop up when the image is clicked with the right mouse
           button

   :Callbacks:

       **activated(widget)**
           The image was clicked

   .. note:: ``pg``: the callback is made only with the style
             ``'clickable'``, or if there is a `menu`.

.. py:method:: Image.load_file(img_path, format=None)

   Show the image in a file.

   :Parameters:

       **img_path** : str
           The path of an image file

       **format** : str or None
           The format of the image, if it can't be told from the file.  Not
           all toolkits have this parameter.

.. py:method:: Image.get_native_image_from_file(iconpath, size=None, adjust_width=True)
   :classmethod:

   Make an image object of the toolkit, scaled to a certain size.

   :Parameters:

       **iconpath** : str
           The path of an image file

       **size** : tuple of int or None
           The width and height

       **adjust_width** : bool
           If `True`, adjust the width to keep the shape of the image

   :Returns:

       **native_image** : object
           The image

   .. note:: ``pg``: this method doesn't exist; use :meth:`load_file`.

HSeparator and VSeparator
-------------------------

A thin line between other widgets.

.. figure:: figures/widget_separator.png
   :figclass: h

   An ``HSeparator`` above a ``VSeparator``.

.. py:class:: HSeparator()

   A horizontal line, for use in a :class:`VBox`.

.. py:class:: VSeparator()

   A vertical line, for use in an :class:`HBox`.

StatusBar
---------

A line for messages, usually at the bottom of a window.

.. figure:: figures/widget_statusbar.png
   :figclass: h

   A ``StatusBar`` widget.

.. py:class:: StatusBar()

   This widget has no callbacks.

.. py:method:: StatusBar.set_message(msg_str, duration=10.0)

   Show a message.

   :Parameters:

       **msg_str** : str
           The message

       **duration** : float
           How many seconds to show it for, or 0 to leave it

.. py:method:: StatusBar.clear_message()

   Remove the message.

Trees and tables
================

TreeView
--------

Items in a hierarchy, with columns.  The items can be expanded, sorted,
selected, colored and edited.

.. figure:: figures/widget_treeview.png
   :figclass: h

   A ``TreeView`` widget with two levels.

The contents are given as a dictionary of dictionaries.  Say how the columns
and levels are arranged with :meth:`~TreeView.setup_table`, then give the
contents to :meth:`~TreeView.set_tree`:

.. code-block:: python

    w = Widgets.TreeView(sortable=True)
    columns = [("Name", 'name'), ("RA", 'ra', 'float'),
               ("DEC", 'dec', 'float')]
    w.setup_table(columns, 2, 'name')

    w.set_tree({'Lyra': {'Vega': dict(name='Vega', ra=279.2, dec=38.8)},
                'Cygnus': {'Deneb': dict(name='Deneb', ra=310.4, dec=45.3)}})

    def selected(w, res_dict):
        for constellation, stars in res_dict.items():
            print(constellation, list(stars.keys()))

    w.add_callback('selected', selected)

An item is identified by its *path*: the list of the keys that lead to it,
like ``['Lyra', 'Vega']``.  The item for "Lyra" can have values of its own in
the columns: put them in its dictionary, next to the items below it (whatever
is not itself a dictionary is a value), or in a dictionary under the key
``'__values__'``.

.. _sec-widgets-columns:

Each column is described by a tuple of ``(label, key)`` or
``(label, key, type)``, where `label` is the title of the column, `key` is
the key for its value in the dictionary of an item, and `type` is one of
``'str'`` (the default), ``'int'``, ``'float'``, ``'bool'`` or ``'icon'``.
Numbers are sorted as such only if the type says so.  For more control, a
column can be a dictionary, with these items:

``label``, ``key``, ``type``
    The same as in the tuple.

``editable``
    If `True`, the user can edit the values.

``sortable``
    If `False`, the user can't sort by this column.

``widget``
    Show a control in each cell instead of text: ``'checkbox'``,
    ``'combobox'``, ``'progress'`` or ``'button'``.

``choices``
    For a combo box, the list of strings to choose from.

``min``, ``max``
    For a progress bar, the range of the values (0 to 100 by default).

``text``
    For a button, the text to use if the item doesn't have a value.

``enabled_key``, ``visible_key``
    The key of a value of the item that says whether its control is enabled
    or shown.

.. py:class:: TreeView(auto_expand=False, sortable=False, selection='single', use_alt_row_color=False, dragable=False)

   :Parameters:

       **auto_expand** : bool
           If `True`, expand all of the items when the contents are set

       **sortable** : bool
           If `True`, the user can sort by clicking the title of a column

       **selection** : str
           ``'single'`` or ``'multiple'``: whether more than one item can be
           selected

       **use_alt_row_color** : bool
           If `True`, every other row has a different background

       **dragable** : bool
           If `True`, items can be dragged out of the widget

   :Callbacks:

       **selected(widget, res_dict)**
           The user changed the selection.  `res_dict` has the selected items, arranged
           as in the tree.

       **activated(widget, res_dict)**
           An item was double-clicked

       **expanded(widget, path), collapsed(widget, path)**
           The user expanded or collapsed an item

       **sorted(widget, key, ascending)**
           The user sorted the items by a column

       **cell_edited(widget, path, key, old_value, new_value)**
           The user changed a value, by editing it or by using the control in
           the cell

       **cell_action(widget, item, key)**
           The button in a cell was pressed.  `item` identifies the row.

       **drag-start(widget, drag_package, res_dict)**
           The user starts to drag items.  Put what is being dragged in the
           package with ``set_uris()`` or ``set_text()``.

   .. note:: GTK 4 and ``pg`` can also select single cells, and have the
             callbacks ``'cell_selected'``, ``'copy'``, ``'cut'``, ``'paste'``
             and ``'scrolled'``.

   .. note:: ``pg``: `dragable` has no effect, and there is no
             ``'drag-start'`` callback.  The extra parameter `cell_cursor`, if
             `True`, lets the user move between cells and edit them with the
             keyboard.

.. py:method:: TreeView.setup_table(columns, levels, leaf_key)

   Describe the columns and the levels.  This removes the contents.

   :Parameters:

       **columns** : list
           The columns (see :ref:`above <sec-widgets-columns>`)

       **levels** : int
           The number of levels: 1 for a flat list, 2 for items in groups, and
           so on

       **leaf_key** : str
           The key of the column that has the name of an item at the lowest
           level.  Its value should be the same as the key of the item in the
           tree.

.. py:method:: TreeView.set_tree(tree_dict)

   Replace the contents.

   :Parameters:

       **tree_dict** : dict
           The new contents

.. py:method:: TreeView.add_tree(tree_dict, expand_new=False)

   Add items to the contents.

   :Parameters:

       **tree_dict** : dict
           The items to add, arranged as in :meth:`set_tree`

       **expand_new** : bool
           If `True`, expand new items

.. py:method:: TreeView.update_tree(tree_dict, expand_new=False)

   Change the contents to match a dictionary, by adding and removing only what
   is different.  Unlike :meth:`set_tree`, this keeps the items that are
   expanded and selected.

   :Parameters:

       **tree_dict** : dict
           The new contents

       **expand_new** : bool
           If `True`, expand new items

.. py:method:: TreeView.delete_tree(tree_dict, prune_empty=True)

   Remove items.

   :Parameters:

       **tree_dict** : dict
           The items to remove, arranged as in the tree.  An empty dictionary
           in place of an item removes it, and everything below it.

       **prune_empty** : bool
           If `True`, also remove items that no longer have anything below
           them

.. py:method:: TreeView.clear()

   Remove all of the items.

.. py:method:: TreeView.get_children(status='all')

   Get the contents.

   :Parameters:

       **status** : str
           ``'all'``, or ``'expanded'`` or ``'collapsed'`` for only the
           contents of such items

   :Returns:

       **res_dict** : dict
           The items, arranged as in the tree

.. py:method:: TreeView.get_selected()

   Get the selected items.  Only those at the lowest level are included.

   :Returns:

       **res_dict** : dict
           The items, arranged as in the tree

.. py:method:: TreeView.get_selected_paths()

   Get the paths of the selected items, at any level.

   :Returns:

       **paths** : list of list of str
           The paths

.. py:method:: TreeView.set_selected(items)

   Select certain items and no others.

   :Parameters:

       **items** : list of list of str
           The paths of the items

.. py:method:: TreeView.select_path(path, state=True)

   Select an item.  If it is inside of one that is collapsed, that one is
   expanded.

   :Parameters:

       **path** : list of str
           The path of the item

       **state** : bool
           If `False`, deselect it instead

.. py:method:: TreeView.select_paths(paths, state=True)

   Select several items.

   :Parameters:

       **paths** : list of list of str
           The paths of the items

       **state** : bool
           If `False`, deselect them instead

.. py:method:: TreeView.select_all(state=True)

   Select everything.

   :Parameters:

       **state** : bool
           If `False`, deselect everything instead

.. py:method:: TreeView.clear_selection()

   Deselect everything.

.. py:method:: TreeView.expand_all(tf)

   Expand or collapse all of the items.

   :Parameters:

       **tf** : bool
           If `True`, expand them

.. py:method:: TreeView.get_expanded()

   Get the items that are expanded.  ``get_collapsed()`` gets those that are
   collapsed.

   :Returns:

       **paths** : list of list of str
           The paths of the items

.. py:method:: TreeView.set_column_editable(col, tf)

   Say whether the user can edit a column.

   :Parameters:

       **col** : int or str
           The number or the key of the column

       **tf** : bool
           If `True`, it can be edited

.. py:method:: TreeView.set_editable(tf)

   Say whether the user can edit all of the columns.

   :Parameters:

       **tf** : bool
           If `True`, they can be edited

.. py:method:: TreeView.scroll_to_path(path)

   Scroll to show an item.

   :Parameters:

       **path** : list of str
           The path of the item

.. py:method:: TreeView.scroll_to_end()

   Scroll to the last item.

.. py:method:: TreeView.sort_on_column(i)

   Sort the items.

   :Parameters:

       **i** : int
           The number of the column to sort by

.. py:method:: TreeView.set_column_width(i, width)

   Set the width of a column.

   :Parameters:

       **i** : int
           The number of the column

       **width** : int
           The width, in pixels

.. py:method:: TreeView.set_column_widths(lwidths)

   Set the widths of the columns.

   :Parameters:

       **lwidths** : list of int
           The widths.  `None` leaves a column as it is.

.. py:method:: TreeView.get_column_widths()

   Get the widths of the columns.

   :Returns:

       **lwidths** : list of int
           The widths, in pixels

.. py:method:: TreeView.set_optimal_column_widths()

   Make the columns just wide enough for their contents.

.. py:method:: TreeView.highlight_path(path, onoff, font_color='green')

   Show an item in bold and in a certain color.

   :Parameters:

       **path** : list of str
           The path of the item

       **onoff** : bool
           If `False`, go back to the normal look

       **font_color** : str
           The color of the text

.. py:method:: TreeView.set_path_background(path, bgcolor, alpha=1.0)

   Set the background of an item.

   :Parameters:

       **path** : list of str
           The path of the item

       **bgcolor** : str
           The color

       **alpha** : float
           How opaque the color is, from 0.0 to 1.0

   .. note:: GTK 3: this does nothing.  :meth:`set_row_color` works with every
             toolkit.

.. py:method:: TreeView.set_cell_color(path, col_key, fg=None, bg=None, bold=None)

   Set the color of one value.  A color set for a cell is used before that of
   its row, then that of its column, then that of the table.

   :Parameters:

       **path** : list of str
           The path of the item

       **col_key** : str
           The key of the column

       **fg**, **bg** : str or None
           The text and background colors

       **bold** : bool or None
           If `True`, show the text in bold

.. py:method:: TreeView.set_row_color(path, fg=None, bg=None, bold=None)

   Set the color of an item.

   :Parameters:

       **path** : list of str
           The path of the item

       **fg**, **bg**, **bold** : see above
           As for :meth:`set_cell_color`

.. py:method:: TreeView.set_column_color(col_key, fg=None, bg=None, bold=None)

   Set the color of a column.

   :Parameters:

       **col_key** : str
           The key of the column

       **fg**, **bg**, **bold** : see above
           As for :meth:`set_cell_color`

.. py:method:: TreeView.set_table_color(fg=None, bg=None, bold=None)

   Set the color of everything.

   :Parameters:

       **fg**, **bg**, **bold** : see above
           As for :meth:`set_cell_color`

.. py:method:: TreeView.set_colors(spec)

   Set many colors at once, which is faster.

   :Parameters:

       **spec** : dict
           This can have ``cells``, ``rows`` and ``columns``, which are lists
           of dictionaries of the parameters of the methods above; ``table``,
           which is one such dictionary; and ``clear``, which if `True`
           removes the old colors first

.. py:method:: TreeView.clear_cell_color(path, col_key)

   Remove the color of one value.

   :Parameters:

       **path** : list of str
           The path of the item

       **col_key** : str
           The key of the column

.. py:method:: TreeView.clear_row_color(path)

   Remove the color of an item.

   :Parameters:

       **path** : list of str
           The path of the item

.. py:method:: TreeView.clear_column_color(col_key)

   Remove the color of a column.

   :Parameters:

       **col_key** : str
           The key of the column

.. py:method:: TreeView.clear_all_colors()

   Remove all of the colors.

.. py:method:: TreeView.set_font(font, size=10)

   Set the font of the items.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: TreeView.set_header_font(font, size=10)

   Set the font of the titles of the columns.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

.. py:method:: TreeView.set_cell_padding(px)

   Set the space around each value.

   :Parameters:

       **px** : int
           The space, in pixels.  ``set_row_spacing(px)`` and
           ``set_column_spacing(px)`` set the vertical and horizontal space
           separately.

.. py:method:: TreeView.select_cell(path, col_key, state=True)

   Select a single value.  The related methods are ``select_cells(cells,
   state=True)``, ``get_selected_cells()``, ``clear_cell_selection()``,
   ``copy_selection()``, ``cut_selection()`` and ``paste_selection()``.

   :Parameters:

       **path** : list of str
           The path of the item

       **col_key** : str
           The key of the column

       **state** : bool
           If `False`, deselect it instead

   .. note:: Qt and GTK 3: a tree can't select cells, so these methods raise a
             `NotImplementedError`.  Use a :class:`TableView` if you need
             this.

TableView
---------

A flat table.  Compared to a :class:`TreeView` with one level, it is easier to
fill, can have grid lines and row numbers, and can select single cells and
copy them.

.. figure:: figures/widget_tableview.png
   :figclass: h

   A ``TableView`` widget with grid lines, row numbers and a column of check
   boxes.

.. code-block:: python

    w = Widgets.TableView(columns=[("Name", 'name'), ("Mag", 'mag', 'float')],
                          selection_mode='multiple', sortable=True)
    w.set_data([['Vega', 0.03], ['Deneb', 1.25]])
    w.append_row(dict(name='Altair', mag=0.76))

    # or, with an astropy Table or a pandas DataFrame
    w.set_table(table)

The columns are described as they are for a tree (see :ref:`above
<sec-widgets-columns>`).  A row can be given as a list, in the order of the
columns, or as a dictionary by the keys of the columns.  The path of a row
is a list of one number: that of the row, counting from 0.

.. py:class:: TableView(columns=None, show_header=True, selection_mode='single', alternate_row_colors=False, show_grid=False, show_row_numbers=False, sortable=False, allow_text_selection=False, dragable=False)

   :Parameters:

       **columns** : list or None
           The columns.  They can also be set later.

       **show_header** : bool
           If `True`, show the titles of the columns

       **selection_mode** : str
           ``'single'`` or ``'multiple'`` to select rows, or ``'cell'`` to
           select cells

       **alternate_row_colors** : bool
           If `True`, every other row has a different background

       **show_grid** : bool
           If `True`, show lines between the cells

       **show_row_numbers** : bool
           If `True`, number the rows

       **sortable** : bool
           If `True`, the user can sort by clicking the title of a column

       **allow_text_selection** : bool
           If `True`, the user can select the text in a cell, where the
           toolkit supports it

       **dragable** : bool
           If `True`, rows can be dragged, where the toolkit supports it

   :Callbacks:

       **selected(widget, rows)**
           The user changed the selection.  `rows` is a list of dictionaries.

       **activated(widget, row, path, key)**
           A row was double-clicked.  `key` is that of the column, if it is
           known.

       **cell_selected(widget, cells)**
           The current or selected cells changed.  Each is a dictionary of
           ``path``, ``col_key`` and ``value``.

       **cell_edited(widget, path, key, old_value, new_value)**
           The user changed a value, by editing it or by using the control in
           the cell

       **cell_action(widget, row, key)**
           The button in a cell was pressed

       **sorted(widget, key, ascending)**
           The user sorted the rows by a column

       **scrolled(widget, h_pct, v_pct)**
           The table was scrolled.  The arguments are fractions from 0.0 to
           1.0.

       **copy(widget, text), cut(widget, text), paste(widget, text)**
           The user copied, cut or pasted cells.  The text has tabs between
           columns and newlines between rows.

.. py:method:: TableView.set_columns(columns)

   Set the columns.

   :Parameters:

       **columns** : list
           The columns

.. py:method:: TableView.insert_column(idx, column)

   Add a column.

   :Parameters:

       **idx** : int
           The number that the column should have

       **column** : tuple, str or dict
           The column

.. py:method:: TableView.append_column(column)

   Add a column after the others.

   :Parameters:

       **column** : tuple, str or dict
           The column

.. py:method:: TableView.delete_column(idx)

   Remove a column.

   :Parameters:

       **idx** : int
           The number of the column

.. py:method:: TableView.get_column_count()

   Get the number of columns.

   :Returns:

       **count** : int
           The number of columns

.. py:method:: TableView.set_data(data)

   Replace the rows.

   :Parameters:

       **data** : list or `~numpy.ndarray`
           The rows, as lists or dictionaries, or an array (which can be
           structured)

.. py:method:: TableView.set_rows(rows)

   Replace the rows.

   :Parameters:

       **rows** : list
           The rows, as lists or dictionaries

.. py:method:: TableView.set_table(table)

   Replace the columns and the rows.

   :Parameters:

       **table** : `~astropy.table.Table` or `~pandas.DataFrame`
           The table to show

.. py:method:: TableView.append_row(values)

   Add a row at the end.

   :Parameters:

       **values** : list or dict
           The row

.. py:method:: TableView.insert_row(idx, values)

   Add a row.

   :Parameters:

       **idx** : int
           The number that the row should have

       **values** : list or dict
           The row

.. py:method:: TableView.delete_row(idx)

   Remove a row.

   :Parameters:

       **idx** : int
           The number of the row

.. py:method:: TableView.clear()

   Remove all of the rows.

.. py:method:: TableView.get_row_count()

   Get the number of rows.

   :Returns:

       **count** : int
           The number of rows

.. py:method:: TableView.get_row(idx)

   Get a row.

   :Parameters:

       **idx** : int
           The number of the row

   :Returns:

       **row** : dict
           The values, by the keys of the columns

   .. note:: Qt and GTK: if the user has typed a new value in a cell, it is
             returned as a string, whatever the type of the column.

.. py:method:: TableView.get_rows()

   Get all of the rows.

   :Returns:

       **rows** : list of dict
           The rows

.. py:method:: TableView.set_cell(row, col, value)

   Change a value.

   :Parameters:

       **row**, **col** : int
           The numbers of the row and column

       **value** : object
           The new value

.. py:method:: TableView.get_selected()

   Get the selected rows.

   :Returns:

       **rows** : list of dict
           The rows

.. py:method:: TableView.get_selected_paths()

   Get the numbers of the selected rows.

   :Returns:

       **paths** : list of list of int
           The paths of the rows

.. py:method:: TableView.set_selected(items)

   Select certain rows and no others.

   :Parameters:

       **items** : list
           The rows

.. py:method:: TableView.select_path(path, state=True)

   Select a row.

   :Parameters:

       **path** : list of int
           The path of the row

       **state** : bool
           If `False`, deselect it instead

.. py:method:: TableView.select_paths(paths, state=True)

   Select several rows.

   :Parameters:

       **paths** : list of list of int
           The paths of the rows

       **state** : bool
           If `False`, deselect them instead

.. py:method:: TableView.select_all(state=True)

   Select everything.

   :Parameters:

       **state** : bool
           If `False`, deselect everything instead

.. py:method:: TableView.clear_selection()

   Deselect everything.

.. py:method:: TableView.select_cell(path, col_key, state=True)

   Select a cell.

   :Parameters:

       **path** : list of int
           The path of the row

       **col_key** : str
           The key of the column

       **state** : bool
           If `False`, deselect it instead

.. py:method:: TableView.select_cells(cells, state=True)

   Select several cells.

   :Parameters:

       **cells** : list of dict
           The cells, each with ``path`` and ``col_key``

       **state** : bool
           If `False`, deselect them instead

.. py:method:: TableView.get_selected_cells()

   Get the selected cells.

   :Returns:

       **cells** : list of dict
           The cells, each with ``path``, ``col_key`` and ``value``

.. py:method:: TableView.clear_cell_selection()

   Deselect the cells.

.. py:method:: TableView.copy_selection()

   Copy the selected cells to the clipboard.

.. py:method:: TableView.cut_selection()

   Copy the selected cells to the clipboard and empty them.

.. py:method:: TableView.paste_selection()

   Paste from the clipboard, starting at the selected cell.

.. py:method:: TableView.set_sortable(tf)

   Say whether the user can sort the rows.

   :Parameters:

       **tf** : bool
           If `True`, they can be sorted

.. py:method:: TableView.sort_by_column(col, ascending=True)

   Sort the rows.

   :Parameters:

       **col** : int
           The number of the column to sort by

       **ascending** : bool
           If `False`, sort in the opposite order

.. py:method:: TableView.set_show_grid(tf)

   Show or hide the lines between the cells.

   :Parameters:

       **tf** : bool
           If `True`, show them

.. py:method:: TableView.set_show_row_numbers(tf)

   Show or hide the row numbers.

   :Parameters:

       **tf** : bool
           If `True`, show them

.. py:method:: TableView.get_scroll_position()

   Get the scroll position.

   :Returns:

       **pos** : tuple of float
           The horizontal and vertical positions, as fractions from 0.0 to 1.0

.. py:method:: TableView.set_scroll_position(h_pct, v_pct)

   Set the scroll position.

   These methods are the same as for a :class:`TreeView`: ``set_editable()``,
   ``set_column_editable()``, ``set_column_width()``,
   ``set_optimal_column_widths()``, ``scroll_to_path()``, ``scroll_to_end()``,
   ``set_font()``, ``set_header_font()``, ``set_cell_padding()``,
   ``set_row_spacing()``, ``set_column_spacing()``, and those for colors.

   :Parameters:

       **h_pct**, **v_pct** : float
           The horizontal and vertical positions, as fractions from 0.0 to 1.0

.. _sec-widgets-containers:

Containers
==========

Containers hold other widgets, and arrange them.  There are containers for
layout, like boxes and grids; others that show one of several pages, like tab
widgets; and windows, which are described in the sections after this one.

Methods common to all containers
--------------------------------

.. py:class:: ContainerBase()

   The base class of the containers.  It is not used by itself.

   :Callbacks:

       **widget-added(widget, child)**
           A widget was added, e.g. with ``add_widget()`` or ``set_widget()``

       **widget-removed(widget, child)**
           A widget was removed

.. py:method:: ContainerBase.get_children()

   Get the widgets in the container.

   :Returns:

       **children** : list
           The widgets

.. py:method:: ContainerBase.num_children()

   Get the number of widgets in the container.

   :Returns:

       **count** : int
           The number of widgets

.. py:method:: ContainerBase.remove(child, delete=False)

   Remove a widget.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to remove

       **delete** : bool
           If `True`, also destroy it, because it won't be used again

   :Raises:

       ValueError or KeyError
           If the widget is not in the container, depending on the toolkit.
           With ``pg`` there is no error.

.. py:method:: ContainerBase.remove_all(delete=False)

   Remove all of the widgets.

   :Parameters:

       **delete** : bool
           If `True`, also destroy them

.. py:method:: ContainerBase.set_border_width(pix)

   Set the space around the contents.

   :Parameters:

       **pix** : int
           The space on every side, in pixels

Box, HBox and VBox
------------------

A row or a column of widgets.  Most layouts are made by putting boxes inside
of boxes.

.. figure:: figures/widget_box.png
   :figclass: h

   An ``HBox`` with three labels, added with different values of `stretch`.

.. py:class:: Box(orientation='horizontal')

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

.. py:class:: HBox()

   A horizontal :class:`Box`.

.. py:class:: VBox()

   A vertical :class:`Box`.

.. py:method:: Box.add_widget(child, stretch=0)

   Add a widget at the end.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to add

       **stretch** : int
           How to share extra space.  With 0, the widget gets only the space
           that it needs; otherwise it gets a part in proportion to this
           number.

.. py:method:: Box.insert_widget(idx, child, stretch=0)

   Add a widget at a certain position.

   :Parameters:

       **idx** : int
           The position, counting from 0

       **child** : :class:`WidgetBase`
           The widget to add

       **stretch** : int
           As for :meth:`add_widget`

.. py:method:: Box.set_spacing(val)

   Set the space between the widgets.

   :Parameters:

       **val** : int
           The space, in pixels

.. py:method:: Box.set_align(align)

   Set where the widgets go if the box is larger than they are, in the
   direction across the box.

   To push widgets to one side of a box, add an empty label that takes the
   rest of the space.  This pattern is often used for the row of buttons at
   the bottom of a plugin:

   .. code-block:: python

       btns = Widgets.HBox()
       btns.set_spacing(3)
       btns.add_widget(Widgets.Button("Close"), stretch=0)
       btns.add_widget(Widgets.Label(''), stretch=1)

   :Parameters:

       **align** : str
           ``'top'``, ``'center'`` or ``'bottom'`` for a horizontal box;
           ``'left'``, ``'center'`` or ``'right'`` for a vertical one

ButtonBox
---------

A row of buttons that all have the same width.

.. figure:: figures/widget_buttonbox.png
   :figclass: h

   A ``ButtonBox`` with its buttons on the right.

.. py:class:: ButtonBox(min_button_width=None, halign='center')

   :Parameters:

       **min_button_width** : int or None
           The smallest width of a button, in pixels

       **halign** : str
           Where the buttons go: ``'left'``, ``'center'`` or ``'right'``

.. py:method:: ButtonBox.add_widget(child)

   Add a button.

   :Parameters:

       **child** : :class:`Button`
           The button

.. py:method:: ButtonBox.set_halign(halign)

   Set where the buttons go.

   :Parameters:

       **halign** : str
           ``'left'``, ``'center'`` or ``'right'``

Frame
-----

A line around another widget, with an optional title in the top part of it.

.. figure:: figures/widget_frame.png
   :figclass: h

   Three ``Frame`` widgets: with a title, with ``title_pos=0.5``, and without a
   title.

.. py:class:: Frame(title=None, title_pos=0.1)

   :Parameters:

       **title** : str or None
           The title.  If `None`, the line is unbroken.

       **title_pos** : float
           Where to put the title.  See :meth:`Frame.set_title_pos`.

.. py:method:: Frame.set_widget(child)

   Set the contents.  This replaces the old contents.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to put in the frame

.. py:method:: Frame.set_text(text)

   Set the title.

   :Parameters:

       **text** : str or None
           The new title, or `None` to remove it

.. py:method:: Frame.set_title_pos(pos)

   Set where the title is in the top line.

   :Parameters:

       **pos** : float
           The part of the free space that is to the left of the title, from
           0.0 (title at the left) to 1.0 (at the right).  Other values raise a
           `ValueError`.

   .. note:: ``pg``: this needs a version of pgwidgets-js after 0.5.3.

.. py:method:: Frame.set_font(font, size=10)

   Set the font of the title.  It doesn't change that of the contents.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

   .. note:: ``pg``: with pgwidgets-js 0.5.3 it changes the font of the
             contents instead.

Expander
--------

A title that the user can click to show or hide what is below it.  It is good
for things that aren't always needed, like instructions.

.. figure:: figures/widget_expander.png
   :figclass: h

   ``Expander`` widgets, closed and opened.

.. py:class:: Expander(title='', notoggle=False)

   :Parameters:

       **title** : str
           The title

       **notoggle** : bool
           If `True`, there is nothing for the user to click; the contents are
           shown and hidden by the program only

   :Callbacks:

       **opened(widget)**
           The contents were shown, by the user or by :meth:`expand`

       **closed(widget)**
           The contents were hidden, by the user or by :meth:`expand`

   .. note:: ``pg``: the callbacks and `notoggle` need a version of
             pgwidgets-js after 0.5.3.

.. py:method:: Expander.set_widget(child, stretch=1)

   Set the contents.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to show and hide

       **stretch** : int
           How much of any extra space the contents get

.. py:method:: Expander.expand(tf)

   Show or hide the contents.

   :Parameters:

       **tf** : bool
           If `True`, show them

.. py:method:: Expander.set_font(font, size=10)

   Set the font of the title.

   :Parameters:

       **font** : str or object
           The name of the font, or a native font object

       **size** : int
           The size in points, if `font` is a name

ScrollArea
----------

A view of another widget that may be too large to show all at once, with
scroll bars.

.. figure:: figures/widget_scrollarea.png
   :figclass: h

   A ``ScrollArea`` with a large image in it.

.. py:class:: ScrollArea()

   In a plugin, :func:`get_oriented_box` makes a box in a scroll area in one
   step.

   :Callbacks:

       **configure(widget, width, height)**
           The size of the area changed

   .. note:: ``pg``: there is no ``'configure'`` callback.

.. py:method:: ScrollArea.set_widget(child)

   Set the contents.  This replaces the old contents.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to scroll

.. py:method:: ScrollArea.scroll_to_end(vertical=True, horizontal=False)

   Scroll to the end.

   :Parameters:

       **vertical** : bool
           If `True`, scroll to the bottom

       **horizontal** : bool
           If `True`, scroll to the right

.. py:method:: ScrollArea.scroll_to_pct(pct, vertical=True, horizontal=False)

   Scroll to a relative position.

   :Parameters:

       **pct** : float
           A fraction from 0.0 (the top or left) to 1.0 (the bottom or right)

       **vertical** : bool
           If `True`, scroll vertically

       **horizontal** : bool
           If `True`, scroll horizontally

Splitter
--------

Widgets in a row or a column, with a divider between each that the user can
drag to change their sizes.

.. figure:: figures/widget_splitter.png
   :figclass: h

   A horizontal ``Splitter`` with two widgets.

.. py:class:: Splitter(orientation='horizontal', thumb_px=8)

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

       **thumb_px** : int
           The thickness of the divider, in pixels

   .. note:: GTK: `thumb_px` has no effect.

   .. note:: ``pg``: there is no `thumb_px`.

.. py:method:: Splitter.add_widget(child)

   Add a widget at the end.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to add

.. py:method:: Splitter.get_sizes()

   Get the sizes of the widgets.

   :Returns:

       **sizes** : list of int
           The width of each if the splitter is horizontal, or else the
           height, in pixels

.. py:method:: Splitter.set_sizes(sizes)

   Set the sizes of the widgets.  They are scaled to fill the splitter, so what
   counts is how large they are compared to each other: ``[100, 300]`` gives a
   fourth of the space to the first widget.  The widgets keep these proportions
   when the splitter is resized.

   :Parameters:

       **sizes** : list of int
           The size of each, as in :meth:`get_sizes`

.. py:method:: Splitter.set_minimum_size(child, min_px)

   Set how small the user can make a widget.

   :Parameters:

       **child** : :class:`WidgetBase`
           A widget in the splitter

       **min_px** : int
           The smallest size, in pixels, or 0 to let the user close it
           entirely

   :Raises:

       KeyError
           If the widget is not in the splitter

GridBox
-------

Widgets in rows and columns.

.. figure:: figures/widget_gridbox.png
   :figclass: h

   A ``GridBox`` with two rows and three columns.

.. py:class:: GridBox(rows=1, columns=1)

   :Parameters:

       **rows**, **columns** : int
           The number of rows and columns

.. py:method:: GridBox.add_widget(child, row, col)

   Add a widget.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to add

       **row**, **col** : int
           Where to put it, counting from 0

.. py:method:: GridBox.get_widget_at_cell(row, col)

   Get the widget at a certain place.

   :Parameters:

       **row**, **col** : int
           The place

   :Returns:

       **child** : :class:`WidgetBase`
           The widget

.. py:method:: GridBox.get_row_column_count()

   Get the number of rows and columns.

   :Returns:

       **counts** : tuple of int
           The number of rows and of columns

.. py:method:: GridBox.resize_grid(rows, columns)

   Set the number of rows and columns.  This is seldom needed, since the grid
   grows as widgets are added.

   :Parameters:

       **rows**, **columns** : int
           The number of rows and columns

   .. note:: ``pg``: this does nothing.

.. py:method:: GridBox.insert_row(index, widgets=None)

   Add a row.

   :Parameters:

       **index** : int
           The number that the row should have

       **widgets** : list or None
           The widgets to put in it, one for each column

   :Raises:

       ValueError
           If the number of widgets is wrong

.. py:method:: GridBox.append_row(widgets)

   Add a row at the end.

   :Parameters:

       **widgets** : list
           The widgets to put in it, one for each column

.. py:method:: GridBox.delete_row(index)

   Remove a row.

   :Parameters:

       **index** : int
           The number of the row

   .. note:: ``pg`` can do the same with columns: ``insert_column(index,
             widgets)``, ``append_column(widgets)`` and
             ``delete_column(index)``.

.. py:method:: GridBox.set_spacing(val)

   Set the space between the widgets.

   :Parameters:

       **val** : int
           The space, in pixels

.. py:method:: GridBox.set_row_spacing(val)

   Set the space between the rows.

   :Parameters:

       **val** : int
           The space, in pixels

.. py:method:: GridBox.set_column_spacing(val)

   Set the space between the columns.

   :Parameters:

       **val** : int
           The space, in pixels

.. py:method:: GridBox.set_row_stretch(row, stretch)

   Set the share of the extra height that a row gets.  If this is set for some
   rows, the others only get the height that they need.

   The stretch stays with the row if others are inserted or deleted.

   :Parameters:

       **row** : int
           The row, counting from 0.  It may be one that is added later.

       **stretch** : int
           The share, relative to that of the other rows; 0 (the default) for
           none.  Negative values raise a `ValueError`.

   For example, for a label above and to the left of a large text area::

       grid = Widgets.GridBox(rows=2, columns=2)
       grid.add_widget(Widgets.Label("Notes"), 0, 0)
       grid.add_widget(Widgets.TextArea(editable=True), 1, 1)
       grid.set_row_stretch(1, 1)
       grid.set_column_stretch(1, 1)

   .. note:: GTK: the rows that stretch get equal shares of the extra space,
             whatever their values.

   .. note:: ``pg``: this needs a version of pgwidgets-js after 0.5.3, and has
             no effect with 0.5.3.

.. py:method:: GridBox.set_column_stretch(col, stretch)

   Set the share of the extra width that a column gets.  This works like
   :meth:`GridBox.set_row_stretch`, with the same notes.

   :Parameters:

       **col** : int
           The column, counting from 0

       **stretch** : int
           The share, relative to that of the other columns; 0 for none

FixedLayout
-----------

Widgets placed at certain coordinates.

.. figure:: figures/widget_fixedlayout.png
   :figclass: h

   A ``FixedLayout`` with two labels.

A :class:`Box` or a :class:`GridBox` is nearly always a better choice, because
it adapts to the size of the window and the fonts.

.. py:class:: FixedLayout()

.. py:method:: FixedLayout.add_widget(child, x_px, y_px)

   Add a widget.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to add

       **x_px**, **y_px** : int
           The place of its top left corner, in pixels

TabWidget
---------

Pages with tabs to choose between them.

.. figure:: figures/widget_tabwidget.png
   :figclass: h

   A ``TabWidget`` with three pages, which can be closed.

.. py:class:: TabWidget(tabpos='top', reorderable=False, movable=False, detachable=False, group=0, closable=False)

   Tabs can be detached only if a function is registered for
   ``'page-detach'``.  If you just want a new window for them, do this:

   .. code-block:: python

       tabw = Widgets.TabWidget(movable=True, detachable=True)

       def detached(w, child):
           new_tabw = w.make_detached_window(child)
           new_tabw.add_callback('page-detach', detached)

       tabw.add_callback('page-detach', detached)

   :Parameters:

       **tabpos** : str
           Where the tabs are: ``'top'``, ``'bottom'``, ``'left'`` or
           ``'right'``

       **reorderable** : bool
           If `True`, the user can drag tabs to change their order

       **movable** : bool
           If `True`, the user can drag tabs to other tab widgets of the same
           `group`

       **detachable** : bool
           If `True`, the user can drag tabs out of the program, to make new
           windows

       **group** : int
           The group of tab widgets that this one belongs to

       **closable** : bool
           If `True`, each tab has a button to close it

   :Callbacks:

       **page-switch(widget, child)**
           Another page is shown.  This is also made if the program changes
           the page.

       **page-close(widget, child)**
           The user pressed the button to close a tab.  The page is not closed
           unless the function does so, with ``widget.remove(child)``.

       **page-move(widget, source, child)**
           A tab was dragged here from the tab widget `source`

       **page-detach(widget, child)**
           A tab was dragged out of the program.  It has been removed from
           this widget, and the function should give it a new home.

   .. note:: GTK: tabs can't be detached under Wayland, because GTK doesn't
             tell the program where the tab was dropped.  It works under X11.

   .. note:: ``pg``: to detach a tab, the user drops it on the background of
             the page.

.. py:method:: TabWidget.add_widget(child, title='')

   Add a page at the end.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the page

       **title** : str
           The text on the tab

.. py:method:: TabWidget.insert_widget(idx, child, title='')

   Add a page at a certain position.

   :Parameters:

       **idx** : int
           The position, counting from 0

       **child** : :class:`WidgetBase`
           The contents of the page

       **title** : str
           The text on the tab

.. py:method:: TabWidget.get_index()

   Get the number of the page that is shown.

   :Returns:

       **idx** : int
           The number, counting from 0

.. py:method:: TabWidget.set_index(idx)

   Show a page.  This makes the ``'page-switch'`` callback, if another page was
   shown.

   :Parameters:

       **idx** : int
           The number of the page

.. py:method:: TabWidget.index_of(child)

   Find a page.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the page

   :Returns:

       **idx** : int
           The number of the page, or -1 if it isn't found

.. py:method:: TabWidget.index_to_widget(idx)

   Get the contents of a page.

   :Parameters:

       **idx** : int
           The number of the page

   :Returns:

       **child** : :class:`WidgetBase`
           The contents

.. py:method:: TabWidget.set_tab_title(child, title)

   Change the text on a tab.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the page

       **title** : str
           The new text

.. py:method:: TabWidget.set_tab_position(tabpos)

   Set where the tabs are.

   :Parameters:

       **tabpos** : str
           ``'top'``, ``'bottom'``, ``'left'`` or ``'right'``

.. py:method:: TabWidget.highlight_tab(idx, tf)

   Show a tab in another color, to draw attention to it.

   :Parameters:

       **idx** : int
           The number of the page

       **tf** : bool
           If `False`, go back to the normal color

.. py:method:: TabWidget.make_detached_window(child, title=None)

   Put a page that was detached in a new window, with a tab widget like this
   one.  The window closes when its last page is moved away.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the page

       **title** : str or None
           The title of the window, or `None` for that of the tab

   :Returns:

       **tabw** : :class:`TabWidget`
           The new tab widget

StackWidget
-----------

Pages of which one is shown, without tabs.  The program chooses which.

.. figure:: figures/widget_stackwidget.png
   :figclass: h

   A ``StackWidget`` that shows its second page.

.. py:class:: StackWidget()

   :Callbacks:

       **page-switch(widget, child)**
           Another page is shown

.. py:method:: StackWidget.add_widget(child, title='')

   Add a page at the end.

   ``get_index()``, ``set_index()``, ``index_of()`` and ``index_to_widget()``
   are the same as for a :class:`TabWidget`.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the page

       **title** : str
           A name for the page, which isn't shown

MDIWidget
---------

An area with windows inside of it, which the user can move, resize, minimize
and maximize.

.. figure:: figures/widget_mdiwidget.png
   :figclass: h

   An ``MDIWidget`` with two windows.

.. py:class:: MDIWidget(tabpos='top', mode='mdi', closable=True)

   :Parameters:

       **tabpos** : str
           Where the tabs are, in ``'tabs'`` mode

       **mode** : str
           ``'mdi'`` for windows, or ``'tabs'`` to show the contents like a
           :class:`TabWidget`

       **closable** : bool
           If `True`, each window has a button to close it

   :Callbacks:

       **page-switch(widget, child)**
           Another window became the active one

       **page-close(widget, child)**
           The user pressed the button to close a window.  It is not closed
           unless the function does so, with ``widget.remove(child)``.

   .. note:: GTK and ``pg``: `tabpos` and `mode` have no effect; there are
             always windows.

.. py:method:: MDIWidget.add_widget(child, title='')

   Add a window.

   ``get_index()``, ``set_index()``, ``index_of()``, ``index_to_widget()`` and
   ``set_tab_title()`` are the same as for a :class:`TabWidget`.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the window

       **title** : str
           The title

   :Returns:

       **subwin** : object
           The window.  It has many of the methods of a :class:`TopLevel`:
           ``resize()``, ``get_size()``, ``move()``, ``get_pos()``,
           ``raise_()``, ``lower()``, ``set_title()``, ``maximize()``,
           ``unmaximize()``, ``is_maximized()``, ``iconify()`` and
           ``uniconify()``.

           It makes the callback ``'close'`` when the user presses the button
           to close it, as well as ``'page-close'`` of the ``MDIWidget``.

   .. note:: ``pg``: ``lower()``, ``maximize()``, ``iconify()`` and the methods
             that go with them need a version of pgwidgets-js after 0.5.3.

.. py:method:: MDIWidget.get_child_size(child)

   Get the size of a window.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the window

   :Returns:

       **size** : tuple of int
           The width and height, in pixels

.. py:method:: MDIWidget.get_child_position(child)

   Get the position of a window.

   :Parameters:

       **child** : :class:`WidgetBase`
           The contents of the window

   :Returns:

       **pos** : tuple of int
           The X and Y coordinates, in pixels

.. py:method:: MDIWidget.tile_panes()

   Arrange the windows side by side.

.. py:method:: MDIWidget.cascade_panes()

   Arrange the windows on top of each other, each a little lower and to the
   right of the last.

.. py:method:: MDIWidget.get_mode()

   Get the mode.

   :Returns:

       **mode** : str
           ``'mdi'`` or ``'tabs'``

   .. note:: ``pg``: this method and the next two don't exist.

.. py:method:: MDIWidget.set_mode(mode)

   Set the mode.

   :Parameters:

       **mode** : str
           ``'mdi'`` or ``'tabs'``

   .. note:: GTK: this does nothing.

.. py:method:: MDIWidget.use_tabs(tf)

   Set the mode.

   :Parameters:

       **tf** : bool
           If `True`, use the ``'tabs'`` mode, else ``'mdi'``

   .. note:: GTK: this does nothing.

Toolbars and menus
==================

Toolbar
-------

A row or column of buttons, for the commands that are used most.

.. figure:: figures/widget_toolbar.png
   :figclass: h

   A ``Toolbar`` with buttons, a button that stays down, and a menu.

.. py:class:: Toolbar(orientation='horizontal')

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

   If the toolbar is too small for its contents, there are buttons to get to
   the rest.

.. py:method:: Toolbar.add_action(text, toggle=False, iconpath=None, iconsize=None)

   Add a button.

   :Parameters:

       **text** : str
           The text on the button

       **toggle** : bool
           If `True`, the button stays down when pressed, until it is pressed
           again

       **iconpath** : str or None
           The path of an image file, to show an icon

       **iconsize** : tuple of int or None
           The width and height of the icon

   :Returns:

       **action** : :class:`WidgetBase`
           An object for the button, with the ``'activated'`` callback.  If
           `toggle` is `True`, the callback has the state as an argument, and
           the object has the methods ``get_state()`` and ``set_state(tf)``.

.. py:method:: Toolbar.add_widget(child)

   Add another kind of widget.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to add

.. py:method:: Toolbar.add_menu(text, menu=None, mtype='tool')

   Add a button that pops up a menu.

   :Parameters:

       **text** : str
           The text on the button

       **menu** : :class:`Menu` or None
           The menu, or `None` to make a new one

       **mtype** : str
           ``'tool'`` to look like a button of the toolbar, or ``'mbar'`` to
           look like a menu bar

   :Returns:

       **menu** : :class:`Menu`
           The menu

.. py:method:: Toolbar.add_separator()

   Add a line between buttons.

.. py:method:: Toolbar.add_spacer()

   Add a space that pushes what is added after it to the other end.

Menu
----

A menu that pops up.

.. figure:: figures/widget_menu.png
   :figclass: h

   A ``Menu`` with a checked item and a menu inside of it.

.. code-block:: python

    menu = Widgets.Menu()
    item = menu.add_name("Show grid", checkable=True)
    item.add_callback('activated', lambda w, tf: show_grid(tf))
    recent = menu.add_menu("Recent")
    for path in paths:
        item = recent.add_name(path)
        item.add_callback('activated', open_file, path)

(Here, ``open_file`` is called with the item and the path.)

.. py:class:: Menu()

.. py:method:: Menu.add_name(name, checkable=False, iconpath=None, iconsize=None, icon_only=False)

   Add an item.

   :Parameters:

       **name** : str
           The text of the item

       **checkable** : bool
           If `True`, the item can be on or off, and shows a check mark

       **iconpath** : str or None
           The path of an image file, to show an icon

       **iconsize** : tuple of int or None
           The width and height of the icon

       **icon_only** : bool
           If `True`, show the icon without the text

   :Returns:

       **item** : :class:`MenuAction`
           The item

.. py:method:: Menu.add_menu(name, iconpath=None, iconsize=None, icon_only=False)

   Add a menu inside of this one.

   :Parameters:

       **name** : str
           The text of the item

       **iconpath**, **iconsize**, **icon_only** : see above
           As for :meth:`add_name`

   :Returns:

       **menu** : :class:`Menu`
           The new menu

   .. note:: ``pg``: there is another parameter, `menu`, after `name`.  Give
             the others by keyword.

.. py:method:: Menu.add_separator()

   Add a line between items.

.. py:method:: Menu.add_widget(child)

   Add an item that was made separately.

   :Parameters:

       **child** : :class:`MenuAction`
           The item

.. py:method:: Menu.get_menu(name)

   Get a menu that was added to this one.

   :Parameters:

       **name** : str
           The text of its item

   :Returns:

       **menu** : :class:`Menu`
           The menu

   :Raises:

       KeyError
           If there is none by that name

.. py:method:: Menu.popup(widget=None)

   Show the menu.

   :Parameters:

       **widget** : :class:`WidgetBase` or None
           A widget to show it next to.  Some toolkits show it at the mouse
           pointer.

MenuAction
----------

An item in a menu.  They are usually made by :meth:`Menu.add_name`.

.. py:class:: MenuAction(text=None, checkable=False, iconpath=None, iconsize=None, icon_only=False)

   The parameters are the same as for :meth:`Menu.add_name`.

   :Callbacks:

       **activated(widget)**
           The item was chosen

       **activated(widget, state)**
           For a checkable item, `state` is `True` if it is now on

.. py:method:: MenuAction.get_state()

   Get the state of a checkable item.

   :Returns:

       **tf** : bool
           `True` if it is on

.. py:method:: MenuAction.set_state(tf)

   Set the state of a checkable item.

   :Parameters:

       **tf** : bool
           If `True`, turn it on

   :Raises:

       ValueError
           If the item isn't checkable

.. py:method:: MenuAction.set_icon(iconpath, iconsize=None)

   Set the icon.

   :Parameters:

       **iconpath** : str
           The path of an image file

       **iconsize** : tuple of int or None
           The width and height of the icon

   .. note:: ``set_enabled()`` and ``set_tooltip()`` work for menu items with
             every toolkit.  With GTK 4, a tooltip that is changed while the
             menu is open shows when it is opened again.

Menubar
-------

A row of menus, usually at the top of a window.

.. figure:: figures/widget_menubar.png
   :figclass: h

   A ``Menubar`` with three menus.

.. py:class:: Menubar()

.. py:method:: Menubar.add_name(name, iconpath=None, iconsize=None, icon_only=False)

   Add a new menu.

   :Parameters:

       **name** : str
           The title of the menu

       **iconpath**, **iconsize**, **icon_only** : see above
           As for :meth:`Menu.add_name`

   :Returns:

       **menu** : :class:`Menu`
           The menu

.. py:method:: Menubar.add_widget(child, name)

   Add a menu that was made separately.

   :Parameters:

       **child** : :class:`Menu`
           The menu

       **name** : str
           The title of the menu

.. py:method:: Menubar.get_menu(name)

   Get a menu.

   :Parameters:

       **name** : str
           The title of the menu

   :Returns:

       **menu** : :class:`Menu`
           The menu

   :Raises:

       KeyError
           If there is none by that name

Windows and dialogs
===================

TopLevel
--------

A window.

.. figure:: figures/widget_toplevel.png
   :figclass: h

   The contents of a ``TopLevel`` with a menu bar and a status bar.  The title
   bar is added by the desktop.

.. py:class:: TopLevel(title=None, iconpath=None, closeable=True)

   Windows are usually made by :meth:`Application.make_window`, which also
   registers them with the application.

   :Parameters:

       **title** : str or None
           The title

       **iconpath** : str or None
           The path of an image file for the icon, or `None` for that of Ginga

       **closeable** : bool
           If `False`, the window has no button to close it

   :Callbacks:

       **close(widget)**
           The user wants to close the window.  It stays open unless the
           function does something about it, such as calling
           ``widget.delete()`` or quitting the application.

   .. note:: ``pg``: a window is drawn inside of the web page.  There is no
             `iconpath`; use :meth:`set_icon`.  The extra parameters
             `moveable` and `resizable` say what the user can do with it.

.. py:method:: TopLevel.set_widget(child)

   Set the contents.

   :Parameters:

       **child** : :class:`WidgetBase`
           The widget to put in the window, usually a :class:`VBox`

.. py:method:: TopLevel.set_title(title)

   Set the title.

   :Parameters:

       **title** : str
           The new title

.. py:method:: TopLevel.set_icon(iconpath)

   Set the icon.

   :Parameters:

       **iconpath** : str
           The path of an image file

   .. note:: GTK 4: this does nothing.

.. py:method:: TopLevel.move(x, y)

   Move the window.

   :Parameters:

       **x**, **y** : int
           The new position, in pixels

   .. note:: GTK 4: this does nothing.  With other toolkits it doesn't work
             under Wayland, where programs may not place their own windows.

.. py:method:: TopLevel.raise_()

   Bring the window in front of others.

.. py:method:: TopLevel.lower()

   Put the window behind others.

   .. note:: GTK 4: this does nothing.

.. py:method:: TopLevel.close()

   Make the ``'close'`` callback, as if the user had pressed the button.

.. py:method:: TopLevel.maximize()

   Make the window as large as the screen.  See also ``unmaximize()`` and
   ``is_maximized()``.

   .. note:: ``pg``: the window gets as large as the web page.

.. py:method:: TopLevel.fullscreen()

   Show the window without borders on the entire screen.  See also
   ``unfullscreen()`` and ``is_fullscreen()``.

   .. note:: ``pg``: the window fills the web page.  This needs a version of
             pgwidgets-js after 0.5.3.

.. py:method:: TopLevel.iconify()

   Minimize the window.  See also ``uniconify()``.

   .. note:: ``pg``: the title bar goes to the bottom of the web page.

Dialog
------

A window that asks the user something, with buttons at the bottom.

.. figure:: figures/widget_dialog.png
   :figclass: h

   A ``Dialog`` with a label and a text entry added to it.

.. code-block:: python

    dialog = Widgets.Dialog(title="Rename", buttons=[("OK", 1), ("Cancel", 0)],
                            parent=top, autoclose=True)
    entry = Widgets.TextEntry(text=name)
    dialog.get_content_area().add_widget(entry)

    def answered(w, val):
        w.hide()
        if val == 1:
            rename(entry.get_text())

    dialog.add_callback('activated', answered)
    dialog.show()

Note that ``show()`` does not wait for an answer.  Do what follows in the
function that is registered for the callback.

.. py:class:: Dialog(title='', flags=DIALOG_FLAGS_ONTOP, buttons=[], parent=None, modal=False, autoclose=False)

   :Parameters:

       **title** : str
           The title

       **flags** : int
           ``DIALOG_FLAGS_ONTOP`` keeps the dialog in front of its parent; 0
           doesn't

       **buttons** : list of tuple
           The text and the value of each button.  Use whole numbers for the
           values.

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

       **modal** : bool
           If `True`, the user can't use the other windows until the dialog is
           closed

       **autoclose** : bool
           If `True`, hide the dialog when the user closes it with the button
           in the title bar

   :Callbacks:

       **activated(widget, value)**
           A button was pressed.  The dialog stays open until the function
           hides or deletes it.

       **close(widget)**
           The user closed the dialog without pressing one of its buttons

   A dialog also has ``set_title()``, ``close()`` and the other methods of a
   :class:`TopLevel`.

   .. note:: ``pg``: ``raise_()``, ``lower()``, ``maximize()``,
             ``fullscreen()``, ``iconify()`` and the methods that go with them
             need a version of pgwidgets-js after 0.5.3.

.. py:method:: Dialog.get_content_area()

   Get the place to put the contents.

   :Returns:

       **box** : :class:`VBox`
           A box.  Use its ``add_widget()``.

.. py:method:: Dialog.add_button(btn, val)

   Add a button.

   :Parameters:

       **btn** : :class:`Button`
           The button

       **val** : int
           The value for the callback

.. py:method:: Dialog.popup(parent=None)

   Show the dialog.  ``show()`` does the same.

   :Parameters:

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

   .. note:: ``pg``: the parameters are ``popup(x=None, y=None)``, for the
             position in the page.  This is so for the other dialogs, too;
             ``popup()`` without parameters works with every toolkit.

MessageDialog
-------------

A :class:`Dialog` with an icon and a message.

.. figure:: figures/widget_messagedialog.png
   :figclass: h

   A ``MessageDialog`` for a question.

.. py:class:: MessageDialog(title='', flags=DIALOG_FLAGS_ONTOP, buttons=[('Dismiss', 0)], parent=None, modal=False, autoclose=False)

   The parameters and callbacks are the same as for a :class:`Dialog`.

.. py:method:: MessageDialog.set_message(category, text, title=None)

   Set the message.

   :Parameters:

       **category** : str
           The kind of message, which chooses the icon: ``'info'``,
           ``'question'``, ``'warning'`` or ``'error'``

       **text** : str
           The message

       **title** : str or None
           A new title for the dialog

.. py:method:: MessageDialog.set_category_icon(category, iconpath, size=(64, 64))
   :classmethod:

   Set the icon for a kind of message, which can be a new kind.

   :Parameters:

       **category** : str
           The kind of message

       **iconpath** : str
           The path of an image file

       **size** : tuple of int
           The width and height

ColorDialog
-----------

A dialog to choose a color.

.. figure:: figures/widget_colordialog.png
   :figclass: h

   A ``ColorDialog``.  With GTK 4, and in a browser, it looks quite different.

.. py:class:: ColorDialog(title='', initial_color='blue', parent=None, modal=False)

   :Parameters:

       **title** : str
           The title

       **initial_color** : str
           The color to start with

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

       **modal** : bool
           If `True`, the user can't use the other windows until the dialog is
           closed

   :Callbacks:

       **activated(widget, color)**
           The user chose a color.  `color` is a tuple of numbers from 0.0 to
           1.0 for red, green and blue, and perhaps alpha.

       **pick(widget, color)**
           The user is trying a color, but hasn't chosen it yet

       **close(widget)**
           The user closed the dialog, instead of choosing a color

   .. note:: GTK 4: this is GTK's own dialog.  It has no ``'pick'`` callback,
             the default for `modal` is `True`, and it isn't a widget: only
             the methods here, and ``show()``, ``hide()`` and ``set_title()``,
             can be used.

.. py:method:: ColorDialog.get_color(format='tuple')

   Get the color.

   :Parameters:

       **format** : str
           ``'tuple'`` (as above) or ``'hex'`` (a string like ``'#ff0000'``)

   :Returns:

       **color** : tuple or str
           The color

.. py:method:: ColorDialog.set_color(color)

   Set the color.

   :Parameters:

       **color** : str
           The new color

.. py:method:: ColorDialog.popup(parent=None)

   Show the dialog.

   :Parameters:

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

FileDialog
----------

A dialog to choose a file or a folder.

.. figure:: figures/widget_filedialog.png
   :figclass: h

   A ``FileDialog``.  It may be the one of your desktop, and look different.

.. code-block:: python

    dialog = Widgets.FileDialog(title="Open a file", parent=top)
    dialog.set_mode('file')
    dialog.add_ext_filter("FITS files", 'fits')
    dialog.add_ext_filter("FITS files", 'fits.gz')
    dialog.add_callback('activated', lambda w, paths: open_file(paths[0]))
    dialog.popup()

.. py:class:: FileDialog(title='', parent=None, modal=False)

   :Parameters:

       **title** : str
           The title

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

       **modal** : bool
           If `True`, the user can't use the other windows until the dialog is
           closed

   :Callbacks:

       **activated(widget, paths)**
           The user chose something.  `paths` is always a list, even if it is
           for one file.

       **close(widget)**
           The user closed the dialog, instead of choosing something

   .. note:: GTK 4: this is GTK's own dialog.  The default for `modal` is
             `True`, and it isn't a widget: only the methods here, and
             ``show()``, ``hide()`` and ``set_title()``, can be used.

   .. note:: ``pg``: this shows the files of the computer that the program
             runs on.  To let users choose files on their own computers and
             upload them, there is ``BrowserFileDialog(title='', parent=None,
             mode='file', accept='')``, which opens the browser's own dialog.
             It exists only with ``pg``.

.. py:method:: FileDialog.set_mode(mode)

   Set what to choose.

   :Parameters:

       **mode** : str
           ``'file'`` (one file), ``'files'`` (one or more), ``'save'`` (a
           file that may not exist yet) or ``'directory'`` (a folder)

.. py:method:: FileDialog.set_directory(path)

   Set the folder to start in.

   :Parameters:

       **path** : str
           The path of the folder

   :Raises:

       ValueError
           If the folder doesn't exist

.. py:method:: FileDialog.set_filename(path)

   Set the file to suggest.

   :Parameters:

       **path** : str
           The name of the file, or its path to set the folder as well

.. py:method:: FileDialog.add_ext_filter(category, file_ext)

   Show only certain files.  This can be called several times.

   :Parameters:

       **category** : str
           A description, e.g. ``"FITS files"``

       **file_ext** : str
           An extension, e.g. ``'fits'``

.. py:method:: FileDialog.clear_filters()

   Remove the filters.

.. py:method:: FileDialog.popup(parent=None)

   Show the dialog.

   :Parameters:

       **parent** : :class:`TopLevel` or None
           The window that the dialog belongs to

The application
===============

Application
-----------

The object that runs the program.  Make one before any other widget.  (In a
plugin for the reference viewer, this has been done.)

.. py:class:: Application(logger=None, settings=None)

   :Parameters:

       **logger** : `~logging.Logger` or None
           A logger for messages

       **settings** : `~ginga.misc.Settings.SettingGroup` or None
           Settings for the application

   :Callbacks:

       **shutdown(app)**
           The application is about to quit

       **close(app)**
           Something asked the application to close (see :meth:`close`)

   .. note:: ``pg``: there are more parameters for the web server, including
             `host` (``'localhost'`` by default) and `port` (9909 by default).
             Give all of the parameters by keyword.

.. py:method:: Application.make_window(title=None)

   Make a window.

   :Parameters:

       **title** : str or None
           The title

   :Returns:

       **w** : :class:`TopLevel`
           The window, which isn't shown yet

.. py:method:: Application.make_timer()

   Make a timer.

   :Returns:

       **timer** : :class:`Timer`
           The timer

.. py:method:: Application.mainloop()

   Run the program, until :meth:`quit` is called.

.. py:method:: Application.quit()

   Stop the program.  This makes the ``'shutdown'`` callback.

.. py:method:: Application.close()

   Make the ``'close'`` callback, to let the program ask the user first.

.. py:method:: Application.process_events()

   Let the toolkit handle what is waiting, during a long computation.  It is
   better to run long computations in another thread.

   .. note:: ``pg``: this does nothing when it is running in-situ.

.. py:method:: Application.get_screen_size()

   Get the size of the screen.

   :Returns:

       **size** : tuple of int
           The width and height, in pixels

.. py:method:: Application.register_font(family, path, weight='normal', style='normal')

   Load a font from a file, so that it can be used by name.

   :Parameters:

       **family** : str
           The name to use for it

       **path** : str
           The path of the font file

       **weight** : str
           ``'normal'`` or ``'bold'``

       **style** : str
           ``'normal'`` or ``'italic'``

.. py:method:: Application.set_default_font(family, size=None, weight=None, style=None)

   Set the font that is used for ``'sans'``.

   :Parameters:

       **family** : str
           The name of the font

       **size**, **weight**, **style** : int, str and str
           More about the font.  Not all toolkits use these.

.. py:method:: Application.open_url(url)

   Show a web page in the user's browser.

   :Parameters:

       **url** : str
           The address of the page

.. py:method:: Application.get_url()

   Get the address to visit to use the program.

   :Returns:

       **url** : str or None
           The address, or `None` if the toolkit isn't ``pg``

.. py:method:: Application.is_web_backend()

   Find out whether the widgets are in a web page.

   :Returns:

       **tf** : bool
           `True` with ``pg``

   .. note:: ``pg``: there is also ``is_in_situ()``, which is `True` if Python
             is running inside of the page.  It doesn't exist with other
             toolkits, so check ``is_web_backend()`` first.

Timer
-----

Calls a function after some time.  Make one with
:meth:`Application.make_timer`.

.. code-block:: python

    def tick(timer):
        clock.set_text(time.strftime("%H:%M:%S"))
        timer.start(1.0)

    timer = app.make_timer()
    timer.add_callback('expired', tick)
    timer.start(1.0)

A program can keep data of its own in the attribute ``data``, which is a
``Bunch``.

.. py:class:: Timer(duration=0.0)

   :Parameters:

       **duration** : float
           The time, in seconds, if it isn't given to :meth:`start`

   :Callbacks:

       **expired(timer)**
           The time is up.  This is made once each time that the timer is
           started.

       **canceled(timer)**
           The timer was stopped by :meth:`cancel`

.. py:method:: Timer.start(duration=None)

   Start the timer, or start it again.

   :Parameters:

       **duration** : float or None
           The time, in seconds

.. py:method:: Timer.stop()

   Stop the timer.  No callback is made.

.. py:method:: Timer.cancel()

   Stop the timer, and make the ``'canceled'`` callback.

.. py:method:: Timer.cond_set(time_sec)

   Start the timer, unless it is already running.

   :Parameters:

       **time_sec** : float
           The time, in seconds

.. py:method:: Timer.is_set()

   Find out whether the timer is running.

   :Returns:

       **tf** : bool
           `True` if it is

.. py:method:: Timer.time_left()

   Get the time that is left.

   :Returns:

       **sec** : float
           The time, in seconds

.. py:method:: Timer.elapsed_time()

   Get the time since the timer was started.

   :Returns:

       **sec** : float
           The time, in seconds

.. _sec-widgets-orientation:

Adapting to the shape of a plugin's area
========================================

A plugin may be shown in a tall, narrow area at the side of the window, or in
a wide one below the image.  These functions help it to make good use of
either.  Nearly all plugins begin with the first one.

.. py:function:: get_oriented_box(container, scrolled=True, fill=False, aspect=2.0, orientation=None)

   Make a box that suits the shape of a container.

   :Parameters:

       **container** : :class:`WidgetBase`
           The widget that the box will go in, such as the `container` that is
           passed to ``build_gui()`` of a plugin

       **scrolled** : bool
           If `True`, put the box in a :class:`ScrollArea`

       **fill** : bool
           If `True`, the box also expands in the direction across it

       **aspect** : float
           The box is horizontal if the width of the container is more than
           this many times its height

       **orientation** : str or None
           ``'horizontal'`` or ``'vertical'`` to choose it yourself

   :Returns:

       **box** : :class:`Box`
           The box to add widgets to

       **sw** : :class:`ScrollArea` or None
           The scroll area, which is what to add to the container.  `None` if
           `scrolled` is `False`; then add the box.

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

.. py:function:: get_orientation(container, aspect=1.0)

   Find out which orientation suits a container.

   :Parameters:

       **container** : :class:`WidgetBase`
           The container

       **aspect** : float
           As above

   :Returns:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

.. py:function:: get_opposed_box(orientation)

   Make a box that goes the other way.

   :Parameters:

       **orientation** : str
           ``'horizontal'`` or ``'vertical'``

   :Returns:

       **box** : :class:`Box`
           A :class:`VBox` for ``'horizontal'``, or an :class:`HBox` for
           ``'vertical'``

.. _sec-widgets-build-info:

Building a GUI with build_info()
================================

Many GUIs, and those of plugins in particular, consist mostly of rows of
labels, entries and buttons that should line up.  Making each of them, and
putting them in a grid, takes many lines of code.  ``build_info()`` does it
all from a description, called the *captions*:

.. code-block:: python

    captions = (("Object:", 'label', "Object", 'llabel'),
                ("Exposure:", 'label', "Exposure", 'spinfloat',
                 "sec", 'llabel'),
                ("Filter:", 'label', "Filter", 'combobox'),
                ("Title:", 'label', "Title", 'entryset'),
                ("Guide", 'checkbox', "Start", 'button', "Stop", 'button'))

    w, b = Widgets.build_info(captions)

    b.object.set_text("M31")
    b.exposure.set_limits(0.0, 3600.0, incr_value=1.0)
    b.exposure.set_value(300.0)
    for name in ('g', 'r', 'i'):
        b.filter.append_text(name)
    b.filter.set_text('r')
    b.title.set_text("test")
    b.guide.set_state(True)
    b.start.add_callback('activated', start_cb)

.. figure:: figures/widget_build_info.png
   :figclass: h

   The result of the code above.

.. py:function:: build_info(captions, orientation='vertical')

   Make a grid of widgets.

   :Parameters:

       **captions** : sequence of tuple
           The description.  There is one tuple for each row, made up of pairs
           of a title and a type, one pair for each column.

       **orientation** : str
           The orientation of the box that the result will be put in, as
           returned by :func:`get_oriented_box`.  At present this makes no
           visible difference.

   :Returns:

       **w** : :class:`WidgetBase`
           The widget that contains all of the others.  Add this to your GUI.

       **b** : `~ginga.misc.Bunch.Bunch`
           The widgets by name, e.g. ``b.exposure`` or ``b['exposure']``

   :Raises:

       ValueError
           If the longest row isn't made up of pairs, or if there is a type
           that isn't known

The captions
------------

Each row is a tuple that goes ``title, type, title, type, ...``.  The rows
don't have to have the same length: the columns at the end of a short one are
left empty.  To leave a column empty in the middle of a row, use the type
``'spacer'``.

These are the types:

================================  ============================================
Type                              Widget
================================  ============================================
``label``                         :class:`Label` with the title, aligned to
                                  the right, to go before another widget
``llabel``                        :class:`Label` with the title, aligned to
                                  the left, to show a value or a unit
``entry``, ``textentry``          :class:`TextEntry`
``entryset``, ``textentryset``    :class:`TextEntrySet`
``textarea``                      :class:`TextArea` that can be edited
``button``                        :class:`Button` with the title on it
``togglebutton``                  :class:`ToggleButton` with the title on it
``checkbox``, ``checkbutton``     :class:`CheckBox` with the title next to it
``radiobutton``                   :class:`RadioButton` with the title next to
                                  it (in a group by itself)
``combobox``                      :class:`ComboBox`
``comboboxedit``                  :class:`ComboBox` that can be typed in
``spinbox``, ``spinbutton``       :class:`SpinBox` for `int` numbers
``spinfloat``                     :class:`SpinBox` for `float` numbers
``hslider``, ``hscale``           :class:`Slider`, horizontal
``vslider``, ``vscale``           :class:`Slider`, vertical
``dial``                          :class:`Dial`
``progress``                      :class:`ProgressBar`
``hbox``, ``vbox``                :class:`HBox` or :class:`VBox`, empty
``toolbar``                       :class:`Toolbar`, empty
``menubar``                       :class:`Menubar`, empty
``spacer``                        :class:`Label` with no text
================================  ============================================

For most widgets the title is not shown, and is only used to make the name.
That is why a row usually has a ``label`` before each of them.

The widgets are made with their defaults, so afterwards set the limits, add
the items, and so on, as in the example.  The empty boxes are a way to put
several widgets, or one of a kind that isn't in the list, in one place of the
grid:

.. code-block:: python

    captions = (("Mode:", 'label', "Mode", 'hbox'), )
    w, b = Widgets.build_info(captions)

    b.draw = Widgets.RadioButton("Draw")
    b.edit = Widgets.RadioButton("Edit", group=b.draw)
    b.mode.add_widget(b.draw)
    b.mode.add_widget(b.edit)

The names of the widgets
------------------------

The name of a widget in the ``Bunch`` is made from its title:

* Letters are changed to lower case.
* Whatever isn't a letter, a digit or an underscore becomes an underscore.
* If the title ends with a colon, the colon is dropped and the name starts
  with ``lbl_``.

So the label ``"Cut Low:"`` is ``b.lbl_cut_low``, while the entry next to it
with the title ``"Cut Low"`` is ``b.cut_low``.  If two widgets would have the
same name, only the last one is in the ``Bunch``, so give each its own title,
even if it isn't shown.

.. note:: The titles of the types ``label``, ``button``, ``checkbox``,
          ``radiobutton`` and ``togglebutton`` are translated into the user's
          language, if there is a translation.  The names are always made
          from the English title.  Don't translate the titles yourself.  A
          title that starts with ``^`` is not translated, and the ``^`` isn't
          shown.  See :ref:`ch-internationalization`.

In a plugin
-----------

This is how ``build_info()`` is typically used in the ``build_gui()`` method
of a plugin.  The ``Bunch`` is kept in ``self.w``, so that the other methods
can get at the widgets:

.. code-block:: python

    def build_gui(self, container):
        top = Widgets.VBox()
        top.set_border_width(4)

        vbox, sw, orientation = Widgets.get_oriented_box(container)
        vbox.set_border_width(4)
        vbox.set_spacing(2)

        fr = Widgets.Frame("Smoothing")
        captions = (("Radius:", 'label', "Radius", 'spinfloat',
                     "pixels", 'llabel'),
                    ("Auto apply", 'checkbox', "Apply", 'button'))
        w, b = Widgets.build_info(captions, orientation=orientation)
        self.w.update(b)

        b.radius.set_limits(0.1, 100.0, incr_value=0.1)
        b.radius.set_decimals(1)
        b.radius.set_value(self.settings.get('radius', 2.0))
        b.radius.set_tooltip("Radius of the smoothing kernel")
        b.radius.add_callback('value-changed', self.set_radius_cb)
        b.apply.add_callback('activated', lambda w: self.apply())

        fr.set_widget(w)
        vbox.add_widget(fr, stretch=0)
        # take up the rest of the space
        vbox.add_widget(Widgets.Label(''), stretch=1)

        top.add_widget(sw, stretch=1)

        btns = Widgets.HBox()
        btns.set_spacing(3)
        btn = Widgets.Button("Close")
        btn.add_callback('activated', lambda w: self.close())
        btns.add_widget(btn, stretch=0)
        btns.add_widget(Widgets.Label(''), stretch=1)
        top.add_widget(btns, stretch=0)

        container.add_widget(top, stretch=1)

    def apply(self):
        if self.w.auto_apply.get_state():
            ...

A larger GUI can call ``build_info()`` several times, for example once for
each :class:`Frame`.  ``self.w.update(b)`` adds the widgets of each to the
same ``Bunch``, so take care that the names differ.

For complete plugins that are written this way, see
:ref:`ch-programming-ginga`, or the sources of those that come with Ginga, in
``ginga/rv/plugins``.  ``Cuts``, ``Histogram`` and ``Preferences`` are good
examples of larger ones.
