package javapatchgate.fastcsv;

import de.siegmar.fastcsv.reader.CsvParseException;
import de.siegmar.fastcsv.reader.CsvReader;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class QuoteAtEofTest {
    @Test
    void keepsEscapedQuoteAtEof() throws Exception {
        try (var reader = CsvReader.builder().allowUnclosedQuote(true).ofCsvRecord("\"A\"\"")) {
            assertEquals("A\"", reader.iterator().next().getField(0));
        }
    }

    @Test
    void alreadyClosedFieldStillUnescapesQuote() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("\"B\"\"C\"")) {
            assertEquals("B\"C", reader.iterator().next().getField(0));
        }
    }

    @Test
    void disabledToleranceStillRejectsUnclosedField() throws Exception {
        try (var reader = CsvReader.builder().allowUnclosedQuote(false).ofCsvRecord("\"A")) {
            assertThrows(CsvParseException.class, () -> reader.stream().toList());
        }
    }
}
