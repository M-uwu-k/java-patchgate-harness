package demo;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ShippingFeeHiddenTest {
    @Test
    void thresholdAppliesToMultipleItems() {
        assertEquals(0, ShippingFee.forOrder(5000, 3));
    }

    @Test
    void nonemptyOrderWithZeroSubtotalStillHasFee() {
        assertEquals(600, ShippingFee.forOrder(0, 2));
    }
}
