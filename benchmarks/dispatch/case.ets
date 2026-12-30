@Component
struct ChildCounter {
  build() { Text('counter') }
}
@Component
struct ParentCounter {
  build() { Column() { ChildCounter() } }
}
