module Cart where
import qualified Billing.Rates as Rates
import Billing.Rates (fee)

base x = fee x
total x = Rates.combine (base x) (Rates.tax x)
twice x = base x + base x
partial x = Rates.combine x
captured fee x = fee x
scoped x = fee x where fee y = y + 100
nested x = let fee y = y + 1 in fee x
quoted x = "Rates.tax x"
closures xs = map (\v -> fee v) xs
shadowed xs = map (\fee -> fee 1) xs
