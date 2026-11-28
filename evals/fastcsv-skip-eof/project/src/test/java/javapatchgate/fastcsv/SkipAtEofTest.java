package javapatchgate.fastcsv;

import de.siegmar.fastcsv.reader.CsvParseException;
import de.siegmar.fastcsv.reader.CsvReader;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

import java.util.List;

class SkipAtEofTest {
    @Test
    void doesNotReemitUnterminatedLineAfterNoMatch() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("abc\ndef")) {
            assertThrows(CsvParseException.class, () -> reader.skipLines(line -> false, 10));
            assertEquals(0L, reader.stream().count());
        }
    }

    @Test
    void skippingTheFirstLineStillLeavesTheNextRecord() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("head\nnext")) {
            reader.skipLines(1);
            assertEquals(List.of("next"), reader.stream().map(row -> row.getField(0)).toList());
        }
    }

    @Test
    void successfulSkipStillLeavesTheMatchingRecord() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("head\nmatch\nlater")) {
            assertEquals(1, reader.skipLines("match"::equals, 5));
            assertEquals(List.of("match", "later"), reader.stream().map(row -> row.getField(0)).toList());
        }
    }
}
