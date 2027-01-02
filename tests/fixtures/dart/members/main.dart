class Parcel<T> {
  final T item;
  const Parcel.named(this.item);
  const Parcel._(this.item);
  factory Parcel.make(T value) => Parcel._(value);
  static int count() => 3;
  void live() {}
  const Parcel.value({required T value, int depth = 1}) : item = value;
}
final one = Parcel<int>.named(3);
const two = Parcel<int>.named(4);
Object make() => Parcel.make(3);
Object other() => new Parcel<int>.named(5);
Object frozen() => const Parcel<int>.named(6);
int number() => Parcel.count();
void shadow(dynamic Parcel) { Parcel.count(); }
void local(dynamic arg) { final Parcel = arg; Parcel.make(2); }
Object pair() => [Parcel.count(), Parcel.count()];
Object create() => Parcel<int>.value(value: 3);
class Caller {
  Object build() => Parcel /* root */ .named(3);
  static int read() => Parcel.count();
}
