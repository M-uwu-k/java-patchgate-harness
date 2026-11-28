package demo;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ReturnWindowHiddenTest {
    @Test
    void middleOfExtendedWindowStillQualifies() {
        assertTrue(ReturnWindow.canReturn(12, false));
    }

    @Test
    void finalSaleRemainsIneligibleOnLastDay() {
        assertFalse(ReturnWindow.canReturn(15, true));
    }

    @Test
    void deliveryDayStillQualifies() {
        assertTrue(ReturnWindow.canReturn(0, false));
    }
}
