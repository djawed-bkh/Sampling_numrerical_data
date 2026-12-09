package demo.sampler;

import demo.sampler.Protocol.Constraint;
import demo.sampler.Protocol.Operator;
import demo.sampler.Protocol.Request;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import static org.junit.jupiter.api.Assertions.*;

class CliTest {
    @TempDir Path temp;

    private Path data(String contents) throws IOException {
        return Files.writeString(temp.resolve("data.tsv"), contents);
    }

    private Request request(String method, List<Constraint> constraints) {
        return new Request(1, method, 100, 23, List.of("y", "x"), constraints, 1000);
    }

    @Test
    void allDirectMethodsRepeatAndRespectSelectedColumnOrder() throws IOException {
        Path path = data("x\ty\n0\t10\n1\t11\n");
        for (String method : List.of("fips", "hfips", "random_covered", "random_unrestricted", "cfips")) {
            var request = request(method, List.of());
            var result = Main.run(path, request);
            assertTrue(result.complete());
            assertEquals(100, result.attempts());
            assertNull(result.rejections());
            assertEquals(result.patterns(), Main.run(path, request).patterns());
            for (var pattern : result.patterns()) {
                assertTrue(pattern.bounds().get(0) >= 10);
                assertTrue(pattern.bounds().get(3) <= 1);
                assertEquals(pattern.coverage().size() / 2.0, pattern.frequency());
                if (method.equals("hfips")) {
                    assertTrue(pattern.volume().signum() > 0);
                }
            }
        }
    }

    @Test
    void rejectionAndCfipsUseSamePredicate() throws IOException {
        Path path = data("x\ty\n0\t10\n1\t11\n");
        var constraints = List.of(new Constraint("y", Operator.EXCLUDE, 10));
        for (String method : List.of("cfips", "fips_rejection", "random_rejection")) {
            var request = request(method, constraints);
            var result = Main.run(path, request);
            assertTrue(result.complete());
            assertTrue(result.patterns().stream().allMatch(pattern -> Main.satisfies(pattern, request)));
            if (method.endsWith("_rejection")) {
                assertEquals(result.attempts() - 100, result.rejections());
                assertTrue(result.rejections() > 0);
            }
        }
    }

    @Test
    void handlesImpossibleConstraintsAndInvalidCells() throws IOException {
        Path path = data("x\ty\n0\t10\n1\t11\n");
        var impossible = List.of(new Constraint("x", Operator.GT, 2));
        assertThrows(IllegalArgumentException.class, () -> Main.run(path, request("cfips", impossible)));
        var result = Main.run(path, request("fips_rejection", impossible));
        assertFalse(result.complete());
        assertEquals(1000, result.rejections());
        assertThrows(IllegalArgumentException.class, () -> Main.run(
                data("x\ty\n\tNaN\n"), request("fips", List.of())));
    }
}
