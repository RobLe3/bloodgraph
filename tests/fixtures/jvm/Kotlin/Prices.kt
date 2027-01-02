package ledger
object Prices {
    fun rate(): Int = 7
    fun rate(x: Int): Int = x
}
class Tariff {
    fun rate(): Int = 42
}
class Account(val Prices: Tariff)
