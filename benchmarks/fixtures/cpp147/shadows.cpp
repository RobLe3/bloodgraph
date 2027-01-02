struct Total { explicit Total(int) {} };
int Total(int);
void hidden_by_function() { Total(7); }

struct Sum { explicit Sum(int) {} };
int add(int);
#define Sum(x) add(x)
void hidden_by_macro() { Sum(7); }
#undef Sum

struct Units { explicit Units(int) {} };
void parameter(int (*Units)(int)) { Units(7); }
void local() { auto Units = add; Units(7); }
void declaration(Units &other) {
    Units *ptr = nullptr;
    Units &ref{other};
    Units function();
    extern Units supplied;
}
struct Reading {
    Reading(int) {}
    Reading(double, int = 0) {}
};
void unsupported() { Reading value(0.5); }
struct Wrap {
    Wrap(int) {}
};
void unknown(int input) { Wrap w(input); }
