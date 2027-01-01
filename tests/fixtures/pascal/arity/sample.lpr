program Sample;
type
  TCallback = procedure(N: Integer);
function Size: Integer;
begin
  Result := 1;
end;
procedure Report(A, B: Integer; Level: Integer = 0);
begin
end;
procedure Stamp; overload;
begin
end;
procedure Stamp(Value: Integer); overload;
begin
end;
procedure Log(const Msg: string; Level: Integer); overload;
begin
end;
procedure Log(const Msg: string); overload;
begin
  Log(Msg, 0);
end;
procedure Shadow(Size: TCallback);
begin
  Size(1);
end;
procedure Work;
begin
  Size(); Size();
  Report(1, 2);
  Report(1, 2, 3);
  Stamp(); Stamp(7);
  Log('ready');
end;
begin
end.
