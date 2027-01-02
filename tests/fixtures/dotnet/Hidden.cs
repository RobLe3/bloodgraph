namespace Billing;
public class Hidden {
    public int Escape(IPrice @Rates) => Rates.Fee();
    public int Local() { var @Rates = new Provider(); return Rates.Fee(); }
    public int Loop(IPrice[] all) { foreach (var Rates in all) return Rates.Fee(); return -1; }
    public int Shadow(IPrice Rates) => Rates.Fee();
}
public interface IPrice { int Fee(); }
public class Provider : IPrice { public int Fee() => 9; }
