.. _ch-canvas_graphics:

+++++++++++++++++++++
Ginga Canvas Graphics
+++++++++++++++++++++

This chapter describes the basic architecture of Ginga's
canvas-viewer-renderer model, and describes how to do graphics
operations on canvases.

Canvases and Canvas Objects
===========================

Ginga's canvas is based on the ``DrawingCanvas`` class.
On the canvas can be placed a number of different kinds of
*canvas objects*, including many geometric shapes.  The set of canvas
objects includes:

* ``Text``:  a piece of text having a single point coordinate.
* ``Polygon``:  a closed polygon defined by N points.
* ``Path``:  an open polygon defined by N points.
* ``Box``:  a rectangular shape defined by a single center point,
  two radii and a rotation angle.
* ``Ellipse``:  an elliptical shape defined by a single center point,
  two radii and a rotation angle.
* ``Triangle``:  an equilateral triangular shape defined by a single
  center point, two radii and a rotation angle.
* ``Circle``:  a circular shape defined by a center point and a radius.
* ``Point``:  a marker for a point defined by a single point and a
  radius for the "arms".
* ``Rectangle`` -- a rectangular shape defined by two points.
* ``Line`` -- a line defined by two points.
* ``RightTriangle`` -- a right triangle defined by two points.
* ``Compass`` -- a compass defined by a point and a radius.
* ``Ruler`` -- a ruler defined by two points.
* ``Crosshair`` -- a crosshair defined by one point.
* ``Annulus`` -- an annulus defined by one point, a radius and a width.
* ``Annulus2R`` -- an annulus defined by one point, two radii and two
  widths.
* ``Image`` -- a raster image anchored by a point.
* ``NormImage`` -- a subclass of ``Image``, with rendering done with the
  aid of a colormap, a color distribution algorithm (linear, log, etc),
  and defined low and high cut levels.
* ``CompoundObject``:  a compound object combining a series of other
  canvas objects.
* ``Canvas``:  a transparent subcanvas on which items can be placed.
* ``DrawingCanvas``:  Like a ``Canvas``, but also can support manual
  drawing operations initiated in a viewer to create shapes on itself.
* ``ColorBar``: a bar with a color range and ticks and value markers to
  help indicate the mapping of color to the value range of the data.
* ``ModeIndicator``: a small rectangular overlay with text indicating
  that the user has entered a special keyboard/mouse mode.

All canvas objects are subclasses of ``CanvasObjectBase`` and may also
contain mixin classes that define common attributes or behavior.  For
example, ``Line``, ``Ruler`` and ``RightTriangle`` are all subclasses of
the mixin class ``TwoPointMixin``.

.. note:: In most general canvas systems you can layer objects in any
          order.  In Ginga there is an optimization of canvas redrawing
          that merges image bitmaps before updating other kinds of
          canvas objects.  This means that while images can be stacked in
          any order, effectively you cannot have other objects
          appear *underneath* image objects.  For most uses of the
          viewer this is not a big limitation.

Canvas Object Types
===================
This section describes each of the canvas objects that can be drawn and
edited interactively, in the order in which the ``Drawing`` plugin of the
reference viewer lists them.  Each object's type name (e.g.
``ellipse``) is the one you pass to ``set_drawtype()`` or
``get_draw_class()`` (see "Set Drawing Parameters" below).

The figures show each object selected in the ``Drawing`` plugin's
*Edit* mode: the viewer on the left, with the edit handles of the object,
and the object's attributes on the right, where they can be changed.

Each section below gives the object's positional parameters, with the
values used in its figure, then its optional (keyword) parameters with
their defaults.  The defaults are those of the class's constructor; the
``Drawing`` plugin starts some objects with different values (e.g. a
``yellow`` line), which are those shown in the figures.  The optional
parameters that many objects share are described once, below.

Common Optional Parameters
--------------------------

.. _canvas-params-line:

**Line parameters.**  Every object drawn with lines (all but ``text``)
takes:

* ``color``: color of the lines (the default varies by object).  ``None``
  is drawn as black; for no lines, set ``linewidth`` to ``0``.
* ``alpha``: opacity of the lines, from ``0.0`` to ``1.0``; default
  ``1.0``
* ``linewidth``: width of the lines, in pixels; default ``1``
* ``linestyle``: ``'solid'`` (the default) or ``'dash'``

.. _canvas-params-fill:

**Fill parameters.**  The closed objects (``box``, ``circle``,
``ellipse``, ``freepolygon``, ``polygon``, ``rectangle``,
``righttriangle``, ``square``, ``squarebox``, ``triangle``, and the
``xrange`` and ``yrange`` bands) can be filled.  They take:

* ``fill``: whether to fill the interior; default ``False`` (``True``,
  and not a parameter, for ``xrange`` and ``yrange``)
* ``fillcolor``: color of the fill; default ``None``, which fills with
  ``color``
* ``fillalpha``: opacity of the fill; default ``1.0``

The lines of a closed object are drawn over its fill.

.. _canvas-params-text:

**Font parameters.**  The objects that draw text (``compass``,
``crosshair``, ``drawablecolorbar``, ``ruler`` and ``text``) take:

* ``font``: name of the font family; default ``'Sans Serif'``
  (``'sans'`` for ``drawablecolorbar``)
* ``fontsize``: size of the font, in points; default ``None``, which
  varies the size with the scale of the viewer (``8`` for
  ``drawablecolorbar``, ``10.0`` for ``crosshair``)

The objects that can label their dimensions (``rectangle``, ``square``,
``xrange``, ``yrange``) take ``font`` only.

.. _canvas-params-other:

**Other parameters.**

