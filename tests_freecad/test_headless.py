"""FreeCADSource against real FreeCAD documents (headless, FreeCADCmd)."""

from graphkit_core.sources import GraphEdit, GraphQuery, NotSupported

from qt_graphkit_freecad.source import FreeCADSource


def pad_doc(App, doc):
    import Part

    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    pts = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    for a, b in zip(pts, pts[1:], strict=False):
        sketch.addGeometry(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    params = doc.addObject("Spreadsheet::Sheet", "Params")
    params.set("A1", "12")
    params.setAlias("A1", "len")
    pad.setExpression("Length", "Params.len")
    doc.recompute()
    return body, sketch, pad, params


def edge_set(source):
    return {
        (e.source, e.type, e.properties["property"], e.target) for e in source.graph.edges.values()
    }


def test_graph_of_a_pad(App, doc):
    pad_doc(App, doc)
    s = FreeCADSource(doc, App)
    try:
        edges = edge_set(s)
        assert ("Pad", "LINK", "Profile", "Sketch") in edges, edges
        assert ("Pad", "EXPRESSION", "Length", "Params") in edges, edges
        assert ("Sketch", "LINK", "AttachmentSupport", "XY_Plane") in edges, edges
        assert ("Body", "LINK", "Group", "Pad") in edges and ("Body", "LINK", "Tip", "Pad") in edges
        assert not any(p == "_Body" for _, _, p, _ in edges)
        pad = s.graph.node("Pad")
        assert pad.type == "PartDesign::Pad" and pad.properties["Length"] == "12.0 mm", pad
        shown = {n.id for n in s.query(GraphQuery(named="document")).nodes}
        assert shown >= {"Body", "Sketch", "Pad", "Params"} and "XY_Plane" not in shown
        deps = {
            n.id for n in s.query(GraphQuery(named="dependents", params={"name": "Params"})).nodes
        }
        assert {"Params", "Pad", "Body"} <= deps, deps
    finally:
        s.close()


def test_live_changes_follow_the_document(App, doc):
    body, sketch, pad, params = pad_doc(App, doc)
    s = FreeCADSource(doc, App)
    events = []
    s.subscribe(events.append)
    try:
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = sketch
        assert "Pocket" in s.graph and ("Pocket", "LINK", "Profile", "Sketch") in edge_set(s)
        assert ("Body", "LINK", "Group", "Pocket") in edge_set(s)
        pad.Label = "Main pad"
        assert s.graph.node("Pad").label == "Main pad"
        pad.setExpression("Length", None)
        assert ("Pad", "EXPRESSION", "Length", "Params") not in edge_set(s)
        body.removeObject(pocket)
        doc.removeObject("Pocket")
        assert "Pocket" not in s.graph
        assert events, "no change events"
    finally:
        s.close()


def test_edits_go_through_undo(App, doc):
    _, _, pad, _ = pad_doc(App, doc)
    doc.UndoMode = 1
    s = FreeCADSource(doc, App)
    try:
        assert not s.describe().can_edit_node(s.graph.node("Pad"), "Length")  # expression
        try:
            s.apply(GraphEdit("Pad", {"Length": "15 mm"}))
            raise AssertionError("expression-bound Length was written")
        except NotSupported:
            pass
        pad.setExpression("Length", None)
        doc.recompute()
        s.apply(GraphEdit("Pad", {"Length": "15 mm", "Reversed": True}))
        assert abs(pad.Length.Value - 15) < 1e-9 and pad.Reversed
        assert s.graph.node("Pad").properties["Length"] == "15.0 mm"
        assert doc.UndoNames[0] == "Graphkit: set Length, Reversed", doc.UndoNames
        doc.undo()
        assert abs(pad.Length.Value - 12) < 1e-9 and not pad.Reversed
        assert s.graph.node("Pad").properties["Reversed"] is False  # the undo was followed
    finally:
        s.close()


def test_properties_as_text(App, doc):
    from graphkit_core.model import Node

    from qt_graphkit_freecad.document import PropertiesText

    _, _, pad, _ = pad_doc(App, doc)
    t = PropertiesText(doc).text(Node("Pad", pad.TypeId, pad.Label))
    lines = t.markdown.splitlines()
    assert any(line.startswith("| Length | 12") and "= Params.len" in line for line in lines), lines
    assert any(line.startswith("| Profile | Sketch") for line in lines), lines
    assert "*Pad*" in lines and "*Base*" in lines, lines
    assert not any(line.startswith("| _Body") for line in lines), lines
