#
# widget_helpers.py -- common backend routines
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

from decimal import Decimal

DIALOG_FLAGS_ONTOP = 0x1


def slider_digits(incr_value):
    """Get the number of decimals for a slider of `float` values.

    Parameters
    ----------
    incr_value : float
        The step of the slider

    Returns
    -------
    digits : int
        Enough decimals to show each step, but at least 2
    """
    exponent = Decimal(repr(float(incr_value))).normalize().as_tuple().exponent
    return min(max(2, -exponent), 10)


def check_title_pos(pos):
    """Check the position of the title of a frame.

    Parameters
    ----------
    pos : float
        The part of the free space that is to the left of the title, from
        0.0 (title at the left) to 1.0 (at the right)

    Returns
    -------
    pos : float
        The same position

    Raises
    ------
    ValueError
        If the position is outside of these limits
    """
    pos = float(pos)
    if not 0.0 <= pos <= 1.0:
        raise ValueError(f"title position should be from 0.0 to 1.0: {pos}")
    return pos


def check_scroll_pos(pos):
    """Check a position to scroll to.

    Parameters
    ----------
    pos : float
        The position, from 0.0 (the start) to 1.0 (the end)

    Returns
    -------
    pos : float
        The same position

    Raises
    ------
    ValueError
        If the position is outside of these limits
    """
    pos = float(pos)
    if not 0.0 <= pos <= 1.0:
        raise ValueError(f"scroll position should be from 0.0 to 1.0: {pos}")
    return pos


def check_stretch(index, stretch):
    """Check the arguments for setting the stretch of a row or column.

    Parameters
    ----------
    index : int
        The row or column, counting from 0

    stretch : int
        Its share of the extra space

    Raises
    ------
    ValueError
        If one of them is negative
    """
    if index < 0:
        raise ValueError(f"no such row or column: {index}")
    if stretch < 0:
        raise ValueError(f"stretch should not be negative: {stretch}")


class GridStretchMixin:
    """Keeps the stretch of the rows and columns of a grid.

    The class needs a method `_apply_stretch()` that uses `_stretch`: a dict
    of the stretch by index for the rows, and one for the columns.
    """

    def __init__(self):
        super().__init__()
        self._stretch = ({}, {})

    def _set_stretch(self, axis, index, stretch):
        check_stretch(index, stretch)
        if stretch > 0:
            self._stretch[axis][index] = stretch
        else:
            self._stretch[axis].pop(index, None)
        self._apply_stretch()

    def set_row_stretch(self, row, stretch):
        """Set the share of the extra height that a row gets.

        If this is set for some rows, the others only get the height that
        they need.

        Parameters
        ----------
        row : int
            The row, counting from 0.  It may be one that is added later.

        stretch : int
            The share, relative to that of the other rows; 0 for none
        """
        self._set_stretch(0, row, stretch)

    def set_column_stretch(self, col, stretch):
        """Set the share of the extra width that a column gets.

        If this is set for some columns, the others only get the width that
        they need.

        Parameters
        ----------
        col : int
            The column, counting from 0.  It may be one that is added later.

        stretch : int
            The share, relative to that of the other columns; 0 for none
        """
        self._set_stretch(1, col, stretch)

    def _row_inserted(self, index):
        self._stretch = ({(row + 1 if row >= index else row): stretch
                          for row, stretch in self._stretch[0].items()},
                         self._stretch[1])

    def _row_deleted(self, index):
        self._stretch = ({(row - 1 if row > index else row): stretch
                          for row, stretch in self._stretch[0].items()
                          if row != index},
                         self._stretch[1])
