program Demo;
function ReadValue: Integer;
begin
  ReadValue := 1;
end;
function WithParens: Integer;
begin
  WithParens := ReadValue();
end;
function NoParens: Integer;
begin
  NoParens := ReadValue;
end;
begin end.
