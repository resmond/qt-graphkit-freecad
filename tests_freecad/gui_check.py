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
    refused = gk.show_text("Pad")
    settle()
    viewer = gw.sync.viewer("Pad").view if gk.texts_shown == ["Pad"] else None
    text = viewer.doc.toPlainText() if viewer else ""
    check("text viewer shows properties", not refused and "Reversed" in text, refused or text[:80])
    gk.layout()
    settle()
    mw.grab().save(os.path.join(OUT, "freecad-dock.png"))
    gw.sync.node_graph.viewer().zoom_to_nodes([viewer, gw.sync.scene_node("Pad").view])
    settle()
    gw.grab().save(os.path.join(OUT, "freecad-text.png"))
    doc.undo()
    settle()
    after = gw.sync.viewer("Pad").view.doc.toPlainText()
    cells = after.splitlines()  # a table's cells are lines of the plain text
    value = cells[cells.index("Reversed") + 1] if "Reversed" in cells else ""
    check("text viewer follows undo", value == "False", value)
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
