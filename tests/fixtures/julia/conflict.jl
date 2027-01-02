module Conflict
include("first.jl")
include("second.jl")
using .A
using .B
ambiguous(x) = cost(x)
specific(x) = A.cost(x)
end
