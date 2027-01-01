import 'api.dart' as m;
class T {}
class Item {}
typedef Read = T Function(Item x);
typedef Local<T> = T Function(T x);
typedef Inline = T Function<T>(T x);
typedef Outer<S> = S Function<U>(U u, S s, T t);
typedef One = Item;
typedef Two<Item> = Item;
typedef Three = List<Item>;
typedef Imported = m.Item;
typedef WithComment = m. /* imported */ Item;
typedef Legacy = m.T Function(m.T t);
typedef Child<T> = Item Function(T x);
