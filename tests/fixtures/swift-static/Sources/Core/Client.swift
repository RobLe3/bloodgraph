func run() -> Int { return Basket.sum() }
func read() -> () -> Int { return Basket.sum }
func local(_ Basket: Discount) -> Int { return Basket.sum() }
func twice() -> Int { Basket.sum() + Basket.sum() }
func ship() -> Int { Shipping.fee() }
func conditional(_ next: Discount?) -> Int {
    if let Basket = next { return Basket.sum() }
    return Basket.sum()
}
func guarded(_ next: Discount?) -> Int {
    guard let Basket = next else { return Basket.sum() }
    return Basket.sum()
}
func loop(_ items: [Discount]) -> Int {
    for Basket in items { return Basket.sum() }
    return Basket.sum()
}
func mixed(_ item: Discount) -> Int {
    return 3 * item.sum() +
        Shipping.fee()
}
