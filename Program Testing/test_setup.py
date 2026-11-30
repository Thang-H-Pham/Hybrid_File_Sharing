# Checks that the test setup itself works: a test server starts and answers.
from conftest import send_line, recv_line


def test_server_starts_and_answers(connect):
    sock = connect()
    send_line(sock, "QUIT")
    assert recv_line(sock) == "BYE"
