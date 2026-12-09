package demo.sampler.constrained;

import ConstraintNewList.*;
import demo.sampler.Protocol.Engine;
import demo.sampler.Protocol.Pattern;
import demo.sampler.Protocol.Request;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;

public final class ConstrainedEngine implements Engine {
    private final Supplier<IP> sampler;

    public ConstrainedEngine(List<List<Double>> rows, Request request) {
        Database database = new Database(rows);
        database.setDBInfos();
        database.setDistinctValues();
        sampler = switch (request.method()) {
            case "cfips" -> prepareCfips(database, request);
            case "fips", "fips_rejection" -> new FIPS(database, request.seed())::drawIP;
            case "random_rejection" -> new RandomIPSampling(database, request.seed())::drawIP;
            default -> throw new IllegalArgumentException("Unknown constrained method");
        };
    }

    private Supplier<IP> prepareCfips(Database database, Request request) {
        var constraints = new ArrayList<Constraint>();
        for (var constraint : request.constraints()) {
            int index = request.attributes().indexOf(constraint.attribute());
            double value = constraint.value();
            constraints.add(switch (constraint.operator()) {
                case INCLUDE -> new Inclusion(index, value);
                case EXCLUDE -> new Exclusion(index, value);
                case GT -> new Sup(index, value);
                case GTE -> new SupEq(index, value);
                case LT -> new Inf(index, value);
                case LTE -> new InfEq(index, value);
            });
        }
        var cfips = new OptimizedCFips(database, request.seed(), constraints);
        if (cfips.ObjectstotalWeight.signum() <= 0) {
            throw new IllegalArgumentException("No covered pattern satisfies the constraints");
        }
        return cfips::drawIP;
    }

    @Override
    public Pattern draw() {
        IP ip = sampler.get();
        return new Pattern(ip.getIP(), ip.getCoverage(), ip.getFrequency(), ip.getVolume());
    }
}
