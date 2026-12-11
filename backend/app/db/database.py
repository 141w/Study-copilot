"""SQLAlchemy 2.0 typed ORM models + async engine/session factory.

2026-08-27: 全部模型从旧式 ``Column`` 声明迁移到 ``Mapped[]/mapped_column``
类型化风格。纯类型层重构，DDL（列类型/可空性/索引/外键行为）逐字段保持不变；
静态检查从此能直接使用真实字段类型（此前 service/api 层大量
Column[str] vs str 误报由此根除）。

2026-08-29: 连接池参数环境变量化，默认值与 SQLAlchemy 内置默认一致（向后兼容）。
"""

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import UserDefinedType

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
    max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "10")),
    pool_timeout=int(os.environ.get("DB_POOL_TIMEOUT", "30")),
    pool_recycle=int(os.environ.get("DB_POOL_RECYCLE", "3600")),
)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base (SQLAlchemy 2.0 风格，含类型注解映射)。"""


def _utcnow_naive() -> datetime:
    """统一的时间默认值：UTC 当前时刻（去 tzinfo，与既有 NOT NULL 列语义一致）。"""
    return datetime.now(UTC).replace(tzinfo=None)


class _PgVector(UserDefinedType):
    """DDL type for pgvector; TypeDecorator alone renders VARCHAR under create_all."""

    cache_ok = True

    def __init__(self, dimension: int = 768):
        self.dimension = dimension

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dimension})"

    def bind_processor(self, dialect: Any) -> Any:
        def process(value: Any) -> Any:
            if value is None:
                return None
            if isinstance(value, list):
                return "[" + ",".join(str(float(x)) for x in value) + "]"
            return value

        return process


class _Vector(TypeDecorator):
    """pgvector 兼容类型：PostgreSQL 渲染为 vector(N)，SQLite 回退为 JSON 存储。"""

    impl = String
    cache_ok = True

    def __init__(self, dimension: int = 768):
        super().__init__()
        self.dimension = dimension

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PgVector(self.dimension))
        return dialect.type_descriptor(String())

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        """Convert Python list to the DB representation."""
        if value is None:
            return None
        if dialect.name == "postgresql":
            # asyncpg/pgvector expects a string like "[0.1,0.2,...]"
            if isinstance(value, list):
                return "[" + ",".join(str(v) for v in value) + "]"
            return value
        import json as _json

        return _json.dumps(value)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        """Convert DB value back to Python list."""
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value
        import json as _json

        return _json.loads(value)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # ── 双端角色分流（教师端 T1–T5 / 学生端 S1–S4）─────────────────────
    # role: 账号角色。默认注册为 student；教师账号由 CLI 脚本提权。
    # student_no / class_name: 班级维度聚合与学情看板的分组依据（学生注册时可选）。
    role: Mapped[str] = mapped_column(String(16), default="student", server_default="student", index=True)
    student_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    class_name: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    course_space_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_spaces.id", ondelete="SET NULL"), index=True
    )
    filename: Mapped[str] = mapped_column(String)
    file_path: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="pending")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    file_size: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    vectorstore_path: Mapped[str | None] = mapped_column(String)
    # 软删除标记：NULL=正常；非空=回收站（文件与索引保留，可恢复）
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)

    # 阶段二：文档标签（复用 tags 池）
    tags: Mapped[list["Tag"]] = relationship(secondary="document_tags", back_populates="documents")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    # F17：最后活动时间（新消息写入时更新）+ 置顶
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, onupdate=_utcnow_naive)
    is_pinned: Mapped[bool] = mapped_column(default=False)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[str | None] = mapped_column(Text)
    # 语义搜索索引：用户消息写入时计算 embedding，支持历史对话向量检索
    embedding: Mapped[list[float] | None] = mapped_column(_Vector(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class Quiz(Base):
    __tablename__ = "quizzes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    # 批次9修复：课堂来源测验（AI 互动课堂导入）无关联文档，原 NOT NULL 会让
    # sync_quiz_results 的 INSERT 直接 IntegrityError（测试 SQLite 不强制
    # FK 掩盖了该缺陷，生产 PostgreSQL 必炸）。analysis_service 已按
    # `r.document_id or ""` 防御空值，放开可空不影响既有查询
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    question_type: Mapped[str] = mapped_column(String)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[str | None] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    # ── 教师端按班级发布测验（T5）─────────────────────────────────────
    # created_by: 出题教师 id（NULL = 历史/个人测验）。
    # assigned_class: 发布的班级名；非空表示这是「班级待办测验」。
    # concept_ids: 该题挂靠的本体知识点（JSONB），用于按知识点聚合错题率。
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    assigned_class: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    concept_ids: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="ready", server_default="ready")
    version: Mapped[str] = mapped_column(String(32), default="1.0", server_default="1.0")


class QuizResult(Base):
    __tablename__ = "quiz_results"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    quiz_id: Mapped[str] = mapped_column(ForeignKey("quizzes.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    user_answer: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class UserLLMConfig(Base):
    __tablename__ = "user_llm_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String, default="openrouter")
    api_key: Mapped[str | None] = mapped_column(String)
    base_url: Mapped[str | None] = mapped_column(String)
    model_name: Mapped[str] = mapped_column(String, default="gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048)
    context_window: Mapped[int] = mapped_column(Integer, default=262144)
    embedding_model: Mapped[str] = mapped_column(String, default="shibing624/text2vec-base-chinese")
    embedding_dimension: Mapped[int] = mapped_column(Integer, default=768)
    message_format: Mapped[str] = mapped_column(
        String, default="openai"
    )  # openai | anthropic | gemini | ollama
    extra_config: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow_naive,
        onupdate=_utcnow_naive,
    )


# ── Note system & Course Space models ───────────────────────────────────

note_tags = Table(
    "note_tags",
    Base.metadata,
    # 关联表为非映射对象，沿用传统 Column 声明
    Column("note_id", String, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", String, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

# 阶段二：文档标签（同一 tags 池）
document_tags = Table(
    "document_tags",
    Base.metadata,
    Column("document_id", String, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", String, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class CourseSpace(Base):
    """A course space groups notes, documents, and chat sessions for a specific course."""

    __tablename__ = "course_spaces"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    description: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(String, default="#6366f1")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow_naive,
        onupdate=_utcnow_naive,
    )
    version: Mapped[str] = mapped_column(String(32), default="1.0", server_default="1.0")
    # ── 课程绑定桥接（双端架构核心决策）─────────────────────────────────
    # ontology_engine: 该课程走哪套本体底座。
    #   standard  —— 默认，走产品通道 ontology_* 轻量图谱；
    #   netqa_v2_ed8 —— 绑定内置《计算机网络（第 8 版）》课程，路由到
    #                  已通过单测的 netqa 双驱动完整底座（exp_netqa_*）。
    # is_public_course: TRUE 表示全班师生可见的公共课程（教师维护，学生只读）。
    ontology_engine: Mapped[str] = mapped_column(
        String(32), default="standard", server_default="standard", index=True
    )
    is_public_course: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )

    # relationships
    notes: Mapped[list["Note"]] = relationship(
        back_populates="course_space", cascade="all, delete-orphan"
    )


class Tag(Base):
    """Reusable tag for categorizing notes and documents."""

    __tablename__ = "tags"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)

    # relationships
    notes: Mapped[list["Note"]] = relationship(secondary=note_tags, back_populates="tags")
    documents: Mapped[list["Document"]] = relationship(
        secondary="document_tags", back_populates="tags"
    )


class Note(Base):
    """A note belonging to a user, optionally linked to a course space and tagged."""

    __tablename__ = "notes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    course_space_id: Mapped[str | None] = mapped_column(ForeignKey("course_spaces.id"), index=True)
    title: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text, default="")
    note_type: Mapped[str] = mapped_column(String, default="markdown")  # markdown / plain
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow_naive,
        onupdate=_utcnow_naive,
    )
    # 软删除标记：NULL=正常；非空=回收站（可恢复）
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    # pgvector 语义检索：标题+正文 的整篇 embedding（替代本地 FAISS 文件索引）
    embedding: Mapped[list[float] | None] = mapped_column(_Vector(), nullable=True)

    # relationships
    course_space: Mapped["CourseSpace | None"] = relationship(back_populates="notes")
    tags: Mapped[list["Tag"]] = relationship(secondary=note_tags, back_populates="notes")


class AsyncTask(Base):
    """Tracks long-running background tasks (document processing, quiz generation, etc.)."""

    __tablename__ = "async_tasks"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    task_type: Mapped[str] = mapped_column(String)  # e.g., "document_process", "quiz_generate"
    status: Mapped[str] = mapped_column(
        String, default="pending"
    )  # pending / running / completed / failed / cancelled
    progress: Mapped[float] = mapped_column(Float, default=0.0)  # 0.0 ~ 1.0
    result: Mapped[str | None] = mapped_column(Text)  # JSON-encoded result data
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 通知：NULL=未读；非空=已读（仅终态任务产生通知）
    read_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)


class DocumentChunk(Base):
    """Text chunk with embedding for pgvector-based RAG retrieval.

    Replaces file-based FAISS + BM25 indices.  Each row stores one chunk's
    text, its dense embedding in the ``embedding`` vector column, and a JSON
    ``metadata`` bag for auxiliary info (source, page, chunking_method, etc.).
    """

    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(_Vector(), nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    chunk_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    # Phase-2 coords / clean original / breadcrumb / parent flag (NULL-safe for legacy rows)
    source_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    context_header: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_parent: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Phase-3 online edit: optimistic concurrency + reindex status
    content_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    index_status: Mapped[str] = mapped_column(String(20), default="ready", server_default="ready")
    last_editor_id: Mapped[str | None] = mapped_column(String, nullable=True)


class ChunkRevision(Base):
    """Immutable snapshot of a replaced chunk version (history for revert).

    Current version stays on ``document_chunks``; this table only holds
    superseded bodies. UNIQUE(chunk_id, revision) prevents double-snapshot.
    """

    __tablename__ = "chunk_revisions"
    __table_args__ = (
        UniqueConstraint("chunk_id", "revision", name="uq_chunk_revisions_chunk_revision"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"), index=True
    )
    revision: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    editor_id: Mapped[str | None] = mapped_column(String, nullable=True)
    edited_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class CustomPersona(Base):
    """User-defined custom discussion persona, persisted in DB and scoped per user."""

    __tablename__ = "custom_personas"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(50), index=True)
    avatar: Mapped[str] = mapped_column(String(50), default="User")
    color: Mapped[str | None] = mapped_column(String(20), default="#6366f1")
    system_message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow_naive,
        onupdate=_utcnow_naive,
    )


class MemoryItem(Base):
    """Long-term memory item for cross-session knowledge retention.

    Categorized into 5 kinds (WeKnora design):
    - profile: stable identity traits (grade, major, background) -> resident block
    - preference: behavioral tendencies (brief answers, python focus) -> resident block
    - fact: situational domain knowledge (exam date, courses) -> situational recall
    - task: ongoing projects or learning goals -> situational recall
    - interest: recurring topics of interest -> conditions retrieval
    """

    __tablename__ = "memory_items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(
        String(30), index=True
    )  # profile/preference/fact/task/interest
    origin: Mapped[str] = mapped_column(String(30), default="explicit")  # explicit/extracted/manual
    status: Mapped[str] = mapped_column(
        String(30), default="active", index=True
    )  # active/superseded/archived/pending
    key: Mapped[str] = mapped_column(String(100), index=True)
    content: Mapped[str] = mapped_column(Text)
    source_message_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, onupdate=_utcnow_naive
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MemorySubject(Base):
    """User-level memory settings and resident block cache."""

    __tablename__ = "memory_subjects"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    block_text: Mapped[str] = mapped_column(Text, default="")
    capacity: Mapped[int] = mapped_column(Integer, default=200)
    last_extracted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, onupdate=_utcnow_naive
    )


class TokenUsage(Base):
    """Tracks token consumption across AI Chat, Classroom Generation, and other tasks."""

    __tablename__ = "token_usages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, index=True)
    # 业务来源: chat, classroom, agent, quiz, transform, note
    source: Mapped[str] = mapped_column(String(50), default="chat", index=True)
    # 模态: llm, image, tts, asr
    kind: Mapped[str] = mapped_column(String(20), default="llm", index=True)
    provider: Mapped[str] = mapped_column(String(50), default="openai")
    model_name: Mapped[str] = mapped_column(String(100), default="unknown", index=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    unit: Mapped[str] = mapped_column(String(20), default="token")  # token, image, character, second
    extra_meta: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)

    user: Mapped["User"] = relationship()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "source": self.source,
            "kind": self.kind,
            "provider": self.provider,
            "model_name": self.model_name,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "quantity": self.quantity,
            "unit": self.unit,
            "extra_meta": self.extra_meta or {},
        }


class UserFavorite(Base):
    """P0-B：文档 / 笔记 / 消息收藏（书签）。type 白名单见 service。"""

    __tablename__ = "user_favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "resource_type", "resource_id", name="uq_user_favorites"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resource_type: Mapped[str] = mapped_column(String(20))  # document | note | message
    resource_id: Mapped[str] = mapped_column(String, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class DocumentParseSpan(Base):
    """阶段三：文档解析阶段时间线（root/stage/subspan）。

    status 语义对齐 WeKnora knowledge_span：
    failed=本阶段出错；cancelled=上游失败后本阶段未执行。
    """

    __tablename__ = "document_parse_spans"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    parent_span_id: Mapped[str | None] = mapped_column(String, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="stage")  # root|stage|subspan
    name: Mapped[str] = mapped_column(String(50))  # parse|profile|chunk|embed|index|finalize
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending|running|done|failed|skipped|cancelled
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class WikiPage(Base):
    """阶段五 5.1：知识 Wiki 概念页（单用户）。

    slug 全局（用户内）唯一，用于 [[slug]] 双向链接。
    """

    __tablename__ = "wiki_pages"
    __table_args__ = (
        UniqueConstraint("user_id", "slug", name="uq_wiki_pages_user_slug"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255))
    page_type: Mapped[str] = mapped_column(String(32), default="concept")  # concept|entity|summary|index
    status: Mapped[str] = mapped_column(String(20), default="published")  # draft|published|archived
    content: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, onupdate=_utcnow_naive
    )


class WikiPageRevision(Base):
    """Wiki 概念页被取代版本快照（5.4 回滚用）。"""

    __tablename__ = "wiki_page_revisions"
    __table_args__ = (
        UniqueConstraint("page_id", "revision", name="uq_wiki_page_revisions"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    page_id: Mapped[str] = mapped_column(
        ForeignKey("wiki_pages.id", ondelete="CASCADE"), index=True
    )
    revision: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


# ── 课程知识图谱（产品通道） ────────────────────────────────────────────────
# 与实验通道 exp_netqa_* 三表同构，但按 (user_id, course_space_id) 实例化隔离；
# 边界与三条铁律见 docs/2-ARCHITECTURE/course-knowledge-graph-plan.md §2.2。
#
# 相对初版方案的强制修正（评审 P0）：
#   1. ontology_chunk_concepts 主键含 course_space_id——同一份课件被两门课程
#      引用时（course_service.get_course_documents 支持该场景）不再互相覆盖；
#   2. chunk_id 外键 CASCADE——切片删除自动连带清理标注，不必在服务层逐处补钩子；
#   3. 新增 ontology_builds 承载「运行记录 + 并发闸门 + 过期判定」，
#      配合「算完再单事务换图」取代初版的「先删后算」，避免一次超时清空已有图谱。


class OntologyBuild(Base):
    """课程图谱构建运行记录（一次构建 = 一行）。

    存在的三个理由：

    1. 并发闸门：同一课程同时只允许一个 pending/running 构建（迁移里另有 PG 部分唯一索引兜底）；
    2. 过期判定：doc_set_hash 与当前课程文档集比对即得 stale，无需在概念表加状态列；
    3. 审计：覆盖率与 CQ 结果留痕，页面直接读最后一次成功运行，不必翻 async_tasks。
    """

    __tablename__ = "ontology_builds"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    course_space_id: Mapped[str] = mapped_column(
        ForeignKey("course_spaces.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # pending / running / succeeded / failed
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    # 构建时课程文档集指纹（文档 id + 切片数），用于判断图谱是否已过期
    doc_set_hash: Mapped[str] = mapped_column(String(64), default="")
    concept_count: Mapped[int] = mapped_column(Integer, default=0)
    relation_count: Mapped[int] = mapped_column(Integer, default=0)
    active_relation_count: Mapped[int] = mapped_column(Integer, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    annotated_chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    coverage: Mapped[float] = mapped_column(Float, default=0.0)
    cq_passed: Mapped[int] = mapped_column(Integer, default=0)
    cq_total: Mapped[int] = mapped_column(Integer, default=0)
    cq_report: Mapped[list | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OntologyConcept(Base):
    """课程教学本体概念（按课程实例化）。

    概念身份直接用词表 lexicon_id（如 NET_CON_Architecture），不引入 UUID 代理键：
    算法输入输出本就以词表 id 为键，多一层映射纯增复杂度。
    """

    __tablename__ = "ontology_concepts"
    __table_args__ = (
        PrimaryKeyConstraint("course_space_id", "lexicon_id", name="pk_ontology_concepts"),
        # 概念列表：按类型过滤 + 按名称搜索（plan §4.4）
        Index("ix_ontology_concepts_course_type", "course_space_id", "concept_type"),
        Index("ix_ontology_concepts_course_name", "course_space_id", "name"),
    )

    course_space_id: Mapped[str] = mapped_column(ForeignKey("course_spaces.id", ondelete="CASCADE"))
    lexicon_id: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # 产出该行的构建运行 id（审计用；读路径只按 course_space_id）
    build_id: Mapped[str] = mapped_column(String, index=True)
    name: Mapped[str] = mapped_column(String(128))
    # CONCEPT / ALGORITHM / HARDWARE / DATASTRUCTURE / STATE
    concept_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    section_path: Mapped[str | None] = mapped_column(String(128), nullable=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 该课程内命中切片数（冗余，顶栏指标与列表排序用，避免每次聚合）
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class OntologyRelation(Base):
    """课程教学本体关系（source/target 直接用 lexicon_id）。"""

    __tablename__ = "ontology_relations"
    __table_args__ = (
        PrimaryKeyConstraint(
            "course_space_id", "source_id", "target_id", "relation_type",
            name="pk_ontology_relations",
        ),
        Index("ix_ontology_relations_course_source", "course_space_id", "source_id"),
        Index("ix_ontology_relations_course_target", "course_space_id", "target_id"),
        Index("ix_ontology_relations_course_type", "course_space_id", "relation_type"),
        Index("ix_ontology_relations_course_status", "course_space_id", "status"),
    )

    course_space_id: Mapped[str] = mapped_column(ForeignKey("course_spaces.id", ondelete="CASCADE"))
    source_id: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(64))
    # PrerequisiteOf / ContrastsWith / PartOf / ImplementedBy / SolvesProblem
    relation_type: Mapped[str] = mapped_column(String(32))
    # strong / weak
    strength: Mapped[str] = mapped_column(String(16), default="weak")
    # active / pending：只有 active 才可参与后续检索（v1 不接检索，字段先立住）
    status: Mapped[str] = mapped_column(String(16), default="pending")
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    build_id: Mapped[str] = mapped_column(String, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    signal: Mapped[str] = mapped_column(String(96), default="")
    evidence_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)
    llm_verdict: Mapped[str | None] = mapped_column(String(16), nullable=True)
    llm_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)

    # ── 状态语义（2026-12-11）：关系有效期/版本 ──
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[str] = mapped_column(String(32), default="1.0", server_default="1.0")


class OntologyInferredRelation(Base):
    """Derived ontology edge, physically separated from asserted relations."""

    __tablename__ = "ontology_inferred_relations"
    __table_args__ = (
        Index("ix_ontology_inferred_scope_status", "scope_id", "status"),
        Index("ix_ontology_inferred_source_build", "source_build_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    domain: Mapped[str] = mapped_column(String(32))
    scope_id: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(64))
    relation_type: Mapped[str] = mapped_column(String(32))
    rule_code: Mapped[str] = mapped_column(String(8))
    rule_version: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    confidence: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    depends_on_edge_keys: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    source_build_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OntologyCacheState(Base):
    """Cross-worker cache epoch for ontology profile reads."""

    __tablename__ = "ontology_cache_state"
    __table_args__ = (
        PrimaryKeyConstraint("domain", "scope_id", name="pk_ontology_cache_state"),
    )

    domain: Mapped[str] = mapped_column(String(32))
    scope_id: Mapped[str] = mapped_column(String(64))
    epoch: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, onupdate=_utcnow_naive
    )


class OntologyEntityLink(Base):
    """Polymorphic asset-to-concept link for quizzes, notes, messages and wiki pages."""

    __tablename__ = "ontology_entity_links"
    __table_args__ = (
        UniqueConstraint(
            "scope_id",
            "asset_type",
            "asset_id",
            "concept_id",
            name="uq_ontology_entity_links_asset_concept",
        ),
        Index("ix_ontology_entity_links_scope_asset", "scope_id", "asset_type", "asset_id"),
        Index("ix_ontology_entity_links_concept", "scope_id", "concept_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    domain: Mapped[str] = mapped_column(String(32))
    scope_id: Mapped[str] = mapped_column(String(64))
    asset_type: Mapped[str] = mapped_column(String(32))
    asset_id: Mapped[str] = mapped_column(String(64))
    concept_id: Mapped[str] = mapped_column(String(64))
    confidence: Mapped[float] = mapped_column(Float, default=1.0, server_default="1")
    source_kind: Mapped[str] = mapped_column(String(32), default="0llm_match", server_default="0llm_match")
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class OntologyChunkConcept(Base):
    """课程切片概念标注（0-LLM 词表匹配产物）。

    主键含 course_space_id：同一 chunk 可以被多门课程各自标注一份，
    初版 (chunk_id, lexicon_id) 会在第二门课程建图时撞主键。
    """

    __tablename__ = "ontology_chunk_concepts"
    __table_args__ = (
        PrimaryKeyConstraint(
            "course_space_id", "chunk_id", "lexicon_id",
            name="pk_ontology_chunk_concepts",
        ),
        Index("ix_ontology_chunk_concepts_course_concept", "course_space_id", "lexicon_id"),
    )

    course_space_id: Mapped[str] = mapped_column(ForeignKey("course_spaces.id", ondelete="CASCADE"))
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"), index=True
    )
    lexicon_id: Mapped[str] = mapped_column(String(64))
    build_id: Mapped[str] = mapped_column(String, index=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    weight: Mapped[float] = mapped_column(Float, default=0.0)


class OntologySyncState(Base):
    """PostgreSQL-to-Neo4j synchronization cursor for one ontology scope."""

    __tablename__ = "ontology_sync_state"
    __table_args__ = (
        PrimaryKeyConstraint("domain", "scope_id", name="pk_ontology_sync_state"),
    )

    domain: Mapped[str] = mapped_column(String(32))
    scope_id: Mapped[str] = mapped_column(String(64))
    pg_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    neo4j_synced_revision: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, onupdate=_utcnow_naive
    )


# ── 双端（教师/学生）应用层数据（Palantir 动能层 + 学情闭环）────────────────
# 三张表服务 Wave 1/3：问答结构化日志、T-Box 受控扩展、Action 统一审计。
# 与 exp_netqa_* 语料表同库但语义独立；沿用 JSON 类型以兼容 SQLite 单测。

class ExpNetqaQaLog(Base):
    """课程本体问答的结构化日志（T3 提问知识点分析 / S4 个人提问档案唯一数据源）。

    /netqa/ask 每次（含纯 LLM 对比、流式与非流式）都落一行；matched_concept_ids /
    scaffold_concept_ids 为实体链接与先修支架命中的概念 id 列表，供教师端按本体
    章节聚类做「提问知识点热力图」，学生端按章节归类个人提问档案。has_contrast
    标记该次回答是否触发了概念辨析对比矩阵。
    """

    __tablename__ = "exp_netqa_qa_logs"
    __table_args__ = (
        Index("ix_exp_netqa_qa_logs_user", "user_id"),
        Index("ix_exp_netqa_qa_logs_class", "class_name"),
        Index("ix_exp_netqa_qa_logs_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    course_space_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    class_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entry_channel: Mapped[str | None] = mapped_column(
        String(32), nullable=True, server_default="netqa_ask"
    )
    ontology_profile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hit_chunk_count: Mapped[int | None] = mapped_column(Integer, nullable=True, server_default="0")
    query: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(16), default="full")
    llm_only: Mapped[bool] = mapped_column(Boolean, default=False)
    corpus_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    matched_concept_ids: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    scaffold_concept_ids: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    has_contrast: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class ExpNetqaTboxExtension(Base):
    """T-Box 受控动态扩展（Palantir Object/Link Type 的受控演进）。

    kind=class：新增受控对象类（父类 parent_class，须挂 TeachingEntity 下）；
    kind=relation：新增对象属性（domain_class / range_class，axioms 声明
    Symmetric/Asymmetric/Transitive 等 OWL 公理特征）。
    status: pending | approved | rejected；只有 approved 才会动态注入
    owl_exporter 与 llm_extractor 生效。
    """

    __tablename__ = "exp_netqa_tbox_extensions"
    __table_args__ = (
        Index("ix_exp_netqa_tbox_ext_status", "status"),
        UniqueConstraint("kind", "code_name", name="uq_exp_netqa_tbox_ext_kind_code"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    kind: Mapped[str] = mapped_column(String(16), default="class")  # class | relation
    code_name: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(128))
    parent_class: Mapped[str | None] = mapped_column(String(64), nullable=True)
    domain_class: Mapped[str | None] = mapped_column(String(64), nullable=True)
    range_class: Mapped[str | None] = mapped_column(String(64), nullable=True)
    axioms: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    proposed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class ExpNetqaActionLog(Base):
    """Palantir Action Type 统一操作审计表（6 个一等 Action 的状态写回留痕）。

    validation_passed=False 表示护栏（C1-C3 / Kahn 无环 / 权限）拦截，
    error_msg 记录拦截原因；所有写操作无论成功失败都落一行，构成审计时间线。
    """

    __tablename__ = "exp_netqa_action_logs"
    __table_args__ = (
        Index("ix_exp_netqa_action_logs_actor", "actor_id"),
        Index("ix_exp_netqa_action_logs_type", "action_type"),
        Index("ix_exp_netqa_action_logs_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    action_type: Mapped[str] = mapped_column(String(48))
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    validation_passed: Mapped[bool] = mapped_column(Boolean, default=True)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def ensure_current_schema() -> None:
    """Create any missing tables from ORM models (idempotent)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


