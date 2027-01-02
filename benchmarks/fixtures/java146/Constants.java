package shop;
class Decoy { int size(){return 7;} }
interface Measure { int size(); }
record Unit(int n) implements Measure {
  static final Unit ONE = new Unit(1), TWO = new Unit(2);
  public int size(){return n;}
}
class Constants {
  int value(){return Unit.ONE.size() + Unit.TWO.size() + Unit.ONE.n();}
}
