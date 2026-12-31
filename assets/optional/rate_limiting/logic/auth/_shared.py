"""Limits for login and recovery codes. Call check_attempts before looking at the password or code."""

from services.rate_limit import RateLimiter

WINDOW_SECONDS = 600
PER_USER_AND_IP = 10
PER_USER = 50  # against attempts from many addresses. Lower values let anyone block another user.
PER_IP = 500  # high on purpose: all the devices of a warehouse may share one address


def _user(value: str) -> str:
    return value.strip().casefold()


def check_attempts(limiter: RateLimiter, action: str, user: str, ip: str) -> None:
    limiter.hit(f"{action}:user-ip", f"{_user(user)}|{ip}", limit=PER_USER_AND_IP, seconds=WINDOW_SECONDS)
    limiter.hit(f"{action}:user", _user(user), limit=PER_USER, seconds=WINDOW_SECONDS)
    limiter.hit(f"{action}:ip", ip, limit=PER_IP, seconds=WINDOW_SECONDS)


def clear_attempts(limiter: RateLimiter, action: str, user: str, ip: str) -> None:
    """Call it after a correct login, so that normal use does not add up."""
    limiter.reset(f"{action}:user-ip", f"{_user(user)}|{ip}")
    limiter.reset(f"{action}:user", _user(user))
