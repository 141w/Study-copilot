"""为指定用户保存 LLM 模型配置（等价前端「模型设置」；Fernet 加密后落 user_llm_configs）。

用途：无 UI 时用一条命令配好教师账号的主力模型，让 --preflight --with-gen-eval 通过。

运行需与后端相同的环境（尤其 ENCRYPTION_KEY、DATABASE_URL）：
  cd backend
  PYTHONPATH=. python scripts/set_model_config.py --user teacher01 \
    --provider openai --base-url https://api.deepseek.com --model deepseek-flash \
    --api-key sk-xxxx

注意：provider 统一按 OpenAI 兼容协议（message_format=openai）。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from app.db.database import AsyncSessionLocal, User  # noqa: E402
from app.services.config_service import create_or_update_llm_config  # noqa: E402


def _mask(k: str | None) -> str:
    if not k:
        return "(none)"
    return k[:4] + "..." + k[-4:] if len(k) > 8 else "****"


async def run(args) -> int:
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == args.user))).scalar_one_or_none()
        if user is None:
            print("[ERR] 用户不存在：", args.user, "（请先注册或由 dual_role_admin 提权）")
            return 1
        await create_or_update_llm_config(
            db, user,
            provider=args.provider,
            api_key=args.api_key,
            base_url=args.base_url,
            model_name=args.model,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            embedding_model=args.embedding_model,
            embedding_dimension=args.embedding_dimension,
        )
        print(f"[OK] 已保存模型配置：user={user.username} provider={args.provider} "
              f"base_url={args.base_url} model={args.model} key={_mask(args.api_key)}")
        print("     （api_key 已 Fernet 加密存储；message_format 默认 openai）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="保存用户 LLM 模型配置（加密）")
    ap.add_argument("--user", required=True)
    ap.add_argument("--provider", default="openai")
    ap.add_argument("--base-url", default="https://api.deepseek.com")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--max-tokens", type=int, default=8192)
    ap.add_argument("--embedding-model", default="shibing624/text2vec-base-chinese")
    ap.add_argument("--embedding-dimension", type=int, default=768)
    args = ap.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
