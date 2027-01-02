Namespace Billing
Public Module Cart
    Public Function Total(ByVal n As Integer) As Integer
        Return RATES.Tax(n) + rates.fee()
    End Function
    Public Function Twice() As Integer
        Return Rates.Fee() + Rates.Fee()
    End Function
    Public Function Capture() As System.Func(Of Integer)
        Return AddressOf Rates.Fee
    End Function
    Public Function Shadow(ByVal rates As IPrice) As Integer
        Return Rates.Fee()
    End Function
End Module
Public Interface IPrice
    Function Fee() As Integer
End Interface
End Namespace
