"""A FreeCAD document as a graph: pure Python over duck-typed document objects, so it is
unit-tested without FreeCAD (``tests/``) and checked against the real thing (``tests_freecad/``).

Nodes are document objects: id ``Name`` (unique and fixed in a document), type ``TypeId``,
text ``Label``, and their displayable property values. Edges point from an object to what it
depends on, one per reason:

  LINK        a link property (``Profile``, ``Group``, ``AttachmentSupport``, ...): the edge's
              ``property`` names it. Hidden link types (``_Body``) are internal and skipped.
  EXPRESSION  an expression (``Length = Params.len``): ``property`` and ``expression``. A name
              or ``<<label>>`` in the expression counts only if that object is also in the
              object's ``OutList`` (FreeCAD's own dependency list), so unit names or functions
              that look like object names never make edges.

Only ``Name``, ``Label``, ``TypeId``, ``PropertiesList``, ``getTypeIdOfProperty``,
``getPropertyByName``, ``getEditorMode``, ``ExpressionEngine`` and ``OutList`` are used, and
``getGroupOfProperty`` for the text viewer.

``PropertiesText`` gives the read-only text viewer (graphkit-core ``node_text``) an object's
properties as Markdown tables, one per property group: value, short type and notes (bound by
an expression, read-only). Links show the target's label and name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.node_text import (
    AVAILABLE,
    NONE,
    NodeText,
    TextState,
    TextUnavailable,
    table_markdown,
)

LINK, EXPRESSION = "LINK", "EXPRESSION"
EDGE_TYPES = (EdgeType(LINK, "link"), EdgeType(EXPRESSION, "expression", style={"dash": True}))

# Values never shown: geometry, Python objects, internal bookkeeping.
SKIP_TYPES = frozenset(
    {
        "App::PropertyExpressionEngine",
        "App::PropertyPythonObject",
        "App::PropertyMap",
        "App::PropertyFileIncluded",
        "App::PropertyXLink",  # cross-document: not followed yet
        "Part::PropertyPartShape",
        "Part::PropertyGeometryList",
        "Part::PropertyShapeHistory",
        "Part::PropertyFilletEdges",
        "Sketcher::PropertyConstraintList",
        "Mesh::PropertyMeshKernel",
        "Points::PropertyPointKernel",
        "Spreadsheet::PropertySheet",
        "Spreadsheet::PropertyColumnWidths",
        "Spreadsheet::PropertyRowHeights",
    }
)
EDITABLE_TYPES = frozenset(
    {
        "App::PropertyBool",
        "App::PropertyInteger",
        "App::PropertyIntegerConstraint",
        "App::PropertyPercent",
        "App::PropertyFloat",
        "App::PropertyFloatConstraint",
        "App::PropertyPrecision",
        "App::PropertyString",
        "App::PropertyEnumeration",
    }
)
# Origin features clutter every Body; the "document" query leaves them out.
ORIGIN_TYPES = frozenset({"App::Origin", "App::Line", "App::Plane", "App::Point"})

MODULE_COLORS = {
    "PartDesign": "#3a6ea5",
    "Sketcher": "#c07a2a",
    "Part": "#2a8a8a",
    "Spreadsheet": "#5a8a3a",
    "App": "#6a6a6a",
    "Draft": "#8a5a9a",
    "CAM": "#a04040",
}
MAX_LIST, MAX_CHARS = 8, 200


def is_link_type(type_id: str) -> bool:
    return type_id.startswith("App::PropertyLink") and "Hidden" not in type_id


def module_of(type_id: str) -> str:
    return type_id.split("::", 1)[0]


def node_type(type_id: str) -> NodeType:
    color = MODULE_COLORS.get(module_of(type_id))
    return NodeType(type_id, style={"color": color} if color else {})


def type_registry(type_ids: Iterable[str]) -> TypeRegistry:
    return TypeRegistry([node_type(t) for t in sorted(set(type_ids))], EDGE_TYPES)


def link_targets(value: Any) -> list[Any]:
    """Objects in a link property's value: obj, (obj, subs), or lists of either."""
    if value is None:
        return []
    if isinstance(value, list | tuple):
        if (
            len(value) == 2
            and isinstance(value[1], list | tuple | str)
            and hasattr(value[0], "Name")
        ):
            return [value[0]]  # (obj, subelements)
        out = []
        for v in value:
            out += link_targets(v)
        return out
    return [value] if hasattr(value, "Name") else []


