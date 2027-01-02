module Rates
  implicit none
  private
  public :: Fee, Apply
contains
  integer function Fee(x)
    integer, intent(in) :: x
    Fee = Offset(x)
  end function
  integer function Offset(x)
    integer, intent(in) :: x
    Offset = x + 1
  end function
  subroutine Apply(x)
    integer, intent(inout) :: x
    x = fee(x)
  end subroutine
end module
