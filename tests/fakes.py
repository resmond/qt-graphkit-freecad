"""Just enough of FreeCAD's document API for document.py and source.py."""

from __future__ import annotations


class Quantity:
    def __init__(self, value, unit="mm"):
        self.Value, self.Unit = float(value), unit
        self.UserString = f"{value} {unit} (in the user's schema)"

    def __str__(self):
        return f"{self.Value} {self.Unit}"


class FakeObj:
    def __init__(self, doc, name, type_id, label=None, props=None, modes=None, groups=None):
        self.Document, self.Name, self.TypeId = doc, name, type_id
        self.Label = label or name
        self._props = dict(props or {})  # name -> [type id, value]
        self._modes = dict(modes or {})
        self._groups = dict(groups or {})  # name -> property group (default "Base")
        self.ExpressionEngine: list[tuple[str, str]] = []

    @property
    def PropertiesList(self):  # noqa: N802
        return ["Label", *self._props]

    def getTypeIdOfProperty(self, p):  # noqa: N802
        return "App::PropertyString" if p == "Label" else self._props[p][0]

    def getPropertyByName(self, p):  # noqa: N802
        return self.Label if p == "Label" else self._props[p][1]

    def getEditorMode(self, p):  # noqa: N802
        return self._modes.get(p, [])

    def getGroupOfProperty(self, p):  # noqa: N802
        return self._groups.get(p, "Base")

    @property
    def OutList(self):  # noqa: N802
        out = []
        for type_id, value in self._props.values():
            if type_id.startswith("App::PropertyLink"):
                from qt_graphkit_freecad.document import link_targets

                out += link_targets(value)
        for _path, expr in self.ExpressionEngine:
            out += [o for o in self.Document.Objects if o.Name in expr or f"<<{o.Label}>>" in expr]
        return out

    def __setattr__(self, name, value):
        props = self.__dict__.get("_props")
        if props is not None and name in props:
            props[name][1] = value
            self.Document.changed(self, name)
        else:
            super().__setattr__(name, value)
            if name == "Label" and "_props" in self.__dict__:
                self.Document.changed(self, "Label")


class FakeDoc:
    def __init__(self, name="Doc", label="Unnamed"):
        self.Name, self.Label = name, label
        self.Objects: list[FakeObj] = []
        self.log: list[str] = []
        self.observers: list = []

    def add(self, name, type_id, **kwargs) -> FakeObj:
        obj = FakeObj(self, name, type_id, **kwargs)
        self.Objects.append(obj)
        for o in self.observers:
            o.slotCreatedObject(obj)
        return obj

    def remove(self, name):
        obj = self.getObject(name)
        for o in self.observers:
            o.slotDeletedObject(obj)
        self.Objects.remove(obj)

    def changed(self, obj, prop):
        for o in self.observers:
            o.slotChangedObject(obj, prop)

    def getObject(self, name):  # noqa: N802
        return next((o for o in self.Objects if o.Name == name), None)

    def openTransaction(self, name):  # noqa: N802
        self.log.append(f"open {name}")

    def commitTransaction(self):  # noqa: N802
        self.log.append("commit")

    def abortTransaction(self):  # noqa: N802
        self.log.append("abort")

    def recompute(self):
        self.log.append("recompute")


class FakeApp:
    def __init__(self, doc):
        self.doc = doc

    def addDocumentObserver(self, o):  # noqa: N802
        self.doc.observers.append(o)

    def removeDocumentObserver(self, o):  # noqa: N802
        self.doc.observers.remove(o)


def pad_document():
    """Body > Sketch, Pad (Profile -> Sketch, Length = Params.len), Params; one origin plane."""
    doc = FakeDoc()
    plane = doc.add("XY_Plane", "App::Plane", label="XY-plane")
    sketch = doc.add(
        "Sketch",
        "Sketcher::SketchObject",
        props={"AttachmentSupport": ["App::PropertyLinkSubList", [(plane, [""])]]},
    )
    doc.add("Params", "Spreadsheet::Sheet")
    pad = doc.add(
        "Pad",
        "PartDesign::Pad",
        props={
            "Profile": ["App::PropertyLinkSub", (sketch, [])],
            "Length": ["App::PropertyLength", Quantity(12)],
            "Reversed": ["App::PropertyBool", False],
            "Length2": ["App::PropertyLength", Quantity(0)],
            "_Body": ["App::PropertyLinkHidden", None],
            "Shape": ["Part::PropertyPartShape", object()],
        },
        modes={"Length2": ["ReadOnly"]},
        groups={"Profile": "Pad", "Length": "Pad", "Reversed": "Pad", "Length2": "Pad"},
    )
    pad.ExpressionEngine = [("Length", "Params.len * 2 + mm")]
    body = doc.add(
        "Body",
        "PartDesign::Body",
        props={
            "Group": ["App::PropertyLinkList", [sketch, pad]],
            "Tip": ["App::PropertyLink", pad],
        },
    )
    pad._props["_Body"][1] = body
    return doc
