module Billing.Cart
open Billing.Fees
module R = Billing.Fees
let private baseRate x = R.fee x
let local () = baseRate 3
let total x = combine (baseRate x) (Billing.Fees.tax x)
let twice x = x |> baseRate |> baseRate
let partial x = combine x
let quiet baseRate = baseRate
let capture baseRate x = baseRate x
let scope x =
    let baseRate n = n + 4
    baseRate x
