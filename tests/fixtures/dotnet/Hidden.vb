Namespace Billing
Public Class Hidden
    Public Function Escape(ByVal [Rates] As IPrice) As Integer
        Return Rates.Fee()
    End Function
    Public Function Local() As Integer
        Dim [Rates] As IPrice = Nothing
        Return Rates.Fee()
    End Function
End Class
Public Interface IPrice
    Function Fee() As Integer
End Interface
End Namespace
