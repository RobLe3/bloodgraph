-module(cart).
-export([price/1, twice/1, callback/0, dynamic/2]).
-import(rates, [tax/1]).
fee() -> 3.
price(N) -> rates:fee(tax(N), fee()).
twice(N) -> {rates:fee(N), rates:fee(N)}.
callback() -> fun rates:fee/1.
dynamic(M, N) -> M:fee(N).
