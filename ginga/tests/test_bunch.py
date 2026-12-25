"""Test the pop() method of the Bunch classes."""
import pytest

from ginga.misc import Bunch


def make(kind):
    if kind == 'caselessDict':
        return Bunch.caselessDict(inDict=dict(Abc=1, b=2))
    klass = dict(Bunch=Bunch.Bunch,
                 threadSafeBunch=Bunch.threadSafeBunch)[kind.split('-')[0]]
    return klass(inDict=dict(Abc=1, b=2), caseless=kind.endswith('-caseless'))


KINDS = ['Bunch', 'Bunch-caseless', 'threadSafeBunch',
         'threadSafeBunch-caseless', 'caselessDict']


@pytest.mark.parametrize('kind', KINDS)
def test_pop(kind):
    bnch = make(kind)
    assert bnch.pop('Abc') == 1, "pop() returns the value of the key"
    assert 'Abc' not in bnch and 'b' in bnch, "and removes only that key"
    assert bnch.pop('Abc', None) is None, \
        "pop() returns the default for a key that isn't there"
    with pytest.raises(KeyError):
        bnch.pop('Abc')


@pytest.mark.parametrize('kind', ['Bunch-caseless', 'threadSafeBunch-caseless',
                                  'caselessDict'])
def test_pop_caseless(kind):
    bnch = make(kind)
    assert bnch.pop('ABC') == 1, \
        "pop() of a caseless bunch finds the key in any case"
    assert 'abc' not in bnch, "and removes it"
