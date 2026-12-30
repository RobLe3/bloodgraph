struct Item;
impl Item { fn emit(&self) -> &'static str { "direct" } }
fn direct(x: &Item) -> &'static str { x.emit() }
fn via_box(x: Box<Item>) -> &'static str { x.emit() }
trait Sendable { fn emit(&self) -> &'static str; }
impl Sendable for Item { fn emit(&self) -> &'static str { "trait" } }
fn constrained<T: Sendable>(x: &T) -> &'static str { x.emit() }
fn selected(x: &Item) -> &'static str { Sendable::emit(x) }
