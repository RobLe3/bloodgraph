class Config {
  static const LIMIT = 7;
  static int own() => LIMIT;
}
int safe() => Config.LIMIT + Config.LIMIT;
int shadow(dynamic Config) => Config.LIMIT;
int other(dynamic value) => value.LIMIT;
