extern "C++" using Ticket = unsigned int;
extern "C" typedef long Counter;
using Normal = int;
Counter offset(Ticket ticket) { return ticket + 5; }
