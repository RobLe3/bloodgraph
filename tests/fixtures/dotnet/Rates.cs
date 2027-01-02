namespace Billing {
    public static class Rates {
        public static int Fee() => 3;
        public static int Tax(int n) => n / 4;
    }
}
