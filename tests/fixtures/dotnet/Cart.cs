namespace Billing;
public static class Cart {
    public static int Total(int n) => Rates.Tax(n) + Rates.Fee();
    public static int Twice() => Rates.Fee() + Rates.Fee();
    public static System.Func<int> Capture() => Rates.Fee;
    public static int Shadow(IPrice Rates) => Rates.Fee();
}
public interface IPrice { int Fee(); }
