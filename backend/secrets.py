"""Encrypt project credentials with a private key retained on the data volume."""

import fcntl
import os
from cryptography.fernet import Fernet
from .storage import data_root


def cipher():
    data_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = data_root / ".credential-key"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        key = file.read()
        if not key:
            key = Fernet.generate_key()
            file.write(key)
            file.flush()
            os.fsync(file.fileno())
        return Fernet(key)
