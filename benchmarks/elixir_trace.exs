defmodule Trace do
  def trace({kind, meta, dest, name, arity}, %{function: {src, _}, module: owner})
      when kind in [:imported_function, :remote_function] and dest == Billing.Rates do
    IO.inspect({meta[:line], kind, owner, src, dest, name, arity})
    :ok
  end
  def trace({:local_function, meta, name, arity}, %{function: {src, _}, module: owner}) do
    IO.inspect({meta[:line], :local_function, owner, src, name, arity})
    :ok
  end
  def trace(_, _), do: :ok
end
Code.put_compiler_option(:tracers, [Trace])
for f <- ["rates.ex", "cart.ex"], {mod, code} <- Code.compile_file(f) do
  {:beam_file, _, _, _, _, functions} = :beam_disasm.file(code)
  for {:function, from, arity, _, ops} <- functions, ins <- ops, is_tuple(ins),
      elem(ins, 0) in [:call, :call_only, :call_last, :call_ext, :call_ext_only, :call_ext_last] do
    IO.inspect({mod, from, arity, ins}, limit: :infinity, width: 140)
  end
end
