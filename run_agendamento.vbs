Set shell = CreateObject("Wscript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
bat = Chr(34) & base & "\enviar_relatorio_agendado.bat" & Chr(34)
shell.Run "cmd.exe /c " & bat, 0, True
