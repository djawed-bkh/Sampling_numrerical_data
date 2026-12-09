"""Prepare the pinned Java sources for a single executable JAR."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINES = (
    (
        "interval",
        "interval-patterns-sampling",
        "70bd7841dd9325e363d0ec5a10dc5f2659922005",
        ("Database", "IP", "HFIPS", "Uniform", "TotalyRandomIPSampling"),
    ),
    (
        "constrained",
        "constraint-based-sampling",
        "4dfa9830d50364246337acd77772609f9f020e33",
        ("Database", "IP", "FIPS", "OptimizedCFips", "RandomIPSampling"),
    ),
)


def seed_random(source: str) -> str:
    constructor = """    public TotalyRandomIPSampling(Database dataset) {
        this.dataset = dataset;
    }"""
    if constructor not in source or source.count("Math.random()") != 2:
        raise ValueError("Unexpected upstream random sampler")
    return source.replace(
        constructor,
        """    private final java.util.Random random;

    public TotalyRandomIPSampling(Database dataset, int seed) {
        this.dataset = dataset;
        this.random = new java.util.Random(seed);
    }""",
    ).replace("Math.random()", "random.nextDouble()")


def correct_hfips(source: str) -> str:
    incorrect = "BigDecimal multiplication = BigDecimal.valueOf(Jgm.size() * a);"
    if source.count(incorrect) != 1:
        raise ValueError("Unexpected upstream HFIPS formula")
    # The loop already subtracts once for every admissible upper bound.
    return source.replace(incorrect, "BigDecimal lowerBound = BigDecimal.valueOf(a);").replace(
        "BigDecimal.valueOf(x).subtract(multiplication)",
        "BigDecimal.valueOf(x).subtract(lowerBound)",
    )


def prepare(output: Path) -> None:
    if output.exists():
        shutil.rmtree(output)
    for engine, repository, revision, classes in ENGINES:
        override = os.getenv(f"SAMPLER_{engine.upper()}_REPO")
        checkout = Path(override) if override else ROOT / "upstream" / repository
        actual = subprocess.check_output(
            ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
        ).strip()
        if actual != revision:
            raise ValueError(f"{checkout}: expected {revision}, found {actual}")
        package = output / "demo" / "sampler" / engine
        package.mkdir(parents=True)
        for name in classes:
            filename = f"{name}.java"
            source = read_source(checkout, revision, filename)
            if name == "TotalyRandomIPSampling":
                source = seed_random(source)
            elif name == "HFIPS":
                source = correct_hfips(source)
            (package / filename).write_text(
                f"package demo.sampler.{engine};\n\n{source}", encoding="utf-8"
            )
        if engine == "constrained":
            constraints = output / "ConstraintNewList"
            constraints.mkdir()
            for name in ("Constraint", "Inclusion", "Exclusion", "Inf", "InfEq", "Sup", "SupEq"):
                filename = f"{name}.java"
                source = read_source(checkout, revision, f"ConstraintNewList/{filename}")
                (constraints / filename).write_text(source, encoding="utf-8")


def read_source(checkout: Path, revision: str, filename: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(checkout), "show", f"{revision}:src/{filename}"],
        encoding="utf-8",
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
