package demo;

public record CartLine(int unitPriceCents, int quantity) {
    int lineAmount() {
        return unitPriceCents;
    }
}
