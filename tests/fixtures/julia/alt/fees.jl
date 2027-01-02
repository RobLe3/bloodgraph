module Rates
export fee
fee() = 11
fee(x::Int) = x + 10
tax(x) = x + 1
end
