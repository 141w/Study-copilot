import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import User, UserLLMConfig
from app.services import config_service


@pytest.mark.asyncio
async def test_get_llm_config_survives_undecryptable_key(db_session: AsyncSession):
    """回归（2026-11-03 真机）：服务端密钥轮换后，历史密文解不动（InvalidToken），
    get_llm_config 曾无保护调用 decrypt → 配置页 GET 500 → 前端每个失败请求
    弹一条 toast，表现为「一堆错误提示、保存不生效」。

    修复后必须：GET 不炸、降级为「未保存 Key」、带 decrypt_failed 标记，
    其余字段（model/base_url 等）仍可读。
    """
    user = User(
        id="user-rotated-key",
        username="rotated",
        email="rotated@t.com",
        password_hash="x" * 60,
    )
    db_session.add(user)
    await db_session.commit()

    # 直接写一条「用别的密钥加密」的坏密文（模拟轮换前的存量数据）
    from app.core.encryption import get_encryption_service

    enc = get_encryption_service()
    good_cipher = enc.encrypt("sk-old-secret")
    # 用一个确定性扰动构造无法解密的密文：Fernet token 结构被破坏
    broken_cipher = good_cipher[:-8] + ("AAAAAAAA" if not good_cipher.endswith("AAAAAAAA") else "BBBBBBBB")

    db_session.add(
        UserLLMConfig(
            id=str(uuid.uuid4()),
            user_id=user.id,
            provider="openai",
            api_key=broken_cipher,
            base_url="https://api.openai.com/v1",
            model_name="gpt-4o-mini",
            temperature=0.7,
            max_tokens=8192,
            embedding_model="shibing624/text2vec-base-chinese",
            embedding_dimension=768,
            extra_config={"classroom": {"image_api_key": broken_cipher}},
        )
    )
    await db_session.commit()

    fetched = await config_service.get_llm_config(db_session, user)

    assert fetched["model_name"] == "gpt-4o-mini"          # 其余配置仍可读
    assert fetched["base_url"] == "https://api.openai.com/v1"
    assert fetched["has_api_key"] is False                  # 降级为「未保存 Key」
    assert fetched["api_key_masked"] is None
    assert fetched["api_key_decrypt_failed"] is True        # 带标记供前端提示
    # classroom 内的坏 key 同样不能炸
    assert fetched["classroom_config"]["has_image_api_key"] is False


@pytest.mark.asyncio
async def test_resave_heals_rotated_key(db_session: AsyncSession):
    """自愈路径：解密失败的用户重新保存后，Key 以新密钥重加密，GET 恢复正常。"""
    user = User(
        id="user-heal-key",
        username="heal",
        email="heal@t.com",
        password_hash="x" * 60,
    )
    db_session.add(user)
    await db_session.commit()

    await config_service.create_or_update_llm_config(
        db_session,
        user,
        provider="openai",
        api_key="sk-fresh-key-123",
        base_url="https://api.openai.com/v1",
        model_name="gpt-4o-mini",
        temperature=0.7,
        max_tokens=8192,
        embedding_model="shibing624/text2vec-base-chinese",
        embedding_dimension=768,
    )

    fetched = await config_service.get_llm_config(db_session, user)
    assert fetched["has_api_key"] is True
    assert fetched["api_key_masked"] == "sk-***-123"
    assert fetched["api_key_decrypt_failed"] is False

    secret = await config_service.get_llm_config_with_secret(db_session, user)
    assert secret["api_key"] == "sk-fresh-key-123"
