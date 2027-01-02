package store
import ledger.{Prices => Book}
object Alias {
    def quote(): Int = Book.rate()
}
