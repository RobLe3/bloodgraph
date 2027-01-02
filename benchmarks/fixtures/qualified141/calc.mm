namespace billing {
namespace detail {
inline int twice(int x) { return x * 2; }
}
class Price {
public:
    int amount() { return 1; }
};
}
extern "C" int first() { return billing::detail::twice(21); }
int second() { return billing::detail::twice(1); }
int through(billing::Price *p) { return p->amount(); }
__attribute__((objc_root_class))
@interface Cart
- (int)cost;
@end
@implementation Cart {
    billing::Price *_price;
}
- (int)cost {
    return _price->amount();
}
@end
