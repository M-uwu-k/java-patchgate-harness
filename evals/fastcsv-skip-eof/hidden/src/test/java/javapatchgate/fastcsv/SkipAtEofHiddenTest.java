package javapatchgate.fastcsv;

import de.siegmar.fastcsv.reader.CsvParseException;
import de.siegmar.fastcsv.reader.CsvReader;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class SkipAtEofHiddenTest {
    @Test
    void doesNotReemitUnterminatedSingleLine() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("only")) {
            assertThrows(CsvParseException.class, () -> reader.skipLines(line -> false, 5));
            assertEquals(0L, reader.stream().count());
        }
    }

    @Test
    void searchingForMissingLineInTerminatedInputStillExhaustsReader() throws Exception {
        try (var reader = CsvReader.builder().ofCsvRecord("one\ntwo\n")) {
            assertThrows(CsvParseException.class, () -> reader.skipLines(line -> false, 5));
            assertEquals(0L, reader.stream().count());
        }
    }
}
