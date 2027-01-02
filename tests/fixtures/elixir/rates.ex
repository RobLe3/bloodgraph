defmodule Billing.Rates do
  def fee(x), do: adjust(x)
  def fee(), do: 2
  defp adjust(x), do: x + 3
end
