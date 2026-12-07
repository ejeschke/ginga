#
# loader.py -- upper level routines used to load data
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
from ginga.misc import Bunch
from ginga.util import iohelper, compat


# Holds all openers keyed by name
loader_registry = dict()


# Holds all openers keyed by MIME type
loader_by_mimetype = dict()


def load_data(filespec, idx=None, logger=None, **kwargs):
    """Load data from a file.

    This call is used to load a data item from a filespec (path or URL)

    Parameters
    ----------
    filespec : str
        The path of the file to load (can be a URL).

    idx : int or string (optional)
        The index or name of the data unit in the file (e.g. an HDU name)

    logger : python logger (optional)
        A logger to record progress opening the item

    All other keyword parameters are passed to the opener chosen for
    the file type.

    Returns
    -------
    data_obj : a data object for a ginga viewer

    """
    global loader_registry

    info = iohelper.get_fileinfo(filespec)
    filepath = info.filepath

    if idx is None:
        idx = info.numhdu

    # Assume type to be a FITS image unless the MIME association says
    # it is something different.
    try:
        typ, subtyp = iohelper.guess_filetype(filepath)

    except Exception as e:
        msg = "error determining file type of '{}': {}".format(filepath, e)
        if logger is not None:
            logger.warning(msg)
        raise ValueError(msg)

    mimetype = '%s/%s' % (typ, subtyp)
    logger.debug("determined MIME type: {}'".format(mimetype))

    openers = filter_openers(get_openers(mimetype), filepath)
    if len(openers) == 0:
        msg = "No openers found for type '{}'".format(mimetype)
        if logger is not None:
            logger.warning(msg)
        raise ValueError(msg)

    opener = openers[0].opener(logger)
    with opener.open_file(filepath) as opn_f:
        data_obj = opener.load_idx(idx, **kwargs)

    return data_obj


# For consistency with specific format loader modules (io_fits, etc).
load_file = load_data


def add_opener(opener, mimetypes, priority=0, note=''):
    """Add an opener to the registry of file openers.

    Parameters
    ----------
    opener : subclass of `~ginga.util.io.io_base.BaseIOHandler`
        a class that implements an opener

    mimetypes : list of str
        a sequence of the MIME types this opener can handle

    priority : int
        a priority that ranks this opener compared to others registered
        for the same MIME types.  The lower the number (negative ok) the
        higher the priority.  Default: 0

    note : str
        a short note that will be displayed to describe the opener
        in GUIs
    """
    global loader_by_mimetype, loader_registry
    if opener.name in loader_registry:
        loader_rec = loader_registry[opener.name]
        loader_rec.mimetypes.update(set(mimetypes))
    else:
        loader_rec = Bunch.Bunch(name=opener.name, opener=opener,
                                 mimetypes=set(mimetypes), note=note)
        loader_registry[opener.name] = loader_rec

    mimetype_rec = Bunch.Bunch(opener=loader_rec, priority=priority)
    for mimetype in mimetypes:
        bnchs = loader_by_mimetype.setdefault(mimetype, {})
        bnchs[opener.name] = mimetype_rec


def get_opener(name):
    """Returns the opener named by `name`
    """
    global loader_registry
    return loader_registry[name]


def get_openers(mimetype):
    """Returns a list of openers that are registered that can open `mimetype`
    files, with all but the best (matching) priority removed.
    """
    global loader_by_mimetype
    bnchs = loader_by_mimetype.setdefault(mimetype, {})
    if len(bnchs) == 0:
        return []

    # if there is more than one possible opener, return the list of
    # those that have the best (i.e. lowest) equal priority
    priority = min([bnch.priority for bnch in bnchs.values()])
    return [loader_registry[name] for name, bnch in bnchs.items()
            if bnch.priority <= priority]


def filter_openers(openers, filepath):
    """Remove from `openers` (as returned by get_openers()) those that
    should not be used for the file `filepath`, by the opener's
    ``check_file(filepath)`` class method, if it has one: e.g. the Pillow
    opener for a 16-bit RGB image, if OpenCv can read it at full depth.
    The openers are returned as they are if none would be left.
    """
    if len(openers) < 2:
        return openers
    res = []
    for bnch in openers:
        check_file = getattr(bnch.opener, 'check_file', None)
        try:
            if check_file is None or check_file(filepath):
                res.append(bnch)
        except Exception:
            res.append(bnch)
    return res if len(res) > 0 else openers


def handle_drop_event(viewer, drop_event):
    logger = viewer.logger

    if drop_event.drag_type in ['uris', 'paths']:
        for item in drop_event.contents['body']:
            dataobj = load_data(item, logger=viewer.logger)
            viewer.set_dataobj(dataobj)

    elif drop_event.drag_type == 'blobs':
        # PG widgets
        for f_dct in drop_event.contents['body']:
            mimetype = f_dct['type']
            openers = get_openers(mimetype)
            if len(openers) == 0:
                msg = "No openers found for type '{}'".format(mimetype)
                logger.error(msg)
                raise ValueError(msg)

            # decode the buffer as needed
            encoding = f_dct['encoding']
            if encoding == 'bytes':
                # no decoding needed
                buf = f_dct['data']
            else:
                msg = f"No decoder for encoding type '{encoding}' of blob"
                logger.error(msg)
                raise ValueError(msg)

            opener = openers[0].opener(logger)
            with opener.open_buffer(f_dct['name'], buf) as opn_f:
                numhdu, hdu = opn_f.find_first_good_hdu()
                dataobj = opn_f.load_hdu(hdu)
            viewer.set_dataobj(dataobj)

    else:
        drag_type = drop_event.drag_type
        msg = f"No handler for drag type '{drag_type}'"
        logger.error(msg)
        raise ValueError(msg)


def get_all_openers():
    """Return a sequence of all known openers.
    """
    return loader_registry.values()


def discover_loaders():
    group = 'ginga_loaders'
    discovered_loaders = compat.ep_get(group)
    for entry_point in discovered_loaders:
        try:
            opener_class = entry_point.load()
            try:
                opener_class.check_availability()
            except Exception:
                continue

            add_opener(opener_class, opener_class.mimetypes,
                       note=opener_class.__doc__)

        except Exception as e:
            print("Error trying to load entry point %s: %s" % (
                str(entry_point), str(e)))


if len(loader_registry) == 0:
    discover_loaders()
