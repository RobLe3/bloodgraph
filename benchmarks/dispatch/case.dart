int produce() => 5;
int directDart() => produce();
int viaParameter(int Function() produce) => produce();
class Host {
  int produce() => 7;
  int viaMember() => produce();
}
