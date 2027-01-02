module cart
  use rates, only: price => FEE, apply
  implicit none
contains
  integer function total(x) result(n)
    integer, intent(in) :: x
    n = PRICE(x) + price(x)
    call Apply(n)
  end function
  integer function reduced(x)
    use rates, only: fee
    integer, intent(in) :: x
    reduced = total(fee(x))
  end function
  integer function item(price)
    integer, intent(in) :: price(3)
    item = price(1) ! call apply
  end function
end module
module receipt
  use rates, only: fee
  implicit none
contains
  integer function nested(x)
    integer, intent(in) :: x
    nested = fee(x)
  contains
    integer function fee(y)
      integer, intent(in) :: y
      fee = y + 100
    end function
  end function
end module
