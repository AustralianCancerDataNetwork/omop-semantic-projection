"""Read the configured site catalogues and named external maps."""

from pathlib import Path
from typing import Annotated, ClassVar, Self

from oa_configurator import PackageConfigBase, StackConfig
from pydantic import Field, PrivateAttr, StrictInt, TypeAdapter, ValidationError

type MapValues = dict[
    str, StrictInt | Annotated[float, Field(strict=True, allow_inf_nan=False)]
]

_MAP_VALUES = TypeAdapter(MapValues)


class ProjectionConfig(PackageConfigBase):
    tool_name: ClassVar[str] = "omop_semantic_projection"

    site_catalogues: tuple[Path, ...] = ()
    external_maps: dict[str, Path | MapValues] = Field(default_factory=dict)

    _base_dir: Path | None = PrivateAttr(default=None)

    @classmethod
    def validate_candidate(cls, config: StackConfig) -> Self:
        candidate = super().validate_candidate(config)
        if config.loaded_path is not None:
            candidate._base_dir = config.loaded_path.parent
        return candidate

    def _resolve_path(self, path: Path) -> Path:
        return ((self._base_dir or Path.cwd()) / path.expanduser()).resolve()

    def catalogue_paths(self) -> tuple[Path, ...]:
        return tuple(self._resolve_path(path) for path in self.site_catalogues)

    def load_external_maps(self) -> dict[str, MapValues]:
        return {
            name: self._load_map(name, value) if isinstance(value, Path) else value
            for name, value in self.external_maps.items()
        }

    def _load_map(self, name: str, configured_path: Path) -> MapValues:
        path = self._resolve_path(configured_path)
        try:
            return _MAP_VALUES.validate_json(path.read_bytes())
        except OSError as exc:
            raise ValueError(
                f"Could not read external map {name!r} from {path}."
            ) from exc
        except ValidationError:
            raise ValueError(
                f"Invalid external map {name!r} in {path}. "
                "Expected a JSON object mapping source codes to finite numbers."
            ) from None
