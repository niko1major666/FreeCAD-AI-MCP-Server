"""Enable auto-start for the AI MCP bridge (writes FreeCAD user config)."""
import FreeCAD

prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/FreeCADAIMCP")
prefs.SetBool("AutoStart", True)
print("AUTOSTART", prefs.GetBool("AutoStart", False))
