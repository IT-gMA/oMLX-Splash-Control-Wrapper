from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

DEFAULT_MAX_HEADER_BYTES = 64 * 1024 * 1024
MAX_CONFIG_BYTES = 8 * 1024 * 1024
MAX_INDEX_BYTES = 64 * 1024 * 1024

_QWEN_ROUTED_EXPERT = re.compile(
    r"^language_model\.model\.layers\.(\d+)\.mlp\.switch_mlp\."
    r"(?:gate_proj|up_proj|down_proj)\.(?:weight|scales|biases)$"
)
_INKLING_ROUTED_EXPERT = re.compile(
    r"^model\.layers\.(\d+)\.mlp\.experts\."
    r"(?:w13|w2)\.(?:weight|scales|biases|global_scale)$"
)
_KNOWN_MOE_TYPES = frozenset(
    {
        "qwen4_moe_text",
        "qwen4_exp_text",
        "qwen3_5_moe_text",
        "inkling2_loop_text",
    }
)
_KNOWN_PLE_TYPES = frozenset({"qwen4_moe_text", "qwen4_exp_text"})
_KNOWN_DENSE_TYPES = frozenset({"qwen3_5_text", "flint"})
_GGUF_ROUTED_EXPERT = re.compile(
    r"^blk\.(\d+)\.ffn_(?:gate|up|down)_exps\.(?:weight|scales|biases)$"
)
_GGUF_SCALARS = {
    0: ("<B", 1),
    1: ("<b", 1),
    2: ("<H", 2),
    3: ("<h", 2),
    4: ("<I", 4),
    5: ("<i", 4),
    6: ("<f", 4),
    7: ("<?", 1),
    10: ("<Q", 8),
    11: ("<q", 8),
    12: ("<d", 8),
}
# type id: (name, values per block, bytes per block)
_GGUF_TYPES = {
    0: ("F32", 1, 4),
    1: ("F16", 1, 2),
    2: ("Q4_0", 32, 18),
    3: ("Q4_1", 32, 20),
    6: ("Q5_0", 32, 22),
    7: ("Q5_1", 32, 24),
    8: ("Q8_0", 32, 34),
    9: ("Q8_1", 32, 36),
    10: ("Q2_K", 256, 84),
    11: ("Q3_K", 256, 110),
    12: ("Q4_K", 256, 144),
    13: ("Q5_K", 256, 176),
    14: ("Q6_K", 256, 210),
    15: ("Q8_K", 256, 292),
    16: ("IQ2_XXS", 256, 66),
    17: ("IQ2_XS", 256, 74),
    18: ("IQ3_XXS", 256, 98),
    19: ("IQ1_S", 256, 50),
    20: ("IQ4_NL", 32, 18),
    21: ("IQ3_S", 256, 110),
    22: ("IQ2_S", 256, 82),
    23: ("IQ4_XS", 256, 136),
    24: ("I8", 1, 1),
    25: ("I16", 1, 2),
    26: ("I32", 1, 4),
    27: ("I64", 1, 8),
    28: ("F64", 1, 8),
    29: ("IQ1_M", 256, 56),
    30: ("BF16", 1, 2),
    34: ("TQ1_0", 256, 54),
    35: ("TQ2_0", 256, 66),
    39: ("MXFP4", 32, 17),
    40: ("NVFP4", 64, 36),
    41: ("Q1_0", 128, 18),
    42: ("Q2_0", 64, 18),
    43: ("F8_E4M3", 1, 1),
}
MAX_GGUF_KEY_COUNT = 1 << 20
MAX_GGUF_STRING_BYTES = 64 * 1024 * 1024
MAX_GGUF_ARRAY_COUNT = 1 << 26
MAX_GGUF_TENSOR_COUNT = 1 << 20
MAX_GGUF_DIMENSIONS = 8
_SAFETENSORS_SINGLE = "model.safetensors"
_GGUF_UNKNOWN_PREFIX = "GGUF_UNKNOWN:"


class MetadataError(ValueError):
    """Raised when checkpoint metadata is malformed or unsafe to inspect."""


@dataclass(frozen=True)
class Capability:
    state: str
    reason: str = ""
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TensorInfo:
    name: str
    dtype: str
    shape: tuple[int, ...]
    start: int
    end: int
    shard: str

    @property
    def byte_length(self) -> int:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["shape"] = list(self.shape)
        data["byte_length"] = self.byte_length
        return data


