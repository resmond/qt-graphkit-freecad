# qt-graphkit-freecad: FreeCAD runs this file at GUI start-up (addon layout, package.xml).
import FreeCAD as App

try:
    from qt_graphkit_freecad import commands

    commands.register()
except Exception as exc:  # noqa: BLE001 - never break FreeCAD's start-up
    App.Console.PrintWarning(f"qt-graphkit-freecad not loaded: {type(exc).__name__}: {exc}\n")
