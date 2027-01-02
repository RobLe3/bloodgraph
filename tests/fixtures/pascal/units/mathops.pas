unit MathOps;
interface
function Gain(x: Integer): Integer;
procedure Tick;
implementation
procedure Local;
begin end;
function Gain(x: Integer): Integer;
begin
  Local;
  Gain := x + 1;
end;
procedure Tick;
begin end;
end.
