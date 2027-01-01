unit Adapter;
interface
uses MathOps;
procedure Relay;
implementation
uses Other;
procedure Relay;
begin
  Tick;
  MathOps.Tick;
  Other.Tick;
  WriteLn(Gain(7));
end;
end.
