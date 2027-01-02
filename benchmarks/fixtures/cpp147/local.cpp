namespace store {
class Scale {
public:
    Scale();
    explicit Scale(int);
    explicit Scale(double) {}
    Scale(int, int) {}
};
Scale::Scale() {}
Scale::Scale(int) {}

template<class Value>
struct Cell {
    explicit Cell(Value) {}
};

void collect() {
    Scale a, b{8}, c(8, 2), d(8.5);
    Scale left{}, right{};
    store::Scale e(2);
    Cell<int> f{3};
    Scale(4);
    Scale();
    Scale *pointer = nullptr;
    Scale &reference{a};
    Scale declaration();
    extern Scale supplied;
}
}
namespace other {
struct Scale {
    explicit Scale(double) {}
};
void collect() {
    Scale local{2.25};
}
}
