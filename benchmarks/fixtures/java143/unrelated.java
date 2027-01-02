package shop;
final class Rate { int percent() { return 7; } int adjusted() { return 10; } }
class Tax { int charge(Rate r) { return r.percent() + r.adjusted(); } }
record Other(int percent) {}