class OntologyActionSpec(Base):
    """Action semantic card (versioned, storage-independent)."""

    __tablename__ = "ontology_action_specs"
    __table_args__ = (
        Index("ix_ontology_action_specs_type", "action_type"),
        Index("ix_ontology_action_specs_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True, default=lambda: str(uuid.uuid4()))
    action_type: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    target_type: Mapped[str] = mapped_column(String(64))
    input_schema: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    output_schema: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    preconditions: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    postconditions: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    effects: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    allowed_roles: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    version: Mapped[str] = mapped_column(String(32), default="1.0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)


class OntologyActionRun(Base):
    __tablename__ = "ontology_action_runs"
    __table_args__ = (
        Index("ix_ontology_action_runs_actor", "actor_id"),
        Index("ix_ontology_action_runs_status", "status"),
        Index("ix_ontology_action_runs_created", "started_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    action_spec_id: Mapped[str | None] = mapped_column(ForeignKey("ontology_action_specs.id"), nullable=True)
    action_type: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_urn: Mapped[str | None] = mapped_column(String(256), nullable=True)
    input_json: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="started")
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OntologyStateAssertion(Base):
    __tablename__ = "ontology_state_assertions"
    __table_args__ = (
        Index("ix_ontology_state_subject", "subject_urn"),
        Index("ix_ontology_state_type", "state_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subject_urn: Mapped[str] = mapped_column(String(256))
    state_type: Mapped[str] = mapped_column(String(64))
    value: Mapped[dict | list | str | None] = mapped_column(JSON, nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[str] = mapped_column(String(32), default="1.0")
    source: Mapped[str] = mapped_column(String(32), default="human")
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    recorded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)

