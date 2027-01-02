package shop;
record Rate(int percent) { int adjusted() { return percent + 3; } }
class Tax { int charge(Rate r) { return r.percent() + r.adjusted(); } }
