"""The addon in FreeCAD's GUI, end to end (run by scripts/gui-check.sh, offscreen).

Builds a Pad document, opens the dock from its menu command, then checks: the graph, selection
both ways, a panel edit as one undo step, undo followed, a new feature followed live, and a
document switch. Writes PASS/FAIL lines and a screenshot to $GK_OUT.
"""

import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtGui, QtWidgets

OUT = os.environ["GK_OUT"]
results: list[str] = []


def check(name, ok, detail=""):
    results.append(f"{'PASS' if ok else 'FAIL'} {name}{': ' + str(detail) if detail else ''}")


def settle():
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def run():
    sys.path.insert(0, os.path.dirname(__file__))
    from test_headless import pad_doc

    doc = App.newDocument("Demo")
    doc.UndoMode = 1
    pad_doc(App, doc)
    mw = Gui.getMainWindow()
    mw.resize(1600, 1000)
    actions = [a.text() for a in mw.findChildren(QtGui.QAction) if "Graphkit" in a.text()]
    check("menu entry", actions == ["Object graph (Graphkit)"], actions)
    Gui.runCommand("Graphkit_ObjectGraph")
    dock = Gui.graphkit_dock
    gw, gk = dock.graph_widget, dock.gk
    check("one Qt binding", set(dock.bindings.values()) == {"PySide6"}, dock.bindings)
    check(
        "document shown",
        set(gw.graph.nodes) == {"Body", "Sketch", "Pad", "Params"},
        sorted(gw.graph.nodes),
    )
    Gui.Selection.addSelection("Demo", "Pad")
    settle()
    check("FreeCAD selection -> graph", gk.selected == ["Pad"], gk.selected)
    gk.select("Sketch")
    settle()
    names = [o.Name for o in Gui.Selection.getSelection()]
    check("graph selection -> FreeCAD", names == ["Sketch"], names)
    gk.select("Pad")
    settle()
    panel = gw.properties
    panel.item(panel.row_of("Reversed"), 1).setText("true")
    settle()
    pad = doc.getObject("Pad")
    check("panel edit written", pad.Reversed is True)
    check("one undo step", doc.UndoNames[:1] == ["Graphkit: set Reversed"], doc.UndoNames[:2])
    gk.layout()
    settle()
    mw.grab().save(os.path.join(OUT, "freecad-dock.png"))
    doc.undo()
    settle()
    check(
        "undo followed",
        gw.graph.node("Pad").properties["Reversed"] is False
        and dict(panel.rows())["Reversed"] == "False",
    )
    pocket = doc.getObject("Body").newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = doc.getObject("Sketch")
    settle()
    check("new object followed", "Pocket.Profile>Sketch" in gw.graph.edges, sorted(gw.graph.edges))
    App.newDocument("Other")
    settle()
    check("document switch", dock.doc_name == "Other" and len(gw.graph) == 0, dock.doc_name)


def main():
    try:
        run()
    except Exception:  # noqa: BLE001
        results.append("FAIL exception\n" + traceback.format_exc())
    with open(os.path.join(OUT, "gui-check.txt"), "w") as f:
        f.write("\n".join(results) + "\n")
    os._exit(0)
