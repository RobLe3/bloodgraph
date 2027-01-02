program Sample;
type
  TBase = class;
  TLink = class
    Parent: TBase;
  end;
  TBase = class
    procedure Walk;
  end;
  TChild = class(TBase)
  end;
  TTools = class helper for TBase
    procedure Step;
  end;
  TPair = record
    X: Integer;
  end;
  TExtra = record helper for TPair
    procedure Increase;
  end;
procedure TBase.Walk;
begin
end;
procedure TTools.Step;
begin
  Walk;
end;
procedure TExtra.Increase;
begin
  Inc(X);
end;
begin
end.
