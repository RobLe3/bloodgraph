func input() -> Int { 42 }
func double(_ value: Int) -> Int { value + value }
func operations() -> ((Int) -> Int, (Int) -> Int) { (double, double) }
struct Dispatch {
    func run() -> Int { operations().0(input()) }
    func other() -> Int { (operations().1)(input()) }
}
