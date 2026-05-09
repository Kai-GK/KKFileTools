' 文件整理工具启动脚本（无控制台窗口）
Option Explicit

Dim WshShell, fso, scriptDir, cmd
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' 获取脚本所在目录
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir

On Error Resume Next

' 优先使用 Python Launcher (pyw.exe)，无需硬编码 Python 安装路径
cmd = "pyw -3 """ & scriptDir & "\main.py"""
WshShell.Run cmd, 0, False

If Err.Number <> 0 Then
    Err.Clear
    ' 兼容：尝试 PATH 中的 pythonw
    cmd = "pythonw """ & scriptDir & "\main.py"""
    WshShell.Run cmd, 0, False
End If

If Err.Number <> 0 Then
    Err.Clear
    ' 兜底：尝试 PATH 中的 python（仍会隐藏窗口）
    cmd = "python """ & scriptDir & "\main.py"""
    WshShell.Run cmd, 0, False
End If

If Err.Number <> 0 Then
    Err.Clear
    MsgBox "启动失败：未找到可用的 Python 解释器。" & vbCrLf & vbCrLf & _
           "建议：" & vbCrLf & _
           "1) 重新安装 Python 并勾选 Add to PATH" & vbCrLf & _
           "2) 或安装 Python Launcher（py/pyw）", vbCritical, "文件整理工具"
End If

On Error GoTo 0
