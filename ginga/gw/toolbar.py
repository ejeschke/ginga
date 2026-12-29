# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
The parts of a scrollable toolbar that don't depend on the version of GTK.
"""

__all__ = ['ToolbarScrollerMixin']


class ToolbarScrollerMixin:
    """Lets a toolbar be smaller than its contents.

    If some of the contents don't fit, there is a button at each end that
    scrolls to more of them.  The mouse wheel does that, too.

    A backend mixes this into a widget that holds the first button, the
    scrolled contents and the last button.  It needs to provide:

    * ``get_length()``, the size of the whole widget along the toolbar,
    * ``call_later(func)``, to call a function once, when idle,

    and calls `setup_scrolling`.
    """
    # distance in pixels to scroll for a step of the mouse wheel
    STEP_PX = 40
    # part of the visible contents to scroll for a click on a button
    PAGE_FRACTION = 0.8

    def setup_scrolling(self, adjustment, first, last):
        """Set up the scrolling.

        Parameters
        ----------
        adjustment : `Gtk.Adjustment`
            The adjustment of the scrolled contents

        first, last : `Gtk.Button`
            The buttons to scroll towards the start and the end
        """
        self._adjustment = adjustment
        self._buttons = (first, last)
        self._update_pending = False

        first.connect('clicked', lambda w: self.scroll_page(-1))
        last.connect('clicked', lambda w: self.scroll_page(1))
        for name in ('changed', 'value-changed'):
            adjustment.connect(name, self._adjustment_cb)

    def is_overflowing(self):
        """Check whether some of the contents don't fit.

        Returns
        -------
        tf : bool
            `True` if they wouldn't fit even without the buttons
        """
        return self._adjustment.get_upper() > self.get_length() + 0.5

    def scroll_by(self, px):
        """Scroll the contents.

        Parameters
        ----------
        px : int or float
            The distance in pixels, negative towards the start

        Returns
        -------
        tf : bool
            `False` if there is nothing to scroll
        """
        if not self.is_overflowing():
            return False
        adj = self._adjustment
        # NOTE: this keeps it within the limits
        adj.set_value(adj.get_value() + px)
        return True

    def scroll_page(self, direction):
        """Scroll by most of what is visible.

        Parameters
        ----------
        direction : int
            -1 towards the start, or 1 towards the end
        """
        px = max(self.STEP_PX,
                 self._adjustment.get_page_size() * self.PAGE_FRACTION)
        return self.scroll_by(direction * px)

    def _adjustment_cb(self, adjustment):
        # NOTE: widgets can't be shown or hidden while they are laid out
        if not self._update_pending:
            self._update_pending = True
            self.call_later(self._update_buttons)

    def _update_buttons(self):
        """Show the buttons if needed, and enable those that do something."""
        self._update_pending = False
        adj = self._adjustment
        overflowing = self.is_overflowing()
        first, last = self._buttons
        value, end = adj.get_value(), adj.get_upper() - adj.get_page_size()
        first.set_sensitive(value > 0.5)
        last.set_sensitive(value < end - 0.5)
        for button in self._buttons:
            if button.get_visible() != overflowing:
                button.set_visible(overflowing)
