import socket

UDP_PORT = 11228
BROADCAST_IP = "255.255.255.255"
SERVICE_TYPE = "urn:hybrid-file-sharing:peer:1"

ssdp_request = (
    'M-SEARCH * HTTP/1.1\r\n'
    f'HOST: {BROADCAST_IP}:{UDP_PORT}\r\n'
    'MAN: "ssdp:discover"\r\n'
    'MX: 2\r\n'
    f'ST: {SERVICE_TYPE}\r\n'
    '\r\n'
)

ssdp_response = (
    "HTTP/1.1 200 OK\r\n"
    "CACHE-CONTROL: max-age=1800\r\n"
    "EXT:\r\n"
    "SERVER: Hybrid_File_Sharing/1.0\r\n"
    f"ST: {SERVICE_TYPE}\r\n"
    "\r\n"
)

def udp_listener():
    serverSocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    serverSocket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        serverSocket.bind(("", UDP_PORT))
    except OSError:
        return   # port busy: this client just won't answer "discover", everything else still works

    while True:
        try:
            message, clientAddress = serverSocket.recvfrom(2048)
            msg = message.decode("utf-8", errors="ignore")
            if msg.startswith("M-SEARCH") and SERVICE_TYPE in msg:
                serverSocket.sendto(ssdp_response.encode("utf-8"), clientAddress)
        except OSError:
            pass

def discover_peers():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(2)

    peers = set()
    try:
        sock.sendto(ssdp_request.encode("utf-8"), (BROADCAST_IP, UDP_PORT))
        while True:
            message, senderAddress = sock.recvfrom(2048)
            reply = message.decode("utf-8", errors="ignore")
            
            if reply.startswith("HTTP/1.1 200 OK") and SERVICE_TYPE in reply:
                peers.add(senderAddress[0])
    except OSError:   # timeout (no more replies) or network error: return what was found
        pass
    finally:
        sock.close()

    return sorted(peers)