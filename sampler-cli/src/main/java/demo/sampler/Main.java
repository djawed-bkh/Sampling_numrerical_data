package demo.sampler;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import demo.sampler.Protocol.Engine;
import demo.sampler.Protocol.Pattern;
import demo.sampler.Protocol.Request;
import demo.sampler.Protocol.Response;
import demo.sampler.constrained.ConstrainedEngine;
import demo.sampler.interval.IntervalEngine;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class Main {
    private static final ObjectMapper JSON = new ObjectMapper()
            .enable(DeserializationFeature.FAIL_ON_NULL_FOR_PRIMITIVES)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);
    private static final Set<String> CONSTRAINED = Set.of(
            "cfips", "fips_rejection", "random_rejection");

    private Main() {}

    public static void main(String[] args) throws IOException {
        var stdout = System.out;
        System.setOut(System.err);
        try {
            if (args.length != 2) {
                throw new IllegalArgumentException("Usage: java -jar sampler-cli.jar data.tsv request.json");
            }
            Request request = JSON.readValue(Path.of(args[1]).toFile(), Request.class);
            stdout.println(JSON.writeValueAsString(run(Path.of(args[0]), request)));
        } catch (IllegalArgumentException | IOException error) {
            stdout.println(JSON.writeValueAsString(Map.of("error", Map.of(
                    "code", "invalid_input", "message", String.valueOf(error.getMessage())))));
            System.exit(2);
        }
    }

    static Response run(Path path, Request request) throws IOException {
        validate(request);
        long start = System.nanoTime();
        List<List<Double>> rows = load(path, request.attributes());
        boolean rejection = request.method().endsWith("_rejection");
        Engine engine = (request.method().equals("fips") || CONSTRAINED.contains(request.method()))
                ? new ConstrainedEngine(rows, request)
                : new IntervalEngine(rows, request.method(), request.seed());
        long prepared = System.nanoTime();
        int cap = rejection && request.maxAttempts() != null
                ? request.maxAttempts() : (rejection ? request.sampleCount() * 100 : request.sampleCount());
        var patterns = new ArrayList<Pattern>();
        int attempts = 0;
        while (attempts < cap && patterns.size() < request.sampleCount()) {
            Pattern pattern = engine.draw();
            attempts++;
            if (!rejection || satisfies(pattern, request)) {
                patterns.add(pattern);
            }
        }
        return new Response(1, patterns, prepared - start, System.nanoTime() - prepared,
                attempts, rejection ? attempts - patterns.size() : null,
                patterns.size() == request.sampleCount());
    }

    private static void validate(Request request) {
        if (request == null || request.version() != 1 || request.method() == null
                || request.sampleCount() < 1 || request.sampleCount() > 10_000
                || request.attributes() == null || request.attributes().isEmpty()
                || request.attributes().stream().anyMatch(name -> name == null || name.isBlank())
                || new HashSet<>(request.attributes()).size() != request.attributes().size()) {
            throw new IllegalArgumentException("Invalid version, method, sample count or attributes");
        }
        if (request.maxAttempts() != null
                && (request.maxAttempts() < 1 || request.maxAttempts() > 1_000_000)) {
            throw new IllegalArgumentException("Invalid attempt limit");
        }
        if (request.constraints() == null
                || (!CONSTRAINED.contains(request.method()) && !request.constraints().isEmpty())) {
            throw new IllegalArgumentException("Invalid constraints for the selected method");
        }
        for (var constraint : request.constraints()) {
            if (constraint == null || constraint.operator() == null
                    || !request.attributes().contains(constraint.attribute())
                    || !Double.isFinite(constraint.value())) {
                throw new IllegalArgumentException("Invalid constraint");
            }
        }
    }

    private static List<List<Double>> load(Path path, List<String> attributes) throws IOException {
        try (var reader = Files.newBufferedReader(path)) {
            String header = reader.readLine();
            if (header == null) {
                throw new IllegalArgumentException("Empty TSV");
            }
            var columns = List.of(header.split("\t", -1));
            if (new HashSet<>(columns).size() != columns.size()) {
                throw new IllegalArgumentException("Duplicate TSV column name");
            }
            var indices = attributes.stream().map(columns::indexOf).toList();
            if (indices.contains(-1)) {
                throw new IllegalArgumentException("Selected attribute missing from TSV");
            }
            var rows = new ArrayList<List<Double>>();
            String line;
            while ((line = reader.readLine()) != null) {
                String[] fields = line.split("\t", -1);
                int lineNumber = rows.size() + 2;
                if (fields.length != columns.size()) {
                    throw new IllegalArgumentException("Wrong number of fields on line " + lineNumber);
                }
                var row = new ArrayList<Double>(indices.size());
                for (int index : indices) {
                    double value;
                    try {
                        value = Double.parseDouble(fields[index]);
                    } catch (NumberFormatException error) {
                        throw new IllegalArgumentException(
                                "Missing or non-numeric value on line " + lineNumber
                                        + " in " + columns.get(index));
                    }
                    if (!Double.isFinite(value)) {
                        throw new IllegalArgumentException("Non-finite value on line " + lineNumber);
                    }
                    row.add(value == 0 ? 0.0 : value);
                }
                rows.add(row);
            }
            if (rows.isEmpty()) {
                throw new IllegalArgumentException("TSV contains no data rows");
            }
            return rows;
        }
    }

    static boolean satisfies(Pattern pattern, Request request) {
        for (var constraint : request.constraints()) {
            int index = request.attributes().indexOf(constraint.attribute()) * 2;
            double lower = pattern.bounds().get(index);
            double upper = pattern.bounds().get(index + 1);
            double value = constraint.value();
            boolean matches = switch (constraint.operator()) {
                case INCLUDE -> lower <= value && upper >= value;
                case EXCLUDE -> lower > value || upper < value;
                case GT -> lower > value;
                case GTE -> lower >= value;
                case LT -> upper < value;
                case LTE -> upper <= value;
            };
            if (!matches) {
                return false;
            }
        }
        return true;
    }
}
