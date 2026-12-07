import socket;
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);
str=input("Press enter to send a message to the receiver: ")
s.sendto(f"{str}".encode(), ("127.0.0.1", 5005))