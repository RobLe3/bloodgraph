import 'target.dart' as util;
int test(util.Holder ref, util.Holder apiProvider) => ref.read(apiProvider);
void invoke() => util.helper(1);
