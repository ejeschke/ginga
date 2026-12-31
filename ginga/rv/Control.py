#
# Control.py -- Controller for the Ginga reference viewer.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
# stdlib imports
import sys
import os
import traceback
import time
import logging
import inspect
import numbers
from collections import OrderedDict

# Local application imports
from ginga import cmap, imap
from ginga.misc import Bunch, Timer, Future
from ginga.util import catalog, iohelper, loader
from ginga.util import viewer as gviewer
from ginga.canvas.CanvasObject import drawCatalog
from ginga.modes import modeinfo

# GUI imports
from ginga.gw import Widgets, Viewers, GwHelp
from ginga.fonts import font_asst
from ginga.locale.localize import _tr, N_
from ginga.util.paths import icondir as icon_dir

# Version
from ginga import __version__

# Reference viewer
from ginga.rv.GenericControl import GenericShell
from ginga.rv.Channel import Channel
from ginga.rv.rvmode import RVMode


pluginconfpfx = None

# Canonical workspace-type values, in the order they are presented in the
# "Add Workspace" dialog's type combo box.  The combo box shows translated
# labels, so callbacks must map the *index* back to these canonical values
# rather than comparing the (possibly translated) displayed text.
wstype_values = ['tabs', 'grid', 'mdi', 'stack']
# marked for translation; rendered with _tr() at display time (values above
# are the canonical strings recovered by index)
wstype_labels = [N_('Tabs'), N_('Grid'), N_('MDI'), N_('Stack')]


class ControlError(Exception):
    pass


class GingaViewError(Exception):
    pass


