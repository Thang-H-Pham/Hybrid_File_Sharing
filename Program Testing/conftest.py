# Shared test setup (loaded automatically by pytest): gives each test a fresh server and a connect() helper.

import os
import socket
import threading
import time
from _thread import start_new_thread

import pytest

import server
from client import send_line, recv_line   # re-exported so tests can import them from here


# ------------------------------------ HELPERS (used by the test files) ------------------------------------

# Register a new user and return the session ID the server gives back
def register(sock, name, pwd="pw123"):
    send_line(sock, "REGISTER " + name + ": " + pwd)
    assert recv_line(sock).startswith("OK")
    session_line = recv_line(sock)
    assert session_line.startswith("SESSION ")
    return session_line[8:]


# Send a command and return the server's one-line reply
def ask(sock, line):
    send_line(sock, line)
    return recv_line(sock)


# Upload bytes to the server under a file name and return the reply
def upload(sock, filename, data):
    send_line(sock, "TRANSFER " + filename + ": " + str(len(data)))
    sock.sendall(data)
    return recv_line(sock)


# Wait (up to 2 seconds) until a condition becomes true, for things the server does in the background
def wait_until(condition):
    end = time.time() + 2
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


# ------------------------------------ FIXTURES ------------------------------------

@pytest.fixture
def test_server(tmp_path):
    # Point the server's files at a throwaway folder, so tests never touch
    # the real users.json / files.csv / server_files
    server.FOLDER = str(tmp_path / "server_files")
    server.CSV_FILE = str(tmp_path / "files.csv")
    server.USERS_FILE = str(tmp_path / "users.json")
    os.makedirs(server.FOLDER, exist_ok=True)

    # Start every test with empty memory
    server.sessions.clear()
    server.clear_csv()
    server.init_users()

    # Listen on a free port chosen by the OS (not the real 11226)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    port = listener.getsockname()[1]

    # Same job as server.main(): accept clients and give each one a thread
    def accept_loop():
        while True:
            try:
                c, addr = listener.accept()
            except OSError:          # listener was closed -> test is over
                break
            start_new_thread(server.client_handler, (c, addr))

    threading.Thread(target=accept_loop, daemon=True).start()

    yield ("127.0.0.1", port)

    listener.close()


@pytest.fixture
def connect(test_server):
    sockets = []

    def _connect():
        sock = socket.create_connection(test_server, timeout=5)
        sockets.append(sock)
        return sock

    yield _connect

    for sock in sockets:
        sock.close()
