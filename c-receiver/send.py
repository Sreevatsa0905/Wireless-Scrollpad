import socket;
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);
s.sendto(b"omg different port of process everytime", ("127.0.0.1", 5005))