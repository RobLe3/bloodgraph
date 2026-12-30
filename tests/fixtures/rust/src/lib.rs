pub mod painter;
use crate::painter::{label as alias, Ink, Paint};

pub struct Brush;
impl Paint for Brush {
    fn paint(&self) -> u32 {
        self.amount()
    }
}
impl Brush {
    fn amount(&self) -> u32 {
        4
    }
}
fn apply(b: &Brush) -> u32 {
    b.paint() + b.amount()
}
fn apply_ink(ink: &Ink) -> u32 {
    ink.paint()
}
fn label_test() -> u32 {
    alias() + crate::painter::label()
}
fn render<T: Paint>(b: &T) -> u32 {
    b.paint()
}
fn shadow(b: &Brush) -> u32 {
    let _ = b;
    let b = Ink;
    b.paint()
}

fn label() -> u32 {
    99
}
fn local() -> u32 {
    label()
}
fn remote() -> u32 {
    alias()
}
#[test]
fn dispatch() {
    assert_eq!(apply(&Brush), 8);
    assert_eq!(apply_ink(&Ink), 1);
    assert_eq!(render(&Brush), 4);
    assert_eq!(label_test(), 0);
    assert_eq!(local(), 99);
    assert_eq!(remote(), 0);
    assert_eq!(shadow(&Brush), 1);
}

mod nested {
    use crate::painter::label as local_name;
    pub fn nested_reader() -> u32 {
        local_name()
    }
}

fn local_name() -> u32 {
    3
}
fn outer_reader() -> u32 {
    local_name()
}

#[test]
fn separate_imports() {
    assert_eq!(nested::nested_reader(), 0);
    assert_eq!(outer_reader(), 3);
}
