package demo.sampler.interval;

import demo.sampler.Protocol.Engine;
import demo.sampler.Protocol.Pattern;
import java.util.List;
import java.util.function.Supplier;

public final class IntervalEngine implements Engine {
    private final Supplier<IP> sampler;

    public IntervalEngine(List<List<Double>> rows, String method, int seed) {
        Database database = new Database(rows);
        database.setDBInfos();
        database.setDistinctValues();
        if (method.equals("hfips") && database.getDistinctValues().stream()
                .anyMatch(values -> values.size() < 2)) {
            throw new IllegalArgumentException("HFIPS requires variation in every attribute");
        }
        sampler = switch (method) {
            case "hfips" -> new HFIPS(database, seed)::drawIP;
            case "random_covered" -> new Uniform(database, seed)::drawIP;
            case "random_unrestricted" -> new TotalyRandomIPSampling(database, seed)::drawIP;
            default -> throw new IllegalArgumentException("Unknown interval method: " + method);
        };
    }

    @Override
    public Pattern draw() {
        IP ip = sampler.get();
        return new Pattern(ip.getIP(), ip.getCoverage(), ip.getFrequency(), ip.getVolume());
    }
}
