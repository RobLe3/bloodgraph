extern "C++" using Ticket = unsigned int;
extern "C" typedef long Counter;
using Normal = int;
Counter offset(Ticket ticket) { return ticket + 5; }
extern "C++" { using InBlock = unsigned; }
extern "C" { typedef long Wrapped; }
extern "C" int process(Counter value);
extern "C" /* valid */ typedef unsigned Count;
extern "C++"
using Other = const Ticket*;
const char* text = R"xyz(extern "C" typedef long NotAnAlias;)xyz";
// extern "C++" using Imaginary = int;
#define UNUSED extern "C" typedef long Hidden;
extern "C++" int usingIdentifier;
extern "C" int typedefName;
extern "C" int serve(int n) { return n; }
int forward(int n) { return serve(n); }
