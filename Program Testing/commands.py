# Test other commands: list, transfer, share, quit

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, so this file can also be run directly

import csv
import os
import socket
import threading

import pytest

import client
from p2p import peer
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


def test_list_shows_p2p_shared_files(connect):
    sock = connect()
    register(sock, "alice")
    ask(sock, "SHARE photo.png: 100")
    assert ask(sock, "LIST") == "Shared by peers: photo.png (alice)"


def test_list_shows_server_and_p2p_files(connect):
    sock = connect()
    register(sock, "alice")
    upload(sock, "notes.txt", b"hi")
    ask(sock, "SHARE photo.png: 100")
    assert ask(sock, "LIST") == "On server: notes.txt (alice) | Shared by peers: photo.png (alice)"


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
    assert peer.share_file_to_server(sock, str(path)) == "OK Shared photo.png"
    assert server.peer_files["photo.png"]["ip"] == peer.get_my_ip(sock)
    assert peer.shared_files["photo.png"] == str(path)


def test_shared_files_removed_when_peer_disconnects(connect):
    sock = connect()
    register(sock, "alice")
    ask(sock, "SHARE photo.png: 100")
    sock.close()
    assert wait_until(lambda: "photo.png" not in server.peer_files)


# ----- bad TRANSFER input (must give an error, never crash the server) -----

def test_transfer_without_size_before_login_does_not_crash(connect):
    sock = connect()
    assert ask(sock, "TRANSFER foo") == "ERROR Please log in first"
    assert ask(sock, "QUIT") == "BYE"


@pytest.mark.parametrize("line, data, error", [
    ("TRANSFER foo", b"", "ERROR Use: TRANSFER <Name>: <Size>"),
    ("TRANSFER a.txt: -5", b"", "ERROR Use: TRANSFER <Name>: <Size>"),
    ("TRANSFER a.txt: abc", b"", "ERROR Use: TRANSFER <Name>: <Size>"),
    ("TRANSFER : 3", b"abc", "ERROR File name must not be empty"),
])
def test_transfer_bad_input_gives_error(connect, line, data, error):
    sock = connect()
    register(sock, "alice")
    send_line(sock, line)
    sock.sendall(data)
    assert recv_line(sock) == error
    assert ask(sock, "LIST") == "No files available"       # still connected


@pytest.mark.skipif(os.name != "nt", reason="'?' is only an invalid file name on Windows")
def test_transfer_invalid_windows_name_gives_error(connect):
    sock = connect()
    register(sock, "alice")
    assert upload(sock, "bad?name.txt", b"abc") == "ERROR Invalid file name: bad?name.txt"
    assert ask(sock, "LIST") == "No files available"


# ----- download: GET_IP on the server + P2P between two clients -----

def test_get_ip_of_shared_file(connect):
    sock = connect()
    register(sock, "alice")
    ask(sock, "SHARE photo.png: 100: 100.64.0.7")
    assert ask(sock, "GET_IP photo.png") == "IP 100.64.0.7"


def test_get_ip_unknown_file(connect):
    sock = connect()
    register(sock, "alice")
    assert ask(sock, "GET_IP nothing.txt") == "ERROR File not found"


def test_get_ip_of_file_on_server(connect):
    sock = connect()
    register(sock, "alice")
    upload(sock, "notes.txt", b"hi")
    assert ask(sock, "GET_IP notes.txt") == "ERROR notes.txt is stored on the server, not shared by a peer"


@pytest.fixture
def p2p_listener(monkeypatch):
    # Run the client's P2P listener on a free port (not the real 11926)
    s = socket.socket()
    s.bind(("", 0))
    port = s.getsockname()[1]
    s.close()
    monkeypatch.setattr(peer, "P2P_PORT", port)
    threading.Thread(target=peer.p2p_listener, daemon=True).start()
    assert wait_until(lambda: _port_open(port))


def _port_open(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


def test_download_from_another_client(connect, p2p_listener, tmp_path, monkeypatch):
    # alice shares a file from "her computer"
    alice = connect()
    register(alice, "alice")
    photo = tmp_path / "photo.png"
    photo.write_bytes(b"PNGDATA123")
    assert peer.share_file_to_server(alice, str(photo)) == "OK Shared photo.png"

    # bob sees it in LIST and downloads it straight from alice
    bob = connect()
    register(bob, "bob")
    assert ask(bob, "LIST") == "Shared by peers: photo.png (alice)"
    bob_folder = tmp_path / "bob"
    bob_folder.mkdir()
    monkeypatch.chdir(bob_folder)
    assert peer.download_file(bob, "photo.png") == "OK Downloaded photo.png (10 bytes) as downloaded_photo.png"
    assert (bob_folder / "downloaded_photo.png").read_bytes() == b"PNGDATA123"


# ----- the client program must not crash -----

def test_client_transfer_unreadable_file_does_not_crash(connect, tmp_path, monkeypatch):
    sock = connect()
    register(sock, "alice")
    locked = tmp_path / "locked.txt"
    locked.write_text("x")

    def fake_open(path, *args, **kwargs):          # pretend another program has the file locked
        raise PermissionError(13, "Permission denied", path)
    monkeypatch.setattr(client, "open", fake_open, raising=False)

    assert client.transfer_file_to_server(sock, str(locked)).startswith("ERROR, Cannot read file")
    monkeypatch.undo()
    assert ask(sock, "LIST") == "No files available"       # server is not left waiting for bytes


def test_client_p2p_port_in_use_does_not_crash(monkeypatch):
    busy = socket.socket()
    busy.bind(("", 0))
    busy.listen(1)
    monkeypatch.setattr(peer, "P2P_PORT", busy.getsockname()[1])
    peer.p2p_listener()                                  # returns with a warning instead of raising
    busy.close()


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


# ----- help menu -----

@pytest.mark.parametrize("logged_in", [False, True])
def test_help_shows_discover(capsys, logged_in):
    client.print_help(not logged_in)                       # print_help(True) = not logged in yet
    assert "discover" in capsys.readouterr().out


# ----- server restart wipes everything -----

def test_restart_clears_users_files_and_sessions(connect, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SESSION_FILE", str(tmp_path / "session.txt"))
    (tmp_path / "session.txt").write_text("old-session-id")

    sock = connect()
    token = register(sock, "alice")
    upload(sock, "notes.txt", b"hello")
    ask(sock, "SHARE photo.png: 100")

    server.reset_server_data()                             # what happens on every server start/stop

    with open(server.USERS_FILE) as f:
        assert f.read().strip() == "{}"                    # no accounts
    with open(server.CSV_FILE) as f:
        assert f.read() == ""                              # empty file log
    assert os.listdir(server.FOLDER) == []                 # uploaded files deleted
    assert not (tmp_path / "session.txt").exists()         # saved login deleted
    assert server.sessions == {} and server.file_cache == {} and server.peer_files == {}
    assert ask(connect(), "SESSION " + token) == "ERROR Session expired, please log in"
    assert ask(connect(), "LOGIN alice: pw123") == "ERROR Invalid username or password"


# Run this file directly (python file.py or the Run button) -> runs its tests with pytest
if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
