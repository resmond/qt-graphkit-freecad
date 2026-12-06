"""The Graphkit dock in FreeCAD's main window: the active document's object graph.

- follows the active document (a new FreeCADSource each time it changes);
- selection both ways: picking nodes selects the objects in FreeCAD, and FreeCAD's selection
  (tree, 3D view) selects the nodes;
- double-click expands, the property panel edits (inside an undo transaction), and live
  changes from FreeCAD appear as they happen;
- the console names ``gk`` (the dock's Graphkit) in FreeCAD's Python console:
  ``FreeCADGui.graphkit_dock.gk``.
"""

from __future__ import annotations

import contextlib
import io

import FreeCAD as App
import FreeCADGui as Gui

# qt_graphkit._qt first: it settles QtPy and Qt.py on FreeCAD's PySide6 before NodeGraphQt loads.
from qt_graphkit import _qt  # noqa: I001
from qt_graphkit._qt import QtCore, QtWidgets

from qt_graphkit_freecad import document as d  # no Qt
from qt_graphkit_freecad.source import FreeCADSource  # no Qt

# Loading NodeGraphQt makes Qt.py import every Qt module; in some FreeCAD environments a few
# (QtMultimedia, QtSensors) fail to load and Qt.py prints a warning for each, which FreeCAD shows
# as errors in the Report view. They are harmless here, so they go to FreeCAD's log instead.
_stderr = io.StringIO()
with contextlib.redirect_stderr(_stderr):
    from qt_graphkit.api import Graphkit
    from qt_graphkit.widgets import GraphWidget
for _line in _stderr.getvalue().splitlines():
    App.Console.PrintLog(f"qt-graphkit-freecad (import): {_line}\n")


OBJECT_NAME = "GraphkitDock"


class _AppObserver:
    def __init__(self, dock: GraphDock) -> None:
        self.dock = dock

    def slotActivateDocument(self, doc):  # noqa: N802 - FreeCAD's names
        self.dock.show_document(doc)

    def slotDeletedDocument(self, doc):  # noqa: N802
        if self.dock.doc_name == doc.Name:
            QtCore.QTimer.singleShot(0, lambda: self.dock.show_document(App.ActiveDocument))


class _SelectionObserver:
    def __init__(self, dock: GraphDock) -> None:
        self.dock = dock

    def addSelection(self, doc, obj, sub, pos):  # noqa: N802
        self.dock.selection_from_freecad()

    def removeSelection(self, doc, obj, sub):  # noqa: N802
        self.dock.selection_from_freecad()

    def setSelection(self, doc):  # noqa: N802
        self.dock.selection_from_freecad()

    def clearSelection(self, doc):  # noqa: N802
        self.dock.selection_from_freecad()


class GraphDock(QtWidgets.QDockWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__("Object graph", parent)
        self.setObjectName(OBJECT_NAME)
        self.graph_widget = GraphWidget()
        self.gk = Graphkit(widget=self.graph_widget)
        self.setWidget(self.graph_widget)
        split = self.graph_widget.findChild(QtWidgets.QSplitter)
        if split is not None:
            split.setSizes([560, 280])  # a dock is narrow: give the property panel room
        self.source: FreeCADSource | None = None
        self.doc_name: str | None = None
        self._syncing = False
        self.bindings = _qt.check_bindings()
        self.graph_widget.selection_changed.connect(self.selection_to_freecad)
        self._app_observer = _AppObserver(self)
        self._selection_observer = _SelectionObserver(self)
        App.addDocumentObserver(self._app_observer)
        Gui.Selection.addObserver(self._selection_observer)
        self.show_document(App.ActiveDocument)

    def close_dock(self) -> None:
        App.removeDocumentObserver(self._app_observer)
        Gui.Selection.removeObserver(self._selection_observer)
        if self.source is not None:
            self.source.close()

    # ---- document ----------------------------------------------------------------------
    def show_document(self, doc) -> None:
        if doc is not None and doc.Name == self.doc_name:
            return
        if self.source is not None:
            self.source.close()
            self.source = None
        self.doc_name = doc.Name if doc is not None else None
        if doc is None:
            self.graph_widget.graph.clear()
            self.graph_widget.status.setText("no document")
            return
        self.source = FreeCADSource(doc, App)
        self.gk.open(self.source, d.PropertiesText(doc))  # text viewer: object properties
        self.gk.query("document")
        self.gk.layout()
        self.selection_from_freecad()

    # ---- selection, both ways ----------------------------------------------------------
    def selection_to_freecad(self, ids: list[str]) -> None:
        if self._syncing or self.doc_name is None:
            return
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            for name in ids:
                Gui.Selection.addSelection(self.doc_name, name)
        finally:
            self._syncing = False

    def selection_from_freecad(self) -> None:
        if self._syncing or self.doc_name is None:
            return
        names = [o.Name for o in Gui.Selection.getSelection(self.doc_name)]
        self._syncing = True
        try:
            self.gk.select(*[n for n in names if n in self.gk.graph])
        finally:
            self._syncing = False


def toggle() -> GraphDock:
    """Show the dock (creating it on first use) or hide it."""
    mw = Gui.getMainWindow()
    dock = getattr(Gui, "graphkit_dock", None)
    if dock is None:
        dock = GraphDock(mw)
        mw.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, dock)
        Gui.graphkit_dock = dock
        dock.show()
    else:
        dock.setVisible(not dock.isVisible())
    return dock
