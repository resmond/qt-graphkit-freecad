"""``FreeCADSource``: one FreeCAD document as a live, editable ``GraphSource``.

The source keeps a model graph of the document (``document.snapshot``) and a document observer
keeps it current: created and deleted objects, relabels, property changes, changed links and
expressions. Queries run on that graph (``InMemorySource``), so expanding is instant; its change
events are the source's ``subscribe`` events. Edits go into FreeCAD inside an undo transaction
("Graphkit: set Length"), so Ctrl+Z in FreeCAD undoes them, then the document is recomputed.

FreeCAD documents must only be touched from the GUI (main) thread: the description says
``gui_thread=True`` and the widget calls this source inline. ``app`` is the ``FreeCAD`` module,
passed in so the module imports nothing from FreeCAD itself.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from graphkit_core.model import Node, Subgraph
from graphkit_core.sources import (
    Capability,
    GraphEdit,
    GraphQuery,
    InMemorySource,
    NotSupported,
    QuerySpec,
    SourceDescription,
)
from graphkit_core.sources.protocol import ANY

from qt_graphkit_freecad import document as d

DEEP = 64  # "all the way" for dependency queries

QUERIES = (
    QuerySpec(
        "document",
        "Document (without origin features)",
        (),
        "Every object but the origin axes and planes of Bodies.",
    ),
    QuerySpec("everything", "Document (everything)", (), "Every object."),
    QuerySpec(
        "object",
        "Object and neighbours",
        ("name",),
        "An object (Name or Label) and the objects it links to or is linked from.",
    ),
    QuerySpec("dependencies", "Depends on", ("name",), "An object and everything it depends on."),
    QuerySpec(
        "dependents",
        "Depended on by",
        ("name",),
        "An object and everything that depends on it (what a change to it recomputes).",
    ),
)


class _Observer:
    """FreeCAD calls these on the GUI thread (``App.addDocumentObserver``)."""

    def __init__(self, source: FreeCADSource) -> None:
        self.source = source

    def _mine(self, obj: Any) -> bool:
        try:
            return obj.Document.Name == self.source.doc_name
        except Exception:  # noqa: BLE001 - an object being torn down
            return False

    def slotCreatedObject(self, obj):  # noqa: N802 - FreeCAD's names
        if self._mine(obj):
            self.source._created(obj)

    def slotDeletedObject(self, obj):  # noqa: N802
        if self._mine(obj):
            self.source._deleted(obj.Name)

    def slotChangedObject(self, obj, prop):  # noqa: N802
        if self._mine(obj):
            self.source._changed(obj, prop)

    def slotDeletedDocument(self, doc):  # noqa: N802
        if doc.Name == self.source.doc_name:
            self.source.close()


class FreeCADSource:
    def __init__(self, doc: Any, app: Any) -> None:
        self.doc, self.app = doc, app
        self.doc_name = doc.Name
        self.graph = d.snapshot(doc.Objects)
        types = d.type_registry(o.TypeId for o in doc.Objects)
        self._memory = InMemorySource(self.graph, types, name=f"FreeCAD: {doc.Label}")
        base = self._memory.describe()
        self._description = replace(
            base,
            capabilities=Capability.QUERY | Capability.SUBSCRIBE | Capability.APPLY,
            queries=QUERIES,
            editable={ANY: {ANY}},
            node_editable=self._node_editable,
            gui_thread=True,
        )
        self._observer: _Observer | None = _Observer(self)
        app.addDocumentObserver(self._observer)

    def close(self) -> None:
        if self._observer is not None:
            self.app.removeDocumentObserver(self._observer)
            self._observer = None

    # ---- protocol ----------------------------------------------------------------------
    def describe(self) -> SourceDescription:
        return self._description

    def subscribe(self, listener):
        return self.graph.subscribe(listener)

    def query(self, q: GraphQuery) -> Subgraph:
        if q.named is None:
            return self._memory.query(q)
        if q.named in ("document", "everything"):
            nodes = [
                n
                for n in self.graph.nodes.values()
                if q.named == "everything" or n.type not in d.ORIGIN_TYPES
            ]
            picked = {n.id for n in nodes[: q.limit]}
            edges = tuple(
                e for e in self.graph.edges.values() if e.source in picked and e.target in picked
            )
            truncated = len(nodes) > q.limit
            note = f"limit {q.limit} reached; {len(nodes)} objects" if truncated else ""
            return Subgraph(
                tuple(self.graph.node(i) for i in picked), edges, truncated, note, len(nodes)
            )
        spec = self._description.query_spec(q.named)
        missing = [p for p in spec.params if p not in q.params]
        if missing:
            raise ValueError(f"query {q.named!r} needs {missing}")
        seed = self._find(q.params["name"])
        depth, direction = {
            "object": (1, "both"),
            "dependencies": (DEEP, "out"),
            "dependents": (DEEP, "in"),
        }[q.named]
        return self._memory.query(
            GraphQuery(
                seeds=(seed,), depth=depth, direction=direction, limit=q.limit, shown=q.shown
            )
        )

    def apply(self, edit: GraphEdit) -> None:
        obj = self.doc.getObject(edit.node_id)
        if obj is None:
            raise KeyError(f"{edit.node_id!r} is not in {self.doc.Label}")
        refused = sorted(p for p in edit.properties if not d.editable(obj, p))
        if refused:
            raise NotSupported(f"{obj.Label}: {refused} cannot be edited here")
        self.doc.openTransaction(f"Graphkit: set {', '.join(edit.properties)}")
        try:
            for prop, value in edit.properties.items():
                setattr(obj, prop, value)
        except Exception:
            self.doc.abortTransaction()
            raise
        self.doc.commitTransaction()
        self.doc.recompute()

    # ---- internals ---------------------------------------------------------------------
    def _find(self, name: str) -> str:
        if name in self.graph:
            return name
        by_label = [n.id for n in self.graph.nodes.values() if n.label == name]
        if not by_label:
            raise KeyError(f"no object named or labelled {name!r} in {self.doc.Label}")
        return by_label[0]

    def _node_editable(self, node: Node, prop: str) -> bool:
        obj = self.doc.getObject(node.id)
        return obj is not None and d.editable(obj, prop)

    def _created(self, obj) -> None:
        with self.graph.batch():
            self.graph.add_node(d.node_of(obj))
            self._refresh_edges(obj)

    def _deleted(self, name: str) -> None:
        if name in self.graph:
            self.graph.remove_node(name)

    def _changed(self, obj, prop: str) -> None:
        if obj.Name not in self.graph:
            return  # FreeCAD reports a new object's first properties before it is "created"
        try:
            type_id = obj.getTypeIdOfProperty(prop)
        except Exception:  # noqa: BLE001 - e.g. a property being removed
            type_id = ""
        with self.graph.batch():
            if d.is_link_type(type_id) or prop == "ExpressionEngine":
                self._refresh_edges(obj)
            if prop == "Label" or type_id not in d.SKIP_TYPES:
                node = d.node_of(obj)
                if self.graph.node(obj.Name) != node:
                    self.graph.add_node(node)

    def _refresh_edges(self, obj) -> None:
        wanted = {e.id: e for e in d.edges_of(obj) if e.target in self.graph}
        current = {e.id for e in self.graph.edges_of(obj.Name, "out")}
        for edge_id in current - set(wanted):
            self.graph.remove_edge(edge_id)
        for edge_id, e in wanted.items():
            if self.graph.edges.get(edge_id) != e:
                self.graph.add_edge(e)
