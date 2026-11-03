"""
Config service — CRUD for user LLM configuration.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import get_encryption_service
from app.db import User, UserLLMConfig
from app.exceptions import NotFoundError, ValidationError
from app.utils.timefmt import isoformat_utc


async def get_llm_config(
    db: AsyncSession,
    user: User,
) -> dict:
    """Get user's LLM config. Returns defaults if none exists.

    安全约定：永不返回明文 api_key；仅返回 has_api_key 与掩码值供前端展示。
    """
    result = await db.execute(select(UserLLMConfig).where(UserLLMConfig.user_id == user.id))
    config = result.scalar_one_or_none()

    if not config:
        return _default_config()

    enc = get_encryption_service()
    plaintext: str | None = None
    decrypt_failed = False
    if config.api_key:
        try:
            plaintext = enc.decrypt(config.api_key)
        except Exception:
            # 密钥轮换/迁移后旧密文解不动（InvalidToken）。降级为「未保存 Key」
            # 而不是让整个配置页 500——用户仍可查看其余配置并重新填写 Key。
            # 重新保存时 create_or_update 会用新密钥重加密，自愈。
            decrypt_failed = True
    return {
        **_config_to_dict(config),
        "base_url": config.base_url,
        "has_api_key": bool(plaintext),
        "api_key_masked": mask_api_key(plaintext),
        "api_key_decrypt_failed": decrypt_failed,
    }


async def create_or_update_llm_config(
    db: AsyncSession,
    user: User,
    provider: str,
    api_key: str | None,
    base_url: str | None,
    model_name: str,
    temperature: float,
    max_tokens: int,
    embedding_model: str,
    embedding_dimension: int,
    message_format: str | None = None,
    context_window: int = 262144,
    classroom_config: dict | None = None,
) -> dict:
    """Create or upsert LLM config for user."""
    result = await db.execute(select(UserLLMConfig).where(UserLLMConfig.user_id == user.id))
    existing = result.scalar_one_or_none()

    config_id = existing.id if existing else str(uuid.uuid4())

    enc = get_encryption_service()
    # 留空 = 保持原有 Key（修复：旧实现会把空值写入从而清掉已保存的 Key，
    # 迫使前端必须把明文 Key 取回再回传，造成 /with-secret 明文出网）
    if api_key:
        stored_key = enc.encrypt(api_key)
    else:
        stored_key = existing.api_key if existing else None

    fmt = message_format or "openai"

    if existing:
        existing_extra = existing.extra_config or {}
        existing_cls = existing_extra.get("classroom", {})
        processed_cls = _process_classroom_config(classroom_config, existing_cls, enc)
        existing.extra_config = {**existing_extra, "classroom": processed_cls}

        existing.provider = provider
        existing.api_key = stored_key
        existing.base_url = base_url
        existing.model_name = model_name
        existing.temperature = temperature
        existing.max_tokens = max_tokens
        existing.context_window = context_window
        existing.embedding_model = embedding_model
        existing.embedding_dimension = embedding_dimension
        existing.message_format = fmt
        target_config = existing
    else:
        processed_cls = _process_classroom_config(classroom_config, None, enc)
        new_config = UserLLMConfig(
            id=config_id,
            user_id=user.id,
            provider=provider,
            api_key=stored_key,
            base_url=base_url,
            model_name=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            context_window=context_window,
            embedding_model=embedding_model,
            embedding_dimension=embedding_dimension,
            message_format=fmt,
            extra_config={"classroom": processed_cls},
        )
        db.add(new_config)
        target_config = new_config

    await db.commit()

    try:
        from app.services.classroom_service import sync_classroom_providers

        await sync_classroom_providers(db, user)
    except Exception:
        pass

    return _config_to_dict(target_config)


async def update_llm_config(
    db: AsyncSession,
    user: User,
    provider: str,
    api_key: str | None,
    base_url: str | None,
    model_name: str,
    temperature: float,
    max_tokens: int,
    embedding_model: str,
    embedding_dimension: int,
    message_format: str = "openai",
    context_window: int = 262144,
    classroom_config: dict | None = None,
) -> dict:
    """Update existing LLM config. Raises NotFoundError if none exists."""
    result = await db.execute(select(UserLLMConfig).where(UserLLMConfig.user_id == user.id))
    config = result.scalar_one_or_none()
    if not config:
        raise NotFoundError("配置不存在，请先创建")

    enc = get_encryption_service()
    config.provider = provider
    if api_key:
        config.api_key = enc.encrypt(api_key)
    config.base_url = base_url
    config.model_name = model_name
    config.temperature = temperature
    config.max_tokens = max_tokens
    config.context_window = context_window
    config.embedding_model = embedding_model
    config.embedding_dimension = embedding_dimension
    config.message_format = message_format

    if classroom_config is not None:
        existing_extra = config.extra_config or {}
        existing_cls = existing_extra.get("classroom", {})
        processed_cls = _process_classroom_config(classroom_config, existing_cls, enc)
        config.extra_config = {**existing_extra, "classroom": processed_cls}

    await db.commit()

    try:
        from app.services.classroom_service import sync_classroom_providers

        await sync_classroom_providers(db, user)
    except Exception:
        pass

    return _config_to_dict(config)


async def get_llm_config_with_secret(
    db: AsyncSession,
    user: User,
) -> dict:
    """Get user's LLM config including api_key and base_url. Returns defaults if none exists."""
    result = await db.execute(select(UserLLMConfig).where(UserLLMConfig.user_id == user.id))
    config = result.scalar_one_or_none()

    if not config:
        return {
            **_default_config(),
            "api_key": None,
            "base_url": None,
            "model_name": None,
        }

    enc = get_encryption_service()
    extra = getattr(config, "extra_config", None) or {}
    raw_cls = extra.get("classroom") or {}

    def _must_decrypt(ciphertext: str, field: str) -> str:
        """明文消费路径：密钥不匹配时给出可行动错误，而不是把密文当 key 用出去。"""
        try:
            plaintext = enc.decrypt(ciphertext)
        except Exception as exc:
            raise ValidationError(
                f"已保存的 {field} 无法解密（可能因服务端密钥已轮换）。"
                "请在「模型配置」页重新填写并保存该密钥。"
            ) from exc
        if plaintext is None:
            raise ValidationError(
                f"已保存的 {field} 无法解密（可能因服务端密钥已轮换）。"
                "请在「模型配置」页重新填写并保存该密钥。"
            )
        return plaintext

    decrypted_cls = dict(raw_cls)
    if raw_cls.get("image_api_key"):
        decrypted_cls["image_api_key"] = _must_decrypt(raw_cls["image_api_key"], "生图 API Key")
    if raw_cls.get("classroom_llm_api_key"):
        decrypted_cls["classroom_llm_api_key"] = _must_decrypt(raw_cls["classroom_llm_api_key"], "课堂模型 API Key")
    if raw_cls.get("tts_api_key"):
        decrypted_cls["tts_api_key"] = _must_decrypt(raw_cls["tts_api_key"], "TTS API Key")
    if raw_cls.get("web_search_api_key"):
        decrypted_cls["web_search_api_key"] = _must_decrypt(raw_cls["web_search_api_key"], "联网搜索 API Key")
    if raw_cls.get("asr_api_key"):
        decrypted_cls["asr_api_key"] = _must_decrypt(raw_cls["asr_api_key"], "语音识别 API Key")

    return {
        **_config_to_dict(config),
        "api_key": _must_decrypt(config.api_key, "大模型 API Key") if config.api_key else None,
        "base_url": config.base_url,
        "temperature": config.temperature,
        "classroom_config": decrypted_cls,
        "retrieval": normalize_retrieval_config(extra.get("retrieval")),
    }


