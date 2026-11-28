package demo;

import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class CartTotalTest {
    @Test
    void usesQuantityForPositiveSubtotal() {
        assertEquals(2400, CartTotal.subtotal(List.of(new CartLine(800, 3))));
    }

    @Test
    void emptyCartHasZeroSubtotal() {
        assertEquals(0, CartTotal.subtotal(List.of()));
    }

    @Test
    void oneOfEachUsesUnitPrices() {
        assertEquals(1600, CartTotal.subtotal(List.of(new CartLine(700, 1), new CartLine(900, 1))));
    }
}
