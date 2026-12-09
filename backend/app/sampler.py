import asyncio
import json
import math
import os
from pathlib import Path
from typing import Any, Protocol, get_args

from .models import CONSTRAINED, Method, Run


class Sampler(Protocol):
    async def sample(
        self,
        path: Path,
        run: Run,
        timeout: float,
    ) -> dict[str, Any]: ...


class JavaSampler:
    def __init__(self, method: Method) -> None:
        self.method = method

    async def sample(self, path: Path, run: Run, timeout: float) -> dict[str, Any]:
        settings = path.with_suffix(".json")
        settings.write_text(
            json.dumps(
                {
                    "version": 1,
                    "method": self.method,
                    "sampleCount": run.sample_count,
                    "seed": run.seed,
                    "attributes": run.attributes,
                    "constraints": [
                        constraint.model_dump()
                        for constraint in run.constraints
                        if self.method in CONSTRAINED
                    ],
                    "maxAttempts": run.max_attempts,
                }
            )
        )
        jar = os.getenv("SAMPLER_JAR", "sampler-cli/target/sampler-cli.jar")
        process = await asyncio.create_subprocess_exec(
            "java",
            f"-Xmx{os.getenv('SAMPLER_HEAP', '128m')}",
            "-XX:+UseSerialGC",
            "-jar",
            jar,
            str(path),
            str(settings),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout)
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
        if process.returncode == 2:
            raise ValueError(json.loads(stdout)["error"]["message"])
        if process.returncode != 0:
            raise RuntimeError("Java sampler failed")
        result: dict[str, Any] = json.loads(stdout)
        try:
            finite_volumes = all(math.isfinite(pattern["volume"]) for pattern in result["patterns"])
        except OverflowError:
            finite_volumes = False
        if not finite_volumes:
            raise ValueError("Hypervolume exceeds the numeric range. Enable normalization.")
        return result


METHODS: dict[Method, Sampler] = {}
for method in get_args(Method):
    METHODS[method] = JavaSampler(method)