* ``coord``: the coordinates the object's points are given in: ``'data'``
  (the coordinates of the image; pixel coordinates, from 0), ``'wcs'``
  (world coordinates, in degrees, in the frame of the WCS of the image),
  ``'sky'`` (sky coordinates, in degrees, in a fixed frame; see
  :ref:`canvas-sky-coordinates`), ``'cartesian'`` (pixels of the window,
  measured from its center, with Y increasing upward), ``'window'`` (pixels
  of the window, from its upper left) or ``'percentage'`` (fractions of
  the width and height of the window, from its upper left).  The default,
  ``None``, uses the coordinates of the canvas the object is added to,
  which are normally ``'data'``.  Every object takes ``coord``.
* ``sky_frame``: the astropy frame of the object's points in ``'sky'``
  coordinates, e.g. ``'icrs'``, ``'galactic'`` or
  ``FK4(equinox='B1950')``; default ``None``, which is ICRS, unless the
  points are given as astropy sky coordinates, whose frame is used (see
  :ref:`canvas-sky-coordinates`).
* ``showcap``: whether to show a "cap" (a small round marker) on each of
  the object's points; default ``False`` (``True`` for ``compass`` and
  ``ruler``).  Every object takes ``showcap`` but ``annulus``,
  ``annulus2r``, ``crosshair`` and ``drawablecolorbar``.

Annulus
-------
A circular (or square) ring, defined by a center point, an inner radius
and a width (type ``annulus``):

* ``x``, ``y``: center of the annulus, ``500.0``, ``500.0``
* ``radius``: inner radius, ``120.0``

Other optional parameters:

* ``width``: width of the ring; default ``None``, which makes it ``radius
  * 0.15`` (``60.0`` in the figure)
* ``atype``: the shape of the ring, ``'circle'`` (the default) or
  ``'squarebox'``

Common parameters: :ref:`line <canvas-params-line>` (``color`` defaults to
``'yellow'``).

.. _fig-canvas-annulus:
.. figure:: figures/canvas_annulus.png
   :scale: 100%
   :figclass: h

   An ``annulus`` object.

Annulus2R
---------
An elliptical (or rectangular) ring, defined by a center point, two
inner radii and two widths, and a rotation (type ``annulus2r``):

* ``x``, ``y``: center of the annulus, ``500.0``, ``500.0``
* ``xradius``, ``yradius``: inner radii in X and Y, ``160.0``,
  ``100.0``

Other optional parameters:

* ``xwidth``, ``ywidth``: widths of the ring in X and Y; default ``None``,
  which makes them ``xradius * 0.15`` and ``yradius * 0.15`` (``60.0`` and
  ``40.0`` in the figure)
* ``atype``: the shape of the ring, ``'ellipse'`` (the default) or ``'box'``
* ``rot_deg``: rotation about the center, in degrees; default ``0.0``

Common parameters: :ref:`line <canvas-params-line>` (``color`` defaults to
``'yellow'``).

.. _fig-canvas-annulus2r:
.. figure:: figures/canvas_annulus2r.png
   :scale: 100%
   :figclass: h

   An ``annulus2r`` object.

BezierCurve
-----------
A smooth curve through a series of control points (type
``beziercurve``):

* ``points``: a list of ``(x, y)`` tuples, the control points.  They are
  not shown among the attributes in the ``Drawing`` plugin: drag the edit
  handles to move them.  The curve in the figure has control points
  (300, 400), (400, 700), (600, 640) and (700, 440).

Common parameters: :ref:`line <canvas-params-line>` and :ref:`showcap
<canvas-params-other>` (``color`` defaults to ``'red'``).

.. _fig-canvas-beziercurve:
.. figure:: figures/canvas_beziercurve.png
   :scale: 100%
   :figclass: h

   A ``beziercurve`` object.

Box
---
A rectangle defined by a center point, two radii and a rotation (type
``box``):

* ``x``, ``y``: center of the box, ``500.0``, ``500.0``
* ``xradius``, ``yradius``: half the width and half the height,
  ``200.0``, ``100.0``

Other optional parameters:

* ``rot_deg``: rotation about the center, in degrees; default ``0.0``
  (``20.0`` in the figure)

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-box:
.. figure:: figures/canvas_box.png
   :scale: 100%
   :figclass: h

   A ``box`` object.

Circle
------
A circle defined by a center point and a radius (type ``circle``):

* ``x``, ``y``: center of the circle, ``500.0``, ``500.0``
* ``radius``: radius, ``160.0``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'yellow'``).

.. _fig-canvas-circle:
.. figure:: figures/canvas_circle.png
   :scale: 100%
   :figclass: h

   A ``circle`` object.

Compass
-------
A compass defined by a center point and a radius (type ``compass``).
With an image that has a WCS it points North and East; otherwise it
shows the X and Y axes:

* ``x``, ``y``: center of the compass, ``500.0``, ``500.0``
* ``radius``: length of the arms, ``140.0``

Other optional parameters:

* ``ctype``: ``'wcs'`` (North/East, the default) or ``'pixel'`` (X/Y);
  ``'pixel'`` in the figure, which has no image

