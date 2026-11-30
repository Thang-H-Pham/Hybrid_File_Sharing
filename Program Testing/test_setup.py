# Checks that the test setup itself works: a test server starts and answers.
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder, so this file can also be run directly

from conftest import send_line, recv_line


def test_server_starts_and_answers(connect):
    sock = connect()
    send_line(sock, "QUIT")
    assert recv_line(sock) == "BYE"


# Run this file directly (python file.py or the Run button) -> runs its tests with pytest
if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
