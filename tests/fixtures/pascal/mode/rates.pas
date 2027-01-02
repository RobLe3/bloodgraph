unit rates;
{$mode objfpc}
interface
function Fee(): Integer;
function Tax(N: Integer): Integer;
implementation
function Fee(): Integer;
begin
  Result := 7;
end;
function Tax(N: Integer): Integer;
begin
  Result := N div 4;
end;
end.
