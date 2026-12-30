"""Tests for ginga.util.syncops."""

from ginga.util.syncops import Shelf


def test_stocker_nests():
    """The shelf stays blocked until the end of the outermost stocker."""
    shelf = Shelf()
    stocker = shelf.get_stocker()
    with stocker:
        with stocker:
            assert shelf.is_blocked()
        assert shelf.is_blocked()
        with shelf.get_stocker():
            pass
        assert shelf.is_blocked()
    assert not shelf.is_blocked()