Common parameters: :ref:`line <canvas-params-line>`, :ref:`font
<canvas-params-text>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'skyblue'``).

.. _fig-canvas-compass:
.. figure:: figures/canvas_compass.png
   :scale: 100%
   :figclass: h

   A ``compass`` object.

Crosshair
---------
A crosshair spanning the window, defined by a single point, with an
annotation giving the position (type ``crosshair``):

* ``x``, ``y``: position of the crosshair, ``500.0``, ``500.0``

Other optional parameters:

* ``format``: what the annotation shows: ``'xy'`` (the position, the
  default), ``'value'`` (the value of the image there) or ``'coords'``
  (the world coordinates)
* ``text``: a fixed annotation, to show instead of the one given by
  ``format``; default ``None``
* ``textcolor``: color of the annotation; default ``'yellow'``
* ``fontscale``: whether the annotation's font scales with the viewer's
  scale; default ``True``

Common parameters: :ref:`line <canvas-params-line>` and :ref:`font
<canvas-params-text>` (``color`` defaults to ``'green'``).

.. _fig-canvas-crosshair:
.. figure:: figures/canvas_crosshair.png
   :scale: 100%
   :figclass: h

   A ``crosshair`` object.

DrawableColorBar
----------------
A color bar, showing the color map and the range of values it maps
(type ``drawablecolorbar``).  It is usually placed relative to the
window rather than the image, so the ``Drawing`` plugin gives its corners
in ``percentage`` coordinates (fractions of the width and height of the
window, from the upper left); ``window`` coordinates (pixels) can also
be used:

* ``x1``, ``y1``: one corner, ``0.2``, ``0.45``
* ``x2``, ``y2``: the opposite corner, ``0.8``, ``0.55``

Other optional parameters:

* ``showrange``: whether to label the bar with values; default ``True``
  (all ``0`` in the figure, which has no image)
* ``bgcolor``: color of the background of the labels; default ``'white'``
* ``fillalpha``: opacity of the bar; default ``1.0``
* ``cm_name``: name of the color map to show; default ``None``, which
  shows the viewer's.  The values are always those of the viewer.
* ``rgbmap``: an ``RGBMapper`` whose color map (and color distribution)
  to show, instead of one chosen by ``cm_name``; default ``None``
* ``optimize``: deprecated; it has no effect

Common parameters: :ref:`line <canvas-params-line>` and :ref:`font
<canvas-params-text>` (``color`` defaults to ``'black'``).

.. _fig-canvas-drawablecolorbar:
.. figure:: figures/canvas_drawablecolorbar.png
   :scale: 100%
   :figclass: h

   A ``drawablecolorbar`` object.

Ellipse
-------
An ellipse defined by a center point, two radii and a rotation (type
``ellipse``):

* ``x``: center of ellipse along x-axis, ``500.0``
* ``y``: center of ellipse along y-axis, ``500.0``
* ``xradius``: radius of ellipse along x-axis (half its width), ``50.0``
* ``yradius``: radius of ellipse along y-axis (half its height),
  ``200.0``

Other optional parameters:

* ``rot_deg``: rotation about the center, in degrees; default ``0.0``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'yellow'``).

.. _fig-canvas-ellipse:
.. figure:: figures/canvas_ellipse.png
   :scale: 100%
   :figclass: h

   An ``ellipse`` object.

FreePath
--------
An open path drawn freehand: while drawing, every position of the
cursor becomes a point of the path (type ``freepath``).  Once drawn, it
is edited like a ``path`` object, and it takes the same parameters:

* ``points``: a list of ``(x, y)`` tuples (not shown among the attributes:
  drag the edit handles to move them)

Common parameters: :ref:`line <canvas-params-line>` and :ref:`showcap
<canvas-params-other>` (``color`` defaults to ``'red'``).

.. _fig-canvas-freepath:
.. figure:: figures/canvas_freepath.png
   :scale: 100%
   :figclass: h

   A ``freepath`` object.

FreePolygon
-----------
A closed polygon drawn freehand (type ``freepolygon``).  Once drawn, it
is edited like a ``polygon`` object, and it takes the same parameters:

* ``points``: a list of ``(x, y)`` tuples (not shown among the attributes:
  drag the edit handles to move them)

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-freepolygon:
.. figure:: figures/canvas_freepolygon.png
   :scale: 100%
   :figclass: h

   A ``freepolygon`` object.

Line
----
A line between two points (type ``line``):

* ``x1``, ``y1``: start of the line, ``300.0``, ``400.0``
* ``x2``, ``y2``: end of the line, ``700.0``, ``600.0``

Other optional parameters:

* ``arrow``: arrowheads at the ``'start'``, the ``'end'``, ``'both'`` ends
  or ``'none'``; default ``None`` (none)

Common parameters: :ref:`line <canvas-params-line>` and :ref:`showcap
<canvas-params-other>` (``color`` defaults to ``'red'``).

.. _fig-canvas-line:
.. figure:: figures/canvas_line.png
   :scale: 100%
   :figclass: h

   A ``line`` object.

Path
----
An open path through a series of points (type ``path``):

* ``points``: a list of ``(x, y)`` tuples.  They are not shown among the
  attributes in the ``Drawing`` plugin: drag the edit handles to move
  them.  The path in the figure has the points (300, 400), (400, 700),
  (600, 640), (700, 440) and (520, 300).

Common parameters: :ref:`line <canvas-params-line>` and :ref:`showcap
<canvas-params-other>` (``color`` defaults to ``'red'``).

.. _fig-canvas-path:
.. figure:: figures/canvas_path.png
   :scale: 100%
   :figclass: h

   A ``path`` object.

Point
-----
A marker for a single point (type ``point``):

* ``x``, ``y``: position of the point, ``500.0``, ``500.0``
* ``radius``: size of the marker, ``60.0``

Other optional parameters:

* ``style``: shape of the marker, ``'cross'`` (the default), ``'plus'``,
  ``'circle'``, ``'square'``, ``'diamond'``, ``'hexagon'``,
  ``'downtriangle'`` or ``'uptriangle'``

Common parameters: :ref:`line <canvas-params-line>` and :ref:`showcap
<canvas-params-other>` (``color`` defaults to ``'yellow'``).

The styles that are closed shapes (all but ``cross`` and ``plus``) can
also be filled with the :ref:`fill <canvas-params-fill>` parameters.

.. _fig-canvas-point:
.. figure:: figures/canvas_point.png
   :scale: 100%
   :figclass: h

   A ``point`` object.

Polygon
-------
A closed polygon defined by a series of points (type ``polygon``):

* ``points``: a list of ``(x, y)`` tuples.  They are not shown among the
  attributes in the ``Drawing`` plugin: drag the edit handles to move
  them.  The polygon in the figure has the same points as the ``path``
  above.

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-polygon:
.. figure:: figures/canvas_polygon.png
   :scale: 100%
   :figclass: h

   A ``polygon`` object.

Rectangle
---------
A rectangle defined by two opposite corners (type ``rectangle``):

* ``x1``, ``y1``: one corner, ``300.0``, ``400.0``
* ``x2``, ``y2``: the opposite corner, ``700.0``, ``600.0``

Other optional parameters:

* ``drawdims``: whether to label the sides with their lengths; default
  ``False``
* ``font``: font family of the labels; default ``'Sans Serif'``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-rectangle:
.. figure:: figures/canvas_rectangle.png
   :scale: 100%
   :figclass: h

   A ``rectangle`` object.

RightTriangle
-------------
A right triangle defined by the two ends of its hypotenuse (type
``righttriangle``):

* ``x1``, ``y1``: one end of the hypotenuse, ``300.0``, ``400.0``
* ``x2``, ``y2``: the other end, ``700.0``, ``600.0``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'pink'``).

.. _fig-canvas-righttriangle:
.. figure:: figures/canvas_righttriangle.png
   :scale: 100%
   :figclass: h

   A ``righttriangle`` object.

Ruler
-----
A ruler measuring the distance between two points, with plumb lines
showing the distance in X and Y (type ``ruler``):

* ``x1``, ``y1``: start of the ruler, ``300.0``, ``400.0``
* ``x2``, ``y2``: end of the ruler, ``700.0``, ``600.0``

Other optional parameters:

* ``units``: units of the distances shown, ``'arcmin'`` (the default, for
  an image with a WCS), ``'degrees'`` or ``'pixels'``; ``'pixels'`` in the
  figure, which has no image
* ``showplumb``: whether to show the plumb lines; default ``True``
* ``showends``: whether to label the ends with their coordinates; default
  ``False``
* ``color2``: color of the plumb lines; default ``'skyblue'``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`font
<canvas-params-text>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'green'``).