# ── helpers ────────────────────────────────────────────────────────────────


def _process_classroom_config(
    raw_classroom_cfg: dict | None,
    existing_classroom_cfg: dict | None,
    enc: Any,
) -> dict:
    """处理课堂与多模态配置，对各类 API Key 采用 Fernet 安全加密。"""
    if not raw_classroom_cfg:
        return existing_classroom_cfg or {}

    processed = dict(raw_classroom_cfg)
    existing = existing_classroom_cfg or {}

    # 处理图像 API Key 加密
    img_key = raw_classroom_cfg.get("image_api_key")
    if img_key:
        processed["image_api_key"] = enc.encrypt(img_key)
    else:
        # 留空保持已有加密密钥
        processed["image_api_key"] = existing.get("image_api_key")

    # 处理自定义课堂 LLM API Key 加密
    cls_llm_key = raw_classroom_cfg.get("classroom_llm_api_key")
    if cls_llm_key:
        processed["classroom_llm_api_key"] = enc.encrypt(cls_llm_key)
    else:
        processed["classroom_llm_api_key"] = existing.get("classroom_llm_api_key")

    # 处理语音 TTS API Key 加密
    tts_key = raw_classroom_cfg.get("tts_api_key")
    if tts_key:
        processed["tts_api_key"] = enc.encrypt(tts_key)
    else:
        processed["tts_api_key"] = existing.get("tts_api_key")

    # 处理联网检索 Web Search API Key 加密
    ws_key = raw_classroom_cfg.get("web_search_api_key")
    if ws_key:
        processed["web_search_api_key"] = enc.encrypt(ws_key)
    else:
        processed["web_search_api_key"] = existing.get("web_search_api_key")

    # 处理语音交互识别 ASR API Key 加密
    asr_key = raw_classroom_cfg.get("asr_api_key")
    if asr_key:
        processed["asr_api_key"] = enc.encrypt(asr_key)
    else:
        processed["asr_api_key"] = existing.get("asr_api_key")

    return processed


