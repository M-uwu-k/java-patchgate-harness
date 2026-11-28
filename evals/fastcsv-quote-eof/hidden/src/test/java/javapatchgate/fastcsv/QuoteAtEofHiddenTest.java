package javapatchgate.fastcsv;

import de.siegmar.fastcsv.reader.CsvReader;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class QuoteAtEofHiddenTest {
    @Test
    void preservesSameQuoteInTrailingColumn() throws Exception {
        try (var reader = CsvReader.builder().allowUnclosedQuote(true).ofCsvRecord("left,\"B\"\"")) {
            var row = reader.iterator().next();
            assertEquals("left", row.getField(0));
            assertEquals("B\"", row.getField(1));
        }
    }

    @Test
    void ordinaryUnclosedFieldStillRecoversText() throws Exception {
        try (var reader = CsvReader.builder().allowUnclosedQuote(true).ofCsvRecord("\"tail")) {
            assertEquals("tail", reader.iterator().next().getField(0));
        }
    }
}
