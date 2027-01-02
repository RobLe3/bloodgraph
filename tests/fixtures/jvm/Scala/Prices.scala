package ledger
object Prices {
    def rate(): Int = 7
    def rate(x: Int): Int = x
}
class Tariff {
    def rate(): Int = 42
}
trait Account {
    val Prices = new Tariff()
}
