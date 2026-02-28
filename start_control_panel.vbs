Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
scriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)
pythonExe = scriptDir & "\venv\Scripts\python.exe"
scriptPath = scriptDir & "\control_panel.py"
WshShell.CurrentDirectory = scriptDir
' 使用绝对路径，0=隐藏控制台
WshShell.Run """" & pythonExe & """ """ & scriptPath & """", 0, False
