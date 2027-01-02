include("cart.jl")
for (f, types) in [(Cart.Rates.fee, Tuple{Int}), (Cart.base, Tuple{Int}),
                   (Cart.total, Tuple{Int}), (Cart.twice, Tuple{Int}),
                   (Cart.apply, Tuple{typeof(identity),Int}),
                   (Cart.choose, Tuple{NamedTuple{(:fee,),Tuple{typeof(identity)}},Int}),
                   (Cart.shadow, Tuple{Int})]
    println(f)
    println(only(code_typed(f, types; optimize=false)))
end
println((Cart.total(2), Cart.twice(2), Cart.apply(identity, 2), Cart.choose((fee=identity,), 2), Cart.shadow(2)))
include("conflict.jl")
@assert Conflict.specific(5) == 6
try
    Conflict.ambiguous(5)
    error("unqualified name selected despite conflicting exports")
catch e
    e isa UndefVarError || rethrow()
    println("ambiguous cost: ", typeof(e))
end