def is_quantity(value: Any) -> bool:
    return hasattr(value, "Value") and hasattr(value, "Unit")


def _simple(value: Any) -> Any:
    if is_quantity(value):
        # Exact, in internal units ("12.345678 mm", "3.5 deg"), and it writes back exactly.
        # Not UserString: that follows the user's unit schema and may round (12 mm -> 1/2").
        return str(value)
    if isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, list | tuple):
        items = [_simple(v) for v in value[:MAX_LIST]]
        if len(value) > MAX_LIST:
            items.append(f"... {len(value) - MAX_LIST} more")
        return items
    text = str(value)
    return text[:MAX_CHARS] + "..." if len(text) > MAX_CHARS else text


def display_properties(obj: Any) -> dict[str, Any]:
    """Property name -> a plain value for the panel (links as object names)."""
    out: dict[str, Any] = {}
    for prop in obj.PropertiesList:
        try:
            type_id = obj.getTypeIdOfProperty(prop)
            if type_id in SKIP_TYPES or "Hidden" in obj.getEditorMode(prop):
                continue
            if type_id.startswith("App::PropertyLink") and not is_link_type(type_id):
                continue  # hidden links (_Body, ...) are internal
            value = obj.getPropertyByName(prop)
        except Exception:  # noqa: BLE001 - a property FreeCAD cannot read is not shown
            continue
        if is_link_type(type_id):
            names = [t.Name for t in link_targets(value)]
            out[prop] = names if isinstance(value, list) else (names[0] if names else "")
        else:
            out[prop] = _simple(value)
    return out


def node_of(obj: Any) -> Node:
    return Node(obj.Name, obj.TypeId, obj.Label, display_properties(obj))


def expression_bound(obj: Any) -> set[str]:
    return {path for path, _expr in (obj.ExpressionEngine or [])}


_NAME_REF = re.compile(r"(?<![\w.<])([A-Za-z_][A-Za-z0-9_]*)\s*\.")
_LABEL_REF = re.compile(r"<<(.+?)>>")


def expression_refs(expr: str, by_name: dict[str, Any], by_label: dict[str, Any]) -> list[str]:
    """Names of objects an expression refers to (by Name or <<Label>>), in order."""
    found: list[str] = []
    for m in _LABEL_REF.finditer(expr):
        if m.group(1) in by_label:
            found.append(by_label[m.group(1)].Name)
    for m in _NAME_REF.finditer(expr):
        if m.group(1) in by_name:
            found.append(m.group(1))
    return list(dict.fromkeys(found))


def edges_of(obj: Any) -> list[Edge]:
    """``obj``'s outgoing edges: link properties and expressions."""
    edges: list[Edge] = []
    for prop in obj.PropertiesList:
        try:
            type_id = obj.getTypeIdOfProperty(prop)
            if not is_link_type(type_id):
                continue
            targets = link_targets(obj.getPropertyByName(prop))
        except Exception:  # noqa: BLE001
            continue
        for t in dict.fromkeys(x.Name for x in targets):
            if t != obj.Name:
                edges.append(Edge(f"{obj.Name}.{prop}>{t}", LINK, obj.Name, t, {"property": prop}))
    out_list = list(obj.OutList or [])
    by_name = {o.Name: o for o in out_list}
    by_label = {o.Label: o for o in out_list}
    for path, expr in obj.ExpressionEngine or []:
        for t in expression_refs(expr, by_name, by_label):
            if t != obj.Name:
                props = {"property": path, "expression": expr}
                edges.append(Edge(f"{obj.Name}.{path}~>{t}", EXPRESSION, obj.Name, t, props))
    return edges


