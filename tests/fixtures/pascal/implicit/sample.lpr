program Sample;
type
  TCallback = procedure;
  TLeft = class
    procedure Apply;
    procedure Ready;
    function Size: Integer;
    procedure Shadow(Ready: TCallback);
  end;
  TRight = class
    procedure Ready;
    procedure Apply;
  end;

procedure TLeft.Apply;
var I: Integer;
begin
  for I := 1 to 2 do
    rEadY;
  Size;
end;

procedure TLeft.Ready;
begin
end;

function TLeft.Size: Integer;
begin
  Result := 1;
end;

procedure TLeft.Shadow(Ready: TCallback);
begin
  Ready;
end;

procedure TRight.Ready;
begin
end;

procedure TRight.Apply;
begin
  Ready; Ready;
end;

function Size: Integer;
begin
  Result := 2;
end;

procedure Work;
var I: Integer;
begin
  I := 0;
  if I = 0 then Size;
end;

begin
end.
