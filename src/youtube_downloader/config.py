"""Runtime settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    """Settings shared by the CLI, GUI, and processing pipeline."""

    output_dir: Path = Path("downloads")
    model_name: str = "small.en"
    max_height: int = 1080
    mp3_quality: int = 2
    device: str = "cpu"
    compute_type: str = "int8"

    def normalized(self) -> Settings:
        return Settings(
            output_dir=self.output_dir.expanduser().resolve(),
            model_name=self.model_name,
            max_height=self.max_height,
            mp3_quality=self.mp3_quality,
            device=self.device,
            compute_type=self.compute_type,
        )
