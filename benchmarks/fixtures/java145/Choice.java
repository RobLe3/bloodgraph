package shop;
record Item(int n) { int load(){return n*4;} }
class Choice {
 int pick(int code) {
  switch(code){
   case 1:
    record Item(int n) { int load(){return n*2;} }
    { Item item = new Item(code); return item.load(); }
   default: return 0;
  }
 }
}
