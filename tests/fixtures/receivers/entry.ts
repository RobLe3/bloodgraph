import { Color as Ink, Brush } from "./api";
import type { Paint as Pigment } from "./paint";

class Paint {
  apply() { return 0; }
}
export class Poster {
  constructor(private readonly tip: Pigment) {}
  private readonly brush = new Brush();
  plotTip() { return this.tip.apply(); }
  plotBrush() { return this.brush.apply(); }
}

export function paintNow() { return new Ink().apply(); }
export function paintStatic() { return Ink.apply(); }
export function paintOptional(item?: Pigment) { return item?.apply(); }
export function paintLocal() {
  const item = new Ink();
  return item.apply();
}
export function paintBlocks() {
  { const item = new Brush(); item.apply(); }
  { const item = new Ink(); item.apply(); }
}
export function paintShadow(item: Paint) {
  { const item = new Brush(); item.apply(); }
  return item.apply();
}
export function paintInjected(Ink: typeof Brush) {
  return new Ink().apply();
}
