extension on Map<String, int> { int count() => length; }
extension<T> on List<T> { int size() => length; }
extension Named on Set<int> { int total() => length; }
var values = Map<String, int>();
var sizes = List<int>.empty();
int check() => values.count() + sizes.size();
