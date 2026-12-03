"""FreeCADSource over a fake document: queries, live changes, transactional edits."""

import pytest
from fakes import FakeApp, Quantity, pad_document
from graphkit_core.sources import Capability, GraphEdit, GraphQuery, NotSupported

from qt_graphkit_freecad.source import FreeCADSource


@pytest.fixture
def doc():
    return pad_document()


@pytest.fixture
def source(doc):
    s = FreeCADSource(doc, FakeApp(doc))
    yield s
    s.close()


def ids(sub):
    return {n.id for n in sub.nodes}


def test_describe(source):
    desc = source.describe()
    assert desc.gui_thread and Capability.SUBSCRIBE in desc.capabilities
    assert Capability.APPLY in desc.capabilities
    assert [q.name for q in desc.queries][:2] == ["document", "everything"]
    pad = source.graph.node("Pad")
    assert desc.can_edit_node(pad, "Reversed") and not desc.can_edit_node(pad, "Length")


def test_named_queries(source):
    assert ids(source.query(GraphQuery(named="document"))) == {"Sketch", "Params", "Pad", "Body"}
    assert "XY_Plane" in ids(source.query(GraphQuery(named="everything")))
    assert ids(source.query(GraphQuery(named="dependencies", params={"name": "Pad"}))) == {
        "Pad",
        "Sketch",
        "XY_Plane",
        "Params",
    }
    assert ids(source.query(GraphQuery(named="dependents", params={"name": "Sketch"}))) == {
        "Sketch",
        "Pad",
        "Body",
    }
    sub = source.query(GraphQuery(named="document", limit=2))
    assert sub.truncated and sub.total == 4 and len(sub.nodes) == 2


def test_object_query_by_label(doc, source):
    doc.getObject("Params").Label = "My Params"
    assert "Pad" in ids(source.query(GraphQuery(named="object", params={"name": "My Params"})))
    with pytest.raises(KeyError, match="no object"):
        source.query(GraphQuery(named="object", params={"name": "Nope"}))


def test_live_changes(doc, source):
    events = []
    source.subscribe(events.append)
    pocket = doc.add(
        "Pocket",
        "PartDesign::Pocket",
        props={"Profile": ["App::PropertyLinkSub", (doc.getObject("Sketch"), [])]},
    )
    assert events[-1].added_nodes[0].id == "Pocket"
    assert {e.target for e in events[-1].added_edges} == {"Sketch"}
    pocket.Profile = None
    assert events[-1].removed_edges == ["Pocket.Profile>Sketch"]
    doc.getObject("Pad").Label = "Pad (main)"
    assert events[-1].updated_nodes[0].label == "Pad (main)"
    doc.remove("Pocket")
    assert "Pocket" not in source.graph
    n = len(events)
    doc.getObject("Pad").Shape = object()  # geometry: no event
    assert len(events) == n


def test_edits_are_one_undo_transaction(doc, source):
    source.apply(GraphEdit("Pad", {"Reversed": True, "Label": "Pad2"}))
    assert doc.log == ["open Graphkit: set Reversed, Label", "commit", "recompute"]
    assert doc.getObject("Pad").Label == "Pad2" and source.graph.node("Pad").label == "Pad2"


def test_refused_edits_send_nothing(doc, source):
    with pytest.raises(NotSupported, match=r"\['Length'\]"):
        source.apply(GraphEdit("Pad", {"Length": Quantity(1)}))  # expression-bound
    with pytest.raises(KeyError):
        source.apply(GraphEdit("Gone", {"Label": "x"}))
    assert doc.log == []


def test_failing_edit_aborts_the_transaction(doc, source):
    pad = doc.getObject("Pad")

    def boom(*a):
        raise ValueError("bad value")

    pad.__class__ = type("Strict", (pad.__class__,), {"__setattr__": lambda s, n, v: boom()})
    with pytest.raises(ValueError, match="bad value"):
        source.apply(GraphEdit("Pad", {"Reversed": True}))
    assert doc.log == ["open Graphkit: set Reversed", "abort"]


def test_close_stops_following(doc, source):
    source.close()
    doc.add("Late", "App::FeaturePython")
    assert "Late" not in source.graph