@dataclass(frozen=True)
class CheckpointMetadata:
    model_id: str | None
    checkpoint_path: str
    format: str
    architecture: str | None
    checkpoint_bytes: int
    tensor_bytes: int
    routed_expert_bytes: int | None
    ple_table_bytes: int | None
    ple_tensor_count: int | None
    expert_tensor_count: int | None
    tensor_count: int
    shard_count: int
    fingerprint: str
    moe: Capability
    ple: Capability
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "checkpoint_path": self.checkpoint_path,
            "format": self.format,
            "architecture": self.architecture,
            "checkpoint_bytes": self.checkpoint_bytes,
            "tensor_bytes": self.tensor_bytes,
            "routed_expert_bytes": self.routed_expert_bytes,
            "ple_table_bytes": self.ple_table_bytes,
            "ple_tensor_count": self.ple_tensor_count,
            "expert_tensor_count": self.expert_tensor_count,
            "tensor_count": self.tensor_count,
            "shard_count": self.shard_count,
            "fingerprint": self.fingerprint,
            "moe": self.moe.to_dict(),
            "ple": self.ple.to_dict(),
            "warnings": list(self.warnings),
        }


def _read_json(path: Path, limit: int, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise MetadataError(f"could not stat {label}: {path}") from exc
    if size > limit:
        raise MetadataError(f"{label} exceeds {limit} bytes")
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetadataError(f"could not parse {label}: {path}") from exc
    if not isinstance(value, dict):
        raise MetadataError(f"{label} must be a JSON object")
    return value, raw


def _safe_relative(root: Path, name: str) -> Path:
    relative = Path(name)
    if not name or relative.is_absolute() or ".." in relative.parts or "." in relative.parts:
        raise MetadataError(f"unsafe checkpoint shard path: {name!r}")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise MetadataError(f"checkpoint shard escapes its model directory: {name!r}") from exc
    return candidate


def _read_safetensors_header(
    root: Path,
    shard_name: str,
    max_header_bytes: int,
) -> tuple[dict[str, Any], bytes, int, int]:
    shard_path = _safe_relative(root, shard_name)
    try:
        file_size = shard_path.stat().st_size
        with shard_path.open("rb") as stream:
            prefix = stream.read(8)
            if len(prefix) != 8:
                raise MetadataError(f"truncated safetensors prefix: {shard_name}")
            header_length = struct.unpack("<Q", prefix)[0]
            if header_length > max_header_bytes:
                raise MetadataError(f"safetensors header exceeds limit: {shard_name}")
            if header_length > file_size - 8:
                raise MetadataError(f"safetensors header exceeds file: {shard_name}")
            raw = stream.read(header_length)
    except OSError as exc:
        raise MetadataError(f"could not read safetensors shard: {shard_name}") from exc
    if len(raw) != header_length:
        raise MetadataError(f"truncated safetensors header: {shard_name}")
    try:
        header = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetadataError(f"invalid safetensors header: {shard_name}") from exc
    if not isinstance(header, dict):
        raise MetadataError(f"safetensors header is not an object: {shard_name}")
    return header, raw, 8 + header_length, file_size


def _parse_tensor(
    name: str,
    value: Any,
    shard_name: str,
    data_size: int,
) -> TensorInfo:
    if not isinstance(value, dict):
        raise MetadataError(f"invalid tensor descriptor for {name}")
    dtype = value.get("dtype")
    shape = value.get("shape")
    offsets = value.get("data_offsets")
    if not isinstance(dtype, str) or not isinstance(shape, list):
        raise MetadataError(f"invalid tensor shape or dtype for {name}")
    if any(isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in shape):
        raise MetadataError(f"invalid tensor dimensions for {name}")
    if (
        not isinstance(offsets, list)
        or len(offsets) != 2
        or any(isinstance(item, bool) or not isinstance(item, int) for item in offsets)
    ):
        raise MetadataError(f"invalid tensor offsets for {name}")
    start, end = offsets
    if start < 0 or start > end or end > data_size:
        raise MetadataError(f"tensor offsets exceed shard for {name}")
    return TensorInfo(name, dtype, tuple(shape), start, end, shard_name)


def _checkpoint_file_names(root: Path) -> tuple[dict[str, str], bytes, int] | None:
    index_path = root / "model.safetensors.index.json"
    single_path = root / _SAFETENSORS_SINGLE
    if index_path.is_file():
        index, raw = _read_json(index_path, MAX_INDEX_BYTES, "safetensors index")
        weight_map = index.get("weight_map")
        if not isinstance(weight_map, dict) or not weight_map:
            raise MetadataError("safetensors index has no weight_map")
        if any(not isinstance(key, str) or not isinstance(value, str) for key, value in weight_map.items()):
            raise MetadataError("safetensors index contains a non-string tensor mapping")
        return weight_map, raw, len(set(weight_map.values()))
    if single_path.is_file():
        return {}, b"", 1
    return None


def _architecture(config: dict[str, Any]) -> str | None:
    text = config.get("text_config")
    if isinstance(text, dict) and isinstance(text.get("model_type"), str):
        return text["model_type"]
    value = config.get("model_type")
    return value if isinstance(value, str) else None


def _is_routed_expert_tensor(architecture: str | None, name: str) -> bool:
    if architecture in {"qwen4_moe_text", "qwen4_exp_text", "qwen3_5_moe_text"}:
        return _QWEN_ROUTED_EXPERT.match(name) is not None
    if architecture == "inkling2_loop_text":
        return _INKLING_ROUTED_EXPERT.match(name) is not None
    return False


def _expert_records(
    architecture: str | None, tensors: dict[str, TensorInfo]
) -> list[TensorInfo]:
    return [
        tensor
        for tensor in tensors.values()
        if _is_routed_expert_tensor(architecture, tensor.name)
        or (
            architecture in _KNOWN_MOE_TYPES
            and _GGUF_ROUTED_EXPERT.match(tensor.name) is not None
        )
    ]


def _ple_records(
    architecture: str | None, tensors: dict[str, TensorInfo]
) -> list[TensorInfo]:
    if architecture not in _KNOWN_PLE_TYPES:
        return []
    return [
        tensor
        for tensor in tensors.values()
        if ".ngram_embedding." in tensor.name
        or tensor.name == "per_layer_token_embd.weight"
    ]


def _verified_bytes(records: list[TensorInfo]) -> int | None:
    if not records or any(
        record.dtype.startswith(_GGUF_UNKNOWN_PREFIX) for record in records
    ):
        return None
    return sum(record.byte_length for record in records)


def _moe_capability(
    architecture: str | None, records: list[TensorInfo]
) -> Capability:
    if architecture in _KNOWN_DENSE_TYPES:
        return Capability("unsupported", "dense architecture has no routed-expert store")
    if architecture not in _KNOWN_MOE_TYPES:
        return Capability("unknown", "architecture mapping is not verified")
    if any(record.dtype.startswith(_GGUF_UNKNOWN_PREFIX) for record in records):
        return Capability("unknown", "routed-expert GGUF quantization type is not verified")
    if not records:
        return Capability("unsupported", "checkpoint has no recognized routed-expert tensors")
    return Capability(
        "supported",
        "routed-expert tensors were found in the verified checkpoint layout",
        tuple(record.name for record in records[:3]),
    )


def _ple_capability(architecture: str | None, records: list[TensorInfo]) -> Capability:
    if architecture in _KNOWN_DENSE_TYPES or architecture in _KNOWN_MOE_TYPES - _KNOWN_PLE_TYPES:
        return Capability(
            "unsupported", "architecture does not have the supported PLE table"
        )
    if architecture not in _KNOWN_PLE_TYPES:
        return Capability("unknown", "architecture mapping is not verified")
    if any(record.dtype.startswith(_GGUF_UNKNOWN_PREFIX) for record in records):
        return Capability("unknown", "PLE GGUF quantization type is not verified")
    if not records:
        return Capability("unsupported", "checkpoint has no recognized PLE table")
    return Capability(
        "supported",
        "PLE n-gram table tensors were found in the verified checkpoint layout",
        tuple(record.name for record in records[:3]),
    )


def _feature_capabilities(
    architecture: str | None,
    tensors: dict[str, TensorInfo],
) -> tuple[Capability, Capability, int | None, int | None, int | None, int | None]:
    experts = _expert_records(architecture, tensors)
    ple_tables = _ple_records(architecture, tensors)
    return (
        _moe_capability(architecture, experts),
        _ple_capability(architecture, ple_tables),
        _verified_bytes(experts),
        _verified_bytes(ple_tables),
        len(experts),
        len(ple_tables),
    )


def inspect_safetensors(
    root: Path,
    model_id: str | None,
    config: dict[str, Any],
    config_raw: bytes,
    max_header_bytes: int,
) -> CheckpointMetadata:
    file_contract = _checkpoint_file_names(root)
    if file_contract is None:
        raise MetadataError("checkpoint has no supported safetensors model file")
    weight_map, index_raw, shard_count = file_contract

    if weight_map:
        shard_names = sorted(set(weight_map.values()))
    else:
        shard_names = [_SAFETENSORS_SINGLE]
        header, _, _, _ = _read_safetensors_header(root, shard_names[0], max_header_bytes)
        weight_map = {
            name: shard_names[0]
            for name in header
            if name != "__metadata__" and isinstance(name, str)
        }

    tensors: dict[str, TensorInfo] = {}
    checkpoint_bytes = 0
    fingerprint_input = hashlib.sha256()
    fingerprint_input.update(config_raw)
    fingerprint_input.update(index_raw)
    for shard_name in shard_names:
        header, raw_header, data_start, file_size = _read_safetensors_header(
            root, shard_name, max_header_bytes
        )
        checkpoint_bytes += file_size
        fingerprint_input.update(shard_name.encode("utf-8"))
        fingerprint_input.update(file_size.to_bytes(16, "big"))
        fingerprint_input.update(hashlib.sha256(raw_header).digest())
        shard_path = _safe_relative(root, shard_name)
        stat = shard_path.stat()
        fingerprint_input.update(stat.st_mtime_ns.to_bytes(16, "big", signed=False))
        expected = [name for name, mapped in weight_map.items() if mapped == shard_name]
        data_size = file_size - data_start
        for name in expected:
            if name in tensors:
                raise MetadataError(f"duplicate tensor in checkpoint: {name}")
            if name not in header:
                raise MetadataError(f"index tensor missing from shard header: {name}")
            tensors[name] = _parse_tensor(name, header[name], shard_name, data_size)

    for shard_name in shard_names:
        extents = sorted((v.start, v.end) for v in tensors.values() if v.shard == shard_name and v.end > v.start)
        if any(right[0] < left[1] for left, right in zip(extents, extents[1:])):
            raise MetadataError("overlapping tensor storage in safetensors shard")
    architecture = _architecture(config)
    moe, ple, expert_bytes, ple_bytes, expert_count, ple_count = _feature_capabilities(
        architecture, tensors
    )
    fingerprint = fingerprint_input.hexdigest()
    return CheckpointMetadata(
        model_id=model_id,
        checkpoint_path=str(root),
        format="safetensors",
        architecture=architecture,
        checkpoint_bytes=checkpoint_bytes,
        tensor_bytes=sum(tensor.byte_length for tensor in tensors.values()),
        routed_expert_bytes=expert_bytes,
        ple_table_bytes=ple_bytes,
        ple_tensor_count=ple_count if ple.state != "unknown" else None,
        expert_tensor_count=expert_count if moe.state != "unknown" else None,
        tensor_count=len(tensors),
        shard_count=shard_count,
        fingerprint=fingerprint,
        moe=moe,
        ple=ple,
    )


class _GgufReader:
    def __init__(self, stream: Any):
        self.stream = stream

    def take(self, size: int) -> bytes:
        data = self.stream.read(size)
        if len(data) != size:
            raise MetadataError("truncated GGUF header")
        return data

    def scalar(self, fmt: str) -> Any:
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def length(self, maximum: int) -> int:
        value = self.scalar("<Q")
        if value > maximum:
            raise MetadataError("GGUF header length exceeds limit")
        return value

    def string(self) -> str:
        raw = self.take(self.length(MAX_GGUF_STRING_BYTES))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise MetadataError("GGUF string is not valid UTF-8") from exc

    def value(self, kind: int, keep: bool = False) -> Any:
        if kind in _GGUF_SCALARS:
            return self.scalar(_GGUF_SCALARS[kind][0])
        if kind == 8:
            return self.string()
        if kind != 9:
            raise MetadataError(f"unknown GGUF metadata type {kind}")
        item_kind = self.scalar("<I")
        count = self.length(MAX_GGUF_ARRAY_COUNT)
        if keep:
            return [self.value(item_kind, keep=True) for _ in range(count)]
        if item_kind == 8:
            for _ in range(count):
                self.string()
        elif item_kind in _GGUF_SCALARS:
            self.stream.seek(_GGUF_SCALARS[item_kind][1] * count, 1)
        else:
            raise MetadataError(f"unsupported GGUF array type {item_kind}")
        return None


def _gguf_part_name(name: Any) -> Path:
    if not isinstance(name, str):
        raise MetadataError("omlx_gguf part name must be a string")
    lexical = Path(name)
    if not name or lexical.is_absolute() or ".." in lexical.parts or "." in lexical.parts:
        raise MetadataError(f"unsafe GGUF part path: {name!r}")
    if lexical.suffix.lower() != ".gguf":
        raise MetadataError(f"invalid GGUF part: {name}")
    return lexical


def _validate_gguf_part(directory: Path, allowed_root: Path, name: Any) -> Path:
    lexical = _gguf_part_name(name)
    try:
        path = (directory / lexical).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise MetadataError(f"invalid GGUF part: {name}") from exc
    try:
        path.relative_to(allowed_root)
    except ValueError as exc:
        raise MetadataError(
            f"GGUF part resolves outside its authorized model root: {name!r}"
        ) from exc
    if not path.is_file():
        raise MetadataError(f"invalid GGUF part: {name}")
    return path


def _validate_generated_gguf_link(root: Path, name: Any, source: Path) -> Path:
    lexical = _gguf_part_name(name)
    path = root / lexical
    if not path.is_symlink():
        raise MetadataError(f"generated GGUF part is not a symlink: {name}")
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise MetadataError(f"invalid generated GGUF part: {name}") from exc
    if resolved != source or not path.is_file():
        raise MetadataError(
            f"generated GGUF part does not link to its source_parts entry: {name}"
        )
    return path


def _gguf_source_paths(root: Path, source: dict[str, Any]) -> list[Path]:
    directory_value = source.get("directory")
    parts = source.get("parts")
    if not isinstance(directory_value, str) or not isinstance(parts, list) or not parts:
        raise MetadataError("omlx_gguf source lacks parts or directory")
    directory = Path(directory_value).expanduser().resolve()
    if not directory.is_dir():
        raise MetadataError(f"GGUF source directory does not exist: {directory}")
    allowed_root = directory.parent.parent if directory.parent.name == "snapshots" else directory
    source_parts = source.get("source_parts")
    if source_parts is None:
        source_names = parts
    elif (
        not isinstance(source_parts, list)
        or not source_parts
        or len(source_parts) != len(parts)
    ):
        raise MetadataError("omlx_gguf source_parts must match generated parts")
    else:
        source_names = source_parts
    paths = [
        _validate_gguf_part(directory, allowed_root, name)
        for name in source_names
    ]
    if len(set(paths)) != len(paths):
        raise MetadataError("omlx_gguf source contains duplicate parts")
    if source_parts is not None:
        generated = [
            _validate_generated_gguf_link(root, name, original)
            for name, original in zip(parts, paths, strict=True)
        ]
        if len(set(generated)) != len(generated):
            raise MetadataError("omlx_gguf generated parts contains duplicates")
    return paths


def _gguf_paths(root: Path, config: dict[str, Any]) -> list[Path]:
    source = config.get("omlx_gguf")
    if isinstance(source, dict):
        return _gguf_source_paths(root, source)
    paths = sorted(root.glob("*.gguf"))
    if paths:
        return paths
    raise MetadataError("checkpoint has no GGUF source parts")


def validate_checkpoint_provenance(path: str | Path, roots: Sequence[Path]) -> None:
    """Require a checkpoint or generated GGUF source to live under model roots."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise MetadataError(f"checkpoint directory does not exist: {root}")
    allowed = tuple(Path(item).expanduser().resolve() for item in roots)
    if any(root.is_relative_to(item) for item in allowed):
        return
    config, _ = _read_json(root / "config.json", MAX_CONFIG_BYTES, "model config")
    source = config.get("omlx_gguf")
    if not isinstance(source, dict):
        raise MetadataError("checkpoint is outside configured model roots")
    paths = _gguf_source_paths(root, source)
    if any(not any(item.is_relative_to(root_item) for root_item in allowed) for item in paths):
        raise MetadataError("generated GGUF source is outside configured model roots")


def _gguf_tensor_bytes(type_id: int, dimensions: tuple[int, ...]) -> tuple[str, int | None]:
    type_info = _GGUF_TYPES.get(type_id)
    if type_info is None:
        return f"GGUF_UNKNOWN:{type_id}", None
    name, block_values, block_bytes = type_info
    element_count = 1
    for dimension in dimensions:
        element_count *= dimension
    if element_count % block_values:
        raise MetadataError(
            f"GGUF {name} tensor element count is not divisible by {block_values}"
        )
    return name, element_count // block_values * block_bytes


def _validated_alignment(value: Any) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
        or value > 1 << 30
        or value & (value - 1)
    ):
        raise MetadataError("GGUF alignment must be a power of two")
    return value


def _read_gguf_metadata(reader: _GgufReader, count: int) -> int:
    alignment = 32
    keys: set[str] = set()
    for _ in range(count):
        key = reader.string()
        if key in keys:
            raise MetadataError(f"duplicate GGUF metadata key: {key}")
        keys.add(key)
        kind = reader.scalar("<I")
        keep = key == "general.alignment"
        value = reader.value(kind, keep=keep)
        if keep:
            alignment = _validated_alignment(value)
    return alignment


def _read_gguf_descriptor(
    reader: _GgufReader, names: set[str]
) -> tuple[str, tuple[int, ...], int, int]:
    name = reader.string()
    if name in names:
        raise MetadataError(f"duplicate GGUF tensor descriptor: {name}")
    names.add(name)
    dimensions = reader.scalar("<I")
    if dimensions == 0 or dimensions > MAX_GGUF_DIMENSIONS:
        raise MetadataError(f"GGUF tensor has invalid dimensions: {name}")
    shape = tuple(reader.scalar("<Q") for _ in range(dimensions))
    if any(dimension <= 0 for dimension in shape):
        raise MetadataError(f"GGUF tensor has invalid dimensions: {name}")
    return name, shape, reader.scalar("<I"), reader.scalar("<Q")


def _read_gguf_header(
    path: Path, max_header_bytes: int
) -> tuple[list[tuple[str, tuple[int, ...], int, int]], int, int, bytes, int]:
    try:
        file_size = path.stat().st_size
        with path.open("rb") as stream:
            reader = _GgufReader(stream)
            if reader.take(4) != b"GGUF":
                raise MetadataError(f"invalid GGUF magic: {path}")
            version = reader.scalar("<I")
            if version not in {2, 3}:
                raise MetadataError(f"unsupported GGUF version {version}")
            tensor_count = reader.scalar("<Q")
            if tensor_count > MAX_GGUF_TENSOR_COUNT:
                raise MetadataError("GGUF tensor count exceeds limit")
            alignment = _read_gguf_metadata(reader, reader.length(MAX_GGUF_KEY_COUNT))
            names: set[str] = set()
            descriptors = [
                _read_gguf_descriptor(reader, names) for _ in range(tensor_count)
            ]
            header_end = stream.tell()
            if header_end > max_header_bytes:
                raise MetadataError(f"GGUF header exceeds {max_header_bytes} bytes: {path}")
            stream.seek(0)
            digest = hashlib.sha256(stream.read(header_end)).digest()
    except OSError as exc:
        raise MetadataError(f"could not read GGUF file: {path}") from exc
    return descriptors, alignment, header_end, digest, file_size


def _gguf_records(
    path: Path,
    descriptors: list[tuple[str, tuple[int, ...], int, int]],
    data_start: int,
    file_size: int,
) -> dict[str, TensorInfo]:
    data_bytes = file_size - data_start
    records: dict[str, TensorInfo] = {}
    for name, shape, type_id, offset in descriptors:
        dtype, exact = _gguf_tensor_bytes(type_id, shape)
        if offset > data_bytes:
            raise MetadataError(f"GGUF tensor offset exceeds data: {name}")
        byte_length = exact if exact is not None else 0
        available = data_bytes - offset
        if byte_length > available:
            raise MetadataError(
                f"GGUF tensor extent exceeds data: {name} "
                f"(dtype={dtype}, shape={shape}, bytes={byte_length}, available={available})"
            )
        records[name] = TensorInfo(
            name, dtype, shape, offset, offset + byte_length, path.name
        )
    known_extents = sorted(
        (tensor.start, tensor.end, tensor.name)
        for tensor in records.values()
        if tensor.end > tensor.start
    )
    for (_, previous_end, previous_name), (start, _, name) in zip(
        known_extents, known_extents[1:]
    ):
        if start < previous_end:
            raise MetadataError(f"overlapping GGUF tensors: {previous_name} and {name}")
    return records


def _read_gguf_file(path: Path, max_header_bytes: int) -> tuple[dict[str, TensorInfo], bytes, int]:
    descriptors, alignment, header_end, digest, file_size = _read_gguf_header(
        path, max_header_bytes
    )
    data_start = (header_end + alignment - 1) // alignment * alignment
    if data_start > file_size:
        raise MetadataError(f"GGUF data start exceeds file: {path}")
    return _gguf_records(path, descriptors, data_start, file_size), digest, file_size


def inspect_gguf(
    root: Path,
    model_id: str | None,
    config: dict[str, Any],
    config_raw: bytes,
    max_header_bytes: int,
) -> CheckpointMetadata:
    paths = _gguf_paths(root, config)
    tensors: dict[str, TensorInfo] = {}
    checkpoint_bytes = 0
    fingerprint_input = hashlib.sha256()
    fingerprint_input.update(config_raw)
    for path in paths:
        records, header_hash, file_size = _read_gguf_file(path, max_header_bytes)
        checkpoint_bytes += file_size
        fingerprint_input.update(path.name.encode("utf-8"))
        fingerprint_input.update(file_size.to_bytes(16, "big"))
        fingerprint_input.update(header_hash)
        stat = path.stat()
        fingerprint_input.update(stat.st_mtime_ns.to_bytes(16, "big", signed=False))
        for name, tensor in records.items():
            if name in tensors:
                raise MetadataError(f"duplicate GGUF tensor across split parts: {name}")
            tensors[name] = tensor

    architecture = _architecture(config)
    moe, ple, expert_bytes, ple_bytes, expert_count, ple_count = _feature_capabilities(
        architecture, tensors
    )
    unknown_type_count = sum(
        tensor.dtype.startswith(_GGUF_UNKNOWN_PREFIX) for tensor in tensors.values()
    )
    warnings = (
        (f"{unknown_type_count} GGUF tensors use unverified quantization types; tensor byte totals exclude them",)
        if unknown_type_count
        else ()
    )
    return CheckpointMetadata(
        model_id=model_id,
        checkpoint_path=str(root),
        format="gguf",
        architecture=architecture,
        checkpoint_bytes=checkpoint_bytes,
        tensor_bytes=sum(tensor.byte_length for tensor in tensors.values()),
        routed_expert_bytes=expert_bytes,
        ple_table_bytes=ple_bytes,
        ple_tensor_count=ple_count if ple.state != "unknown" else None,
        expert_tensor_count=expert_count if moe.state != "unknown" else None,
        tensor_count=len(tensors),
        shard_count=len(paths),
        fingerprint=fingerprint_input.hexdigest(),
        moe=moe,
        ple=ple,
        warnings=warnings,
    )


def inspect_checkpoint(
    path: str | Path,
    *,
    model_id: str | None = None,
    max_header_bytes: int = DEFAULT_MAX_HEADER_BYTES,
) -> CheckpointMetadata:
    """Inspect a checkpoint's bounded metadata without reading tensor bodies."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise MetadataError(f"checkpoint directory does not exist: {root}")
    config, config_raw = _read_json(root / "config.json", MAX_CONFIG_BYTES, "model config")
    if (root / "model.safetensors.index.json").is_file() or (
        root / _SAFETENSORS_SINGLE
    ).is_file():
        return inspect_safetensors(root, model_id, config, config_raw, max_header_bytes)
    if isinstance(config.get("omlx_gguf"), dict) or any(root.glob("*.gguf")):
        return inspect_gguf(root, model_id, config, config_raw, max_header_bytes)
    raise MetadataError("checkpoint has no recognized safetensors or GGUF files")
