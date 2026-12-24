"""Yangi mijoz (tenant) qo'shish: Instagram akkaunti + uning admini.

Ko'p mijozli rejimda har bir mijoz O'Z akkauntiga mahkamlanadi va faqat
o'sha akkauntning ma'lumotlarini ko'radi. Bu skript shu bog'lamani to'g'ri
yaratadi — qo'lda bazaga yozishda mahkamlashni unutib qoldirish oson, o'shanda
esa yangi foydalanuvchi HAMMA mijozni ko'rib qolardi.

Ishlatish:
    python create_tenant.py --label "Klinika nomi" \
        --ig-business-id 1784100000000 --access-token EAAB... \
        --username klinika_admin

Parol berilmasa, tasodifiy xavfsiz parol yaratiladi va BIR MARTA ekranga
chiqariladi — uni mijozga o'zingiz yetkazasiz.
"""
import argparse
import secrets
import string
import sys

from werkzeug.security import generate_password_hash

import db


def random_password(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def main() -> int:
    ap = argparse.ArgumentParser(description="Yangi mijoz akkaunti va admini")
    ap.add_argument("--label", required=True, help="Panelda ko'rinadigan nom")
    ap.add_argument("--ig-business-id", required=True)
    ap.add_argument("--access-token", required=True)
    ap.add_argument("--username", required=True, help="Mijoz adminining login nomi")
    ap.add_argument("--password", help="Berilmasa, tasodifiy yaratiladi")
    args = ap.parse_args()

    if db.get_user_by_username(args.username):
        print(f"XATO: '{args.username}' allaqachon band.")
        return 1

    account_id = db.upsert_ig_account(args.label, args.ig_business_id, args.access_token)

    password = args.password or random_password()
    if len(password) < 6:
        print("XATO: parol kamida 6 belgi bo'lsin.")
        return 1

    user_id = db.create_user(args.username, generate_password_hash(password), "owner")
    db.bind_user_to_account(user_id, account_id)

    print("Mijoz yaratildi.")
    print(f"  akkaunt   : #{account_id}  {args.label}")
    print(f"  admin     : {args.username}  (rol: owner)")
    print(f"  parol     : {password}")
    print()
    print("Parol boshqa hech qayerda saqlanmaydi - mijozga yetkazing va")
    print("birinchi kirishdan keyin o'zgartirishni so'rang.")
    print("Bu admin endi paneldan o'z operatorlarini o'zi yarata oladi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
