package demo;

public final class ShippingFee {
    private ShippingFee() {}

    public static int forOrder(int subtotalCents, int units) {
        if (units == 0) {
            return 0;
        }
        return subtotalCents > 5000 ? 0 : 600;
    }
}
