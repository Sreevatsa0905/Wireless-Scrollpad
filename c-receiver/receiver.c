#define _POSIX_C_SOURCE 200809L
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <errno.h>

#define MAGIC_NUM 0x5350 //"SP" in ASCII hex, for "ScrollPad"

typedef struct __attribute__((packed)){
    uint16_t magic;
    uint32_t seq;
    uint8_t flags;
    uint16_t dx;
    uint16_t dy;
    uint16_t checksum;
} ScrollPacket;

static volatile sig_atomic_t running=1;

static void handle_sigint(int sig){
    (void)sig; //unused parameter
    running=0;
}

static uint16_t compute_checksum(const uint8_t *data, size_t len){
    uint32_t sum=0;
    for(size_t i=0;i<len;i++){
        sum+=data[i];
    }
    return (uint16_t)(sum & 0xFFFFu);
}
int main(){
    const uint16_t PORT = 5005;
    //create UDP socket
    int sock=socket(AF_INET, SOCK_DGRAM,0);
    if(sock<0){
        perror("socket");
        return 1;
    }
    
    //bind the socket to a specific port 5005
    struct sockaddr_in addr;
    memset(&addr,0,sizeof(addr)); //(leaving garbage in the struct's padding bytes is a classic C bug)
    addr.sin_family=AF_INET;
    addr.sin_addr.s_addr=htonl(INADDR_ANY);
    addr.sin_port=htons(PORT);
    if(bind(sock,(struct sockaddr *)&addr,sizeof(addr))<0){
        perror("bind");
        close(sock);
        return 1;
    }

    struct sigaction sa;
    memset(&sa,0,sizeof(sa));
    sa.sa_handler=handle_sigint;
    sigaction(SIGINT,&sa,NULL);

    printf("Listening for incoming messages on port %d...\n",PORT);

    uint8_t buffer[1024];
    struct sockaddr_in src; //to capture who sent the packet

    uint32_t total_rx=0, valid_pkts=0;
    uint32_t bad_size=0, bad_magic=0, bad_checksum=0;
    uint32_t lost_pkts=0, reordered_pkts=0;
    int has_first=0;
    uint32_t expected_seq=0;

    while(running){
        socklen_t src_len=sizeof(src);
        ssize_t n=recvfrom(sock, buffer,sizeof(buffer)-1,0,(struct sockaddr *)&src,&src_len);
        //sizeof(buffer) -1 so there's room for a null terminator while we're still printing text.
        
        if(n<0){
            if(errno==EINTR){
                //interrupted by signal, exit gracefully - ctrl+C interrupted the recvfrom() call cleanly
                break;
            }
            perror("recvfrom");
            continue;
        }

        total_rx++;

        // 1. Size check
        if((size_t)n != sizeof(ScrollPacket)){
            bad_size++;
            //printf("Received packet of unexpected size %zd bytes (expected %zu bytes)\n",n,sizeof(ScrollPacket));
            continue;
        }

        // 2. Copy raw bytes into our packed struct
        ScrollPacket pkt;
        memcpy(&pkt,buffer,sizeof(pkt));

        // 3. Convert multi-byte fields from network (big-endian) to host byte order
        uint16_t magic = ntohs(pkt.magic);
        uint32_t seq = ntohl(pkt.seq);
        uint16_t dx=(uint16_t)ntohs((uint16_t)pkt.dx);
        uint16_t dy=(uint16_t)ntohs((uint16_t)pkt.dy);
        uint16_t rx_cs=ntohs(pkt.checksum);

        // 4. Magic check
        if(magic!=MAGIC_NUM){
            bad_magic++;
            //printf("Received packet with invalid magic number: 0x%04X (expected 0x%04X)\n",magic,MAGIC_NUM);
            continue;
        }

        // 5. Checksum check (over first 11 bytes, excluding the 2-byte checksum itself)
        uint16_t calc_cs=compute_checksum(buffer,sizeof(ScrollPacket)-sizeof(pkt.checksum));
        if(rx_cs!=calc_cs){
            bad_checksum++;
            //printf("Received packet with invalid checksum: 0x%04X (expected 0x%04X)\n",rx_cs,calc_cs);
            continue;
        }
        //could have also passed &pkt.checksum instead of buffer+11, but this is more explicit and easier to understand
        //the &pkt.checksum would have been a pointer to the checksum field in the struct, which is 11 bytes into the struct
        //but we want to compute the checksum over the first 11 bytes, not including the checksum itself
        //and for the function we have written earlier, the syntax is compute_checksum(const uint8_t *data, size_t len), so we can pass buffer and the length of the first 11 bytes
        //hence the &pkt.checksum wld require a function that takes a pointer to start index and pointer to end index to extract the first 11 bytes, which is what we are doing here with buffer and sizeof(ScrollPacket)-sizeof(pkt.checksum)
        
        valid_pkts++;

        // 6. Sequence tracking (loss vs. reorder/duplicate)
        if(!has_first){
            expected_seq=seq+1;
            has_first=1;
        }
        else if(seq==expected_seq){
            expected_seq=seq+1;
        }
        else if(seq>expected_seq){
            lost_pkts+=(seq-expected_seq);
            expected_seq=seq+1;
        }
        else if(seq<expected_seq){
            reordered_pkts++;
        }
        //the has_first flag is used to indicate that we have received the first valid packet, so we can start tracking the expected sequence number. The expected_seq variable is initialized to the sequence number of the first valid packet plus one, and then updated as we receive subsequent packets. If we receive a packet with a sequence number greater than expected_seq, we count the number of lost packets and update expected_seq accordingly. If we receive a packet with a sequence number less than expected_seq, we count it as a reordered packet.
        //it is a flag defined in the beginning of the main function, and is set to 0 initially. When we receive the first valid packet, we set has_first to 1, and start tracking the expected sequence number. This way, we can accurately count lost and reordered packets.
        //so has_first === more like have_we_received_first_valid_packet
        char src_ip[INET_ADDRSTRLEN];
        inet_ntop(AF_INET,&src.sin_addr,src_ip,sizeof(src_ip));
       
        //printf("Received message from %s:%d.\nLength: %zd bytes\n",src_ip,ntohs(src.sin_port),n);
        //printf("Data: %s\n",(char *)buffer);
        printf("seq=%u flags=0x%02x dx=%d dy=%d\n", seq, pkt.flags, dx, dy);
    }
    close(sock);
    printf("\n--- UDP Receiver Stats ---\n");
    printf("Total received : %u\n", total_rx);
    printf("Valid packets  : %u\n", valid_pkts);
    printf("Bad size       : %u\n", bad_size);
    printf("Bad magic      : %u\n", bad_magic);
    printf("Bad checksum   : %u\n", bad_checksum);
    printf("Lost packets   : %u\n", lost_pkts);
    printf("Out-of-order   : %u\n", reordered_pkts);
    return 0;
}