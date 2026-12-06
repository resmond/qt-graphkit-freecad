# qt-graphkit-freecad

A FreeCAD addon: the active document's object graph in a live, editable graph view, built on
[qt-graphkit](https://github.com/resmond/qt-graphkit). **Tools → Object graph (Graphkit)**
(next to Dependency graph) opens a dock:

- nodes are document objects (coloured by module), edges are what they depend on: one per link
  property (`Profile`, `Group`, `AttachmentSupport`, ...) and one per expression reference
  (`Length = Params.len`);
- it follows the document live: new, deleted, relabelled and changed objects, re-linked
  profiles, added or cleared expressions, undo and redo;
- selection works both ways with the tree and 3D view;
- double-click a node for its next neighbours; Query → document / dependencies / dependents;
- the property panel edits plain values (underlined) inside one FreeCAD undo transaction
  ("Graphkit: set Length"); read-only and expression-bound properties are not offered.
  Quantities show exact internal values ("12.345678 mm"), not the rounded display schema.
- right-click a node → Show text: its properties in a read-only viewer beside it, a table per
  property group with the type and notes (bound by an expression, read-only); it follows changes;
- `FreeCADGui.graphkit_dock.gk` is the dock's scripting facade in FreeCAD's Python console.

Status: Phase 3 of qt-graphkit's plan. Checked with FreeCAD 1.1-dev (226841e6cd, PySide6 6.11.3,
Python 3.13).

## Development

```
uv sync && uv run pytest            # document/source logic over fake FreeCAD objects
scripts/dev-install.sh              # NodeGraphQt + Qt.py into FreeCAD's AdditionalPythonPackages,
                                    # qt_graphkit linked from ../qt-graphkit, addon linked into Mod
<freecad>/bin/FreeCADCmd tests_freecad/run.py   # the source against real documents, headless
scripts/gui-check.sh                # the dock in FreeCAD's GUI, offscreen, throwaway profile
scripts/dev-install.sh --uninstall
```

The addon uses FreeCAD's own Python, PySide6 and QtPy; it installs no Qt binding.

License: LGPL-2.1-or-later. See [LICENSE](LICENSE).
