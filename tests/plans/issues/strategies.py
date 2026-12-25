"""The secrets the publishing tests hide in a text."""

from hypothesis import strategies as st

tokens = st.from_regex(r'gh[pousr]_[A-Za-z0-9]{36}|AKIA[A-Z0-9]{16}', fullmatch=True)
passwords = st.from_regex(r'password=[a-z][a-z0-9]{7,19}', fullmatch=True)
