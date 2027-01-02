module Cart
include("lib/fees.jl")
using .Rates: fee
import .Rates: tax as levy
import .Rates as R
base(x) = fee(x) + Rates.fee()
function total(x::Int)
    return levy(base(x)) + R.fee(x)
end
twice(x) = base(x) + base(x)
apply(fee, x) = fee(x)
choose(Rates, x) = Rates.fee(x)
function shadow(x)
    fee = identity
    return fee(x)
end
end
