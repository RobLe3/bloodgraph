Namespace Billing
Public Module Rates
    Public Function Fee() As Integer
        Return 3
    End Function
    Public Function Tax(ByVal n As Integer) As Integer
        Return n \ 4
    End Function
End Module
End Namespace
