package demo;

public final class ReturnWindow {
    private ReturnWindow() {}

    public static boolean canReturn(int elapsedDays, boolean finalSale) {
        return !finalSale && elapsedDays >= 0 && elapsedDays <= 7;
    }
}
