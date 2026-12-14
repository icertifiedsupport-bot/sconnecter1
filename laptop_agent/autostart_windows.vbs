' Silent launcher for S.Connector Laptop Agent (no console window)
Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

strDir = objFSO.GetParentFolderName(WScript.ScriptFullName)
strPython = "pythonw"

' Prefer local virtualenv if present
If objFSO.FileExists(strDir & "\.venv\Scripts\pythonw.exe") Then
    strPython = """" & strDir & "\.venv\Scripts\pythonw.exe"""
End If

objShell.CurrentDirectory = strDir
objShell.Run strPython & " """ & strDir & "\main.py""", 0, False
