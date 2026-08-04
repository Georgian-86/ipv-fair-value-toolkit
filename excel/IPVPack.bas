Attribute VB_Name = "IPVPack"
'=============================================================================
' IPVPack.bas
' Reviewer-side automation for the sign-off workbook produced by
'   ipv export-pack --as-of YYYY-MM-DD
' Import via VBA editor (Alt+F11) > File > Import File, save as .xlsm.
'=============================================================================
Option Explicit

' Build a one-sheet summary of tolerance breaches from IPV_Results, so the
' reviewer signs off against an explicit breach list, not a big grid.
Public Sub BuildBreachSummary()
    Dim src As Worksheet, dst As Worksheet
    Dim lastRow As Long, r As Long, outRow As Long
    Dim colBreach As Long, colInstr As Long, colDev As Long, colAdj As Long, c As Long

    Set src = ThisWorkbook.Worksheets("IPV_Results")
    lastRow = src.Cells(src.Rows.Count, 1).End(xlUp).Row

    For c = 1 To src.Cells(1, src.Columns.Count).End(xlToLeft).Column
        Select Case src.Cells(1, c).Value
            Case "breach":             colBreach = c
            Case "instrument_id":      colInstr = c
            Case "deviation_bps":      colDev = c
            Case "ipv_adjustment_usd": colAdj = c
        End Select
    Next c
    If colBreach = 0 Then
        MsgBox "breach column not found on IPV_Results", vbExclamation
        Exit Sub
    End If

    On Error Resume Next
    Set dst = ThisWorkbook.Worksheets("Breach_Summary")
    On Error GoTo 0
    If dst Is Nothing Then
        Set dst = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(1))
        dst.Name = "Breach_Summary"
    End If
    dst.Cells.Clear
    dst.Range("A1:C1").Value = Array("instrument", "deviation_bps", "ipv_adjustment_usd")
    dst.Range("A1:C1").Font.Bold = True

    outRow = 2
    For r = 2 To lastRow
        If src.Cells(r, colBreach).Value = 1 Then
            dst.Cells(outRow, 1).Value = src.Cells(r, colInstr).Value
            dst.Cells(outRow, 2).Value = src.Cells(r, colDev).Value
            dst.Cells(outRow, 3).Value = src.Cells(r, colAdj).Value
            dst.Cells(outRow, 3).NumberFormat = "#,##0.00"
            outRow = outRow + 1
        End If
    Next r
    dst.Columns("A:C").AutoFit
    MsgBox (outRow - 2) & " breach(es) summarised", vbInformation
End Sub

' Stamp the reviewer and timestamp on Sign_Off and protect the sheet.
Public Sub SignOff()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Sign_Off")
    If Trim(CStr(ws.Range("B4").Value)) <> "" Then
        MsgBox "Already signed off by " & ws.Range("B4").Value, vbExclamation
        Exit Sub
    End If
    ws.Range("B4").Value = Application.UserName
    ws.Range("B5").Value = Format(Now, "yyyy-mm-dd hh:mm:ss")
    ws.Protect Password:="", UserInterfaceOnly:=False
    MsgBox "Signed off by " & Application.UserName, vbInformation
End Sub

' Export the Summary sheet to PDF beside the workbook.
Public Sub ExportSummaryPDF()
    Dim ws As Worksheet, target As String
    Set ws = ThisWorkbook.Worksheets("Summary")
    target = ThisWorkbook.Path & Application.PathSeparator & _
             Replace(ThisWorkbook.Name, ".xlsm", "") & "_summary.pdf"
    ws.ExportAsFixedFormat Type:=xlTypePDF, Filename:=target, _
                           Quality:=xlQualityStandard
    MsgBox "Summary exported to " & target, vbInformation
End Sub
