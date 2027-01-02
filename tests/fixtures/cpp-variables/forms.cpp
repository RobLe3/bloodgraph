int compute(int value);
extern "C" int process(int value);
int integer = 3;
int *bare;
int *assigned = &integer;
const char* text = "plain";
const char* raw = R"xyz(hello)xyz";
const char* multi = "plain", *other = "second";
int (*handler)(int) = compute;
int compute(int value) { return value; }
int run() { return compute(42); }
