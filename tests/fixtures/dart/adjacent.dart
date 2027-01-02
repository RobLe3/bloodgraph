class Parcel<T> {
  const Parcel.named(T item);
  static int count() => 3;
}
void create() {
  Parcel<int>.named(3);
  Parcel<String>.named('four');
}
int apply(int Function(int) fn) => fn(0);
int caller() {
  final n = Parcel.count();
  return apply((x) => x + n);
}
int callback(dynamic arg) {
  return apply((Parcel) => Parcel + Parcel);
}