.. _fig-canvas-ruler:
.. figure:: figures/canvas_ruler.png
   :scale: 100%
   :figclass: h

   A ``ruler`` object.

Square
------
A square defined by two opposite corners (type ``square``).  While
drawing, the second corner is kept on a diagonal of the first.  Once
drawn, it is edited like a ``rectangle`` object.  Like ``Rectangle``,
it does not need to be square when created by a program:

* ``x1``, ``y1``: one corner, ``400.0``, ``400.0``
* ``x2``, ``y2``: the opposite corner, ``600.0``, ``600.0``

(``SquareP`` takes the corners as two ``(x, y)`` tuples, as
``RectangleP`` does.  Up to Ginga 7.8.0, ``Square`` took them that
way; that form still works, but is deprecated.)

Other optional parameters:

* ``drawdims``: whether to label the sides with their lengths; default
  ``False``
* ``font``: font family of the labels; default ``'Sans Serif'``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-square:
.. figure:: figures/canvas_square.png
   :scale: 100%
   :figclass: h

   A ``square`` object.

SquareBox
---------
A square defined by a center point, a radius and a rotation (type
``squarebox``):

* ``x``, ``y``: center of the square, ``500.0``, ``500.0``
* ``radius``: half the length of a side, ``140.0``

Other optional parameters:

* ``rot_deg``: rotation about the center, in degrees; default ``0.0``
  (``20.0`` in the figure)

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'red'``).

.. _fig-canvas-squarebox:
.. figure:: figures/canvas_squarebox.png
   :scale: 100%
   :figclass: h

   A ``squarebox`` object.

Text
----
A piece of text, anchored at a point (type ``text``):

* ``x``, ``y``: the anchor, at the left end of the text's baseline,
  ``400.0``, ``480.0``

Optional parameters:

* ``text``: the text; default ``'EDIT ME'`` (``'Ginga'`` in the figure)
* ``font``: font family; default ``'Sans Serif'``
* ``fontsize``: size of the font, in points; default ``None``, which
  varies the size with the scale of the viewer (``64`` in the figure)
* ``fontscale``: whether to scale ``fontsize`` with the scale of the
  viewer; default ``False``
* ``fontsize_min``, ``fontsize_max``: the limits of a size that varies
  with the scale of the viewer; default ``6.0`` and ``None`` (no limit)
* ``color``: color of the text; default ``'yellow'``
* ``alpha``: opacity of the outline of the text; default ``1.0``
* ``fill``: whether to fill the letters; default ``True``, unlike other
  objects
* ``fillcolor``, ``fillalpha``: color and opacity of the letters; default
  ``None`` (the same as ``color``) and ``1.0``
* ``linewidth``: width of an outline drawn around the letters, in
  ``color``; default ``0`` (none).  Not all renderers can draw one: see
  below.
* ``rot_deg``: rotation about the anchor, in degrees; default ``0.0``
* ``bgcolor``, ``bgalpha``: color and opacity of a background behind the
  text; default ``'white'`` and ``0.0`` (none)
* ``bordercolor``, ``borderlinewidth``, ``borderalpha``: color, width
  and opacity of a border around the text; default ``'black'``, ``0``
  and ``0.0`` (none)
* ``borderpadding``: space between the text and the background and
  border, in pixels; default ``4``

Common parameters: :ref:`showcap <canvas-params-other>`.

Only the Qt and Cairo renderers can draw just the outline of the letters
(``fill=False``), and only they and the Pillow renderer can draw an
outline in a different color from the fill.  Where a renderer can't, the
letters are drawn solid: in the fill color or, if ``fill`` is ``False``,
in the outline's.  Text with neither a fill nor an outline is not drawn.

.. _fig-canvas-text:
.. figure:: figures/canvas_text.png
   :scale: 100%
   :figclass: h

   A ``text`` object.

Triangle
--------
An isosceles triangle defined by a center point, two radii and a
rotation (type ``triangle``).  Its base runs from ``x - 2 * xradius`` to
``x + 2 * xradius`` at ``y - yradius``, and its apex is at
``y + yradius``:

* ``x``, ``y``: center of the triangle, ``500.0``, ``500.0``
* ``xradius``: a quarter of the width of the base, ``140.0``
* ``yradius``: half the height, ``120.0``

Other optional parameters:

* ``rot_deg``: rotation about the center, in degrees; default ``0.0``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'pink'``).

