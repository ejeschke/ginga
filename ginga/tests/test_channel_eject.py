"""Tests of what a channel of the reference viewer does with a data object
that is dropped from its memory cache."""

import logging
import threading
from unittest import mock

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.misc import Datasrc, Settings
from ginga.rv.Channel import Channel, ChannelError

logger = logging.getLogger('test_channel_eject')


def test_datasrc_eject_cb():
    ejected = []
    src = Datasrc.Datasrc(2, eject_cb=lambda k, v: ejected.append((k, v)))
    for key in 'abc':
        src[key] = key.upper()
    assert ejected == [('a', 'A')]
    assert list(src.keys(sort='time')) == ['b', 'c']

    # not for items removed on purpose
    src.remove('b')
    assert ejected == [('a', 'A')]

    src['d'] = 'D'
    src.set_bufsize(1)
    assert ejected == [('a', 'A'), ('c', 'C')]
    assert list(src.keys(sort='time')) == ['d']


class Shell:
    """The parts of the reference viewer that a channel uses."""

    def __init__(self):
        self.logger = logger
        self.callbacks = []
        self.status = []
        self.load_image = mock.Mock()
        self.load_file = mock.Mock()

    def gui_do(self, method, *args, **kwargs):
        return method(*args, **kwargs)

    def nongui_do(self, method, *args, **kwargs):
        return method(*args, **kwargs)

    def make_async_gui_callback(self, name, *args):
        self.callbacks.append((name, args))

    def show_status(self, text):
        self.status.append(text)

    def removed(self):
        return [args[1] for name, args in self.callbacks
                if name == 'remove-image']


def make_channel(num_images=2):
    settings = Settings.SettingGroup()
    settings.set(numImages=num_images, sort_order='loadtime')
    channel = Channel('Image', Shell(), settings)
    channel.viewer = mock.Mock()
    return channel


def make_image(name, path=None):
    image = AstroImage(np.zeros((4, 4)), logger=logger)
    image.set(name=name, path=path)
    return image


def test_eject():
    """An image that can't be loaded again is removed from the channel when
    it is dropped from memory; one that can is kept."""
    channel = make_channel()
    mosaic = make_image('mosaic')
    # e.g. shown in the channel viewer: it is removed from the channel all
    # the same (and still shown)
    channel.viewer.get_dataobj.return_value = mosaic
    for image in [mosaic, make_image('file1', path='/tmp/file1.fits'),
                  make_image('buffer')]:
        channel.add_image(image, silent=True)
    assert channel.can_reload('file1')
    assert not channel.can_reload('buffer')
    assert 'mosaic' not in channel.datasrc
    assert channel.get_image_names() == ['file1', 'buffer']
    assert channel.fv.removed() == ['mosaic']
    assert "'mosaic' was dropped from memory" in channel.fv.status[-1]
    channel.viewer.clear.assert_not_called()

    channel.add_image(make_image('other'), silent=True)
    # file1 can be loaded again
    assert channel.get_image_names() == ['file1', 'buffer', 'other']
    assert channel.fv.removed() == ['mosaic']

    # an image that is removed can be added again
    channel.add_image(mosaic, silent=True)
    assert 'mosaic' in channel.get_image_names()


def test_eject_added_again():
    """Nothing is removed if the image is back in memory by the time the
    channel acts on it."""
    channel = make_channel(num_images=1)
    deferred = []
    channel.fv.gui_do = lambda method, *args: deferred.append((method, args))
    image = make_image('buffer')
    channel.add_image(image, silent=True)
    channel.add_image(make_image('other'), silent=True)
    channel.add_image(image, silent=True)
    for method, args in deferred:
        method(*args)
    assert 'buffer' in channel.get_image_names()
    assert channel.fv.removed() == ['other']


def test_switch_name_unloadable():
    """Switching to an image that can't be loaded again removes it."""
    channel = make_channel(num_images=0)
    channel.add_image(make_image('buffer'), silent=True)
    channel.datasrc.remove('buffer')
    with pytest.raises(ChannelError, match="can't be loaded again"):
        channel.switch_name('buffer')
    assert channel.get_image_names() == []


def test_mosaic_removed():
    """The Mosaic plugin forgets its mosaic when it is removed from its
    channel (but not when an image with that name is removed from another
    channel)."""
    from ginga.rv.plugins.Mosaic import Mosaic

    plugin = Mosaic.__new__(Mosaic)
    plugin.fv = mock.Mock()
    plugin.fv.nongui_do = lambda method, *args: method(*args)
    plugin.fv.assert_nongui_thread = lambda: None
    plugin.mosaic_chname = 'Mosaic'
    plugin.ev_intr = threading.Event()
    plugin.mosaic_lock = threading.Lock()
    plugin.mosaicer = mock.Mock()
    img_mosaic = make_image('mosaic0')
    plugin.mosaicer.baseimage = plugin.img_mosaic = img_mosaic

    plugin._remove_image_cb(None, 'Image', 'mosaic0', None)
    plugin._remove_image_cb(None, 'Mosaic', 'other', None)
    assert not plugin.ev_intr.is_set()
    plugin.mosaicer.reset.assert_not_called()

    plugin._remove_image_cb(None, 'Mosaic', 'mosaic0', None)
    assert plugin.ev_intr.is_set()
    plugin.mosaicer.reset.assert_called_once()
    assert plugin.img_mosaic is None
