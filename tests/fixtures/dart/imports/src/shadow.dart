import '../api/math.dart';
int apply(int Function(int) calc) => calc(4);
int local() { int calc(int n) => n; return calc(4); }
int helper() => square(4);