.. _fig-canvas-triangle:
.. figure:: figures/canvas_triangle.png
   :scale: 100%
   :figclass: h

   A ``triangle`` object.

XRange
------
A band marking a range of X values, spanning the window from top to
bottom (type ``xrange``):

* ``x1``, ``x2``: the ends of the range, ``400.0``, ``600.0``

Other optional parameters:

* ``drawdims``: whether to label the band with its width; default ``False``
* ``font``: font family of the label; default ``'Sans Serif'``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'yellow'``).

The band is always filled; ``fillcolor`` defaults to ``'aquamarine'``,
``fillalpha`` to ``0.5`` and ``linewidth`` to ``0`` (no outline).

.. _fig-canvas-xrange:
.. figure:: figures/canvas_xrange.png
   :scale: 100%
   :figclass: h

   An ``xrange`` object.

YRange
------
A band marking a range of Y values, spanning the window from side to
side (type ``yrange``):

* ``y1``, ``y2``: the ends of the range, ``400.0``, ``600.0``

Other optional parameters:

* ``drawdims``: whether to label the band with its height; default ``False``
* ``font``: font family of the label; default ``'Sans Serif'``

Common parameters: :ref:`line <canvas-params-line>`, :ref:`fill
<canvas-params-fill>` and :ref:`showcap <canvas-params-other>` (``color``
defaults to ``'yellow'``).

The band is always filled; ``fillcolor`` defaults to ``'aquamarine'``,
``fillalpha`` to ``0.5`` and ``linewidth`` to ``0`` (no outline).

.. _fig-canvas-yrange:
.. figure:: figures/canvas_yrange.png
   :scale: 100%
   :figclass: h

   A ``yrange`` object.

.. _canvas-sky-coordinates:

Sky Coordinates
===============
An object in ``'sky'`` coordinates (``coord='sky'``) has its points in
a fixed astropy coordinate frame (ICRS by default), and is drawn where they
are on any image with a celestial WCS, whatever the frame of the WCS is:
an ICRS position on an image whose WCS is in Galactic or FK4 coordinates is
transformed to that frame.  The points of such an object can be given as
astropy sky coordinates: a :class:`~astropy.coordinates.SkyCoord` (or a
coordinate frame with coordinates, such as ``ICRS(ra, dec)``) in any frame,
whose frame the object takes.  They can also be given as pairs of astropy
angles (an :class:`~astropy.coordinates.Angle`, a
:class:`~astropy.coordinates.Longitude` or
:class:`~astropy.coordinates.Latitude`, or a
:class:`~astropy.units.Quantity` with angular units, e.g.
``150.01 * u.deg``, for each of the longitude and latitude), or as numbers
in degrees.  Sizes (radii and widths) and rotations can be given as astropy
angles too, e.g. ``Angle('5 arcsec')`` or ``5 * u.arcsec``.

A ``SkyCoord`` is a single value for both coordinates of a point, so it is
for the objects that take each point as a single argument: the ``P``
classes of the objects with a center or a pair of points (e.g.
``CircleP`` or ``LineP`` in ``ginga.canvas.types.basic``, and ``AnnulusP``
or ``RulerP`` in ``ginga.canvas.types.astro``), and the objects that take a
list of points (``polygon``, ``path`` and the others defined by a series
of points), which also take an array ``SkyCoord`` with a coordinate for
each point::

    from astropy import units as u
    from astropy.coordinates import SkyCoord, Angle

    import ginga.canvas.types.basic as B
    import ginga.canvas.types.astro as A
    from ginga.canvas.CanvasObject import get_canvas_types

    dc = get_canvas_types()
    canvas = viewer.get_canvas()

    star = SkyCoord('10h00m02.4s +30d00m18s', frame='icrs')
    canvas.add(B.CircleP(star, Angle('5 arcsec'), color='cyan',
                         coord='sky'))
    canvas.add(B.LineP(star, SkyCoord(150.02, 30.01, unit='deg'),
                       color='yellow', coord='sky'))
    canvas.add(A.AnnulusP(star.galactic, 10 * u.arcsec,
                          width=3 * u.arcsec, coord='sky'))

    # vertices in FK5
    verts = SkyCoord([150.0, 150.03, 150.02], [30.0, 30.0, 30.02],
                     unit='deg', frame='fk5')
    canvas.add(dc.Polygon(verts, color='green', coord='sky'))

Pairs of angles can be given to any object, including those that take
separate X and Y arguments.  Angles carry no frame, so they are in the
frame given by ``sky_frame`` (ICRS by default)::

    canvas.add(dc.Circle(Angle('10h00m02.4s'), Angle('30d00m18s'),
                         Angle('5 arcsec'), coord='sky'))
    # (l, b) in Galactic coordinates
    canvas.add(dc.Point(198.14 * u.deg, 52.47 * u.deg, 2 * u.arcsec,
                        coord='sky', sky_frame='galactic'))
    canvas.add(dc.Polygon([(150.0 * u.deg, 30.0 * u.deg),
                           (Angle('10h00m07.2s'), 30.0 * u.deg),
                           (150.02 * u.deg, Angle('30d01m12s'))],
                          coord='sky'))

Angles can also be given to an object in ``'wcs'`` coordinates, in which
they are in the frame of the WCS of the image (see the note below), but a
``SkyCoord`` can't: its frame would be ignored.

The image objects (``ImageP`` and ``NormImageP`` in
``ginga.canvas.types.image``, and ``image`` and ``normimage``) place their
lower left corner in ``'sky'`` or ``'wcs'`` coordinates the same way, but
the image is drawn along the axes of the data, with each of its pixels
``scale_x`` by ``scale_y`` data pixels: it is not reprojected onto the WCS,
so any WCS of its own is not used::

    from ginga.canvas.types.image import NormImageP

    canvas.add(NormImageP(star, cutout, scale_x=2, scale_y=2, coord='sky'))

