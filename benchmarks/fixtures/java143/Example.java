package shop;
class Converter {
 int wrap(String value) { return 7; }
 int wrap(int value) { return 9; }
 int read() { return wrap("1") + wrap(21); }
 int unknown(Object obj) { return 0; }
 int external(Other obj) { return obj.wrap(21); }
}
class Other { int wrap(int x) { return x; } }
record Rate(int percent, int... levels) {
 int percent(int bonus) { return percent + bonus; }
}
class Example {
 int charge(Rate r) { return r.percent() + r.percent(1) + r.levels().length; }
}
