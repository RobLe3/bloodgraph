program Sample;
type
  TBase = class
    procedure Step; overload; virtual;
    procedure Step(N: Integer); overload; virtual;
    function Size: Integer; virtual;
  end;
  TChild = class(TBase)
    procedure Step; overload; override;
    procedure Step(N: Integer); overload; override;
    function Size: Integer; override;
  end;

procedure TBase.Step;
begin
end;

procedure TBase.Step(N: Integer);
var Temp: Integer;
begin
end;

procedure TChild.Step;
begin
  inherited Step;
end;

procedure TChild.Step(N: Integer);
begin
  inherited Step(N);
  inherited;
  inherited Step; inherited Step(2);
end;

function TBase.Size: Integer;
begin
  Result := 1;
end;

function TChild.Size: Integer;
begin
  Result := inherited Size;
end;

begin
end.