def _mask_classroom_config(cfg: dict | None, enc: Any) -> dict:
    """对外暴露课堂配置，安全脱敏掩码，避免泄露明文密钥。"""
    defaults = {
        "use_custom_llm": False,
        "classroom_llm_provider": "openai",
        "classroom_llm_model": "",
        "classroom_llm_base_url": "",
        "has_classroom_llm_api_key": False,
        "classroom_llm_api_key_masked": None,
        "image_enabled": True,
        "image_provider": "siliconflow",
        "image_model": "black-forest-labs/FLUX.1-schnell",
        "image_base_url": "https://api.siliconflow.cn/v1",
        "has_image_api_key": False,
        "image_api_key_masked": None,
        "image_size": "1024x1024",
        "enable_tts": True,
        "tts_enabled": True,
        "tts_provider": "edge-tts",
        "tts_model": "tts-1",
        "tts_base_url": "https://api.openai.com/v1",
        "has_tts_api_key": False,
        "tts_api_key_masked": None,
        "tts_speed": 1.0,
        "voice_teacher": "zh-CN-YunxiNeural",
        "voice_curious": "zh-CN-XiaoxiaoNeural",
        "voice_thinker": "zh-CN-YunjianNeural",
        "tts_voice": "zh-CN-XiaoxiaoNeural",
        "enable_web_search": False,
        "web_search_enabled": False,
        "web_search_provider": "bocha",
        "web_search_base_url": "https://api.bocha.cn/v1",
        "has_web_search_api_key": False,
        "web_search_api_key_masked": None,
        "asr_enabled": True,
        "asr_provider": "browser-native",
        "asr_model": "whisper-1",
        "asr_base_url": "https://api.openai.com/v1",
        "has_asr_api_key": False,
        "asr_api_key_masked": None,
        "agent_mode": "default",
    }
    if not cfg:
        return defaults

    def _safe_decrypt(ciphertext: str) -> str | None:
        """密钥轮换后旧密文解不动（InvalidToken）时降级为 None，不让整页 500。"""
        try:
            return enc.decrypt(ciphertext)
        except Exception:
            return None

    masked = {**defaults, **cfg}
    img_enc = cfg.get("image_api_key")
    if img_enc:
        plain_img = _safe_decrypt(img_enc)
        masked["has_image_api_key"] = bool(plain_img)
        masked["image_api_key_masked"] = mask_api_key(plain_img)
    else:
        masked["has_image_api_key"] = False
        masked["image_api_key_masked"] = None
    masked.pop("image_api_key", None)

    cls_llm_enc = cfg.get("classroom_llm_api_key")
    if cls_llm_enc:
        plain_cls = _safe_decrypt(cls_llm_enc)
        masked["has_classroom_llm_api_key"] = bool(plain_cls)
        masked["classroom_llm_api_key_masked"] = mask_api_key(plain_cls)
    else:
        masked["has_classroom_llm_api_key"] = False
        masked["classroom_llm_api_key_masked"] = None
    masked.pop("classroom_llm_api_key", None)

    tts_enc = cfg.get("tts_api_key")
    if tts_enc:
        plain_tts = _safe_decrypt(tts_enc)
        masked["has_tts_api_key"] = bool(plain_tts)
        masked["tts_api_key_masked"] = mask_api_key(plain_tts)
    else:
        masked["has_tts_api_key"] = False
        masked["tts_api_key_masked"] = None
    masked.pop("tts_api_key", None)

    ws_enc = cfg.get("web_search_api_key")
    if ws_enc:
        plain_ws = _safe_decrypt(ws_enc)
        masked["has_web_search_api_key"] = bool(plain_ws)
        masked["web_search_api_key_masked"] = mask_api_key(plain_ws)
    else:
        masked["has_web_search_api_key"] = False
        masked["web_search_api_key_masked"] = None
    masked.pop("web_search_api_key", None)

    asr_enc = cfg.get("asr_api_key")
    if asr_enc:
        plain_asr = _safe_decrypt(asr_enc)
        masked["has_asr_api_key"] = bool(plain_asr)
        masked["asr_api_key_masked"] = mask_api_key(plain_asr)
    else:
        masked["has_asr_api_key"] = False
        masked["asr_api_key_masked"] = None
    masked.pop("asr_api_key", None)

    return masked


