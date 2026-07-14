"""Idempotent Backend-A-shaped fixtures used only by standalone Backend-B."""

from argon2 import PasswordHasher
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.integrations.defaults import DEMO_ADMIN_ID, DEMO_COLLEGE_ID, DEMO_INSTITUTION_ID, DEMO_STUDENT_ID


def main() -> None:
    engine = create_engine(get_settings().migration_url(), pool_pre_ping=True)
    password_hash = PasswordHasher().hash("DevOnly-Not-For-Login-2026!")
    with engine.begin() as connection:
        connection.execute(text("IF NOT EXISTS (SELECT 1 FROM institutions WHERE id=:id) INSERT INTO institutions(id,code,name,short_name,status) VALUES(:id,N'DEMO001',N'可信简历演示大学',N'演示大学','ACTIVE')"), {"id": str(DEMO_INSTITUTION_ID)})
        connection.execute(text("IF NOT EXISTS (SELECT 1 FROM colleges WHERE id=:id) INSERT INTO colleges(id,institution_id,code,name,status) VALUES(:id,:institution_id,N'CS',N'计算机学院','ACTIVE')"), {"id": str(DEMO_COLLEGE_ID), "institution_id": str(DEMO_INSTITUTION_ID)})
        for user_id, username, display_name in ((DEMO_ADMIN_ID, "backend_b_admin", "后端B演示管理员"), (DEMO_STUDENT_ID, "backend_b_student", "张三")):
            connection.execute(text("IF NOT EXISTS (SELECT 1 FROM users WHERE id=:id) INSERT INTO users(id,institution_id,college_id,username,display_name,password_hash,status,failed_login_count,must_change_password) VALUES(:id,:institution_id,:college_id,:username,:display_name,:password_hash,'ACTIVE',0,1)"), {"id": str(user_id), "institution_id": str(DEMO_INSTITUTION_ID), "college_id": str(DEMO_COLLEGE_ID), "username": username, "display_name": display_name, "password_hash": password_hash})
        connection.execute(text("IF NOT EXISTS (SELECT 1 FROM students WHERE id=:id) INSERT INTO students(id,institution_id,college_id,user_id,student_no,name,major,enrollment_year,status) VALUES(:id,:institution_id,:college_id,:user_id,N'20260001',N'张三',N'软件工程',2024,'ACTIVE')"), {"id": str(DEMO_STUDENT_ID), "institution_id": str(DEMO_INSTITUTION_ID), "college_id": str(DEMO_COLLEGE_ID), "user_id": str(DEMO_STUDENT_ID)})
    print("standalone directory fixtures ready")


if __name__ == "__main__":
    main()

