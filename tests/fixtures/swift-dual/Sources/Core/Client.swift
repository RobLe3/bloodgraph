func byType() -> Int { return Basket.sum() }
func byValue(_ b: Basket) -> Int { return b.sum() }
func both(_ b: Basket) -> Int { Basket.sum() + b.sum() }
