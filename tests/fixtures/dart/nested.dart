class Flags {
  static int get size => 7;
  static int age() => 5;
}
int outside() {
  int plus(int n) => n + 1;
  return plus(Flags.size) + Flags.age();
}
int shadowed() {
  int Flags() => 3;
  return Flags();
}
