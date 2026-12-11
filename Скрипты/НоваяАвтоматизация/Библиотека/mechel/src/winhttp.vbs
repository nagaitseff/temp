Option Explicit

Dim phase, codec
On Error Resume Next
Call SendRequest()
If Err.Number <> 0 Then
    WScript.StdErr.WriteLine "WINHTTP " & phase & " 0x" & Hex(Err.Number)
    WScript.Quit 1
End If
On Error GoTo 0

Sub SendRequest()
    Dim request, method, url, timeout, policy, username, password
    Dim headerCount, headerName, i, body, bytes

    phase = "input"
    Set codec = CreateObject("MSXML2.DOMDocument.6.0").createElement("data")
    codec.dataType = "bin.base64"
    method = WScript.StdIn.ReadLine
    url = ReadText()
    timeout = CLng(WScript.StdIn.ReadLine)
    policy = CLng(WScript.StdIn.ReadLine)
    username = ReadText()
    password = ReadText()
    headerCount = CLng(WScript.StdIn.ReadLine)
    If LCase(Left(url, 8)) <> "https://" Then WScript.Quit 2

    phase = "initialize"
    Set request = CreateObject("WinHttp.WinHttpRequest.5.1")
    request.Open method, url, False
    request.SetTimeouts timeout, timeout, timeout, timeout
    request.Option(4) = 0
    request.Option(6) = False
    request.SetAutoLogonPolicy policy
    If username <> "" Or password <> "" Then request.SetCredentials username, password, 0
    For i = 1 To headerCount
        headerName = WScript.StdIn.ReadLine
        request.SetRequestHeader headerName, ReadText()
    Next
    body = WScript.StdIn.ReadLine

    phase = "send"
    If body = "" Then
        request.Send
    Else
        codec.text = body
        request.Send codec.nodeTypedValue
    End If

    phase = "response"
    body = ""
    If request.Status = 200 Then
        bytes = request.ResponseBody
        If Not IsEmpty(bytes) Then
            codec.nodeTypedValue = bytes
            body = Replace(Replace(codec.text, vbCr, ""), vbLf, "")
        End If
    End If
    WScript.StdOut.WriteLine request.Status & "|" & body & "|" & AuthenticationHeader(request)
End Sub

Function ReadText()
    Dim encoded, stream
    encoded = WScript.StdIn.ReadLine
    ReadText = ""
    If encoded = "" Then Exit Function
    codec.text = encoded
    Set stream = CreateObject("ADODB.Stream")
    stream.Type = 1
    stream.Open
    stream.Write codec.nodeTypedValue
    stream.Position = 0
    stream.Type = 2
    stream.Charset = "UTF-8"
    ReadText = stream.ReadText()
    stream.Close
End Function

Function AuthenticationHeader(request)
    On Error Resume Next
    AuthenticationHeader = ""
    If request.Status = 401 Then AuthenticationHeader = request.GetResponseHeader("WWW-Authenticate")
    Err.Clear
End Function
