package demo;

import java.util.List;

public final class CartTotal {
    private CartTotal() {}

    public static int subtotal(List<CartLine> lines) {
        return lines.stream()
                .filter(line -> line.quantity() > 0)
                .mapToInt(CartLine::lineAmount)
                .sum();
    }
}
