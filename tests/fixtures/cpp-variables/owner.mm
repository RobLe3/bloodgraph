namespace billing {
class Price {
public:
    Price(int n) {}
    int amount() { return 1; }
};
}
struct List { List(int, int) {} };
static auto first = [](int rate) { return rate; };
static List items{1, 2};
int regular() { return 42; }
__attribute__((objc_root_class))
@interface Cart
- (void)reset;
@end
@implementation Cart {
    billing::Price *_price;
}
- (void)reset {
    _price = new billing::Price(4);
}
@end
