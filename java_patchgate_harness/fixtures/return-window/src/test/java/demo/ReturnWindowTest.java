package demo;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ReturnWindowTest {
    @Test
    void withinNewDeadline() {
        assertTrue(ReturnWindow.canReturn(15, false));
    }

    @Test
    void beyondDeadline() {
        assertFalse(ReturnWindow.canReturn(16, false));
    }

    @Test
    void excludesFinalSale() {
        assertFalse(ReturnWindow.canReturn(2, true));
    }

    @Test
    void excludesNegativeDays() {
        assertFalse(ReturnWindow.canReturn(-1, false));
    }

    @Test
    void firstWeekStillQualifies() {
        assertTrue(ReturnWindow.canReturn(7, false));
    }
}
