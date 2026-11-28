package demo;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ShippingFeeTest {
    @Test
    void freeExactlyAtThreshold() {
        assertEquals(0, ShippingFee.forOrder(5000, 1));
    }

    @Test
    void feeBelowThreshold() {
        assertEquals(600, ShippingFee.forOrder(4999, 1));
    }

    @Test
    void freeAboveThreshold() {
        assertEquals(0, ShippingFee.forOrder(5001, 1));
    }

    @Test
    void emptyOrderHasNoFee() {
        assertEquals(0, ShippingFee.forOrder(0, 0));
    }
}
