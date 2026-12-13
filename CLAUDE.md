# CLAUDE.md - qt-graphkit-freecad

FreeCAD addon for qt-graphkit (Phase 3 of the plan in `../qt-graphkit/docs/plan.md`). Read README.md.

| Path | What | May import |
|---|---|---|
| `qt_graphkit_freecad/document.py` | document objects -> nodes/edges, editability | graphkit_core.model; duck-typed objects only |
| `qt_graphkit_freecad/source.py` | `FreeCADSource` (live, GUI-thread, undo transactions) | graphkit_core.sources; FreeCAD passed in as `app` |
| `qt_graphkit_freecad/dock.py`, `commands.py`, `InitGui.py` | the GUI: dock, Tools menu command | FreeCAD, FreeCADGui, qt_graphkit |
| `tests/` | pytest over `tests/fakes.py` (no FreeCAD, no Qt) | |
| `tests_freecad/` | real FreeCAD: `run.py` (FreeCADCmd), `gui_check.py` (scripts/gui-check.sh) | |

Rules:
- Touch FreeCAD documents only on the GUI thread (`gui_thread=True`); never from a worker.
- Show quantities with `str(q)` (exact, internal units), never `UserString` (user schema, rounds).
- `InitGui.py` runs with separate globals and locals: keep code in real modules, and keep
  objects FreeCAD must not lose (manipulators, timers) referenced from a module.
- Never copy FreeCAD source here; reference `FreeCAD@commit:path`.
- Run `uv run pytest`, `FreeCADCmd tests_freecad/run.py` and `scripts/gui-check.sh` before committing.

## Commands the user would run
Don't give the user a command to copy and paste. Ask with the question dialog (AskUserQuestion): say
in plain words what it does, show the exact command, and offer Yes and No (the dialog adds Other). On
Yes, run exactly that with the Bash tool, its output also in `~/claude-logs/<name>.log`; one command
per question. Only what needs the user's own terminal (a sudo password, an interactive login) is
given as text. A refused or blocked command is not tried again another way.
