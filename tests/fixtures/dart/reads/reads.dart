class Config {
  static final instance = 9;
  static const int limit = 12;
  static int get shared => 4;
  static int run() => 5;
  int level = 1;
}
int first() => Config.instance;
int second() => Config /* access */ .instance.abs();
int third() => Config.shared;
int fourth() => Config.limit + Config.limit;
int Function() method() => Config.run;
int shadow(dynamic Config) => Config.limit;
int local(dynamic arg) { final Config = arg; return Config.shared; }
int direct() => Config.run();
final production = Config //
    .instance;
class Reader {
  int read() => Config.shared;
}