class GingaShell(GenericShell):
    """
    Main Ginga shell for housing plugins and running the reference
    viewer.

    """
    def __init__(self, logger, thread_pool, module_manager, preferences,
                 ev_quit=None, ws_sock=None):

        # Create general preferences
        self.prefs = preferences
        settings = self.prefs.create_category('general')
        settings.add_defaults(appname='ginga',
                              title="Ginga",
                              fixedFont=None,
                              serifFont=None,
                              sansFont=None,
                              channel_follows_focus=False,
                              scrollbars='off',
                              numImages=10,
                              # most memory (MB) the images in memory in a
                              # channel may use (0 = no limit)
                              memoryLimitMB=0,
                              # Offset to add to numpy-based coords
                              # FITS standard
                              pixel_coords_offset=1.0,
                              # save primary header when loading files
                              save_primary_header=True,
                              inherit_primary_header=False,
                              cursor_interval=0.050,
                              confirm_shutdown=True,
                              download_folder=None,
                              save_layout=False,
                              channel_prefix="Image")
        # NOTE: the reference viewer has usually loaded these settings
        # already and overridden some of them from the command line, so
        # don't load them again, which would undo those overrides
        if not settings.loaded:
            settings.load(onError='silent')

        GenericShell.__init__(self, logger, thread_pool, module_manager,
                              preferences, ev_quit=ev_quit, ws_sock=ws_sock)

        # For callbacks
        for name in ('add-image', 'channel-change', 'remove-image',
                     'add-channel', 'delete-channel', 'rename-channel',
                     'field-info',
                     'add-image-info', 'remove-image-info', 'viewer-select',
                     'viewer-create'):
            self.enable_callback(name)

        # Initialize the timer factory.  Under the async (single event
        # loop) task pool there are no usable threads, so use event-loop
        # timers instead of thread-based ones.
        async_timers = (self.get_taskpool_type() == 'async')
        self.timer_factory = Timer.TimerFactory(ev_quit=self.ev_quit,
                                                logger=self.logger,
                                                async_timers=async_timers)
        self.timer_factory.wind()

        self.channel = Bunch.caselessDict()
        self.channel_names = []
        self.cur_channel = None

        # Load bindings preferences
        bindprefs = self.prefs.create_category('bindings')
        bindprefs.load(onError='silent')

        # some default colormap info
        self.cm = cmap.get_cmap("gray")
        self.im = imap.get_imap("ramp")

        # Initialize catalog and image server bank
        self.imgsrv = catalog.ServerBank(self.logger)

        # state for implementing field-info callback
        self._cursor_task = self.get_backend_timer()
        self._cursor_task.add_callback('expired', self._cursor_timer_cb)
        self._cursor_last_update = time.time()
        self.cursor_interval = self.settings.get('cursor_interval', 0.050)

        # add user preferred fonts for aliases, if present
        fixed_font = self.settings.get('fixedFont', None)
        if fixed_font is not None:
            font_asst.add_alias('fixed', fixed_font)
            font_asst.add_alias('house', fixed_font)

        serif_font = self.settings.get('serifFont', None)
        if serif_font is not None:
            font_asst.add_alias('serif', serif_font)

        sans_font = self.settings.get('sansFont', None)
        if sans_font is not None:
            font_asst.add_alias('sans', sans_font)
            font_asst.add_alias('sans serif', sans_font)
            font_asst.add_alias('sans-serif', sans_font)

        # GUI initialization
        self.iconpath = icon_dir
        self._lsize = None
        self._rsize = None

        self.filesel = None
        # fullscreen viewer and top-level widget
        self.fs_viewer = None
        self.w.fscreen = None

        # adds reference-viewer attribute to those modes that want it
        modeinfo.add_mode(RVMode)
        for modeclass in modeinfo.available_modes:
            if hasattr(modeclass, 'set_shell_ref'):
                modeclass.set_shell_ref(self)

        # register viewers
        gviewer.register_viewer(Viewers.CanvasView)
        gviewer.register_viewer(Viewers.TableViewGw)
        gviewer.register_viewer(Viewers.PlotViewGw)

    def get_server_bank(self):
        return self.imgsrv

    def get_timer(self):
        return self.timer_factory.timer()

    def get_backend_timer(self):
        return self.make_timer()

    def reset_viewer(self):
        channel = self.get_current_channel()
        opmon = channel.opmon
        opmon.deactivate_focused()
        self.normalsize()

    def get_draw_class(self, drawtype):
        drawtype = drawtype.lower()
        return drawCatalog[drawtype]

    def get_draw_classes(self):
        return drawCatalog

    def get_widget_classes(self):
        return Widgets

    # PLUGIN MANAGEMENT

    def start_operation(self, opname):
        return self.start_local_plugin(None, opname)

    def start_local_plugin(self, chname, opname, future=None):
        channel = self.get_channel(chname)
        opmon = channel.opmon
        opmon.start_plugin_future(channel.name, opname, future)
        if hasattr(channel.viewer, 'onscreen_message'):
            channel.viewer.onscreen_message(opname, delay=1.0)

    def stop_local_plugin(self, chname, opname):
        channel = self.get_channel(chname)
        opmon = channel.opmon
        opmon.deactivate(opname)

    def call_local_plugin_method(self, chname, plugin_name, method_name,
                                 args, kwargs):
        """
        Parameters
        ----------
        chname : str
            The name of the channel containing the plugin.

        plugin_name : str
            The name of the local plugin containing the method to call.

        method_name : str
            The name of the method to call.

        args : list or tuple
            The positional arguments to the method

        kwargs : dict
            The keyword arguments to the method

        Returns
        -------
        result : return value from calling the method
        """
        channel = self.get_channel(chname)
        opmon = channel.opmon
        p_obj = opmon.get_plugin(plugin_name)
        method = getattr(p_obj, method_name)
        return self.gui_call(method, *args, **kwargs)

    def start_plugin(self, plugin_name, spec):
        ptype = spec.get('ptype', 'local')
        if ptype == 'local':
            self.start_operation(plugin_name)
        else:
            self.start_global_plugin(plugin_name, raise_tab=True)

    def add_local_plugin(self, spec):
        try:
            spec.setdefault('ptype', 'local')
            name = spec.setdefault('name', spec.get('klass', spec.module))

            pfx = spec.get('pfx', pluginconfpfx)
            path = spec.get('path', None)
            self.plugins.append(spec)
            if spec.get('enabled', True):
                self.mm.load_module(spec.module, pfx=pfx, path=path)

        except Exception as e:
            self.logger.error("Unable to load local plugin '%s': %s" % (
                name, str(e)))

    def add_plugin(self, spec):
        ptype = spec.get('ptype', 'local')
        if ptype == 'global':
            self.add_global_plugin(spec)
        else:
            self.add_local_plugin(spec)

    # BASIC IMAGE OPERATIONS

    def load_image(self, filespec, idx=None, show_error=True):
        """
        A wrapper around ginga.util.loader.load_data()

        Parameters
        ----------
        filespec : str
            The path of the file to load (must reference a single file).

        idx : str, int or tuple; optional, defaults to None
            The index of the image to open within the file.

        show_error : bool, optional, defaults to True
            If `True`, then display an error in the GUI if the file
            loading process fails.

        Returns
        -------
        data_obj : data object named by filespec
        """
        save_prihdr = self.settings.get('save_primary_header', False)
        inherit_prihdr = self.settings.get('inherit_primary_header', False)
        try:
            data_obj = loader.load_data(filespec, logger=self.logger,
                                        idx=idx,
                                        save_primary_header=save_prihdr,
                                        inherit_primary_header=inherit_prihdr)
        except Exception as e:
            errmsg = "Failed to load file '%s': %s" % (
                filespec, str(e))
            self.logger.error(errmsg)
            try:
                (type, value, tb) = sys.exc_info()
                tb_str = "\n".join(traceback.format_tb(tb))
            except Exception as e:
                tb_str = "Traceback information unavailable."
            if show_error:
                self.gui_do(self.show_error, errmsg + '\n' + tb_str)
            raise ControlError(errmsg)

        self.logger.debug("Successfully loaded file into object.")
        return data_obj

    def load_file(self, filepath, chname=None, wait=True,
                  create_channel=True, display_image=True,
                  image_loader=None):
        """Load a file and display it.

        Parameters
        ----------
        filepath : str
            The path of the file to load (must reference a local file).

        chname : str, optional
            The name of the channel in which to display the image.

        wait : bool, optional
            If `True`, then wait for the file to be displayed before returning
            (synchronous behavior).

        create_channel : bool, optional
            Create channel.

        display_image : bool, optional
            If not `False`, then will load the image.

        image_loader : func, optional
            A special image loader, if provided.

        Returns
        -------
        image
            The image object that was loaded.

        """
        if not chname:
            channel = self.get_current_channel()
        else:
            if not self.has_channel(chname) and create_channel:
                self.gui_call(self.add_channel, chname)
            channel = self.get_channel(chname)
        chname = channel.name

        if image_loader is None:
            image_loader = self.load_image

        cache_dir = self.settings.get('download_folder', self.tmpdir)

        info = iohelper.get_fileinfo(filepath, cache_dir=cache_dir)

        # check that file is locally accessible
        if not info.ondisk:
            errmsg = "File must be locally loadable: %s" % (filepath)
            self.gui_do(self.show_error, errmsg)
            return

        filepath = info.filepath

        kwargs = {}
        idx = None
        if info.numhdu is not None:
            kwargs['idx'] = info.numhdu

        try:
            image = image_loader(filepath, **kwargs)

        except Exception as e:
            errmsg = "Failed to load '%s': %s" % (filepath, str(e))
            self.gui_do(self.show_error, errmsg)
            return

        future = Future.Future()
        future.freeze(image_loader, filepath, **kwargs)

        # Save a future for this image to reload it later if we
        # have to remove it from memory
        image.set(loader=image_loader, image_future=future)

        if image.get('path', None) is None:
            image.set(path=filepath)

        # Assign a name to the image if the loader did not.
        name = image.get('name', None)
        if name is None:
            name = iohelper.name_image_from_path(filepath, idx=idx)
            image.set(name=name)

        if display_image:
            # Display image.  If the wait parameter is False then don't wait
            # for the image to load into the viewer
            if wait:
                self.gui_call(self.add_image, name, image, chname=chname)
            else:
                self.gui_do(self.add_image, name, image, chname=chname)
        else:
            self.gui_do(self.bulk_add_image, name, image, chname)

        # Return the image
        return image

    def add_download(self, info, future, download_cb=None):
        """
        Hand off a download to the Downloads plugin, if it is present.

        Parameters
        ----------
        info : `~ginga.misc.Bunch.Bunch`
            A bunch of information about the URI as returned by
            `ginga.util.iohelper.get_fileinfo()`

        future : `~ginga.misc.Future.Future`
            A future that represents the future computation to be performed
            after downloading the file.  Resolving the future will trigger
            the computation.

        download_cb : callable, optional
            If given, called as ``download_cb(fraction)`` with a value in
            [0.0, 1.0] as the download proceeds (in addition to the
            Downloads plugin's own progress display).
        """
        if self.gpmon.has_plugin('Downloads'):
            obj = self.gpmon.get_plugin('Downloads')
            self.gui_do(obj.add_download, info, future, download_cb=download_cb)
        else:
            self.show_error("Please activate the 'Downloads' plugin to"
                            " enable download functionality")

    def download_file(self, url, localpath, future, progress_cb=None):
        """Download *url* to *localpath*, resolving *future* when done.

        This is the low-level file downloader (the Downloads plugin is a
        GUI on top of it).  It is meant to be dispatched via
        ``nongui_do()`` and picks a fetch strategy automatically:

        * in-situ in the browser (Pyodide) -> the browser's async fetch.
          urllib/sockets don't work there, and cross-origin reads need a
          CORS proxy.  A coroutine is returned; in-situ always uses the
          async task pool, so nongui_do awaits it on the event loop.
        * everywhere else (desktop, or pg driving a remote browser over a
          websocket) -> a synchronous download on a worker thread.

        On success *future* is resolved with *localpath*; on failure it is
        resolved with the exception (so ``future.get_value()`` re-raises
        it).  *progress_cb*, if given, is called as ``progress_cb(fraction)``
        with a value in [0.0, 1.0] as the download proceeds.

        Parameters
        ----------
        url : str
            The URL to download.

        localpath : str
            The local file path to write the downloaded data to.

        future : `~ginga.misc.Future.Future`
            Resolved with *localpath* on success, or with the raised
            exception on failure.

        progress_cb : callable, optional
            Called as ``progress_cb(fraction)`` as the download proceeds.
        """
        if self.is_web_backend() and self.is_in_situ():
            return self._download_file_async(url, localpath, future,
                                             progress_cb)
        return self._download_file_sync(url, localpath, future, progress_cb)

    def _download_file_sync(self, url, localpath, future, progress_cb):
        def _dl_indicator(count, blksize, totalsize):
            if progress_cb is not None and totalsize > 0:
                nbytes = int(count * blksize)
                progress_cb(min(1.0, float(nbytes) / float(totalsize)))

        try:
            # press our generic URL server into use as a file downloader
            dl = catalog.URLServer(self.logger, "downloader", "dl", url, "")
            filepath = dl.retrieve(url, filepath=localpath,
                                   cb_fn=_dl_indicator)
            self.logger.info("download of '%s' finished" % (filepath))
            future.resolve(filepath)

        except Exception as e:
            self.logger.error("download of '%s' failed: %s" % (url, e),
                              exc_info=True)
            future.resolve(e)

    async def _download_file_async(self, url, localpath, future, progress_cb):
        try:
            # Browsers block cross-origin *reads* (CORS), so route the
            # external URL through a same-origin proxy when one is
            # configured (the ``fetch_proxy`` setting names a same-origin
            # endpoint that refetches the URL server-side and returns it
            # with permissive CORS headers).  Falls back to a direct fetch
            # otherwise.
            fetch_url = url
            proxy = self.settings.get('fetch_proxy', None)
            if proxy:
                import urllib.parse
                fetch_url = proxy + urllib.parse.quote(url, safe='')
            self.logger.info("downloading (async) '%s'..." % (fetch_url))
            # browser fetch -- the only way to do network I/O under Pyodide
            from pyodide.http import pyfetch
            resp = await pyfetch(fetch_url)

            # Stream the body so we can report incremental progress (and
            # avoid buffering the whole file in memory).  We read off the
            # JS Response's ReadableStream chunk-by-chunk.  ``total`` comes
            # from Content-Length; if the server doesn't supply it we can't
            # compute a fraction, so progress is only reported at the end.
            jsresp = resp.js_response
            clen = jsresp.headers.get('Content-Length')
            total = int(clen) if clen else 0
            reader = jsresp.body.getReader()
            got = 0
            next_update = 0
            update_step = 64 * 1024
            with open(localpath, 'wb') as out_f:
                while True:
                    chunk = await reader.read()
                    if chunk.done:
                        break
                    buf = bytes(chunk.value.to_py())
                    out_f.write(buf)
                    got += len(buf)
                    if (progress_cb is not None and total and
                            got >= next_update):
                        progress_cb(got / total)
                        next_update += update_step

            if progress_cb is not None:
                progress_cb(1.0)
            self.logger.info("download of '%s' finished" % (localpath))
            future.resolve(localpath)

        except Exception as e:
            self.logger.error("download of '%s' failed: %s" % (url, e),
                              exc_info=True)
            future.resolve(e)

    def fetch_url(self, url, future):
        """Fetch the contents of *url* into memory, resolving *future*.

        The in-memory sibling of `download_file`: instead of writing a
        file, it resolves *future* with the response body (``bytes``).
        Intended for small responses (name resolution, catalog queries,
        ...) and meant to be dispatched via ``nongui_do()``.  Like
        `download_file` it picks a strategy automatically:

        * in-situ in the browser (Pyodide) -> the browser's async fetch,
          routed through the ``fetch_proxy`` (CORS).  A coroutine is
          returned; nongui_do awaits it on the event loop.
        * everywhere else -> a synchronous urllib fetch on a worker thread.

        On success *future* is resolved with the response bytes; on failure
        it is resolved with the exception (so ``future.get_value()``
        re-raises it).
        """
        if self.is_web_backend() and self.is_in_situ():
            return self._fetch_url_async(url, future)
        return self._fetch_url_sync(url, future)

    def _fetch_url_sync(self, url, future):
        try:
            from urllib.request import Request, urlopen
            self.logger.info("fetching '%s'..." % (url))
            req = Request(url)
            with urlopen(req) as response:  # nosec
                data = response.read()
            future.resolve(data)

        except Exception as e:
            self.logger.error("fetch of '%s' failed: %s" % (url, e),
                              exc_info=True)
            future.resolve(e)

    async def _fetch_url_async(self, url, future):
        try:
            # Browsers block cross-origin reads (CORS); route through the
            # same-origin proxy named by the ``fetch_proxy`` setting when
            # configured (see download_file).
            fetch_url = url
            proxy = self.settings.get('fetch_proxy', None)
            if proxy:
                import urllib.parse
                fetch_url = proxy + urllib.parse.quote(url, safe='')
            self.logger.info("fetching (async) '%s'..." % (fetch_url))
            from pyodide.http import pyfetch
            resp = await pyfetch(fetch_url)
            data = await resp.bytes()
            future.resolve(data)

        except Exception as e:
            self.logger.error("fetch of '%s' failed: %s" % (url, e),
                              exc_info=True)
            future.resolve(e)

    def open_uri_cont(self, filespec, loader_cont_fn, download_cb=None):
        """Download a URI (if necessary) and do some action on it.

        If the file is already present (e.g. a file:// URI) then this
        merely confirms that and invokes the continuation.

        Parameters
        ----------
        filespec : str
            The path of the file to load (can be a non-local URI)

        loader_cont_fn : func (str) -> None
            A continuation consisting of a function of one argument
            that does something with the file once it is downloaded
            The parameter is the local filepath after download, plus
            any "index" understood by the loader.

        download_cb : callable, optional
            If given, called as ``download_cb(fraction)`` with a value in
            [0.0, 1.0] as a download (if any) proceeds.

        """
        info = iohelper.get_fileinfo(filespec)

        # download file if necessary
        if ((not info.ondisk) and (info.url is not None) and
                (not info.url.startswith('file:'))):
            # create up a future to do the download and set up a
            # callback to handle it when finished
            def _download_cb(future):
                filepath = future.get_value(block=False)
                self.logger.debug("downloaded: %s" % (filepath))
                self.gui_do(loader_cont_fn, filepath + info.idx)

            future = Future.Future()
            future.add_callback('resolved', _download_cb)
            self.add_download(info, future, download_cb=download_cb)
            return

        # invoke the continuation
        loader_cont_fn(info.filepath + info.idx)

    def open_file_cont(self, pathspec, loader_cont_fn):
        """Open a file and do some action on it.

        Parameters
        ----------
        pathspec : str
            The path of the file to load (can be a URI, but must reference
            a local file).

        loader_cont_fn : func (data_obj) -> None
            A continuation consisting of a function of one argument
            that does something with the data_obj created by the loader

        """
        self.assert_nongui_thread()

        info = iohelper.get_fileinfo(pathspec)

        filepath = info.filepath

        if not os.path.exists(filepath):
            errmsg = "File does not appear to exist: '%s'" % (filepath)
            self.gui_do(self.show_error, errmsg)
            return

        warnmsg = ""
        try:
            typ, subtyp = iohelper.guess_filetype(filepath)

        except Exception as e:
            warnmsg = "Couldn't determine file type of '{0:}': " \
                      "{1:}".format(filepath, str(e))
            self.logger.warning(warnmsg)
            typ = None

        def _open_file(opener_class):
            # kwd args to pass to opener
            kwargs = dict()
            save_prihdr = self.settings.get('save_primary_header', False)
            kwargs['save_primary_header'] = save_prihdr
            inherit_prihdr = self.settings.get('inherit_primary_header', False)
            kwargs['inherit_primary_header'] = inherit_prihdr

            # open the file and load the items named by the index
            opener = opener_class(self.logger)
            try:
                with opener.open_file(filepath) as io_f:
                    io_f.load_idx_cont(info.idx, loader_cont_fn, **kwargs)

            except Exception as e:
                errmsg = "Error opening '%s': %s" % (filepath, str(e))
                try:
                    (_type, value, tb) = sys.exc_info()
                    tb_str = "\n".join(traceback.format_tb(tb))
                except Exception as e:
                    tb_str = "Traceback information unavailable."
                self.gui_do(self.show_error, errmsg + '\n' + tb_str)

        def _check_open(errmsg):
            if typ is None:
                errmsg = ("Error determining file type: {0:}\n"
                          "\nPlease choose an opener or cancel, for file:\n"
                          "{1:}".format(errmsg, filepath))
                openers = loader.get_all_openers()
                self.gui_do(self.gui_choose_file_opener, errmsg, openers,
                            _open_file, None, filepath)

            else:
                mimetype = "{}/{}".format(typ, subtyp)
                # (without those that shouldn't read this file, e.g. Pillow
                # for a 16-bit RGB image, which OpenCv reads at full depth)
                openers = loader.filter_openers(loader.get_openers(mimetype),
                                                filepath)

                num_openers = len(openers)
                if num_openers == 1:
                    opener_class = openers[0].opener
                    self.nongui_do(_open_file, opener_class)
                    self.next_dialog()

                elif num_openers == 0:
                    errmsg = ("No registered opener for: '{0:}'\n"
                              "\nPlease choose an opener or cancel, for file:\n"
                              "{1:}".format(mimetype, filepath))
                    openers = loader.get_all_openers()
                    self.gui_do(self.gui_choose_file_opener, errmsg, openers,
                                _open_file, mimetype, filepath)

                else:
                    errmsg = ("Multiple registered openers for: '{0:}'\n"
                              "\nPlease choose an opener or cancel, for file:\n"
                              "{1:}".format(mimetype, filepath))
                    self.gui_do(self.gui_choose_file_opener, errmsg, openers,
                                _open_file, mimetype, filepath)

        future = Future.Future()
        future.freeze(_check_open, warnmsg)

        with self.gui_dialog_lock:
            self.gui_dialog_list.append(future)
            if len(self.gui_dialog_list) == 1:
                self.nongui_do_future(future)

    def open_uris(self, uris, chname=None, bulk_add=False, download_cb=None):
        """Open a set of URIs.

        Parameters
        ----------
        uris : list of str
            The URIs of the files to load

        chname: str, optional (defaults to channel with focus)
            The name of the channel in which to load the items

        bulk_add : bool, optional (defaults to False)
            If True, then all the data items are loaded into the
            channel without disturbing the current item there.
            If False, then the first item loaded will be displayed
            and the rest of the items will be loaded as bulk.

        download_cb : callable, optional
            If given, called as ``download_cb(fraction)`` with a value in
            [0.0, 1.0] as each URI that needs downloading proceeds.

        """
        if len(uris) == 0:
            return

        if chname is None:
            channel = self.get_channel_info()
            if channel is None:
                # No active channel to load these into
                return
            chname = channel.name
        channel = self.get_channel_on_demand(chname)

        def show_dataobj_bulk(data_obj):
            self.gui_do(channel.add_image, data_obj, bulk_add=True)

        def load_file_bulk(filepath):
            self.nongui_do(self.open_file_cont, filepath, show_dataobj_bulk)

        def show_dataobj(data_obj):
            self.gui_do(channel.add_image, data_obj, bulk_add=False)

        def load_file(filepath):
            self.nongui_do(self.open_file_cont, filepath, show_dataobj)

        # determine whether first file is loaded as a bulk load
        if bulk_add:
            self.open_uri_cont(uris[0], load_file_bulk, download_cb=download_cb)
        else:
            self.open_uri_cont(uris[0], load_file, download_cb=download_cb)
        self.update_pending()

        for uri in uris[1:]:
            # rest of files are all loaded using bulk load
            self.open_uri_cont(uri, load_file_bulk, download_cb=download_cb)
            self.update_pending()

    def open_blobs(self, blobs, chname=None, bulk_add=False):
        """Open a set of data blobs.

        These are typically passed by drag and drop from a non-local
        location, such as pushed from a web browser.

        Parameters
        ----------
        blobs : list of dict
            The dicts of the blobs to load

        chname: str, optional (defaults to channel with focus)
            The name of the channel in which to load the items

        bulk_add : bool, optional (defaults to False)
            If True, then all the data items are loaded into the
            channel without disturbing the current item there.
            If False, then the first item loaded will be displayed
            and the rest of the items will be loaded as bulk.

        """
        if len(blobs) == 0:
            return

        uris = []
        for i, f_dct in enumerate(blobs):
            if f_dct.get("data"):
                name = f_dct['name']
                mimetype = f_dct['type']
                size = f_dct['size']
                buf = f_dct['data']
                buf_size = len(buf)
                if buf_size != size:
                    self.logger.warning(f"size of blob ({buf_size}) does not"
                                        f" match passed size ({size})")
                self.logger.info(f"to open: {name}")

                # TODO!
                import tempfile
                path = os.path.join(tempfile.gettempdir(), name)
                with open(path, 'wb') as out_f:
                    out_f.write(buf)

                uris.append(f"file:///{path}")

        self.open_uris(uris, chname=chname, bulk_add=bulk_add)

    def zoom_in(self):
        """Zoom the view in one zoom step.
        """
        viewer = self.getfocus_viewer()
        if hasattr(viewer, 'zoom_in'):
            viewer.zoom_in()
        return True

    def zoom_out(self):
        """Zoom the view out one zoom step.
        """
        viewer = self.getfocus_viewer()
        if hasattr(viewer, 'zoom_out'):
            viewer.zoom_out()
        return True

    def zoom_1_to_1(self):
        """Zoom the view to a 1 to 1 pixel ratio (100 %%).
        """
        viewer = self.getfocus_viewer()
        if hasattr(viewer, 'scale_to'):
            viewer.scale_to(1.0, 1.0)
        return True

    def zoom_fit(self):
        """Zoom the view to fit the image entirely in the window.
        """
        viewer = self.getfocus_viewer()
        if hasattr(viewer, 'zoom_fit'):
            viewer.zoom_fit()
        return True

    def auto_levels(self):
        """Perform an auto cut levels on the image.
        """
        viewer = self.getfocus_viewer()
        if hasattr(viewer, 'auto_levels'):
            viewer.auto_levels()

    def prev_img_ws(self, ws, loop=True):
        """Go to the previous image in the focused channel in the workspace.
        """
        channel = self.get_active_channel_ws(ws)
        if channel is None:
            return
        channel.prev_image()
        return True

    def next_img_ws(self, ws, loop=True):
        """Go to the next image in the focused channel in the workspace.
        """
        channel = self.get_active_channel_ws(ws)
        if channel is None:
            return
        channel.next_image()
        return True

    def prev_img(self, loop=True):
        """Go to the previous image in the channel.
        """
        channel = self.get_current_channel()
        if channel is None:
            self.show_error("Please create a channel.", raisetab=True)
            return
        channel.prev_image()
        return True

    def next_img(self, loop=True):
        """Go to the next image in the channel.
        """
        channel = self.get_current_channel()
        if channel is None:
            self.show_error("Please create a channel.", raisetab=True)
            return
        channel.next_image()
        return True

    def get_current_workspace(self):
        channel = self.get_channel_info()
        if channel is None:
            return None
        ws = self.ds.get_ws(channel.workspace)
        return ws

    def get_active_channel_ws(self, ws):
        children = list(ws.nb.get_children())
        if len(children) == 0:
            return None
        # Not exactly the most robust or straightforward way to find the
        # active channel in this workspace...
        idx = ws.nb.get_index()
        child = ws.nb.index_to_widget(idx)
        chname = child.extdata.tab_title
        if self.has_channel(chname):
            return self.get_channel(chname)
        return None

    def prev_channel_ws(self, ws):
        children = list(ws.nb.get_children())
        if len(children) == 0:
            self.show_error("No channels in this workspace.",
                            raisetab=True)
            return

        ws.to_previous()

        channel = self.get_active_channel_ws(ws)
        if (channel is not None) and self.has_channel(channel.name):
            self.change_channel(channel.name, raisew=True)

    def next_channel_ws(self, ws):
        children = list(ws.nb.get_children())
        if len(children) == 0:
            self.show_error("No channels in this workspace.",
                            raisetab=True)
            return

        ws.to_next()

        channel = self.get_active_channel_ws(ws)
        if (channel is not None) and self.has_channel(channel.name):
            self.change_channel(channel.name, raisew=True)

    def prev_channel(self):
        ws = self.get_current_workspace()
        if ws is None:
            self.show_error("Please select or create a workspace",
                            raisetab=True)
            return
        self.prev_channel_ws(ws)

    def next_channel(self):
        ws = self.get_current_workspace()
        if ws is None:
            self.show_error("Please select or create a workspace",
                            raisetab=True)
            return
        self.next_channel_ws(ws)

    def add_channel_auto_ws(self, ws):
        if ws.toolbar is not None:
            chname = ws.extdata.w_chname.get_text().strip()
        else:
            chname = ''
        if len(chname) == 0:
            # make up a channel name
            chpfx = self.settings.get('channel_prefix', "Image")
            chpfx = ws.extdata.get('chpfx', chpfx)
            chname = chpfx

        if self.has_channel(chname):
            chname = self.make_channel_name(chname)

        try:
            self.get_channel(chname)
            # <-- channel name already in use
            self.show_error(
                "Channel name '%s' cannot be used, sorry." % (chname),
                raisetab=True)
            return

        except KeyError:
            pass

        return self.add_channel(chname, workspace=ws.name)

    def add_channel_auto(self):
        ws = self.get_current_workspace()
        if ws is None:
            self.show_error("Please select or create a workspace",
                            raisetab=True)
            return

        return self.add_channel_auto_ws(ws)

    def remove_channel_auto(self):
        channel = self.get_channel_info()
        if channel is None:
            return
        self.delete_channel(channel.name)

    def configure_workspace(self, wstype):
        ws = self.get_current_workspace()
        ws.configure_wstype(wstype)

    def cycle_workspace_type(self):
        ws = self.get_current_workspace()
        ws.cycle_wstype()

    def add_workspace(self, wsname, wstype, inSpace=None, use_toolbar=True):
        # (the tabs of the workspaces of channels can be dragged)
        return super().add_workspace(wsname, wstype, inSpace=inSpace,
                                     use_toolbar=use_toolbar, movable=True,
                                     detachable=True)

    # CHANNEL MANAGEMENT

    def add_image(self, imname, image, chname=None, wsname=None, silent=False):
        if chname is None:
            channel = self.get_current_channel()
            if channel is None:
                raise ValueError("Need to provide a channel name to add "
                                 "the image")
            chname = channel.name

        if self.has_channel(chname):
            channel = self.get_channel(chname)
        else:
            channel = self.add_channel(chname, workspace=wsname)

        # add image to named channel
        channel.add_image(image, silent=silent)

    def advertise_image(self, chname, image):
        channel = self.get_channel(chname)
        info = channel.get_image_info(image.get('name'))

        self.make_gui_callback('add-image', chname, image, info)

    def update_image_info(self, image, info):
        for chname in self.get_channel_names():
            channel = self.get_channel(chname)
            channel.update_image_info(image, info)

    def bulk_add_image(self, imname, image, chname):
        channel = self.get_channel_on_demand(chname)
        channel.add_image(image, bulk_add=True)

    def get_image(self, chname, imname):
        channel = self.get_channel(chname)
        if channel is None:
            return None
        return channel.get_loaded_image(imname)

    def getfocus_viewer(self):
        channel = self.get_current_channel()
        if channel is None:
            return None
        return channel.viewer

    def get_viewer(self, chname):
        channel = self.get_channel(chname)
        if channel is None:
            return None
        return channel.viewer

    def switch_name(self, chname, imname, path=None,
                    image_future=None):
        try:
            # create channel if it doesn't exist already
            channel = self.get_channel_on_demand(chname)
            channel.switch_name(imname)

            self.change_channel(channel.name)
        except Exception as e:
            self.show_error("Couldn't switch to image '%s': %s" % (
                str(imname), str(e)), raisetab=True)

    def redo_plugins(self, dataobj, channel):
        if dataobj is not None:
            imname = dataobj.get('name', None)
            if (imname is not None) and (imname not in channel):
                # dataobj may have been removed--
                # skip updates to this channel's plugins
                return

        # New data in channel
        # update active global plugins
        opmon = self.gpmon
        for key in opmon.get_active():
            obj = opmon.get_plugin(key)
            try:
                if dataobj is None:
                    if hasattr(obj, 'blank'):
                        self.gui_do(obj.blank, channel)
                else:
                    if obj.handleable(dataobj):
                        if hasattr(obj, 'redo'):
                            self.gui_do(obj.redo, channel, dataobj)

            except Exception as e:
                self.logger.error(
                    "Failed to continue operation: %s" % (str(e)))
                # TODO: log traceback?

        # update active local plugins
        opmon = channel.opmon
        for key in opmon.get_active():
            obj = opmon.get_plugin(key)
            try:
                if dataobj is None:
                    if hasattr(obj, 'blank'):
                        self.gui_do(obj.blank)
                else:
                    if obj.handleable(dataobj):
                        if hasattr(obj, 'redo'):
                            self.gui_do(obj.redo)

            except Exception as e:
                self.logger.error(
                    "Failed to continue operation: %s" % (str(e)))
                # TODO: log traceback?

    def close_plugins(self, channel):
        """Close all plugins associated with the channel."""
        opmon = channel.opmon
        for key in opmon.get_active():
            obj = opmon.get_plugin(key)
            try:
                self.gui_call(obj.close)

            except Exception as e:
                self.logger.error(
                    "Failed to continue operation: %s" % (str(e)))
                # TODO: log traceback?

    def channel_image_updated(self, channel, image):

        with self.lock:
            self.logger.debug("Update image start")
            start_time = time.time()

            # add cb so that if image is modified internally
            #  our plugins get updated
            if image is not None:
                image.add_callback('modified', self.redo_plugins, channel)

            self.logger.debug("executing redo() in plugins...")
            self.redo_plugins(image, channel)

            split_time1 = time.time()
            self.logger.info("Channel image update: %.4f sec" % (
                split_time1 - start_time))

    def change_channel(self, chname, image=None, raisew=True):
        self.logger.debug("change channel: %s" % (chname))
        name = chname.lower()
        if self.cur_channel is None:
            oldchname = None
        else:
            oldchname = self.cur_channel.name.lower()

        channel = self.get_channel(name)

        if name != oldchname:
            with self.lock:
                self.cur_channel = channel

        if name != oldchname:
            # raise tab
            if raisew:
                #self.ds.raise_tab(channel.workspace)
                self.ds.raise_tab(name)

            if oldchname is not None:
                try:
                    self.ds.highlight_tab(oldchname, False)
                except Exception:
                    # old channel may not exist!
                    pass
            self.ds.highlight_tab(name, True)

            ## # Update title bar
            title = channel.name
            ## if image is not None:
            ##     name = image.get('name', 'Noname')
            ##     title += ": %s" % (name)
            self.set_titlebar(title)

        if image is not None:
            try:
                channel.switch_image(image)

            except Exception as e:
                self.show_error("Error viewing data object: {}".format(e),
                                raisetab=True)

        self.make_gui_callback('channel-change', channel)
        channel.opmon.channel_change()

        self.update_pending()
        return True

    def has_channel(self, chname):
        with self.lock:
            return chname in self.channel

    def get_channel(self, chname):
        with self.lock:
            if chname is None:
                return self.cur_channel
            return self.channel[chname]

    def get_channel_info(self, chname=None):
        # TO BE DEPRECATED--please use get_channel() or get_current_channel()
        return self.get_channel(chname)

    def get_current_channel(self):
        with self.lock:
            return self.cur_channel

    def get_channel_on_demand(self, chname):
        if self.has_channel(chname):
            return self.get_channel(chname)

        return self.gui_call(self.add_channel, chname)

    def get_channel_name(self, viewer):
        with self.lock:
            items = self.channel.items()
        for name, channel in items:
            if viewer in channel.viewers:
                return channel.name
        return None

    def make_channel_name(self, pfx):
        i = 0
        while i < 10000:
            chname = pfx + str(i)
            if not self.has_channel(chname):
                return chname
            i += 1
        return pfx + str(time.time())

    def add_channel(self, chname, workspace=None,
                    num_images=None, settings=None,
                    settings_template=None,
                    settings_share=None, share_keylist=None):
        """Create a new channel.

        Parameters
        ----------
        chname : str
            The name of the channel to create.

        workspace : str or None
            The name of the workspace in which to create the channel

        num_images : int or None
            The cache size for the number of images to keep in memory

        settings : `~ginga.misc.Settings.SettingGroup` or `None`
            Viewer preferences. If not given, one will be created.

        settings_template : `~ginga.misc.Settings.SettingGroup` or `None`
            Viewer preferences template

        settings_share : `~ginga.misc.Settings.SettingGroup` or `None`
            Viewer preferences instance to share with newly created settings

        share_keylist : list of str
            List of names of settings that should be shared

        Returns
        -------
        channel : `~ginga.misc.Bunch.Bunch`
            The channel info bunch.

        """
        with self.lock:
            if self.has_channel(chname):
                return self.get_channel(chname)

            if chname in self.ds.get_tabnames(None):
                raise ValueError("Tab name already in use: '%s'" % (chname))

            name = chname
            if settings is None:
                settings = self.prefs.create_category('channel_' + name)
                try:
                    settings.load(onError='raise')

                except Exception as e:
                    self.logger.info("no saved preferences found for channel "
                                     "'%s', using default: %s" % (name, str(e)))

                    # copy template settings to new channel
                    if settings_template is not None:
                        osettings = settings_template
                        osettings.copy_settings(settings)
                    else:
                        try:
                            # use channel_Image as a template if one was not
                            # provided
                            osettings = self.prefs.get_settings('channel_Image')
                            self.logger.debug("Copying settings from 'Image' to "
                                              "'%s'" % (name))
                            osettings.copy_settings(settings)
                        except KeyError:
                            pass

            if (share_keylist is not None) and (settings_share is not None):
                # caller wants us to share settings with another viewer
                settings_share.share_settings(settings, keylist=share_keylist)

            # Make sure these preferences are at least defined (the
            # settings of the channel itself are in its "channel" section)
            ch_settings = settings.get_section('channel')
            if num_images is None:
                num_images = ch_settings.get('numImages',
                                             self.settings.get('numImages', 1))
            memory_limit = ch_settings.get(
                'memoryLimitMB', self.settings.get('memoryLimitMB', 0))
            ch_settings.set_defaults(switchnew=True, numImages=num_images,
                                     memoryLimitMB=memory_limit,
                                     raisenew=True, genthumb=True,
                                     focus_indicator=False,
                                     sort_order='loadtime')
            img_settings = settings.get_section(
                Viewers.CanvasView.settings_section)
            img_settings.set_defaults(
                renderer=self.settings.get('renderer', None))

            self.logger.debug("Adding channel '%s'" % (chname))
            channel = Channel(chname, self, datasrc=None,
                              settings=settings)

            if workspace is not None:
                if not self.ds.has_ws(workspace):
                    self.add_workspace(workspace, 'tabs')

            bnch = self.add_viewer(chname, settings,
                                   workspace=workspace)
            # for debugging
            bnch.image_viewer.set_name('ch:%s %s' % (chname,
                                                     bnch.image_viewer.vname))

            opmon = self.get_plugin_manager(self.logger, self,
                                            self.ds, self.mm)

            channel.widget = bnch.widget
            channel.container = bnch.container
            channel.workspace = bnch.workspace
            channel.connect_viewer(bnch.image_viewer)
            channel.viewer = bnch.image_viewer
            # older name, should eventually be deprecated
            channel.fitsimage = bnch.image_viewer
            channel.opmon = opmon

            name = chname.lower()
            self.channel[name] = channel

            # Update the channels control
            self.channel_names.append(chname)
            self.channel_names.sort()

            if len(self.channel_names) == 1:
                self.cur_channel = channel
                # NOTE: a later change_channel() to this channel sees no
                # change of channel, so set the title here
                self.set_titlebar(channel.name)

            # Prepare local plugins for this channel
            local_specs = list(filter(lambda spec: spec.get('ptype', 'global') == 'local',
                                      self.get_plugins()))

            for spec in local_specs:
                opname = spec.setdefault('name', spec.get('klass', spec.get('module')))
                opmon.load_plugin(opname, spec, chinfo=channel)

            self.make_gui_callback('viewer-create', channel, bnch.image_viewer)
            self.make_gui_callback('add-channel', channel)

            for spec in local_specs:
                if spec.get('start', False):
                    opmon.start_plugin_future(chname, spec.name, None)

            return channel

    def delete_channel(self, chname):
        """Delete a given channel from viewer."""
        name = chname.lower()

        if len(self.channel_names) < 1:
            self.logger.error('Delete channel={0} failed. '
                              'No channels left.'.format(chname))
            return

        with self.lock:
            channel = self.channel[name]

            # Close local plugins open on this channel
            self.close_plugins(channel)

            try:
                idx = self.channel_names.index(chname)
            except ValueError:
                idx = 0

            # Update the channels control
            self.channel_names.remove(channel.name)
            self.channel_names.sort()

            self.ds.remove_tab(chname)
            del self.channel[name]
            self.prefs.remove_settings('channel_' + chname)

            # pick new channel
            num_channels = len(self.channel_names)
            if num_channels > 0:
                if idx >= num_channels:
                    idx = num_channels - 1
                self.change_channel(self.channel_names[idx])
            else:
                self.cur_channel = None
                self.set_titlebar(None)

        self.make_gui_callback('delete-channel', channel)

    def rename_channel(self, chname, new_chname):
        """Rename a channel.

        The channel keeps its viewer, data, settings and open plugins; its
        tab, and those of its local plugins, take the new name, as do its
        saved preferences (``channel_<name>.cfg``).  The ``rename-channel``
        callback is made, with the channel and its old name, so that
        plugins that keep track of channels by name can update.

        Parameters
        ----------
        chname : str
            The name of the channel.

        new_chname : str
            The new name of the channel.  It may differ from the old one
            only in case.

        Returns
        -------
        channel : `~ginga.rv.Channel.Channel`
            The channel.

        Raises
        ------
        ValueError
            If the new name is empty or in use by another channel or tab.

        """
        new_chname = new_chname.strip()
        if len(new_chname) == 0:
            raise ValueError("A channel name can't be empty")

        with self.lock:
            channel = self.channel[chname]
            old_chname = channel.name
            if new_chname == old_chname:
                return channel

            if new_chname.lower() != old_chname.lower():
                # (a change only in case is the same name)
                if self.has_channel(new_chname):
                    raise ValueError("Channel name already in use: '%s'" % (
                        new_chname))
                if new_chname in self.ds.get_tabnames(None):
                    raise ValueError("Tab name already in use: '%s'" % (
                        new_chname))

            self.logger.debug("renaming channel '%s' to '%s'" % (
                old_chname, new_chname))
            del self.channel[old_chname]
            self.channel[new_chname] = channel
            self.channel_names.remove(old_chname)
            self.channel_names.append(new_chname)
            self.channel_names.sort()
            channel.name = new_chname

            # the tab of the channel
            self.ds.rename_tab(old_chname, new_chname)
            for viewer in channel.viewers:
                # (for debugging)
                viewer.set_name('ch:%s %s' % (new_chname, viewer.vname))

            # the preferences of the channel, if they are its own (and
            # their file, if they have been saved)
            category = 'channel_' + old_chname
            try:
                settings = self.prefs.get_settings(category)
            except KeyError:
                settings = None
            if settings is channel.settings:
                try:
                    self.prefs.rename_category(category,
                                               'channel_' + new_chname)
                except OSError as e:
                    self.logger.error(
                        "error renaming the preferences of channel '%s': "
                        "%s" % (old_chname, e))

            # the tabs of its local plugins
            channel.opmon.rename_channel(channel, old_chname)

            if channel is self.cur_channel:
                self.set_titlebar(new_chname)

        self.make_gui_callback('rename-channel', channel, old_chname)
        return channel

    def get_channel_names(self):
        with self.lock:
            return self.channel_names

    def scale2text(self, scalefactor):
        if scalefactor >= 1.0:
            text = '%.2fx' % (scalefactor)
        else:
            text = '1/%.2fx' % (1.0 / scalefactor)
        return text

    def banner(self):
        # load banner image
        banner_file = os.path.join(self.iconpath, 'ginga-splash.png')
        wd, ht = 968, 968
        img_native = GwHelp.get_image(banner_file, size=(wd, ht))

        # create dialog for banner
        title = f"Ginga v{__version__}"
        top = Widgets.Dialog(title=title, parent=self.w.root,
                             buttons=[["Close", 0]], autoclose=True,
                             modal=True)

        def _close_banner(*args):
            self.ds.remove_dialog(top)

        top.add_callback('activated', _close_banner)
        vbox = top.get_content_area()
        img_w = Widgets.Image(native_image=img_native)
        vbox.add_widget(img_w, stretch=1)

        self.ds.show_dialog(top)

    def remove_image_by_name(self, chname, imname, impath=None):
        channel = self.get_channel(chname)
        viewer = channel.viewer
        self.logger.info("removing image %s" % (imname))
        # If this is the current image in the viewer, clear the viewer
        image = viewer.get_dataobj()
        if image is not None:
            curname = image.get('name', 'NONAME')
            if curname == imname:
                viewer.clear()

        channel.remove_image(imname)

    def move_image_by_name(self, from_chname, imname, to_chname, impath=None):

        channel_from = self.get_channel(from_chname)
        channel_to = self.get_channel(to_chname)
        channel_from.move_image_to(imname, channel_to)

    def remove_current_image(self):
        channel = self.get_current_channel()
        viewer = channel.viewer
        image = viewer.get_dataobj()
        if image is None:
            return
        imname = image.get('name', 'NONAME')
        impath = image.get('path', None)
        self.remove_image_by_name(channel.name, imname, impath=impath)

    def follow_focus(self, tf):
        self.settings['channel_follows_focus'] = tf

    def play_soundfile(self, filepath, format=None, priority=20):
        self.logger.debug("Subclass could override this to play sound file "
                          "'%s'" % (filepath))

    def get_color_maps(self):
        """Get the list of named color maps.

        Returns
        -------
        names : list
            A list of all named colormaps installed.

        """
        return cmap.get_names()

    def get_intensity_maps(self):
        """Get the list of named intensity maps.

        Returns
        -------
        names : list
            A list of all named intensity maps installed.

        """
        return imap.get_names()

    def build_toplevel(self, ignore_saved_layout=False):

        self.font = self.get_font('fixed', 12)
        self.font11 = self.get_font('fixed', 11)
        self.font14 = self.get_font('fixed', 14)
        self.font18 = self.get_font('fixed', 18)
        self.w.fscreen = None

        super().build_toplevel(ignore_saved_layout=ignore_saved_layout)

        self.add_dialogs()

    def _name_mangle(self, name, pfx=''):
        newname = []
        for c in name.lower():
            if not (c.isalpha() or c.isdigit() or (c == '_')):
                newname.append('_')
            else:
                newname.append(c)
        return pfx + ''.join(newname)

    def add_dialogs(self):
        if self.is_web_backend():
            self.filesel = Widgets.BrowserFileDialog(title=_tr("Load File"))
            self.filesel.add_callback('activated', self.load_blobs_cb)

        elif hasattr(Widgets, 'FileDialog'):
            self.filesel = Widgets.FileDialog(title=_tr("Load File"),
                                              parent=self.w.root)
            self.filesel.add_callback('activated', self.load_file_cb)

    def fullscreen(self):
        self._fullscreen_off()
        self.w.root.fullscreen()

    def normalsize(self):
        self._fullscreen_off()
        self.w.root.unfullscreen()

    def maximize(self):
        self._fullscreen_off()

        if self.w.root.is_maximized():
            self.w.root.unmaximize()
        else:
            self.w.root.maximize()

    def toggle_fullscreen(self):
        self._fullscreen_off()

        if not self.w.root.is_fullscreen():
            self.w.root.fullscreen()
        else:
            self.w.root.unfullscreen()

    def build_fullscreen(self):
        if self.w.fscreen is None:
            self.build_fullscreen_viewer()
        else:
            # viewer has been built already. If visible, toggle it
            if self.w.fscreen.is_visible():
                self._fullscreen_off()
                return

        self.w.fscreen.show()
        self.w.fscreen.fullscreen()
        self.w.fscreen.raise_()

        # Get image from current focused channel
        channel = self.get_current_channel()
        viewer = channel.fitsimage

        # Get canvas from current focused channel
        canvas = viewer.get_canvas()
        if canvas is None:
            return
        fi = self.fs_viewer

        with fi.suppress_redraw:
            if canvas is not fi.get_canvas():
                fi.set_canvas(canvas)
            # Copy attributes of the channel viewer to the full screen one
            # NOTE: hack to get around issue of if autocuts is put in with
            #  all the rest, then actual cuts values don't get applied
            copy_attrs = ['autocuts']
            viewer.copy_attributes(fi, copy_attrs)
            copy_attrs = ['limits', 'transforms',
                          'rotation', 'cutlevels', 'rgbmap', 'icc',
                          'interpolation', 'pan', 'zoom',
                          ]
            viewer.copy_attributes(fi, copy_attrs)

    def _fullscreen_off(self):
        if self.w.fscreen is not None:
            self.w.fscreen.hide()

    def build_fullscreen_viewer(self):
        """Builds a full screen single channel borderless viewer.
        """
        root = Widgets.TopLevel()
        vbox = Widgets.VBox()
        vbox.set_border_width(0)
        vbox.set_spacing(0)
        root.set_widget(vbox)

        settings = self.prefs.create_category('fullscreen')
        settings.set(autocuts='off', autozoom='off', autocenter='off',
                     sanity_check_scale=False)
        fi = self.build_viewpane(settings)
        self.fs_viewer = fi

        iw = Viewers.GingaViewerWidget(viewer=fi)
        vbox.add_widget(iw, stretch=1)

        self.w.fscreen = root
        root.hide()

    def make_viewer(self, vinfo, channel):
        """Make a viewer whose salient info is in `vinfo` and add it to
        `channel`.
        """
        stk_w = channel.widget

        # the viewer has a section of the channel's settings of its own
        section = getattr(vinfo.vclass, 'settings_section', None)
        settings = channel.settings
        if section is not None:
            settings = settings.get_section(section)
        viewer = vinfo.vclass(logger=self.logger, settings=settings)
        if getattr(viewer, 'needs_scrolledview', False):
            si = Viewers.ScrolledView(viewer)
            scr_val = 'on'
            si.scroll_bars(horizontal=scr_val, vertical=scr_val)
            #scr_set.add_callback('set', self._toggle_scrollbars, si)
            iw = Widgets.wrap(si)
            stk_w.add_widget(iw, title=vinfo.name)
        else:
            stk_w.add_widget(viewer.get_widget(), title=vinfo.name)

        # for debugging
        viewer.set_name('ch:%s %s' % (channel.name, viewer.vname))

        # let the GUI respond to this widget addition
        self.update_pending()

        # let the channel object do any necessary initialization
        channel.connect_viewer(viewer)

        # finally, let the viewer do any viewer-side initialization
        viewer.initialize_channel(self, channel)

        self.make_callback('viewer-create', channel, viewer)

    ####################################################
    # THESE METHODS ARE CALLED FROM OTHER MODULES & OBJECTS
    ####################################################

    def build_viewpane(self, settings, rgbmap=None, size=(1, 1)):
        # instantiate bindings loaded with users preferences
        bclass = Viewers.CanvasView.bindingsClass
        bindprefs = self.prefs.create_category('bindings')
        bd = bclass(self.logger, settings=bindprefs)

        wtype = 'widget'
        if self.settings.get('use_opengl', False):
            wtype = 'opengl'

        fi = Viewers.CanvasView(logger=self.logger,
                                rgbmap=rgbmap,
                                settings=settings,
                                render=wtype,
                                bindings=bd)
        fi.set_desired_size(size[0], size[1])

        # check general settings for default value of enter_focus
        enter_focus = settings.get('enter_focus', None)
        if enter_focus is None:
            enter_focus = self.settings.get('enter_focus', False)
        fi.set_enter_focus(enter_focus)
        # check general settings for default value of focus indicator
        focus_ind = settings.get('show_focus_indicator', None)
        if focus_ind is None:
            focus_ind = self.settings.get('show_focus_indicator', False)
        fi.show_focus_indicator(focus_ind)
        fi.show_mode_indicator(True, corner='lr')
        fi.use_image_profile = True

        fi.add_callback('cursor-down', self.force_focus_cb)
        fi.add_callback('drag-drop', self.dragdrop)
        fi.ui_set_active(True, viewer=fi)

        bd = fi.get_bindings()
        bd.enable_all(True)

        fi.set_bg(0.2, 0.2, 0.2)
        return fi

    def add_viewer(self, name, settings, workspace=None):
        # the image viewer has a section of the channel's settings
        settings = settings.get_section(Viewers.CanvasView.settings_section)

        vbox = Widgets.VBox()
        vbox.set_border_width(1)
        vbox.set_spacing(0)

        if not workspace:
            workspace = self.main_wsname
        w = self.ds.get_nb(workspace)

        size = (700, 700)
        if isinstance(w, Widgets.MDIWidget) and w.true_mdi:
            size = (300, 300)

        # build image viewer & widget
        fi = self.build_viewpane(settings, size=size)

        # add scrollbar support
        scr_val = settings.setdefault('scrollbars', None)
        scr_set = settings.get_setting('scrollbars')
        if scr_val is None:
            # general settings as backup value if not overridden in channel
            scr_val = self.settings.get('scrollbars', 'off')
        si = Viewers.ScrolledView(fi)
        si.scroll_bars(horizontal=scr_val, vertical=scr_val)
        scr_set.add_callback('set', self._toggle_scrollbars, si)
        iw = Widgets.wrap(si)

        stk_w = Widgets.StackWidget()
        stk_w.add_widget(iw, title='image')

        fi.add_callback('focus', self.focus_cb, name)
        vbox.add_widget(stk_w, stretch=1)
        fi.set_name(name)

        # Add the viewer to the specified workspace
        self.ds.add_tab(workspace, vbox, 1, name)

        self.update_pending()

        bnch = Bunch.Bunch(image_viewer=fi,
                           widget=stk_w, container=vbox,
                           workspace=workspace)
        return bnch

    def _toggle_scrollbars(self, setting, value, widget):
        widget.scroll_bars(horizontal=value, vertical=value)

    def gui_add_channel(self, chname=None):
        chpfx = self.settings.get('channel_prefix', "Image")
        ws = self.get_current_workspace()
        if ws is not None:
            chpfx = ws.extdata.get('chpfx', chpfx)

        if not chname:
            chname = self.make_channel_name(chpfx)

        captions = (('New channel name:', 'label', 'channel_name', 'entry'),
                    ('In workspace:', 'label', 'workspace', 'combobox'),
                    )

        w, b = Widgets.build_info(captions, orientation='vertical')

        # populate values
        b.channel_name.set_text(chname)
        names = self.ds.get_wsnames()
        try:
            idx = names.index(self._lastwsname)
        except Exception:
            idx = 0
        for name in names:
            b.workspace.append_text(name)
        b.workspace.set_index(idx)

        # build dialog
        dialog = Widgets.Dialog(title=_tr("Add Channel"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.add_channel_cb(w, rsp, b, names))  # noqa
        box = dialog.get_content_area()
        box.add_widget(w, stretch=0)

        self.ds.show_dialog(dialog)

    def gui_add_channels(self):
        chpfx = self.settings.get('channel_prefix', "Image")
        ws = self.get_current_workspace()
        if ws is not None:
            chpfx = ws.extdata.get('chpfx', chpfx)

        captions = (('Prefix:', 'label', 'Prefix', 'entry'),
                    ('Number:', 'label', 'Number', 'spinbutton'),
                    ('In workspace:', 'label', 'workspace', 'combobox'),
                    )

        w, b = Widgets.build_info(captions)
        b.prefix.set_text(chpfx)
        b.number.set_limits(1, 12, incr_value=1)
        b.number.set_value(1)

        names = self.ds.get_wsnames()
        try:
            idx = names.index(self.main_wsname)
        except Exception:
            idx = 0
        for name in names:
            b.workspace.append_text(name)
        b.workspace.set_index(idx)
        dialog = Widgets.Dialog(title=_tr("Add Channels"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.add_channels_cb(w, rsp, b, names))  # noqa
        box = dialog.get_content_area()
        box.add_widget(w, stretch=0)

        self.ds.show_dialog(dialog)

    def gui_delete_channel(self, chname=None):
        if chname is None:
            channel = self.get_channel(chname)
            if (len(self.get_channel_names()) == 0) or (channel is None):
                self.show_error("There are no more channels to delete.",
                                raisetab=True)
                return

            chname = channel.name

        lbl = Widgets.Label(_tr("Really delete channel '%s' ?") % (chname))
        dialog = Widgets.Dialog(title=_tr("Delete Channel"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.delete_channel_cb(w, rsp, chname))  # noqa

        box = dialog.get_content_area()
        hbox = Widgets.HBox()
        hbox.set_border_width(4)
        hbox.add_widget(Widgets.Label(""), stretch=1)
        img = Widgets.Image()
        iconfile = os.path.join(icon_dir, "question.svg")
        img.load_file(iconfile)
        hbox.add_widget(img, stretch=0)
        hbox.add_widget(Widgets.Label(""), stretch=1)
        box.add_widget(hbox, stretch=1)
        box.add_widget(lbl, stretch=0)

        self.ds.show_dialog(dialog)

    def gui_rename_channel(self, chname=None):
        """Ask for a new name for channel `chname` (by default the current
        channel) and rename it."""
        channel = self.get_channel(chname)
        if channel is None:
            self.show_error("There is no channel to rename.", raisetab=True)
            return
        chname = channel.name

        captions = (('Channel:', 'label', 'Channel', 'llabel'),
                    ('New channel name:', 'label', 'channel_name', 'entry'),
                    )
        w, b = Widgets.build_info(captions, orientation='vertical')
        b.channel.set_text(chname)
        b.channel_name.set_text(chname)

        dialog = Widgets.Dialog(title=_tr("Rename Channel"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.rename_channel_cb(w, rsp, b, chname))  # noqa
        box = dialog.get_content_area()
        box.add_widget(w, stretch=0)

        self.ds.show_dialog(dialog)

    def gui_delete_window(self, tabname):
        lbl = Widgets.Label(_tr("Really delete window '%s' ?") % (tabname))
        dialog = Widgets.Dialog(title=_tr("Delete Window"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.delete_tab_cb(w, rsp, tabname))

        box = dialog.get_content_area()
        hbox = Widgets.HBox()
        hbox.set_border_width(4)
        hbox.add_widget(Widgets.Label(""), stretch=1)
        img = Widgets.Image()
        iconfile = os.path.join(icon_dir, "question.svg")
        img.load_file(iconfile)
        hbox.add_widget(img, stretch=0)
        hbox.add_widget(Widgets.Label(""), stretch=1)
        box.add_widget(hbox, stretch=1)
        box.add_widget(lbl, stretch=0)

        self.ds.show_dialog(dialog)

    def gui_delete_channel_ws(self, ws):
        num_children = ws.num_pages()
        if num_children == 0:
            self.show_error("No channels in this workspace to delete.",
                            raisetab=True)
            return
        idx = ws.nb.get_index()
        child = ws.nb.index_to_widget(idx)
        chname = child.extdata.tab_title

        if self.has_channel(chname):
            self.gui_delete_channel(chname)
        else:
            self.gui_delete_window(chname)

    def gui_add_ws(self):
        chpfx = self.settings.get('channel_prefix', "Image")
        ws = self.get_current_workspace()
        if ws is not None:
            chpfx = ws.extdata.get('chpfx', chpfx)

        captions = (('Workspace name:', 'label', 'Workspace name', 'entry'),
                    ('Workspace type:', 'label', 'Workspace type', 'combobox'),
                    ('In workspace:', 'label', 'workspace', 'combobox'),
                    ('Channel prefix:', 'label', 'Channel prefix', 'entry'),
                    ('Number of channels:', 'label', 'num_channels',
                     'spinbutton'),
                    ('Share settings:', 'label', 'Share settings', 'entry'),
                    )
        w, b = Widgets.build_info(captions)

        self.wscount += 1
        wsname = "ws%d" % (self.wscount)
        b.workspace_name.set_text(wsname)
        #b.share_settings.set_length(60)

        cbox = b.workspace_type
        # NOTE: display labels are translated, but the canonical values are
        # recovered by index in add_ws_cb() (see wstype_values)
        for label in wstype_labels:
            cbox.append_text(_tr(label))
        cbox.set_index(0)

        cbox = b.workspace
        names = self.ds.get_wsnames()
        names.insert(0, 'top level')
        try:
            idx = names.index(self.main_wsname)
        except Exception:
            idx = 0
        for name in names:
            cbox.append_text(name)
        cbox.set_index(idx)

        b.channel_prefix.set_text(chpfx)
        spnbtn = b.num_channels
        spnbtn.set_limits(0, 36, incr_value=1)
        spnbtn.set_value(0)

        dialog = Widgets.Dialog(title=_tr("Add Workspace"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.add_ws_cb(w, rsp, b, names))
        box = dialog.get_content_area()
        box.add_widget(w, stretch=1)
        self.ds.show_dialog(dialog)

    def gui_load_file(self, initialdir=None):
        #self.start_operation('FBrowser')
        if initialdir is not None:
            self.filesel.set_directory(initialdir)
        self.filesel.popup()

    def gui_choose_file_opener(self, msg, openers, open_cb, mimetype,
                               filepath):

        wgts = Bunch.Bunch()
        wgts.table = Widgets.TreeView(auto_expand=True,
                                      use_alt_row_color=True)
        columns = [(_tr('Name'), 'name'),
                   (_tr('Note'), 'note'),
                   ]
        wgts.table.setup_table(columns, 1, 'name')

        tree_dict = OrderedDict()
        openers = list(openers)
        for bnch in openers:
            tree_dict[bnch.name] = bnch

        wgts.table.set_tree(tree_dict)
        # highlight first choice
        if len(openers) > 0:
            path = [openers[0].name]
            wgts.table.select_path(path)

        dialog = Widgets.Dialog(title=_tr("Choose File Opener"),
                                flags=0,
                                modal=False,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.choose_opener_cb(w, rsp, wgts,
                                                                 openers,
                                                                 open_cb,
                                                                 mimetype))

        box = dialog.get_content_area()
        box.set_border_width(4)
        box.add_widget(Widgets.Label(msg), stretch=0)
        box.add_widget(wgts.table, stretch=1)

        if mimetype is not None:
            hbox = Widgets.HBox()
            wgts.choice = Widgets.CheckBox(_tr("Remember choice for session"))
            hbox.add_widget(wgts.choice)
            box.add_widget(hbox, stretch=0)
        else:
            wgts.choice = None

        self.ds.show_dialog(dialog)

    def gui_choose_viewer(self, msg, viewers, open_cb, dataobj):

        wgts = Bunch.Bunch()
        wgts.table = Widgets.TreeView(auto_expand=True,
                                      use_alt_row_color=True)
        columns = [(_tr('Name'), 'name'),
                   #('Note', 'note'),
                   ]
        wgts.table.setup_table(columns, 1, 'name')

        tree_dict = OrderedDict()
        openers = list(viewers)
        for bnch in viewers:
            tree_dict[bnch.name] = bnch

        # set up widget to show viewer description when they click on it
        wgts.descr = Widgets.TextArea(wrap=True, editable=False)

        def _select_viewer_cb(w, dct):
            vclass = list(dct.values())[0].vclass
            text = inspect.getdoc(vclass)
            if text is None:
                text = "(No description available)"
            wgts.descr.set_text(text)

        wgts.table.add_callback('selected', _select_viewer_cb)
        wgts.table.set_tree(tree_dict)
        # highlight first choice
        path = [openers[0].name]
        text = inspect.getdoc(openers[0].vclass)
        wgts.descr.set_text(text)
        wgts.table.select_path(path)

        dialog = Widgets.Dialog(title=_tr("Choose viewer"),
                                flags=0,
                                modal=False,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.choose_viewer_cb(w, rsp, wgts,
                                                                 viewers,
                                                                 open_cb,
                                                                 dataobj))

        box = dialog.get_content_area()
        box.set_border_width(4)
        box.add_widget(Widgets.Label(msg), stretch=0)
        box.add_widget(wgts.table, stretch=0)
        box.add_widget(wgts.descr, stretch=1)

        hbox = Widgets.HBox()
        wgts.choice = Widgets.CheckBox(_tr("Remember choice for session"))
        hbox.add_widget(wgts.choice)
        box.add_widget(hbox, stretch=0)

        self.ds.show_dialog(dialog)
        dialog.resize(600, 600)

    def collapse_pane(self, side):
        """
        Toggle collapsing the left or right panes.
        """
        # TODO: this is too tied to one configuration, need to figure
        # out how to generalize this
        hsplit = self.w['hpnl']
        sizes = hsplit.get_sizes()
        lsize, msize, rsize = sizes
        if self._lsize is None:
            self._lsize, self._rsize = lsize, rsize
        self.logger.debug("left=%d mid=%d right=%d" % (
            lsize, msize, rsize))
        if side == 'right':
            if rsize < 10:
                # restore pane
                rsize = self._rsize
                msize -= rsize
            else:
                # minimize pane
                self._rsize = rsize
                msize += rsize
                rsize = 0
        elif side == 'left':
            if lsize < 10:
                # restore pane
                lsize = self._lsize
                msize -= lsize
            else:
                # minimize pane
                self._lsize = lsize
                msize += lsize
                lsize = 0
        hsplit.set_sizes([lsize, msize, rsize])

    def stop(self):
        # stop local plugins in every channel
        for chname in self.get_channel_names():
            channel = self.get_channel(chname)
            opmon = channel.opmon
            opmon.stop_all_plugins()

        self.timer_factory.quit()

        super().stop()

    ####################################################
    # CALLBACKS
    ####################################################

    def add_channel_cb(self, w, rsp, b, names):
        chname = str(b.channel_name.get_text())
        idx = b.workspace.get_index()
        if idx < 0:
            idx = 0
        wsname = names[idx]
        self.ds.remove_dialog(w)
        # save name for next add
        self._lastwsname = wsname
        if rsp != 1:
            return

        if self.has_channel(chname):
            self.show_error("Channel name already in use: '%s'" % (chname))
            return True

        self.error_wrap(self.add_channel, chname, workspace=wsname)
        return True

    def add_channels_cb(self, w, rsp, b, names):
        chpfx = b.prefix.get_text()
        idx = b.workspace.get_index()
        wsname = names[idx]
        num = int(b.number.get_value())
        self.ds.remove_dialog(w)
        if (rsp != 1) or (num <= 0):
            return

        for i in range(num):
            chname = self.make_channel_name(chpfx)
            self.error_wrap(self.add_channel, chname, workspace=wsname)
        return True

    def delete_channel_cb(self, w, rsp, chname):
        try:
            self.ds.remove_dialog(w)
            if rsp != 1:
                return
            self.delete_channel(chname)
        except Exception as e:
            self.logger.error(f"error deleting channel: {e}", exc_info=True)
        return True

    def rename_channel_cb(self, w, rsp, b, chname):
        new_chname = b.channel_name.get_text().strip()
        self.ds.remove_dialog(w)
        if rsp != 1:
            return True
        try:
            self.rename_channel(chname, new_chname)
        except (ValueError, KeyError) as e:
            self.show_error(str(e))
        return True

    def delete_tab_cb(self, w, rsp, tabname):
        self.ds.remove_dialog(w)
        if rsp != 1:
            return
        self.ds.remove_tab(tabname)
        return True

    def choose_opener_cb(self, w, rsp, wgts, openers, open_cb, mimetype):
        sel_dct = wgts.table.get_selected()
        if rsp != 1:
            # cancel
            self.ds.remove_dialog(w)
            self.next_dialog()
            return

        bnchs = list(sel_dct.values())
        if len(bnchs) != 1:
            # user didn't select an opener
            self.show_error("Need to select one opener!", raisetab=True)
            return

        bnch = bnchs[0]
        self.ds.remove_dialog(w)

        if (wgts.choice is not None and wgts.choice.get_state() and
            mimetype is not None):
            # user wants us to remember their choice
            # loader is not registered for this mimetype, so go ahead
            # and do it
            loader.add_opener(bnch.opener, [mimetype],
                              priority=-99, note=bnch.note)

        self.nongui_do(open_cb, bnch.opener)
        self.next_dialog()
        return True

    def choose_viewer_cb(self, w, rsp, wgts, viewers, open_cb, dataobj):
        sel_dct = wgts.table.get_selected()
        if rsp != 1:
            # cancel
            self.ds.remove_dialog(w)
            return

        bnchs = list(sel_dct.values())
        if len(bnchs) != 1:
            # user didn't select a viewer
            self.show_error("Need to select one viewer!", raisetab=True)
            return

        bnch = bnchs[0]
        self.ds.remove_dialog(w)

        if wgts.choice.get_state():
            # user wants us to remember their choice
            bnch.priority = -99

        open_cb(bnch, dataobj)
        return True

    def init_workspace(self, ws):

        # add close handlers
        ws.add_callback('ws-close', self.workspace_closed_cb)
        if ws.has_callback('page-close'):
            ws.add_callback('page-close', self.page_close_cb)
        if ws.has_callback('page-switch'):
            ws.add_callback('page-switch', self.page_switch_cb)
        if ws.has_callback('page-added'):
            ws.add_callback('page-added', self.page_added_cb)
        if ws.has_callback('page-removed'):
            ws.add_callback('page-removed', self.page_removed_cb)

        if ws.toolbar is not None:
            tb = ws.toolbar
            tb.add_separator()

            # add toolbar buttons for navigating between tabs
            iconpath = os.path.join(self.iconpath, "prev.svg")
            btn = tb.add_action(None, iconpath=iconpath, iconsize=(24, 24))
            btn.set_tooltip("Focus previous tab in this workspace")
            btn.add_callback('activated', lambda w: self.prev_channel_ws(ws))
            ws.extdata.w_prev_tab = btn
            btn.set_enabled(False)
            iconpath = os.path.join(self.iconpath, "next.svg")
            btn = tb.add_action(None, iconpath=iconpath, iconsize=(24, 24))
            btn.set_tooltip("Focus next tab in this workspace")
            btn.add_callback('activated', lambda w: self.next_channel_ws(ws))
            ws.extdata.w_next_tab = btn
            btn.set_enabled(False)

            tb.add_separator()

            entry = Widgets.TextEntry()
            entry.set_length(8)
            chpfx = self.settings.get('channel_prefix', "Image")
            entry.set_text(chpfx)
            entry.set_tooltip("Name or prefix for a new channel")
            ws.extdata.w_chname = entry
            btn = tb.add_widget(entry)

            # add toolbar buttons adding and deleting channels
            iconpath = os.path.join(self.iconpath, "inbox_plus.svg")
            btn = tb.add_action(None, iconpath=iconpath, iconsize=(24, 23))
            btn.set_tooltip("Add a channel to this workspace")
            btn.add_callback('activated',
                             lambda w: self.add_channel_auto_ws(ws))
            ws.extdata.w_new_channel = btn
            iconpath = os.path.join(self.iconpath, "inbox_minus.svg")
            btn = tb.add_action(None, iconpath=iconpath, iconsize=(24, 23))
            btn.set_tooltip("Delete current channel from this workspace")
            btn.add_callback('activated',
                             lambda w: self.gui_delete_channel_ws(ws))
            btn.set_enabled(False)
            ws.extdata.w_del_channel = btn

    def add_ws_cb(self, w, rsp, b, names):
        try:
            wsname = str(b.workspace_name.get_text())
            # recover the canonical wstype by index (labels are translated)
            wstype = wstype_values[b.workspace_type.get_index()]
            if rsp != 1:
                self.ds.remove_dialog(w)
                return

            try:
                nb = self.ds.get_nb(wsname)  # noqa
                self.show_error(
                    "Workspace name '%s' cannot be used, sorry." % (wsname),
                    raisetab=True)
                self.ds.remove_dialog(w)
                return

            except KeyError:
                pass

            in_space = b.workspace.get_text()

            chpfx = b.channel_prefix.get_text().strip()
            num = int(b.num_channels.get_value())
            share_list = b.share_settings.get_text().split()

            self.ds.remove_dialog(w)

            ws = self.error_wrap(self.add_workspace, wsname, wstype,
                                 inSpace=in_space)
            ws.extdata.chpfx = chpfx

            self.init_workspace(ws)

            if num <= 0:
                return

            # Create a settings template to copy settings from
            name = "channel_template_%f" % (time.time())
            settings = self.prefs.create_category(name)
            try:
                settings_template = self.prefs.get_settings('channel_Image')
                settings_template.copy_settings(settings)
            except KeyError:
                settings_template = None

            for i in range(num):
                chname = self.make_channel_name(chpfx)
                self.add_channel(chname, workspace=wsname,
                                 settings_template=settings_template,
                                 settings_share=settings,
                                 share_keylist=share_list)
        except Exception as e:
            self.logger.error("Exception building workspace: %s" % (str(e)))

        return True

    def load_file_cb(self, w, paths):
        # NOTE: this dialog callback is handled a little differently
        # from some of the other pop-ups.  It only gets called if a
        # file was selected and "Open" clicked.  This is due to the
        # use of FileDialog widget
        self.open_uris(paths)

    def load_blobs_cb(self, w, drop_event):
        # BrowserFileDialog widget upload event
        blobs = drop_event['files']
        self.open_blobs(blobs)

    def _get_channel_by_container(self, child):
        for chname in self.get_channel_names():
            channel = self.get_channel(chname)
            if channel.container == child:
                return channel
        return None

    def page_switch_cb(self, ws, child):
        self.logger.debug("page switched to %s" % (str(child)))

        # Find the channel that contains this widget
        channel = self._get_channel_by_container(child)
        self.logger.debug("channel: %s" % (str(channel)))
        if channel is not None:
            viewer = channel.viewer
            if viewer != self.getfocus_viewer():
                chname = channel.name

                self.logger.debug("Active channel switch to '%s'" % (
                    chname))
                self.change_channel(chname, raisew=False)

        return True

    def workspace_closed_cb(self, ws):
        self.logger.debug("workspace requests close")

        # TODO: this will prompt the user if we should close the workspace
        lbl = Widgets.Label(
            _tr("Really delete workspace '%s' ?\n\n"
                "This will close all open channels in that workspace.")
            % ws.name)
        dialog = Widgets.Dialog(title=_tr("Delete Workspace"),
                                flags=0,
                                buttons=[[_tr('Cancel'), 0], [_tr('Ok'), 1]],
                                parent=self.w.root)
        dialog.add_callback('activated',
                            lambda w, rsp: self.delete_workspace_cb(w, rsp,
                                                                    ws))
        box = dialog.get_content_area()
        box.add_widget(lbl, stretch=0)

        self.ds.show_dialog(dialog)

    def delete_workspace_cb(self, w, rsp, ws):
        self.ds.remove_dialog(w)
        if rsp == 0:
            return

        self.delete_workspace(ws)
        return True

    def delete_workspace(self, ws):
        # close all channels in workspace and their plugins
        for channel in list(self.channel.values()):
            if channel.workspace == ws.name:
                self.delete_channel(channel.name)

        # close the workspace
        super().delete_workspace(ws)

    def page_added_cb(self, ws, child):
        self.logger.debug("page added in %s: '%s'" % (ws.name, str(child)))

        num_pages = ws.num_pages()
        if ws.toolbar is not None:
            if num_pages > 1:
                ws.extdata.w_prev_tab.set_enabled(True)
                ws.extdata.w_next_tab.set_enabled(True)
            ws.extdata.w_del_channel.set_enabled(True)

    def page_removed_cb(self, ws, child):
        self.logger.debug("page removed in %s: '%s'" % (ws.name, str(child)))
        num_pages = ws.num_pages()
        if num_pages <= 1:
            if ws.toolbar is not None:
                ws.extdata.w_prev_tab.set_enabled(False)
                ws.extdata.w_next_tab.set_enabled(False)
                if num_pages <= 0:
                    ws.extdata.w_del_channel.set_enabled(False)

    def page_move_cb(self, ds, name, data, src_wsname, dst_wsname):
        super().page_move_cb(ds, name, data, src_wsname, dst_wsname)
        # a channel's tab is named after the channel
        if self.has_channel(name):
            self.get_channel(name).workspace = dst_wsname

    def page_close_cb(self, ws, child):
        # user is attempting to close the page
        self.logger.info("page closed in %s: '%s'" % (ws.name, str(child)))

        channel = self._get_channel_by_container(child)
        if channel is not None:
            self.gui_delete_channel(channel.name)

    def showxy(self, viewer, data_x, data_y):
        """Called by the mouse-tracking callback to handle reporting of
        cursor position to various plugins that subscribe to the
        'field-info' callback.
        """
        # This is an optimization to get around slow coordinate
        # transformation by astropy and possibly other WCS packages,
        # which causes delay for other mouse tracking events, e.g.
        # the zoom plugin.
        # We only update the under cursor information every period
        # defined by (self.cursor_interval) sec.
        #
        # If the refresh interval has expired then update the info;
        # otherwise (re)set the timer until the end of the interval.
        cur_time = time.time()
        elapsed = cur_time - self._cursor_last_update
        if elapsed > self.cursor_interval:
            # cancel timer
            self._cursor_task.clear()
            self.gui_do_oneshot('field-info', self._showxy,
                                viewer, data_x, data_y)
        else:
            # store needed data into the timer data area
            self._cursor_task.data.setvals(viewer=viewer,
                                           data_x=data_x, data_y=data_y)
            # calculate delta until end of refresh interval
            period = self.cursor_interval - elapsed
            # set timer conditionally (only if it hasn't yet been set)
            self._cursor_task.cond_set(period)
        return True

    def _cursor_timer_cb(self, timer):
        """Callback when the cursor timer expires.
        """
        data = timer.data
        # NOTE: by doing a gui_do_oneshot, we cancel any previous calls
        # to _showxy() that are pending, thus we always get the latest info
        self.gui_do_oneshot('field-info', self._showxy,
                            data.viewer, data.data_x, data.data_y)

    def _showxy(self, viewer, data_x, data_y):
        """Update the info from the last position recorded under the cursor.
        """
        if not hasattr(viewer, 'make_callback_children'):
            # a table viewer or some non-image, non-plot viewer
            return
        pt = (data_x, data_y)
        # NOTE: the viewer's settings, which hold the channel's preferences
        # for the readout (e.g. 'wcs_coords' and 'wcs_display')
        info = viewer.make_callback_children('pixel-info', pt, viewer,
                                             viewer.get_settings())
        if not isinstance(info, Bunch.Bunch):
            return

        if info.itype == 'astro':
            # Are we reporting in data or FITS coordinates?
            off = self.settings.get('pixel_coords_offset', 0.0)
            if isinstance(info.x, numbers.Number):
                info.x += off
            if isinstance(info.y, numbers.Number):
                info.y += off
            if 'image_x' in info and isinstance(info.image_x, numbers.Number):
                info.image_x += off
            if 'image_y' in info and isinstance(info.image_y, numbers.Number):
                info.image_y += off

        self._cursor_last_update = time.time()

        # TODO: can this be made more efficient?
        chname = self.get_channel_name(viewer)
        channel = self.get_channel(chname)

        self.make_callback('field-info', channel, info)

        self.update_pending()

    def dragdrop(self, chviewer, drop):
        """Called when a drop operation is performed on a channel viewer.
        We are called back with a drop package.
        """
        # find out our channel
        chname = self.get_channel_name(chviewer)

        if drop.drag_type == 'uris':
            self.open_uris(drop.contents['body'], chname=chname)
            return True

        if drop.drag_type == 'blobs':
            self.open_blobs(drop.contents['body'], chname=chname)
            return True

        return False

    def force_focus_cb(self, viewer, event, data_x, data_y):
        chname = self.get_channel_name(viewer)
        if chname is not None:
            self.force_focus(chname)
        return True

    def force_focus(self, chname):
        if not self.settings.get('channel_follows_focus', False):
            self.change_channel(chname, raisew=True)

        channel = self.get_channel(chname)
        v = channel.viewer
        if hasattr(v, 'take_focus'):
            v.take_focus()

    def focus_cb(self, viewer, g_event, name):
        """Called when ``viewer`` gets ``(tf==True)`` or loses
        ``(tf==False)`` the focus.
        """
        if not self.settings.get('channel_follows_focus', False):
            return True

        tf = g_event.focus
        self.logger.debug("focus %s=%s" % (name, tf))
        if tf:
            if viewer != self.getfocus_viewer():
                self.change_channel(name, raisew=False)

        return True

    def show_channel_names(self):
        """Show each channel's name in its image viewer.
        Useful in 'grid' or 'stack' workspace type to identify which window
        is which.
        """
        for name in self.get_channel_names():
            channel = self.get_channel(name)
            channel.fitsimage.onscreen_message(name, delay=2.5)


class GuiLogHandler(logging.Handler):
    """Logs to a pane in the GUI."""

    def __init__(self, fv, level=logging.NOTSET):
        self.fv = fv
        self._emitting = False
        logging.Handler.__init__(self, level=level)

    def emit(self, record):
        # Guard against re-entrancy: logit() updates a GUI widget (and on
        # the web backend sends over a web socket), which can itself emit
        # log records that would otherwise recurse back into this handler.
        if self._emitting:
            return
        self._emitting = True
        try:
            text = self.format(record)
            self.fv.logit(text)
        finally:
            self._emitting = False

    def handle_batch(self, records):
        # Called by BatchingQueueListener: format a run of records into a
        # single block so logit() (and any web-socket round-trip behind it)
        # fires once for the whole batch instead of once per line.  Honor the
        # handler's own level here, since the QueueHandler enqueues at the
        # logger's level.
        if self._emitting:
            return
        self._emitting = True
        try:
            lines = [self.format(r) for r in records
                     if r.levelno >= self.level]
            if lines:
                self.fv.logit("\n".join(lines))
        finally:
            self._emitting = False
