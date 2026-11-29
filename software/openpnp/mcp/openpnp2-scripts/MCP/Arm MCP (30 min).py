# Lets Claude (through the MCP bridge) run machine-moving code for the next 30 minutes.
from java.lang import System
from javax.swing import JOptionPane
System.setProperty("placestation.mcp.armedUntil", str(System.currentTimeMillis() + 30 * 60 * 1000))
JOptionPane.showMessageDialog(None, "MCP armed for 30 minutes.\nKeep the E-stop within reach.\nUse Scripts > MCP > Disarm MCP to stop earlier.")
