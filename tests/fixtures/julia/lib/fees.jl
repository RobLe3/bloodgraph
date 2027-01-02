module Rates
export fee
fee() = 3
fee(x::Int) = offset(x)
offset(x) = x + 5
tax(x) = 2 * x
end
