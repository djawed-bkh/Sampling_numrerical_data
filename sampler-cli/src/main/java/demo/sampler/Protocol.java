package demo.sampler;

import java.math.BigDecimal;
import java.util.List;

public final class Protocol {
    private Protocol() {}

    public enum Operator { INCLUDE, EXCLUDE, GT, GTE, LT, LTE }

    public record Constraint(String attribute, Operator operator, double value) {}

    public record Request(int version, String method, int sampleCount, int seed,
                          List<String> attributes, List<Constraint> constraints,
                          Integer maxAttempts) {}

    public record Pattern(List<Double> bounds, List<Integer> coverage,
                          double frequency, BigDecimal volume) {}

    public record Response(int version, List<Pattern> patterns, long preparationNanos,
                           long drawNanos, int attempts, Integer rejections,
                           boolean complete) {}

    public interface Engine {
        Pattern draw();
    }
}
