import socket
import struct
import time

HOST = "127.0.0.1"
PORT = 5005
MAGIC = 0x5350  # "SP"


def build_packet(seq, flags, dx, dy, magic=MAGIC):
    # Pack first 11 bytes in network byte order (big-endian), zero padding
    header = struct.pack("!HIBhh", magic, seq, flags, dx, dy)
    checksum = sum(header) & 0xFFFF
    return header + struct.pack("!H", checksum)


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = (HOST, PORT)

    # 1. Build 200 sequence numbers (0..199), deliberately drop 5
    dropped = {20, 60, 100, 140, 180}
    seqs = [i for i in range(200) if i not in dropped]

    # 2. Deliberately swap 3 adjacent pairs to simulate UDP reordering
    for val in (30, 80, 130):
        idx = seqs.index(val)
        seqs[idx], seqs[idx + 1] = seqs[idx + 1], seqs[idx]

    # 3. Send the 195 valid packets (1ms gap prevents OS loopback buffer overflow)
    for seq in seqs:
        pkt = build_packet(seq, 0x01, 4, -2)
        sock.sendto(pkt, target)
        time.sleep(0.001)

    # 4. Send 5 checksum-corrupted packets (flip bits in dx byte)
    for _ in range(5):
        bad_pkt = bytearray(build_packet(999, 0x01, 4, -2))
        bad_pkt[7] ^= 0xFF
        sock.sendto(bad_pkt, target)
        time.sleep(0.001)

    # 5. Send 3 wrong-magic packets
    for _ in range(3):
        sock.sendto(build_packet(999, 0x01, 0, 0, magic=0xDEAD), target)
        time.sleep(0.001)

    # 6. Send 2 wrong-size packets
    sock.sendto(b"short", target)
    sock.sendto(b"this_packet_is_way_too_long", target)

    sock.close()
    print("Sent 205 packets: 195 valid (5 dropped, 3 swapped), 5 bad checksum, 3 bad magic, 2 bad size.")


if __name__ == "__main__":
    main()