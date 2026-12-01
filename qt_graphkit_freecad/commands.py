"""FreeCAD command and menu entry: Tools > Object graph (Graphkit), next to Dependency graph."""

from __future__ import annotations

import FreeCADGui as Gui

COMMAND = "Graphkit_ObjectGraph"


class ObjectGraphCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD's names
        return {
            "MenuText": "Object graph (Graphkit)",
            "ToolTip": "Show the active document's objects and their links in a live graph "
            "view (qt-graphkit): expand, select, edit properties with undo.",
        }

    def IsActive(self):  # noqa: N802
        return True

    def Activated(self):  # noqa: N802
        from qt_graphkit_freecad import dock

        dock.toggle()


class _Manipulator:
    def modifyMenuBar(self):  # noqa: N802
        return [{"insert": COMMAND, "menuItem": "Std_DependencyGraph", "after": ""}]


_manipulator: _Manipulator | None = None  # kept alive here (InitGui's namespace is not)


def register() -> None:
    global _manipulator
    Gui.addCommand(COMMAND, ObjectGraphCommand())
    if _manipulator is None:
        _manipulator = _Manipulator()
        Gui.addWorkbenchManipulator(_manipulator)
