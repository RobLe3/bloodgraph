class Parcel {
  static int count() => 0;
}
class Receiver {
  int count() => 9;
}
class Field {
  final Parcel = Receiver();
  int run() => Parcel.count();
}
class Derived extends Field {
  int other() => Parcel.count();
}
class Property {
  Receiver get Parcel => Receiver();
  int run() => Parcel.count();
}
class Binder<Parcel> {
  int live(dynamic Parcel) => Parcel.count();
}
int positive() => Parcel.count();
