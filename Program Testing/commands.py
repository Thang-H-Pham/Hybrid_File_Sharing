# Test other commands: list, transfer, share, quit

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, so this file can also be run directly

import csv
import os
import socket

import pytest

import client
import server
from conftest import send_line, recv_line, register, ask, upload, wait_until


# ----- commands that need a login -----

@pytest.mark.parametrize("command", ["LIST", "SHARE a.txt: 5", "LOGOUT"])
def test_commands_need_login(connect, command):
    assert ask(connect(), command) == "ERROR Please log in first"


def test_unknown_command(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "HELLO") == "ERROR Unknown command"


# ----- list -----

def test_list_empty(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "LIST") == "No files available"


def test_list_files_from_two_users_sorted(connect):
    bob = connect()
    register(bob, "bob")
    upload(bob, "b.txt", b"bbb")

    alice = connect()
    register(alice, "alice")
    upload(alice, "a.txt", b"aaa")

    expected = "On server: a.txt (alice), b.txt (bob)"
    assert ask(alice, "LIST") == expected
    assert ask(bob, "LIST") == expected


def test_list_same_name_shows_latest_uploader(connect):
    alice = connect()
    register(alice, "alice")
    upload(alice, "same.txt", b"v1")

    bob = connect()
    register(bob, "bob")
    upload(bob, "same.txt", b"v2")

    assert ask(alice, "LIST") == "On server: same.txt (bob)"


@pytest.mark.xfail(reason="LIST only shows uploaded files, not P2P shared files yet")
def test_list_shows_p2p_shared_files(connect):
    sock = connect()
    register(sock, "alice")
    ask(sock, "SHARE photo.png: 100")
    assert "photo.png" in ask(sock, "LIST")


# ----- transfer -----

def test_transfer_success(connect):
    sock = connect()
    register(sock, "alice")
    assert upload(sock, "notes.txt", b"hello world") == "OK Received notes.txt"

    with open(os.path.join(server.FOLDER, "notes.txt"), "rb") as f:
        assert f.read() == b"hello world"                  # same bytes on the server

    with open(server.CSV_FILE) as f:
        rows = list(csv.reader(f))
    assert rows[0][:2] == ["notes.txt", "11"]              # name and size logged


def test_transfer_empty_file(connect):
    sock = connect()
    register(sock, "alice")
    assert upload(sock, "empty.txt", b"") == "OK Received empty.txt"


def test_transfer_keeps_file_inside_server_folder(connect):
    sock = connect()
    register(sock, "alice")
    assert upload(sock, "../evil.txt", b"bad") == "OK Received evil.txt"
    assert os.path.isfile(os.path.join(server.FOLDER, "evil.txt"))


def test_transfer_incomplete(connect):
    sock = connect()
    register(sock, "alice")
    send_line(sock, "TRANSFER big.txt: 10")
    sock.sendall(b"12345")                                 # only 5 of 10 bytes
    sock.shutdown(socket.SHUT_WR)                          # then stop sending
    assert recv_line(sock) == "ERROR Upload incomplete"
    assert not os.path.exists(os.path.join(server.FOLDER, "big.txt"))


def test_transfer_without_login_is_refused_and_connection_still_works(connect):
    sock = connect()
    assert upload(sock, "notes.txt", b"hello") == "ERROR Please log in first"
    assert not os.path.exists(os.path.join(server.FOLDER, "notes.txt"))
    assert ask(sock, "QUIT") == "BYE"                      # the file bytes were skipped correctly


# ----- share -----

def test_share_success(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "SHARE photo.png: 100") == "OK Shared photo.png"
    assert server.peer_files["photo.png"]["user"] == "alice"
    assert server.peer_files["photo.png"]["ip"] == "127.0.0.1"


def test_share_stores_ip_sent_by_client(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "SHARE photo.png: 100: 100.64.0.7") == "OK Shared photo.png"
    assert server.peer_files["photo.png"]["ip"] == "100.64.0.7"


@pytest.mark.parametrize("line, error", [
    ("SHARE photo.png: 100: not-an-ip", "ERROR Invalid IP address"),
    ("SHARE photo.png: abc", "ERROR Size must be a number"),
    ("SHARE photo.png", "ERROR Use: SHARE <Name>: <Size>: <IP>"),
    ("SHARE : 100", "ERROR File name must not be empty"),
])
def test_share_bad_input_gives_error_and_connection_still_works(connect, line, error):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, line) == error
    assert server.peer_files == {}
    assert ask(sock, "LIST") == "No files available"       # still connected


def test_client_share_sends_its_own_ip(connect, tmp_path):
    sock = connect()
    register(sock, "alice")
    path = tmp_path / "photo.png"
    path.write_bytes(b"12345")
    assert client.share_file_to_server(sock, str(path)) == "OK Shared photo.png"
    assert server.peer_files["photo.png"]["ip"] == client.get_my_ip(sock)
    assert client.shared_files["photo.png"] == str(path)


def test_shared_files_removed_when_peer_disconnects(connect):
    sock = connect()
    register(sock, "alice")
    ask(sock, "SHARE photo.png: 100")
    sock.close()
    assert wait_until(lambda: "photo.png" not in server.peer_files)


# ----- quit -----

def test_quit_without_login(connect):
    sock = connect()
    assert ask(sock, "QUIT") == "BYE"
    assert sock.recv(1) == b""


def test_quit_after_login(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "QUIT") == "BYE"
    assert sock.recv(1) == b""


# Run this file directly (python file.py or the Run button) -> runs its tests with pytest
if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
