"""document.py over fake FreeCAD objects."""

from fakes import Quantity, pad_document

from qt_graphkit_freecad import document as d


def test_nodes_carry_type_label_and_plain_values():
    doc = pad_document()
    n = d.node_of(doc.getObject("Pad"))
    assert (n.id, n.type, n.label) == ("Pad", "PartDesign::Pad", "Pad")
    assert n.properties["Length"] == "12.0 mm" and n.properties["Reversed"] is False
    assert n.properties["Profile"] == "Sketch"
    assert "Shape" not in n.properties and "_Body" not in n.properties


def test_edges_from_links_and_expressions():
    g = d.snapshot(pad_document().Objects)
    edges = {(e.source, e.type, e.properties["property"], e.target) for e in g.edges.values()}
    assert edges == {
        ("Sketch", "LINK", "AttachmentSupport", "XY_Plane"),
        ("Pad", "LINK", "Profile", "Sketch"),
        ("Pad", "EXPRESSION", "Length", "Params"),
        ("Body", "LINK", "Group", "Sketch"),
        ("Body", "LINK", "Group", "Pad"),
        ("Body", "LINK", "Tip", "Pad"),
    }  # no edge for the hidden _Body link; "mm" in the expression is no object


def test_expression_refs_by_name_and_label():
    doc = pad_document()
    objs = {o.Name: o for o in doc.Objects}
    by_label = {"My Params": objs["Params"]}
    assert d.expression_refs("<<My Params>>.len + Sketch.x", objs, by_label) == [
        "Params",
        "Sketch",
    ]
    assert d.expression_refs("sin(30 deg) * Pad", objs, by_label) == []  # no "." after Pad


def test_editable():
    pad = pad_document().getObject("Pad")
    assert d.editable(pad, "Label") and d.editable(pad, "Reversed")
    assert not d.editable(pad, "Length")  # bound to an expression
    assert not d.editable(pad, "Length2")  # read-only
    assert not d.editable(pad, "Profile") and not d.editable(pad, "Nope")
    pad.ExpressionEngine = []
    assert d.editable(pad, "Length")  # a quantity: edited as text, e.g. "15 mm"
    assert isinstance(pad.getPropertyByName("Length"), Quantity)


def test_type_registry_colours_by_module():
    reg = d.type_registry(["PartDesign::Pad", "Sketcher::SketchObject", "Foo::Bar"])
    assert reg.node_type("PartDesign::Pad").style == {"color": "#3a6ea5"}
    assert reg.node_type("Foo::Bar").style == {}


class Material:
    def __str__(self):
        return "<Material at 0x5b1f2b838370>"


def test_properties_as_text_for_the_viewer():
    from graphkit_core.model import Node

    doc = pad_document()
    text = d.PropertiesText(doc)
    assert text.state(Node("Pad", "PartDesign::Pad", "Pad")).available
    assert not text.state(Node("Gone", "X", "Gone")).offered  # not an object: no option
    t = text.text(Node("Pad", "PartDesign::Pad", "Pad"))
    lines = t.markdown.splitlines()
    assert lines[:2] == ["**Pad**  ", "`Pad · PartDesign::Pad`"]
    assert "| Label | Pad | String |  |" in lines  # group Base first, as FreeCAD lists it
    assert "| Profile | Sketch | LinkSub |  |" in lines
    assert "| Length | 12.0 mm | Length | = Params.len * 2 + mm |" in lines
    assert "| Length2 | 0.0 mm | Length | read-only |" in lines
    assert "| Shape | - | Part::PartShape |  |" in lines  # listed, not shown
    assert not any("_Body" in line for line in lines)  # hidden link
    assert lines.index("*Base*") < lines.index("*Pad*") and t.lines == len(lines)
    doc.getObject("Pad")._props["ShapeMaterial"] = ["Materials::PropertyMaterial", Material()]
    row = "| ShapeMaterial | - | Materials::Material |  |"
    assert row in text.text(Node("Pad", "PartDesign::Pad", "Pad")).markdown.splitlines()
    body = text.text(Node("Body", "PartDesign::Body", "Body")).markdown
    assert "| Group | Sketch, Pad | LinkList |  |" in body