def editable(obj: Any, prop: str) -> bool:
    """May the view offer ``prop`` for editing? Label always; otherwise a plain or quantity
    value that is neither read-only, hidden nor bound to an expression. Quantities are edited
    as text with a unit ("15 mm"), which FreeCAD parses."""
    if prop == "Label":
        return True
    try:
        if prop not in obj.PropertiesList:
            return False
        mode = obj.getEditorMode(prop)
        if "ReadOnly" in mode or "Hidden" in mode or prop in expression_bound(obj):
            return False
        type_id = obj.getTypeIdOfProperty(prop)
        return type_id in EDITABLE_TYPES or is_quantity(obj.getPropertyByName(prop))
    except Exception:  # noqa: BLE001
        return False


def snapshot(objects: Iterable[Any]) -> Graph:
    """The whole document as a model graph (edges whose target is missing are skipped)."""
    objects = list(objects)
    g = Graph()
    with g.batch():
        for obj in objects:
            g.add_node(node_of(obj))
        for obj in objects:
            for e in edges_of(obj):
                if e.target in g:
                    g.add_edge(e)
    return g


# ---- the text viewer: an object's properties as tables ----------------------------------
COLUMNS = ("Property", "Value", "Type", "Notes")
NOT_SHOWN = "-"  # geometry, Python objects and the like: listed, value not shown
_OBJECT_REPR = re.compile(r"<[^<>]* at 0x[0-9a-fA-F]+>")


def short_type(type_id: str) -> str:
    """``App::PropertyLength`` -> ``Length``; other modules keep theirs (``Part::...Shape``)."""
    module, _, name = type_id.partition("::")
    name = name.removeprefix("Property") or name
    return name if module == "App" else f"{module}::{name}"


def _label_of(target: Any) -> str:
    name, label = getattr(target, "Name", "?"), getattr(target, "Label", "")
    return f"{label} ({name})" if label and label != name else name


def property_rows(obj: Any) -> list[tuple[str, list[tuple[str, str, str, str]]]]:
    """(group, rows) in the order FreeCAD lists the properties; hidden ones left out."""
    bound = dict(obj.ExpressionEngine or [])
    groups: dict[str, list[tuple[str, str, str, str]]] = {}
    for prop in obj.PropertiesList:
        try:
            type_id = obj.getTypeIdOfProperty(prop)
            mode = obj.getEditorMode(prop)
            if "Hidden" in mode or (
                type_id.startswith("App::PropertyLink") and not is_link_type(type_id)
            ):
                continue
            group_of = getattr(obj, "getGroupOfProperty", None)
            group = (group_of(prop) if group_of else "") or "Base"
            if type_id in SKIP_TYPES:
                value = NOT_SHOWN
            elif is_link_type(type_id):
                value = ", ".join(_label_of(x) for x in link_targets(obj.getPropertyByName(prop)))
            else:
                v = _simple(obj.getPropertyByName(prop))
                value = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
                if _OBJECT_REPR.fullmatch(value):  # "<Material at 0x...>": says nothing
                    value = NOT_SHOWN
        except Exception:  # noqa: BLE001 - a property FreeCAD cannot read is not shown
            continue
        notes = []
        if prop in bound:
            notes.append(f"= {bound[prop]}")
        if "ReadOnly" in mode:
            notes.append("read-only")
        groups.setdefault(group, []).append((prop, value, short_type(type_id), "; ".join(notes)))
    return list(groups.items())


class PropertiesText:
    """Built text for the text viewer: a document object's properties (node id = object Name).
    Read on the GUI thread, like everything that touches the document."""

    def __init__(self, doc: Any) -> None:
        self.doc = doc

    def state(self, node: Node) -> TextState:
        return AVAILABLE if self.doc.getObject(node.id) is not None else NONE

    def text(self, node: Node) -> NodeText:
        obj = self.doc.getObject(node.id)
        if obj is None:
            raise TextUnavailable(f"{node.id}: not in the document")
        where = f"{obj.Name} · {obj.TypeId}"
        md, lines = table_markdown(obj.Label, COLUMNS, property_rows(obj), where)
        return NodeText(node.id, obj.Label, md, lines, where)