An object keeps the frame of its points (of the first one, if they are in
different frames: the others are transformed to it), with its attributes
such as the equinox, or the frame given by its ``sky_frame`` parameter, to
which the points are transformed.  Its points are kept as longitudes and
latitudes in degrees in that frame (e.g. ``obj.x`` and ``obj.y`` of a
circle are its RA and Dec, or its Galactic longitude and latitude), and its
sizes in degrees: they are angles on the sky, as for an object in
``'wcs'`` coordinates.

The :meth:`~ginga.canvas.CanvasObject.CanvasObjectBase.get_skycoords`
method of an object gives its points as a ``SkyCoord``: for an object in
``'sky'`` coordinates, they are exactly its points, in its frame or the
one asked for; for an object in other coordinates, they are the sky
coordinates of its points on the image in the viewer.

Astropy values are only looked for in the points and sizes of an object in
``'sky'`` or ``'wcs'`` coordinates, so that making an object in other
coordinates from numbers (as most are) takes no checks of its values, which
can take longer than making the object does when it has many points.  So
``coord='sky'`` (or ``'wcs'``) must be given with astropy values: an
object that is not in these coordinates and is given astropy values for
its points raises a :class:`ValueError` (but ``polygon``, ``path`` and the
others that keep the list of points they are given raise an error only
when they are drawn, and astropy sizes are not converted).  The points of
an object are all of one kind (sky coordinates, pairs of angles or
numbers), and the other errors in them raise a :class:`ValueError` too.

.. note:: ``'wcs'`` and ``'sky'`` coordinates are both in degrees, but
   ``'wcs'`` coordinates are in the frame of the WCS of the image that is
   in the viewer, which is whatever the header of the image gives, so an
   object in ``'wcs'`` coordinates is somewhere else on an image whose WCS
   is in another frame.  ``'sky'`` coordinates are in the object's own
   frame.  The regions read by the ``Drawing`` plugin and
   :func:`~ginga.util.ap_region.astropy_region_to_ginga_canvas_object`
   are in ``'sky'`` coordinates in the frame of the region.

Sky coordinates need the astropy WCS package (``astropy``, the default),
which has the coordinate frames.  Drawing an object whose frame is not
the frame of the WCS of the image transforms its points to that frame
each time it is drawn, which takes astropy several hundred microseconds;
an object in the frame of the WCS takes about as long to draw as one in
``'wcs'`` coordinates.

3D Canvas Objects
=================
The OpenGL and Vulkan renderers have a 3D *camera* mode, in which the
canvas is viewed in perspective by a camera that can be moved around it
(by dragging with the mouse in the ``camera`` mode of the viewer's
bindings).  In this mode, many canvas objects can be given points with a
Z coordinate, as ``(x, y, z)`` tuples, and are drawn at that depth.  The
objects with a single point or a pair of points must be created through
their ``P`` classes (e.g. ``CircleP`` or ``LineP`` in
``ginga.canvas.types.basic``), which take points as tuples, rather than
through the classes that take separate X and Y arguments::

    import ginga.canvas.types.basic as B
    from ginga.canvas.CanvasObject import get_canvas_types

    dc = get_canvas_types()
    canvas = viewer.get_canvas()

    # put the renderer in 3D (camera) mode
    viewer.renderer.mode3d = True
    bm = viewer.get_bindmap()
    bm.set_mode('camera', mode_type='locked')

    # a path rising through Z, and a circle 100 units above the plane Z=0
    canvas.add(dc.Path([(0, 0, 0), (100, 0, 50), (100, 100, 100)]))
    canvas.add(B.CircleP((50, 50, 100), 40, color='cyan'))

``ginga/examples/vulkan/example_wireframe.py`` (and its OpenGL counterpart
in ``ginga/examples/gl``) is a complete example.  The Z coordinate is in
the same units as X and Y.  Renderers that draw in 2D, and the OpenGL and
Vulkan renderers when they are not in 3D mode, ignore Z coordinates: the
objects are drawn as if their points had only X and Y.

The objects that are drawn in 3D are described below.  Each figure shows
the object from a tilted camera, with a grid in the plane Z=0 for
reference.  How the Z coordinates are used depends on the kind of object:

* objects defined by a series of points (``polygon``, ``freepolygon``,
  ``path``, ``freepath``, ``beziercurve``) take the Z coordinate of each
  point, so they need not be flat
* objects defined by two points (``line``, ``rectangle``, ``square``,
  ``righttriangle``) take, at each end, the Z coordinate of the point at
  that end: the corners at ``x1`` have the Z coordinate of the first point
  and those at ``x2`` that of the second, so a rectangle can be tilted
* objects defined by a center point (``circle``, ``ellipse``, ``box``,
  ``squarebox``, ``triangle``, ``point``) are drawn flat, in the plane of
  the Z coordinate of their center

The other objects can be given points with a Z coordinate, but are drawn
in the plane Z=0: these are the objects that draw text (``text``,
``ruler``, ``crosshair``, ``compass``) and the annuli (``annulus``,
``annulus2r``).  The objects that span or are fixed to the window
(``xrange``, ``yrange``, ``drawablecolorbar``) take only X and Y.

Bezier Curve in 3D
------------------
A ``beziercurve`` takes the Z coordinate of each of its control points.
The curve in the figure starts and ends on the plane Z=0, and its two
middle control points are 220 units above it:

.. _fig-canvas3d-beziercurve:
.. figure:: figures/canvas3d_beziercurve.png
   :scale: 100%
   :figclass: h

   A ``beziercurve`` object with Z coordinates.

Box in 3D
---------
A ``box`` is drawn in the plane of its center.  The figure shows three
boxes centered on the gray axis at heights of 0, 75 and 150, each
rotated a little more than the one below it:

.. _fig-canvas3d-box:
.. figure:: figures/canvas3d_box.png
   :scale: 100%
   :figclass: h

   Three ``box`` objects at different heights.

Circle in 3D
------------
A ``circle`` is drawn in the plane of its center.  The figure shows three
circles of decreasing radius at heights of 0, 75 and 150:

