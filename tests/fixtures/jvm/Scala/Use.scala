package ledger
object Display {
    def live(): Int = Prices.rate(/*no arguments*/)
    def counted(): Int = Prices.rate(10)
    def shadow(Prices: Tariff): Int = Prices.rate()
    def masked(x: Tariff): Int = { val Prices = x; Prices.rate() }
}
object Invoice extends Account {
    def bill(): Int = Prices.rate()
}