def mask_api_key(plaintext: str | None) -> str | None:
    """返回 API Key 的掩码展示值（前 3 位 + 后 4 位），永不暴露完整明文。

    例：sk-or-v1-abcdef...xyz -> sk-...xyz（短 Key 全掩码）
    """
    if not plaintext:
        return None
    if len(plaintext) <= 8:
        return "***"
    return f"{plaintext[:3]}***{plaintext[-4:]}"


def _default_config() -> dict:
    enc = get_encryption_service()
    return {
        "id": "",
        "provider": "openrouter",
        "model_name": "gpt-4o-mini",
        "temperature": 0.7,
        "max_tokens": 8192,
        "context_window": 262144,
        "embedding_model": "shibing624/text2vec-base-chinese",
        "embedding_dimension": 768,
        "message_format": "openai",
        "base_url": None,
        "has_api_key": False,
        "api_key_masked": None,
        "classroom_config": _mask_classroom_config(None, enc),
        "created_at": "",
        "updated_at": "",
    }


def _config_to_dict(config: UserLLMConfig) -> dict:
    enc = get_encryption_service()
    extra = getattr(config, "extra_config", None) or {}
    classroom_cfg = _mask_classroom_config(extra.get("classroom"), enc)
    return {
        "id": config.id,
        "provider": config.provider,
        "model_name": config.model_name,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "context_window": getattr(config, "context_window", 262144),
        "embedding_model": config.embedding_model,
        "embedding_dimension": config.embedding_dimension,
        "message_format": config.message_format,
        "classroom_config": classroom_cfg,
        "created_at": isoformat_utc(config.created_at),
        "updated_at": isoformat_utc(config.updated_at),
    }


