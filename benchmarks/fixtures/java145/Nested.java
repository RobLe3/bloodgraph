package shop;
class Outer {
  class Item { int load(){return 4;} }
  record Detail(int n) { int twice(){return n*2;} }
}
class Item { int load(){return 7;} }
class Nested {
  private Outer.Detail detail;
  int read() { return detail.twice() + detail.n(); }
  int nested(Outer host) { var item = host.new Item(); return item.load(); }
  int direct(Outer.Item item) { return item.load(); }
  int local(Outer host) { Outer.Item item = host.new Item(); return item.load(); }
  int shadow(Outer host) { Item detail = new Item(); return detail.load(); }
}
