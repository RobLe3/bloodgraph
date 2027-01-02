module Billing.Fees
let private offset (x:int) = x + 3
let fee x = offset x
let combine (x:int) (y:int) = x + y
let tax (x:int) = x * 2
