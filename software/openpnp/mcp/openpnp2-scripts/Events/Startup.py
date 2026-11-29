# Loads the PlaceStation MCP bridge (~/.openpnp2/mcp/bridge.py) into its own Python
# module, so its functions keep working when OpenPnP later runs other scripts on the
# same script engine with fresh bindings.
import imp, sys
from java.io import File
from org.openpnp.model import Configuration

_p = File(Configuration.get().getConfigurationDirectory(), "mcp/bridge.py").getAbsolutePath()
_mod = imp.new_module("placestation_mcp_bridge")
_mod.__file__ = _p
sys.modules["placestation_mcp_bridge"] = _mod
exec(compile(open(_p).read(), _p, "exec"), _mod.__dict__)
