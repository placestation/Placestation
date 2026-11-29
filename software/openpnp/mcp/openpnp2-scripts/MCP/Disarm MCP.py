from java.lang import System
from javax.swing import JOptionPane
System.clearProperty("placestation.mcp.armedUntil")
JOptionPane.showMessageDialog(None, "MCP disarmed. Claude can only read status and images now.")
