# Test Session ID

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, so this file can also be run directly

import server
from conftest import recv_line, register, ask


def test_session_id_is_32_hex_characters(connect):
    token = register(connect(), "alice")
    assert len(token) == 32
    int(token, 16)                                         # fails if it is not hex


def test_each_login_gets_a_new_session_id(connect):
    first = register(connect(), "alice", "pw123")
    sock = connect()
    ask(sock, "LOGIN alice: pw123")
    second = recv_line(sock)[8:]
    assert first != second


def test_saved_session_logs_in_on_new_connection(connect):
    token = register(connect(), "alice")
    sock = connect()
    assert ask(sock, "SESSION " + token) == "OK, Welcome back: alice (saved session)"
    assert ask(sock, "LIST") == "No files available"       # really logged in


def test_unknown_session_is_refused(connect):
    assert ask(connect(), "SESSION 0123456789abcdef0123456789abcdef") == "ERROR Session expired, please log in"


def test_expired_session_is_refused(connect):
    token = register(connect(), "alice")
    server.sessions[token]["expires"] = 0                  # pretend the hour has passed
    assert ask(connect(), "SESSION " + token) == "ERROR Session expired, please log in"
    assert token not in server.sessions                    # the server forgets it


def test_session_stops_working_after_logout(connect):
    sock = connect()
    token = register(sock, "alice")
    ask(sock, "LOGOUT")
    assert ask(connect(), "SESSION " + token) == "ERROR Session expired, please log in"


def test_session_while_logged_in(connect):
    sock = connect()
    token = register(sock, "alice")
    assert ask(sock, "SESSION " + token) == "ERROR Already logged in as alice"


# Run this file directly (python file.py or the Run button) -> runs its tests with pytest
if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