.. _fig-canvas3d-circle:
.. figure:: figures/canvas3d_circle.png
   :scale: 100%
   :figclass: h

   Three ``circle`` objects at different heights.

Ellipse in 3D
-------------
An ``ellipse`` is drawn in the plane of its center, rotated in that plane
by its ``rot_deg``.  The figure shows three ellipses at heights of 0, 75
and 150:

.. _fig-canvas3d-ellipse:
.. figure:: figures/canvas3d_ellipse.png
   :scale: 100%
   :figclass: h

   Three ``ellipse`` objects at different heights.

Line in 3D
----------
A ``line`` runs between its two points, and any arrowheads are drawn at the
depth of the end they are on.  The figure shows four lines rising from the
corners of the grid to a point 170 units above its center, each with an
arrowhead at that end:

.. _fig-canvas3d-line:
.. figure:: figures/canvas3d_line.png
   :scale: 100%
   :figclass: h

   Four ``line`` objects with arrowheads.

Path and Freepath in 3D
-----------------------
A ``path`` (or ``freepath``) takes the Z coordinate of each of its points.
The path in the figure is a helix of three turns, rising 200 units:

.. _fig-canvas3d-path:
.. figure:: figures/canvas3d_path.png
   :scale: 100%
   :figclass: h

   A ``path`` object in the shape of a helix.

Point in 3D
-----------
A ``point`` is drawn in the plane of its position, in any of its styles.
The figure shows a point of each style at a different height, with a
gray line down to the plane Z=0 from each:

.. _fig-canvas3d-point:
.. figure:: figures/canvas3d_point.png
   :scale: 100%
   :figclass: h

   ``point`` objects of each style at different heights.

Polygon and Freepolygon in 3D
-----------------------------
A ``polygon`` (or ``freepolygon``) takes the Z coordinate of each of its
points.  The polygon in the figure has points at heights from 0 to 180:

.. _fig-canvas3d-polygon:
.. figure:: figures/canvas3d_polygon.png
   :scale: 100%
   :figclass: h

   A ``polygon`` object with Z coordinates.

Rectangle in 3D
---------------
A ``rectangle`` takes the Z coordinate of its first point along the side at
``x1`` and that of its second point along the side at ``x2``.  The filled
rectangle in the figure has its first point on the plane Z=0 and its second
160 units above it, so it slopes up from left to right:

.. _fig-canvas3d-rectangle:
.. figure:: figures/canvas3d_rectangle.png
   :scale: 100%
   :figclass: h

   A tilted ``rectangle`` object.

Right Triangle in 3D
--------------------
A ``righttriangle`` takes the Z coordinate of its first point at the corner
at ``x1`` and that of its second point at the two corners at ``x2``.  The
triangle in the figure has its first point on the plane Z=0 and its second
180 units above it:

.. _fig-canvas3d-righttriangle:
.. figure:: figures/canvas3d_righttriangle.png
   :scale: 100%
   :figclass: h

   A tilted ``righttriangle`` object.

Square in 3D
------------
A ``square`` (created through ``SquareP``) takes its Z coordinates as a
``rectangle`` does.  The square in the figure has its first point 160 units above the plane Z=0 and its second
on it, so it slopes down from left to right:

.. _fig-canvas3d-square:
.. figure:: figures/canvas3d_square.png
   :scale: 100%
   :figclass: h

   A tilted ``square`` object.

Squarebox in 3D
---------------
A ``squarebox`` is drawn in the plane of its center.  The figure shows
three squareboxes of decreasing size at heights of 0, 75 and 150, each
rotated a little more than the one below it:

.. _fig-canvas3d-squarebox:
.. figure:: figures/canvas3d_squarebox.png
   :scale: 100%
   :figclass: h

   Three ``squarebox`` objects at different heights.

Triangle in 3D
--------------
A ``triangle`` is drawn in the plane of its center.  The figure shows three
triangles at heights of 0, 75 and 150, each rotated a little more than the
one below it:

.. _fig-canvas3d-triangle:
.. figure:: figures/canvas3d_triangle.png
   :scale: 100%
   :figclass: h

   Three ``triangle`` objects at different heights.

Viewers
=======
All Ginga viewers are subclasses of ``ImageViewBase``.  These objects
implement a viewport onto a ``DrawingCanvas`` object.  Each viewer
contains a handle to a canvas and provides a particular view onto that
canvas defined by:

