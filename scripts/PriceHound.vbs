' Starts PriceHound with no window: the servers run in the background, the dashboard opens in its own app window.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Environment("Process")("PH_QUIET") = "1"
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & here & "\launcher.ps1"" start", 0, False
