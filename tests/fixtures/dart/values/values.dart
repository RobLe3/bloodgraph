void click() {}
void other() {}
void take(void Function() f, {void Function()? cb}) {}
final first = click;
final table = [click, click, other];
final map = {'k': other};
void bind() {
  take(click, cb: other);
  take(click);
}
void shadow(void Function() click) {
  take(click);
}
void local() {
  void click() {}
  take(click);
}
int produce() => 3;
final constructed = [produce()];