* dimensions of their viewport (i.e. the height and
  width of the native widget's window into which the viewer is rendering),
* scale in X and Y dimensions,
* a *pan position* linking the center of the viewport to a canvas
  coordinate,
* a transform consisting of possible flips in X, Y axes and/or swapping
  of X/Y axes, and
* a rotation.

Two different ``ImageView``-based viewers can share the same canvas
handle, providing different views into the same canvas.  Another typical
arrangement for sharing is where each viewer has a private canvas, and
on each private canvas is placed a shared transparent subcanvas, an
arrangement which allows each viewer to have a mix of private and shared
canvas objects.  Another common idiom is to layer multiple 
``DrawingCanvas`` objects to more easily manage multiple collections of
overlaid graphics.

The various subclasses of ``ImageView`` are designed to render into a
different widget set's "native" canvas using a ``CanvasRenderer``
customized for that target. 

Using Canvases
==============
The recommended way of using canvases is to create your own
``DrawingCanvas`` and add (or remove) it to/from the existing (default)
viewer canvas.

Creating a Ginga Canvas
-----------------------
Assuming we have created a viewer (``view``):

.. code-block:: python

    v_canvas = view.get_canvas()
    DrawingCanvas = v_canvas.get_draw_class('drawingcanvas')
    mycanvas = DrawingCanvas()
    v_canvas.add(mycanvas)

You can create several different canvases and add them or remove them as
needed from the default viewer canvas.  The items added to individual
canvases stay on those canvases, allowing a good deal of control in
managing canvas overlays on top of images, which appear under those
canvases.

.. _canvas-user-interaction:

Enabling User Interaction on a Canvas
-------------------------------------
To enable user interaction on a canvas, use the following methods on it:

.. code-block:: python

    mycanvas.set_surface(view)     # associate the canvas with a viewer
    mycanvas.ui_set_active(True)   # enable user interaction on this canvas

User Drawing on a Canvas
------------------------
To enable user drawing on the canvas, enable user interaction as
described above, then use the following methods:

.. code-block:: python

    mycanvas.enable_draw(True)     # enable user drawing on this canvas
    mycanvas.set_draw_mode('draw')

    # without this call, you can only draw with the right mouse button
    # using the default user interface bindings
    mycanvas.register_for_cursor_drawing(view)

If you want to get a callback after something has been drawn:

.. code-block:: python

    # the callback function gets the canvas and the tag of the drawn
    # object as parameters
    #
    def draw_cb(canvas, tag):
        obj = canvas.get_object_by_tag(tag)
        # do something with ``obj``
        ...

    mycanvas.add_callback('draw-event', draw_cb)

Set Drawing Parameters
----------------------
To set the drawing parameters (what will be drawn by the user):

.. code-block:: python

    mycanvas.set_drawtype('box', color='red')

To see the kinds of objects that can be drawn on a Ginga canvas, refer
to the section above on "Canvases and Canvas Objects".
With the ``set_drawtype`` call, most drawing types are specified in all
lower case with no spaces (e.g. "righttriangle").
Various object attributes (line and fill, etc) are set by keyword
parameters:

.. code-block:: python

    mycanvas.set_drawtype('polygon', color='lightblue', linewidth=2,
                          fill=True, fillcolor='yellow', fillalpha=0.4)

Editing Objects on a Canvas
---------------------------
DrawingCanvases have a built in editor that can handle basic editing
of drawn (or programatically) added items.

To enable user editing on a canvas, add the following calls in the setup
of the canvas:

.. code-block:: python

    mycanvas.enable_edit(True)     # enable user editing on this canvas

To set the mode on a canvas from drawing to editing:

.. code-block:: python

    mycanvas.set_draw_mode('edit')

If you want to get a callback after an object has been edited on a canvas:

.. code-block:: python

    # the callback function gets the canvas and the object reference
    # of the edited object as parameters
    #
    def edit_cb(canvas, obj):
        # do something with ``obj``
        ...

    mycanvas.add_callback('edit-event', edit_cb)

It is also possible to set a direct edit callback on the object itself.
Assuming we have a handle to an object (``obj``) that has been added to
a canvas (drawn or added programatically):

.. code-block:: python

    # the callback function gets the object reference of the edited
    # object as a parameter
    #
    def obj_edit_cb(obj):
        # do something with ``obj``
        print("object of type '{}' has been edited".format(obj.kind))

    obj.add_callback('edited', obj_edit_cb)

"Pick" Callbacks
----------------
There are a group of actions under the umbrella term of "pick callbacks"
that can be registered for objects on a ``DrawingCanvas``.

To set the canvas mode from "draw" or "edit" to "pick":

.. code-block:: python

    mycanvas.set_draw_mode('pick')

NOTE: Canvas objects are not "pickable" by default.  To make an object
"pickable", set it's "pickable" attribute to `True`.  This can be done
before or after it has been drawn or placed on a canvas:

.. code-block:: python

    obj.pickable = True
    obj.add_callback('pick-down', pick_cb, 'down')
    obj.add_callback('pick-up', pick_cb, 'up')
    obj.add_callback('pick-move', pick_cb, 'move')
    obj.add_callback('pick-hover', pick_cb, 'hover')
    obj.add_callback('pick-enter', pick_cb, 'enter')
    obj.add_callback('pick-leave', pick_cb, 'leave')
    obj.add_callback('pick-key', pick_cb, 'key')

From the above example you can see all the possible callbacks for
"pick".  In setting up the callback, we append a "pick type" string to
the callback signature so that we can easily distinguish the pick action
in the callback (you could also just define different callback functions):

.. code-block:: python

    # callback parameters are: the object, the canvas, the event, a
    # point (in data coordinates) and the pick "type"

    def pick_cb(obj, canvas, event, pt, ptype):
        print("pick event '%s' with obj %s at (%.2f, %.2f)" % (
            ptype, obj.kind, pt[0], pt[1]))
        # the event is handled: don't pass it on to the canvases below
        event.accept()

The pick type (``ptype`` in the above example) will be one of:

* "enter": cursor entered the area of the object,
* "hover": cursor is hovering over the object,
* "leave": cursor as exited the area of the object,
* "down": cursor was pressed down inside the object,
* "move": cursor is being moved while pressed,
* "up": cursor was released,
* "key": a key was pressed while the cursor was inside the object


Support for Astropy regions
===========================
Ginga provides a module for plotting Astropy ``regions`` shapes on
canvases.  To use this, import the ``ginga.util.ap_regions`` module and
use one of the three module functions
``astropy_region_to_ginga_canvas_object``, ``add_region``, or
``ginga_canvas_object_to_astropy_region``.

``astropy_region_to_ginga_canvas_object`` takes a ``regions`` shape and
returns a Ginga canvas object that most closely implements the shape.
The object returned can be used like any Ginga canvas object: it can be
used in a compound object, added to a canvas, etc.
Assuming you have a viewer ``v`` and an Astropy region ``r``:

.. code-block:: python

    from ginga.util import ap_region
    obj = ap_region.astropy_region_to_ginga_canvas_object(r)
    canvas = v.get_canvas()
    canvas.add(obj)

``add_region`` is a convenience method for both converting an object and
adding it to a canvas.  

.. code-block:: python

    ap_region.add_region(canvas, r)

``ginga_canvas_object_to_astropy_region`` provides the reverse
transformation, taking a Ginga canvas object and converting it to the
closest representation as an Astropy region.

.. code-block:: python

    r = ap_region.ginga_canvas_object_to_astropy_region(obj)

