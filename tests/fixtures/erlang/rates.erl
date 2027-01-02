-module(rates).
-export([fee/1, fee/2, tax/1]).
fee(N) -> N + 1.
fee(N, M) -> N + M.
tax(N) -> N div 4.
