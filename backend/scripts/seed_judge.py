"""创建/更新评委演示管理员账号(幂等,可重复执行)

仅用于评审演示;对外正式运营前应删除该账号或强制改密。

用法(在 backend 目录):
    python scripts/seed_judge.py
    python scripts/seed_judge.py --email judge@campus.edu --password Demo@123456 --name 评委管理员
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="创建/更新评委演示管理员账号")
    parser.add_argument("--email", default="judge@campus.edu", help="登录邮箱")
    parser.add_argument("--password", default="Demo@123456", help="初始密码")
    parser.add_argument("--name", default="评委管理员", help="姓名")
    parser.add_argument("--role", default="admin", help="角色(默认 admin)")
    args = parser.parse_args()

    email = args.email.strip()
    if not email or not args.password:
        print("邮箱和密码不能为空")
        raise SystemExit(2)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.role = args.role
            user.status = "active"
            user.password_hash = hash_password(args.password)
            user.email_verified_at = user.email_verified_at or datetime.utcnow()
            action = "updated"
        else:
            user = User(
                role=args.role, name=args.name, email=email,
                password_hash=hash_password(args.password), status="active",
                # 演示账号直接标记已验证,避免被邮箱验证拦住登录
                email_verified_at=datetime.utcnow(),
            )
            db.add(user)
            action = "created"
        db.commit()
        print(f"ok: {action} {email} role={args.role}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
