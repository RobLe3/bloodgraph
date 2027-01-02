func first() {}
func second() {}
func handle() {}
func accept(_ action: () -> Void) {}
func register(callback: () -> Void) {}
func bind() {
    let list = [first, second, first]
    var action = handle
    action = second
    accept(first)
    register(callback: handle)
    accept(handle)
    _ = list
    action()
}
func shadow(_ first: () -> Void) { accept(first) }
func local() { let second = {}; accept(second) }
func nested() { func handle() {}; accept(handle) }
func capture() { let action = { [handle = {}] in accept(handle) }; action() }
struct Packet {
    let code: Int
    static let ok = Packet(code: 1)
}
enum State {
    case waiting
    static func make() -> State { .waiting }
}
func status() {
    let id = Packet.ok.code
    let phase = State.waiting
    _ = (id, phase)
}
struct Panel {
    typealias Listener = () -> Void
    var callback: Listener
}
extension Panel {
    final class Editor {
        func run() -> Bool { validate() }
        func validate() -> Bool { true }
    }
}
