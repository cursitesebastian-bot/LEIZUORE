"""Make someone a site admin, or take it away again.

    python -m scripts.make_admin 9841234567              a phone (98XXXXXXXX or +977...) or an email
    python -m scripts.make_admin ram@example.com
    python -m scripts.make_admin --revoke 9841234567     back to a normal account
    python -m scripts.make_admin --create 9841234567     create the account if nobody has signed in with it yet;
                                                         their first sign-in (OTP) then lands on this account

Run it from the backend folder with DATABASE_URL pointing at the database (the dev stack prints it).
Admin is a site-wide role (UserRole.admin). It does not make anyone a host: hosting is a membership.
"""

import argparse
import asyncio
import sys

from pydantic import ValidationError

from app.db import dispose_engine, get_sessionmaker
from app.models import User, UserRole
from app.schemas.auth import OtpRequest
from app.services.audit import log_action
from app.services.auth import find_user


def parse_identifier(raw: str) -> tuple[str, str]:
    """('phone', '+977...') or ('email', 'a@b.com'); exits with a plain message when it is neither."""
    channel = "email" if "@" in raw else "phone"
    try:
        return channel, OtpRequest(channel=channel, identifier=raw.strip()).identifier
    except ValidationError as error:
        sys.exit(str(error.errors()[0]["msg"]).removeprefix("Value error, "))


async def run(identifier: str, *, revoke: bool = False, create: bool = False) -> str:
    channel, value = parse_identifier(identifier)
    async with get_sessionmaker()() as session:
        user = await find_user(session, channel, value)
        if user is None:
            if revoke or not create:
                sys.exit("No such user. They must sign in once (OTP) first, or run again with --create.")
            user = User(phone=value if channel == "phone" else None, email=value if channel == "email" else None)
            session.add(user)
        role = UserRole.attendee if revoke else UserRole.admin
        changed = user.role != role  # a new user has no role yet
        user.role = role
        await session.flush()
        if changed:
            log_action(session, None, "user.admin_revoked" if revoke else "user.admin_granted", "user", user.id, {"via": "make_admin"})
        await session.commit()
        message = f"{identifier} is now {'a normal account again' if revoke else 'an admin'}."
        if not user.is_active:
            message += " Note: this account is disabled, so they cannot use it until it is enabled."
        return message


async def main(args: argparse.Namespace) -> None:
    try:
        print(await run(args.identifier, revoke=args.revoke, create=args.create))
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Make someone a ZOURE site admin.")
    parser.add_argument("identifier", help="phone (98XXXXXXXX) or email of the person")
    parser.add_argument("--revoke", action="store_true", help="remove admin rights instead")
    parser.add_argument("--create", action="store_true", help="create the account if it does not exist yet")
    asyncio.run(main(parser.parse_args()))
