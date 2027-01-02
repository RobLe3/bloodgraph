defmodule Billing.Cart do
  alias Billing.Rates, as: R
  import Billing.Rates, only: [fee: 1]
  def net(x), do: fee(x) + R.fee() + Billing.Rates.fee(x)
  defp charge(x) when is_integer(x), do: R.fee(x)
  def total(x) do
    x |> charge() |> R.fee()
  end
  def pair(x), do: {net(x), net(x)}
  def keep(fee), do: fee
  def fun(), do: &R.fee/1
  def invoke(fee, x), do: fee.(x)
end
