"""Limits for login and recovery codes. Look at the password or code inside `with attempt(...)`."""

from collections.abc import Iterator
from contextlib import contextmanager
from ipaddress import IPv6Address, ip_address, ip_network

from core.errors import AppError, ServiceUnavailable
from services.rate_limit import RateLimiter

PER_USER_AND_ADDRESS = 10
PER_USER = 50  # against attempts from many addresses. Lower values let anyone block another user.
PER_ADDRESS = 100  # against one password tried with many users. High: a warehouse may share one address


class Attempt:
    """It counts as a failure unless one of these is called, so that forgetting it does not remove the limit."""

    def __init__(self) -> None:
        self.result = "failed"

    def succeeded(self) -> None:
        self.result = "succeeded"

    def ignore(self) -> None:
        """Neither right nor wrong, such as a device that is not allowed."""
        self.result = "ignored"


def _user(value: str) -> str:
    return value.strip().casefold()


def _network(address: str) -> str:
    """One IPv6 client has a whole /64 network, so it could change its address in each attempt."""
    try:
        ip = ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, IPv6Address):
        return str(ip.ipv4_mapped or ip_network((ip, 64), strict=False))
    return str(ip)


@contextmanager
def attempt(limiter: RateLimiter, action: str, user: str, address: str) -> Iterator[Attempt]:
    """Counts before looking at the password, so that many attempts at once cannot pass. Raises TooManyRequests."""
    name, network = _user(user), _network(address)
    of_user = [(f"{action}:user-address", f"{name}|{network}"), (f"{action}:user", name)]
    of_address = ("address", network)  # the same for every action: codes and logins add up
    limits = {of_user[0]: PER_USER_AND_ADDRESS, of_user[1]: PER_USER, of_address: PER_ADDRESS}
    counted = limiter.count(limits)
    current = Attempt()
    try:
        yield current
    except Exception as exc:
        # A failure of the database or of the code is not a wrong password
        if not isinstance(exc, AppError) or isinstance(exc, ServiceUnavailable):
            current.ignore()
        raise
    finally:
        if counted and current.result == "succeeded":
            # The address is not cleared: otherwise, one valid user would be enough to go on trying with the others
            limiter.reset(*of_user)
            limiter.give_back(of_address)
        elif counted and current.result == "ignored":
            limiter.give_back(*of_user, of_address)
