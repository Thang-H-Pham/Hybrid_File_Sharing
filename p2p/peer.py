import os
import socket

P2P_PORT = 11926
BUFFER_SIZE = 4096
shared_files = {}   # maps filename -> full local path so p2p_listener can find it

# ------------------------------------ SEND AND RECEIVE DATA ------------------------------------
# (used for both the server connection and peer-to-peer connections)

# Send data/msg
def send_line(sock, line):
    sock.sendall((line + "\n").encode())

# Retrieve data/msg
def recv_line(sock):
    data = b""
    while True:
        byte = sock.recv(1)
        if not byte:
            raise ConnectionError("Server closed the connection")
        if byte == b"\n":
            break
        data += byte
    return data.decode()

# ------------------------------------ P2P FUNCTIONS ------------------------------------

# This computer's own IP: the address it uses to talk to the server (other peers will connect to it)
def get_my_ip(sock):
    try:
        return sock.getsockname()[0]
    except OSError:
        return None   # could not find it -> the server will use the IP it sees instead

def share_file_to_server(sock, path):
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        return "ERROR, File not found: " + path

    filename = os.path.basename(path)
    if " " in filename:
        return "ERROR, Filenames with spaces are not supported"

    size = os.path.getsize(path)

    my_ip = get_my_ip(sock)
    if my_ip:
        send_line(sock, f"SHARE {filename}: {size}: {my_ip}")
    else:
        send_line(sock, f"SHARE {filename}: {size}")
    response = recv_line(sock)
    if response.startswith("OK"):
        shared_files[filename] = path   # remember the path only if the server accepted it
    return response

# Send ONE shared file to a peer that asks for it
def send_shared_file(conn):
    requested_file = recv_line(conn)
    filepath = shared_files.get(requested_file)   # only files this client shared
    if filepath is None or not os.path.isfile(filepath):
        send_line(conn, "ERROR, File is not shared by this peer")
        return
    send_line(conn, "OK " + str(os.path.getsize(filepath)))
    with open(filepath, "rb") as f:
        chunk = f.read(BUFFER_SIZE)
        while chunk:
            conn.sendall(chunk)
            chunk = f.read(BUFFER_SIZE)

# Background thread: wait for other peers to download from this client
def p2p_listener():
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("0.0.0.0", P2P_PORT))
    except OSError:
        print("[Warning] P2P port", P2P_PORT, "is already in use (another client on this computer?). "
              "Others can't download files you share from this window.")
        return
    listener.listen(5)

    while True:
        conn, addr = listener.accept()
        try:
            send_shared_file(conn)
        except (ConnectionError, OSError):
            pass
        finally:
            conn.close()

# Ask the server who has the file, then download it directly from that peer
def download_file(sock, filename):
    send_line(sock, "GET_IP " + filename)
    response = recv_line(sock)
    if not response.startswith("IP "):
        return response

    peer_ip = response[3:]
    print(f"Connecting to peer at {peer_ip}...")
    save_as = "downloaded_" + filename

    peer_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    peer_sock.settimeout(10)
    try:
        peer_sock.connect((peer_ip, P2P_PORT))
        send_line(peer_sock, filename)

        answer = recv_line(peer_sock)          # "OK <size>" or "ERROR ..."
        if not answer.startswith("OK "):
            return answer
        size = int(answer[3:])

        received = 0
        with open(save_as, "wb") as f:
            while received < size:
                chunk = peer_sock.recv(min(BUFFER_SIZE, size - received))
                if not chunk:
                    break
                f.write(chunk)
                received += len(chunk)

        if received < size:
            os.remove(save_as)                 # do not keep a broken file
            return "ERROR Download incomplete (" + str(received) + " of " + str(size) + " bytes)"
        return "OK Downloaded " + filename + " (" + str(size) + " bytes) as " + save_as
    except (OSError, ConnectionError, ValueError):
        return "ERROR Could not download from the peer."
    finally:
        peer_sock.close()
