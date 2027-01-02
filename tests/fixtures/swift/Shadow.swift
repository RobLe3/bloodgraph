enum State { case waiting }
struct Local { let waiting: Int }
struct Screen {
    let State = Local(waiting: 2)
    func current() -> Int { State.waiting }
}
struct Nested {
    typealias State = Int
    func current() -> State { 42 }
}
