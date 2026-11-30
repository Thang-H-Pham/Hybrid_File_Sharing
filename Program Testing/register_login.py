# Test for user registeration (failure and successfull), both for login and register

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, so this file can also be run directly

import json

import server
from conftest import send_line, recv_line, register, ask


def test_register_success(connect):
    sock = connect()
    send_line(sock, "REGISTER alice: pw123")
    assert recv_line(sock) == "OK, Registered successfully. Welcome, alice! You are now logged in."
    assert recv_line(sock).startswith("SESSION ")


def test_register_saves_hashed_password(connect):
    sock = connect()
    register(sock, "alice", "secret")
    with open(server.USERS_FILE) as f:
        users = json.load(f)
    assert "alice" in users
    assert users["alice"]["password"] != "secret"          # never stored as plain text
    assert set(users["alice"]) == {"salt", "password", "created"}


def test_register_username_taken(connect):
    register(connect(), "alice")
    assert ask(connect(), "REGISTER alice: other") == "ERROR Username taken"


def test_register_wrong_format(connect):
    assert ask(connect(), "REGISTER alice") == "ERROR Use: register <Name>: <Password>"


def test_register_name_with_space(connect):
    reply = ask(connect(), "REGISTER al ice: pw123")
    assert reply == "ERROR Name must not be empty or contain spaces, and password must not be empty"


def test_register_while_logged_in(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "REGISTER bob: pw123") == "ERROR Already logged in as alice"


def test_login_success(connect):
    register(connect(), "alice", "pw123")
    sock = connect()
    assert ask(sock, "LOGIN alice: pw123") == "OK, Welcome back: alice"
    assert recv_line(sock).startswith("SESSION ")


def test_login_wrong_password(connect):
    register(connect(), "alice", "pw123")
    assert ask(connect(), "LOGIN alice: wrong") == "ERROR Invalid username or password"


def test_login_unknown_user(connect):
    assert ask(connect(), "LOGIN nobody: pw123") == "ERROR Invalid username or password"


def test_login_wrong_format(connect):
    assert ask(connect(), "LOGIN alice") == "ERROR Use: login <Name>: <Password>"


def test_login_while_logged_in(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "LOGIN alice: pw123") == "ERROR Already logged in as alice"


def test_logout_then_login_again(connect):
    sock = connect()
    register(sock, "alice", "pw123")
    assert ask(sock, "LOGOUT") == "OK, Logged out successfully."
    assert ask(sock, "LOGIN alice: pw123") == "OK, Welcome back: alice"


# Run this file directly (python file.py or the Run button) -> runs its tests with pytest
if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
