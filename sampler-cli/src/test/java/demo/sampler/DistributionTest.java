package demo.sampler;

import demo.sampler.Protocol.Pattern;
import demo.sampler.Protocol.Request;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.ToDoubleFunction;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import static org.junit.jupiter.api.Assertions.*;

class DistributionTest {
    @TempDir Path temp;

    @Test
    void observedCountsFitEnumeratedLaws() throws IOException {
        var values = List.of(0.0, 1.0, 3.0);
        var rows = List.of(0.0, 1.0, 1.0, 3.0);
        Path path = Files.writeString(temp.resolve("data.tsv"), "x\n0\n1\n1\n3\n");
        var bounds = new ArrayList<List<Double>>();
        for (double lower : values) {
            for (double upper : values) {
                if (lower <= upper) {
                    bounds.add(List.of(lower, upper));
                }
            }
        }
        ToDoubleFunction<List<Double>> support = pair -> rows.stream()
                .filter(value -> value >= pair.get(0) && value <= pair.get(1)).count();
        check(path, "fips", List.of("x"), bounds, support);
        check(path, "hfips", List.of("x"), bounds, pair -> support.applyAsDouble(pair) * (pair.get(1) - pair.get(0)));
        check(path, "random_covered", List.of("x"), bounds, pair -> pair.get(0).equals(pair.get(1)) ? 1 : 2);
    }

    @Test
    void coveredRandomFitsEnumerationAcrossAttributeOrders() throws IOException {
        var values = List.of(0.0, 1.0);
        Path path = Files.writeString(temp.resolve("diagonal.tsv"), "x\ty\n0\t0\n1\t1\n");
        var probabilities = new HashMap<List<Double>, Double>();
        for (boolean xFirst : List.of(true, false)) {
            for (double first : values) {
                for (double second : values) {
                    var firstInterval = List.of(Math.min(first, second), Math.max(first, second));
                    var remaining = values.stream()
                            .filter(v -> v >= firstInterval.get(0) && v <= firstInterval.get(1)).toList();
                    for (double pivot : remaining) {
                        for (double other : values) {
                            var secondInterval = List.of(Math.min(pivot, other), Math.max(pivot, other));
                            var bounds = new ArrayList<>(xFirst ? firstInterval : secondInterval);
                            bounds.addAll(xFirst ? secondInterval : firstInterval);
                            probabilities.merge(bounds, 1.0 / (16 * remaining.size()), Double::sum);
                        }
                    }
                }
            }
        }
        check(path, "random_covered", List.of("x", "y"), List.copyOf(probabilities.keySet()),
                probabilities::get);
    }

    private void check(Path path, String method, List<String> attributes, List<List<Double>> bounds,
                       ToDoubleFunction<List<Double>> weight) throws IOException {
        int n = 8000;
        var request = new Request(1, method, n, 2027, attributes, List.of(), null);
        Map<List<Double>, Long> observed = Main.run(path, request).patterns().stream()
                .collect(Collectors.groupingBy(Pattern::bounds, Collectors.counting()));
        assertTrue(bounds.containsAll(observed.keySet()));
        double total = bounds.stream().mapToDouble(weight).sum();
        double chiSquared = 0;
        int positiveBins = 0;
        for (var pair : bounds) {
            double expected = n * weight.applyAsDouble(pair) / total;
            long actual = observed.getOrDefault(pair, 0L);
            if (expected == 0) {
                assertEquals(0, actual, method + " sampled a zero-weight motif");
                continue;
            }
            assertTrue(expected >= 5);
            positiveBins++;
            chiSquared += Math.pow(actual - expected, 2) / expected;
        }
        // Upper-tail critical values at alpha = 0.001.
        double critical = switch (positiveBins - 1) {
            case 2 -> 13.816;
            case 5 -> 20.515;
            case 6 -> 22.458;
            default -> throw new AssertionError("Unexpected degrees of freedom");
        };
        assertTrue(chiSquared < critical, method + " chi-squared = " + chiSquared);
    }
}
