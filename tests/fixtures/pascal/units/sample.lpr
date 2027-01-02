program Sample;
uses Other, MathOps, Adapter;
procedure Work;
begin
  Tick;
  WriteLn(Gain(1));
  MathOps.Tick;
  WriteLn(MathOps.Gain(1));
  Other.Tick;
  Relay;
end;
begin
  Work;
  Tick;
  wrITeln(gAIn(1));
  Tick; Tick;
end.
