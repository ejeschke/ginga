"""Tests for the qt TreeView's handling of interior-row values.

An interior (parent) row may carry column data of its own.  Columns it
says nothing about stay blank and the first falls back to the node's
key, so a tree that supplies no interior values renders exactly as it
always did.
"""

import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# Import the backend directly: ginga.gw.Widgets binds a toolkit at
# import time, so what it offers depends on whether an earlier import
# already fixed the family.
from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402
from ginga.util import treehelper  # noqa: E402


@pytest.fixture(scope='module')
def app():
    # NOTE: a second QApplication in one process comes up with no
    # screens attached, so reuse whatever another test module already
    # created rather than building a second ginga Application
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


@pytest.fixture
def tree(app):
    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Grade', 'grade'),
                      ('Seeing', 'seeing')], 2, 'name')
    return tree


def _row(tree, path):
    item = tree._path_to_item(path)
    return [item.text(i) for i in range(len(tree.datakeys))]


def test_interior_without_values_shows_its_key(tree):
    """The pre-existing behaviour, guarded."""
    tree.set_tree({'ob1': {'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    assert _row(tree, ['ob1']) == ['ob1', '', '']


def test_interior_values_inline(tree):
    """Primitives alongside the child dicts are the interior's own."""
    tree.set_tree({'ob1': {'name': 'OB-042', 'grade': 'A',
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    assert _row(tree, ['ob1']) == ['OB-042', 'A', '']
    assert _row(tree, ['ob1', 'e1']) == ['e1', '', '0.6']


def test_interior_values_sentinel(tree):
    tree.set_tree({'ob1': {'__values__': {'name': 'OB-042', 'grade': 'A'},
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    assert _row(tree, ['ob1']) == ['OB-042', 'A', '']


def test_values_never_become_a_row(tree):
    """The bug this fixes: __values__ rendered as a child row, and the
    interior's data was not shown on the interior."""
    tree.set_tree({'ob1': {'__values__': {'name': 'OB-042'},
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    item = tree._path_to_item(['ob1'])
    kids = [item.child(i).text(0) for i in range(item.childCount())]
    assert kids == ['e1']
    assert '__values__' not in tree.shadow['ob1'].node


def test_inline_values_never_become_a_row(tree):
    tree.set_tree({'ob1': {'name': 'OB-042', 'grade': 'A',
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    item = tree._path_to_item(['ob1'])
    kids = [item.child(i).text(0) for i in range(item.childCount())]
    assert kids == ['e1']


def test_update_tree_refreshes_interior_values(tree):
    tree.set_tree({'ob1': {'name': 'OB-042', 'grade': 'A',
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    tree.update_tree({'ob1': {'name': 'OB-042', 'grade': 'B',
                              'e1': {'name': 'e1', 'grade': '',
                                     'seeing': '1.4'}}})
    assert _row(tree, ['ob1']) == ['OB-042', 'B', '']
    assert _row(tree, ['ob1', 'e1'])[2] == '1.4'


def test_getters_do_not_leak_the_sentinel(tree):
    """get_* results are iterated as children by existing callers, so
    they keep the shape they have always had."""
    tree.set_tree({'ob1': {'__values__': {'name': 'OB-042'},
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    res = tree.get_children()
    assert list(res.keys()) == ['ob1']
    assert '__values__' not in res['ob1']


def test_interior_colours_still_resolve(tree):
    """Interior rows are also a colour target."""
    from ginga.qtw.QtHelp import QtCore
    tree.set_tree({'ob1': {'name': 'OB-042',
                           'e1': {'name': 'e1', 'grade': '',
                                  'seeing': '0.6'}}})
    tree.set_cell_color(['ob1'], 'grade', fg='red')
    item = tree._path_to_item(['ob1'])
    idx = tree.datakeys.index('grade')
    assert item.data(idx, QtCore.Qt.ForegroundRole) is not None


# ----- per-column editing -------------------------------------------

def _editor(tree, path, col_key):
    """The editor Qt would create for a cell, or None if it refuses."""
    from ginga.qtw.QtHelp import QtGui
    item = tree._path_to_item(path)
    col = tree.datakeys.index(col_key)
    idx = tree.widget.indexFromItem(item, col)
    delegate = tree.widget.itemDelegate()
    editor = delegate.createEditor(tree.widget, QtGui.QStyleOptionViewItem(),
                                   idx)
    if editor is not None:
        editor.deleteLater()
    return editor


@pytest.fixture
def edit_tree(app):
    tree = Widgets.TreeView()
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='Seeing', key='seeing'),
        dict(label='Note', key='note', editable=True),
        dict(label='QA', key='qa', widget='combobox',
             choices=['', 'Good', 'Bad']),
    ], 2, 'name')
    # the interior supplies note and qa; the leaf supplies only note
    tree.set_tree({'ob1': {'name': 'OB-042', 'note': '', 'qa': 'Good',
                           'e1': {'name': 'e1', 'seeing': '0.6',
                                  'note': 'hi'}}})
    return tree


def test_only_editable_columns_get_an_editor(edit_tree):
    assert _editor(edit_tree, ['ob1'], 'note') is not None
    assert _editor(edit_tree, ['ob1'], 'name') is None
    assert _editor(edit_tree, ['ob1', 'e1'], 'seeing') is None


def _cell_widget(tree, path, col_key):
    item = tree._path_to_item(path)
    return tree.widget.itemWidget(item, tree.datakeys.index(col_key))


def test_widget_column_shows_a_live_control(edit_tree):
    """The control sits in the cell ready to use, as on the pg backend
    and the qt TableView -- not hidden behind a double-click."""
    from ginga.qtw.QtHelp import QtGui
    combo = _cell_widget(edit_tree, ['ob1'], 'qa')
    assert isinstance(combo, QtGui.QComboBox)
    assert [combo.itemText(i) for i in range(combo.count())] == \
        ['', 'Good', 'Bad']
    assert combo.currentText() == 'Good'


def test_no_control_where_the_row_did_not_supply_the_column(edit_tree):
    assert _cell_widget(edit_tree, ['ob1', 'e1'], 'qa') is None


def test_visible_key_confines_the_control(app):
    """A column can name a row field that gates its control, which is
    how a control is confined to parent rows."""
    tree = Widgets.TreeView()
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='QA', key='qa', widget='combobox',
             choices=['', 'Good'], visible_key='qa_ctl'),
    ], 2, 'name')
    tree.set_tree({'ob1': {'name': 'OB', 'qa': 'Good', 'qa_ctl': True,
                           'e1': {'name': 'e1', 'qa': '', 'qa_ctl': False}}})
    assert _cell_widget(tree, ['ob1'], 'qa') is not None
    assert _cell_widget(tree, ['ob1', 'e1'], 'qa') is None


def test_using_the_control_fires_cell_edited(edit_tree):
    got = []
    edit_tree.add_callback('cell_edited', lambda w, *args: got.append(args))
    combo = _cell_widget(edit_tree, ['ob1'], 'qa')
    combo.setCurrentText('Bad')
    combo.activated.emit(combo.currentIndex())      # as a user click would
    assert got == [(['ob1'], 'qa', 'Good', 'Bad')]


def test_a_refresh_updates_the_control_without_firing(edit_tree):
    """Re-reading the same value from a refresh is not a user edit."""
    got = []
    edit_tree.add_callback('cell_edited', lambda w, *args: got.append(args))
    edit_tree.update_tree({'ob1': {'name': 'OB-042', 'note': '',
                                   'qa': 'Bad',
                                   'e1': {'name': 'e1', 'seeing': '0.6',
                                          'note': 'hi'}}})
    combo = _cell_widget(edit_tree, ['ob1'], 'qa')
    assert combo.currentText() == 'Bad'
    assert got == []


def test_no_duplicate_editor_over_a_live_control(edit_tree):
    """The delegate must not open a second combobox on top of one."""
    assert _editor(edit_tree, ['ob1'], 'qa') is None


def test_interior_blank_filler_is_not_editable(edit_tree):
    """A column the row never supplied is padding, not content -- so an
    editable column is still refused there."""
    assert _editor(edit_tree, ['ob1', 'e1'], 'qa') is None


def test_supplied_but_empty_is_editable(edit_tree):
    """The interior's note is '' and must still be editable, or a row
    with no note yet could never be given one."""
    assert _editor(edit_tree, ['ob1'], 'note') is not None


def test_cell_edited_fires_with_the_portable_signature(edit_tree):
    got = []
    edit_tree.add_callback('cell_edited',
                           lambda w, *args: got.append(args))
    from ginga.qtw.QtHelp import QtGui
    item = edit_tree._path_to_item(['ob1'])
    col = edit_tree.datakeys.index('note')
    idx = edit_tree.widget.indexFromItem(item, col)
    delegate = edit_tree.widget.itemDelegate()
    editor = delegate.createEditor(edit_tree.widget,
                                   QtGui.QStyleOptionViewItem(), idx)
    editor.setText('a new note')
    delegate.setModelData(editor, edit_tree.widget.model(), idx)
    assert got == [(['ob1'], 'note', '', 'a new note')]
    assert item.text(col) == 'a new note'


def test_double_click_edits_instead_of_toggling(edit_tree):
    """Otherwise a double-click on a parent row just expands it."""
    assert edit_tree.widget.expandsOnDoubleClick() is False


def test_tuple_descriptors_still_work(app):
    """The portable form must behave exactly as it always did."""
    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Seeing', 'seeing')], 2, 'name')
    tree.set_tree({'ob1': {'e1': {'name': 'e1', 'seeing': '0.6'}}})
    assert tree.datakeys == ['name', 'seeing']
    assert tree._col_editable == set()
    assert tree.widget.expandsOnDoubleClick() is True


def test_leaf_tolerates_a_missing_column(app):
    """A leaf that omits a column renders blank rather than raising."""
    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Seeing', 'seeing')], 2, 'name')
    tree.set_tree({'ob1': {'e1': {'name': 'e1'}}})
    assert _row(tree, ['ob1', 'e1']) == ['e1', '']


# ----- the other embeddable cell widgets ----------------------------

@pytest.fixture
def widget_tree(app):
    tree = Widgets.TreeView()
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='Mute', key='mute', widget='checkbox'),
        dict(label='QA', key='qa', widget='combobox',
             choices=['', 'Good', 'Bad']),
        dict(label='Done', key='pct', widget='progress', min=0, max=100),
        dict(label='', key='go', widget='button', text='Reset'),
    ], 2, 'name')
    tree.set_tree({'ob1': {'name': 'OB', 'mute': True, 'qa': 'Good',
                           'pct': 40, 'go': None,
                           'e1': {'name': 'e1', 'mute': False, 'qa': '',
                                  'pct': 90, 'go': None}}})
    return tree


def test_every_widget_type_is_supported(widget_tree):
    """checkbox / combobox / progress / button, the same set the pg
    backend and the qt TableView take."""
    from ginga.qtw.QtHelp import QtGui
    expected = {'mute': QtGui.QCheckBox, 'qa': QtGui.QComboBox,
                'pct': QtGui.QProgressBar, 'go': QtGui.QPushButton}
    for col_key, cls in expected.items():
        for path in (['ob1'], ['ob1', 'e1']):
            assert isinstance(_cell_widget(widget_tree, path, col_key), cls)


def test_widget_values_are_bound(widget_tree):
    assert _cell_widget(widget_tree, ['ob1'], 'mute').isChecked() is True
    assert _cell_widget(widget_tree, ['ob1', 'e1'],
                        'mute').isChecked() is False
    assert _cell_widget(widget_tree, ['ob1'], 'pct').value() == 40
    assert _cell_widget(widget_tree, ['ob1'], 'go').text() == 'Reset'


def test_checkbox_and_combobox_fire_cell_edited_with_typed_values(
        widget_tree):
    """old_value must be the same type as new_value, or a caller
    comparing them sees a spurious change."""
    got = []
    widget_tree.add_callback('cell_edited', lambda w, *a: got.append(a))
    _cell_widget(widget_tree, ['ob1'], 'mute').setChecked(False)
    _cell_widget(widget_tree, ['ob1'], 'qa').setCurrentText('Bad')
    assert got == [(['ob1'], 'mute', True, False),
                   (['ob1'], 'qa', 'Good', 'Bad')]


def test_button_fires_cell_action(widget_tree):
    got = []
    widget_tree.add_callback('cell_action', lambda w, *a: got.append(a))
    _cell_widget(widget_tree, ['ob1'], 'go').click()
    assert got == [(['ob1'], 'go')]


def test_enabled_key_gates_the_control(app):
    tree = Widgets.TreeView()
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='Mute', key='mute', widget='checkbox',
             enabled_key='can_mute'),
    ], 2, 'name')
    tree.set_tree({'ob1': {'name': 'OB', 'mute': False, 'can_mute': True,
                           'e1': {'name': 'e1', 'mute': False,
                                  'can_mute': False}}})
    assert _cell_widget(tree, ['ob1'], 'mute').isEnabled() is True
    assert _cell_widget(tree, ['ob1', 'e1'], 'mute').isEnabled() is False


def test_refresh_updates_controls_without_firing(widget_tree):
    got = []
    widget_tree.add_callback('cell_edited', lambda w, *a: got.append(a))
    widget_tree.update_tree({'ob1': {'name': 'OB', 'mute': False,
                                     'qa': 'Bad', 'pct': 75, 'go': None,
                                     'e1': {'name': 'e1', 'mute': False,
                                            'qa': '', 'pct': 90,
                                            'go': None}}})
    assert _cell_widget(widget_tree, ['ob1'], 'mute').isChecked() is False
    assert _cell_widget(widget_tree, ['ob1'], 'qa').currentText() == 'Bad'
    assert _cell_widget(widget_tree, ['ob1'], 'pct').value() == 75
    assert got == []


def test_button_label_falls_back_to_the_column_text(app):
    """A row that carries no value for a button column still shows the
    column's own text.

    qt took any non-None value, so a row supplying '' rendered a blank
    button -- while the gtk backends fall back to the column's `text`.
    """
    tree = Widgets.TreeView()
    tree.setup_table([dict(label='Name', key='name'),
                      dict(label='', key='go', widget='button',
                           text='Delete')], 2, 'name')
    tree.set_tree({'ob1': {'name': 'OB', 'go': '',
                           'e1': {'name': 'e1', 'go': None},
                           'e2': {'name': 'e2', 'go': 'Other'}}})

    # empty string and None both mean "no value here"
    assert _cell_widget(tree, ['ob1'], 'go').text() == 'Delete'
    assert _cell_widget(tree, ['ob1', 'e1'], 'go').text() == 'Delete'
    # ...but a real value still wins
    assert _cell_widget(tree, ['ob1', 'e2'], 'go').text() == 'Other'


def test_table_button_label_falls_back_to_the_column_text(app):
    """Same for the TableView, which builds its cell widgets itself."""
    from ginga.qtw.QtHelp import QtGui

    table = Widgets.TableView(columns=[dict(label='Name', key='name'),
                                       dict(label='', key='go',
                                            widget='button',
                                            text='Delete')])
    table.set_rows([{'name': 'a', 'go': ''}, {'name': 'b', 'go': 'Other'}])

    def button(row):
        holder = table.get_widget().cellWidget(row, 1)
        assert holder is not None
        return holder.findChildren(QtGui.QPushButton)[0]

    assert button(0).text() == 'Delete'
    assert button(1).text() == 'Other'


def test_sortable_survives_column_normalisation(app):
    """Qt's header sorting is a whole-widget setting, so this backend
    cannot act on a per-column flag -- but it must not swallow it
    either, since the same descriptors get handed to other backends."""
    table = Widgets.TableView(
        columns=[dict(label='A', key='a'),
                 dict(label='B', key='b', sortable=False),
                 ('C', 'c')],
        sortable=True)

    flags = [c['sortable'] for c in table._user_columns]
    assert flags == [True, False, True]
    assert [treehelper.column_is_sortable(c, True)
            for c in table._user_columns] == [True, False, True]


def test_table_font_can_be_changed_after_construction(app):
    """The gtk and pg backends already took set_font; qt applied a font
    once at construction and had no way to change it."""
    table = Widgets.TableView(columns=[dict(label='A', key='a')])
    table.set_rows([{'a': 'x'}])

    table.set_font('Courier', 9)

    font = table.get_widget().font()
    assert font.pointSize() == 9
    assert table.fontsize == 9


# ----- programmatic selection is not user interaction ----------------


def _selection_watcher(widget):
    fired = []
    widget.add_callback('selected', lambda w, rows: fired.append(rows))
    return fired


def test_selecting_a_table_row_from_code_is_silent(app):
    table = Widgets.TableView(columns=[dict(label='A', key='a')])
    table.set_rows([{'a': 'a%d' % i} for i in range(3)])
    fired = _selection_watcher(table)

    table.select_path([0])
    table.select_paths([[1]])
    table.set_selected([2])
    table.select_all(True)
    table.clear_selection()
    table.select_all(False)

    assert fired == [], "a programmatic selection reported itself"


def test_a_user_selection_in_a_table_still_reports(app):
    table = Widgets.TableView(columns=[dict(label='A', key='a')])
    table.set_rows([{'a': 'a%d' % i} for i in range(3)])
    fired = _selection_watcher(table)

    # what a click does: the Qt widget's own selection machinery
    table.get_widget().selectRow(1)

    assert len(fired) == 1
    assert fired[0] == [{'a': 'a1'}]


def test_selecting_a_tree_row_from_code_is_silent(app, tree):
    tree.set_tree({'ob1': {'name': 'ob1'}, 'ob2': {'name': 'ob2'}})
    fired = _selection_watcher(tree)

    tree.select_path(['ob1'])
    tree.select_paths([['ob2']])
    tree.select_all(True)
    tree.clear_selection()

    assert fired == []


def test_two_tables_can_clear_each_other_without_ping_pong(app):
    """The case this contract exists for: two views that clear each
    other's selection would otherwise recurse and wipe both."""
    a = Widgets.TableView(columns=[dict(label='A', key='a')])
    b = Widgets.TableView(columns=[dict(label='A', key='a')])
    for t in (a, b):
        t.set_rows([{'a': 'a%d' % i} for i in range(3)])
    a.add_callback('selected', lambda w, rows: b.clear_selection())
    b.add_callback('selected', lambda w, rows: a.clear_selection())

    a.get_widget().selectRow(0)          # user picks in A
    assert len(a.get_selected()) == 1
    assert len(b.get_selected()) == 0

    b.get_widget().selectRow(2)          # user picks in B
    assert len(a.get_selected()) == 0
    assert len(b.get_selected()) == 1


def test_cell_action_names_the_row_by_path_or_values(app, tree):
    """A tree reports the clicked row by its path, a table by its row
    dict.  Every backend follows that split."""
    tree.setup_table([dict(label='Name', key='name'),
                      dict(label='', key='go', widget='button', text='Go')],
                     1, 'name')
    tree.set_tree({'ob1': {'name': 'ob1', 'go': None}})
    got = []
    tree.add_callback('cell_action', lambda w, *args: got.append(args))
    tree._cell_widget_clicked(tree._path_to_item(['ob1']),
                              tree.datakeys.index('go'))
    assert got == [(['ob1'], 'go')]

    table = Widgets.TableView(
        columns=[dict(label='A', key='a'),
                 dict(label='', key='go', widget='button', text='Go')])
    table.set_rows([{'a': 'a0', 'go': None}, {'a': 'a1', 'go': None}])
    got = []
    table.add_callback('cell_action', lambda w, *args: got.append(args))
    table._on_cell_widget_clicked(table._row_token(1), 'go')
    assert len(got) == 1
    row, col_key = got[0]
    assert isinstance(row, dict) and row['a'] == 'a1'
    assert col_key == 'go'


# ----- API the other backends already had ----------------------------


def test_table_takes_cell_padding_and_spacing(app):
    """The gtk and pg tables took these; qt had no way to pad a cell."""
    table = Widgets.TableView(columns=[dict(label='A', key='a')])

    table.set_cell_padding(4)
    assert 'padding: 4px 4px' in table.get_widget().styleSheet()

    table.set_row_spacing(6)
    table.set_column_spacing(2)
    assert 'padding: 6px 2px' in table.get_widget().styleSheet()


def test_table_colors_can_be_set_in_one_batch(app):
    """set_colors() applies cell / row / column / table overrides at
    once, as the gtk and pg tables do."""
    table = Widgets.TableView(columns=[dict(label='A', key='a'),
                                       dict(label='B', key='b')])
    table.set_rows([{'a': 'a0', 'b': 'b0'}, {'a': 'a1', 'b': 'b1'}])

    table.set_colors(dict(rows=[dict(path=[0], bg='#ff0000')],
                          cells=[dict(path=[1], col_key='b', fg='#0000ff')],
                          columns=[dict(col_key='a', bold=True)]))

    tw = table.get_widget()
    assert tw.item(0, 0).background().color().name() == '#ff0000'
    assert tw.item(1, 1).foreground().color().name() == '#0000ff'
    assert tw.item(1, 0).font().bold() is True

    table.set_colors(dict(clear=True))
    assert tw.item(1, 0).font().bold() is False


def test_tree_says_it_has_no_cell_mode(app, tree):
    """The cell-selection API exists on the gtk4 and pg trees and on
    every backend's table, but a QTreeWidget selects rows.  Say so,
    rather than leaving a caller with an AttributeError."""
    for call in (lambda: tree.select_cell(['ob1'], 'name'),
                 lambda: tree.select_cells([]),
                 lambda: tree.clear_cell_selection(),
                 lambda: tree.get_selected_cells(),
                 lambda: tree.copy_selection(),
                 lambda: tree.cut_selection(),
                 lambda: tree.paste_selection()):
        with pytest.raises(NotImplementedError):
            call()


def test_a_leaf_node_need_not_be_a_plain_dict(app):
    """ginga's own Catalogs plugin fills a flat tree with catalog.Star
    objects rather than dicts, so a leaf only has to behave like a
    mapping."""
    from ginga.util.catalog import Star

    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Grade', 'grade'),
                      ('Seeing', 'seeing')], 1, 'name')

    tree.set_tree({'0': Star(name='s0', grade='A', seeing='0.6')})
    assert _row(tree, ['0']) == ['s0', 'A', '0.6']

    # ... and it survives a second pass over the same key
    tree.update_tree({'0': Star(name='s0', grade='B', seeing='0.6')})
    assert _row(tree, ['0']) == ['s0', 'B', '0.6']


def test_an_interior_node_need_not_be_a_plain_dict(tree):
    """These trees were filled with Bunch interiors long before an
    interior could carry values of its own, when the widget did nothing
    with a parent but iterate it."""
    from ginga.misc.Bunch import Bunch

    tree.set_tree({'ob1': Bunch(name='OB-042',
                                e1=Bunch(name='e1', seeing='0.6'),
                                e2={'name': 'e2', 'seeing': '0.9'})})

    assert _row(tree, ['ob1']) == ['OB-042', '', '']
    assert _row(tree, ['ob1', 'e1']) == ['e1', '', '0.6']
    assert _row(tree, ['ob1', 'e2']) == ['e2', '', '0.9']


# ----- per-column sort gating ----------------------------------------
#
# A column can opt out of the header-click sort with `sortable: False`.
# Qt has no per-section hook for this, so both widgets switch Qt's own
# click-to-sort off and answer the click themselves; these drive real
# header clicks to check that what the user can do is unchanged apart
# from the columns that opted out.

def _click_header(app, header, section):
    from qtpy.QtTest import QTest
    from qtpy import QtCore as _QtCore
    x = (header.sectionViewportPosition(section) +
         header.sectionSize(section) // 2)
    QTest.mouseClick(header.viewport(), _QtCore.Qt.MouseButton.LeftButton,
                     _QtCore.Qt.KeyboardModifier.NoModifier,
                     _QtCore.QPoint(x, header.height() // 2))
    app.processEvents()


def _sort_cols(lock=()):
    return [dict(label='Name', key='name', sortable='name' not in lock),
            dict(label='Note', key='note', sortable='note' not in lock)]


_SORT_ROWS = ('cherry', 'apple', 'banana')


def _sort_tree(app, lock=(), sortable=True):
    tree = Widgets.TreeView(sortable=sortable)
    tree.setup_table(_sort_cols(lock), 1, 'name')
    # 'name' is the leaf key, so a sortable tree starts sorted on it
    tree.set_tree({k: dict(name=k, note='') for k in _SORT_ROWS})
    tree.get_widget().resize(400, 200)
    tree.get_widget().show()
    app.processEvents()
    return tree


def _tree_order(tree):
    w = tree.get_widget()
    return [w.topLevelItem(i).text(0) for i in range(w.topLevelItemCount())]


def _sort_table(app, lock=(), sortable=True, mode='single'):
    table = Widgets.TableView(columns=_sort_cols(lock), sortable=sortable,
                              selection_mode=mode)
    table.set_rows([{'name': k, 'note': ''} for k in _SORT_ROWS])
    table.get_widget().resize(400, 200)
    table.get_widget().show()
    app.processEvents()
    return table


def _table_order(table):
    w = table.get_widget()
    return [w.item(r, 0).text() for r in range(w.rowCount())]


def test_tree_header_click_still_sorts(app):
    tree = _sort_tree(app)
    got = []
    tree.add_callback('sorted', lambda w, key, asc: got.append((key, asc)))
    _click_header(app, tree.get_widget().header(), 0)
    # it started sorted ascending on the leaf column, so this reverses
    assert _tree_order(tree) == ['cherry', 'banana', 'apple']
    assert got == [('name', False)]


def test_tree_locked_column_does_not_sort(app):
    tree = _sort_tree(app, lock=('name',))
    before = _tree_order(tree)
    got = []
    tree.add_callback('sorted', lambda w, key, asc: got.append((key, asc)))
    _click_header(app, tree.get_widget().header(), 0)
    assert _tree_order(tree) == before
    assert got == []


def test_tree_refused_click_leaves_the_indicator_alone(app):
    # Qt flips the indicator before we are told about the click, so a
    # refusal has to put it back
    tree = _sort_tree(app, lock=('note',))
    header = tree.get_widget().header()
    assert header.sortIndicatorSection() == 0      # the leaf column
    _click_header(app, header, 1)
    assert header.sortIndicatorSection() == 0


def test_tree_sort_survives_adding_rows(app):
    # Qt's own sorting kept new items in place; ours is a one-shot on
    # the model and has to be re-applied
    tree = _sort_tree(app)
    tree.add_tree({'aardvark': dict(name='aardvark', note='')})
    app.processEvents()
    assert _tree_order(tree) == ['aardvark', 'apple', 'banana', 'cherry']


def test_tree_sort_on_column_ignores_the_lock(app):
    # the gate is on the user's gesture, not on the application
    tree = _sort_tree(app, lock=('note',))
    tree.sort_on_column(1)
    app.processEvents()
    assert tree.get_widget().header().sortIndicatorSection() == 1


def test_table_header_click_still_sorts(app):
    table = _sort_table(app)
    got = []
    table.add_callback('sorted', lambda w, key, asc: got.append((key, asc)))
    _click_header(app, table.get_widget().horizontalHeader(), 0)
    assert _table_order(table) == ['apple', 'banana', 'cherry']
    assert got == [('name', True)]


def test_table_locked_column_does_not_sort(app):
    table = _sort_table(app, lock=('name',))
    got = []
    table.add_callback('sorted', lambda w, key, asc: got.append((key, asc)))
    _click_header(app, table.get_widget().horizontalHeader(), 0)
    assert _table_order(table) == list(_SORT_ROWS)
    assert got == []


def test_table_locked_column_selects_in_cell_mode(app):
    # a header click that is not answered by a sort selects the column,
    # which is what the table already does when sorting is off
    table = _sort_table(app, lock=('name',), mode='multiple-cell')
    _click_header(app, table.get_widget().horizontalHeader(), 0)
    sel = {i.column() for i in table.get_widget().selectedIndexes()}
    assert sel == {0}


def test_table_sorting_column_does_not_also_select(app):
    table = _sort_table(app, mode='multiple-cell')
    _click_header(app, table.get_widget().horizontalHeader(), 0)
    assert table.get_widget().selectedIndexes() == []


def test_table_without_sorting_reports_no_sort(app):
    # the header is still clickable -- that is how a column gets
    # selected -- but a click is not a sort and must not say it is
    table = _sort_table(app, sortable=False, mode='multiple-cell')
    got = []
    table.add_callback('sorted', lambda w, key, asc: got.append((key, asc)))
    _click_header(app, table.get_widget().horizontalHeader(), 0)
    assert got == []
    assert {i.column()
            for i in table.get_widget().selectedIndexes()} == {0}


def test_table_sort_survives_adding_rows(app):
    table = _sort_table(app)
    table.sort_by_column(0, True)
    table.append_row({'name': 'aardvark', 'note': ''})
    app.processEvents()
    assert _table_order(table) == ['aardvark', 'apple', 'banana', 'cherry']


def test_table_sort_by_column_ignores_the_lock(app):
    table = _sort_table(app, lock=('name',))
    table.sort_by_column(0, True)
    app.processEvents()
    assert _table_order(table) == ['apple', 'banana', 'cherry']


def test_check_column_fires_cell_edited(app):
    """When the user toggles a check box, and not when the program does."""
    from ginga.qtw.QtHelp import QtCore
    tree = Widgets.TreeView()
    assert not tree.has_callback('changed')
    tree.setup_table([dict(label='Name', key='name'),
                      dict(label='On', key='on', type='check')], 1, 'name')
    calls = []
    tree.add_callback('cell_edited', lambda w, *args: calls.append(args))
    tree.set_tree({'a': dict(name='a', on=True), 'b': dict(name='b', on=False)})
    tree.update_tree({'a': dict(name='a', on=False),
                      'b': dict(name='b', on=False)})
    assert calls == []

    # Qt does this when the user clicks the check box
    item = tree._path_to_item(['b'])
    item.setCheckState(1, QtCore.Qt.Checked)
    assert calls == [(['b'], 'on', False, True)]
    item.setCheckState(1, QtCore.Qt.Unchecked)
    assert calls[1:] == [(['b'], 'on', True, False)]


def test_table_has_no_changed_callback(app):
    assert not Widgets.TableView().has_callback('changed')


def _fill_tree(mode='single'):
    tree = Widgets.TreeView(sortable=True, selection=mode)
    tree.setup_table([('A', 'a'), ('B', 'b')], 1, 'a')
    data = {k: dict(a=k, b=k) for k in 'xyz'}
    tree.set_tree(data)
    return tree, data


def _fill_table(mode='single', **kwargs):
    table = Widgets.TableView(columns=[dict(label=k, key=k, editable=True)
                                       for k in 'ab'],
                              selection_mode=mode, sortable=True, **kwargs)
    rows = [dict(a=k, b=k) for k in 'xyz']
    table.set_rows(rows)
    return table, rows


@pytest.mark.parametrize('mode', ['single', 'multiple'])
@pytest.mark.parametrize('change', [
    lambda t, d: t.set_tree(d), lambda t, d: t.clear(),
    lambda t, d: t.update_tree({'x': d['x']}),
    lambda t, d: t.delete_tree({'y': {}})])
def test_program_does_not_make_tree_selected(app, mode, change):
    """Even if the change deselects something."""
    tree, data = _fill_tree(mode)
    calls = []
    tree.add_callback('selected', lambda w, *args: calls.append(args))
    tree.select_path(['y'])
    assert list(tree.get_selected()) == ['y']
    change(tree, data)
    assert len(tree.get_selected()) == 0
    assert calls == []


@pytest.mark.parametrize('mode', ['single', 'multiple'])
@pytest.mark.parametrize('change', [
    lambda t, r: t.set_rows(r), lambda t, r: t.clear(),
    lambda t, r: t.delete_row(1),
    lambda t, r: t.set_columns([dict(label='a', key='a')])])
def test_program_does_not_make_table_selected(app, mode, change):
    table, rows = _fill_table(mode)
    calls = []
    table.add_callback('selected', lambda w, *args: calls.append(args))
    table.select_path([1])
    assert table.get_selected() == [rows[1]]
    change(table, rows)
    assert len(table.get_selected()) == 0
    assert calls == []


def test_delete_row_keeps_the_other_selection(app):
    table, rows = _fill_table('multiple')
    table.select_paths([[0], [2]])
    table.delete_row(1)
    assert table.get_selected() == [rows[0], rows[2]]


def test_program_does_not_make_sorted(app):
    tree, _data = _fill_tree()
    calls = []
    tree.add_callback('sorted', lambda w, *args: calls.append(args))
    tree.sort_on_column(1)
    for row_numbers in (False, True):
        table, _rows = _fill_table(show_row_numbers=row_numbers)
        table.add_callback('sorted', lambda w, *args: calls.append(args))
        table.sort_by_column(0, False)
        assert table.get_row(0)['a'] in 'xz'
        table.sort_by_column(1, True)
    assert calls == []


def test_pasting_the_same_value_is_not_an_edit(app):
    table, _rows = _fill_table('multiple-cell')
    calls = []
    table.add_callback('cell_edited', lambda w, *args: calls.append(args))
    table.select_cells([dict(path=[0], col_key='a')])
    QtGui.QApplication.clipboard().setText('x\tnew\n')
    table.paste_selection()
    assert calls == [([0], 'b', 'x', 'new')]