# ── 阶段一：检索参数（存 extra_config["retrieval"]） ─────────────────────────

#: 默认值 = 现网硬编码行为（rrf 权重 1/1 = 两路等权求和，勿改成 0.7/0.3）
DEFAULT_RETRIEVAL_CONFIG: dict = {
    "embedding_top_k": 5,
    "vector_threshold": 0.0,
    "keyword_threshold": 0.0,
    "rerank_top_k": 5,
    "rerank_threshold": 0.0,
    "rrf_k": 60,
    "rrf_vector_weight": 1.0,
    "rrf_keyword_weight": 1.0,
}


def normalize_retrieval_config(raw: dict | None) -> dict:
    """把用户存的检索参数夹到合法区间；缺省回落 DEFAULT（=旧行为）。"""
    raw = raw or {}
    out = dict(DEFAULT_RETRIEVAL_CONFIG)

    def _int(key: str, default: int) -> int:
        v = raw.get(key, default)
        if v is None:
            return default
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    def _float(key: str, default: float) -> float:
        v = raw.get(key, default)
        if v is None:
            return default
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    out["embedding_top_k"] = max(1, min(_int("embedding_top_k", 5), 50))
    out["rerank_top_k"] = max(1, min(_int("rerank_top_k", 5), 50))
    out["rrf_k"] = max(1, min(_int("rrf_k", 60), 200))
    out["vector_threshold"] = max(0.0, min(_float("vector_threshold", 0.0), 1.0))
    out["keyword_threshold"] = max(0.0, min(_float("keyword_threshold", 0.0), 1.0))
    out["rerank_threshold"] = max(-10.0, min(_float("rerank_threshold", 0.0), 10.0))
    # 权重下限 0.1：两路同为 0 会让 RRF 分全零、检索恒空
    out["rrf_vector_weight"] = max(0.1, min(_float("rrf_vector_weight", 1.0), 1.0))
    out["rrf_keyword_weight"] = max(0.1, min(_float("rrf_keyword_weight", 1.0), 1.0))
    return out


async def get_retrieval_config(db: AsyncSession, user: User) -> dict:
    result = await db.execute(select(UserLLMConfig).where(UserLLMConfig.user_id == user.id))
    config = result.scalar_one_or_none()
    extra = (getattr(config, "extra_config", None) or {}) if config else {}
    return normalize_retrieval_config(extra.get("retrieval"))


async def update_retrieval_config(db: AsyncSession, user: User, raw: dict) -> dict:
    cleaned = normalize_retrieval_config(raw)
    result = await db.execute(
        select(UserLLMConfig).where(UserLLMConfig.user_id == user.id).with_for_update()
    )
    config = result.scalar_one_or_none()
    if not config:
        config = UserLLMConfig(
            id=str(uuid.uuid4()),
            user_id=user.id,
            provider="openrouter",
            model_name="gpt-4o-mini",
            temperature=0.7,
            max_tokens=8192,
            embedding_model="shibing624/text2vec-base-chinese",
            embedding_dimension=768,
            extra_config={"retrieval": cleaned},
        )
        db.add(config)
        try:
            await db.commit()
        except IntegrityError:
            # 并发首发：对方已建行，回退为更新该行
            await db.rollback()
            result = await db.execute(
                select(UserLLMConfig).where(UserLLMConfig.user_id == user.id)
            )
            config = result.scalar_one_or_none()
            if not config:
                raise
            extra = dict(config.extra_config or {})
            extra["retrieval"] = cleaned
            config.extra_config = extra
            await db.commit()
    else:
        extra = dict(config.extra_config or {})
        extra["retrieval"] = cleaned
        config.extra_config = extra
        await db.commit()
    return cleaned
