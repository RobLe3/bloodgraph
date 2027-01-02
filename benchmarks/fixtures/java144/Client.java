package shop;
record Pair<A,B>(A first,B second) { A left(){return first;} }
class Client {
  String label(Pair<String,Integer> pair) { return pair.left()+pair.first(); }
  Object any(Pair<?,?> pair) { return pair.second(); }
  int size(Pair<String,Integer>[] pairs) { return pairs.length; }
}
