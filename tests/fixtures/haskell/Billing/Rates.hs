module Billing.Rates (fee, combine, tax) where

fee :: Int -> Int
fee x = offset x

offset :: Int -> Int
offset x = x + 3

combine :: Int -> Int -> Int
combine x y = x + y

tax :: Int -> Int
tax x = x * 2
