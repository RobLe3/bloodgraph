pub trait Paint {
    fn paint(&self) -> u32;
}
pub struct Ink;
impl Paint for Ink {
    fn paint(&self) -> u32 {
        1
    }
}
pub fn label() -> u32 {
    0
}
use super::label as outer;
pub fn import_parent() -> u32 {
    outer()
}
