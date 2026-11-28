package demo;

import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class CartTotalHiddenTest {
    @Test
    void addsMixedQuantities() {
        assertEquals(1150, CartTotal.subtotal(List.of(new CartLine(700, 1), new CartLine(150, 3))));
    }

    @Test
    void zeroQuantityStillIgnored() {
        assertEquals(300, CartTotal.subtotal(List.of(new CartLine(999, 0), new CartLine(300, 1))));
    }
}
