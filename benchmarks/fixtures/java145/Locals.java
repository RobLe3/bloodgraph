package shop;
record Item(int n) { int twice(){return n*4;} }
class Client {
  int render(int value) {
    record Item(int n) { int twice(){return n*2;} }
    Item item = new Item(value);
    return item.twice() + item.n() + item.twice();
  }
  int other(int value) {
    record Item(int n) { int twice(){return n*3;} }
    var item = new Item(value);
    return item.twice();
  }
  int sibling(int value) {
    Item item = new Item(value);
    return item.twice();
  }
}
