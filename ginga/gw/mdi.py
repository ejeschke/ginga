# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
The parts of an MDI (multiple document interface) widget that don't depend
on the toolkit.

GTK has no such widget, so the gtk3 and gtk4 backends have their own.  The
class here places new subwindows, minimizes, maximizes and restores them, and
moves and resizes them with the mouse.
"""

__all__ = ['MDI_BACKGROUND', 'MDIStateMixin']

# distance from a corner, along an edge, that still counts as the corner
CORNER_PX = 20
# part of a subwindow, in pixels, that always stays inside the area
KEEP_PX = 60

# color of the area behind the sub-windows, in all toolkits
MDI_BACKGROUND = "#9f9f9f"


class MDIStateMixin:
    """Placing, minimizing, maximizing and restoring of subwindows, and
    moving and resizing them with the mouse.

    The class this is mixed into needs to provide:

    * ``children``, the list of subwindows
    * ``cascade_offset``, the distance between staggered subwindows
    * ``get_view_size()``, the size of the visible area
    * ``get_minimum_size(subwin)``, the smallest size of a subwindow
    * ``place_frame(subwin, x, y)`` and ``size_frame(subwin, wd, ht)``, to
      move and resize a subwindow on the screen
    * ``get_widget_position(frame)`` and ``get_widget_size(frame)``, the
      geometry of the frame of a subwindow on the screen
    * ``get_stacking_order()``, the subwindows from the bottom to the top
    * ``is_on_title(subwin, x, y)``, whether a point is on the part of the
      title bar that moves the subwindow (i.e. not on a button)
    * ``show_cursor(subwin, name)``, to use a cursor by its CSS name, or the
      normal one if it is `None`
    * ``set_current_page(idx)``, to raise a subwindow
    * ``_update_area_size()``

    and pass on the events of the pointer *before* the contents of the
    subwindows get them (see `drag_begin`, `drag_update`, `drag_end`,
    `pointer_moved` and `pointer_left`),

    and a subwindow needs to provide:

    * ``x``, ``y``, ``width`` and ``height``, its geometry
    * ``state`` ('normal', 'minimized' or 'maximized'),
      ``normal_geometry`` (initially `None`) and ``moved_minimized``
      (whether it was moved since it was minimized, initially `False`)
    * ``show_state()``, to show the contents (unless minimized) and the
      icons of the buttons that go with the state
    * ``raise_()``
    * ``frame``, the widget with everything, and ``border_wd``, the width of
      its border
    """

    # what the mouse is doing, see drag_begin()
    _drag = None
    _cursor_subwin = None

    def get_initial_position(self):
        """Get a position for a new window.

        Windows are staggered, so that they don't hide the title bars of
        the others (unless there are many).

        Returns
        -------
        (x, y) : tuple of int
            The position of the upper left corner
        """
        positions = [(i * self.cascade_offset, i * self.cascade_offset)
                     for i in range(10)]
        used = [(subwin.x, subwin.y) for subwin in self.children]
        for pos in positions:
            # NOTE: allow for windows that were moved a little
            if not any(abs(pos[0] - x) < 25 and abs(pos[1] - y) < 25
                       for x, y in used):
                return pos
        return positions[len(self.children) % len(positions)]

    def _set_geometry(self, subwin, x, y, wd, ht):
        # NOTE: not with move_page() and resize_page(), which are for
        # changes to the geometry that should be remembered
        self.size_frame(subwin, wd, ht)
        self.place_frame(subwin, x, y)
        subwin.x, subwin.y = x, y
        subwin.width, subwin.height = wd, ht

    def _set_state(self, subwin, state):
        if subwin.state == 'normal':
            subwin.normal_geometry = (subwin.x, subwin.y,
                                      subwin.width, subwin.height)
        was_minimized = (subwin.state == 'minimized')
        subwin.state = state
        subwin.moved_minimized = False
        subwin.show_state()
        if was_minimized:
            self.arrange_minimized()

    def maximize_page(self, subwin):
        """Make a subwindow fill the visible area.

        Parameters
        ----------
        subwin : MDISubWindow
            The subwindow
        """
        if subwin.state != 'maximized':
            self._set_state(subwin, 'maximized')
        subwin.raise_()
        self._set_geometry(subwin, 0, 0, *self.get_view_size())
        self._update_area_size()

    def minimize_page(self, subwin):
        """Reduce a subwindow to its title bar, at the bottom of the area.

        Parameters
        ----------
        subwin : MDISubWindow
            The subwindow
        """
        if subwin.state == 'minimized':
            return
        self._set_state(subwin, 'minimized')
        wd, ht = self.get_minimum_size(subwin)
        others = [other for other in self.children
                  if other is not subwin and other.state == 'minimized']
        x, y = self._get_minimized_position(others, wd, ht)
        self._set_geometry(subwin, x, y, wd, ht)
        self._update_area_size()

    def arrange_minimized(self):
        """Close the gaps between the minimized subwindows.

        They keep their order.  The ones that the user moved stay where they
        are.
        """
        minimized = [subwin for subwin in self.children
                     if subwin.state == 'minimized']
        placed = [subwin for subwin in minimized if subwin.moved_minimized]
        row = [subwin for subwin in minimized if not subwin.moved_minimized]
        # from left to right and then upwards
        row.sort(key=lambda subwin: (-(subwin.y + subwin.height), subwin.x))
        for subwin in row:
            wd, ht = subwin.width, subwin.height
            x, y = self._get_minimized_position(placed, wd, ht)
            if (x, y) != (subwin.x, subwin.y):
                self._set_geometry(subwin, x, y, wd, ht)
            placed.append(subwin)

    def _get_minimized_position(self, others, wd, ht):
        # the first free place, from left to right and then upwards
        view_wd, view_ht = self.get_view_size()
        y = max(0, view_ht - ht)
        while True:
            row = [other for other in others
                   if other.y < y + ht and y < other.y + other.height]
            for x in sorted([0] + [other.x + other.width for other in row]):
                if ((x == 0 or x + wd <= view_wd) and
                    not any(other.x < x + wd and x < other.x + other.width
                            for other in row)):
                    return x, y
            if y < ht:
                # no place left
                return 0, y
            y -= ht

    def restore_page(self, subwin):
        """Undo minimizing or maximizing a subwindow.

        Parameters
        ----------
        subwin : MDISubWindow
            The subwindow
        """
        if subwin.state == 'normal':
            return
        self._set_state(subwin, 'normal')
        subwin.raise_()
        self._set_geometry(subwin, *subwin.normal_geometry)
        self._update_area_size()

    def toggle_maximize_page(self, subwin):
        """Maximize a subwindow, or restore it if it is maximized."""
        if subwin.state == 'maximized':
            self.restore_page(subwin)
        else:
            self.maximize_page(subwin)

    def toggle_minimize_page(self, subwin):
        """Minimize a subwindow, or restore it if it is minimized."""
        if subwin.state == 'minimized':
            self.restore_page(subwin)
        else:
            self.minimize_page(subwin)

    def move_page(self, subwin, x, y):
        """Move a subwindow.  If it is maximized it is restored first."""
        if subwin.state == 'maximized':
            self.restore_page(subwin)
        self.place_frame(subwin, x, y)
        subwin.x, subwin.y = x, y
        if subwin.state == 'minimized':
            subwin.moved_minimized = True
            self.arrange_minimized()

    def resize_page(self, subwin, wd, ht):
        """Resize a subwindow.  If it is minimized or maximized it is
        restored first."""
        self.restore_page(subwin)
        self.size_frame(subwin, wd, ht)
        subwin.width, subwin.height = wd, ht

    def view_resized(self):
        """Adapt the maximized and minimized subwindows to the size of the
        area."""
        view_wd, view_ht = self.get_view_size()
        for subwin in self.children:
            if (subwin.state == 'maximized' and
                (subwin.width, subwin.height) != (view_wd, view_ht)):
                self._set_geometry(subwin, 0, 0, view_wd, view_ht)
        self.arrange_minimized()
        self._update_area_size()

    # ---- mouse ----

    def _get_subwin_at(self, x, y):
        for subwin in reversed(self.get_stacking_order()):
            x1, y1 = self.get_widget_position(subwin.frame)
            wd, ht = self.get_widget_size(subwin.frame)
            if x1 <= x < x1 + wd and y1 <= y < y1 + ht:
                return subwin
        return None

    def get_edges_at(self, subwin, x, y):
        """Get the edges of a subwindow that can be dragged from a point.

        Parameters
        ----------
        subwin : MDISubWindow
            The subwindow

        x, y : float
            The point, in the coordinates of the area

        Returns
        -------
        edges : str
            The direction of the edge ('n', 's', 'e' or 'w') or corner
            ('nw', 'ne', 'sw' or 'se'), or '' if the point is not on the
            border
        """
        x1, y1 = self.get_widget_position(subwin.frame)
        wd, ht = self.get_widget_size(subwin.frame)
        left, top = x - x1, y - y1
        right, bottom = x1 + wd - x, y1 + ht - y
        if min(left, top, right, bottom) > subwin.border_wd:
            return ''
        # near a corner?
        vert = ('n' if top <= CORNER_PX else
                's' if bottom <= CORNER_PX else '')
        horiz = ('w' if left <= CORNER_PX else
                 'e' if right <= CORNER_PX else '')
        return vert + horiz

    def drag_begin(self, x, y):
        """Handle a press of the main button.

        Raises the subwindow at that point.

        Parameters
        ----------
        x, y : float
            The point, in the coordinates of the area

        Returns
        -------
        claimed : bool
            `True` if the subwindow will be moved or resized, or `False` if
            the press is for the contents or buttons
        """
        self._drag = None
        subwin = self._get_subwin_at(x, y)
        if subwin is None:
            return False
        self.set_current_page(self.children.index(subwin))

        edges = self.get_edges_at(subwin, x, y)
        if edges == '' and (subwin.state == 'maximized' or
                            not self.is_on_title(subwin, x, y)):
            return False

        x1, y1 = self.get_widget_position(subwin.frame)
        wd, ht = self.get_widget_size(subwin.frame)
        min_size = (0, 0)
        if edges != '':
            min_size = self.get_minimum_size(subwin)
            self.size_frame(subwin, wd, ht)
        self._drag = (subwin, edges, (x1, y1, wd, ht), min_size)
        return True

    def _get_dragged_geometry(self, dx, dy):
        _, edges, (x, y, wd, ht), (min_wd, min_ht) = self._drag
        dx, dy = int(round(dx)), int(round(dy))
        if edges == '':
            # moving: the title bar must stay within reach
            return max(x + dx, KEEP_PX - wd), max(y + dy, 0), wd, ht

        new_wd, new_ht = wd, ht
        if 'e' in edges:
            new_wd = max(wd + dx, min_wd)
        elif 'w' in edges:
            new_wd = max(wd - dx, min_wd)
            x += wd - new_wd
        if 's' in edges:
            new_ht = max(ht + dy, min_ht)
        elif 'n' in edges:
            new_ht = max(ht - max(dy, -y), min_ht)
            y += ht - new_ht
        return x, y, new_wd, new_ht

    def drag_update(self, dx, dy):
        """Handle a movement of the pointer with the main button pressed.

        Parameters
        ----------
        dx, dy : float
            The distance from the point where the button was pressed
        """
        if self._drag is None:
            return
        subwin, edges, geometry, _ = self._drag
        if subwin not in self.children:
            # <-- removed meanwhile
            self._drag = None
            return
        if edges != '' and subwin.state != 'normal':
            if round(dx) == 0 and round(dy) == 0:
                return
            # resizing a minimized or maximized window makes it a normal one
            self._set_state(subwin, 'normal')
            self._drag = (subwin, edges, geometry,
                          self.get_minimum_size(subwin))
        self._set_geometry(subwin, *self._get_dragged_geometry(dx, dy))
        self._update_area_size()

    def drag_end(self, dx, dy):
        """Handle the release of the main button.

        Parameters
        ----------
        dx, dy : float
            The distance from the point where the button was pressed
        """
        if self._drag is None:
            return
        self.drag_update(dx, dy)
        if self._drag is None:
            return
        subwin, edges, (x0, y0, wd0, ht0), _ = self._drag
        x, y, wd, ht = self._get_dragged_geometry(dx, dy)
        self._drag = None
        if subwin.state != 'normal':
            # <-- a minimized window was moved: nothing to remember
            if (x, y) != (x0, y0):
                subwin.moved_minimized = True
                self.arrange_minimized()
                self._update_area_size()
            return
        # NOTE: these are what the wrapped widget remembers
        if (x, y) != (x0, y0):
            self.move_page(subwin, x, y)
        if (wd, ht) != (wd0, ht0):
            self.resize_page(subwin, wd, ht)
        self._update_area_size()

    def pointer_moved(self, x, y):
        """Show a cursor for resizing, if the pointer is on a border.

        Parameters
        ----------
        x, y : float
            The point, in the coordinates of the area
        """
        if self._drag is not None:
            return
        subwin = self._get_subwin_at(x, y)
        edges = '' if subwin is None else self.get_edges_at(subwin, x, y)
        if self._cursor_subwin not in (None, subwin):
            self.show_cursor(self._cursor_subwin, None)
        self._cursor_subwin = subwin
        if subwin is not None:
            self.show_cursor(subwin, None if edges == '' else
                             edges + '-resize')

    def pointer_left(self):
        """Go back to the normal cursor."""
        if self._drag is None and self._cursor_subwin is not None:
            self.show_cursor(self._cursor_subwin, None)
            self._cursor_subwin = None
