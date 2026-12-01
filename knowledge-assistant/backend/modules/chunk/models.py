from dataclasses import dataclass


class ChunkConfigError(Exception):
    """分块配置不合法。"""


@dataclass
class Chunk:
    """分块后的知识单元，可独立参与向量化与检索。"""

    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    heading_path: str = ""
    source_type: str = ""
    source_file: str = ""
    page_start: int | None = None
    page_end: int | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    chunk_size: int = 0
    chunking_version: str = "v1"


@dataclass
class ChunkConfig:
    """分块参数配置，长度单位为字符。"""

    chunk_size: int = 600
    chunk_overlap: int = 100
    min_chunk_size: int = 150
    max_chunk_size: int = 800

    def __post_init__(self):
        # shortcut: 长度按字符计，接入 Embedding 后再补 Token 校验
        for name, value in (
            ("chunk_size", self.chunk_size),
            ("chunk_overlap", self.chunk_overlap),
            ("min_chunk_size", self.min_chunk_size),
            ("max_chunk_size", self.max_chunk_size),
        ):
            # bool 是 int 的子类，必须先于整数判断排除
            if isinstance(value, bool) or not isinstance(value, int):
                raise ChunkConfigError(f"{name} 必须为整数：{value!r}")
        if self.min_chunk_size <= 0:
            raise ChunkConfigError(
                f"min_chunk_size 必须为正数：{self.min_chunk_size}"
            )
        if self.min_chunk_size > self.chunk_size:
            raise ChunkConfigError(
                f"min_chunk_size（{self.min_chunk_size}）"
                f"不能大于 chunk_size（{self.chunk_size}）"
            )
        if self.chunk_size > self.max_chunk_size:
            raise ChunkConfigError(
                f"chunk_size（{self.chunk_size}）"
                f"不能大于 max_chunk_size（{self.max_chunk_size}）"
            )
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ChunkConfigError(
                f"chunk_overlap（{self.chunk_overlap}）"
                f"必须满足 0 <= chunk_overlap < chunk_size（{self.chunk_size}）"
            )
