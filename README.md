# Hybrid File Sharing

A file-sharing system written in Python that combines a **central server** with **peer-to-peer (P2P)** transfers.

- The **server** handles accounts, keeps track of who shares which file, and stores files that users upload to it.
- **Shared files never pass through the server.** When you download a shared file, your client asks the server who has it, then downloads it **directly from that user's computer**.

```
                 ┌──────────────────────┐
                 │      server.py       │   accounts, sessions,
                 │   (port 11226/TCP)   │   file list, uploads
                 └──────────┬───────────┘
          register / login  │  list / transfer / share / where is the file?
              ┌─────────────┴─────────────┐
       ┌──────┴──────┐             ┌──────┴──────┐
       │  client.py  │ ──────────▶ │  client.py  │
       │   (Alice)   │  direct P2P │    (Bob)    │
       └─────────────┘  download   └─────────────┘
                       (port 11926/TCP)
```

## Features

**Accounts**
- **Register and log in** with a username and password. Passwords are stored as salted PBKDF2 hashes, never as plain text.
- **Saved login (session ID):** after logging in, the client remembers you for 1 hour, so reopening it logs you in automatically.
- **Log out** forgets the saved session.

**Files**
- **`transfer`:** upload a file to the server.
- **`share`:** make a file on your computer available to other users. The file stays on your computer.
- **`download`:** get a shared file straight from the user who shared it (P2P).
- **`list`:** see every available file and who it belongs to, both files on the server and files shared by peers.
- A user's shared files disappear from the list automatically when that user disconnects.

**Network**
- **`discover`:** find other clients on the same local network using a UDP broadcast (SSDP-style).
- **Multi-client server:** each client gets its own thread, so many users can be connected at once.
- **No crashes on bad input:** missing files, locked files, invalid file names or broken commands give a clear error message instead.

**Testing**
- 56 automated tests (pytest) cover registration, login, sessions, list, transfer, share, download and error cases.

## How to run

### Requirements
- **Python 3.10+**
- **pytest** (only needed to run the tests): `python -m pip install -r requirements.txt`
- All computers must be able to reach the server computer, either on the **same network** or through **[Tailscale](https://tailscale.com)**.

### 1. Start the server (on one computer only)
```powershell
python server.py
```
You should see: `Server running on port 11226 (press Ctrl+C to stop)`.

Find this computer's IP address:
- **Same Wi-Fi:** run `ipconfig` and use the **IPv4 Address** (for example, `10.220.52.15`).
- **Tailscale:** use the `100.x.x.x` address shown in the Tailscale app.

### 2. Point the clients at the server
In `client.py` on **every** computer, set `HOST` to the server's IP:
```python
HOST = "10.220.52.15"
```

### 3. Allow the program through Windows Firewall
Run once in **PowerShell as Administrator**, on the server computer and on every client that shares files:
```powershell
New-NetFirewallRule -DisplayName "Hybrid File Sharing" -Direction Inbound -Protocol TCP -LocalPort 11226,11926 -Action Allow -Profile Any
```

To check that a client can reach the server (it should show `TcpTestSucceeded : True`):
```powershell
Test-NetConnection <server-ip> -Port 11226
```

### 4. Start a client (on any computer)
```powershell
python client.py
```

| Command | What it does |
|---|---|
| `register <name>: <password>` | Create an account (you're logged in right away) |
| `login <name>: <password>` | Log in |
| `transfer "<path>"` | Upload a file to the server |
| `share "<path>"` | Let others download a file from your computer |
| `download <filename>` | Download a shared file from another user; saved as `downloaded_<filename>` |
| `list` | Show all available files |
| `discover` | Find other clients on the same local network |
| `logout` | Log out and forget the saved login |
| `help` | Show the commands |
| `quit` | Close the program |

> Keep your client open while others download your shared files. When you quit, your shared files are removed from the list.

### 5. Run the tests
```powershell
python -m pytest -v
```

### Ports used
| Port | Protocol | Used for |
|---|---|---|
| 11226 | TCP | Client ↔ server |
| 11926 | TCP | Direct P2P downloads between clients |
| 11228 | UDP | `discover` (same local network only) |
