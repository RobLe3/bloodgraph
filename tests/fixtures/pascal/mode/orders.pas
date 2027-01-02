unit orders;
{$MODE OBJFPC}
interface
uses rates;
function Total(): Integer;
function Pair(): Integer;
implementation
function Total(): Integer;
begin
  Result := Rates.Tax(rates.Fee());
end;
function Pair(): Integer;
begin
  Result := RATES.FEE() + rates.Fee();
end;
end.
