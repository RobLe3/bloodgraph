package ledger
fun live(): Int = Prices.rate(/*no arguments*/)
fun counted(): Int = Prices.rate(10)
fun shadow(Prices: Tariff): Int = Prices.rate()
fun Account.bill(): Int = Prices.rate()
fun masked(x: Tariff): Int { val Prices = x; return Prices.rate() }
